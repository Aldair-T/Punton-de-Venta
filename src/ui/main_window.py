from __future__ import annotations

from PyQt6.QtCore import QEvent, QObject, Qt, pyqtSignal
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from config import settings
from src.data.repositories import ProductRepository
from src.domain.models import Product
from src.ui.verifier_view import VerifierView


class BarcodeScannerFilter(QObject):
    """Filtro global de eventos de teclado para capturar escaneos HID de código de barras."""

    barcode_scanned = pyqtSignal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._buffer: list[str] = []

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if not isinstance(watched, QWidget):
            return super().eventFilter(watched, event)

        event_type = event.type()
        if event_type in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            if isinstance(event, QKeyEvent):
                key = event.key()

                if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    if event_type == QEvent.Type.KeyPress:
                        code = "".join(self._buffer).strip()
                        self._buffer.clear()
                        if code:
                            self.barcode_scanned.emit(code)
                    # Consumir el evento Enter para evitar que active el botón enfocado
                    return True

                if event_type == QEvent.Type.KeyPress:
                    if key == Qt.Key.Key_Escape:
                        self._buffer.clear()
                        return True

                    if key == Qt.Key.Key_Backspace:
                        if self._buffer:
                            self._buffer.pop()
                        return True

                    text = event.text()
                    if text and text.isprintable():
                        self._buffer.append(text)
                        return True

        return super().eventFilter(watched, event)


class PosPlaceholderView(QWidget):
    """Vista temporal de demostración para el Modo Suma / Ticket (Fase 5)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("placeholderView")

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(20)

        title_label = QLabel("MODO SUMA / TICKET")
        title_label.setObjectName("placeholderTitle")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        code_lbl = QLabel("Último código escaneado:")
        code_lbl.setObjectName("placeholderCodeLabel")
        code_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.code_value = QLabel("—")
        self.code_value.setObjectName("placeholderCodeValue")
        self.code_value.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.item_info = QLabel("Ningún ítem agregado aún")
        self.item_info.setObjectName("placeholderCodeLabel")
        self.item_info.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(title_label)
        layout.addWidget(code_lbl)
        layout.addWidget(self.code_value)
        layout.addWidget(self.item_info)

    def set_scanned_barcode(self, code: str) -> None:
        self.code_value.setText(code)

    def add_product(self, product: Product) -> None:
        self.item_info.setText(
            f"Último ítem agregado: {product.name} - ${product.price}"
        )


class MainWindow(QMainWindow):
    """Ventana principal de la aplicación POS Almacén."""

    barcode_scanned = pyqtSignal(str)

    def __init__(
        self,
        product_repo: ProductRepository | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.product_repo = product_repo if product_repo is not None else ProductRepository()
        self.setWindowTitle("POS Almacén")

        # Configuración de tamaño según entorno
        if settings.is_prod:
            self.showFullScreen()
        else:
            self.setFixedSize(settings.window_width, settings.window_height)

        # Filtro global HID
        self.scanner_filter = BarcodeScannerFilter(self)
        app = QApplication.instance()
        if app:
            app.installEventFilter(self.scanner_filter)
        self.scanner_filter.barcode_scanned.connect(self._on_barcode_scanned)

        self._setup_ui()

    def _setup_ui(self) -> None:
        central_widget = QWidget(self)
        central_widget.setObjectName("centralWidget")
        self.setCentralWidget(central_widget)

        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Barra Superior
        top_bar = QWidget()
        top_bar.setObjectName("topBar")
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(15, 10, 15, 10)
        top_layout.setSpacing(15)

        # Botones enormes de navegación
        self.btn_verifier = QPushButton("VERIFICADOR")
        self.btn_verifier.setObjectName("navBtnVerifier")
        self.btn_verifier.setCheckable(True)
        self.btn_verifier.setChecked(True)
        self.btn_verifier.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.btn_pos = QPushButton("SUMA / TICKET")
        self.btn_pos.setObjectName("navBtnPos")
        self.btn_pos.setCheckable(True)
        self.btn_pos.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_group.addButton(self.btn_verifier, 0)
        self.nav_group.addButton(self.btn_pos, 1)

        top_layout.addWidget(self.btn_verifier, stretch=2)
        top_layout.addWidget(self.btn_pos, stretch=2)

        # Indicador discreto de estado
        self.status_indicator = QLabel()
        self.status_indicator.setObjectName("statusIndicator")
        self.set_online_status(True)
        top_layout.addWidget(
            self.status_indicator,
            stretch=1,
            alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        )

        main_layout.addWidget(top_bar)

        # QStackedWidget con vistas
        self.stack = QStackedWidget()

        self.verifier_view = VerifierView()
        self.pos_view = PosPlaceholderView()

        self.stack.addWidget(self.verifier_view)
        self.stack.addWidget(self.pos_view)

        main_layout.addWidget(self.stack)

        # Conexión de cambio de vista
        self.nav_group.idClicked.connect(self._on_nav_clicked)

        # Conexión agregar a la venta desde Verificador
        self.verifier_view.add_to_sale_requested.connect(self._on_add_to_sale_requested)

    def _on_nav_clicked(self, view_id: int) -> None:
        self.stack.setCurrentIndex(view_id)

    def _on_add_to_sale_requested(self, product: Product) -> None:
        """Transfiere el producto a la pestaña SUMA / TICKET y cambia a ella."""
        self.pos_view.add_product(product)
        self.btn_pos.setChecked(True)
        self.stack.setCurrentIndex(1)

    def set_online_status(self, is_online: bool) -> None:
        """Actualiza la apariencia del indicador Online / Offline."""
        if is_online:
            self.status_indicator.setText("● Online")
            self.status_indicator.setProperty("online", "true")
        else:
            self.status_indicator.setText("● Offline")
            self.status_indicator.setProperty("online", "false")

        self.status_indicator.style().unpolish(self.status_indicator)
        self.status_indicator.style().polish(self.status_indicator)

    def _on_barcode_scanned(self, code: str) -> None:
        current_index = self.stack.currentIndex()
        if current_index == 0:
            # Modo Verificador: consultar SQLite y mostrar estado correspondiente
            product = self.product_repo.get_by_barcode(code)
            if product:
                self.verifier_view.show_product(product)
            else:
                self.verifier_view.show_not_found(code)
        else:
            # Modo Suma / Ticket (placeholder de Fase 5)
            self.pos_view.set_scanned_barcode(code)

        self.barcode_scanned.emit(code)

    def closeEvent(self, event) -> None:
        app = QApplication.instance()
        if app and hasattr(self, "scanner_filter"):
            app.removeEventFilter(self.scanner_filter)
        super().closeEvent(event)
