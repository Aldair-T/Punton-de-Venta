from __future__ import annotations

from src.hardware.label_printer import (
    LabelPrinter,
    MockLabelPrinter,
    NullLabelPrinter,
)


def test_mock_label_printer_prints_price_tag(capsys) -> None:
    printer = MockLabelPrinter()

    assert isinstance(printer, LabelPrinter)
    printer.print_price_tag("Yerba Mate 500g", 1234.5, "779001")

    output = capsys.readouterr().out
    assert "[CARTEL PRECIO]" in output
    assert "Yerba Mate 500g" in output
    assert "$ 1.234,50" in output
    assert "779001" in output


def test_null_label_printer_is_noop(capsys) -> None:
    printer = NullLabelPrinter()

    assert isinstance(printer, LabelPrinter)
    assert printer.print_price_tag("Producto", 100.0, "123") is None
    assert capsys.readouterr().out == ""
