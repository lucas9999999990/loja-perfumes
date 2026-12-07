import hashlib
import hmac
import json
from decimal import Decimal
from unittest import mock

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.catalog.models import Brand, Product
from apps.customers.models import Address, User
from apps.orders import services as order_services
from apps.orders.models import Order

from . import services

SECRET = "segredo-de-teste"


def make_order():
    user = User.objects.create_user(email="c@example.com", password="x", first_name="Ana", last_name="Lima", cpf="52998224725")
    address = Address.objects.create(user=user, recipient="Ana Lima", zip_code="70040010", street="Rua A", number="1",
                                     neighborhood="Centro", city="Brasília", state="DF")
    brand = Brand.objects.create(name="Dior")
    product = Product.objects.create(brand=brand, name="Sauvage", slug="sauvage-100", sku="S1", concentration="edp",
                                     gender="masculino", volume_ml=100, price=Decimal("750.00"), stock=5)
    order = order_services.create_order(customer=user, items={product.pk: 2}, address=address, shipping_service="PAC",
                                        shipping_cost=Decimal("25.00"), payment_method="pix")
    return order, product


def payment(order, **extra):
    data = {"id": 123, "status": "approved", "external_reference": order.code, "transaction_amount": 1525.0,
            "payment_type_id": "bank_transfer", "payment_method_id": "pix"}
    data.update(extra)
    return data


class ApplyPaymentTests(TestCase):
    def setUp(self):
        self.order, self.product = make_order()

    def test_approved_marks_paid_and_sends_email(self):
        with self.captureOnCommitCallbacks(execute=True):
            services.apply_payment(self.order, payment(self.order))
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PAID)
        self.assertEqual(self.order.payment_id, "123")
        self.assertIsNotNone(self.order.paid_at)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(self.order.code, mail.outbox[0].subject)

    def test_approved_twice_is_idempotent(self):
        with self.captureOnCommitCallbacks(execute=True):
            services.apply_payment(self.order, payment(self.order))
            services.apply_payment(self.order, payment(self.order))
        self.assertEqual(len(mail.outbox), 1)

    def test_lower_amount_is_not_accepted(self):
        services.apply_payment(self.order, payment(self.order, transaction_amount=10.0))
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PENDING_PAYMENT)

    def test_payment_of_another_order_is_ignored(self):
        services.apply_payment(self.order, payment(self.order, external_reference="OUTRO"))
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PENDING_PAYMENT)

    def test_approved_after_cancel_keeps_order_canceled_and_warns_admin(self):
        order_services.release_order(self.order)
        with override_settings(ADMIN_NOTIFY_EMAIL="admin@example.com"):
            services.apply_payment(self.order, payment(self.order))
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.CANCELED)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["admin@example.com"])

    def test_cancelled_pix_expires_order_and_returns_stock(self):
        Order.objects.filter(pk=self.order.pk).update(payment_id="123", payment_method="pix")
        services.apply_payment(self.order, payment(self.order, status="cancelled"))
        self.order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.EXPIRED)
        self.assertEqual(self.product.stock, 5)

    def test_rejected_card_keeps_order_pending(self):
        Order.objects.filter(pk=self.order.pk).update(payment_id="123", payment_method="credit_card")
        services.apply_payment(self.order, payment(self.order, status="rejected", status_detail="cc_rejected_insufficient_amount"))
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PENDING_PAYMENT)
        self.assertEqual(self.order.payment_status, "rejected")
        self.assertEqual(self.order.payment_data["status_detail"], "cc_rejected_insufficient_amount")


class PayCardTests(TestCase):
    def test_approved_card_marks_paid(self):
        order, _ = make_order()
        approved = payment(order, payment_type_id="credit_card", payment_method_id="visa")
        with mock.patch("apps.payments.services.client.create_payment", return_value=approved) as create:
            result = services.pay_card(order, {"token": "tok", "payment_method_id": "visa", "installments": 3, "issuer_id": "24"})
        order.refresh_from_db()
        self.assertEqual(result["status"], "approved")
        self.assertEqual(order.status, Order.Status.PAID)
        payload = create.call_args.args[0]
        self.assertEqual(payload["token"], "tok")
        self.assertEqual(payload["installments"], 3)
        self.assertEqual(payload["transaction_amount"], 1525.0)  # valor vem do pedido, não do navegador

    def test_missing_token_is_rejected(self):
        order, _ = make_order()
        with self.assertRaises(order_services.OrderError):
            services.pay_card(order, {"payment_method_id": "visa"})


@override_settings(MERCADOPAGO_WEBHOOK_SECRET=SECRET, MERCADOPAGO_ACCESS_TOKEN="test")
class WebhookTests(TestCase):
    url = "/pagamentos/webhook/mercadopago/"

    def setUp(self):
        self.order, _ = make_order()

    def post(self, signature=None, data_id="123", kind="payment"):
        ts = "1700000000"
        manifest = f"id:{data_id};request-id:req-1;ts:{ts};"
        valid = hmac.new(SECRET.encode(), manifest.encode(), hashlib.sha256).hexdigest()
        header = f"ts={ts},v1={signature or valid}"
        return self.client.post(
            f"{self.url}?data.id={data_id}&type={kind}",
            data=json.dumps({"type": kind, "data": {"id": data_id}}),
            content_type="application/json",
            HTTP_X_SIGNATURE=header,
            HTTP_X_REQUEST_ID="req-1",
        )

    def test_invalid_signature_is_forbidden(self):
        with mock.patch("apps.payments.client.get_payment") as get:
            response = self.post(signature="0" * 64)
        self.assertEqual(response.status_code, 403)
        get.assert_not_called()

    def test_valid_signature_confirms_payment(self):
        with mock.patch("apps.payments.client.get_payment", return_value=payment(self.order)):
            with self.captureOnCommitCallbacks(execute=True):
                response = self.post()
        self.assertEqual(response.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PAID)

    def test_other_notification_types_are_ignored(self):
        with mock.patch("apps.payments.client.get_payment") as get:
            self.assertEqual(self.post(kind="merchant_order").status_code, 200)
        get.assert_not_called()

    def test_api_failure_asks_for_retry(self):
        from .client import MercadoPagoError
        with mock.patch("apps.payments.client.get_payment", side_effect=MercadoPagoError(status=500)):
            self.assertEqual(self.post().status_code, 502)

    def test_get_is_not_allowed(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)

    @override_settings(MERCADOPAGO_WEBHOOK_SECRET="", DEBUG=False)
    def test_without_secret_in_production_is_forbidden(self):
        response = self.client.post(f"{self.url}?data.id=1&type=payment", data="{}", content_type="application/json")
        self.assertEqual(response.status_code, 403)


@override_settings(DEMO_MODE=True, DEMO_PAYMENTS=True)
class DemoModeTests(TestCase):
    def setUp(self):
        self.order, self.product = make_order()
        self.client.force_login(self.order.customer)

    def test_banner_is_shown(self):
        self.assertContains(self.client.get("/"), "Loja demonstrativa")

    def test_pay_page_offers_simulation(self):
        response = self.client.get(reverse("orders:pay", args=[self.order.code]))
        self.assertContains(response, "Simular pagamento aprovado")

    def test_simulated_payment_marks_paid_and_sends_email(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse("orders:demo_payment", args=[self.order.code]))
        self.assertRedirects(response, reverse("orders:detail", args=[self.order.code]))
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PAID)
        self.assertTrue(self.order.payment_id.startswith(services.DEMO_PREFIX))
        self.assertEqual(len(mail.outbox), 1)

    def test_simulation_only_for_owner(self):
        other = User.objects.create_user(email="outro@example.com", password="x")
        self.client.force_login(other)
        response = self.client.post(reverse("orders:demo_payment", args=[self.order.code]))
        self.assertEqual(response.status_code, 404)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PENDING_PAYMENT)

    def test_simulated_refund_needs_no_gateway(self):
        services.demo_approve(self.order)
        self.order.refresh_from_db()
        services.refund(self.order)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, "refunded")


@override_settings(DEMO_MODE=False, DEMO_PAYMENTS=False)
class DemoModeOffTests(TestCase):
    def test_simulation_is_404_without_demo_mode(self):
        order, _ = make_order()
        self.client.force_login(order.customer)
        response = self.client.post(reverse("orders:demo_payment", args=[order.code]))
        self.assertEqual(response.status_code, 404)
        self.assertNotContains(self.client.get("/"), "Loja demonstrativa")
