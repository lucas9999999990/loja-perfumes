from django.contrib import admin, messages

from apps.payments import services as payment_services

from . import services
from .models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    can_delete = False
    fields = ("product_name", "unit_price", "quantity", "subtotal")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("code", "customer", "status", "total", "payment_method", "tracking_code", "created_at")
    list_filter = ("status", "payment_method", "ship_state")
    search_fields = ("code", "customer__email", "customer__first_name", "customer__last_name", "tracking_code")
    date_hierarchy = "created_at"
    list_select_related = ("customer",)
    inlines = [OrderItemInline]

    fieldsets = (
        ("Pedido", {"fields": ("code", "customer", "status", "created_at", "expires_at")}),
        ("Valores", {"fields": ("subtotal", "shipping_cost", "total")}),
        ("Pagamento", {"fields": ("payment_method", "payment_id", "payment_status", "paid_at")}),
        ("Envio", {"fields": ("shipping_service", "shipping_days", "tracking_code", "shipped_at")}),
        (
            "Endereço de entrega",
            {
                "fields": (
                    "ship_recipient",
                    "ship_zip_code",
                    "ship_street",
                    "ship_number",
                    "ship_complement",
                    "ship_neighborhood",
                    "ship_city",
                    "ship_state",
                )
            },
        ),
    )
    # Só o código de rastreio é editável à mão; status e estoque mudam pelas ações abaixo.
    readonly_fields = [
        f.name for f in Order._meta.fields if f.name not in ("tracking_code", "id", "updated_at")
    ]
    actions = ["action_sync", "action_preparing", "action_shipped", "action_delivered", "action_cancel"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def _run(self, request, queryset, func, ok_message, **kwargs):
        done = 0
        for order in queryset:
            try:
                func(order, **kwargs) if kwargs else func(order)
                done += 1
            except services.OrderError as exc:
                self.message_user(request, str(exc), messages.ERROR)
        if done:
            self.message_user(request, f"{done} pedido(s) {ok_message}.", messages.SUCCESS)

    @admin.action(description="Marcar como em separação")
    def action_preparing(self, request, queryset):
        self._run(request, queryset, services.mark_preparing, "marcado(s) em separação")

    @admin.action(description="Marcar como enviado (exige código de rastreio preenchido)")
    def action_shipped(self, request, queryset):
        for order in queryset:
            try:
                services.mark_shipped(order, order.tracking_code)
                self.message_user(request, f"{order.code} marcado como enviado.", messages.SUCCESS)
            except services.OrderError as exc:
                self.message_user(request, str(exc), messages.ERROR)

    @admin.action(description="Marcar como entregue")
    def action_delivered(self, request, queryset):
        self._run(request, queryset, services.mark_delivered, "marcado(s) como entregue(s)")

    @admin.action(description="Consultar pagamento no Mercado Pago")
    def action_sync(self, request, queryset):
        for order in queryset:
            payment_services.sync_order(order)
        self.message_user(request, "Pagamentos consultados e conciliados.", messages.SUCCESS)

    @admin.action(description="Cancelar pedido (estorna se já estiver pago) e devolver ao estoque")
    def action_cancel(self, request, queryset):
        done = 0
        for order in queryset:
            try:
                if order.status in (Order.Status.PAID, Order.Status.PREPARING) and order.payment_id:
                    payment_services.refund(order)
                elif order.status == Order.Status.PENDING_PAYMENT:
                    payment_services.cancel_pending_payment(order)
                services.release_order(order)
                done += 1
            except services.OrderError as exc:
                self.message_user(request, f"{order.code}: {exc}", messages.ERROR)
        if done:
            self.message_user(request, f"{done} pedido(s) cancelado(s).", messages.SUCCESS)
