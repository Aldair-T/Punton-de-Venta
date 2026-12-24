from __future__ import annotations

from decimal import Decimal

import pytest
from PyQt6.QtWidgets import QApplication

from src.data.database import init_db
from src.data.repositories import ProductRepository
from src.domain.models import Product
from src.ui.widgets.product_manager_dialog import ProductManagerDialog


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


class RecordingLabelPrinter:
    def __init__(self) -> None:
        self.tags: list[tuple[str, float, str]] = []

    def print_price_tag(self, name: str, price: float, barcode: str = "") -> None:
        self.tags.append((name, price, barcode))


class FakeSyncWorker:
    def __init__(self) -> None:
        self.sync_requests = 0

    def request_sync(self) -> None:
        self.sync_requests += 1


def _make_repo() -> ProductRepository:
    return ProductRepository(init_db(":memory:"))


def test_status_badge_hidden_initially(qapp) -> None:
    repo = _make_repo()
    dialog = ProductManagerDialog(product_repo=repo, name_suggester=lambda _b: "")
    dialog.show()

    assert not dialog.status_label.isVisible()
    assert dialog.status_label.text() == ""
    dialog.close()


def test_scan_existing_product_preloads_and_focuses_price(qapp) -> None:
    repo = _make_repo()
    repo.upsert(Product(barcode="779001", name="Yerba Mate", price=Decimal("1500")))

    dialog = ProductManagerDialog(product_repo=repo, name_suggester=lambda _b: "")
    dialog.barcode_edit.setText("779001")
    dialog._on_barcode_entered()

    assert dialog.status_label.property("state") == "exists"
    assert "YA EXISTE" in dialog.status_label.text()
    assert dialog.name_edit.text() == "Yerba Mate"
    assert dialog.price_edit.text() == "1500"
    assert dialog.keyboard_stack.currentIndex() == 1
    assert dialog._active_field == "price"
    dialog.close()


def test_scan_new_product_clears_and_uses_qwerty(qapp) -> None:
    repo = _make_repo()
    dialog = ProductManagerDialog(product_repo=repo, name_suggester=lambda _b: "")

    # Precargamos para comprobar que el escaneo de un código nuevo limpia todo.
    dialog.name_edit.setText("Viejo")
    dialog.price_edit.setText("99")

    dialog.barcode_edit.setText("779999")
    dialog._on_barcode_entered()

    assert dialog.status_label.property("state") == "new"
    assert "NUEVO PRODUCTO" in dialog.status_label.text()
    assert dialog.name_edit.text() == ""
    assert dialog.price_edit.text() == ""
    assert dialog.keyboard_stack.currentIndex() == 0
    assert dialog._active_field == "name"

    dialog._wait_for_suggestion()
    dialog.close()


def test_new_product_suggestion_fills_name_and_focuses_price(qapp) -> None:
    repo = _make_repo()
    dialog = ProductManagerDialog(
        product_repo=repo,
        name_suggester=lambda _b: "Leche Entera 1L",
    )

    dialog.barcode_edit.setText("7790742050018")
    dialog._on_barcode_entered()

    assert dialog._suggestion_worker is not None
    dialog._suggestion_worker.wait(2000)
    qapp.processEvents()

    assert dialog.name_edit.text() == "Leche Entera 1L"
    assert dialog.keyboard_stack.currentIndex() == 1
    assert dialog._active_field == "price"
    dialog.close()


def test_save_continuous_mode_enqueues_and_prints(qapp) -> None:
    repo = _make_repo()
    label_printer = RecordingLabelPrinter()
    sync_worker = FakeSyncWorker()

    dialog = ProductManagerDialog(
        product_repo=repo,
        sync_worker=sync_worker,
        label_printer=label_printer,
        name_suggester=lambda _b: "",
    )
    dialog.show()

    dialog.barcode_edit.setText("779123")
    dialog._on_barcode_entered()
    dialog.name_edit.setText("Producto Nuevo")
    dialog.price_edit.setText("2500")
    dialog._on_save_clicked()

    # Persistencia local + cola offline-first.
    product = repo.get_by_barcode("779123")
    assert product is not None
    assert product.name == "Producto Nuevo"
    assert product.price == Decimal("2500")
    assert repo.count_pending_uploads() == 1
    assert sync_worker.sync_requests == 1

    # El diálogo no se cierra y queda listo para el siguiente escaneo.
    assert dialog.isVisible()
    assert dialog.barcode_edit.text() == ""
    assert dialog.name_edit.text() == ""
    assert dialog.price_edit.text() == ""
    assert dialog.status_label.property("state") == "saved"
    assert "Guardado" in dialog.status_label.text()
    assert dialog._active_field == "barcode"

    # El badge "✓ Guardado" se oculta solo (comportamiento del timer).
    dialog._hide_status()
    assert not dialog.status_label.isVisible()

    for worker in list(dialog._label_workers):
        worker.wait(2000)
    qapp.processEvents()
    assert label_printer.tags == [("Producto Nuevo", 2500.0, "779123")]

    dialog.close()


def test_save_validation_requires_name_and_price(qapp) -> None:
    repo = _make_repo()
    dialog = ProductManagerDialog(product_repo=repo, name_suggester=lambda _b: "")
    dialog.show()

    dialog.barcode_edit.setText("779123")
    dialog._on_barcode_entered()
    dialog._on_save_clicked()

    assert dialog.error_label.isVisible()
    assert "nombre" in dialog.error_label.text().lower()
    assert repo.get_by_barcode("779123") is None

    dialog._wait_for_suggestion()
    dialog.close()
