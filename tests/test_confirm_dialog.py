from unittest.mock import patch

import pytest
from PyQt6.QtWidgets import QApplication, QDialog

from src.ui.widgets.confirm_dialog import ConfirmDialog


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_confirm_dialog_creation(qapp):
    dialog = ConfirmDialog(
        title="Título de prueba",
        message="Mensaje de prueba",
        confirm_text="Aceptar",
        cancel_text="Cancelar",
        color="danger",
    )
    assert dialog.title_label.text() == "Título de prueba"
    assert dialog.message_label.text() == "Mensaje de prueba"
    assert dialog.btn_confirm.text() == "Aceptar"
    assert dialog.btn_cancel.text() == "Cancelar"
    assert dialog.btn_confirm.objectName() == "confirmDialogDangerBtn"


def test_confirm_dialog_ask_accepted(qapp):
    with patch.object(ConfirmDialog, "exec", return_value=QDialog.DialogCode.Accepted):
        res = ConfirmDialog.ask(
            parent=None,
            title="Prueba",
            message="¿Confirmar?",
            confirm_text="Si",
            cancel_text="No",
            color="primary",
        )
        assert res is True


def test_confirm_dialog_ask_rejected(qapp):
    with patch.object(ConfirmDialog, "exec", return_value=QDialog.DialogCode.Rejected):
        res = ConfirmDialog.ask(
            parent=None,
            title="Prueba",
            message="¿Confirmar?",
        )
        assert res is False
