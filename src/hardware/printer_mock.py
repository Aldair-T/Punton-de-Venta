from __future__ import annotations

import sys

from src.domain.models import Sale
from src.hardware.printer_base import TicketPrinter
from src.hardware.ticket_format import format_ticket


class MockPrinter(TicketPrinter):
    """Impresora simulada para entorno de desarrollo.

    Muestra el ticket en consola encerrado en un recuadro de 32 columnas y retorna el texto.
    """

    def __init__(self, width: int = 32) -> None:
        self.width = width

    def print_sale(self, sale: Sale) -> str:
        ticket_text = format_ticket(sale, width=self.width)
        boxed = self.format_boxed(ticket_text)
        try:
            print(boxed)
        except UnicodeEncodeError:
            stream = getattr(sys.stdout, "buffer", sys.stdout)
            stream.write(boxed.encode("utf-8", errors="replace") + b"\n")
        return ticket_text

    def format_boxed(self, text: str) -> str:
        top_border = "+" + "-" * self.width + "+"
        bottom_border = "+" + "-" * self.width + "+"
        boxed_lines = [top_border]
        for line in text.splitlines():
            padded = line.ljust(self.width)
            boxed_lines.append(f"|{padded}|")
        boxed_lines.append(bottom_border)
        return "\n".join(boxed_lines)
