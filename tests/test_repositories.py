from decimal import Decimal

import pytest

from src.data.database import init_db
from src.data.repositories import ProductRepository, SaleRepository
from src.domain.cart import Cart
from src.domain.models import Product


@pytest.fixture
def db_conn():
    conn = init_db(":memory:")
    yield conn
    conn.close()


def test_product_repository_crud(db_conn) -> None:
    repo = ProductRepository(db_conn)
    p1 = Product(barcode="779001", name="Yerba Mate 500g", price=2300, category="almacen")
    p2 = Product(barcode="779002", name="Leche 1L", price=1250.5, category="lacteos")

    repo.upsert(p1)
    assert repo.count() == 1

    repo.upsert_many([p2])
    assert repo.count() == 2

    fetched = repo.get_by_barcode("779001")
    assert fetched is not None
    assert fetched.name == "Yerba Mate 500g"
    assert fetched.price == Decimal("2300.00")

    search_results = repo.search_by_name("Yerba")
    assert len(search_results) == 1
    assert search_results[0].barcode == "779001"

    all_products = repo.list_all()
    assert len(all_products) == 2

    deleted = repo.delete_by_barcode("779001")
    assert deleted is True
    assert repo.count() == 1
    assert repo.get_by_barcode("779001") is None


def test_sale_repository_create_and_get(db_conn) -> None:
    prod_repo = ProductRepository(db_conn)
    sale_repo = SaleRepository(db_conn)

    p1 = Product(barcode="100", name="Arroz 1kg", price=1500)
    prod_repo.upsert(p1)

    cart = Cart()
    cart.add_product(p1, 2)
    cart.add_quick_item(category="verduleria", amount=800)

    sale = cart.to_sale()
    saved_sale = sale_repo.create(sale)

    assert saved_sale.id is not None
    assert saved_sale.total == Decimal("3800.00")
    assert len(saved_sale.items) == 2

    fetched_sale = sale_repo.get_by_id(saved_sale.id)
    assert fetched_sale is not None
    assert fetched_sale.total == Decimal("3800.00")
    assert len(fetched_sale.items) == 2
    # El carrito invierte el orden: el último agregado (rubro rápido) va primero
    assert fetched_sale.items[0].subtotal == Decimal("800.00")
    assert fetched_sale.items[1].subtotal == Decimal("3000.00")


def test_sale_repository_unsynced_and_mark_synced(db_conn) -> None:
    sale_repo = SaleRepository(db_conn)

    cart = Cart()
    cart.add_quick_item(category="almacen", amount=500)
    sale1 = sale_repo.create(cart.to_sale())

    cart.clear()
    cart.add_quick_item(category="almacen", amount=1200)
    sale2 = sale_repo.create(cart.to_sale())

    unsynced = sale_repo.get_unsynced()
    assert len(unsynced) == 2

    updated_count = sale_repo.mark_as_synced([sale1.id])
    assert updated_count == 1

    remaining_unsynced = sale_repo.get_unsynced()
    assert len(remaining_unsynced) == 1
    assert remaining_unsynced[0].id == sale2.id
