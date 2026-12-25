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
from src.data.repositories import ProductRepository, SaleRepository
from src.domain.models import Product
from src.hardware.label_printer import (
    LabelPrinter,
    MockLabelPrinter,
    NullLabelPrinter,
)
from src.hardware.network import MockNetworkController, NetworkController
from src.hardware.power import MockPowerController, PowerController
from src.hardware.printer_base import TicketPrinter
from src.hardware.printer_mock import MockPrinter
from src.hardware.updater import AppUpdater, MockAppUpdater
from src.sync.sync_worker import SyncWorker
from src.ui.pos_view import PosView
from src.ui.verifier_view import VerifierView
from src.ui.widgets.product_manager_dialog import ProductManagerDialog
from src.ui.widgets.side_menu import SideMenuOverlay
from src.ui.widgets.wifi_qr_dialog import WifiQrDialog


class BarcodeScannerFilter(QObject):
    """Filtro global de eventos de teclado para capturar escaneos HID de código de barras."""

    barcode_scanned = pyqtSignal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._buffer: list[str] = []

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if not isinstance(watched, QWidget):
            return super().eventFilter(watched, event)

        # Con un modal abierto (p. ej. carga de producto) dejamos pasar el teclado
        # físico real hacia sus campos y no lo interpretamos como escaneo HID.
        if QApplication.activeModalWidget() is not None:
            self._buffer.clear()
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





class MainWindow(QMainWindow):
    """Ventana principal de la aplicación POS Almacén."""

    barcode_scanned = pyqtSignal(str)

    def __init__(
        self,
        product_repo: ProductRepository | None = None,
        sale_repo: SaleRepository | None = None,
        printer: TicketPrinter | None = None,
        sync_worker: SyncWorker | None = None,
        power_controller: PowerController | None = None,
        network_controller: NetworkController | None = None,
        updater: AppUpdater | None = None,
        label_printer: LabelPrinter | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.product_repo = (
            product_repo if product_repo is not None else ProductRepository()
        )
        self.sale_repo = (
            sale_repo if sale_repo is not None else SaleRepository()
        )
        self.printer = (
            printer if printer is not None else MockPrinter(width=settings.ticket_width)
        )
        self.power_controller = (
            power_controller if power_controller is not None else MockPowerController()
        )
        self.network_controller = (
            network_controller
            if network_controller is not None
            else MockNetworkController()
        )
        self.updater = (
            updater if updater is not None else MockAppUpdater()
        )
        self.label_printer = (
            label_printer
            if label_printer is not None
            else (NullLabelPrinter() if settings.is_prod else MockLabelPrinter())
        )
        self.sync_worker = sync_worker
        self.setWindowTitle("POS Almacén")

        # Configuración de tamaño según entorno
        if settings.is_prod:
            self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
            self.showFullScreen()
            if settings.hide_cursor_in_prod:
                self.setCursor(Qt.CursorShape.BlankCursor)
                QApplication.setOverrideCursor(Qt.CursorShape.BlankCursor)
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

        # Botón Menú Hamburguesa a la izquierda
        self.btn_side_menu = QPushButton("☰")
        self.btn_side_menu.setObjectName("sideMenuToggleBtn")
        self.btn_side_menu.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_side_menu.clicked.connect(self._toggle_side_menu)
        top_layout.addWidget(self.btn_side_menu)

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
        self.set_online_status(False)
        top_layout.addWidget(
            self.status_indicator,
            stretch=1,
            alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        )

        main_layout.addWidget(top_bar)

        # QStackedWidget con vistas
        self.stack = QStackedWidget()

        self.verifier_view = VerifierView(
            product_repo=self.product_repo,
            sync_worker=self.sync_worker,
            label_printer=self.label_printer,
        )
        self.pos_view = PosView(
            product_repo=self.product_repo,
            sale_repo=self.sale_repo,
            printer=self.printer,
        )

        self.stack.addWidget(self.verifier_view)
        self.stack.addWidget(self.pos_view)

        main_layout.addWidget(self.stack)

        # Overlay lateral (hijo de self para superponerse a todo)
        self.side_menu = SideMenuOverlay(
            power_controller=self.power_controller,
            network_controller=self.network_controller,
            updater=self.updater,
            parent=self,
        )

        # Conexión de actualización de producto desde el menú lateral
        self.side_menu.update_product_requested.connect(
            self._on_update_product_requested
        )

        # Conexión del QR de Wi-Fi Clientes desde el menú lateral
        self.side_menu.wifi_qr_requested.connect(self._on_wifi_qr_requested)

        # Conexión de cambio de vista
        self.nav_group.idClicked.connect(self._on_nav_clicked)

        # Conexión agregar a la venta desde Verificador
        self.verifier_view.add_to_sale_requested.connect(self._on_add_to_sale_requested)

        # Conexión worker de sincronización
        if self.sync_worker is not None:
            self.sync_worker.status_changed.connect(self.set_online_status)

    def _toggle_side_menu(self) -> None:
        if self.side_menu.is_open():
            self.side_menu.close_menu()
        else:
            self.side_menu.open_menu()

    def _on_update_product_requested(self) -> None:
        """Abre el gestor continuo de productos en modo modal."""
        dialog = ProductManagerDialog(
            product_repo=self.product_repo,
            sync_worker=self.sync_worker,
            label_printer=self.label_printer,
            parent=self,
        )
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def _on_wifi_qr_requested(self) -> None:
        """Abre el modal con el QR del Wi-Fi de clientes."""
        dialog = WifiQrDialog(parent=self)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "side_menu") and self.side_menu.is_open():
            self.side_menu.setGeometry(0, 0, self.width(), self.height())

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
        # Si el menú lateral o algún modal/diálogo está abierto, ignorar el escaneo
        if hasattr(self, "side_menu") and self.side_menu.is_open():
            return
        if QApplication.activeModalWidget() is not None:
            return

        current_index = self.stack.currentIndex()
        if current_index == 0:
            # Modo Verificador: consultar SQLite y mostrar estado correspondiente
            product = self.product_repo.get_by_barcode(code)
            if product:
                self.verifier_view.show_product(product)
            else:
                self.verifier_view.show_not_found(code)
        else:
            # Modo Suma / Ticket (Fase 5)
            self.pos_view.handle_barcode(code)

        self.barcode_scanned.emit(code)

    def closeEvent(self, event) -> None:
        if settings.is_prod and settings.hide_cursor_in_prod:
            QApplication.restoreOverrideCursor()
        if self.sync_worker is not None and self.sync_worker.isRunning():
            self.sync_worker.stop()
        app = QApplication.instance()
        if app and hasattr(self, "scanner_filter"):
            app.removeEventFilter(self.scanner_filter)
        super().closeEvent(event)
