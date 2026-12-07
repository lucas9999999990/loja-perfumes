from django.conf import settings
from django.contrib import admin
from django.utils.html import format_html

from apps.inventory.models import StockMovement

from .models import Brand, Product, ProductImage


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1
    fields = ("image", "alt_text", "position")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("thumb", "name", "brand", "volume_ml", "concentration", "price", "stock", "stock_status", "is_active")
    list_editable = ("price", "stock", "is_active")
    list_filter = ("is_active", "brand", "gender", "concentration")
    search_fields = ("name", "sku", "brand__name")
    list_select_related = ("brand",)
    prepopulated_fields = {"slug": ("name", "volume_ml")}
    inlines = [ProductImageInline]
    fieldsets = (
        (None, {"fields": ("brand", "name", "slug", "sku", "is_active")}),
        ("Perfume", {"fields": ("concentration", "gender", "volume_ml", "description", "olfactory_notes")}),
        ("Preço e estoque", {"fields": ("price", "stock")}),
        ("Embalagem (cálculo de frete)", {"fields": ("weight_g", "length_cm", "width_cm", "height_cm")}),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("images")

    @admin.display(description="Foto")
    def thumb(self, obj):
        img = obj.cover_image
        if not img:
            return "—"
        return format_html('<img src="{}" alt="" style="width:48px;height:48px;object-fit:contain">', img.image.url)

    @admin.display(description="Situação")
    def stock_status(self, obj):
        if obj.stock == 0:
            return format_html('<b style="color:#b00020">Sem estoque</b>')
        if obj.stock <= settings.LOW_STOCK_THRESHOLD:
            return format_html('<b style="color:#b26a00">Baixo</b>')
        return "OK"

    def save_model(self, request, obj, form, change):
        """Registra no histórico qualquer alteração manual de estoque."""
        old_stock = Product.objects.get(pk=obj.pk).stock if change else 0
        super().save_model(request, obj, form, change)
        delta = obj.stock - old_stock
        if delta:
            StockMovement.objects.create(
                product=obj,
                quantity=delta,
                reason=StockMovement.Reason.ADJUSTMENT if change else StockMovement.Reason.INITIAL,
                created_by=request.user,
            )
