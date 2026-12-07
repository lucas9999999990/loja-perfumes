from decimal import Decimal
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse

from apps.catalog.models import Brand, Product
from apps.customers.models import Address, User
from apps.orders.models import Order


@override_settings(DEMO_MODE=False, DEMO_PAYMENTS=False, SHIPPING_FAKE=True, MERCADOPAGO_ACCESS_TOKEN="test", SITE_URL="https://loja.example.com")
class CheckoutTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="c@example.com", password="x", first_name="Ana", last_name="Lima", cpf="52998224725")
        self.address = Address.objects.create(user=self.user, recipient="Ana Lima", zip_code="70040010", street="Rua A",
                                              number="1", neighborhood="Centro", city="Brasília", state="DF", is_default=True)
        brand = Brand.objects.create(name="Dior")
        self.product = Product.objects.create(brand=brand, name="Sauvage", slug="sauvage-100", sku="S1", concentration="edp",
                                              gender="masculino", volume_ml=100, price=Decimal("750.00"), stock=5)
        self.client.force_login(self.user)

    def fill_cart(self, qty=2):
        self.client.post(reverse("cart:add", args=[self.product.pk]), {"quantity": qty})

    def post_checkout(self, **extra):
        data = {"address": self.address.pk, "shipping_service": "1", "payment_method": "pix"}
        data.update(extra)
        return self.client.post(reverse("orders:checkout"), data)

    def test_empty_cart_redirects(self):
        self.assertRedirects(self.client.get(reverse("orders:checkout")), reverse("cart:detail"))

    def test_checkout_page_and_shipping_options(self):
        self.fill_cart()
        self.assertContains(self.client.get(reverse("orders:checkout")), "Finalizar compra")
        data = self.client.get(reverse("orders:shipping_options"), {"address": self.address.pk}).json()
        self.assertEqual([o["id"] for o in data["options"]], ["1", "2"])

    def test_pix_order_is_created_with_server_side_shipping(self):
        self.fill_cart(2)
        pix = {"id": 987, "status": "pending", "point_of_interaction": {"transaction_data": {"qr_code": "000201...", "qr_code_base64": "AAA"}}}
        with mock.patch("apps.payments.services.client.create_payment", return_value=pix) as create:
            response = self.post_checkout(shipping_cost="0.01")  # valor do navegador deve ser ignorado
        order = Order.objects.get()
        self.assertRedirects(response, reverse("orders:pay", args=[order.code]))
        self.assertEqual(order.shipping_cost, Decimal("25.00"))
        self.assertEqual(order.total, Decimal("1525.00"))
        self.assertEqual(order.payment_id, "987")
        self.assertEqual(order.payment_data["qr_code"], "000201...")
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 3)
        self.assertFalse(self.client.session.get("cart"))
        payload = create.call_args.args[0]
        self.assertEqual(payload["transaction_amount"], 1525.0)
        self.assertEqual(payload["external_reference"], order.code)
        self.assertEqual(payload["notification_url"], "https://loja.example.com/pagamentos/webhook/mercadopago/")

    def test_unknown_shipping_service_is_rejected(self):
        self.fill_cart()
        self.post_checkout(shipping_service="999")
        self.assertEqual(Order.objects.count(), 0)

    def test_payment_failure_keeps_order_pending_for_retry(self):
        from apps.payments.client import MercadoPagoError
        self.fill_cart()
        with mock.patch("apps.payments.services.client.create_payment", side_effect=MercadoPagoError()):
            self.post_checkout()
        order = Order.objects.get()
        self.assertEqual(order.status, Order.Status.PENDING_PAYMENT)
        self.assertEqual(order.payment_id, "")

    def test_cannot_see_someone_elses_order(self):
        self.fill_cart()
        with mock.patch("apps.payments.services.client.create_payment", return_value={"id": 1, "status": "pending"}):
            self.post_checkout()
        order = Order.objects.get()
        other = User.objects.create_user(email="o@example.com", password="x")
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("orders:detail", args=[order.code])).status_code, 404)

    def test_customer_can_cancel_pending_order_and_stock_returns(self):
        self.fill_cart(2)
        with mock.patch("apps.payments.services.client.create_payment", return_value={"id": 1, "status": "pending"}):
            self.post_checkout()
        order = Order.objects.get()
        with mock.patch("apps.payments.services.client.cancel_payment") as cancel:
            self.client.post(reverse("orders:cancel", args=[order.code]))
        cancel.assert_called_once_with("1")
        order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CANCELED)
        self.assertEqual(self.product.stock, 5)
