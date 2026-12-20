from unittest.mock import patch

import pytest
from PyQt6.QtWidgets import QApplication

from src.hardware.network import MockNetworkController
from src.hardware.power import MockPowerController
from src.ui.widgets.confirm_dialog import ConfirmDialog
from src.ui.widgets.settings_dialog import PasswordDialog, SettingsDialog


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_password_dialog(qapp):
    dialog = PasswordDialog(ssid="Red_Prueba")
    dialog.input_pwd.setText("mi_clave_123")
    assert dialog.get_password() == "mi_clave_123"


def test_settings_dialog_initialization(qapp):
    mock_net = MockNetworkController()
    mock_pow = MockPowerController()

    dialog = SettingsDialog(network_controller=mock_net, power_controller=mock_pow)
    dialog.show()

    # Esperar finalización del worker en test si fuera asíncrono y procesar eventos de Qt
    if dialog.scan_worker:
        dialog.scan_worker.wait()
    qapp.processEvents()

    assert dialog.network_list.count() > 0
    dialog.close()


def test_settings_dialog_reboot_confirm(qapp):
    mock_net = MockNetworkController()
    mock_pow = MockPowerController()

    dialog = SettingsDialog(network_controller=mock_net, power_controller=mock_pow)
    dialog.show()

    with patch.object(
        ConfirmDialog,
        "ask",
        return_value=True,
    ):
        dialog.btn_reboot.click()

    assert mock_pow.last_action == "reboot"
