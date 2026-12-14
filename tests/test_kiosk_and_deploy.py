from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

from config import Settings, parse_bool, parse_hex_or_int
from src.domain.models import CartItem, Sale
from src.hardware.printer_escpos import EscPosPrinter
from src.ui.main_window import MainWindow


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_parse_hex_or_int():
    assert parse_hex_or_int("0x0416") == 1046
    assert parse_hex_or_int("0x5011") == 20497
    assert parse_hex_or_int("1046") == 1046
    assert parse_hex_or_int(1046) == 1046
    assert parse_hex_or_int("") is None
    assert parse_hex_or_int(None) is None
    assert parse_hex_or_int("invalid") is None


def test_parse_bool():
    assert parse_bool("true") is True
    assert parse_bool("1") is True
    assert parse_bool("YES") is True
    assert parse_bool("false") is False
    assert parse_bool("0") is False
    assert parse_bool("NO") is False
    assert parse_bool(None, default=True) is True
    assert parse_bool("unrecognized", default=True) is True


def test_config_settings_env_vars(monkeypatch):
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("PRINTER_VENDOR_ID", "0x0416")
    monkeypatch.setenv("PRINTER_PRODUCT_ID", "0x5011")
    monkeypatch.setenv("PRINTER_CODEPAGE", "CP850")
    monkeypatch.setenv("HIDE_CURSOR_IN_PROD", "false")

    s = Settings()
    assert s.is_prod is True
    assert s.printer_vendor_id == 0x0416
    assert s.printer_product_id == 0x5011
    assert s.printer_codepage == "CP850"
    assert s.hide_cursor_in_prod is False


def test_main_window_dev_mode(qapp, monkeypatch):
    dev_settings = Settings(env="dev", window_width=1280, window_height=720)
    monkeypatch.setattr("src.ui.main_window.settings", dev_settings)

    window = MainWindow()
    try:
        assert window.maximumSize().width() == 1280
        assert window.maximumSize().height() == 720
    finally:
        window.close()


def test_main_window_prod_kiosk_mode(qapp, monkeypatch):
    prod_settings = Settings(env="prod", hide_cursor_in_prod=True)
    monkeypatch.setattr("src.ui.main_window.settings", prod_settings)

    window = MainWindow()
    try:
        flags = window.windowFlags()
        assert bool(flags & Qt.WindowType.FramelessWindowHint) is True
    finally:
        window.close()


def test_escpos_printer_handles_usb_error(monkeypatch):
    printer = EscPosPrinter(
        vendor_id="0x0416",
        product_id="0x5011",
        width=32,
        codepage="CP858",
    )
    assert printer.vendor_id == 1046
    assert printer.product_id == 20497

    sample_sale = Sale(
        items=[
            CartItem(
                name="Galletitas Ñandú 100g",
                unit_price=Decimal("150.00"),
                quantity=Decimal("2"),
                barcode="7791234567890",
            )
        ],
        total=Decimal("300.00"),
    )

    mock_usb_module = MagicMock()
    mock_usb_module.Usb.side_effect = Exception("USB Device Not Found")

    with patch.dict("sys.modules", {"escpos.printer": mock_usb_module}):
        output = printer.print_sale(sample_sale)
        assert "Galletitas Ñandú" in output
        assert "TOTAL:" in output


def test_escpos_printer_handles_missing_vendor_product_ids():
    printer = EscPosPrinter(vendor_id=None, product_id=None)
    sample_sale = Sale(
        items=[
            CartItem(
                name="Producto Prueba",
                unit_price=Decimal("100.00"),
                quantity=Decimal("1"),
                barcode="123456",
            )
        ],
        total=Decimal("100.00"),
    )
    output = printer.print_sale(sample_sale)
    assert "Producto Prueba" in output
