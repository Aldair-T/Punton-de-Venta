from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal, InvalidOperation

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.services.openfoodfacts import suggest_name_openfoodfacts
from src.ui.widgets.name_suggestion_worker import NameSuggestionWorker
from src.ui.widgets.touch_field import TouchField
from src.ui.widgets.touch_keyboard import TouchKeyboard


class ProductFormDialog(QDialog):
    """Modal táctil para cargar un producto nuevo con teclado QWERTY/numérico propio.

    Los campos son ``TouchField`` (QLabel sin foco) para que Wayland / squeekboard
    no levanten el teclado virtual del sistema. El diálogo concentra el teclado
    físico y el lector USB HID mediante ``keyPressEvent``.
    """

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
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        if parent is not None:
            parent_geo = parent.geometry()
            x = parent_geo.x() + (parent_geo.width() - self.width()) // 2
            y = parent_geo.y() + (parent_geo.height() - self.height()) // 2
            self.move(max(0, x), max(0, y))

        self._setup_ui()
        self._activate_field("name")
        self.setFocus()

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

        # Código de barras fijo (solo lectura, sin teclado del sistema)
        barcode_label = QLabel("CÓDIGO DE BARRAS")
        barcode_label.setObjectName("productFormFieldLabel")
        main_layout.addWidget(barcode_label)

        self.barcode_edit = TouchField(read_only=True)
        self.barcode_edit.setObjectName("productFormBarcode")
        self.barcode_edit.setMinimumHeight(48)
        self.barcode_edit.setText(self.barcode)
        self.barcode_edit.clicked.connect(lambda: self._activate_field("barcode"))
        main_layout.addWidget(self.barcode_edit)

        # Campos Nombre y Precio
        fields_layout = QHBoxLayout()
        fields_layout.setSpacing(18)

        name_layout = QVBoxLayout()
        name_layout.setSpacing(5)
        name_label = QLabel("NOMBRE")
        name_label.setObjectName("productFormFieldLabel")
        self.name_edit = TouchField("Nombre del producto")
        self.name_edit.setObjectName("productFormName")
        self.name_edit.setMinimumHeight(58)
        self.name_edit.clicked.connect(lambda: self._activate_field("name"))
        self.name_edit.changed.connect(self._clear_error)
        name_layout.addWidget(name_label)
        name_layout.addWidget(self.name_edit)

        price_layout = QVBoxLayout()
        price_layout.setSpacing(5)
        price_label = QLabel("PRECIO ($)")
        price_label.setObjectName("productFormFieldLabel")
        self.price_edit = TouchField("0", numeric=True)
        self.price_edit.setObjectName("productFormPrice")
        self.price_edit.setMinimumHeight(58)
        self.price_edit.clicked.connect(lambda: self._activate_field("price"))
        self.price_edit.changed.connect(self._clear_error)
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

        # Teclado táctil integrado (widget compartido)
        self.touch_keyboard = TouchKeyboard()
        self.keyboard_stack = self.touch_keyboard.stack
        main_layout.addWidget(self.touch_keyboard, stretch=1)

    # ------------------------------------------------------------------
    # Sugerencia de nombre
    # ------------------------------------------------------------------
    def showEvent(self, event) -> None:
        super().showEvent(event)
        # Resguardo: si squeekboard quedó abierto tras cerrar otro diálogo (Wi-Fi),
        # ocultarlo y reclamar el foco limpio para esta ventana modal.
        self._hide_system_input_method()
        QTimer.singleShot(0, self._claim_focus)
        self.start_name_suggestion()

    def _claim_focus(self) -> None:
        """Reclama el foco del diálogo una vez que la ventana ya está visible."""
        try:
            if not self.isVisible():
                return
            self._hide_system_input_method()
            self.raise_()
            self.activateWindow()
            self.setFocus()
        except RuntimeError:
            # El diálogo pudo cerrarse/destruirse antes de que corra el timer.
            pass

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
        self._activate_field("price")

    # ------------------------------------------------------------------
    # Teclado táctil y teclado físico / lector HID
    # ------------------------------------------------------------------
    def _hide_system_input_method(self) -> None:
        """Oculta el teclado virtual del sistema (p. ej. squeekboard)."""
        input_method = QApplication.inputMethod()
        if input_method is not None:
            input_method.hide()

    def _activate_field(self, field: str) -> None:
        self._active_field = field
        self._hide_system_input_method()
        self.barcode_edit.set_active(field == "barcode")
        self.name_edit.set_active(field == "name")
        self.price_edit.set_active(field == "price")
        self.touch_keyboard.set_target(self._target_field())
        self.touch_keyboard.set_mode("numeric" if field in ("barcode", "price") else "text")

    def _target_field(self) -> TouchField:
        if self._active_field == "barcode":
            return self.barcode_edit
        if self._active_field == "price":
            return self.price_edit
        return self.name_edit

    def _insert_text(self, text: str) -> None:
        self.touch_keyboard.insert_text(text)

    def _backspace(self) -> None:
        self.touch_keyboard.backspace()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if self._handle_key(event):
            event.accept()
            return
        super().keyPressEvent(event)

    def _handle_key(self, event: QKeyEvent) -> bool:
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._on_save_clicked()
            return True
        if key == Qt.Key.Key_Backspace:
            self._target_field().backspace()
            return True
        text = event.text()
        if text and text.isprintable():
            field = self._target_field()
            if field.is_numeric() and not text.isdigit():
                return False
            field.insert(text)
            return True
        return False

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

    def _clear_error(self, *_args) -> None:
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
