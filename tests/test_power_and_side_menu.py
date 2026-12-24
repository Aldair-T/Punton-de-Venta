from unittest.mock import MagicMock, patch

import pytest
from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QApplication

from src.hardware.power import LinuxPowerController, MockPowerController
from src.ui.main_window import MainWindow
from src.ui.widgets.confirm_dialog import ConfirmDialog
from src.ui.widgets.side_menu import SideMenuOverlay


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


# =========================================
# Tests para Power Controllers
# =========================================


def test_mock_power_controller():
    controller = MockPowerController()
    assert controller.last_action is None

    controller.shutdown()
    assert controller.last_action == "shutdown"

    controller.reboot()
    assert controller.last_action == "reboot"


@patch("subprocess.Popen")
def test_linux_power_controller_shutdown_success(mock_popen):
    controller = LinuxPowerController()
    controller.shutdown()

    mock_popen.assert_called_once_with(["sudo", "-n", "/usr/sbin/poweroff"])


@patch("subprocess.Popen")
def test_linux_power_controller_shutdown_fallback(mock_popen):
    # El primer intento falla con FileNotFoundError, el segundo (systemctl) sucede
    mock_popen.side_effect = [FileNotFoundError("sudo not found"), MagicMock()]

    controller = LinuxPowerController()
    controller.shutdown()

    assert mock_popen.call_count == 2
    mock_popen.assert_any_call(["sudo", "-n", "/usr/sbin/poweroff"])
    mock_popen.assert_any_call(["systemctl", "poweroff"])


@patch("subprocess.Popen")
def test_linux_power_controller_reboot_success(mock_popen):
    controller = LinuxPowerController()
    controller.reboot()

    mock_popen.assert_called_once_with(["sudo", "-n", "/usr/sbin/reboot"])


@patch("subprocess.Popen")
def test_linux_power_controller_reboot_fallback(mock_popen):
    mock_popen.side_effect = [OSError("Permission denied"), MagicMock()]

    controller = LinuxPowerController()
    controller.reboot()

    assert mock_popen.call_count == 2
    mock_popen.assert_any_call(["sudo", "-n", "/usr/sbin/reboot"])
    mock_popen.assert_any_call(["systemctl", "reboot"])


# =========================================
# Tests para SideMenuOverlay y MainWindow
# =========================================


def test_side_menu_open_and_close(qapp):
    mock_power = MockPowerController()
    window = MainWindow(power_controller=mock_power)
    window.resize(1280, 720)
    window.show()

    assert not window.side_menu.is_open()

    # Abrir menú con el botón ☰
    window.btn_side_menu.click()
    assert window.side_menu.is_open()

    # Cerrar menú con el botón Cerrar
    window.side_menu.btn_close.click()
    assert not window.side_menu.is_open()

    window.close()


def test_side_menu_click_outside_closes(qapp):
    mock_power = MockPowerController()
    window = MainWindow(power_controller=mock_power)
    window.resize(1280, 720)
    window.show()

    window.btn_side_menu.click()
    assert window.side_menu.is_open()

    # Simular click en la zona de la derecha (x > 340)
    click_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonPress,
        QPointF(500, 300),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    window.side_menu.mousePressEvent(click_event)
    assert not window.side_menu.is_open()

    window.close()


def test_side_menu_shutdown_confirm(qapp):
    mock_power = MockPowerController()
    side_menu = SideMenuOverlay(power_controller=mock_power)
    side_menu.show()

    with patch.object(
        ConfirmDialog,
        "ask",
        return_value=True,
    ):
        side_menu.btn_shutdown.click()

    assert mock_power.last_action == "shutdown"
    assert not side_menu.is_open()


def test_side_menu_shutdown_cancel(qapp):
    mock_power = MockPowerController()
    side_menu = SideMenuOverlay(power_controller=mock_power)
    side_menu.show()

    with patch.object(
        ConfirmDialog,
        "ask",
        return_value=False,
    ):
        side_menu.btn_shutdown.click()

    assert mock_power.last_action is None
    assert side_menu.is_open()


def test_side_menu_update_product_button_emits_signal(qapp):
    mock_power = MockPowerController()
    side_menu = SideMenuOverlay(power_controller=mock_power)
    side_menu.show()

    received = []
    side_menu.update_product_requested.connect(lambda: received.append(True))

    assert side_menu.btn_update_product.text().strip() == "Actualizar producto"
    side_menu.btn_update_product.click()

    assert received == [True]
    assert not side_menu.is_open()


def test_main_window_opens_product_manager_dialog(qapp):
    mock_power = MockPowerController()
    window = MainWindow(power_controller=mock_power)

    with patch("src.ui.main_window.ProductManagerDialog") as dialog_cls:
        window.side_menu.btn_update_product.click()

    dialog_cls.assert_called_once()
    dialog_cls.return_value.exec.assert_called_once()
    window.close()


def test_barcode_ignored_when_side_menu_open(qapp):
    mock_power = MockPowerController()
    window = MainWindow(power_controller=mock_power)
    window.show()

    scanned_codes = []
    window.barcode_scanned.connect(scanned_codes.append)

    # Menú abierto
    window.btn_side_menu.click()
    assert window.side_menu.is_open()

    window._on_barcode_scanned("7790742000105")
    # No debió ser emitido ni procesado
    assert len(scanned_codes) == 0

    # Menú cerrado
    window.side_menu.close_menu()
    window._on_barcode_scanned("7790742000105")
    assert len(scanned_codes) == 1

    window.close()
