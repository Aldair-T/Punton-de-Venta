from __future__ import annotations

from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from PyQt6.QtCore import QEvent, QPointF, Qt
from PyQt6.QtGui import QKeyEvent, QMouseEvent
from PyQt6.QtWidgets import QApplication, QPushButton

from src.ui.widgets.product_form_dialog import ProductFormDialog
from src.ui.widgets.touch_field import TouchField


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def _click(widget: TouchField) -> None:
    event = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(5, 5),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    widget.mousePressEvent(event)


def _press(dialog: ProductFormDialog, text: str, key: int) -> None:
    event = QKeyEvent(
        QEvent.Type.KeyPress,
        key,
        Qt.KeyboardModifier.NoModifier,
        text,
    )
    dialog.keyPressEvent(event)


def test_fields_are_focusless_labels(qapp) -> None:
    dialog = ProductFormDialog(barcode="7791234567890", name_suggester=lambda _b: "")

    for field in (dialog.barcode_edit, dialog.name_edit, dialog.price_edit):
        assert isinstance(field, TouchField)
        assert field.focusPolicy() == Qt.FocusPolicy.NoFocus

    assert dialog.barcode_edit.isReadOnly()
    assert dialog.name_edit.text() == ""
    # El placeholder se muestra gris cuando el campo está vacío.
    assert dialog.name_edit.property("placeholder") is True
    assert dialog.name_edit.text() == ""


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


def test_clicking_field_activates_it_and_marks_green_border(qapp) -> None:
    dialog = ProductFormDialog(barcode="123", name_suggester=lambda _b: "")
    dialog._activate_field("name")

    _click(dialog.price_edit)

    assert dialog._active_field == "price"
    assert dialog.price_edit.property("active") is True
    assert dialog.name_edit.property("active") is False
    assert dialog.keyboard_stack.currentIndex() == 1
    assert dialog.touch_keyboard._target is dialog.price_edit

    _click(dialog.name_edit)

    assert dialog._active_field == "name"
    assert dialog.name_edit.property("active") is True
    assert dialog.price_edit.property("active") is False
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


def test_physical_keyboard_feeds_active_field(qapp) -> None:
    dialog = ProductFormDialog(barcode="123", name_suggester=lambda _b: "")
    dialog._activate_field("name")

    for char in "Yerba":
        _press(dialog, char, Qt.Key.Key_Y)

    assert dialog.name_edit.text() == "Yerba"

    _press(dialog, "", Qt.Key.Key_Backspace)
    assert dialog.name_edit.text() == "Yerb"


def test_numeric_field_rejects_non_digits_from_physical_keyboard(qapp) -> None:
    dialog = ProductFormDialog(barcode="123", name_suggester=lambda _b: "")
    dialog._activate_field("price")

    _press(dialog, "1", Qt.Key.Key_1)
    _press(dialog, "2", Qt.Key.Key_2)
    _press(dialog, "a", Qt.Key.Key_A)

    assert dialog.price_edit.text() == "12"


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
    assert dialog._active_field == "price"
    dialog.close()


def test_dialog_does_not_overwrite_manual_name(qapp) -> None:
    dialog = ProductFormDialog(barcode="123", name_suggester=lambda _barcode: "")
    dialog.name_edit.setText("Nombre manual")

    dialog._apply_suggested_name("Nombre sugerido")

    assert dialog.name_edit.text() == "Nombre manual"


def test_show_event_hides_system_keyboard_and_claims_focus(qapp) -> None:
    """Resguardo: una modal nueva debe cerrar squeekboard y tomar el foco limpio."""
    dialog = ProductFormDialog(barcode="123", name_suggester=lambda _b: "")
    fake_input_method = MagicMock()

    with patch.object(QApplication, "inputMethod", return_value=fake_input_method):
        dialog.show()
        qapp.processEvents()

    assert fake_input_method.hide.called
    assert dialog.isVisible()
    dialog.close()
