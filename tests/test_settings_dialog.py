from contextlib import contextmanager
from unittest.mock import MagicMock, patch

import pytest
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from src.hardware.network import MockNetworkController
from src.hardware.power import MockPowerController
from src.hardware.updater import MockAppUpdater, UpdateResult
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


@contextmanager
def _patch_keyboard_dismissal(fake_input_method):
    """Simula el teclado virtual y evita lanzar dbus-send real."""
    with patch.object(
        QApplication, "inputMethod", return_value=fake_input_method
    ), patch("src.ui.widgets.settings_dialog.subprocess.Popen") as popen:
        yield popen


def test_password_dialog_cancel_dismisses_system_keyboard(qapp):
    dialog = PasswordDialog(ssid="Red_Prueba")
    dialog.show()
    dialog.input_pwd.setFocus()
    qapp.processEvents()
    assert dialog.input_pwd.hasFocus()

    fake_input_method = MagicMock()
    with _patch_keyboard_dismissal(fake_input_method) as popen:
        dialog.btn_cancel.click()
        assert dialog.isVisible()  # el cierre real se retrasa 150 ms
        QTest.qWait(250)

    fake_input_method.reset.assert_called()
    fake_input_method.hide.assert_called()
    popen.assert_called_once()
    args = popen.call_args[0][0]
    assert args[0] == "dbus-send"
    assert "sm.puri.OSK0.SetVisible" in args
    assert "boolean:false" in args
    assert not dialog.input_pwd.hasFocus()
    assert not dialog.isVisible()
    assert dialog.result() == PasswordDialog.DialogCode.Rejected


def test_password_dialog_accept_dismisses_system_keyboard(qapp):
    dialog = PasswordDialog(ssid="Red_Prueba")
    dialog.input_pwd.setText("clave")
    dialog.show()
    dialog.input_pwd.setFocus()
    qapp.processEvents()

    fake_input_method = MagicMock()
    with _patch_keyboard_dismissal(fake_input_method) as popen:
        dialog.btn_accept.click()
        QTest.qWait(250)

    fake_input_method.reset.assert_called()
    fake_input_method.hide.assert_called()
    popen.assert_called_once()
    assert not dialog.input_pwd.hasFocus()
    assert dialog.result() == PasswordDialog.DialogCode.Accepted
    assert not dialog.isVisible()


def test_password_dialog_close_event_dismisses_system_keyboard(qapp):
    dialog = PasswordDialog(ssid="Red_Prueba")
    dialog.show()
    dialog.input_pwd.setFocus()
    qapp.processEvents()

    fake_input_method = MagicMock()
    with _patch_keyboard_dismissal(fake_input_method):
        dialog.close()
        QTest.qWait(250)

    fake_input_method.reset.assert_called()
    fake_input_method.hide.assert_called()
    assert not dialog.input_pwd.hasFocus()
    assert not dialog.isVisible()


def test_password_dialog_closes_immediately_without_keyboard(qapp):
    """Sin foco ni teclado virtual no se retrasa ni se invoca dbus-send."""
    dialog = PasswordDialog(ssid="Red_Prueba")
    fake_input_method = MagicMock()
    fake_input_method.isVisible.return_value = False

    with patch.object(
        QApplication, "inputMethod", return_value=fake_input_method
    ), patch("src.ui.widgets.settings_dialog.subprocess.Popen") as popen:
        dialog.reject()

    popen.assert_not_called()
    assert dialog.result() == PasswordDialog.DialogCode.Rejected
    assert not dialog.isVisible()


def test_settings_dialog_close_dismisses_system_keyboard(qapp):
    dialog = SettingsDialog(
        network_controller=MockNetworkController(),
        power_controller=MockPowerController(),
    )
    dialog.show()
    if dialog.scan_worker:
        dialog.scan_worker.wait()
    qapp.processEvents()

    fake_input_method = MagicMock()
    with _patch_keyboard_dismissal(fake_input_method) as popen:
        dialog.close()
        QTest.qWait(250)

    fake_input_method.reset.assert_called()
    fake_input_method.hide.assert_called()
    popen.assert_called_once()
    assert not dialog.isVisible()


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
    dialog.close()


def test_settings_dialog_update_cancel(qapp):
    mock_net = MockNetworkController()
    mock_pow = MockPowerController()
    mock_upd = MockAppUpdater()

    dialog = SettingsDialog(
        network_controller=mock_net,
        power_controller=mock_pow,
        updater=mock_upd,
    )
    dialog.show()

    assert dialog.btn_update.minimumHeight() >= 60

    with patch.object(
        ConfirmDialog,
        "ask",
        return_value=False,
    ) as mock_ask:
        dialog.btn_update.click()
        assert mock_ask.called
        msg = mock_ask.call_args[1]["message"]
        assert "¿Buscar actualizaciones ahora?" in msg

    assert mock_upd.last_action is None
    assert dialog.update_worker is None
    dialog.close()


def test_settings_dialog_update_success_flow(qapp):
    mock_net = MockNetworkController()
    mock_pow = MockPowerController()
    mock_upd = MockAppUpdater(
        result=UpdateResult(
            ok=True, updated=True, message="Actualización descargada. Reiniciando POS..."
        )
    )

    dialog = SettingsDialog(
        network_controller=mock_net,
        power_controller=mock_pow,
        updater=mock_upd,
    )
    dialog.show()

    with patch.object(
        ConfirmDialog,
        "ask",
        return_value=True,
    ):
        dialog.btn_update.click()

    # El worker debe haberse iniciado
    assert dialog.update_worker is not None
    dialog.update_worker.wait()
    qapp.processEvents()

    assert mock_upd.last_action == "update"
    assert dialog.btn_update.isEnabled()
    assert dialog.lbl_update_status.text() == "Actualización descargada. Reiniciando POS..."
    dialog.close()

