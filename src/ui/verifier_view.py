from __future__ import annotations

from decimal import Decimal

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.domain.models import Product


def format_currency_ar(amount: Decimal | float | int | str) -> str:
    """Formatea una cantidad al formato de moneda argentino legible.

    Ejemplos:
      - 3200 -> "$ 3.200"
      - 3200.50 -> "$ 3.200,50"
      - 1500000 -> "$ 1.500.000"
      - 1500000.75 -> "$ 1.500.000,75"
    """
    if isinstance(amount, Decimal):
        dec = amount
    else:
        dec = Decimal(str(amount))

    # Verificar si tiene parte decimal
    int_part = int(dec)
    cents_part = dec - int_part

    # Formato con separador de miles '.'
    formatted_int = f"{abs(int_part):,}".replace(",", ".")

    prefix = "-$ " if dec < 0 else "$ "

    if cents_part == 0:
        return f"{prefix}{formatted_int}"
    else:
        # Formatear 2 decimales con coma
        cents_str = f"{abs(dec):.2f}".split(".")[1]
        return f"{prefix}{formatted_int},{cents_str}"


class VerifierView(QWidget):
    """Vista del Modo Verificador fácil de precios.

    Tiene 3 estados:
    - IDLE (0): En reposo, invita a escanear un código de barras.
    - FOUND (1): Producto encontrado con nombre grande, precio gigante, rubro y botón
      "AGREGAR A LA VENTA".
    - NOT_FOUND (2): Producto no encontrado, muestra el código escaneado sin bloquear flujo.
    """

    STATE_IDLE = 0
    STATE_FOUND = 1
    STATE_NOT_FOUND = 2

    add_to_sale_requested = pyqtSignal(Product)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("verifierView")

        self._current_product: Product | None = None
        self._init_ui()
        self.show_idle()

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(40, 30, 40, 30)

        self._stack = QStackedWidget(self)
        self._stack.setObjectName("verifierStack")

        # 1. Página IDLE (Reposo)
        self._idle_page = self._build_idle_page()
        self._stack.addWidget(self._idle_page)

        # 2. Página FOUND (Producto Encontrado)
        self._found_page = self._build_found_page()
        self._stack.addWidget(self._found_page)

        # 3. Página NOT_FOUND (No Encontrado)
        self._not_found_page = self._build_not_found_page()
        self._stack.addWidget(self._not_found_page)

        main_layout.addWidget(self._stack)

    def _build_idle_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("verifierIdlePage")
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(25)

        icon_label = QLabel("🔎")
        icon_label.setObjectName("verifierIdleIcon")
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title_label = QLabel("VERIFICADOR DE PRECIOS")
        title_label.setObjectName("verifierIdleTitle")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        msg_label = QLabel("Escaneá un código de barras para consultar el precio")
        msg_label.setObjectName("verifierIdleMessage")
        msg_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        msg_label.setWordWrap(True)

        layout.addWidget(icon_label)
        layout.addWidget(title_label)
        layout.addWidget(msg_label)
        return page

    def _build_found_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("verifierFoundPage")
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(15)

        self.lbl_product_category = QLabel()
        self.lbl_product_category.setObjectName("verifierProductCategory")
        self.lbl_product_category.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.lbl_product_name = QLabel()
        self.lbl_product_name.setObjectName("verifierProductName")
        self.lbl_product_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_product_name.setWordWrap(True)

        self.lbl_product_price = QLabel()
        self.lbl_product_price.setObjectName("verifierProductPrice")
        self.lbl_product_price.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.btn_add_to_sale = QPushButton("🛒 AGREGAR A LA VENTA")
        self.btn_add_to_sale.setObjectName("verifierBtnAddToSale")
        self.btn_add_to_sale.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_add_to_sale.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_add_to_sale.clicked.connect(self._on_add_to_sale_clicked)

        # Botón centrado horizontalmente
        btn_container = QHBoxLayout()
        btn_container.setAlignment(Qt.AlignmentFlag.AlignCenter)
        btn_container.addWidget(self.btn_add_to_sale)

        layout.addWidget(self.lbl_product_category)
        layout.addWidget(self.lbl_product_name)
        layout.addWidget(self.lbl_product_price)
        layout.addSpacing(10)
        layout.addLayout(btn_container)
        return page

    def _build_not_found_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("verifierNotFoundPage")
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(20)

        icon_label = QLabel("⚠️")
        icon_label.setObjectName("verifierNotFoundIcon")
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title_label = QLabel("PRODUCTO NO ENCONTRADO")
        title_label.setObjectName("verifierNotFoundTitle")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.lbl_not_found_code = QLabel()
        self.lbl_not_found_code.setObjectName("verifierNotFoundCode")
        self.lbl_not_found_code.setAlignment(Qt.AlignmentFlag.AlignCenter)

        hint_label = QLabel("Podés escanear otro código directamente...")
        hint_label.setObjectName("verifierNotFoundHint")
        hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(icon_label)
        layout.addWidget(title_label)
        layout.addWidget(self.lbl_not_found_code)
        layout.addWidget(hint_label)
        return page

    @property
    def current_state(self) -> int:
        return self._stack.currentIndex()

    @property
    def current_product(self) -> Product | None:
        return self._current_product

    def show_idle(self) -> None:
        """Pone la vista en estado de reposo esperando un escaneo."""
        self._current_product = None
        self._stack.setCurrentIndex(self.STATE_IDLE)

    def show_product(self, product: Product) -> None:
        """Muestra la información de un producto encontrado."""
        self._current_product = product

        category_text = f"RUBRO: {product.category.upper()}" if product.category else ""
        self.lbl_product_category.setText(category_text)
        self.lbl_product_name.setText(product.name)
        self.lbl_product_price.setText(format_currency_ar(product.price))

        self._stack.setCurrentIndex(self.STATE_FOUND)

    def show_not_found(self, barcode: str) -> None:
        """Muestra el estado de no encontrado con el código escaneado."""
        self._current_product = None
        self.lbl_not_found_code.setText(f"Código: {barcode}")
        self._stack.setCurrentIndex(self.STATE_NOT_FOUND)

    def _on_add_to_sale_clicked(self) -> None:
        if self._current_product is not None:
            self.add_to_sale_requested.emit(self._current_product)
