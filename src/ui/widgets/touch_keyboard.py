from __future__ import annotations

from typing import Protocol

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QGridLayout,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)


class TextTarget(Protocol):
    """Destino mínimo que sabe insertar y borrar texto (QLineEdit o TouchField)."""

    def insert(self, text: str) -> None: ...

    def backspace(self) -> None: ...


class TouchKeyboard(QWidget):
    """Teclado táctil reutilizable con distribución QWERTY y numérica entera.

    No conoce la lógica de negocio: sólo inserta texto o borra caracteres en el
    destino que se le indique con `set_target()`. De esta forma puede usarse tanto
    en el alta rápida como en el gestor continuo de productos.
    """

    MODE_TEXT = 0
    MODE_NUMERIC = 1

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("productFormKeyboard")
        self._target: TextTarget | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(0)

        self.stack = QStackedWidget()
        self.stack.setObjectName("productFormKeyboardStack")
        self.stack.addWidget(self._build_qwerty_keyboard())
        self.stack.addWidget(self._build_numeric_keyboard())
        layout.addWidget(self.stack)

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------
    def set_target(self, target: TextTarget | None) -> None:
        """Define el campo sobre el que escribirán las teclas."""
        self._target = target

    def set_mode(self, mode: str) -> None:
        """Cambia entre teclado alfabético ('text') y numérico entero ('numeric')."""
        if mode == "numeric":
            self.stack.setCurrentIndex(self.MODE_NUMERIC)
        else:
            self.stack.setCurrentIndex(self.MODE_TEXT)

    def current_mode(self) -> str:
        return (
            "numeric"
            if self.stack.currentIndex() == self.MODE_NUMERIC
            else "text"
        )

    def insert_text(self, text: str) -> None:
        if self._target is not None:
            self._target.insert(text)

    def backspace(self) -> None:
        if self._target is not None:
            self._target.backspace()

    # ------------------------------------------------------------------
    # Construcción de teclados
    # ------------------------------------------------------------------
    def _build_qwerty_keyboard(self) -> QWidget:
        page = QWidget()
        page.setObjectName("productFormKeyboardPage")
        grid = QGridLayout(page)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(6)

        rows = [
            ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"],
            ["Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P"],
            ["A", "S", "D", "F", "G", "H", "J", "K", "L", "Ñ"],
            ["Z", "X", "C", "V", "B", "N", "M", ",", ".", "-"],
        ]

        for row_index, row in enumerate(rows):
            for col_index, key in enumerate(row):
                button = self._make_key_button(key)
                button.clicked.connect(
                    lambda _, text=key: self.insert_text(text)
                )
                grid.addWidget(button, row_index, col_index)
                grid.setColumnStretch(col_index, 1)

        self.btn_space = self._make_key_button("ESPACIO")
        self.btn_space.clicked.connect(lambda: self.insert_text(" "))
        grid.addWidget(self.btn_space, 4, 0, 1, 7)

        self.btn_qwerty_backspace = self._make_key_button("⌫  BORRAR")
        self.btn_qwerty_backspace.setObjectName("productFormKbBackBtn")
        self.btn_qwerty_backspace.clicked.connect(self.backspace)
        grid.addWidget(self.btn_qwerty_backspace, 4, 7, 1, 3)

        return page

    def _build_numeric_keyboard(self) -> QWidget:
        page = QWidget()
        page.setObjectName("productFormKeyboardPage")
        grid = QGridLayout(page)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)

        buttons = [
            ("7", 0, 0),
            ("8", 0, 1),
            ("9", 0, 2),
            ("4", 1, 0),
            ("5", 1, 1),
            ("6", 1, 2),
            ("1", 2, 0),
            ("2", 2, 1),
            ("3", 2, 2),
        ]
        for text, row, col in buttons:
            button = self._make_key_button(text)
            button.setMinimumHeight(62)
            button.clicked.connect(
                lambda _, value=text: self.insert_text(value)
            )
            grid.addWidget(button, row, col)
            grid.setColumnStretch(col, 1)

        self.btn_numeric_backspace = self._make_key_button("⌫  BORRAR")
        self.btn_numeric_backspace.setObjectName("productFormKbBackBtn")
        self.btn_numeric_backspace.setMinimumHeight(62)
        self.btn_numeric_backspace.clicked.connect(self.backspace)
        grid.addWidget(self.btn_numeric_backspace, 0, 3, 4, 1)
        grid.setColumnStretch(3, 2)

        # El 0 (2 columnas) y el 00 (1 columna) completan la última fila
        self.btn_zero = self._make_key_button("0")
        self.btn_zero.setMinimumHeight(62)
        self.btn_zero.clicked.connect(lambda: self.insert_text("0"))
        grid.addWidget(self.btn_zero, 3, 0, 1, 2)

        self.btn_double_zero = self._make_key_button("00")
        self.btn_double_zero.setMinimumHeight(62)
        self.btn_double_zero.clicked.connect(lambda: self.insert_text("00"))
        grid.addWidget(self.btn_double_zero, 3, 2, 1, 1)

        return page

    def _make_key_button(self, text: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("productFormKbBtn")
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setMinimumHeight(54)
        return button
