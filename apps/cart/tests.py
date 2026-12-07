from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.catalog.models import Brand, Product


class CartTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        brand = Brand.objects.create(name="Dior")
        kw = dict(brand=brand, concentration="edp", gender="masculino", volume_ml=100, price=Decimal("750.00"))
        cls.product = Product.objects.create(name="Sauvage", slug="sauvage-100", sku="S1", stock=3, **kw)
        cls.empty = Product.objects.create(name="Esgotado", slug="esgotado-100", sku="S2", stock=0, **kw)

    def qty(self):
        return self.client.session.get("cart", {}).get(str(self.product.pk))

    def test_add_is_limited_to_stock(self):
        self.client.post(reverse("cart:add", args=[self.product.pk]), {"quantity": 10})
        self.assertEqual(self.qty(), 3)

    def test_out_of_stock_cannot_be_added(self):
        self.client.post(reverse("cart:add", args=[self.empty.pk]), {"quantity": 1})
        self.assertNotIn(str(self.empty.pk), self.client.session.get("cart", {}))

    def test_update_and_remove(self):
        self.client.post(reverse("cart:add", args=[self.product.pk]), {"quantity": 1})
        self.client.post(reverse("cart:update", args=[self.product.pk]), {"quantity": 2})
        self.assertEqual(self.qty(), 2)
        self.client.post(reverse("cart:remove", args=[self.product.pk]))
        self.assertIsNone(self.qty())

    def test_cart_page_shows_total(self):
        self.client.post(reverse("cart:add", args=[self.product.pk]), {"quantity": 2})
        self.assertContains(self.client.get(reverse("cart:detail")), "R$ 1.500,00")

    def test_get_is_not_allowed_to_add(self):
        self.assertEqual(self.client.get(reverse("cart:add", args=[self.product.pk])).status_code, 405)
