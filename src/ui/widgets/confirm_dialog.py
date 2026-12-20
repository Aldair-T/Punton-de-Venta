from __future__ import annotations

from typing import Literal

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

ConfirmColor = Literal["danger", "primary"]


class ConfirmDialog(QDialog):
    """Diálogo de confirmación táctil propio, sin bordes de SO, tema oscuro y alto contraste."""

    def __init__(
        self,
        title: str,
        message: str,
        confirm_text: str = "Confirmar",
        cancel_text: str = "Cancelar",
        color: ConfirmColor = "primary",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("confirmDialog")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setModal(True)
        self.setFixedSize(620, 340)

        # Si hay ventana padre, centramos sobre ella
        if parent is not None:
            parent_geo = parent.geometry()
            x = parent_geo.x() + (parent_geo.width() - 620) // 2
            y = parent_geo.y() + (parent_geo.height() - 340) // 2
            self.move(max(0, x), max(0, y))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(18)

        # Título grande y de alto contraste
        self.title_label = QLabel(title)
        self.title_label.setObjectName("confirmDialogTitle")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setWordWrap(True)
        layout.addWidget(self.title_label)

        # Mensaje claro
        self.message_label = QLabel(message)
        self.message_label.setObjectName("confirmDialogMessage")
        self.message_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message_label.setWordWrap(True)
        layout.addWidget(self.message_label)

        layout.addStretch(1)

        # Botones táctiles grandes (>= 60px)
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(20)

        self.btn_cancel = QPushButton(cancel_text)
        self.btn_cancel.setObjectName("confirmDialogCancelBtn")
        self.btn_cancel.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_cancel.setMinimumHeight(64)
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_confirm = QPushButton(confirm_text)
        if color == "danger":
            self.btn_confirm.setObjectName("confirmDialogDangerBtn")
        else:
            self.btn_confirm.setObjectName("confirmDialogPrimaryBtn")
        self.btn_confirm.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_confirm.setMinimumHeight(64)
        self.btn_confirm.clicked.connect(self.accept)

        btn_layout.addWidget(self.btn_cancel, 1)
        btn_layout.addWidget(self.btn_confirm, 1)

        layout.addLayout(btn_layout)

    @classmethod
    def ask(
        cls,
        parent: QWidget | None,
        title: str,
        message: str,
        confirm_text: str = "Confirmar",
        cancel_text: str = "Cancelar",
        color: ConfirmColor = "primary",
    ) -> bool:
        dialog = cls(
            title=title,
            message=message,
            confirm_text=confirm_text,
            cancel_text=cancel_text,
            color=color,
            parent=parent,
        )
        return dialog.exec() == QDialog.DialogCode.Accepted
