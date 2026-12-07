from django.conf import settings
from django.db import models


class StockMovement(models.Model):
    """Histórico imutável de toda alteração de estoque."""

    class Reason(models.TextChoices):
        INITIAL = "initial", "Estoque inicial"
        ADJUSTMENT = "adjustment", "Ajuste manual"
        ORDER_RESERVED = "order_reserved", "Reservado por pedido"
        ORDER_RELEASED = "order_released", "Devolvido (pedido cancelado/expirado)"

    product = models.ForeignKey("catalog.Product", on_delete=models.PROTECT, related_name="movements")
    quantity = models.IntegerField("quantidade", help_text="Positivo = entrada, negativo = saída.")
    reason = models.CharField("motivo", max_length=20, choices=Reason.choices)
    note = models.CharField("observação", max_length=200, blank=True)
    order = models.ForeignKey("orders.Order", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "movimentação de estoque"
        verbose_name_plural = "movimentações de estoque"
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.product_id}: {self.quantity:+d} ({self.get_reason_display()})"
