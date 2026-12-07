from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from .models import Product


class StaticSitemap(Sitemap):
    priority = 0.6
    changefreq = "daily"

    def items(self):
        return ["catalog:home", "catalog:product_list"]

    def location(self, item):
        return reverse(item)


class ProductSitemap(Sitemap):
    priority = 0.8
    changefreq = "weekly"

    def items(self):
        return Product.objects.filter(is_active=True).order_by("pk")

    def lastmod(self, obj):
        return obj.updated_at
