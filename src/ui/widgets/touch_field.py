from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QLabel, QWidget


class TouchField(QLabel):
    """Campo de texto táctil basado en ``QLabel``.

    Reemplaza a ``QLineEdit`` para que Wayland nunca abra el teclado virtual del
    sistema (``squeekboard``): el widget no acepta foco, por lo que la edición la
    realizan el teclado táctil propio o el ``keyPressEvent`` del diálogo.

    Mantiene el valor en memoria y dibuja un *placeholder* gris cuando está vacío.
    El estado visual ``active`` (borde verde) y ``placeholder`` se resuelven en
    ``styles.qss`` mediante propiedades dinámicas.
    """

    clicked = pyqtSignal()
    changed = pyqtSignal(str)

    def __init__(
        self,
        placeholder: str = "",
        *,
        numeric: bool = False,
        read_only: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._value = ""
        self._placeholder = placeholder
        self._numeric = bool(numeric)
        self._read_only = bool(read_only)

        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        self._refresh()

    # ------------------------------------------------------------------
    # API compatible con el subconjunto de QLineEdit que usan los diálogos
    # ------------------------------------------------------------------
    def text(self) -> str:
        return self._value

    def setText(self, value: str) -> None:  # noqa: N802 - API de QLineEdit
        new_value = "" if value is None else str(value)
        if new_value == self._value:
            return
        self._value = new_value
        self._refresh()
        self.changed.emit(self._value)

    def clear(self) -> None:
        self.setText("")

    def insert(self, text: str) -> None:
        if self._read_only or not text:
            return
        self._value += str(text)
        self._refresh()
        self.changed.emit(self._value)

    def backspace(self) -> None:
        if self._read_only or not self._value:
            return
        self._value = self._value[:-1]
        self._refresh()
        self.changed.emit(self._value)

    def selectAll(self) -> None:  # noqa: N802 - API de QLineEdit
        """No-op: el campo táctil no maneja selección de texto."""

    def isReadOnly(self) -> bool:  # noqa: N802 - API de QLineEdit
        return self._read_only

    def is_numeric(self) -> bool:
        return self._numeric

    # ------------------------------------------------------------------
    # Estado visual
    # ------------------------------------------------------------------
    def set_active(self, active: bool) -> None:
        self.setProperty("active", bool(active))
        self._repolish()

    def _refresh(self) -> None:
        is_placeholder = self._value == ""
        self.setProperty("placeholder", is_placeholder)
        super().setText(self._placeholder if is_placeholder else self._value)
        self._repolish()

    def _repolish(self) -> None:
        style = self.style()
        style.unpolish(self)
        style.polish(self)
        self.update()

    # ------------------------------------------------------------------
    # Interacción táctil
    # ------------------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.clicked.emit()
        super().mousePressEvent(event)
