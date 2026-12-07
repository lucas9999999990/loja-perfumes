from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.validators import RegexValidator
from django.db import models

UF_CHOICES = [
    (uf, uf)
    for uf in (
        "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO"
    ).split()
]

zip_code_validator = RegexValidator(r"^\d{8}$", "CEP deve ter 8 dígitos, apenas números.")


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("O e-mail é obrigatório.")
        user = self.model(email=self.normalize_email(email).lower(), **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if not extra_fields["is_staff"] or not extra_fields["is_superuser"]:
            raise ValueError("Superusuário precisa de is_staff e is_superuser.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    """Cliente da loja e também usuário do painel. Login por e-mail."""

    username = None
    email = models.EmailField("e-mail", unique=True)
    cpf = models.CharField(
        "CPF",
        max_length=11,
        blank=True,
        validators=[RegexValidator(r"^\d{11}$", "CPF deve ter 11 dígitos, apenas números.")],
    )
    phone = models.CharField("telefone", max_length=15, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        verbose_name = "cliente"
        verbose_name_plural = "clientes"

    def __str__(self):
        return self.get_full_name() or self.email


class Address(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="addresses")
    label = models.CharField("apelido", max_length=40, blank=True, help_text="Ex.: Casa, Trabalho")
    recipient = models.CharField("destinatário", max_length=120)
    zip_code = models.CharField("CEP", max_length=8, validators=[zip_code_validator])
    street = models.CharField("rua", max_length=160)
    number = models.CharField("número", max_length=20)
    complement = models.CharField("complemento", max_length=80, blank=True)
    neighborhood = models.CharField("bairro", max_length=80)
    city = models.CharField("cidade", max_length=80)
    state = models.CharField("UF", max_length=2, choices=UF_CHOICES)
    is_default = models.BooleanField("principal", default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "endereço"
        verbose_name_plural = "endereços"
        ordering = ["-is_default", "-created_at"]

    def __str__(self):
        return f"{self.street}, {self.number} - {self.city}/{self.state}"
