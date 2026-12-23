from __future__ import annotations

from decimal import Decimal

import pytest
from PyQt6.QtWidgets import QApplication, QPushButton

from src.ui.widgets.product_form_dialog import ProductFormDialog


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_dialog_initial_fields_and_keyboard_modes(qapp) -> None:
    dialog = ProductFormDialog(
        barcode="7791234567890",
        name_suggester=lambda _barcode: "",
    )

    assert dialog.barcode_edit.text() == "7791234567890"
    assert dialog.barcode_edit.isReadOnly()
    assert dialog.name_edit.text() == ""
    assert dialog.keyboard_stack.currentIndex() == 0

    dialog._activate_field("price")
    assert dialog.keyboard_stack.currentIndex() == 1

    dialog._activate_field("name")
    assert dialog.keyboard_stack.currentIndex() == 0


def test_dialog_touch_keyboard_inserts_and_deletes(qapp) -> None:
    dialog = ProductFormDialog(barcode="123", name_suggester=lambda _barcode: "")
    dialog._activate_field("name")

    for char in "Leche":
        dialog._insert_text(char)
    dialog._insert_text(" ")
    dialog._insert_text("X")
    dialog._backspace()

    assert dialog.name_edit.text() == "Leche "

    dialog._activate_field("price")
    dialog._insert_text("1234")
    dialog._insert_text("00")

    assert dialog.price_edit.text() == "123400"


def test_dialog_validation_and_values(qapp) -> None:
    dialog = ProductFormDialog(barcode="123", name_suggester=lambda _barcode: "")

    dialog.price_edit.setText("100")
    valid, message = dialog.validate()
    assert valid is False
    assert "nombre" in message.lower()

    dialog.name_edit.setText("Producto")
    dialog.price_edit.setText("")
    valid, _ = dialog.validate()
    assert valid is False

    dialog.price_edit.setText("-1")
    valid, message = dialog.validate()
    assert valid is False
    assert "mayor o igual" in message

    dialog.price_edit.setText("1234")
    valid, _ = dialog.validate()
    assert valid is True
    assert dialog.get_values() == ("Producto", Decimal("1234"))

    dialog.price_edit.setText("1234,50")
    valid, message = dialog.validate()
    assert valid is False
    assert "entero" in message.lower()


def test_qwerty_keyboard_has_symbol_keys(qapp) -> None:
    dialog = ProductFormDialog(barcode="123", name_suggester=lambda _barcode: "")
    texts = {
        button.text()
        for button in dialog.findChildren(QPushButton)
        if button.objectName() == "productFormKbBtn"
    }

    assert {",", ".", "-"}.issubset(texts)


def test_numeric_keyboard_has_no_decimal_keys(qapp) -> None:
    dialog = ProductFormDialog(barcode="123", name_suggester=lambda _barcode: "")
    numeric_page = dialog.keyboard_stack.widget(1)
    texts = {
        button.text()
        for button in numeric_page.findChildren(QPushButton)
        if button.objectName() == "productFormKbBtn"
    }

    assert {"0", "00"}.issubset(texts)
    assert "," not in texts
    assert "." not in texts


def test_dialog_autocompletes_suggested_name_if_empty(qapp) -> None:
    dialog = ProductFormDialog(
        barcode="7790742050018",
        name_suggester=lambda _barcode: "Leche Entera 1L",
    )
    dialog.show()

    assert dialog._suggestion_worker is not None
    dialog._suggestion_worker.wait(2000)
    qapp.processEvents()

    assert dialog.name_edit.text() == "Leche Entera 1L"
    assert dialog.keyboard_stack.currentIndex() == 1
    dialog.close()


def test_dialog_does_not_overwrite_manual_name(qapp) -> None:
    dialog = ProductFormDialog(barcode="123", name_suggester=lambda _barcode: "")
    dialog.name_edit.setText("Nombre manual")

    dialog._apply_suggested_name("Nombre sugerido")

    assert dialog.name_edit.text() == "Nombre manual"
