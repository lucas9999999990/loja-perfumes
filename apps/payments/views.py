import hashlib
import hmac
import json
import logging

from django.conf import settings
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.orders.models import Order

from . import client, services

log = logging.getLogger(__name__)


def _signature_ok(request, data_id):
    """Valida o cabeçalho x-signature do Mercado Pago (HMAC-SHA256)."""
    secret = settings.MERCADOPAGO_WEBHOOK_SECRET
    if not secret:
        return settings.DEBUG  # sem segredo, só aceitamos em desenvolvimento
    header = request.headers.get("x-signature", "")
    parts = dict(item.split("=", 1) for item in header.split(",") if "=" in item)
    ts, received = parts.get("ts", "").strip(), parts.get("v1", "").strip()
    if not ts or not received:
        return False
    manifest = ""
    if data_id:
        manifest += f"id:{data_id};"
    request_id = request.headers.get("x-request-id", "")
    if request_id:
        manifest += f"request-id:{request_id};"
    manifest += f"ts:{ts};"
    expected = hmac.new(secret.encode(), manifest.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, received)


@csrf_exempt
@require_POST
def webhook(request):
    try:
        body = json.loads(request.body or b"{}")
    except ValueError:
        body = {}
    if not isinstance(body, dict):
        body = {}
    data_id = str(request.GET.get("data.id") or (body.get("data") or {}).get("id") or "").lower()

    if not _signature_ok(request, data_id):
        log.warning("Webhook do Mercado Pago com assinatura inválida")
        return HttpResponse(status=403)

    kind = request.GET.get("type") or request.GET.get("topic") or body.get("type") or ""
    if kind != "payment" or not data_id:
        return HttpResponse(status=200)

    try:
        payment = client.get_payment(data_id)
    except client.MercadoPagoError as exc:
        if exc.status == 404:  # notificação de teste do painel
            return HttpResponse(status=200)
        return HttpResponse(status=502)  # o Mercado Pago tenta de novo depois

    order = Order.objects.filter(code=payment.get("external_reference", "")).first()
    if order:
        services.apply_payment(order, payment)
    return HttpResponse(status=200)
