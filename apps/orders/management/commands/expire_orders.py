from django.core.management.base import BaseCommand

from apps.orders.services import expire_pending_orders


class Command(BaseCommand):
    help = "Expira pedidos sem pagamento vencidos e devolve o estoque. Rode a cada poucos minutos (cron)."

    def handle(self, *args, **options):
        count = expire_pending_orders()
        self.stdout.write(self.style.SUCCESS(f"{count} pedido(s) expirado(s)."))
