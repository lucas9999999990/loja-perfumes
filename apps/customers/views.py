from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views.decorators.http import require_POST

from apps.utils import safe_next

from .forms import AddressForm, EmailAuthenticationForm, ProfileForm, RegisterForm
from .models import Address


class LoginView(auth_views.LoginView):
    template_name = "customers/login.html"
    authentication_form = EmailAuthenticationForm
    redirect_authenticated_user = True


def register(request):
    if request.user.is_authenticated:
        return redirect("customers:account")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "Conta criada! Bem-vindo(a).")
        return redirect(safe_next(request, reverse("customers:account")))
    return render(request, "customers/register.html", {"form": form, "next": request.GET.get("next", "")})


@login_required
def account(request):
    return render(request, "customers/account.html", {"orders": request.user.orders.all()[:20]})


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Dados atualizados.")
        return redirect(safe_next(request, reverse("customers:account")))
    return render(request, "customers/profile.html", {"form": form, "next": request.GET.get("next", "")})


@login_required
def address_list(request):
    return render(request, "customers/address_list.html", {"addresses": request.user.addresses.all()})


def _save_address(request, form):
    address = form.save(commit=False)
    address.user = request.user
    address.save()
    if address.is_default or request.user.addresses.count() == 1:
        request.user.addresses.exclude(pk=address.pk).update(is_default=False)
        if not address.is_default:
            Address.objects.filter(pk=address.pk).update(is_default=True)
    return address


@login_required
def address_add(request):
    form = AddressForm(request.POST or None, initial={"recipient": request.user.get_full_name()})
    if request.method == "POST" and form.is_valid():
        _save_address(request, form)
        messages.success(request, "Endereço salvo.")
        return redirect(safe_next(request, reverse("customers:address_list")))
    return render(request, "customers/address_form.html", {"form": form, "title": "Novo endereço", "next": request.GET.get("next", "")})


@login_required
def address_edit(request, pk):
    address = get_object_or_404(Address, pk=pk, user=request.user)
    form = AddressForm(request.POST or None, instance=address)
    if request.method == "POST" and form.is_valid():
        _save_address(request, form)
        messages.success(request, "Endereço atualizado.")
        return redirect(safe_next(request, reverse("customers:address_list")))
    return render(request, "customers/address_form.html", {"form": form, "title": "Editar endereço", "next": request.GET.get("next", "")})


@login_required
@require_POST
def address_delete(request, pk):
    address = get_object_or_404(Address, pk=pk, user=request.user)
    was_default = address.is_default
    address.delete()
    if was_default:
        first = request.user.addresses.first()
        if first:
            Address.objects.filter(pk=first.pk).update(is_default=True)
    messages.info(request, "Endereço removido.")
    return redirect("customers:address_list")


password_reset = auth_views.PasswordResetView.as_view(
    template_name="registration/password_reset_form.html",
    email_template_name="registration/password_reset_email.html",
    subject_template_name="registration/password_reset_subject.txt",
    success_url=reverse_lazy("customers:password_reset_done"),
)
password_reset_done = auth_views.PasswordResetDoneView.as_view(template_name="registration/password_reset_done.html")
password_reset_confirm = auth_views.PasswordResetConfirmView.as_view(
    template_name="registration/password_reset_confirm.html",
    success_url=reverse_lazy("customers:password_reset_complete"),
)
password_reset_complete = auth_views.PasswordResetCompleteView.as_view(
    template_name="registration/password_reset_complete.html"
)
