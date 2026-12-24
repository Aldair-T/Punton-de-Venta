from __future__ import annotations

from decimal import Decimal
from unittest.mock import patch

import pytest
from PyQt6.QtWidgets import QApplication, QLabel, QPushButton

from src.constants import STORE_NAME
from src.data.database import init_db
from src.data.repositories import ProductRepository, SaleRepository
from src.domain.models import Product
from src.hardware.printer_mock import MockPrinter
from src.ui.main_window import MainWindow
from src.ui.pos_view import CartItemWidget, PosView


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


@pytest.fixture
def memory_db():
    conn = init_db(":memory:")
    yield conn
    conn.close()


@pytest.fixture
def repos(memory_db):
    prod_repo = ProductRepository(memory_db)
    sale_repo = SaleRepository(memory_db)
    return prod_repo, sale_repo


def test_pos_view_initial_state(qapp, repos):
    prod_repo, sale_repo = repos
    view = PosView(product_repo=prod_repo, sale_repo=sale_repo)

    assert view.cart.is_empty
    assert view.lbl_total_amount.text() == "$ 0,00"
    assert not view.btn_print.isEnabled()
    assert view.visor_display.text() == "$ 0,00"


def test_pos_view_handle_barcode_existing_product(qapp, repos):
    prod_repo, sale_repo = repos
    prod = Product(
        barcode="779001",
        name="Galletitas Bagley 200g",
        price=Decimal("1200.00"),
        category="almacen",
    )
    prod_repo.upsert(prod)

    view = PosView(product_repo=prod_repo, sale_repo=sale_repo)

    # Escanear una vez
    view.handle_barcode("779001")
    assert view.cart.item_count == 1
    assert view.cart.items[0].name == "Galletitas Bagley 200g"
    assert view.cart.items[0].quantity == Decimal("1")
    assert view.lbl_total_amount.text() == "$ 1.200,00"
    assert view.btn_print.isEnabled()

    # Verificar que NUNCA se muestre el código de barras en los widgets de la fila
    item_widget = view.cart_layout.itemAt(0).widget()
    assert isinstance(item_widget, CartItemWidget)
    labels = item_widget.findChildren(QLabel)
    for lbl in labels:
        assert "779001" not in lbl.text()

    # Escanear el mismo producto por segunda vez (debe acumular cantidad)
    view.handle_barcode("779001")
    assert view.cart.item_count == 1
    assert view.cart.items[0].quantity == Decimal("2")
    assert view.lbl_total_amount.text() == "$ 2.400,00"


def test_pos_view_last_added_item_on_top(qapp, repos):
    prod_repo, sale_repo = repos
    prod1 = Product(barcode="901", name="Primero", price=Decimal("100.00"))
    prod2 = Product(barcode="902", name="Segundo", price=Decimal("200.00"))
    prod_repo.upsert(prod1)
    prod_repo.upsert(prod2)

    view = PosView(product_repo=prod_repo, sale_repo=sale_repo)
    view.handle_barcode("901")
    view.handle_barcode("902")

    # El último escaneado queda en el índice 0 (modelo y primera fila visual)
    assert [item.name for item in view.cart.items] == ["Segundo", "Primero"]
    top_row = view.cart_layout.itemAt(0).widget()
    assert isinstance(top_row, CartItemWidget)
    assert top_row.index == 0
    assert view.cart_scroll.verticalScrollBar().value() == 0

    # Re-escanear el primero lo sube al tope y acumula cantidad
    view.handle_barcode("901")
    assert [item.name for item in view.cart.items] == ["Primero", "Segundo"]
    assert view.cart.items[0].quantity == Decimal("2")
    top_row = view.cart_layout.itemAt(0).widget()
    assert isinstance(top_row, CartItemWidget)
    assert top_row.index == 0
    assert view.cart_scroll.verticalScrollBar().value() == 0


def test_pos_view_handle_barcode_not_found(qapp, repos):
    prod_repo, sale_repo = repos
    view = PosView(product_repo=prod_repo, sale_repo=sale_repo)

    view.handle_barcode("99999999")
    assert view.cart.is_empty
    assert view.lbl_total_amount.text() == "$ 0,00"
    assert not view.status_notice.isHidden()
    assert "no encontrado" in view.status_notice.text().lower()
    assert view.status_notice.property("error") == "true"


def test_pos_view_add_from_verifier(qapp, memory_db):
    prod_repo = ProductRepository(memory_db)
    sale_repo = SaleRepository(memory_db)
    prod = Product(
        barcode="779888",
        name="Queso Cremoso 1kg",
        price=Decimal("4500.00"),
        category="lacteos",
    )
    prod_repo.upsert(prod)

    window = MainWindow(product_repo=prod_repo, sale_repo=sale_repo)

    # Escaneo en Verificador
    window._on_barcode_scanned("779888")
    assert window.stack.currentIndex() == 0
    assert window.verifier_view.current_product == prod

    # Tocar botón "AGREGAR A LA VENTA"
    window.verifier_view.btn_add_to_sale.click()

    # Debe cambiar automáticamente a la pestaña SUMA / TICKET
    assert window.stack.currentIndex() == 1
    assert window.btn_pos.isChecked()

    # El producto debe estar en el carrito del POS
    assert window.pos_view.cart.item_count == 1
    assert window.pos_view.cart.items[0].name == "Queso Cremoso 1kg"
    assert window.pos_view.cart.total == Decimal("4500.00")
    window.close()


def test_pos_view_touch_keypad_and_quick_rubros(qapp, repos):
    prod_repo, sale_repo = repos
    view = PosView(product_repo=prod_repo, sale_repo=sale_repo)

    # 1. Intentar agregar un rubro rápido sin importe ingresado
    rubro_btns = view.findChildren(QPushButton, "quickRubroBtn")
    assert len(rubro_btns) >= 3
    verduleria_btn = [b for b in rubro_btns if b.text() == "Verdulería"][0]

    verduleria_btn.click()
    assert view.cart.is_empty
    assert "tipee un importe" in view.status_notice.text().lower()

    # 2. Tipear '1', '5', '0', '0'
    view._on_keypad_pressed("1")
    view._on_keypad_pressed("5")
    view._on_keypad_pressed("0")
    view._on_keypad_pressed("0")
    assert view.visor_display.text() == "$ 1.500,00"

    # 3. Tocar botón "Verdulería"
    verduleria_btn.click()
    assert view.cart.item_count == 1
    item = view.cart.items[0]
    assert item.name == "Verdulería"
    assert item.unit_price == Decimal("1500.00")
    assert item.category == "verduleria"
    assert view.visor_display.text() == "$ 0,00"

    # 4. Tipear con decimales usando coma: '7', '5', ',', '5'
    view._on_keypad_pressed("7")
    view._on_keypad_pressed("5")
    view._on_keypad_pressed(",")
    view._on_keypad_pressed("5")

    fiambreria_btn = [b for b in rubro_btns if b.text() == "Fiambrería"][0]
    fiambreria_btn.click()

    assert view.cart.item_count == 2
    # El último agregado (Fiambrería) va arriba de todo (índice 0)
    assert view.cart.items[0].name == "Fiambrería"
    assert view.cart.items[0].unit_price == Decimal("75.50")
    assert view.lbl_total_amount.text() == "$ 1.575,50"


def test_pos_view_keypad_backspace_and_clear(qapp, repos):
    prod_repo, sale_repo = repos
    view = PosView(product_repo=prod_repo, sale_repo=sale_repo)

    view._on_keypad_pressed("2")
    view._on_keypad_pressed("5")
    view._on_keypad_pressed("0")
    assert view.visor_display.text() == "$ 250,00"

    # Backspace (Borrar)
    view._on_keypad_pressed("Borrar")
    assert view.visor_display.text() == "$ 25,00"

    # Clear (C)
    view._on_keypad_pressed("C")
    assert view.visor_display.text() == "$ 0,00"
    assert view._visor_buffer == ""


def test_pos_view_quantity_controls_and_delete(qapp, repos):
    prod_repo, sale_repo = repos
    prod1 = Product(barcode="101", name="Pan Lactal", price=Decimal("1000.00"))
    prod2 = Product(barcode="102", name="Manteca 200g", price=Decimal("1500.00"))
    prod_repo.upsert(prod1)
    prod_repo.upsert(prod2)

    view = PosView(product_repo=prod_repo, sale_repo=sale_repo)
    view.handle_barcode("101")
    view.handle_barcode("102")

    assert view.cart.item_count == 2
    assert view.cart.total == Decimal("2500.00")

    # El último agregado (Manteca) ocupa la primera fila
    assert view.cart.items[0].name == "Manteca 200g"
    row0 = view.cart_layout.itemAt(0).widget()
    assert isinstance(row0, CartItemWidget)
    assert row0.index == 0

    # Presionar '+'
    row0.findChild(QPushButton, "btnCartPlus").click()
    assert view.cart.items[0].quantity == Decimal("2")
    assert view.cart.total == Decimal("4000.00")

    # Presionar '-'
    row0 = view.cart_layout.itemAt(0).widget()
    row0.findChild(QPushButton, "btnCartMinus").click()
    assert view.cart.items[0].quantity == Decimal("1")
    assert view.cart.total == Decimal("2500.00")

    # Presionar '-' nuevamente con cantidad 1 (debe borrar el ítem)
    row0 = view.cart_layout.itemAt(0).widget()
    row0.findChild(QPushButton, "btnCartMinus").click()
    assert view.cart.item_count == 1
    assert view.cart.items[0].name == "Pan Lactal"
    assert view.cart.total == Decimal("1000.00")

    # Presionar 'X' para borrar el ítem restante
    row_remaining = view.cart_layout.itemAt(0).widget()
    row_remaining.findChild(QPushButton, "btnCartRemove").click()
    assert view.cart.is_empty
    assert view.lbl_total_amount.text() == "$ 0,00"
    assert not view.btn_print.isEnabled()


def test_pos_view_new_sale_confirmation(qapp, repos):
    prod_repo, sale_repo = repos
    prod = Product(barcode="201", name="Azúcar 1kg", price=Decimal("900.00"))
    prod_repo.upsert(prod)

    view = PosView(product_repo=prod_repo, sale_repo=sale_repo)

    # 1. Carrito vacío: no pide confirmación
    view.btn_new_sale.click()
    assert view.cart.is_empty

    # 2. Con ítems: usuario cancela confirmación (No)
    view.handle_barcode("201")
    assert view.cart.item_count == 1

    with patch(
        "src.ui.pos_view.ConfirmDialog.ask", return_value=False
    ):
        view.btn_new_sale.click()
        assert view.cart.item_count == 1
        assert view.cart.total == Decimal("900.00")

    # 3. Con ítems: usuario acepta confirmación (Yes)
    with patch(
        "src.ui.pos_view.ConfirmDialog.ask", return_value=True
    ):
        view.btn_new_sale.click()
        assert view.cart.is_empty
        assert view.lbl_total_amount.text() == "$ 0,00"
        assert not view.btn_print.isEnabled()


def test_pos_view_print_sale_stores_sqlite_and_prints(qapp, repos):
    prod_repo, sale_repo = repos
    prod = Product(barcode="301", name="Aceite Girasol 900ml", price=Decimal("1800.00"))
    prod_repo.upsert(prod)

    mock_printer = MockPrinter(width=32)
    view = PosView(
        product_repo=prod_repo,
        sale_repo=sale_repo,
        printer=mock_printer,
    )

    # Agregar producto y rubro rápido
    view.handle_barcode("301")
    view._on_keypad_pressed("5")
    view._on_keypad_pressed("0")
    view._on_keypad_pressed("0")
    rubro_btns = view.findChildren(QPushButton, "quickRubroBtn")
    rubro_btns[0].click()  # Verdulería $500

    assert view.cart.item_count == 2
    expected_total = Decimal("2300.00")
    assert view.cart.total == expected_total

    # Cobrar e imprimir
    view.btn_print.click()

    # 1. Verificación de almacenamiento en SQLite
    assert view.last_saved_sale is not None
    sale_id = view.last_saved_sale.id
    assert sale_id is not None

    db_sale = sale_repo.get_by_id(sale_id)
    assert db_sale is not None
    assert db_sale.total == expected_total
    assert len(db_sale.items) == 2
    # El carrito invierte el orden: el último agregado (Verdulería) va primero
    assert db_sale.items[0].name == "Verdulería"
    assert db_sale.items[1].name == "Aceite Girasol 900ml"

    # 2. Verificación de salida de ticket en MockPrinter
    assert view.last_printed_ticket is not None
    ticket = view.last_printed_ticket
    assert STORE_NAME in ticket
    assert f"Ticket #{sale_id}" in ticket
    assert "Aceite Girasol 900ml" in ticket
    assert "TOTAL:" in ticket
    assert "$2300.00" in ticket

    # 3. Verificación de limpieza del estado del POS
    assert view.cart.is_empty
    assert view.lbl_total_amount.text() == "$ 0,00"
    assert not view.btn_print.isEnabled()
    assert not view.status_notice.isHidden()
    assert f"Venta #{sale_id} cobrada" in view.status_notice.text()


def test_pos_view_scanned_barcode_in_main_window_pos_tab(qapp, memory_db):
    prod_repo = ProductRepository(memory_db)
    sale_repo = SaleRepository(memory_db)
    prod = Product(
        barcode="555001",
        name="Cerveza Quilmes 1L",
        price=Decimal("2100.00"),
    )
    prod_repo.upsert(prod)

    window = MainWindow(product_repo=prod_repo, sale_repo=sale_repo)

    # Cambiar a la pestaña SUMA / TICKET
    window.btn_pos.click()
    assert window.stack.currentIndex() == 1

    # Escanear código
    window._on_barcode_scanned("555001")

    # Debe haberse agregado al carrito de pos_view
    assert window.pos_view.cart.item_count == 1
    assert window.pos_view.cart.items[0].name == "Cerveza Quilmes 1L"
    assert window.pos_view.cart.total == Decimal("2100.00")
    window.close()

