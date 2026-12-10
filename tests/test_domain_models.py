from decimal import Decimal

from src.domain.models import CartItem, Product, Sale, round_money


def test_round_money() -> None:
    assert round_money(10.5) == Decimal("10.50")
    assert round_money("10.555") == Decimal("10.56")
    assert round_money(Decimal("10.554")) == Decimal("10.55")


def test_product_initialization() -> None:
    p = Product(barcode=" 77912345 ", name=" Leche Entera ", price=1500.5, category="LACTEOS")
    assert p.barcode == "77912345"
    assert p.name == "Leche Entera"
    assert p.price == Decimal("1500.50")
    assert p.category == "lacteos"


def test_cart_item_subtotal_calculation() -> None:
    item = CartItem(name="Pan", unit_price=1200, quantity=1.5)
    assert item.subtotal == Decimal("1800.00")

    item.update_quantity(2)
    assert item.quantity == Decimal("2")
    assert item.subtotal == Decimal("2400.00")


def test_cart_item_whitespace_cleaning() -> None:
    item = CartItem(name=" Queso ", unit_price=2000, barcode=" 12345 ")
    assert item.name == "Queso"
    assert item.barcode == "12345"


def test_sale_total_calculation() -> None:
    item1 = CartItem(name="Producto A", unit_price=100, quantity=2)
    item2 = CartItem(name="Producto B", unit_price=50.25, quantity=1)
    sale = Sale(items=[item1, item2])

    assert sale.total == Decimal("250.25")
