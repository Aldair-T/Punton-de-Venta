from __future__ import annotations

import logging
import subprocess
from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.hardware.network import WifiNetwork
from src.hardware.updater import AppUpdater, MockAppUpdater, UpdateResult
from src.ui.widgets.confirm_dialog import ConfirmDialog

if TYPE_CHECKING:
    from src.hardware.network import NetworkController, NetworkStatus
    from src.hardware.power import PowerController

logger = logging.getLogger(__name__)


def _hide_system_keyboard_via_dbus() -> None:
    """Solicita ocultar squeekboard por D-Bus sin bloquear la UI.

    En Wayland, si el teclado virtual sigue visible al destruir la ventana, el
    compositor arrastra el foco a la próxima modal y esta queda trabada. Se usa
    ``Popen`` para no esperar la respuesta y se ignora el caso Windows, donde
    ``dbus-send`` no existe.
    """
    try:
        subprocess.Popen(
            [
                "dbus-send",
                "--type=method_call",
                "--dest=sm.puri.OSK0",
                "/sm/puri/OSK0",
                "sm.puri.OSK0.SetVisible",
                "boolean:false",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except FileNotFoundError:
        # dbus-send no está disponible (p. ej. Windows); no hay teclado que ocultar.
        logger.debug("dbus-send no disponible; se omite el cierre de squeekboard")


class WifiScanWorker(QThread):
    """Worker en segundo plano para escanear redes Wi-Fi sin congelar la UI."""

    finished_scan = pyqtSignal(list, object)  # list[WifiNetwork], NetworkStatus

    def __init__(self, network_controller: NetworkController) -> None:
        super().__init__()
        self.network_controller = network_controller

    def run(self) -> None:
        status = self.network_controller.get_status()
        networks = self.network_controller.list_networks()
        self.finished_scan.emit(networks, status)


class WifiConnectWorker(QThread):
    """Worker en segundo plano para conectar a una red Wi-Fi."""

    finished_connect = pyqtSignal(bool, str)

    def __init__(
        self,
        network_controller: NetworkController,
        ssid: str,
        password: str | None,
    ) -> None:
        super().__init__()
        self.network_controller = network_controller
        self.ssid = ssid
        self.password = password

    def run(self) -> None:
        ok, msg = self.network_controller.connect(self.ssid, self.password)
        self.finished_connect.emit(ok, msg)


class UpdateWorker(QThread):
    """Worker en segundo plano para buscar y descargar actualizaciones del sistema."""

    finished_update = pyqtSignal(object)  # UpdateResult

    def __init__(self, updater: AppUpdater) -> None:
        super().__init__()
        self.updater = updater

    def run(self) -> None:
        result = self.updater.update()
        self.finished_update.emit(result)


class PasswordDialog(QDialog):
    """Diálogo oscuro simple y táctil para ingresar la contraseña de red."""

    def __init__(self, ssid: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._dismissing_keyboard = False
        self._keyboard_dismissed = False
        self.setObjectName("passwordDialog")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setModal(True)
        self.setFixedSize(520, 280)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(25, 25, 25, 25)
        layout.setSpacing(16)

        title = QLabel(f"Contraseña para {ssid}")
        title.setObjectName("passwordDialogTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        self.input_pwd = QLineEdit()
        self.input_pwd.setObjectName("passwordDialogInput")
        self.input_pwd.setEchoMode(QLineEdit.EchoMode.Password)
        self.input_pwd.setPlaceholderText("Ingresá la contraseña...")
        self.input_pwd.setMinimumHeight(52)
        layout.addWidget(self.input_pwd)

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(15)

        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.setObjectName("passwordCancelBtn")
        self.btn_cancel.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_cancel.setMinimumHeight(56)
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_accept = QPushButton("Conectar")
        self.btn_accept.setObjectName("passwordAcceptBtn")
        self.btn_accept.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_accept.setMinimumHeight(56)
        self.btn_accept.clicked.connect(self.accept)

        btn_layout.addWidget(self.btn_cancel, 1)
        btn_layout.addWidget(self.btn_accept, 1)

        layout.addLayout(btn_layout)

    def get_password(self) -> str:
        return self.input_pwd.text().strip()

    # ------------------------------------------------------------------
    # Cierre limpio del teclado virtual del sistema (Wayland/squeekboard)
    # ------------------------------------------------------------------
    def _keyboard_is_active(self) -> bool:
        """True si el campo de contraseña o el teclado virtual tienen actividad."""
        if self._keyboard_dismissed:
            return False
        input_method = QApplication.inputMethod()
        return self.input_pwd.hasFocus() or bool(
            input_method is not None and input_method.isVisible()
        )

    def _dismiss_system_keyboard(self) -> bool:
        """Cierra squeekboard antes de ocultar/destruir el diálogo.

        Si el teclado virtual queda abierto al cerrar este diálogo, Wayland lo
        asocia a la siguiente ventana modal (p. ej. ``ProductFormDialog``) y esa
        ventana queda trabada sin poder escribir hasta reabrirla.

        Devuelve ``True`` cuando había que soltar foco/teclado, para que quien
        llame retrase el ``accept()``/``reject()`` real y Wayland llegue a
        procesarlo antes de destruir la ventana.
        """
        if self._dismissing_keyboard:
            return False
        if not self._keyboard_is_active():
            return False
        self._dismissing_keyboard = True
        self._keyboard_dismissed = True
        try:
            self.input_pwd.clearFocus()
            self.clearFocus()
            input_method = QApplication.inputMethod()
            if input_method is not None:
                input_method.reset()
                input_method.hide()
            _hide_system_keyboard_via_dbus()
        except RuntimeError:
            # El diálogo ya fue destruido por Qt; no hay nada que limpiar.
            logger.debug("PasswordDialog destruido al cerrar el teclado", exc_info=True)
        finally:
            self._dismissing_keyboard = False
        return True

    def _finish_accept(self) -> None:
        super().accept()

    def _finish_reject(self) -> None:
        super().reject()

    def _finish_close(self) -> None:
        self.close()

    def accept(self) -> None:
        if self._dismiss_system_keyboard():
            # Dejar que Wayland suelte el foco antes de destruir la ventana.
            QTimer.singleShot(150, self._finish_accept)
        else:
            super().accept()

    def reject(self) -> None:
        if self._dismiss_system_keyboard():
            QTimer.singleShot(150, self._finish_reject)
        else:
            super().reject()

    def closeEvent(self, event) -> None:
        if self._dismiss_system_keyboard():
            event.ignore()
            QTimer.singleShot(150, self._finish_close)
        else:
            super().closeEvent(event)

    def hideEvent(self, event) -> None:
        self._dismiss_system_keyboard()
        super().hideEvent(event)


class SettingsDialog(QDialog):
    """Diálogo de configuración (Wi-Fi y Sistema) táctil sin bordes del SO (1280x720)."""

    def __init__(
        self,
        network_controller: NetworkController,
        power_controller: PowerController,
        updater: AppUpdater | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.network_controller = network_controller
        self.power_controller = power_controller
        self.updater = updater if updater is not None else MockAppUpdater()
        self.scan_worker: WifiScanWorker | None = None
        self.connect_worker: WifiConnectWorker | None = None
        self.update_worker: UpdateWorker | None = None
        self._networks: list[WifiNetwork] = []
        self._dismissing_keyboard = False
        self._keyboard_dismissed = False

        self.setObjectName("settingsDialog")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setModal(True)
        self.setFixedSize(1000, 620)

        if parent is not None:
            parent_geo = parent.geometry()
            x = parent_geo.x() + (parent_geo.width() - 1000) // 2
            y = parent_geo.y() + (parent_geo.height() - 620) // 2
            self.move(max(0, x), max(0, y))

        self._setup_ui()
        self._refresh_status_and_scan()

    def _setup_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(15)

        # Barra superior con botón ✕ y título
        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(0, 0, 0, 0)

        self.btn_back = QPushButton("✕")
        self.btn_back.setObjectName("settingsCloseIconBtn")
        self.btn_back.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_back.clicked.connect(self.reject)
        top_bar.addWidget(self.btn_back)

        title = QLabel("Configuración")
        title.setObjectName("settingsHeaderTitle")
        top_bar.addWidget(title)
        top_bar.addStretch(1)

        main_layout.addLayout(top_bar)

        # Contenedor central dividido en dos bloques (Wi-Fi 70% | Sistema 30%)
        content_layout = QHBoxLayout()
        content_layout.setSpacing(20)

        # --- BLOQUE 1: Wi-Fi ---
        wifi_block = QWidget()
        wifi_block.setObjectName("settingsSectionBlock")
        wifi_layout = QVBoxLayout(wifi_block)
        wifi_layout.setContentsMargins(18, 16, 18, 16)
        wifi_layout.setSpacing(12)

        wifi_title = QLabel("Conexión / Wi-Fi")
        wifi_title.setObjectName("settingsSectionTitle")
        wifi_layout.addWidget(wifi_title)

        # Estado de red actual e IP
        self.lbl_current_status = QLabel("Consultando estado de red...")
        self.lbl_current_status.setObjectName("settingsStatusText")
        self.lbl_current_status.setWordWrap(True)
        wifi_layout.addWidget(self.lbl_current_status)

        # Botón Buscar redes
        btn_bar = QHBoxLayout()
        self.btn_scan = QPushButton("Buscar redes")
        self.btn_scan.setObjectName("settingsActionBtn")
        self.btn_scan.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_scan.setMinimumHeight(48)
        self.btn_scan.clicked.connect(self._refresh_status_and_scan)
        btn_bar.addWidget(self.btn_scan)

        self.lbl_scan_info = QLabel("")
        self.lbl_scan_info.setObjectName("settingsScanInfo")
        btn_bar.addWidget(self.lbl_scan_info, 1)

        wifi_layout.addLayout(btn_bar)

        # Lista táctil de redes
        self.network_list = QListWidget()
        self.network_list.setObjectName("settingsNetworkList")
        self.network_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.network_list.itemSelectionChanged.connect(self._on_network_selected)
        wifi_layout.addWidget(self.network_list, 1)

        # Botón Conectar
        self.btn_connect = QPushButton("Conectar a la red seleccionada")
        self.btn_connect.setObjectName("settingsConnectBtn")
        self.btn_connect.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_connect.setMinimumHeight(56)
        self.btn_connect.setEnabled(False)
        self.btn_connect.clicked.connect(self._on_connect_clicked)
        wifi_layout.addWidget(self.btn_connect)

        content_layout.addWidget(wifi_block, stretch=3)

        # --- BLOQUE 2: Sistema ---
        sys_block = QWidget()
        sys_block.setObjectName("settingsSectionBlock")
        sys_layout = QVBoxLayout(sys_block)
        sys_layout.setContentsMargins(18, 16, 18, 16)
        sys_layout.setSpacing(14)

        sys_title = QLabel("Sistema")
        sys_title.setObjectName("settingsSectionTitle")
        sys_layout.addWidget(sys_title)

        sys_info = QLabel(
            "Acciones de mantenimiento y reinicio seguro del equipo."
        )
        sys_info.setObjectName("settingsInfoText")
        sys_info.setWordWrap(True)
        sys_layout.addWidget(sys_info)

        self.lbl_update_status = QLabel("")
        self.lbl_update_status.setObjectName("settingsUpdateStatus")
        self.lbl_update_status.setWordWrap(True)
        sys_layout.addWidget(self.lbl_update_status)

        sys_layout.addStretch(1)

        self.btn_update = QPushButton("⬇  Actualizar POS")
        self.btn_update.setObjectName("settingsUpdateBtn")
        self.btn_update.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_update.setMinimumHeight(64)
        self.btn_update.clicked.connect(self._on_update_clicked)
        sys_layout.addWidget(self.btn_update)

        self.btn_reboot = QPushButton("⟳  Reiniciar equipo")
        self.btn_reboot.setObjectName("settingsRebootBtn")
        self.btn_reboot.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_reboot.setMinimumHeight(64)
        self.btn_reboot.clicked.connect(self._on_reboot_clicked)
        sys_layout.addWidget(self.btn_reboot)

        content_layout.addWidget(sys_block, stretch=2)

        main_layout.addLayout(content_layout)

    # ------------------------------------------------------------------
    # Cierre limpio del teclado virtual del sistema (Wayland/squeekboard)
    # ------------------------------------------------------------------
    def _keyboard_is_active(self) -> bool:
        """True si hay un campo de texto enfocado o el teclado virtual visible."""
        if self._keyboard_dismissed:
            return False
        input_method = QApplication.inputMethod()
        if input_method is not None and input_method.isVisible():
            return True
        return isinstance(QApplication.focusWidget(), QLineEdit)

    def _dismiss_system_keyboard(self) -> bool:
        """Cierra squeekboard antes de ocultar/destruir el diálogo de configuración.

        Devuelve ``True`` cuando había foco/teclado activo, para que quien llame
        retrase el ``accept()``/``reject()`` real antes de destruir la ventana.
        """
        if self._dismissing_keyboard:
            return False
        if not self._keyboard_is_active():
            return False
        self._dismissing_keyboard = True
        self._keyboard_dismissed = True
        try:
            focused = QApplication.focusWidget()
            if focused is not None:
                focused.clearFocus()
            self.clearFocus()
            input_method = QApplication.inputMethod()
            if input_method is not None:
                input_method.reset()
                input_method.hide()
            _hide_system_keyboard_via_dbus()
        except RuntimeError:
            logger.debug("SettingsDialog destruido al cerrar el teclado", exc_info=True)
        finally:
            self._dismissing_keyboard = False
        return True

    def _finish_accept(self) -> None:
        super().accept()

    def _finish_reject(self) -> None:
        super().reject()

    def _finish_close(self) -> None:
        self.close()

    def accept(self) -> None:
        if self._dismiss_system_keyboard():
            # Dejar que Wayland suelte el foco antes de destruir la ventana.
            QTimer.singleShot(150, self._finish_accept)
        else:
            super().accept()

    def reject(self) -> None:
        if self._dismiss_system_keyboard():
            QTimer.singleShot(150, self._finish_reject)
        else:
            super().reject()

    def closeEvent(self, event) -> None:
        if self._dismiss_system_keyboard():
            event.ignore()
            QTimer.singleShot(150, self._finish_close)
        else:
            super().closeEvent(event)

    def hideEvent(self, event) -> None:
        self._dismiss_system_keyboard()
        super().hideEvent(event)

    def _refresh_status_and_scan(self) -> None:
        self.btn_scan.setEnabled(False)
        self.lbl_scan_info.setText("Buscando redes...")

        self.scan_worker = WifiScanWorker(self.network_controller)
        self.scan_worker.finished_scan.connect(self._on_scan_finished)
        self.scan_worker.start()

    def _on_scan_finished(
        self, networks: list[WifiNetwork], status: NetworkStatus
    ) -> None:
        self.btn_scan.setEnabled(True)
        self.lbl_scan_info.setText(f"{len(networks)} redes encontradas")
        self._networks = networks

        # Actualizar estado de red
        if status.connected and status.ssid:
            ip_str = status.ip_address if status.ip_address else "Sin IP"
            self.lbl_current_status.setText(
                f"Conectado a: <b>{status.ssid}</b> | IP local: <b>{ip_str}</b>"
            )
        else:
            self.lbl_current_status.setText("Estado: <b>Desconectado</b>")

        # Rellenar lista
        self.network_list.clear()
        for net in networks:
            tags = []
            if net.active:
                tags.append("● CONECTADA")
            if net.saved:
                tags.append("[Guardada]")
            tag_str = f" {' '.join(tags)}" if tags else ""
            item_text = f"{net.ssid}  ({net.signal}% señal){tag_str}"

            item = QListWidgetItem(item_text)
            item.setData(Qt.ItemDataRole.UserRole, net.ssid)
            self.network_list.addItem(item)

        self.btn_connect.setEnabled(False)

    def _on_network_selected(self) -> None:
        self.btn_connect.setEnabled(len(self.network_list.selectedItems()) > 0)

    def _on_connect_clicked(self) -> None:
        selected_items = self.network_list.selectedItems()
        if not selected_items:
            return

        ssid = selected_items[0].data(Qt.ItemDataRole.UserRole)
        # Buscar información de la red seleccionada
        net = next((n for n in self._networks if n.ssid == ssid), None)
        password: str | None = None

        if net is None or not net.saved:
            pwd_dialog = PasswordDialog(ssid=ssid, parent=self)
            if pwd_dialog.exec() != QDialog.DialogCode.Accepted:
                return
            password = pwd_dialog.get_password()

        self.btn_connect.setEnabled(False)
        self.lbl_scan_info.setText(f"Conectando a {ssid}...")

        self.connect_worker = WifiConnectWorker(
            network_controller=self.network_controller,
            ssid=ssid,
            password=password,
        )
        self.connect_worker.finished_connect.connect(self._on_connect_finished)
        self.connect_worker.start()

    def _on_connect_finished(self, ok: bool, message: str) -> None:
        self.lbl_scan_info.setText(message)
        self._refresh_status_and_scan()

    def _on_update_clicked(self) -> None:
        confirmed = ConfirmDialog.ask(
            parent=self,
            title="¿Actualizar POS?",
            message="¿Buscar actualizaciones ahora? Si hay cambios, el sistema se reiniciará solo.",
            confirm_text="Actualizar",
            cancel_text="Cancelar",
            color="primary",
        )
        if not confirmed:
            return

        self.btn_update.setEnabled(False)
        self.btn_update.setText("Buscando actualizaciones...")
        self.lbl_update_status.setText("Buscando actualizaciones...")

        self.update_worker = UpdateWorker(self.updater)
        self.update_worker.finished_update.connect(self._on_update_finished)
        self.update_worker.start()

    def _on_update_finished(self, result: UpdateResult) -> None:
        self.btn_update.setEnabled(True)
        self.btn_update.setText("⬇  Actualizar POS")
        self.lbl_update_status.setText(result.message)

    def _on_reboot_clicked(self) -> None:
        confirmed = ConfirmDialog.ask(
            parent=self,
            title="¿Reiniciar equipo?",
            message="El sistema se reiniciará automáticamente. No desconectes la alimentación.",
            confirm_text="Reiniciar",
            cancel_text="Cancelar",
            color="primary",
        )
        if confirmed:
            self.reject()
            self.power_controller.reboot()
