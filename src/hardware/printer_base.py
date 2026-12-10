from __future__ import annotations

from abc import ABC, abstractmethod

from src.domain.models import Sale


class TicketPrinter(ABC):
    """Interfaz base para impresoras de tickets POS."""

    @abstractmethod
    def print_sale(self, sale: Sale) -> str:
        """Formatea e imprime una venta.

        Retorna el texto del ticket generado.
        """
        pass
