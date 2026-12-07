"""Leitura segura dos filtros da URL e aplicação no queryset.

Valores inválidos são simplesmente ignorados (nunca geram erro 500).
"""
from decimal import Decimal, InvalidOperation

from django.db.models import Q

from .models import Product

SORTS = {
    "novos": ("Mais recentes", ("-created_at", "-id")),
    "menor-preco": ("Menor preço", ("price", "name")),
    "maior-preco": ("Maior preço", ("-price", "name")),
    "nome": ("Nome (A–Z)", ("brand__name", "name")),
}
DEFAULT_SORT = "novos"
MAX_PRICE = Decimal("99999999.99")


def _decimal(raw):
    raw = (raw or "").strip().replace(",", ".")
    if not raw:
        return None
    try:
        value = Decimal(raw)
    except InvalidOperation:
        return None
    if not value.is_finite() or value < 0:
        return None
    return min(value, MAX_PRICE)


def parse_filters(params, *, brand_slugs, volumes):
    sort = params.get("ordem", DEFAULT_SORT)
    return {
        "q": params.get("q", "").strip()[:80],
        "marca": [s for s in params.getlist("marca") if s in brand_slugs],
        "publico": [v for v in params.getlist("publico") if v in Product.Gender.values],
        "concentracao": [v for v in params.getlist("concentracao") if v in Product.Concentration.values],
        "volume": [int(v) for v in params.getlist("volume") if v.isascii() and v.isdigit() and int(v) in volumes],
        "preco_min": _decimal(params.get("preco_min")),
        "preco_max": _decimal(params.get("preco_max")),
        "disponivel": params.get("disponivel") == "1",
        "ordem": sort if sort in SORTS else DEFAULT_SORT,
    }


def apply_filters(queryset, f):
    for term in f["q"].split():
        queryset = queryset.filter(
            Q(name__icontains=term)
            | Q(brand__name__icontains=term)
            | Q(description__icontains=term)
            | Q(olfactory_notes__icontains=term)
            | Q(sku__icontains=term)
        )
    if f["marca"]:
        queryset = queryset.filter(brand__slug__in=f["marca"])
    if f["publico"]:
        queryset = queryset.filter(gender__in=f["publico"])
    if f["concentracao"]:
        queryset = queryset.filter(concentration__in=f["concentracao"])
    if f["volume"]:
        queryset = queryset.filter(volume_ml__in=f["volume"])
    if f["preco_min"] is not None:
        queryset = queryset.filter(price__gte=f["preco_min"])
    if f["preco_max"] is not None:
        queryset = queryset.filter(price__lte=f["preco_max"])
    if f["disponivel"]:
        queryset = queryset.filter(stock__gt=0)
    return queryset.order_by(*SORTS[f["ordem"]][1])
