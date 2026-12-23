from __future__ import annotations

import logging
from abc import ABC, abstractmethod

from src.domain.models import format_currency

logger = logging.getLogger(__name__)


class LabelPrinter(ABC):
    """Interfaz común para impresoras de carteles de precio."""

    @abstractmethod
    def print_price_tag(self, name: str, price: float, barcode: str = "") -> None:
        """Imprime un cartel de precio.

        La implementación real (Bluetooth) se conectará más adelante. Por ahora
        el flujo de guardado depende sólo de esta interfaz.
        """
        pass


class MockLabelPrinter(LabelPrinter):
    """Impresora simulada de desarrollo: muestra el cartel en consola."""

    def print_price_tag(self, name: str, price: float, barcode: str = "") -> None:
        price_text = format_currency(price)
        code_text = f" [{barcode}]" if barcode else ""
        message = f"[CARTEL PRECIO]{code_text} {name} -> {price_text}"
        print(message)
        logger.info(message)


class NullLabelPrinter(LabelPrinter):
    """Implementación no-op para producción hasta conectar la impresora Bluetooth."""

    def print_price_tag(self, name: str, price: float, barcode: str = "") -> None:
        return None
