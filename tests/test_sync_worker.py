from __future__ import annotations

import json
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch
from urllib.error import URLError

import pytest

from src.data.database import init_db
from src.data.repositories import ProductRepository
from src.domain.models import Product
from src.sync.client import CatalogSyncClient, SupabaseRestClient
from src.sync.sync_worker import SyncWorker


class MockSyncClient(CatalogSyncClient):
    def __init__(self, products: list[Product] | None = None) -> None:
        self.products = products or []
        self.last_since_requested: str | None = None
        self.should_raise: Exception | None = None

    def fetch_products(self, since: str | None = None) -> list[Product]:
        self.last_since_requested = since
        if self.should_raise:
            raise self.should_raise
        return self.products


@pytest.fixture
def db_conn():
    conn = init_db(":memory:")
    yield conn
    conn.close()


def test_supabase_rest_client_fetch_success():
    client = SupabaseRestClient(url="https://xyz.supabase.co", key="testkey")
    raw_json = json.dumps(
        [
            {
                "barcode": "7791234567890",
                "name": "Leche Entera",
                "price": 1200.50,
                "category": "lacteos",
                "updated_at": "2026-03-30T12:00:00Z",
            }
        ]
    ).encode("utf-8")

    mock_response = BytesIO(raw_json)

    with patch("urllib.request.urlopen", return_value=mock_response) as mock_urlopen:
        products = client.fetch_products(since="2026-03-30T10:00:00Z")

    assert len(products) == 1
    assert products[0].barcode == "7791234567890"
    assert products[0].price == Decimal("1200.50")
    assert products[0].category == "lacteos"

    # Verificar URL y parametros de request
    req = mock_urlopen.call_args[0][0]
    assert "https://xyz.supabase.co/rest/v1/products" in req.full_url
    assert "updated_at=gt.2026-03-30T10%3A00%3A00Z" in req.full_url
    assert req.headers["Apikey"] == "testkey"
    assert req.headers["Authorization"] == "Bearer testkey"


def test_supabase_rest_client_missing_credentials():
    client = SupabaseRestClient(url="", key="")
    with pytest.raises(ValueError, match="Faltan credenciales"):
        client.fetch_products()


def test_upsert_products_atomic(db_conn):
    repo = ProductRepository(db_conn)

    p1 = Product(
        barcode="1001",
        name="Pan",
        price=Decimal("500.00"),
        category="almacen",
        updated_at="2026-03-30T10:00:00",
    )
    p2 = Product(
        barcode="1002",
        name="Queso",
        price=Decimal("2500.00"),
        category="fiambreria",
        updated_at="2026-03-30T11:00:00",
    )

    count = repo.upsert_products_atomic([p1, p2], last_sync_at="2026-03-30T11:00:00")
    assert count == 2
    assert repo.count() == 2
    assert repo.get_sync_metadata("last_sync_at") == "2026-03-30T11:00:00"

    # Actualización incremental
    p1_updated = Product(
        barcode="1001",
        name="Pan Lactal",
        price=Decimal("650.00"),
        category="almacen",
        updated_at="2026-03-30T12:00:00",
    )
    repo.upsert_products_atomic([p1_updated], last_sync_at="2026-03-30T12:00:00")
    assert repo.count() == 2

    fetched_p1 = repo.get_by_barcode("1001")
    assert fetched_p1 is not None
    assert fetched_p1.name == "Pan Lactal"
    assert fetched_p1.price == Decimal("650.00")
    assert repo.get_sync_metadata("last_sync_at") == "2026-03-30T12:00:00"


def test_sync_worker_initial_and_incremental(db_conn):
    repo = ProductRepository(db_conn)
    p1 = Product(
        barcode="101",
        name="Manzana",
        price=Decimal("800"),
        category="verduleria",
        updated_at="2026-03-30T09:00:00",
    )
    client = MockSyncClient(products=[p1])

    worker = SyncWorker(client=client, product_repo=repo)

    statuses: list[bool] = []
    catalog_updates: list[int] = []
    worker.status_changed.connect(statuses.append)
    worker.catalog_updated.connect(catalog_updates.append)

    count = worker.sync_once()

    assert count == 1
    assert repo.count() == 1
    assert repo.get_sync_metadata("last_sync_at") == "2026-03-30T09:00:00"
    assert statuses == [True]
    assert catalog_updates == [1]

    # Sincronización incremental
    p2 = Product(
        barcode="102",
        name="Banana",
        price=Decimal("900"),
        category="verduleria",
        updated_at="2026-03-30T10:00:00",
    )
    client.products = [p2]

    count2 = worker.sync_once()

    assert client.last_since_requested == "2026-03-30T09:00:00"
    assert count2 == 1
    assert repo.count() == 2
    assert repo.get_sync_metadata("last_sync_at") == "2026-03-30T10:00:00"


def test_sync_worker_network_error_keeps_db_intact(db_conn):
    repo = ProductRepository(db_conn)
    initial_p = Product(
        barcode="999",
        name="Existente",
        price=Decimal("100"),
        category="almacen",
        updated_at="2026-01-01T00:00:00",
    )
    repo.upsert(initial_p)

    client = MockSyncClient()
    client.should_raise = URLError("Timeout de conexion")

    worker = SyncWorker(client=client, product_repo=repo)
    statuses: list[bool] = []
    worker.status_changed.connect(statuses.append)

    count = worker.sync_once()

    assert count == 0
    assert repo.count() == 1
    assert repo.get_by_barcode("999") is not None
    assert statuses == [False]


def test_sync_worker_safe_without_credentials(db_conn):
    repo = ProductRepository(db_conn)
    client = SupabaseRestClient(url="", key="")

    worker = SyncWorker(client=client, product_repo=repo)
    statuses: list[bool] = []
    worker.status_changed.connect(statuses.append)

    count = worker.sync_once()

    assert count == 0
    assert statuses == [False]


def test_sync_worker_thread_stop_instant(db_conn):
    repo = ProductRepository(db_conn)
    client = MockSyncClient()

    worker = SyncWorker(client=client, product_repo=repo, interval_seconds=300)
    worker.start()
    assert worker.isRunning()

    # stop() debe despertar el hilo al instante
    worker.stop(timeout_ms=1000)
    assert not worker.isRunning()

