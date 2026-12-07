from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils.text import slugify


class Brand(models.Model):
    name = models.CharField("nome", max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True)

    class Meta:
        verbose_name = "marca"
        verbose_name_plural = "marcas"
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class Product(models.Model):
    class Concentration(models.TextChoices):
        EXTRAIT = "extrait", "Extrait de Parfum"
        PARFUM = "parfum", "Parfum"
        EDP = "edp", "Eau de Parfum"
        EDT = "edt", "Eau de Toilette"
        EDC = "edc", "Eau de Cologne"

    class Gender(models.TextChoices):
        MALE = "masculino", "Masculino"
        FEMALE = "feminino", "Feminino"
        UNISEX = "unissex", "Unissex"

    brand = models.ForeignKey(Brand, on_delete=models.PROTECT, related_name="products", verbose_name="marca")
    name = models.CharField("nome", max_length=160)
    slug = models.SlugField(max_length=180, unique=True)
    sku = models.CharField("SKU", max_length=40, unique=True)
    description = models.TextField("descrição", blank=True)
    olfactory_notes = models.TextField(
        "notas olfativas", blank=True, help_text="Ex.: Topo: bergamota. Coração: lavanda. Fundo: âmbar."
    )
    concentration = models.CharField("concentração", max_length=10, choices=Concentration.choices)
    gender = models.CharField("público", max_length=10, choices=Gender.choices)
    volume_ml = models.PositiveSmallIntegerField("volume (ml)")
    price = models.DecimalField(
        "preço (R$)", max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    stock = models.PositiveIntegerField("estoque", default=0)

    # Dados de embalagem usados na cotação de frete
    weight_g = models.PositiveIntegerField("peso com embalagem (g)", default=400)
    length_cm = models.PositiveSmallIntegerField("comprimento (cm)", default=20)
    width_cm = models.PositiveSmallIntegerField("largura (cm)", default=15)
    height_cm = models.PositiveSmallIntegerField("altura (cm)", default=10)

    is_active = models.BooleanField("visível na loja", default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "produto"
        verbose_name_plural = "produtos"
        ordering = ["brand__name", "name", "volume_ml"]
        indexes = [models.Index(fields=["is_active", "price"])]

    def __str__(self):
        return f"{self.brand.name} {self.name} {self.volume_ml}ml"

    def get_absolute_url(self):
        return reverse("catalog:product_detail", kwargs={"slug": self.slug})

    @property
    def in_stock(self):
        return self.stock > 0

    @property
    def low_stock(self):
        return 0 < self.stock <= settings.LOW_STOCK_THRESHOLD

    @property
    def cover_image(self):
        """Primeira foto (menor ordem). Usa o prefetch quando disponível."""
        return next(iter(self.images.all()), None)


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField("foto", upload_to="products/%Y/%m")
    alt_text = models.CharField("texto alternativo", max_length=160, blank=True)
    position = models.PositiveSmallIntegerField("ordem", default=0, help_text="A menor ordem é a foto de capa.")

    class Meta:
        verbose_name = "foto"
        verbose_name_plural = "fotos"
        ordering = ["position", "id"]

    def __str__(self):
        return f"Foto de {self.product_id}"
