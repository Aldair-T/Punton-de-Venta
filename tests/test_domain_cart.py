from decimal import Decimal

import pytest

from src.domain.cart import Cart
from src.domain.models import Product


def test_cart_add_product_accumulates_quantity() -> None:
    cart = Cart()
    p = Product(barcode="123", name="Coca Cola", price=1000)

    cart.add_product(p, 1)
    assert cart.item_count == 1
    assert cart.total == Decimal("1000.00")

    cart.add_product(p, 2)
    assert cart.item_count == 1
    assert cart.items[0].quantity == Decimal("3")
    assert cart.total == Decimal("3000.00")


def test_cart_add_product_invalid_quantity() -> None:
    cart = Cart()
    p = Product(barcode="123", name="Coca Cola", price=1000)
    with pytest.raises(ValueError):
        cart.add_product(p, 0)


def test_cart_add_quick_item() -> None:
    cart = Cart()
    item1 = cart.add_quick_item(category="verduleria", amount=1500)
    item2 = cart.add_quick_item(category="fiambreria", amount=850.5, name="Jamón 100g")

    assert cart.item_count == 2
    assert item1.name == "Verdulería"
    assert item1.barcode is None
    assert item2.name == "Jamón 100g"
    assert cart.total == Decimal("2350.50")


def test_cart_last_added_item_is_first() -> None:
    cart = Cart()
    p1 = Product(barcode="111", name="Prod 1", price=100)
    p2 = Product(barcode="222", name="Prod 2", price=200)

    cart.add_product(p1)
    cart.add_product(p2)

    # El último ítem agregado queda en el índice 0
    assert [item.barcode for item in cart.items] == ["222", "111"]


def test_cart_add_quick_item_last_added_is_first() -> None:
    cart = Cart()
    cart.add_quick_item(category="verduleria", amount=100)
    cart.add_quick_item(category="fiambreria", amount=200)

    assert [item.category for item in cart.items] == ["fiambreria", "verduleria"]


def test_cart_rescan_moves_existing_item_to_top() -> None:
    cart = Cart()
    p1 = Product(barcode="111", name="Prod 1", price=100)
    p2 = Product(barcode="222", name="Prod 2", price=200)

    cart.add_product(p1)
    cart.add_product(p2)
    assert [item.barcode for item in cart.items] == ["222", "111"]

    # Re-escanear p1 lo sube al tope y acumula cantidad
    cart.add_product(p1)
    assert [item.barcode for item in cart.items] == ["111", "222"]
    assert cart.items[0].quantity == Decimal("2")


def test_cart_update_quantity_and_remove() -> None:
    cart = Cart()
    p1 = Product(barcode="111", name="Prod 1", price=100)
    p2 = Product(barcode="222", name="Prod 2", price=200)

    cart.add_product(p1)
    cart.add_product(p2)

    # El último agregado (p2) es el índice 0
    assert cart.items[0].barcode == "222"

    cart.update_quantity(0, 5)
    assert cart.items[0].quantity == Decimal("5")

    cart.update_quantity(0, 0)  # Should remove item 0
    assert cart.item_count == 1
    assert cart.items[0].barcode == "111"


def test_cart_to_sale_defensive_copy() -> None:
    cart = Cart()
    p = Product(barcode="123", name="Pan", price=500)
    cart.add_product(p, 2)

    sale = cart.to_sale()
    assert sale.total == Decimal("1000.00")
    assert len(sale.items) == 1

    # Modifying cart shouldn't modify sale items
    cart.clear()
    assert cart.is_empty
    assert len(sale.items) == 1


def test_empty_cart_to_sale_raises() -> None:
    cart = Cart()
    with pytest.raises(ValueError, match="carrito vacío"):
        cart.to_sale()
