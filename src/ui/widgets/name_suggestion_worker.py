from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import QWidget


class NameSuggestionWorker(QThread):
    """Busca un nombre sugerido en OpenFoodFacts fuera del hilo de la UI."""

    suggested = pyqtSignal(str)

    def __init__(
        self,
        barcode: str,
        suggester: Callable[[str], str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.barcode = barcode
        self.suggester = suggester

    def run(self) -> None:
        try:
            name = self.suggester(self.barcode)
        except Exception:
            name = ""
        self.suggested.emit(str(name or "").strip())
