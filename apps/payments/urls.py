from django.urls import path

from . import views

app_name = "payments"

urlpatterns = [
    path("pagamentos/webhook/mercadopago/", views.webhook, name="webhook"),
]
