from __future__ import annotations

import logging

from PyQt6.QtCore import QThread

from src.hardware.label_printer import LabelPrinter

logger = logging.getLogger(__name__)


class LabelPrintWorker(QThread):
    """Imprime el cartel de precio en segundo plano para no congelar la UI."""

    def __init__(
        self,
        printer: LabelPrinter,
        name: str,
        price: float,
        barcode: str,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.printer = printer
        self.name = name
        self.price = price
        self.barcode = barcode

    def run(self) -> None:
        try:
            self.printer.print_price_tag(self.name, self.price, self.barcode)
        except Exception:
            logger.exception("No se pudo imprimir el cartel de precio")
