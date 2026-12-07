from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.catalog.models import Product
from apps.utils import safe_next

from .cart import Cart


def _quantity(request):
    try:
        return max(1, int(request.POST.get("quantity", 1)))
    except (TypeError, ValueError):
        return 1


def detail(request):
    cart = Cart(request)
    return render(request, "cart/detail.html", {"lines": cart.lines(), "subtotal": cart.subtotal, "has_problems": bool(cart.problems)})


@require_POST
def add(request, product_id):
    product = get_object_or_404(Product, pk=product_id, is_active=True)
    cart = Cart(request)
    wanted = _quantity(request)
    if not product.in_stock:
        messages.error(request, f"{product.name} está esgotado.")
    else:
        before = cart.quantity_of(product.pk)
        cart.add(product, wanted)
        if cart.quantity_of(product.pk) < before + wanted:
            messages.warning(request, f"Limitamos a {cart.quantity_of(product.pk)} unidade(s), o máximo disponível.")
        else:
            messages.success(request, f"{product.name} foi adicionado ao carrinho.")
    return redirect(safe_next(request, reverse("cart:detail")))


@require_POST
def update(request, product_id):
    product = get_object_or_404(Product, pk=product_id, is_active=True)
    cart = Cart(request)
    cart.set(product, int(request.POST.get("quantity") or 0) if request.POST.get("quantity", "").isdigit() else cart.quantity_of(product.pk))
    return redirect("cart:detail")


@require_POST
def remove(request, product_id):
    Cart(request).remove(product_id)
    messages.info(request, "Item removido do carrinho.")
    return redirect("cart:detail")
