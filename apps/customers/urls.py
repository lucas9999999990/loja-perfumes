from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "customers"

urlpatterns = [
    path("conta/entrar/", views.LoginView.as_view(), name="login"),
    path("conta/sair/", auth_views.LogoutView.as_view(), name="logout"),
    path("conta/cadastro/", views.register, name="register"),
    path("conta/", views.account, name="account"),
    path("conta/dados/", views.profile, name="profile"),
    path("conta/enderecos/", views.address_list, name="address_list"),
    path("conta/enderecos/novo/", views.address_add, name="address_add"),
    path("conta/enderecos/<int:pk>/editar/", views.address_edit, name="address_edit"),
    path("conta/enderecos/<int:pk>/remover/", views.address_delete, name="address_delete"),
    path("conta/senha/recuperar/", views.password_reset, name="password_reset"),
    path("conta/senha/recuperar/enviado/", views.password_reset_done, name="password_reset_done"),
    path("conta/senha/nova/<uidb64>/<token>/", views.password_reset_confirm, name="password_reset_confirm"),
    path("conta/senha/nova/concluido/", views.password_reset_complete, name="password_reset_complete"),
]
