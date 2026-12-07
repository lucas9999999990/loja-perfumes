from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.forms import BaseUserCreationForm
from django.contrib.auth.forms import UserChangeForm as BaseUserChangeForm
from django.contrib.auth.forms import UserCreationForm as BaseAdminCreationForm

from .models import Address, User
from .validators import is_valid_cpf, only_digits


# ---- formulários do painel administrativo ----
class UserCreationForm(BaseAdminCreationForm):
    class Meta:
        model = User
        fields = ("email",)


class UserChangeForm(BaseUserChangeForm):
    class Meta:
        model = User
        fields = "__all__"


# ---- formulários da loja ----
class PersonalDataMixin:
    def clean_cpf(self):
        cpf = only_digits(self.cleaned_data.get("cpf"))
        if not is_valid_cpf(cpf):
            raise forms.ValidationError("Informe um CPF válido.")
        return cpf

    def clean_phone(self):
        phone = only_digits(self.cleaned_data.get("phone"))
        if phone and len(phone) not in (10, 11):
            raise forms.ValidationError("Informe o telefone com DDD.")
        return phone


class RegisterForm(PersonalDataMixin, BaseUserCreationForm):
    first_name = forms.CharField(label="Nome", max_length=60)
    last_name = forms.CharField(label="Sobrenome", max_length=80)
    cpf = forms.CharField(label="CPF", max_length=14, help_text="Necessário para emitir o pagamento e a nota fiscal.")
    phone = forms.CharField(label="Telefone (com DDD)", max_length=16, required=False)
    accept_terms = forms.BooleanField(label="Li e aceito os Termos de uso e a Política de privacidade.")

    class Meta:
        model = User
        fields = ("email", "first_name", "last_name", "cpf", "phone")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Já existe uma conta com este e-mail.")
        return email


class ProfileForm(PersonalDataMixin, forms.ModelForm):
    cpf = forms.CharField(label="CPF", max_length=14)
    phone = forms.CharField(label="Telefone (com DDD)", max_length=16, required=False)

    class Meta:
        model = User
        fields = ("first_name", "last_name", "cpf", "phone")
        labels = {"first_name": "Nome", "last_name": "Sobrenome"}


class EmailAuthenticationForm(AuthenticationForm):
    username = forms.EmailField(
        label="E-mail", widget=forms.EmailInput(attrs={"autocomplete": "email", "autofocus": True})
    )

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()


class AddressForm(forms.ModelForm):
    zip_code = forms.CharField(label="CEP", max_length=9)

    class Meta:
        model = Address
        fields = (
            "recipient", "zip_code", "street", "number", "complement",
            "neighborhood", "city", "state", "label", "is_default",
        )
        widgets = {
            "zip_code": forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "postal-code", "maxlength": 9}),
        }

    def clean_zip_code(self):
        zip_code = only_digits(self.cleaned_data.get("zip_code"))
        if len(zip_code) != 8:
            raise forms.ValidationError("CEP deve ter 8 dígitos.")
        return zip_code
