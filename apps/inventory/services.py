from .models import StockMovement


class InsufficientStock(Exception):
    def __init__(self, product):
        self.product = product
        super().__init__(f"Estoque insuficiente para {product}.")


def apply_movement(product, delta, reason, *, order=None, user=None, note=""):
    """Altera o estoque e registra a movimentação.

    Deve ser chamada dentro de transaction.atomic() e com o produto já
    bloqueado (select_for_update), para evitar vender o mesmo item duas vezes.
    """
    new_stock = product.stock + delta
    if new_stock < 0:
        raise InsufficientStock(product)
    product.stock = new_stock
    product.save(update_fields=["stock", "updated_at"])
    return StockMovement.objects.create(
        product=product, quantity=delta, reason=reason, order=order, created_by=user, note=note
    )
