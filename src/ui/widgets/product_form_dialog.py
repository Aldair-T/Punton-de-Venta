from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal, InvalidOperation

from PyQt6.QtCore import QEvent, QRegularExpression, Qt, QThread, pyqtSignal
from PyQt6.QtGui import QRegularExpressionValidator
from PyQt6.QtWidgets import (
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.services.openfoodfacts import suggest_name_openfoodfacts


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


class ProductFormDialog(QDialog):
    """Modal táctil para cargar un producto nuevo con teclado QWERTY/numérico propio."""

    def __init__(
        self,
        barcode: str,
        parent: QWidget | None = None,
        name_suggester: Callable[[str], str] | None = None,
    ) -> None:
        super().__init__(parent)
        self.barcode = str(barcode).strip()
        self._name_suggester = name_suggester or suggest_name_openfoodfacts
        self._suggestion_worker: NameSuggestionWorker | None = None
        self._suggestion_started = False
        self._active_field = "name"

        self.setObjectName("productFormDialog")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setModal(True)
        self.setFixedSize(1180, 660)

        if parent is not None:
            parent_geo = parent.geometry()
            x = parent_geo.x() + (parent_geo.width() - self.width()) // 2
            y = parent_geo.y() + (parent_geo.height() - self.height()) // 2
            self.move(max(0, x), max(0, y))

        self._setup_ui()
        self._activate_field("name")
        self.name_edit.setFocus()

    # ------------------------------------------------------------------
    # Construcción de UI
    # ------------------------------------------------------------------
    def _setup_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(28, 20, 28, 20)
        main_layout.setSpacing(10)

        title = QLabel("CARGAR PRODUCTO NUEVO")
        title.setObjectName("productFormTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(title)

        # Botones grandes Cancelar / Guardar
        buttons_layout = QHBoxLayout()
        buttons_layout.setSpacing(18)

        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.setObjectName("productFormCancelBtn")
        self.btn_cancel.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_cancel.setMinimumHeight(62)
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_save = QPushButton("Guardar")
        self.btn_save.setObjectName("productFormSaveBtn")
        self.btn_save.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_save.setMinimumHeight(62)
        self.btn_save.clicked.connect(self._on_save_clicked)

        buttons_layout.addWidget(self.btn_cancel, 1)
        buttons_layout.addWidget(self.btn_save, 1)
        main_layout.addLayout(buttons_layout)
        
        
        # Código de barras fijo
        barcode_label = QLabel("CÓDIGO DE BARRAS")
        barcode_label.setObjectName("productFormFieldLabel")
        main_layout.addWidget(barcode_label)

        self.barcode_edit = QLineEdit(self.barcode)
        self.barcode_edit.setObjectName("productFormBarcode")
        self.barcode_edit.setReadOnly(True)
        self.barcode_edit.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.barcode_edit.setMinimumHeight(48)
        main_layout.addWidget(self.barcode_edit)

        # Campos Nombre y Precio
        fields_layout = QHBoxLayout()
        fields_layout.setSpacing(18)

        name_layout = QVBoxLayout()
        name_layout.setSpacing(5)
        name_label = QLabel("NOMBRE")
        name_label.setObjectName("productFormFieldLabel")
        self.name_edit = QLineEdit()
        self.name_edit.setObjectName("productFormName")
        self.name_edit.setPlaceholderText("Nombre del producto")
        self.name_edit.setMinimumHeight(58)
        self.name_edit.installEventFilter(self)
        self.name_edit.textChanged.connect(self._clear_error)
        name_layout.addWidget(name_label)
        name_layout.addWidget(self.name_edit)

        price_layout = QVBoxLayout()
        price_layout.setSpacing(5)
        price_label = QLabel("PRECIO ($)")
        price_label.setObjectName("productFormFieldLabel")
        self.price_edit = QLineEdit()
        self.price_edit.setObjectName("productFormPrice")
        self.price_edit.setPlaceholderText("0")
        self.price_edit.setMinimumHeight(58)
        self.price_edit.setValidator(
            QRegularExpressionValidator(QRegularExpression(r"^\d*$"))
        )
        self.price_edit.installEventFilter(self)
        self.price_edit.textChanged.connect(self._clear_error)
        price_layout.addWidget(price_label)
        price_layout.addWidget(self.price_edit)

        fields_layout.addLayout(name_layout, stretch=3)
        fields_layout.addLayout(price_layout, stretch=2)
        main_layout.addLayout(fields_layout)

        self.error_label = QLabel("")
        self.error_label.setObjectName("productFormErrorLabel")
        self.error_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.error_label.hide()
        main_layout.addWidget(self.error_label)


        # Teclado táctil integrado
        keyboard_container = QWidget()
        keyboard_container.setObjectName("productFormKeyboard")
        keyboard_layout = QVBoxLayout(keyboard_container)
        keyboard_layout.setContentsMargins(8, 8, 8, 8)
        keyboard_layout.setSpacing(0)

        self.keyboard_stack = QStackedWidget()
        self.keyboard_stack.setObjectName("productFormKeyboardStack")
        self.keyboard_stack.addWidget(self._build_qwerty_keyboard())
        self.keyboard_stack.addWidget(self._build_numeric_keyboard())
        keyboard_layout.addWidget(self.keyboard_stack)

        main_layout.addWidget(keyboard_container, stretch=1)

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
                    lambda _, text=key: self._insert_text(text)
                )
                grid.addWidget(button, row_index, col_index)
                grid.setColumnStretch(col_index, 1)

        self.btn_space = self._make_key_button("ESPACIO")
        self.btn_space.clicked.connect(lambda: self._insert_text(" "))
        grid.addWidget(self.btn_space, 4, 0, 1, 7)

        self.btn_qwerty_backspace = self._make_key_button("⌫  BORRAR")
        self.btn_qwerty_backspace.setObjectName("productFormKbBackBtn")
        self.btn_qwerty_backspace.clicked.connect(self._backspace)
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
                lambda _, value=text: self._insert_text(value)
            )
            grid.addWidget(button, row, col)
            grid.setColumnStretch(col, 1)

        self.btn_numeric_backspace = self._make_key_button("⌫  BORRAR")
        self.btn_numeric_backspace.setObjectName("productFormKbBackBtn")
        self.btn_numeric_backspace.setMinimumHeight(62)
        self.btn_numeric_backspace.clicked.connect(self._backspace)
        grid.addWidget(self.btn_numeric_backspace, 0, 3, 4, 1)
        grid.setColumnStretch(3, 2)

        # El 0 (2 columnas) y el 00 (1 columna) completan la última fila
        self.btn_zero = self._make_key_button("0")
        self.btn_zero.setMinimumHeight(62)
        self.btn_zero.clicked.connect(lambda: self._insert_text("0"))
        grid.addWidget(self.btn_zero, 3, 0, 1, 2)

        self.btn_double_zero = self._make_key_button("00")
        self.btn_double_zero.setMinimumHeight(62)
        self.btn_double_zero.clicked.connect(lambda: self._insert_text("00"))
        grid.addWidget(self.btn_double_zero, 3, 2, 1, 1)

        return page

    def _make_key_button(self, text: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("productFormKbBtn")
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setMinimumHeight(54)
        return button

    # ------------------------------------------------------------------
    # Sugerencia de nombre
    # ------------------------------------------------------------------
    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.start_name_suggestion()

    def start_name_suggestion(self) -> None:
        """Lanza la consulta a OpenFoodFacts una sola vez, en segundo plano."""
        if self._suggestion_started:
            return
        self._suggestion_started = True
        self._suggestion_worker = NameSuggestionWorker(
            barcode=self.barcode,
            suggester=self._name_suggester,
            parent=self,
        )
        self._suggestion_worker.suggested.connect(self._apply_suggested_name)
        self._suggestion_worker.start()

    def _apply_suggested_name(self, suggested: str) -> None:
        name = str(suggested or "").strip()
        if not name:
            return
        if self.name_edit.text().strip():
            return
        self.name_edit.setText(name)
        self.price_edit.setFocus()
        self.price_edit.selectAll()

    # ------------------------------------------------------------------
    # Teclado táctil
    # ------------------------------------------------------------------
    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.FocusIn:
            if watched is self.name_edit:
                self._activate_field("name")
            elif watched is self.price_edit:
                self._activate_field("price")
        return super().eventFilter(watched, event)

    def _activate_field(self, field: str) -> None:
        self._active_field = field
        if field == "price":
            self.keyboard_stack.setCurrentIndex(1)
        else:
            self.keyboard_stack.setCurrentIndex(0)

    def _target_edit(self) -> QLineEdit:
        return self.price_edit if self._active_field == "price" else self.name_edit

    def _insert_text(self, text: str) -> None:
        self._target_edit().insert(text)

    def _backspace(self) -> None:
        self._target_edit().backspace()

    # ------------------------------------------------------------------
    # Validación y resultado
    # ------------------------------------------------------------------
    def validate(self) -> tuple[bool, str]:
        name = self.name_edit.text().strip()
        if not name:
            return False, "Ingresá el nombre del producto."

        raw_price = self.price_edit.text().strip().replace(" ", "")
        if not raw_price:
            return False, "Ingresá un precio válido."

        try:
            # Solo se aceptan enteros: cualquier decimal (coma o punto) es inválido.
            price = Decimal(int(raw_price))
        except (ValueError, InvalidOperation):
            return False, "El precio debe ser un número entero."

        if not price.is_finite():
            return False, "El precio ingresado no es válido."
        if price < 0:
            return False, "El precio debe ser mayor o igual a $ 0."

        return True, ""

    def get_values(self) -> tuple[str, Decimal]:
        valid, message = self.validate()
        if not valid:
            raise ValueError(message)
        name = self.name_edit.text().strip()
        raw_price = self.price_edit.text().strip().replace(" ", "")
        price = Decimal(int(raw_price))
        return name, price

    def _on_save_clicked(self) -> None:
        valid, message = self.validate()
        if not valid:
            self._show_error(message)
            return
        self.accept()

    def _show_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_label.show()

    def _clear_error(self) -> None:
        if self.error_label.isVisible():
            self.error_label.clear()
            self.error_label.hide()

    def _wait_for_suggestion(self) -> None:
        # Evita destruir el QThread de sugerencia mientras sigue consultando la red.
        if self._suggestion_worker is not None and self._suggestion_worker.isRunning():
            self._suggestion_worker.wait(2500)

    def done(self, result: int) -> None:
        self._wait_for_suggestion()
        super().done(result)

    def closeEvent(self, event) -> None:
        self._wait_for_suggestion()
        super().closeEvent(event)
