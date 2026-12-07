"""Cliente enxuto da API do Mercado Pago (somente o que a loja usa)."""
import logging

import requests
from django.conf import settings

log = logging.getLogger(__name__)
API = "https://api.mercadopago.com"
GENERIC_ERROR = "Não foi possível processar o pagamento agora. Tente novamente ou use outra forma de pagamento."


class MercadoPagoError(Exception):
    """A mensagem já é segura para mostrar ao cliente; o detalhe técnico vai para o log."""

    def __init__(self, message=GENERIC_ERROR, status=None, detail=None):
        super().__init__(message)
        self.status = status
        self.detail = detail


def _request(method, path, *, json=None, idempotency_key=None):
    token = settings.MERCADOPAGO_ACCESS_TOKEN
    if not token:
        raise MercadoPagoError("Pagamento indisponível no momento.")
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    if idempotency_key:
        headers["X-Idempotency-Key"] = idempotency_key
    try:
        response = requests.request(method, API + path, json=json, headers=headers, timeout=20)
    except requests.RequestException as exc:
        log.warning("Mercado Pago inacessível (%s %s): %s", method, path, exc)
        raise MercadoPagoError() from exc
    try:
        data = response.json()
    except ValueError:
        data = {}
    if response.status_code >= 400:
        log.warning("Mercado Pago %s %s -> %s: %s", method, path, response.status_code, str(data)[:800])
        raise MercadoPagoError(status=response.status_code, detail=data)
    return data


def create_payment(payload, idempotency_key):
    return _request("POST", "/v1/payments", json=payload, idempotency_key=idempotency_key)


def get_payment(payment_id):
    return _request("GET", f"/v1/payments/{payment_id}")


def cancel_payment(payment_id):
    return _request("PUT", f"/v1/payments/{payment_id}", json={"status": "cancelled"})


def refund_payment(payment_id, idempotency_key):
    return _request("POST", f"/v1/payments/{payment_id}/refunds", json={}, idempotency_key=idempotency_key)
