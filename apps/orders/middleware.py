"""Expira pedidos vencidos durante as próprias visitas ao site.

Para hospedagens sem tarefas agendadas (ex.: plano gratuito do PythonAnywhere).
Com cron disponível (docker-compose), prefira o comando expire_orders.
"""
import logging

from django.core.cache import cache

from .services import expire_pending_orders

log = logging.getLogger(__name__)
INTERVAL_SECONDS = 300


class ExpireOrdersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # cache.add só grava se a chave não existir: no máximo uma execução por intervalo.
        if cache.add("orders:expire-pending", 1, INTERVAL_SECONDS):
            try:
                count = expire_pending_orders()
                if count:
                    log.info("%s pedido(s) expirado(s)", count)
            except Exception:  # nunca derrubar a página por causa da limpeza
                log.exception("Falha ao expirar pedidos")
        return self.get_response(request)
