from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from . import client

LINE = SimpleNamespace(
    quantity=2,
    product=SimpleNamespace(pk=1, width_cm=15, height_cm=10, length_cm=20, weight_g=400, price=Decimal("750.00")),
)


def response(status=200, data=None):
    return mock.Mock(status_code=status, text="", json=mock.Mock(return_value=data))


@override_settings(SHIPPING_FAKE=False, MELHOR_ENVIO_TOKEN="t", STORE_ORIGIN_ZIP="70040010",
                   SHIPPING_ALLOWED_SERVICES=["1", "2"], SHIPPING_HANDLING_DAYS=2)
class QuoteTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_parses_filters_and_sorts(self):
        data = [
            {"id": 2, "name": "SEDEX", "price": "45.10", "delivery_time": 3, "company": {"name": "Correios"}},
            {"id": 1, "name": "PAC", "price": "25.00", "custom_price": "24.50", "delivery_time": 8, "company": {"name": "Correios"}},
            {"id": 3, "name": ".Package", "price": "30.00", "delivery_time": 5, "company": {"name": "Jadlog"}},
            {"id": 4, "name": "Com erro", "error": "Serviço indisponível"},
        ]
        with mock.patch.object(client.requests, "post", return_value=response(data=data)) as post:
            options = client.quote("70040-010", [LINE])
        self.assertEqual([o.id for o in options], ["1", "2"])
        self.assertEqual(options[0].price, Decimal("24.50"))
        self.assertEqual(options[0].days, 10)
        sent = post.call_args.kwargs["json"]
        self.assertEqual(sent["to"]["postal_code"], "70040010")
        self.assertEqual(sent["products"][0]["weight"], 0.4)
        self.assertEqual(sent["products"][0]["quantity"], 2)

    def test_results_are_cached(self):
        data = [{"id": 1, "name": "PAC", "price": "25.00", "delivery_time": 8, "company": {"name": "Correios"}}]
        with mock.patch.object(client.requests, "post", return_value=response(data=data)) as post:
            client.quote("70040010", [LINE])
            client.quote("70040010", [LINE])
        self.assertEqual(post.call_count, 1)

    def test_invalid_zip_and_api_errors(self):
        with self.assertRaises(client.ShippingError):
            client.quote("123", [LINE])
        with mock.patch.object(client.requests, "post", return_value=response(status=500)):
            with self.assertRaises(client.ShippingError):
                client.quote("70040010", [LINE])
        with mock.patch.object(client.requests, "post", return_value=response(data={"message": "x"})):
            with self.assertRaises(client.ShippingError):
                client.quote("70040010", [LINE])
