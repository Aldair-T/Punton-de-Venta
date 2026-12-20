from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

if TYPE_CHECKING:
    from src.hardware.power import PowerController

logger = logging.getLogger(__name__)


class PowerConfirmModal(QDialog):
    """Modal táctil de confirmación grande para operaciones de energía (Apagar/Reiniciar)."""

    def __init__(
        self,
        title: str,
        message: str,
        action_name: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("powerConfirmModal")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setModal(True)
        self.setFixedSize(600, 360)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(20)

        # Título
        self.title_label = QLabel(title)
        self.title_label.setObjectName("powerModalTitle")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setWordWrap(True)
        layout.addWidget(self.title_label)

        # Mensaje / Advertencia
        self.message_label = QLabel(message)
        self.message_label.setObjectName("powerModalMessage")
        self.message_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message_label.setWordWrap(True)
        layout.addWidget(self.message_label)

        layout.addStretch(1)

        # Botones de acción
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(20)

        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.setObjectName("powerModalCancelBtn")
        self.btn_cancel.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_confirm = QPushButton(f"Confirmar {action_name}")
        self.btn_confirm.setObjectName("powerModalConfirmBtn")
        self.btn_confirm.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_confirm.clicked.connect(self.accept)

        btn_layout.addWidget(self.btn_cancel, 1)
        btn_layout.addWidget(self.btn_confirm, 1)

        layout.addLayout(btn_layout)


class SideMenuOverlay(QWidget):
    """Widget de superposición (overlay) lateral izquierdo que cubre 1280x720."""

    menu_closed = pyqtSignal()

    def __init__(
        self,
        power_controller: PowerController,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.power_controller = power_controller
        self.setObjectName("sideMenuOverlay")

        # Configurar widget flotante sobre el padre
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, False)
        self.hide()

        self._setup_ui()

    def _setup_ui(self) -> None:
        # Layout raíz horizontal: Panel a la izquierda + Zona transparente a la derecha
        root_layout = QHBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Panel lateral (340px)
        self.panel = QWidget(self)
        self.panel.setObjectName("sideMenuPanel")
        self.panel.setFixedWidth(340)

        panel_layout = QVBoxLayout(self.panel)
        panel_layout.setContentsMargins(20, 20, 20, 20)
        panel_layout.setSpacing(15)

        # Encabezado del menú
        header_layout = QHBoxLayout()
        header_title = QLabel("Menú")
        header_title.setObjectName("sideMenuHeaderTitle")
        header_layout.addWidget(header_title)
        panel_layout.addLayout(header_layout)

        # Zona superior: "Herramientas" (extensible para Wi-Fi QR, etc.)
        self.tools_label = QLabel("HERRAMIENTAS")
        self.tools_label.setObjectName("sideMenuSectionLabel")
        panel_layout.addWidget(self.tools_label)

        self.tools_container = QWidget()
        self.tools_container.setObjectName("sideMenuToolsContainer")
        self.tools_layout = QVBoxLayout(self.tools_container)
        self.tools_layout.setContentsMargins(0, 0, 0, 0)
        self.tools_layout.setSpacing(10)

        tools_placeholder = QLabel("Próximamente:\n• Acceso Wi-Fi QR\n• Información de red")
        tools_placeholder.setObjectName("sideMenuToolsPlaceholder")
        tools_placeholder.setWordWrap(True)
        self.tools_layout.addWidget(tools_placeholder)

        panel_layout.addWidget(self.tools_container)

        # Separador / Espaciador extensible
        panel_layout.addStretch(1)

        # Zona inferior: "Sistema"
        self.system_label = QLabel("SISTEMA")
        self.system_label.setObjectName("sideMenuSectionLabel")
        panel_layout.addWidget(self.system_label)

        self.btn_reboot = QPushButton("Reiniciar equipo")
        self.btn_reboot.setObjectName("sideMenuRebootBtn")
        self.btn_reboot.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_reboot.clicked.connect(self._on_reboot_clicked)
        panel_layout.addWidget(self.btn_reboot)

        self.btn_shutdown = QPushButton("Apagar equipo")
        self.btn_shutdown.setObjectName("sideMenuShutdownBtn")
        self.btn_shutdown.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_shutdown.clicked.connect(self._on_shutdown_clicked)
        panel_layout.addWidget(self.btn_shutdown)

        # Botón Cerrar menú
        self.btn_close = QPushButton("Cerrar menú")
        self.btn_close.setObjectName("sideMenuCloseBtn")
        self.btn_close.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_close.clicked.connect(self.close_menu)
        panel_layout.addWidget(self.btn_close)

        root_layout.addWidget(self.panel)

        # 2. Zona de descarte (a la derecha)
        self.dismiss_area = QWidget(self)
        self.dismiss_area.setObjectName("sideMenuDismissArea")
        root_layout.addWidget(self.dismiss_area, 1)

    def open_menu(self) -> None:
        """Muestra el overlay cubriendo toda la ventana padre y se ubica al frente."""
        if self.parentWidget():
            self.setGeometry(0, 0, self.parentWidget().width(), self.parentWidget().height())
        self.show()
        self.raise_()

    def close_menu(self) -> None:
        """Oculta el overlay y emite la señal correspondiente."""
        self.hide()
        self.menu_closed.emit()

    def is_open(self) -> bool:
        return self.isVisible()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        # Si se hace clic fuera del panel (es decir en la zona de descarte x >= panel width)
        if event.position().x() > self.panel.width():
            self.close_menu()
            event.accept()
        else:
            super().mousePressEvent(event)

    def _on_shutdown_clicked(self) -> None:
        modal = PowerConfirmModal(
            title="¿Seguro que querés apagar?",
            message=(
                "Esperá 20 segundos antes de desenchufar el equipo "
                "luego de que la pantalla se apague."
            ),
            action_name="Apagado",
            parent=self,
        )
        if modal.exec() == QDialog.DialogCode.Accepted:
            self.close_menu()
            self.power_controller.shutdown()

    def _on_reboot_clicked(self) -> None:
        modal = PowerConfirmModal(
            title="¿Seguro que querés reiniciar?",
            message="El sistema se reiniciará automáticamente. No desconectes la alimentación.",
            action_name="Reinicio",
            parent=self,
        )
        if modal.exec() == QDialog.DialogCode.Accepted:
            self.close_menu()
            self.power_controller.reboot()
