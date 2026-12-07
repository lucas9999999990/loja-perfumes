from django.test import TestCase
from django.urls import reverse

from .models import Address, User
from .validators import is_valid_cpf

VALID_CPF = "52998224725"


class CpfTests(TestCase):
    def test_validator(self):
        self.assertTrue(is_valid_cpf("529.982.247-25"))
        self.assertFalse(is_valid_cpf("52998224724"))
        self.assertFalse(is_valid_cpf("11111111111"))
        self.assertFalse(is_valid_cpf("123"))


class AccountTests(TestCase):
    def form(self, **extra):
        data = {
            "email": "Maria@Example.com", "first_name": "Maria", "last_name": "Silva", "cpf": VALID_CPF,
            "phone": "(61) 99999-8888", "password1": "Senha-Forte-9731!", "password2": "Senha-Forte-9731!",
            "accept_terms": "on",
        }
        data.update(extra)
        return data

    def test_register_creates_user_and_logs_in(self):
        response = self.client.post(reverse("customers:register"), self.form())
        self.assertRedirects(response, reverse("customers:account"))
        user = User.objects.get()
        self.assertEqual(user.email, "maria@example.com")
        self.assertEqual(user.cpf, VALID_CPF)
        self.assertEqual(user.phone, "61999998888")
        self.assertIn("_auth_user_id", self.client.session)

    def test_duplicate_email_is_rejected_ignoring_case(self):
        User.objects.create_user(email="maria@example.com", password="x")
        response = self.client.post(reverse("customers:register"), self.form())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.count(), 1)

    def test_invalid_cpf_and_missing_terms_are_rejected(self):
        self.client.post(reverse("customers:register"), self.form(cpf="11111111111"))
        self.client.post(reverse("customers:register"), self.form(accept_terms=""))
        self.assertEqual(User.objects.count(), 0)

    def test_login_ignores_email_case(self):
        User.objects.create_user(email="maria@example.com", password="Senha-Forte-9731!")
        response = self.client.post(reverse("customers:login"), {"username": "MARIA@example.com", "password": "Senha-Forte-9731!"})
        self.assertEqual(response.status_code, 302)
        self.assertIn("_auth_user_id", self.client.session)

    def test_account_requires_login(self):
        response = self.client.get(reverse("customers:account"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("customers:login"), response["Location"])

    def test_first_address_becomes_default_and_zip_is_cleaned(self):
        user = User.objects.create_user(email="a@b.com", password="x")
        self.client.force_login(user)
        self.client.post(reverse("customers:address_add"), {
            "recipient": "Maria", "zip_code": "70040-010", "street": "Rua A", "number": "1",
            "neighborhood": "Centro", "city": "Brasília", "state": "DF",
        })
        address = Address.objects.get()
        self.assertEqual(address.zip_code, "70040010")
        self.assertTrue(address.is_default)

    def test_cannot_edit_someone_elses_address(self):
        owner = User.objects.create_user(email="o@b.com", password="x")
        other = User.objects.create_user(email="x@b.com", password="x")
        address = Address.objects.create(user=owner, recipient="O", zip_code="70040010", street="R", number="1",
                                         neighborhood="C", city="B", state="DF")
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("customers:address_edit", args=[address.pk])).status_code, 404)
