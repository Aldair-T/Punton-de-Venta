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
from src.sync.client import SupabaseRestClient
from src.sync.sync_worker import SyncWorker


@pytest.fixture
def db_conn():
    conn = init_db(":memory:")
    yield conn
    conn.close()


class FakeHttpResponse(BytesIO):
    status = 200


def test_save_product_and_enqueue_is_atomic_and_upserts(db_conn) -> None:
    repo = ProductRepository(db_conn)
    product = Product(
        barcode="7791234567890",
        name="Queso Cremoso",
        price=Decimal("3450.50"),
        category="fiambreria",
        updated_at="2026-04-01T10:00:00",
    )

    repo.save_product_and_enqueue(product)

    saved = repo.get_by_barcode(product.barcode)
    assert saved is not None
    assert saved.name == "Queso Cremoso"
    assert saved.price == Decimal("3450.50")
    assert saved.category == "fiambreria"

    pending = repo.get_pending_uploads()
    assert len(pending) == 1
    assert pending[0].barcode == product.barcode
    assert pending[0].name == "Queso Cremoso"
    assert pending[0].price == Decimal("3450.50")
    assert pending[0].category == "fiambreria"
    assert pending[0].created_at == "2026-04-01T10:00:00"

    # Volver a guardar el mismo código actualiza producto y cola sin duplicar.
    updated = Product(
        barcode=product.barcode,
        name="Queso Cremoso Light",
        price=Decimal("3900"),
        category="fiambreria",
        updated_at="2026-04-01T11:00:00",
    )
    repo.save_product_and_enqueue(updated)

    assert repo.count_pending_uploads() == 1
    pending = repo.get_pending_uploads()
    assert pending[0].name == "Queso Cremoso Light"
    assert pending[0].price == Decimal("3900")
    assert repo.get_by_barcode(product.barcode).name == "Queso Cremoso Light"

    assert repo.delete_pending_upload(product.barcode) is True
    assert repo.count_pending_uploads() == 0


def test_upload_pending_product_success_removes_from_queue(db_conn) -> None:
    repo = ProductRepository(db_conn)
    repo.save_product_and_enqueue(
        Product(
            barcode="123",
            name="Yerba Nueva",
            price=Decimal("1500.25"),
            category="almacen",
        )
    )
    client = SupabaseRestClient(
        url="https://xyz.supabase.co",
        key="anon-key",
        pos_write_token="token-pos",
    )
    worker = SyncWorker(client=client, product_repo=repo)

    with patch(
        "urllib.request.urlopen", return_value=FakeHttpResponse(b"")
    ) as mock_urlopen:
        sent = worker._upload_pending_products()

    assert sent == 1
    assert repo.count_pending_uploads() == 0

    request = mock_urlopen.call_args[0][0]
    assert request.full_url == "https://xyz.supabase.co/rest/v1/rpc/upsert_product_pos"
    assert request.get_method() == "POST"
    assert request.headers["Apikey"] == "anon-key"
    assert request.headers["Authorization"] == "Bearer anon-key"

    payload = json.loads(request.data.decode("utf-8"))
    assert payload == {
        "p_token": "token-pos",
        "p_barcode": "123",
        "p_name": "Yerba Nueva",
        "p_price": 1500.25,
        "p_category": "almacen",
    }


def test_upload_pending_product_offline_keeps_item_in_queue(db_conn) -> None:
    repo = ProductRepository(db_conn)
    repo.save_product_and_enqueue(
        Product(barcode="456", name="Leche", price=Decimal("1200"), category="lacteos")
    )
    client = SupabaseRestClient(
        url="https://xyz.supabase.co",
        key="anon-key",
        pos_write_token="token-pos",
    )
    worker = SyncWorker(client=client, product_repo=repo)

    with patch("urllib.request.urlopen", side_effect=URLError("sin internet")):
        sent = worker._upload_pending_products()

    assert sent == 0
    assert repo.count_pending_uploads() == 1
    assert repo.get_pending_uploads()[0].barcode == "456"


def test_upload_pending_product_without_token_keeps_queue(db_conn) -> None:
    repo = ProductRepository(db_conn)
    repo.save_product_and_enqueue(
        Product(barcode="789", name="Pan", price=Decimal("900"), category="almacen")
    )
    client = SupabaseRestClient(url="https://xyz.supabase.co", key="anon-key")
    worker = SyncWorker(client=client, product_repo=repo)

    assert worker._upload_pending_products() == 0
    assert repo.count_pending_uploads() == 1
