from decimal import Decimal

import pytest
from PyQt6.QtWidgets import QApplication

from src.domain.models import Product
from src.ui.verifier_view import VerifierView, format_currency_ar


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_format_currency_ar():
    assert format_currency_ar(3200) == "$ 3.200"
    assert format_currency_ar(3200.5) == "$ 3.200,50"
    assert format_currency_ar(Decimal("3200.50")) == "$ 3.200,50"
    assert format_currency_ar("1500000.75") == "$ 1.500.000,75"
    assert format_currency_ar(0) == "$ 0"


def test_verifier_view_initial_idle_state(qapp):
    view = VerifierView()

    assert view.current_state == VerifierView.STATE_IDLE
    assert view.current_product is None


def test_verifier_view_show_product(qapp):
    view = VerifierView()
    product = Product(
        barcode="7790742050018",
        name="Leche Entera La Serenísima 1L",
        price=Decimal("1250.00"),
        category="lacteos",
    )

    view.show_product(product)

    assert view.current_state == VerifierView.STATE_FOUND
    assert view.current_product == product
    assert view.lbl_product_name.text() == "Leche Entera La Serenísima 1L"
    assert view.lbl_product_price.text() == "$ 1.250"
    assert "LACTEOS" in view.lbl_product_category.text()


def test_verifier_view_show_not_found(qapp):
    view = VerifierView()

    view.show_not_found("999999999")

    assert view.current_state == VerifierView.STATE_NOT_FOUND
    assert view.current_product is None
    assert "999999999" in view.lbl_not_found_code.text()


def test_verifier_view_consecutive_scans(qapp):
    view = VerifierView()
    p1 = Product(barcode="111", name="Prod 1", price=Decimal("100"))
    p2 = Product(barcode="222", name="Prod 2", price=Decimal("200"))

    # Escaneo 1: producto 1
    view.show_product(p1)
    assert view.current_state == VerifierView.STATE_FOUND
    assert view.lbl_product_name.text() == "Prod 1"

    # Escaneo 2: no encontrado
    view.show_not_found("333")
    assert view.current_state == VerifierView.STATE_NOT_FOUND

    # Escaneo 3: producto 2
    view.show_product(p2)
    assert view.current_state == VerifierView.STATE_FOUND
    assert view.lbl_product_name.text() == "Prod 2"

    # Escaneo 4: reposo
    view.show_idle()
    assert view.current_state == VerifierView.STATE_IDLE


def test_verifier_view_add_to_sale_signal(qapp):
    view = VerifierView()
    product = Product(
        barcode="7790742050018",
        name="Yerba Playadito 500g",
        price=Decimal("2800.00"),
    )
    emitted_products: list[Product] = []
    view.add_to_sale_requested.connect(emitted_products.append)

    view.show_product(product)
    view.btn_add_to_sale.click()

    assert len(emitted_products) == 1
    assert emitted_products[0] == product
