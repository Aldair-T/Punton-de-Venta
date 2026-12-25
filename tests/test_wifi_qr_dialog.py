from __future__ import annotations

import json
from unittest.mock import patch

import pytest
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QDialog

from src.hardware.power import MockPowerController
from src.services.wifi_guest_service import build_wifi_qr_payload
from src.ui.main_window import MainWindow
from src.ui.widgets.side_menu import SideMenuOverlay
from src.ui.widgets.wifi_qr_dialog import WifiQrDialog, build_qr_pixmap


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def _write_guest_file(path, ssid="Almacen_Barrio", password="clave-1234"):
    path.write_text(
        json.dumps(
            {
                "ssid": ssid,
                "password": password,
                "updated_at": "2025-01-01T09:00:00",
            }
        ),
        encoding="utf-8",
    )
    return path


# =========================================
# SideMenuOverlay
# =========================================


def test_side_menu_has_wifi_button_below_update_product(qapp):
    side_menu = SideMenuOverlay(power_controller=MockPowerController())
    side_menu.show()

    assert side_menu.btn_wifi_qr.text().strip() == "Wi-Fi Clientes"
    layout = side_menu.panel.layout()
    index_update = layout.indexOf(side_menu.btn_update_product)
    index_wifi = layout.indexOf(side_menu.btn_wifi_qr)
    assert index_update != -1
    assert index_wifi == index_update + 1


def test_side_menu_wifi_button_emits_signal(qapp):
    side_menu = SideMenuOverlay(power_controller=MockPowerController())
    side_menu.show()

    received = []
    side_menu.wifi_qr_requested.connect(lambda: received.append(True))

    side_menu.btn_wifi_qr.click()

    assert received == [True]
    assert not side_menu.is_open()


def test_main_window_opens_wifi_qr_dialog(qapp):
    window = MainWindow(power_controller=MockPowerController())

    with patch("src.ui.main_window.WifiQrDialog") as dialog_cls:
        window.side_menu.btn_wifi_qr.click()

    dialog_cls.assert_called_once()
    dialog_cls.return_value.exec.assert_called_once()
    window.close()


# =========================================
# WifiQrDialog
# =========================================


def test_build_qr_pixmap_is_large_and_black_on_white(qapp):
    payload = build_wifi_qr_payload("MiRed", "clave123")
    pixmap = build_qr_pixmap(payload, size=400)

    assert not pixmap.isNull()
    assert pixmap.width() >= 360
    assert pixmap.height() >= 360


def test_dialog_renders_qr_and_labels(qapp, tmp_path):
    path = _write_guest_file(tmp_path / "wifi_guest.json")
    dialog = WifiQrDialog(path=path)
    dialog.show()

    pixmap = dialog.qr_label.pixmap()
    assert pixmap is not None
    assert not pixmap.isNull()
    assert pixmap.width() >= 360
    assert "Almacen_Barrio" in dialog.ssid_label.text()
    assert "clave-1234" in dialog.password_label.text()
    assert "2025-01-01T09:00:00" in dialog.meta_label.text()
    dialog.close()


def test_dialog_reloads_file_on_each_reload(qapp, tmp_path):
    path = _write_guest_file(tmp_path / "wifi_guest.json", password="clave-vieja")
    dialog = WifiQrDialog(path=path)
    dialog.show()
    assert "clave-vieja" in dialog.password_label.text()

    _write_guest_file(path, password="clave-nueva")
    info = dialog.reload()

    assert info.password == "clave-nueva"
    assert "clave-nueva" in dialog.password_label.text()
    dialog.close()


def test_dialog_shows_demo_when_file_absent(qapp, tmp_path):
    dialog = WifiQrDialog(path=tmp_path / "no_existe.json")
    dialog.show()

    assert dialog._info.is_demo is True
    assert "demo" in dialog.meta_label.text().lower()
    dialog.close()


def test_dialog_auto_closes_after_timeout(qapp, tmp_path):
    path = _write_guest_file(tmp_path / "wifi_guest.json")
    dialog = WifiQrDialog(path=path)
    dialog.show()
    assert dialog.isVisible()

    dialog.close_timer.start(30)
    QTest.qWait(200)

    assert not dialog.isVisible()
    assert dialog.result() == QDialog.DialogCode.Accepted


def test_dialog_close_button_stops_timer(qapp, tmp_path):
    path = _write_guest_file(tmp_path / "wifi_guest.json")
    dialog = WifiQrDialog(path=path)
    dialog.show()

    dialog.btn_close.click()

    assert not dialog.isVisible()
    assert not dialog.close_timer.isActive()
    assert dialog.result() == QDialog.DialogCode.Rejected


def test_dialog_blocks_keyboard_events(qapp, tmp_path):
    path = _write_guest_file(tmp_path / "wifi_guest.json")
    dialog = WifiQrDialog(path=path)
    dialog.show()

    for key, text in (
        (Qt.Key.Key_A, "a"),
        (Qt.Key.Key_Return, "\r"),
        (Qt.Key.Key_Backspace, ""),
    ):
        event = QKeyEvent(
            QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, text
        )
        qapp.sendEvent(dialog, event)
        assert event.isAccepted()

    # Ningún escaneo accidental debe cerrar el diálogo.
    assert dialog.isVisible()
    dialog.close()
