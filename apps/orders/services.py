"""Regras de negócio dos pedidos.

Toda mudança de estado e de estoque passa por aqui (e não direto pelos models),
para que checkout, webhooks do Mercado Pago e painel admin sigam as mesmas regras.
"""
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.catalog.models import Product
from apps.inventory.models import StockMovement
from apps.inventory.services import InsufficientStock, apply_movement

from . import emails
from .models import Order, OrderItem

S = Order.Status


class OrderError(Exception):
    """Erro de regra de negócio, com mensagem pronta para mostrar ao usuário."""


@transaction.atomic
def create_order(*, customer, items, address, shipping_service, shipping_cost, payment_method="", shipping_days=None):
    """Cria o pedido e reserva o estoque de forma atômica.

    items: dict {product_id: quantidade}
    address: customers.Address escolhido no checkout
    Se qualquer item falhar, nada é gravado.
    """
    if not items:
        raise OrderError("O carrinho está vazio.")
    if any(qty < 1 for qty in items.values()):
        raise OrderError("Quantidade inválida.")

    product_ids = sorted(items)
    products = {
        p.pk: p
        for p in Product.objects.select_for_update(of=("self",)).select_related("brand").filter(pk__in=product_ids).order_by("pk")
    }
    if len(products) != len(product_ids):
        raise OrderError("Um dos produtos não existe mais.")

    order = Order.objects.create(
        customer=customer,
        payment_method=payment_method,
        shipping_service=shipping_service,
        shipping_days=shipping_days,
        shipping_cost=shipping_cost,
        ship_recipient=address.recipient,
        ship_zip_code=address.zip_code,
        ship_street=address.street,
        ship_number=address.number,
        ship_complement=address.complement,
        ship_neighborhood=address.neighborhood,
        ship_city=address.city,
        ship_state=address.state,
        expires_at=timezone.now() + timedelta(minutes=settings.PENDING_ORDER_TTL_MINUTES),
    )

    subtotal = Decimal("0")
    for pid in product_ids:
        product, qty = products[pid], items[pid]
        if not product.is_active:
            raise OrderError(f"{product} não está mais disponível.")
        try:
            apply_movement(product, -qty, StockMovement.Reason.ORDER_RESERVED, order=order)
        except InsufficientStock:
            raise OrderError(f"Estoque insuficiente para {product} (disponível: {product.stock}).")
        OrderItem.objects.create(
            order=order, product=product, product_name=str(product), unit_price=product.price, quantity=qty
        )
        subtotal += product.price * qty

    order.subtotal = subtotal
    order.total = subtotal + Decimal(shipping_cost)
    order.save(update_fields=["subtotal", "total", "updated_at"])
    return order


def _locked(order):
    return Order.objects.select_for_update().get(pk=order.pk)


def _transition(order, to, allowed_from, **fields):
    order = _locked(order)
    if order.status not in allowed_from:
        raise OrderError(
            f"Pedido {order.code}: não é possível ir de “{order.get_status_display()}” para “{S(to).label}”."
        )
    order.status = to
    for name, value in fields.items():
        setattr(order, name, value)
    order.save()
    return order


@transaction.atomic
def mark_paid(order, *, payment_id="", payment_method="", payment_status="approved"):
    order = _transition(
        order,
        S.PAID,
        {S.PENDING_PAYMENT},
        payment_id=payment_id,
        payment_method=payment_method or order.payment_method,
        payment_status=payment_status,
        paid_at=timezone.now(),
        expires_at=None,
    )
    transaction.on_commit(lambda: emails.send_order_email(order, "paid"))
    return order


@transaction.atomic
def mark_preparing(order):
    return _transition(order, S.PREPARING, {S.PAID})


@transaction.atomic
def mark_shipped(order, tracking_code):
    if not tracking_code:
        raise OrderError("Informe o código de rastreio antes de marcar como enviado.")
    order = _transition(
        order, S.SHIPPED, {S.PAID, S.PREPARING}, tracking_code=tracking_code, shipped_at=timezone.now()
    )
    transaction.on_commit(lambda: emails.send_order_email(order, "shipped"))
    return order


@transaction.atomic
def mark_delivered(order):
    return _transition(order, S.DELIVERED, {S.SHIPPED})


@transaction.atomic
def release_order(order, status=S.CANCELED):
    """Cancela (ou expira) o pedido e devolve os itens ao estoque.

    Idempotente: pedidos já cancelados/expirados são devolvidos sem alteração.
    Atenção: pedidos já pagos precisam de estorno no Mercado Pago, que será
    tratado na etapa de pagamento.
    """
    if status not in (S.CANCELED, S.EXPIRED):
        raise ValueError("status deve ser CANCELED ou EXPIRED")
    order = _locked(order)
    if order.status in (S.CANCELED, S.EXPIRED):
        return order
    if order.status in (S.SHIPPED, S.DELIVERED):
        raise OrderError(f"Pedido {order.code} já foi enviado e não pode ser cancelado.")

    items = list(order.items.select_related("product"))
    locked = {
        p.pk: p for p in Product.objects.select_for_update().filter(pk__in=[i.product_id for i in items]).order_by("pk")
    }
    for item in items:
        apply_movement(locked[item.product_id], item.quantity, StockMovement.Reason.ORDER_RELEASED, order=order)

    order.status = status
    order.expires_at = None
    order.save(update_fields=["status", "expires_at", "updated_at"])
    return order


def expire_pending_orders(now=None):
    """Expira pedidos não pagos vencidos e devolve o estoque. Retorna quantos expiraram."""
    now = now or timezone.now()
    due = Order.objects.filter(status=S.PENDING_PAYMENT, expires_at__lte=now)
    count = 0
    for order in due:
        release_order(order, status=S.EXPIRED)
        count += 1
    return count
