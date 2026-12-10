from __future__ import annotations

from decimal import Decimal

from src.constants import STORE_NAME, STORE_SUBTITLE
from src.domain.models import CartItem, Sale
from src.hardware.printer_escpos import EscPosPrinter
from src.hardware.printer_mock import MockPrinter
from src.hardware.ticket_format import format_quantity, format_ticket


def test_format_quantity() -> None:
    assert format_quantity(Decimal("1")) == "1"
    assert format_quantity(Decimal("2.00")) == "2"
    assert format_quantity(Decimal("0.5")) == "0.5"
    assert format_quantity(Decimal("0.750")) == "0.75"
    assert format_quantity(Decimal("1.234")) == "1.234"


def test_format_ticket_basic() -> None:
    items = [
        CartItem(name="Leche Entera 1L", unit_price=Decimal("1200.00"), quantity=Decimal("2")),
        CartItem(name="Pan Frances kg", unit_price=Decimal("2500.00"), quantity=Decimal("0.5")),
    ]
    sale = Sale(items=items, id=42, created_at="2025-05-10T14:30:00")

    ticket = format_ticket(sale, width=32)

    lines = ticket.splitlines()

    # Validar que NINGUNA línea supere los 32 caracteres
    for idx, line in enumerate(lines):
        assert len(line) <= 32, f"Línea {idx} excede 32 chars ({len(line)}): '{line}'"

    # Validar que el nombre del negocio y subtítulo están en el ticket
    assert STORE_NAME in ticket
    assert STORE_SUBTITLE in ticket
    assert "Ticket #42" in ticket
    assert "10/05/2025 14:30" in ticket

    # Validar productos y totales
    assert "Leche Entera 1L" in ticket
    assert "2 x $1200.00" in ticket
    assert "$2400.00" in ticket
    assert "0.5 x $2500.00" in ticket
    assert "$1250.00" in ticket
    assert "$3650.00" in ticket


def test_format_ticket_long_names_and_accents() -> None:
    items = [
        CartItem(
            name="Queso Cremoso Extra Muzzarella Selección Especial Ñandú 500g",
            unit_price=Decimal("4500.50"),
            quantity=Decimal("1"),
        ),
        CartItem(
            name="Fiambre de Cerdo Cocido Ración Promoción y Calidad Garantizada",
            unit_price=Decimal("3200.00"),
            quantity=Decimal("0.75"),
        ),
    ]
    sale = Sale(items=items, created_at="2025-12-01T10:00:00")

    ticket = format_ticket(sale, width=32)
    lines = ticket.splitlines()

    # Cada línea <= 32 caracteres
    for idx, line in enumerate(lines):
        assert len(line) <= 32, f"Línea {idx} excede 32 chars ({len(line)}): '{line}'"

    # Caracteres especiales y tildes conservados
    assert "Ñandú" in ticket
    assert "Selección" in ticket
    assert "Promoción" in ticket


def test_format_ticket_empty_sale() -> None:
    sale = Sale(items=[])
    ticket = format_ticket(sale, width=32)
    lines = ticket.splitlines()

    for line in lines:
        assert len(line) <= 32

    assert "Sin ítems" in ticket
    assert "TOTAL:" in ticket
    assert "$0.00" in ticket


def test_mock_printer(capsys) -> None:
    items = [
        CartItem(name="Yerba Mate 500g", unit_price=Decimal("1800.00"), quantity=Decimal("1")),
    ]
    sale = Sale(items=items, id=101)

    printer = MockPrinter(width=32)
    ticket_text = printer.print_sale(sale)

    captured = capsys.readouterr()
    stdout = captured.out

    # La salida en consola contiene el marco +---------------+ y las líneas encerradas
    assert "+--------------------------------+" in stdout

    # Cada línea del ticket original aparece en el recuadro formateado con | ... |
    for line in ticket_text.splitlines():
        expected_boxed = f"|{line.ljust(32)}|"
        assert expected_boxed in stdout

    # Devuelve el texto plano del ticket
    assert "Yerba Mate 500g" in ticket_text
    assert "$1800.00" in ticket_text


def test_escpos_printer_no_hardware_crash() -> None:
    # Probar que EscPosPrinter no crashea sin hardware conectado
    items = [
        CartItem(name="Azúcar 1kg", unit_price=Decimal("950.00"), quantity=Decimal("3")),
    ]
    sale = Sale(items=items, id=202)

    # Instanciado sin IDs o con IDs dummy
    printer_no_ids = EscPosPrinter(width=32)
    ticket_text_1 = printer_no_ids.print_sale(sale)
    assert "Azúcar 1kg" in ticket_text_1
    assert "$2850.00" in ticket_text_1

    printer_with_ids = EscPosPrinter(vendor_id=0x1234, product_id=0x5678, width=32)
    ticket_text_2 = printer_with_ids.print_sale(sale)
    assert "Azúcar 1kg" in ticket_text_2
    assert "$2850.00" in ticket_text_2
