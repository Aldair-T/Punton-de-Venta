from __future__ import annotations

import logging
from typing import Any

from config import parse_hex_or_int, settings
from src.domain.models import Sale
from src.hardware.printer_base import TicketPrinter
from src.hardware.ticket_format import format_ticket

logger = logging.getLogger(__name__)


class EscPosPrinter(TicketPrinter):
    """Impresora ESC/POS para térmicas de 58 mm (~32 cols).

    Utiliza `python-escpos` y soporte para encodear CP858 / CP850.
    Si no hay impresora física conectada o falla la comunicación USB,
    captura las excepciones sin crashear y retorna el ticket formateado.
    """

    def __init__(
        self,
        vendor_id: int | str | None = None,
        product_id: int | str | None = None,
        width: int = 32,
        codepage: str | None = None,
    ) -> None:
        self.vendor_id = (
            parse_hex_or_int(vendor_id)
            if vendor_id is not None
            else settings.printer_vendor_id
        )
        self.product_id = (
            parse_hex_or_int(product_id)
            if product_id is not None
            else settings.printer_product_id
        )
        self.width = width
        self.codepage = codepage or settings.printer_codepage

    def print_sale(self, sale: Sale) -> str:
        ticket_text = format_ticket(sale, width=self.width)
        self._try_print_escpos(ticket_text)
        return ticket_text

    def _try_print_escpos(self, ticket_text: str) -> None:
        if self.vendor_id is None or self.product_id is None:
            logger.warning("EscPosPrinter: No se configuraron vendor_id y product_id USB.")
            return

        try:
            from escpos.printer import Usb

            printer: Any = Usb(self.vendor_id, self.product_id)
            try:
                try:
                    printer.charcode(self.codepage)
                except Exception as e:
                    logger.warning(
                        "EscPosPrinter: No se pudo configurar codepage %s: %s",
                        self.codepage,
                        e,
                    )

                printer.text(ticket_text + "\n")

                try:
                    printer.cut()
                except Exception:
                    printer.text("\n\n\n")
            finally:
                try:
                    printer.close()
                except Exception:
                    pass
        except Exception as err:
            logger.warning(
                "EscPosPrinter: Fallo al imprimir (impresora no conectada o error USB): %s",
                err,
            )
