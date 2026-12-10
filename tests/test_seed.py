from decimal import Decimal

from src.data.database import init_db
from src.data.repositories import ProductRepository
from src.data.seed import load_seed_products


def test_load_seed_products() -> None:
    conn = init_db(":memory:")
    repo = ProductRepository(conn)

    count = load_seed_products(repo)
    assert count == 20
    assert repo.count() == 20

    coca = repo.get_by_barcode("7790895000997")
    assert coca is not None
    assert coca.name == "Coca Cola 2.25L"

    dulce = repo.get_by_barcode("7790742000433")
    assert dulce is not None
    assert dulce.price == Decimal("2150.50")
