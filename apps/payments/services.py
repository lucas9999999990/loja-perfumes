"""Regras de pagamento: criação (Pix, boleto, cartão) e conciliação com o pedido."""
import logging
import secrets
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.orders import services as order_services
from apps.orders.emails import notify_admin
from apps.orders.models import Order

from . import client
from .client import MercadoPagoError

log = logging.getLogger(__name__)
S = Order.Status
M = Order.PaymentMethod

CARD_ERRORS = {
    "cc_rejected_insufficient_amount": "Saldo insuficiente no cartão.",
    "cc_rejected_bad_filled_security_code": "Código de segurança inválido.",
    "cc_rejected_bad_filled_date": "Data de validade inválida.",
    "cc_rejected_bad_filled_other": "Confira os dados do cartão.",
    "cc_rejected_bad_filled_card_number": "Número do cartão inválido.",
    "cc_rejected_call_for_authorize": "Seu banco precisa autorizar este pagamento. Fale com o emissor do cartão.",
    "cc_rejected_high_risk": "Pagamento recusado por segurança. Tente outro cartão ou pague com Pix.",
    "cc_rejected_card_disabled": "Cartão inativo. Ative-o com o emissor ou use outro cartão.",
    "cc_rejected_max_attempts": "Limite de tentativas atingido. Use outro cartão.",
}
CARD_ERROR_DEFAULT = "Pagamento recusado. Tente outro cartão ou outra forma de pagamento."


def friendly_error(status_detail):
    return CARD_ERRORS.get(status_detail or "", CARD_ERROR_DEFAULT)


# ---------------------------------------------------------------- helpers
def _iso(dt):
    """ISO 8601 com fuso no formato que o Mercado Pago pede (-03:00)."""
    text = timezone.localtime(dt).strftime("%Y-%m-%dT%H:%M:%S.000%z")
    return text[:-2] + ":" + text[-2:]


def _payer(order, with_address=False):
    user = order.customer
    parts = order.ship_recipient.split()
    first = user.first_name or (parts[0] if parts else "Cliente")
    last = user.last_name or " ".join(parts[1:]) or first
    payer = {"email": user.email, "first_name": first, "last_name": last}
    if user.cpf:
        payer["identification"] = {"type": "CPF", "number": user.cpf}
    if with_address:
        payer["address"] = {
            "zip_code": order.ship_zip_code,
            "street_name": order.ship_street,
            "street_number": order.ship_number,
            "neighborhood": order.ship_neighborhood,
            "city": order.ship_city,
            "federal_unit": order.ship_state,
        }
    return payer


def _base_payload(order):
    payload = {
        "transaction_amount": float(order.total),
        "description": f"Pedido {order.code} - {settings.STORE_NAME}"[:250],
        "external_reference": order.code,
    }
    if settings.SITE_URL.startswith("https://"):
        payload["notification_url"] = settings.SITE_URL + reverse("payments:webhook")
    return payload


def _method_from(payment):
    ptype = payment.get("payment_type_id")
    if payment.get("payment_method_id") == "pix" or ptype == "bank_transfer":
        return M.PIX
    if ptype == "ticket":
        return M.BOLETO
    if ptype in ("credit_card", "debit_card"):
        return M.CREDIT_CARD
    return ""


def _lock(order):
    return Order.objects.select_for_update().get(pk=order.pk)


# ---------------------------------------------------------------- Pix e boleto
def start_ticket(order, method):
    """Gera o Pix ou o boleto do pedido. Se já existir um válido, reaproveita."""
    if method not in (M.PIX, M.BOLETO):
        raise ValueError("método deve ser pix ou boleto")
    with transaction.atomic():
        order = _lock(order)
        if order.status != S.PENDING_PAYMENT:
            raise order_services.OrderError("Este pedido não aceita mais pagamento.")
        if order.payment_id and order.payment_method == method and order.payment_status in ("pending", "in_process"):
            return order

        now = timezone.now()
        if method == M.PIX:
            expiry, grace = now + timedelta(minutes=settings.PIX_EXPIRATION_MINUTES), timedelta(minutes=5)
            payload = {**_base_payload(order), "payment_method_id": "pix", "payer": _payer(order)}
        else:
            expiry, grace = now + timedelta(days=settings.BOLETO_EXPIRATION_DAYS), timedelta(days=3)
            payload = {**_base_payload(order), "payment_method_id": "bolbradesco", "payer": _payer(order, with_address=True)}
        payload["date_of_expiration"] = _iso(expiry)

        payment = client.create_payment(payload, f"{order.code}:{method}:{secrets.token_hex(4)}")

        if method == M.PIX:
            tx = (payment.get("point_of_interaction") or {}).get("transaction_data") or {}
            data = {
                "qr_code": tx.get("qr_code", ""),
                "qr_code_base64": tx.get("qr_code_base64", ""),
                "ticket_url": tx.get("ticket_url", ""),
                "expires_at": timezone.localtime(expiry).strftime("%d/%m/%Y %H:%M"),
            }
        else:
            data = {
                "boleto_url": (payment.get("transaction_details") or {}).get("external_resource_url", ""),
                "barcode": (payment.get("barcode") or {}).get("content", ""),
                "expires_at": timezone.localtime(expiry).strftime("%d/%m/%Y"),
            }
        order.payment_method = method
        order.payment_id = str(payment.get("id", ""))
        order.payment_status = payment.get("status", "")
        order.payment_data = data
        order.expires_at = expiry + grace
        order.save(update_fields=["payment_method", "payment_id", "payment_status", "payment_data", "expires_at", "updated_at"])
    return order


# ---------------------------------------------------------------- cartão
def pay_card(order, form_data):
    """Cobra no cartão usando o token gerado no navegador (Card Payment Brick)."""
    token = form_data.get("token")
    method_id = form_data.get("payment_method_id")
    if not token or not method_id:
        raise order_services.OrderError("Dados do cartão incompletos.")
    try:
        installments = max(1, int(form_data.get("installments") or 1))
    except (TypeError, ValueError):
        installments = 1

    with transaction.atomic():
        order = _lock(order)
        if order.status != S.PENDING_PAYMENT:
            raise order_services.OrderError("Este pedido não aceita mais pagamento.")
        payer = _payer(order)
        identification = (form_data.get("payer") or {}).get("identification") or {}
        if identification.get("number"):
            payer["identification"] = {"type": identification.get("type", "CPF"), "number": str(identification["number"])}
        payload = {
            **_base_payload(order),
            "token": token,
            "installments": installments,
            "payment_method_id": method_id,
            "payer": payer,
        }
        if form_data.get("issuer_id"):
            try:
                payload["issuer_id"] = int(form_data["issuer_id"])
            except (TypeError, ValueError):
                pass
        payment = client.create_payment(payload, f"{order.code}:card:{token}")
        order.payment_method = M.CREDIT_CARD
        order.payment_id = str(payment.get("id", ""))
        order.payment_status = payment.get("status", "")
        order.payment_data = {"status_detail": payment.get("status_detail", "")}
        order.save(update_fields=["payment_method", "payment_id", "payment_status", "payment_data", "updated_at"])
    apply_payment(order, payment)
    return payment


# ---------------------------------------------------------------- conciliação
def apply_payment(order, payment):
    """Aplica no pedido o que o Mercado Pago informou (webhook, consulta ou retorno do cartão)."""
    if payment.get("external_reference") != order.code:
        log.warning("Pagamento %s não pertence ao pedido %s", payment.get("id"), order.code)
        return order
    status = payment.get("status", "")
    payment_id = str(payment.get("id", ""))
    order = Order.objects.get(pk=order.pk)

    if status == "approved":
        try:
            paid = Decimal(str(payment.get("transaction_amount")))
        except (InvalidOperation, TypeError):
            paid = Decimal("0")
        if paid < order.total:
            notify_admin(
                f"Pagamento com valor menor no pedido {order.code}",
                f"Pagamento {payment_id}: pago R$ {paid}, esperado R$ {order.total}. Pedido NÃO foi marcado como pago.",
            )
            return order
        if order.status == S.PENDING_PAYMENT:
            return order_services.mark_paid(
                order, payment_id=payment_id, payment_method=_method_from(payment), payment_status=status
            )
        if order.status in (S.CANCELED, S.EXPIRED):
            Order.objects.filter(pk=order.pk).update(payment_status=status, payment_id=payment_id)
            notify_admin(
                f"Pagamento aprovado em pedido {order.get_status_display().lower()}: {order.code}",
                f"O pagamento {payment_id} foi aprovado depois do cancelamento/expiração. Estorne no Mercado Pago ou reative o pedido.",
            )
        return order

    current = not order.payment_id or order.payment_id == payment_id
    if not current:
        return order  # tentativa antiga (ex.: cartão recusado antes)
    updates = {"payment_status": status}
    if status in ("rejected", "cancelled") and order.payment_method == M.CREDIT_CARD:
        updates["payment_data"] = {"status_detail": payment.get("status_detail", "")}
    Order.objects.filter(pk=order.pk).update(**updates)
    order.refresh_from_db()
    if status == "cancelled" and order.status == S.PENDING_PAYMENT and order.payment_method in (M.PIX, M.BOLETO):
        return order_services.release_order(order, S.EXPIRED)
    if status in ("refunded", "charged_back"):
        notify_admin(f"Pagamento {status} no pedido {order.code}", f"Pagamento {payment_id} ficou como {status}.")
    return order


def sync_order(order):
    """Consulta o Mercado Pago e concilia (usado como reforço quando o webhook atrasa)."""
    if not order.payment_id:
        return order
    try:
        payment = client.get_payment(order.payment_id)
    except MercadoPagoError:
        return order
    return apply_payment(order, payment)


def cancel_pending_payment(order):
    """Cancela no Mercado Pago um Pix/boleto ainda pendente (melhor esforço)."""
    if order.payment_id and order.payment_method in (M.PIX, M.BOLETO) and order.payment_status in ("pending", "in_process"):
        try:
            client.cancel_payment(order.payment_id)
        except MercadoPagoError:
            log.warning("Não foi possível cancelar o pagamento %s no Mercado Pago", order.payment_id)


DEMO_PREFIX = "DEMO-"


def demo_approve(order):
    """Modo demonstração: aprova o pedido sem cobrança, pelo mesmo caminho de um pagamento real."""
    if not settings.DEMO_PAYMENTS:
        raise order_services.OrderError("Pagamento simulado desativado.")
    with transaction.atomic():
        order = _lock(order)
        if order.status != S.PENDING_PAYMENT:
            raise order_services.OrderError("Este pedido não aceita mais pagamento.")
        return order_services.mark_paid(
            order, payment_id=DEMO_PREFIX + secrets.token_hex(4).upper(), payment_status="approved"
        )


def refund(order):
    if not order.payment_id:
        raise order_services.OrderError("Pedido sem pagamento registrado.")
    if order.payment_id.startswith(DEMO_PREFIX):
        Order.objects.filter(pk=order.pk).update(payment_status="refunded")
        return
    try:
        client.refund_payment(order.payment_id, f"{order.code}:refund")
    except MercadoPagoError as exc:
        raise order_services.OrderError(f"Estorno não concluído: {exc}") from exc
    Order.objects.filter(pk=order.pk).update(payment_status="refunded")
