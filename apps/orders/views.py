import json

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.http import Http404, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from apps.cart.cart import Cart
from apps.customers.models import Address
from apps.payments import services as payment_services
from apps.payments.client import MercadoPagoError
from apps.shipping import client as shipping

from . import emails, services
from .models import Order

PAYMENT_CHOICES = [
    ("pix", "Pix", "Aprovação em instantes"),
    ("credit_card", "Cartão de crédito", "Parcelamento conforme o cartão"),
    ("boleto", "Boleto bancário", "Compensa em até 3 dias úteis após o pagamento"),
]


def _own_order(request, code):
    return get_object_or_404(Order.objects.prefetch_related("items"), code=code, customer=request.user)


# ------------------------------------------------------------------ checkout
@login_required
def checkout(request):
    cart = Cart(request)
    lines = cart.lines()
    if not lines:
        messages.info(request, "Seu carrinho está vazio.")
        return redirect("cart:detail")
    if cart.problems:
        messages.error(request, "Ajuste os itens do carrinho antes de finalizar.")
        return redirect("cart:detail")
    here = reverse("orders:checkout")
    if not request.user.cpf:
        messages.info(request, "Informe seu CPF para continuar.")
        return redirect(f"{reverse('customers:profile')}?next={here}")
    addresses = list(request.user.addresses.all())
    if not addresses:
        messages.info(request, "Cadastre um endereço de entrega para continuar.")
        return redirect(f"{reverse('customers:address_add')}?next={here}")

    if request.method == "POST":
        return _place_order(request, cart, lines, addresses)

    return render(
        request,
        "orders/checkout.html",
        {
            "lines": lines,
            "subtotal": cart.subtotal,
            "addresses": addresses,
            "payment_choices": PAYMENT_CHOICES,
        },
    )


def _place_order(request, cart, lines, addresses):
    back = redirect("orders:checkout")
    address = next((a for a in addresses if str(a.pk) == request.POST.get("address")), None)
    method = request.POST.get("payment_method")
    service_id = request.POST.get("shipping_service", "")
    if not address or not service_id or method not in {c[0] for c in PAYMENT_CHOICES}:
        messages.error(request, "Escolha o endereço, o frete e a forma de pagamento.")
        return back

    # O frete é recalculado aqui: o valor enviado pelo navegador nunca é confiado.
    try:
        options = shipping.quote(address.zip_code, lines)
    except shipping.ShippingError as exc:
        messages.error(request, str(exc))
        return back
    option = next((o for o in options if o.id == service_id), None)
    if not option:
        messages.error(request, "A opção de frete escolhida não está mais disponível. Escolha novamente.")
        return back

    try:
        order = services.create_order(
            customer=request.user,
            items=cart.items(),
            address=address,
            shipping_service=option.label,
            shipping_cost=option.price,
            shipping_days=option.days,
            payment_method=method,
        )
    except services.OrderError as exc:
        messages.error(request, str(exc))
        return redirect("cart:detail")

    cart.clear()
    emails.send_order_email(order, "created")
    if method in ("pix", "boleto") and not settings.DEMO_PAYMENTS:
        try:
            payment_services.start_ticket(order, method)
        except (MercadoPagoError, services.OrderError) as exc:
            messages.error(request, str(exc))
    return redirect("orders:pay", code=order.code)


@login_required
@require_GET
def shipping_options(request):
    cart = Cart(request)
    lines = cart.lines()
    try:
        address = get_object_or_404(Address, pk=int(request.GET.get("address", "")), user=request.user)
    except ValueError:
        raise Http404
    if not lines:
        return JsonResponse({"options": [], "error": "Carrinho vazio."}, status=400)
    try:
        options = shipping.quote(address.zip_code, lines)
    except shipping.ShippingError as exc:
        return JsonResponse({"options": [], "error": str(exc)})
    return JsonResponse(
        {"options": [{"id": o.id, "label": o.label, "price": str(o.price), "days": o.days} for o in options]}
    )


# ------------------------------------------------------------------ pedido e pagamento
@login_required
def detail(request, code):
    order = _own_order(request, code)
    return render(request, "orders/detail.html", {"order": order, "items": order.items.all()})


def _page_config(request, order):
    return {
        "publicKey": settings.MERCADOPAGO_PUBLIC_KEY,
        "amount": str(order.total),
        "email": request.user.email,
        "payUrl": reverse("orders:card_payment", args=[order.code]),
        "statusUrl": reverse("orders:status", args=[order.code]),
        "detailUrl": reverse("orders:detail", args=[order.code]),
        "csrf": get_token(request),
    }


@login_required
def pay(request, code):
    order = _own_order(request, code)
    if order.status != Order.Status.PENDING_PAYMENT:
        return redirect("orders:detail", code=code)
    last_error = ""
    if order.payment_method == Order.PaymentMethod.CREDIT_CARD and order.payment_status == "rejected":
        last_error = payment_services.friendly_error(order.payment_data.get("status_detail"))
    return render(
        request,
        "orders/pay.html",
        {
            "order": order,
            "method": order.payment_method or "pix",
            "pay_config": _page_config(request, order),
            "card_ready": bool(settings.MERCADOPAGO_PUBLIC_KEY),
            "last_error": last_error,
            "demo_payments": settings.DEMO_PAYMENTS,
        },
    )


@login_required
@require_POST
def demo_payment(request, code):
    order = _own_order(request, code)
    if not settings.DEMO_PAYMENTS:
        raise Http404
    try:
        payment_services.demo_approve(order)
    except services.OrderError as exc:
        messages.error(request, str(exc))
        return redirect("orders:detail", code=code)
    messages.success(request, "Pagamento simulado aprovado. Nenhum valor foi cobrado.")
    return redirect("orders:detail", code=code)


@login_required
@require_POST
def start_payment(request, code, method):
    order = _own_order(request, code)
    if method not in ("pix", "boleto") or method != order.payment_method:
        raise Http404
    try:
        payment_services.start_ticket(order, method)
    except (MercadoPagoError, services.OrderError) as exc:
        messages.error(request, str(exc))
    return redirect("orders:pay", code=code)


@login_required
@require_POST
def card_payment(request, code):
    order = _own_order(request, code)
    try:
        form_data = json.loads(request.body or b"{}")
        if not isinstance(form_data, dict):
            raise ValueError
    except ValueError:
        return JsonResponse({"status": "error", "message": "Requisição inválida."}, status=400)
    try:
        payment = payment_services.pay_card(order, form_data)
    except services.OrderError as exc:
        return JsonResponse({"status": "error", "message": str(exc)}, status=400)
    except MercadoPagoError as exc:
        return JsonResponse({"status": "error", "message": str(exc)}, status=502)

    status = payment.get("status", "")
    if status in ("approved", "authorized", "in_process", "pending"):
        if status != "approved":
            messages.info(request, "Seu pagamento está em análise. Avisaremos por e-mail assim que for confirmado.")
        return JsonResponse({"status": status, "redirect": reverse("orders:detail", args=[code])})
    return JsonResponse({"status": "rejected", "message": payment_services.friendly_error(payment.get("status_detail"))})


@login_required
@require_GET
def status(request, code):
    order = _own_order(request, code)
    if order.status == Order.Status.PENDING_PAYMENT and order.payment_id and cache.add(f"sync:{order.code}", 1, 8):
        payment_services.sync_order(order)
        order.refresh_from_db()
    return JsonResponse({"status": order.status, "payment_status": order.payment_status})


@login_required
@require_POST
def cancel(request, code):
    order = _own_order(request, code)
    if order.status != Order.Status.PENDING_PAYMENT:
        messages.error(request, "Só é possível cancelar pedidos que ainda aguardam pagamento.")
        return redirect("orders:detail", code=code)
    payment_services.cancel_pending_payment(order)
    services.release_order(order)
    messages.info(request, "Pedido cancelado.")
    return redirect("orders:detail", code=code)
