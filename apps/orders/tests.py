from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from apps.catalog.models import Brand, Product
from apps.customers.models import Address, User
from apps.inventory.models import StockMovement

from . import services
from .models import Order


class OrderServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="cliente@example.com", password="senha-forte-123")
        self.address = Address.objects.create(
            user=self.user,
            recipient="Cliente Teste",
            zip_code="70040010",
            street="Esplanada dos Ministérios",
            number="1",
            neighborhood="Zona Cívico-Administrativa",
            city="Brasília",
            state="DF",
        )
        brand = Brand.objects.create(name="Dior")
        self.p1 = self._product(brand, "Sauvage", "DIOR-SAU-100", "750.00", stock=5)
        self.p2 = self._product(brand, "Fahrenheit", "DIOR-FAH-100", "600.00", stock=1)

    def _product(self, brand, name, sku, price, stock):
        return Product.objects.create(
            brand=brand,
            name=name,
            slug=f"{name.lower()}-100",
            sku=sku,
            concentration=Product.Concentration.EDP,
            gender=Product.Gender.MALE,
            volume_ml=100,
            price=Decimal(price),
            stock=stock,
        )

    def _order(self, items):
        return services.create_order(
            customer=self.user,
            items=items,
            address=self.address,
            shipping_service="SEDEX",
            shipping_cost=Decimal("25.00"),
        )

    def test_create_order_reserves_stock_and_totals(self):
        order = self._order({self.p1.pk: 2})
        self.p1.refresh_from_db()
        self.assertEqual(self.p1.stock, 3)
        self.assertEqual(order.subtotal, Decimal("1500.00"))
        self.assertEqual(order.total, Decimal("1525.00"))
        self.assertEqual(order.status, Order.Status.PENDING_PAYMENT)
        self.assertEqual(StockMovement.objects.filter(order=order).count(), 1)

    def test_insufficient_stock_rolls_back_everything(self):
        with self.assertRaises(services.OrderError):
            self._order({self.p1.pk: 1, self.p2.pk: 2})
        self.p1.refresh_from_db()
        self.assertEqual(self.p1.stock, 5)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(StockMovement.objects.count(), 0)

    def test_cancel_restores_stock_and_is_idempotent(self):
        order = self._order({self.p1.pk: 2})
        services.release_order(order)
        services.release_order(order)
        self.p1.refresh_from_db()
        self.assertEqual(self.p1.stock, 5)

    def test_expire_pending_orders(self):
        order = self._order({self.p1.pk: 2})
        Order.objects.filter(pk=order.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(services.expire_pending_orders(), 1)
        order.refresh_from_db()
        self.p1.refresh_from_db()
        self.assertEqual(order.status, Order.Status.EXPIRED)
        self.assertEqual(self.p1.stock, 5)

    def test_paid_order_is_not_expired(self):
        order = self._order({self.p1.pk: 1})
        services.mark_paid(order, payment_id="123")
        self.assertEqual(services.expire_pending_orders(), 0)

    def test_shipping_requires_tracking_code(self):
        order = self._order({self.p1.pk: 1})
        services.mark_paid(order)
        with self.assertRaises(services.OrderError):
            services.mark_shipped(order, "")
        shipped = services.mark_shipped(order, "BR123456789BR")
        self.assertEqual(shipped.status, Order.Status.SHIPPED)

    def test_shipped_order_cannot_be_canceled(self):
        order = self._order({self.p1.pk: 1})
        services.mark_paid(order)
        services.mark_shipped(order, "BR123456789BR")
        with self.assertRaises(services.OrderError):
            services.release_order(order)


class ExpireOrdersMiddlewareTests(TestCase):
    def test_visit_expires_overdue_order_once_per_interval(self):
        from django.core.cache import cache
        from django.test import RequestFactory

        from apps.payments.tests import make_order

        from .middleware import ExpireOrdersMiddleware

        cache.clear()
        order, product = make_order()
        Order.objects.filter(pk=order.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        middleware = ExpireOrdersMiddleware(lambda request: "ok")

        self.assertEqual(middleware(RequestFactory().get("/")), "ok")
        order.refresh_from_db()
        product.refresh_from_db()
        self.assertEqual(order.status, Order.Status.EXPIRED)
        self.assertEqual(product.stock, 5)

        # Dentro do intervalo, não roda de novo: a trava continua no cache.
        self.assertFalse(cache.add("orders:expire-pending", 1, 300))
        cache.clear()
