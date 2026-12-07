from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils.text import slugify

from .models import Brand, Product

P = Product


def make_product(brand, name, price, *, stock=5, gender=P.Gender.MALE, conc=P.Concentration.EDP,
                 volume=100, active=True, notes=""):
    slug = slugify(f"{name}-{volume}")
    return Product.objects.create(
        brand=brand, name=name, slug=slug, sku=f"SKU-{slug}", price=Decimal(price), stock=stock,
        gender=gender, concentration=conc, volume_ml=volume, is_active=active, olfactory_notes=notes,
    )


class StorefrontTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        dior = Brand.objects.create(name="Dior")
        chanel = Brand.objects.create(name="Chanel")
        cls.sauvage = make_product(dior, "Sauvage", "750.00", notes="Topo: bergamota")
        cls.bleu = make_product(chanel, "Bleu", "900.00", stock=0, conc=P.Concentration.EDT, volume=50)
        cls.coco = make_product(chanel, "Coco Mademoiselle", "1200.00", stock=3, gender=P.Gender.FEMALE)
        cls.hidden = make_product(dior, "Oculto", "100.00", active=False)
        cls.list_url = reverse("catalog:product_list")

    def names(self, params=None):
        response = self.client.get(self.list_url, params or {})
        self.assertEqual(response.status_code, 200)
        return [p.name for p in response.context["products"]]

    def test_list_shows_only_active_products(self):
        self.assertCountEqual(self.names(), ["Sauvage", "Bleu", "Coco Mademoiselle"])

    def test_filter_by_brand(self):
        self.assertCountEqual(self.names({"marca": "chanel"}), ["Bleu", "Coco Mademoiselle"])

    def test_filter_by_gender_concentration_and_volume(self):
        self.assertEqual(self.names({"publico": "feminino"}), ["Coco Mademoiselle"])
        self.assertEqual(self.names({"concentracao": "edt"}), ["Bleu"])
        self.assertEqual(self.names({"volume": "50"}), ["Bleu"])

    def test_filter_by_price_range_accepts_comma(self):
        self.assertCountEqual(self.names({"preco_min": "800"}), ["Bleu", "Coco Mademoiselle"])
        self.assertEqual(self.names({"preco_min": "800,50", "preco_max": "1000"}), ["Bleu"])

    def test_only_in_stock(self):
        self.assertCountEqual(self.names({"disponivel": "1"}), ["Sauvage", "Coco Mademoiselle"])

    def test_search_matches_name_brand_and_notes(self):
        self.assertEqual(self.names({"q": "bergamota"}), ["Sauvage"])
        self.assertCountEqual(self.names({"q": "chanel"}), ["Bleu", "Coco Mademoiselle"])
        self.assertEqual(self.names({"q": "chanel bleu"}), ["Bleu"])

    def test_sorting_by_price(self):
        self.assertEqual(self.names({"ordem": "menor-preco"}), ["Sauvage", "Bleu", "Coco Mademoiselle"])
        self.assertEqual(self.names({"ordem": "maior-preco"}), ["Coco Mademoiselle", "Bleu", "Sauvage"])

    def test_invalid_params_are_ignored(self):
        params = {"preco_min": "abc", "preco_max": "NaN", "volume": "x", "marca": "inexistente",
                  "ordem": "hack", "publico": "zzz", "concentracao": "??"}
        self.assertCountEqual(self.names(params), ["Sauvage", "Bleu", "Coco Mademoiselle"])

    def test_pagination(self):
        brand = Brand.objects.get(name="Dior")
        for i in range(12):
            make_product(brand, f"Extra {i}", "50.00", volume=30 + i)
        response = self.client.get(self.list_url, {"page": 2})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["products"]), 3)  # 15 ativos: 12 + 3
        self.assertEqual(self.client.get(self.list_url, {"page": 999}).status_code, 404)

    def test_product_detail(self):
        response = self.client.get(self.sauvage.get_absolute_url())
        self.assertContains(response, "R$ 750,00")
        self.assertContains(response, "application/ld+json")
        self.assertContains(response, "bergamota")

    def test_inactive_product_is_404(self):
        self.assertEqual(self.client.get(self.hidden.get_absolute_url()).status_code, 404)

    def test_out_of_stock_detail_says_so(self):
        self.assertContains(self.client.get(self.bleu.get_absolute_url()), "Produto esgotado")

    def test_home_loads_and_hides_inactive(self):
        response = self.client.get(reverse("catalog:home"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Oculto")

    def test_sitemap_and_robots(self):
        sitemap = self.client.get("/sitemap.xml")
        self.assertContains(sitemap, self.sauvage.get_absolute_url())
        self.assertNotContains(sitemap, self.hidden.get_absolute_url())
        self.assertContains(self.client.get("/robots.txt"), "Disallow: /painel/")
