from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING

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

from src.data.repositories import ProductRepository
from src.domain.models import Product
from src.hardware.label_printer import LabelPrinter, NullLabelPrinter
from src.services.openfoodfacts import suggest_name_openfoodfacts
from src.ui.widgets.label_print_worker import LabelPrintWorker
from src.ui.widgets.name_suggestion_worker import NameSuggestionWorker
from src.ui.widgets.touch_field import TouchField
from src.ui.widgets.touch_keyboard import TouchKeyboard

if TYPE_CHECKING:
    from src.sync.sync_worker import SyncWorker


class ProductManagerDialog(QDialog):
    """Diálogo continuo para actualizar o dar de alta productos escaneando.

    Reutiliza el teclado táctil compartido y el flujo offline-first: cada guardado
    persiste en SQLite, encola la subida a Supabase, dispara la sincronización en
    segundo plano e imprime el cartel de precio sin cerrar el diálogo.

    Los campos son ``TouchField`` (QLabel sin foco) y el diálogo captura el teclado
    físico / lector USB HID en ``keyPressEvent``.
    """

    def __init__(
        self,
        product_repo: ProductRepository | None = None,
        sync_worker: SyncWorker | None = None,
        label_printer: LabelPrinter | None = None,
        name_suggester: Callable[[str], str] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.product_repo = product_repo or ProductRepository()
        self.sync_worker = sync_worker
        self.label_printer = label_printer or NullLabelPrinter()
        self._name_suggester = name_suggester or suggest_name_openfoodfacts

        self._current_barcode = ""
        self._active_field = "barcode"
        self._suggestion_worker: NameSuggestionWorker | None = None
        self._label_workers: list[LabelPrintWorker] = []
        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.timeout.connect(self._hide_status)

        self.setObjectName("productManagerDialog")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setModal(True)
        self.setFixedSize(1180, 680)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        if parent is not None:
            parent_geo = parent.geometry()
            x = parent_geo.x() + (parent_geo.width() - self.width()) // 2
            y = parent_geo.y() + (parent_geo.height() - self.height()) // 2
            self.move(max(0, x), max(0, y))

        self._setup_ui()
        self._set_status("idle")
        self._activate_field("barcode")
        self.setFocus()

    # ------------------------------------------------------------------
    # Construcción de UI
    # ------------------------------------------------------------------
    def _setup_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(28, 18, 28, 18)
        main_layout.setSpacing(10)

        # Barra superior: ✕ + badge de estado + Guardar
        header_layout = QHBoxLayout()
        header_layout.setSpacing(12)

        self.btn_close = QPushButton("✕")
        self.btn_close.setObjectName("productManagerCloseIconBtn")
        self.btn_close.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_close.setFixedSize(52, 52)
        self.btn_close.clicked.connect(self.reject)
        header_layout.addWidget(self.btn_close)

        self.status_label = QLabel()
        self.status_label.setObjectName("productManagerStatus")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.hide()
        header_layout.addWidget(self.status_label)

        header_layout.addStretch(1)

        self.btn_save = QPushButton("Guardar")
        self.btn_save.setObjectName("productManagerSaveBtn")
        self.btn_save.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_save.setMinimumHeight(62)
        self.btn_save.clicked.connect(self._on_save_clicked)
        header_layout.addWidget(self.btn_save)

        main_layout.addLayout(header_layout)

        # Campo código de barras a todo el ancho disponible
        barcode_label = QLabel("CÓDIGO DE BARRAS")
        barcode_label.setObjectName("productFormFieldLabel")
        main_layout.addWidget(barcode_label)

        self.barcode_edit = TouchField("Escaneá o ingresá el código...", numeric=True)
        self.barcode_edit.setObjectName("productManagerBarcode")
        self.barcode_edit.setMinimumHeight(58)
        self.barcode_edit.clicked.connect(lambda: self._activate_field("barcode"))
        self.barcode_edit.changed.connect(self._clear_error)
        main_layout.addWidget(self.barcode_edit)

        # Campos Nombre y Precio
        fields_layout = QHBoxLayout()
        fields_layout.setSpacing(18)

        name_layout = QVBoxLayout()
        name_layout.setSpacing(5)
        name_label = QLabel("NOMBRE")
        name_label.setObjectName("productFormFieldLabel")
        self.name_edit = TouchField("Nombre del producto")
        self.name_edit.setObjectName("productManagerName")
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
        self.price_edit.setObjectName("productManagerPrice")
        self.price_edit.setMinimumHeight(58)
        self.price_edit.clicked.connect(lambda: self._activate_field("price"))
        self.price_edit.changed.connect(self._clear_error)
        price_layout.addWidget(price_label)
        price_layout.addWidget(self.price_edit)

        fields_layout.addLayout(name_layout, stretch=3)
        fields_layout.addLayout(price_layout, stretch=2)
        main_layout.addLayout(fields_layout)

        # Error de validación
        self.error_label = QLabel("")
        self.error_label.setObjectName("productManagerError")
        self.error_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.error_label.hide()
        main_layout.addWidget(self.error_label)

        # Teclado táctil compartido
        self.touch_keyboard = TouchKeyboard()
        self.keyboard_stack = self.touch_keyboard.stack
        main_layout.addWidget(self.touch_keyboard, stretch=1)

    # ------------------------------------------------------------------
    # Teclado táctil y teclado físico / lector HID
    # ------------------------------------------------------------------
    def _hide_system_input_method(self) -> None:
        """Oculta el teclado virtual del sistema (p. ej. squeekboard)."""
        input_method = QApplication.inputMethod()
        if input_method is not None:
            input_method.hide()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        # Resguardo: si squeekboard quedó abierto tras cerrar otro diálogo (Wi-Fi),
        # ocultarlo y reclamar el foco limpio para esta ventana modal.
        self._hide_system_input_method()
        QTimer.singleShot(0, self._claim_focus)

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

    def _target_field(self) -> TouchField:
        if self._active_field == "price":
            return self.price_edit
        if self._active_field == "barcode":
            return self.barcode_edit
        return self.name_edit

    def _activate_field(self, field: str) -> None:
        self._active_field = field
        self._hide_system_input_method()
        self.barcode_edit.set_active(field == "barcode")
        self.name_edit.set_active(field == "name")
        self.price_edit.set_active(field == "price")
        self.touch_keyboard.set_target(self._target_field())
        self.touch_keyboard.set_mode(
            "numeric" if field in ("price", "barcode") else "text"
        )

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if self._handle_key(event):
            event.accept()
            return
        super().keyPressEvent(event)

    def _handle_key(self, event: QKeyEvent) -> bool:
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self._active_field == "barcode":
                self._on_barcode_entered()
            else:
                self._on_save_clicked()
            return True
        if key == Qt.Key.Key_Backspace:
            self._target_field().backspace()
            self._clear_error()
            return True
        text = event.text()
        if text and text.isprintable():
            field = self._target_field()
            if field.is_numeric() and not text.isdigit():
                return False
            field.insert(text)
            self._clear_error()
            return True
        return False

    # ------------------------------------------------------------------
    # Escaneo / consulta de código de barras
    # ------------------------------------------------------------------
    def _on_barcode_entered(self) -> None:
        code = self.barcode_edit.text().strip()
        if not code or code == self._current_barcode:
            return

        self._current_barcode = code
        self._clear_error()

        product = self.product_repo.get_by_barcode(code)
        if product is not None:
            self._set_status("exists")
            self.name_edit.setText(product.name)
            self.price_edit.setText(str(int(product.price)))
            self._activate_field("price")
            return

        self._set_status("new")
        self.name_edit.clear()
        self.price_edit.clear()
        self._activate_field("name")
        self._start_name_suggestion(code)

    def _set_status(self, state: str) -> None:
        if state == "idle":
            self._hide_status()
            return
        texts = {
            "exists": "YA EXISTE (Editar)",
            "new": "NUEVO PRODUCTO",
            "saved": "✓ Guardado",
        }
        self.status_label.setText(texts.get(state, ""))
        self.status_label.setProperty("state", state)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)
        self.status_label.show()
        if state == "saved":
            self._status_timer.start(2000)
        else:
            self._status_timer.stop()

    # ------------------------------------------------------------------
    # Sugerencia de nombre (OpenFoodFacts)
    # ------------------------------------------------------------------
    def _start_name_suggestion(self, barcode: str) -> None:
        self._wait_for_suggestion()
        self._suggestion_worker = NameSuggestionWorker(
            barcode=barcode,
            suggester=self._name_suggester,
            parent=self,
        )
        self._suggestion_worker.suggested.connect(
            lambda name, code=barcode: self._apply_suggested_name(code, name)
        )
        self._suggestion_worker.start()

    def _apply_suggested_name(self, barcode: str, suggested: str) -> None:
        if barcode != self._current_barcode:
            return
        name = str(suggested or "").strip()
        if not name:
            return
        if self.name_edit.text().strip():
            return
        self.name_edit.setText(name)
        self._activate_field("price")

    def _wait_for_suggestion(self) -> None:
        if self._suggestion_worker is not None and self._suggestion_worker.isRunning():
            self._suggestion_worker.wait(2500)
        self._suggestion_worker = None

    # ------------------------------------------------------------------
    # Validación y guardado
    # ------------------------------------------------------------------
    def validate(self) -> tuple[bool, str]:
        if not self.barcode_edit.text().strip():
            return False, "Escaneá o ingresá un código de barras."

        if not self.name_edit.text().strip():
            return False, "Ingresá el nombre del producto."

        raw_price = self.price_edit.text().strip().replace(" ", "")
        if not raw_price:
            return False, "Ingresá un precio válido."

        try:
            price = Decimal(int(raw_price))
        except (ValueError, InvalidOperation):
            return False, "El precio debe ser un número entero."

        if not price.is_finite():
            return False, "El precio ingresado no es válido."
        if price < 0:
            return False, "El precio debe ser mayor o igual a $ 0."

        return True, ""

    def get_values(self) -> tuple[str, str, Decimal]:
        valid, message = self.validate()
        if not valid:
            raise ValueError(message)
        raw_price = self.price_edit.text().strip().replace(" ", "")
        return (
            self.barcode_edit.text().strip(),
            self.name_edit.text().strip(),
            Decimal(int(raw_price)),
        )

    def _on_save_clicked(self) -> None:
        code = self.barcode_edit.text().strip()
        if code and code != self._current_barcode:
            # El usuario tocó el campo: primero resolvemos el código escaneado.
            self._on_barcode_entered()
            return

        valid, message = self.validate()
        if not valid:
            self._show_error(message)
            return

        barcode, name, price = self.get_values()
        product = Product(
            barcode=barcode,
            name=name,
            price=price,
            category="almacen",
        )

        # 1) Persistencia local + cola offline-first.
        self.product_repo.save_product_and_enqueue(product)
        # 2) Sincronización en segundo plano + impresión del cartel.
        self._trigger_background_sync()
        self._print_label(product)
        # 3) Badge "✓ Guardado" breve (2 s) y modo continuo.
        self._reset_for_next_scan()
        self._set_status("saved")

    def _trigger_background_sync(self) -> None:
        if self.sync_worker is not None:
            self.sync_worker.request_sync()

    def _print_label(self, product: Product) -> None:
        worker = LabelPrintWorker(
            printer=self.label_printer,
            name=product.name,
            price=float(product.price),
            barcode=product.barcode,
        )
        self._label_workers.append(worker)
        worker.finished.connect(lambda: self._cleanup_label_worker(worker))
        worker.start()

    def _cleanup_label_worker(self, worker: LabelPrintWorker) -> None:
        if worker in self._label_workers:
            self._label_workers.remove(worker)
        worker.deleteLater()

    def _reset_for_next_scan(self) -> None:
        self._current_barcode = ""
        self.barcode_edit.clear()
        self.name_edit.clear()
        self.price_edit.clear()
        self._clear_error()
        self._set_status("idle")
        self._activate_field("barcode")

    # ------------------------------------------------------------------
    # Avisos / errores
    # ------------------------------------------------------------------
    def _hide_status(self) -> None:
        self._status_timer.stop()
        self.status_label.clear()
        self.status_label.hide()

    def _show_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_label.show()

    def _clear_error(self, *_args) -> None:
        if self.error_label.isVisible():
            self.error_label.clear()
            self.error_label.hide()

    # ------------------------------------------------------------------
    # Cierre limpio
    # ------------------------------------------------------------------
    def _wait_for_workers(self) -> None:
        self._wait_for_suggestion()
        for worker in list(self._label_workers):
            if worker.isRunning():
                worker.wait(2000)

    def done(self, result: int) -> None:
        self._wait_for_workers()
        super().done(result)

    def closeEvent(self, event) -> None:
        self._wait_for_workers()
        super().closeEvent(event)
