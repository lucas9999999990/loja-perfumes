"""Cotação de frete pela API do Melhor Envio."""
import hashlib
import json
import logging
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

import requests
from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)
CACHE_SECONDS = 600


class ShippingError(Exception):
    """Mensagem já pronta para mostrar ao cliente."""


@dataclass(frozen=True)
class ShippingOption:
    id: str
    name: str
    company: str
    price: Decimal
    days: int

    @property
    def label(self):
        return f"{self.company} {self.name}".strip()


def _base_url():
    return "https://sandbox.melhorenvio.com.br" if settings.MELHOR_ENVIO_SANDBOX else "https://melhorenvio.com.br"


def _fake_options():
    return [
        ShippingOption("1", "PAC (teste)", "Correios", Decimal("25.00"), 8),
        ShippingOption("2", "SEDEX (teste)", "Correios", Decimal("45.00"), 3),
    ]


def quote(zip_code, lines):
    """lines: itens do carrinho (cada um com .product e .quantity). Retorna opções ordenadas por preço."""
    zip_code = re.sub(r"\D", "", zip_code or "")
    if len(zip_code) != 8:
        raise ShippingError("CEP inválido.")
    if settings.SHIPPING_FAKE:
        return _fake_options()
    if not settings.MELHOR_ENVIO_TOKEN or not settings.STORE_ORIGIN_ZIP:
        raise ShippingError("Cálculo de frete indisponível no momento.")

    products = [
        {
            "id": str(line.product.pk),
            "width": line.product.width_cm,
            "height": line.product.height_cm,
            "length": line.product.length_cm,
            "weight": round(line.product.weight_g / 1000, 3),
            "insurance_value": float(line.product.price),
            "quantity": line.quantity,
        }
        for line in lines
    ]
    payload = {
        "from": {"postal_code": settings.STORE_ORIGIN_ZIP},
        "to": {"postal_code": zip_code},
        "products": products,
        "options": {"receipt": False, "own_hand": False, "collect": False},
    }
    key = "shipping:" + hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    cached = cache.get(key)
    if cached is not None:
        return cached

    headers = {
        "Authorization": f"Bearer {settings.MELHOR_ENVIO_TOKEN}",
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": f"{settings.STORE_NAME} ({settings.MELHOR_ENVIO_CONTACT_EMAIL})",
    }
    try:
        response = requests.post(
            f"{_base_url()}/api/v2/me/shipment/calculate", json=payload, headers=headers, timeout=15
        )
    except requests.RequestException as exc:
        log.warning("Melhor Envio fora do ar: %s", exc)
        raise ShippingError("Não foi possível calcular o frete agora. Tente novamente.") from exc
    if response.status_code != 200:
        log.warning("Melhor Envio %s: %s", response.status_code, response.text[:500])
        raise ShippingError("Não foi possível calcular o frete para este CEP.")
    try:
        data = response.json()
    except ValueError as exc:
        raise ShippingError("Resposta inválida do serviço de frete.") from exc
    if not isinstance(data, list):
        log.warning("Melhor Envio resposta inesperada: %s", str(data)[:500])
        raise ShippingError("Não foi possível calcular o frete para este CEP.")

    options = parse_options(data)
    if not options:
        raise ShippingError("Nenhuma opção de entrega disponível para este CEP.")
    cache.set(key, options, CACHE_SECONDS)
    return options


def parse_options(data):
    allowed = set(settings.SHIPPING_ALLOWED_SERVICES)
    options = []
    for item in data:
        if not isinstance(item, dict) or item.get("error"):
            continue
        service_id = str(item.get("id", ""))
        if allowed and service_id not in allowed:
            continue
        raw_price = item.get("custom_price") or item.get("price")
        try:
            price = Decimal(str(raw_price)).quantize(Decimal("0.01"))
        except (InvalidOperation, TypeError):
            continue
        days = item.get("custom_delivery_time") or item.get("delivery_time") or 0
        try:
            days = int(days) + settings.SHIPPING_HANDLING_DAYS
        except (TypeError, ValueError):
            days = settings.SHIPPING_HANDLING_DAYS
        company = (item.get("company") or {}).get("name", "")
        options.append(ShippingOption(service_id, str(item.get("name", "")), company, price, days))
    return sorted(options, key=lambda o: o.price)
