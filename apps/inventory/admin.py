from django.contrib import admin

from .models import StockMovement


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    """Somente leitura: serve como trilha de auditoria."""

    list_display = ("created_at", "product", "quantity", "reason", "order", "created_by")
    list_filter = ("reason",)
    search_fields = ("product__name", "product__sku", "order__code")
    date_hierarchy = "created_at"
    list_select_related = ("product", "product__brand", "order", "created_by")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
