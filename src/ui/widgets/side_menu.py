from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.ui.widgets.confirm_dialog import ConfirmDialog
from src.ui.widgets.settings_dialog import SettingsDialog

if TYPE_CHECKING:
    from src.hardware.network import NetworkController
    from src.hardware.power import PowerController
    from src.hardware.updater import AppUpdater

logger = logging.getLogger(__name__)

UPDATE_PRODUCT_ICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="28" height="28" viewBox="0 0 24 24" '
    'fill="none" stroke="#E5E7EB" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round">'
    '<path d="M12 20h9"></path>'
    '<path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4 12.5-12.5z"></path>'
    "</svg>"
)

WIFI_ICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="28" height="28" viewBox="0 0 24 24" '
    'fill="none" stroke="#E5E7EB" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round">'
    '<path d="M5 12.55a11 11 0 0 1 14.08 0"></path>'
    '<path d="M1.42 9a16 16 0 0 1 21.16 0"></path>'
    '<path d="M8.53 16.11a6 6 0 0 1 6.95 0"></path>'
    '<line x1="12" y1="20" x2="12.01" y2="20"></line>'
    "</svg>"
)


def _svg_to_icon(svg_data: str, size: int = 28) -> QIcon:
    """Convierte un SVG inline en un QIcon idéntico en Windows y Raspberry Pi OS."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(svg_data.encode("utf-8"))
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    return QIcon(pixmap)


class SideMenuOverlay(QWidget):
    """Menú lateral minimalista plano estilo terminal de cobro (1280x720)."""

    menu_closed = pyqtSignal()
    update_product_requested = pyqtSignal()
    wifi_qr_requested = pyqtSignal()

    def __init__(
        self,
        power_controller: PowerController,
        network_controller: NetworkController | None = None,
        updater: AppUpdater | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.power_controller = power_controller
        self.network_controller = network_controller
        self.updater = updater
        self.setObjectName("sideMenuOverlay")

        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, False)
        self.hide()

        self._setup_ui()

    def _setup_ui(self) -> None:
        root_layout = QHBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Panel lateral (340px)
        self.panel = QWidget(self)
        self.panel.setObjectName("sideMenuPanel")
        self.panel.setFixedWidth(340)

        panel_layout = QVBoxLayout(self.panel)
        panel_layout.setContentsMargins(15, 10, 15, 20)
        panel_layout.setSpacing(10)

        # Cabecera superior: Únicamente botón táctil ✕ arriba a la izquierda
        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(0, 0, 0, 0)

        self.btn_close = QPushButton("✕")
        self.btn_close.setObjectName("sideMenuCloseIconBtn")
        self.btn_close.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_close.clicked.connect(self.close_menu)
        header_layout.addWidget(self.btn_close)
        header_layout.addStretch(1)

        panel_layout.addLayout(header_layout)

        # Separador horizontal sutil
        sep1 = QWidget()
        sep1.setObjectName("sideMenuSeparator")
        sep1.setFixedHeight(1)
        panel_layout.addWidget(sep1)

        # Ítem: Configuración
        self.btn_settings = QPushButton("⚙  Configuración")
        self.btn_settings.setObjectName("sideMenuItemBtn")
        self.btn_settings.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_settings.clicked.connect(self._on_settings_clicked)
        panel_layout.addWidget(self.btn_settings)

        # Ítem: Actualizar producto
        self.btn_update_product = QPushButton("  Actualizar producto")
        self.btn_update_product.setObjectName("sideMenuItemBtn")
        self.btn_update_product.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_update_product.setIcon(_svg_to_icon(UPDATE_PRODUCT_ICON_SVG))
        self.btn_update_product.setIconSize(QSize(28, 28))
        self.btn_update_product.clicked.connect(self._on_update_product_clicked)
        panel_layout.addWidget(self.btn_update_product)

        # Ítem: Wi-Fi Clientes (QR)
        self.btn_wifi_qr = QPushButton("  Wi-Fi Clientes")
        self.btn_wifi_qr.setObjectName("sideMenuItemBtn")
        self.btn_wifi_qr.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_wifi_qr.setIcon(_svg_to_icon(WIFI_ICON_SVG))
        self.btn_wifi_qr.setIconSize(QSize(28, 28))
        self.btn_wifi_qr.clicked.connect(self._on_wifi_qr_clicked)
        panel_layout.addWidget(self.btn_wifi_qr)

        panel_layout.addStretch(1)
        
        # Separador horizontal sutil
        sep2 = QWidget()
        sep2.setObjectName("sideMenuSeparator")
        sep2.setFixedHeight(1)
        panel_layout.addWidget(sep2)

        # Ítem: Apagar equipo (rojo suave)
        self.btn_shutdown = QPushButton("⏻  Apagar equipo")
        self.btn_shutdown.setObjectName("sideMenuShutdownItemBtn")
        self.btn_shutdown.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_shutdown.clicked.connect(self._on_shutdown_clicked)
        panel_layout.addWidget(self.btn_shutdown)  

        root_layout.addWidget(self.panel)

        # Zona de descarte a la derecha
        self.dismiss_area = QWidget(self)
        self.dismiss_area.setObjectName("sideMenuDismissArea")
        root_layout.addWidget(self.dismiss_area, 1)

    def open_menu(self) -> None:
        """Abre el overlay lateral de inmediato (sin animación)."""
        if self.parentWidget():
            self.setGeometry(0, 0, self.parentWidget().width(), self.parentWidget().height())
        self.show()
        self.raise_()

    def close_menu(self) -> None:
        """Cierra el overlay al instante y emite menu_closed."""
        self.hide()
        self.menu_closed.emit()

    def is_open(self) -> bool:
        return self.isVisible()

    def mousePressEvent(self, event) -> None:
        if event.position().x() > self.panel.width():
            self.close_menu()
            event.accept()
        else:
            super().mousePressEvent(event)

    def _on_settings_clicked(self) -> None:
        self.close_menu()
        if self.network_controller is not None:
            dialog = SettingsDialog(
                network_controller=self.network_controller,
                power_controller=self.power_controller,
                updater=self.updater,
                parent=self.window(),
            )
            dialog.exec()

    def _on_update_product_clicked(self) -> None:
        self.close_menu()
        self.update_product_requested.emit()

    def _on_wifi_qr_clicked(self) -> None:
        self.close_menu()
        self.wifi_qr_requested.emit()

    def _on_shutdown_clicked(self) -> None:
        confirmed = ConfirmDialog.ask(
            parent=self.window(),
            title="¿Apagar equipo?",
            message=(
                "Esperá 20 segundos antes de desenchufar el equipo "
                "luego de que la pantalla se apague."
            ),
            confirm_text="Apagar",
            cancel_text="Cancelar",
            color="danger",
        )
        if confirmed:
            self.close_menu()
            self.power_controller.shutdown()
