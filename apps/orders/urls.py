from django.urls import path

from . import views

app_name = "orders"

urlpatterns = [
    path("checkout/", views.checkout, name="checkout"),
    path("checkout/frete/", views.shipping_options, name="shipping_options"),
    path("pedidos/<str:code>/", views.detail, name="detail"),
    path("pedidos/<str:code>/pagar/", views.pay, name="pay"),
    path("pedidos/<str:code>/pagar/<str:method>/", views.start_payment, name="start_payment"),
    path("pedidos/<str:code>/cartao/", views.card_payment, name="card_payment"),
    path("pedidos/<str:code>/simular-pagamento/", views.demo_payment, name="demo_payment"),
    path("pedidos/<str:code>/status/", views.status, name="status"),
    path("pedidos/<str:code>/cancelar/", views.cancel, name="cancel"),
]
