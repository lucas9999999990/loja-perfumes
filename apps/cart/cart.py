from dataclasses import dataclass
from decimal import Decimal

from apps.catalog.models import Product

SESSION_KEY = "cart"
MAX_PER_LINE = 20


@dataclass
class Line:
    product: Product
    quantity: int

    @property
    def subtotal(self):
        return self.product.price * self.quantity

    @property
    def problem(self):
        if not self.product.in_stock:
            return "Produto esgotado."
        if self.quantity > self.product.stock:
            return f"Só há {self.product.stock} unidade(s) em estoque."
        return None


class Cart:
    """Carrinho guardado na sessão: {id do produto: quantidade}."""

    def __init__(self, request):
        self.session = request.session
        self._data = {}
        for key, value in (self.session.get(SESSION_KEY) or {}).items():
            try:
                pk, qty = int(key), int(value)
            except (TypeError, ValueError):
                continue
            if qty > 0:
                self._data[str(pk)] = qty
        self._lines = None

    def _save(self):
        self.session[SESSION_KEY] = self._data
        self.session.modified = True
        self._lines = None

    @property
    def count(self):
        return sum(self._data.values())

    def quantity_of(self, product_id):
        return self._data.get(str(product_id), 0)

    def set(self, product, quantity):
        quantity = max(0, min(int(quantity), product.stock, MAX_PER_LINE))
        if quantity:
            self._data[str(product.pk)] = quantity
        else:
            self._data.pop(str(product.pk), None)
        self._save()

    def add(self, product, quantity=1):
        self.set(product, self.quantity_of(product.pk) + int(quantity))

    def remove(self, product_id):
        self._data.pop(str(product_id), None)
        self._save()

    def clear(self):
        self._data = {}
        self._save()

    def lines(self):
        if self._lines is None:
            ids = [int(k) for k in self._data]
            products = {
                p.pk: p
                for p in Product.objects.filter(pk__in=ids, is_active=True)
                .select_related("brand")
                .prefetch_related("images")
            }
            gone = [k for k in self._data if int(k) not in products]
            if gone:
                for k in gone:
                    del self._data[k]
                self._save()
            self._lines = [Line(products[int(k)], q) for k, q in self._data.items()]
        return self._lines

    @property
    def subtotal(self):
        return sum((line.subtotal for line in self.lines()), Decimal("0"))

    @property
    def problems(self):
        return [line for line in self.lines() if line.problem]

    def items(self):
        return {int(k): q for k, q in self._data.items()}
