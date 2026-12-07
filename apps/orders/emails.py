import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse

log = logging.getLogger(__name__)

SUBJECTS = {
    "created": "Recebemos o seu pedido {code}",
    "paid": "Pagamento confirmado: pedido {code}",
    "shipped": "Seu pedido {code} foi enviado",
}


def order_url(order):
    return settings.SITE_URL + reverse("orders:detail", args=[order.code])


def send_order_email(order, kind):
    """Envia o e-mail do pedido. Nunca levanta erro: falha de e-mail não pode travar a compra."""
    try:
        context = {"order": order, "customer": order.customer, "store_name": settings.STORE_NAME, "order_url": order_url(order)}
        subject = f"[{settings.STORE_NAME}] " + SUBJECTS[kind].format(code=order.code)
        body = render_to_string(f"emails/order_{kind}.txt", context)
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [order.customer.email], fail_silently=False)
        if kind == "paid" and settings.ADMIN_NOTIFY_EMAIL:
            send_mail(
                f"[{settings.STORE_NAME}] Novo pedido pago: {order.code}",
                f"Pedido {order.code} pago.\nTotal: R$ {order.total}\nCliente: {order.customer.email}\n{order_url(order)}",
                settings.DEFAULT_FROM_EMAIL,
                [settings.ADMIN_NOTIFY_EMAIL],
                fail_silently=False,
            )
    except Exception:  # noqa: BLE001
        log.exception("Falha ao enviar e-mail %s do pedido %s", kind, order.code)


def notify_admin(subject, body):
    log.error("%s | %s", subject, body)
    if not settings.ADMIN_NOTIFY_EMAIL:
        return
    try:
        send_mail(f"[{settings.STORE_NAME}] {subject}", body, settings.DEFAULT_FROM_EMAIL, [settings.ADMIN_NOTIFY_EMAIL])
    except Exception:  # noqa: BLE001
        log.exception("Falha ao avisar o administrador")
