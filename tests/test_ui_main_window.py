import pytest
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import QApplication, QPushButton

from config import settings
from src.ui.main_window import MainWindow


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_main_window_initialization(qapp):
    window = MainWindow()

    assert window.windowTitle() == "POS Almacén"
    if not settings.is_prod:
        assert window.width() == 1280
        assert window.height() == 720
    assert window.stack.currentIndex() == 0
    assert window.btn_verifier.isChecked()
    assert not window.btn_pos.isChecked()
    window.close()


def test_navigation_stack_switching(qapp):
    window = MainWindow()

    # Cambiar a SUMA / TICKET
    window.btn_pos.click()
    assert window.stack.currentIndex() == 1
    assert window.btn_pos.isChecked()
    assert not window.btn_verifier.isChecked()

    # Volver a VERIFICADOR
    window.btn_verifier.click()
    assert window.stack.currentIndex() == 0
    assert window.btn_verifier.isChecked()
    window.close()


def test_status_indicator_toggle(qapp):
    window = MainWindow()

    assert "Offline" in window.status_indicator.text()
    assert window.status_indicator.property("online") == "false"
    
    window.set_online_status(True)
    assert "Online" in window.status_indicator.text()
    assert window.status_indicator.property("online") == "true"

    window.set_online_status(False)
    assert "Offline" in window.status_indicator.text()
    assert window.status_indicator.property("online") == "false"
    window.close()


def test_barcode_scanner_no_duplicate_characters(qapp):
    window = MainWindow()

    scanned_codes = []
    window.barcode_scanned.connect(scanned_codes.append)

    test_code = "7790742000105"
    # Simular que los eventos se envían tanto a la ventana
    # como a un objeto no QWidget (ej. QObject base)
    non_widget_obj = window.scanner_filter

    for char in test_code:
        press = QKeyEvent(QEvent.Type.KeyPress, 0, Qt.KeyboardModifier.NoModifier, char)
        # Evento enviado primero a un QObject no-widget (que debe ignorarse)
        qapp.sendEvent(non_widget_obj, press)
        # Evento enviado al widget activo
        qapp.sendEvent(window.centralWidget(), press)

    enter_press = QKeyEvent(
        QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier
    )
    qapp.sendEvent(window.centralWidget(), enter_press)

    assert len(scanned_codes) == 1
    assert scanned_codes[0] == test_code
    assert scanned_codes[0] != "77779900774422000000110055"
    window.close()


def test_scanner_enter_does_not_trigger_focused_button(qapp):
    window = MainWindow()

    button_clicks = []
    dummy_btn = QPushButton("Dummy", window)
    dummy_btn.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    dummy_btn.setFocus()
    dummy_btn.clicked.connect(lambda: button_clicks.append(True))

    # Simular escaneo con foco en dummy_btn
    for char in "123":
        press = QKeyEvent(QEvent.Type.KeyPress, 0, Qt.KeyboardModifier.NoModifier, char)
        qapp.sendEvent(dummy_btn, press)

    enter_press = QKeyEvent(
        QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier
    )
    enter_release = QKeyEvent(
        QEvent.Type.KeyRelease, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier
    )

    qapp.sendEvent(dummy_btn, enter_press)
    qapp.sendEvent(dummy_btn, enter_release)

    # El botón enfocado NO debió ser activado
    assert len(button_clicks) == 0
    window.close()
