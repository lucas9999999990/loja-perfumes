from django.urls import path
from django.views.generic import TemplateView

from . import views

app_name = "catalog"

urlpatterns = [
    path("", views.HomeView.as_view(), name="home"),
    path("trocas-e-devolucoes/", TemplateView.as_view(template_name="pages/returns.html"), name="returns"),
    path("termos-de-uso/", TemplateView.as_view(template_name="pages/terms.html"), name="terms"),
    path("politica-de-privacidade/", TemplateView.as_view(template_name="pages/privacy.html"), name="privacy"),
    path("perfumes/", views.ProductListView.as_view(), name="product_list"),
    path("perfumes/<slug:slug>/", views.ProductDetailView.as_view(), name="product_detail"),
]
