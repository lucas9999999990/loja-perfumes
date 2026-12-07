import secrets

from django.conf import settings
from django.db import models


def generate_order_code():
    return secrets.token_hex(5).upper()


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING_PAYMENT = "pending_payment", "Aguardando pagamento"
        PAID = "paid", "Pago"
        PREPARING = "preparing", "Em separação"
        SHIPPED = "shipped", "Enviado"
        DELIVERED = "delivered", "Entregue"
        CANCELED = "canceled", "Cancelado"
        EXPIRED = "expired", "Expirado"

    class PaymentMethod(models.TextChoices):
        PIX = "pix", "Pix"
        CREDIT_CARD = "credit_card", "Cartão de crédito"
        BOLETO = "boleto", "Boleto"

    code = models.CharField("número", max_length=12, unique=True, editable=False)
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders", verbose_name="cliente"
    )
    status = models.CharField("status", max_length=20, choices=Status.choices, default=Status.PENDING_PAYMENT)

    subtotal = models.DecimalField("subtotal (R$)", max_digits=10, decimal_places=2, default=0)
    shipping_cost = models.DecimalField("frete (R$)", max_digits=10, decimal_places=2, default=0)
    total = models.DecimalField("total (R$)", max_digits=10, decimal_places=2, default=0)

    # Pagamento (preenchido na integração com o Mercado Pago)
    payment_method = models.CharField("forma de pagamento", max_length=15, choices=PaymentMethod.choices, blank=True)
    payment_id = models.CharField("ID do pagamento", max_length=64, blank=True)
    paid_at = models.DateTimeField("pago em", null=True, blank=True)
    payment_status = models.CharField("situação no Mercado Pago", max_length=30, blank=True)
    # Dados para o cliente pagar (código Pix, link do boleto etc.) e detalhe de recusa
    payment_data = models.JSONField("dados do pagamento", default=dict, blank=True)

    # Envio
    shipping_service = models.CharField("serviço de envio", max_length=60, blank=True)
    shipping_days = models.PositiveSmallIntegerField("prazo estimado (dias úteis)", null=True, blank=True)
    tracking_code = models.CharField("código de rastreio", max_length=40, blank=True)
    shipped_at = models.DateTimeField("enviado em", null=True, blank=True)

    # Endereço de entrega copiado no momento da compra (não muda se o cliente editar o cadastro)
    ship_recipient = models.CharField("destinatário", max_length=120)
    ship_zip_code = models.CharField("CEP", max_length=8)
    ship_street = models.CharField("rua", max_length=160)
    ship_number = models.CharField("número", max_length=20)
    ship_complement = models.CharField("complemento", max_length=80, blank=True)
    ship_neighborhood = models.CharField("bairro", max_length=80)
    ship_city = models.CharField("cidade", max_length=80)
    ship_state = models.CharField("UF", max_length=2)

    expires_at = models.DateTimeField("expira em", null=True, blank=True)
    created_at = models.DateTimeField("criado em", auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "pedido"
        verbose_name_plural = "pedidos"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "expires_at"])]

    def __str__(self):
        return f"Pedido {self.code}"

    def save(self, *args, **kwargs):
        if not self.code:
            code = generate_order_code()
            while Order.objects.filter(code=code).exists():
                code = generate_order_code()
            self.code = code
        super().save(*args, **kwargs)


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("catalog.Product", on_delete=models.PROTECT, related_name="+")
    product_name = models.CharField("produto", max_length=220)  # cópia do nome na hora da compra
    unit_price = models.DecimalField("preço unitário (R$)", max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField("quantidade")

    class Meta:
        verbose_name = "item do pedido"
        verbose_name_plural = "itens do pedido"
        constraints = [models.UniqueConstraint(fields=["order", "product"], name="unique_product_per_order")]

    def __str__(self):
        return f"{self.quantity}x {self.product_name}"

    @property
    def subtotal(self):
        return self.unit_price * self.quantity
