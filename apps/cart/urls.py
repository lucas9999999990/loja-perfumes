from django.urls import path

from . import views

app_name = "cart"

urlpatterns = [
    path("carrinho/", views.detail, name="detail"),
    path("carrinho/adicionar/<int:product_id>/", views.add, name="add"),
    path("carrinho/atualizar/<int:product_id>/", views.update, name="update"),
    path("carrinho/remover/<int:product_id>/", views.remove, name="remove"),
]
