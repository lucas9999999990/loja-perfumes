from decimal import Decimal

from django import template

register = template.Library()


@register.filter
def brl(value):
    """1234.5 -> 'R$ 1.234,50'"""
    try:
        amount = Decimal(value).quantize(Decimal("0.01"))
    except Exception:
        return ""
    text = f"{amount:,.2f}"
    return "R$ " + text.replace(",", "X").replace(".", ",").replace("X", ".")


@register.simple_tag(takes_context=True)
def url_replace(context, **kwargs):
    """Mantém os filtros atuais da URL e troca/remove só os parâmetros informados."""
    query = context["request"].GET.copy()
    for key, value in kwargs.items():
        if value is None:
            query.pop(key, None)
        else:
            query[key] = str(value)
    encoded = query.urlencode()
    return "?" + encoded if encoded else "?"
