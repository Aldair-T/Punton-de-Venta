"""Diálogo modal con el QR gigante del Wi-Fi de clientes.

Se abre desde el menú lateral y muestra el QR para que los clientes lo escaneen
desde el otro lado del mostrador. Es totalmente autónomo del router: solo lee
``data/wifi_guest.json`` cada vez que se abre, por lo que las rotaciones de
contraseña (09:00 / 17:00) se reflejan sin reiniciar el POS.
"""

from __future__ import annotations

from pathlib import Path

import qrcode
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QKeyEvent, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.services.wifi_guest_service import (
    WifiGuestInfo,
    build_wifi_qr_payload,
    load_wifi_guest_info,
)

#: Tamaño objetivo del QR en píxeles (mínimo ~360x360 para leerlo a distancia).
QR_SIZE = 400

#: Cierre automático del diálogo a los 60 segundos.
AUTO_CLOSE_MS = 60_000


def build_qr_pixmap(payload: str, size: int = QR_SIZE) -> QPixmap:
    """Dibuja el QR en memoria (sin Pillow) usando ``QRCode.get_matrix()``."""
    qr = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=1,
        border=2,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    matrix = qr.get_matrix()

    modules = len(matrix)
    scale = max(1, size // modules)
    actual = scale * modules

    pixmap = QPixmap(actual, actual)
    pixmap.fill(QColor("#FFFFFF"))

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    black = QColor("#000000")
    for row_index, row in enumerate(matrix):
        for col_index, is_dark in enumerate(row):
            if is_dark:
                painter.fillRect(
                    col_index * scale,
                    row_index * scale,
                    scale,
                    scale,
                    black,
                )
    painter.end()
    return pixmap


class WifiQrDialog(QDialog):
    """Modal oscuro con tarjeta blanca y QR negro de gran tamaño."""

    def __init__(
        self,
        parent: QWidget | None = None,
        path: Path | str | None = None,
    ) -> None:
        super().__init__(parent)
        self._path = path
        self._info = WifiGuestInfo(ssid="", password="")

        self.setObjectName("wifiQrDialog")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setModal(True)
        self.setFixedSize(600, 700)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        if parent is not None:
            parent_geo = parent.geometry()
            x = parent_geo.x() + (parent_geo.width() - self.width()) // 2
            y = parent_geo.y() + (parent_geo.height() - self.height()) // 2
            self.move(max(0, x), max(0, y))

        self.close_timer = QTimer(self)
        self.close_timer.setSingleShot(True)
        self.close_timer.setInterval(AUTO_CLOSE_MS)
        self.close_timer.timeout.connect(self._on_auto_close)

        self._setup_ui()
        self.reload()
        self.close_timer.start()
        self.setFocus()

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------
    def _setup_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 20)
        root.setSpacing(12)

        # Barra superior limpia: ✕ a la izquierda + título discreto.
        header = QHBoxLayout()
        header.setSpacing(14)

        self.btn_close = QPushButton("✕")
        self.btn_close.setObjectName("wifiQrCloseIconBtn")
        self.btn_close.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_close.setFixedSize(52, 52)
        self.btn_close.clicked.connect(self._on_close_clicked)
        header.addWidget(self.btn_close)

        self.header_title = QLabel("Wi-Fi Clientes")
        self.header_title.setObjectName("wifiQrHeaderTitle")
        header.addWidget(self.header_title, alignment=Qt.AlignmentFlag.AlignVCenter)
        header.addStretch(1)
        root.addLayout(header)

        # Tarjeta blanca con el QR gigante y los datos de respaldo.
        self.card = QFrame()
        self.card.setObjectName("wifiQrCard")
        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(26, 26, 26, 22)
        card_layout.setSpacing(12)

        self.qr_label = QLabel()
        self.qr_label.setObjectName("wifiQrImage")
        self.qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(self.qr_label, alignment=Qt.AlignmentFlag.AlignCenter)

        self.ssid_label = QLabel()
        self.ssid_label.setObjectName("wifiQrSsid")
        self.ssid_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ssid_label.setWordWrap(True)
        card_layout.addWidget(self.ssid_label)

        self.password_label = QLabel()
        self.password_label.setObjectName("wifiQrPassword")
        self.password_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.password_label.setWordWrap(True)
        card_layout.addWidget(self.password_label)

        root.addWidget(self.card, 1)

        # Texto discreto fuera de la tarjeta (modo demo / última actualización).
        self.meta_label = QLabel()
        self.meta_label.setObjectName("wifiQrMeta")
        self.meta_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.meta_label.setWordWrap(True)
        root.addWidget(self.meta_label)

    # ------------------------------------------------------------------
    # Datos
    # ------------------------------------------------------------------
    def reload(self) -> WifiGuestInfo:
        """Vuelve a leer ``wifi_guest.json`` y actualiza la tarjeta."""
        self._info = load_wifi_guest_info(self._path)
        self._apply_info(self._info)
        return self._info

    def _apply_info(self, info: WifiGuestInfo) -> None:
        payload = build_wifi_qr_payload(info.ssid, info.password)
        self.qr_label.setPixmap(build_qr_pixmap(payload))
        self.ssid_label.setText(f"Red: {info.ssid}")
        self.password_label.setText(f"Contraseña: {info.password}")

        if info.is_demo:
            self.meta_label.setText(
                "Modo demo: no se encontró data/wifi_guest.json con datos reales."
            )
        elif info.updated_at:
            self.meta_label.setText(f"Última actualización: {info.updated_at}")
        else:
            self.meta_label.setText("")

    # ------------------------------------------------------------------
    # Cierre
    # ------------------------------------------------------------------
    def _on_close_clicked(self) -> None:
        self._finish(QDialog.DialogCode.Rejected)

    def _on_auto_close(self) -> None:
        self._finish(QDialog.DialogCode.Accepted)

    def _finish(self, result: QDialog.DialogCode) -> None:
        self.close_timer.stop()
        self.done(result)

    def closeEvent(self, event) -> None:
        self.close_timer.stop()
        super().closeEvent(event)

    # ------------------------------------------------------------------
    # Protección contra el lector de barras
    # ------------------------------------------------------------------
    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Consume cualquier tecla para que un escaneo no se filtre al POS detrás."""
        event.accept()
