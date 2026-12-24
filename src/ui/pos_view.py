from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from config import settings
from src.constants import QUICK_RUBROS
from src.data.repositories import ProductRepository, SaleRepository
from src.domain.cart import Cart
from src.domain.models import Product, Sale, format_currency
from src.hardware.printer_base import TicketPrinter
from src.hardware.printer_mock import MockPrinter
from src.hardware.ticket_format import format_quantity
from src.ui.widgets.confirm_dialog import ConfirmDialog

if TYPE_CHECKING:
    from src.domain.models import CartItem


class CartItemWidget(QFrame):
    """Widget táctil de una fila del carrito (Muestra SOLO Nombre, Cantidad y Subtotal)."""

    increase_requested = pyqtSignal(int)
    decrease_requested = pyqtSignal(int)
    remove_requested = pyqtSignal(int)

    def __init__(
        self,
        index: int,
        item: CartItem,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.index = index
        self.setObjectName("cartItemRow")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(12)

        # Información del producto (Nombre, cantidad x unitario)
        info_layout = QVBoxLayout()
        info_layout.setSpacing(4)

        lbl_name = QLabel(item.name)
        lbl_name.setObjectName("cartItemName")
        lbl_name.setWordWrap(True)

        qty_str = format_quantity(item.quantity)
        price_str = format_currency(item.unit_price)
        lbl_detail = QLabel(f"{qty_str} x {price_str}")
        lbl_detail.setObjectName("cartItemDetail")

        info_layout.addWidget(lbl_name)
        info_layout.addWidget(lbl_detail)

        layout.addLayout(info_layout, stretch=3)

        # Subtotal
        subtotal_val = (
            item.subtotal
            if item.subtotal is not None
            else (item.quantity * item.unit_price)
        )
        lbl_subtotal = QLabel(format_currency(subtotal_val))
        lbl_subtotal.setObjectName("cartItemSubtotal")
        lbl_subtotal.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )

        layout.addWidget(lbl_subtotal, stretch=2)

        # Botones táctiles (+, -, X)
        actions_layout = QHBoxLayout()
        actions_layout.setSpacing(6)

        btn_plus = QPushButton("+")
        btn_plus.setObjectName("btnCartPlus")
        btn_plus.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn_plus.setMinimumSize(48, 48)
        btn_plus.clicked.connect(lambda: self.increase_requested.emit(self.index))

        btn_minus = QPushButton("-")
        btn_minus.setObjectName("btnCartMinus")
        btn_minus.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn_minus.setMinimumSize(48, 48)
        btn_minus.clicked.connect(lambda: self.decrease_requested.emit(self.index))

        btn_remove = QPushButton("X")
        btn_remove.setObjectName("btnCartRemove")
        btn_remove.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn_remove.setMinimumSize(48, 48)
        btn_remove.clicked.connect(lambda: self.remove_requested.emit(self.index))

        actions_layout.addWidget(btn_plus)
        actions_layout.addWidget(btn_minus)
        actions_layout.addWidget(btn_remove)

        layout.addLayout(actions_layout)


class PosView(QWidget):
    """Vista Modo Suma / Ticket (Fase 5) para pantalla táctil de 1280x720."""

    def __init__(
        self,
        product_repo: ProductRepository | None = None,
        sale_repo: SaleRepository | None = None,
        printer: TicketPrinter | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("posView")

        self.product_repo = (
            product_repo if product_repo is not None else ProductRepository()
        )
        self.sale_repo = sale_repo if sale_repo is not None else SaleRepository()
        self.printer = (
            printer if printer is not None else MockPrinter(width=settings.ticket_width)
        )

        self.cart = Cart()
        self._visor_buffer = ""
        self.show_dev_dialogs = False
        self.confirm_clear = True

        self.last_saved_sale: Sale | None = None
        self.last_printed_ticket: str | None = None

        self._setup_ui()
        self._refresh_ui()

    def _setup_ui(self) -> None:
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(15, 15, 15, 15)
        main_layout.setSpacing(15)

        # ----------------------------------------------------
        # COLUMNA IZQUIERDA (~58%): Lista Carrito + Total + Botones
        # ----------------------------------------------------
        left_widget = QWidget()
        left_widget.setObjectName("leftCol")
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(10)

        # Notice label no bloqueante (aviso de escaneo / errores)
        self.status_notice = QLabel("")
        self.status_notice.setObjectName("posNoticeLabel")
        self.status_notice.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_notice.hide()
        left_layout.addWidget(self.status_notice)

        # Cart Scroll Area
        self.cart_scroll = QScrollArea()
        self.cart_scroll.setObjectName("cartScroll")
        self.cart_scroll.setWidgetResizable(True)
        self.cart_scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.cart_content = QWidget()
        self.cart_content.setObjectName("cartContent")
        self.cart_layout = QVBoxLayout(self.cart_content)
        self.cart_layout.setContentsMargins(5, 5, 5, 5)
        self.cart_layout.setSpacing(8)
        self.cart_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.cart_scroll.setWidget(self.cart_content)
        left_layout.addWidget(self.cart_scroll, stretch=1)

        # Banner de TOTAL
        total_banner = QFrame()
        total_banner.setObjectName("totalBanner")
        total_layout = QHBoxLayout(total_banner)
        total_layout.setContentsMargins(20, 10, 20, 10)

        lbl_total_title = QLabel("TOTAL:")
        lbl_total_title.setObjectName("totalTitle")

        self.lbl_total_amount = QLabel("$ 0,00")
        self.lbl_total_amount.setObjectName("totalAmount")
        self.lbl_total_amount.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )

        total_layout.addWidget(lbl_total_title)
        total_layout.addWidget(self.lbl_total_amount, stretch=1)

        left_layout.addWidget(total_banner)

        # Botones inferiores grandes (>= 70px)
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(12)

        self.btn_print = QPushButton("IMPRIMIR TICKET")
        self.btn_print.setObjectName("btnPrintSale")
        self.btn_print.setMinimumHeight(70)
        self.btn_print.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_print.clicked.connect(self._on_print_sale_clicked)

        self.btn_new_sale = QPushButton("NUEVA VENTA")
        self.btn_new_sale.setObjectName("btnNewSale")
        self.btn_new_sale.setMinimumHeight(70)
        self.btn_new_sale.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_new_sale.clicked.connect(self._on_new_sale_clicked)

        btn_layout.addWidget(self.btn_print, stretch=3)
        btn_layout.addWidget(self.btn_new_sale, stretch=2)

        left_layout.addLayout(btn_layout)

        main_layout.addWidget(left_widget, stretch=58)

        # ----------------------------------------------------
        # COLUMNA DERECHA (~42%): Visor + Teclado + Rubros
        # ----------------------------------------------------
        right_widget = QWidget()
        right_widget.setObjectName("rightCol")
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(10)

        # Visor del importe tipeado (QLabel, NO QLineEdit)
        lbl_visor_title = QLabel("IMPORTE BALANZA / TECLADO")
        lbl_visor_title.setObjectName("sectionHeader")
        right_layout.addWidget(lbl_visor_title)

        self.visor_display = QLabel("$ 0,00")
        self.visor_display.setObjectName("visorDisplay")
        self.visor_display.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        right_layout.addWidget(self.visor_display)

        # Teclado Numérico Táctil
        keypad_layout = QGridLayout()
        keypad_layout.setSpacing(6)

        keys = [
            ("7", 0, 0, 1, 1),
            ("8", 0, 1, 1, 1),
            ("9", 0, 2, 1, 1),
            ("C", 0, 3, 1, 1),
            ("4", 1, 0, 1, 1),
            ("5", 1, 1, 1, 1),
            ("6", 1, 2, 1, 1),
            ("Borrar", 1, 3, 1, 1),
            ("1", 2, 0, 1, 1),
            ("2", 2, 1, 1, 1),
            ("3", 2, 2, 1, 1),
            (",", 2, 3, 1, 1),
            ("0", 3, 0, 1, 2),
            ("00", 3, 2, 1, 2),
        ]

        for key_text, r, c, rs, cs in keys:
            btn = QPushButton(key_text)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setMinimumHeight(60)

            if key_text == "C":
                btn.setObjectName("keypadBtnClear")
            elif key_text == "Borrar":
                btn.setObjectName("keypadBtnBack")
            else:
                btn.setObjectName("keypadBtn")

            btn.clicked.connect(lambda _, k=key_text: self._on_keypad_pressed(k))
            keypad_layout.addWidget(btn, r, c, rs, cs)

        right_layout.addLayout(keypad_layout)

        # Rubros Rápida selección (balanzas Systel / directa)
        lbl_rubros_title = QLabel("RUBROS RÁPIDOS")
        lbl_rubros_title.setObjectName("sectionHeader")
        right_layout.addWidget(lbl_rubros_title)

        rubros_layout = QHBoxLayout()
        rubros_layout.setSpacing(8)

        for label_name, category_code in QUICK_RUBROS:
            rubro_btn = QPushButton(label_name)
            rubro_btn.setObjectName("quickRubroBtn")
            rubro_btn.setMinimumHeight(65)
            rubro_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            rubro_btn.clicked.connect(
                lambda _, lbl=label_name, cat=category_code: self._on_quick_rubro_clicked(
                    lbl, cat
                )
            )
            rubros_layout.addWidget(rubro_btn, stretch=1)

        right_layout.addLayout(rubros_layout)

        main_layout.addWidget(right_widget, stretch=42)

    # --------------------------------------------------------
    # MÉTODOS PÚBLICOS
    # --------------------------------------------------------
    def handle_barcode(self, barcode: str) -> None:
        """Procesa un código de barras escaneado en Modo POS."""
        code = barcode.strip()
        if not code:
            return

        product = self.product_repo.get_by_barcode(code)
        if product:
            self.cart.add_product(product)
            self._show_notice(f"Agregado: {product.name}", is_error=False)
        else:
            self._show_notice(f"Producto no encontrado: {code}", is_error=True)

        self._refresh_ui()

    def add_product(self, product: Product) -> None:
        """Agrega un producto directamente al carrito (p.ej. desde Verificador)."""
        self.cart.add_product(product)
        self._show_notice(f"Agregado: {product.name}", is_error=False)
        self._refresh_ui()

    def scroll_to_top(self) -> None:
        """Desplaza la lista del carrito al inicio (último ítem agregado)."""
        self.cart_scroll.verticalScrollBar().setValue(0)

    # --------------------------------------------------------
    # LÓGICA INTERNA
    # --------------------------------------------------------
    def _on_keypad_pressed(self, key: str) -> None:
        if key == "C":
            self._visor_buffer = ""
        elif key == "Borrar":
            self._visor_buffer = self._visor_buffer[:-1]
        elif key in (",", "."):
            if "," not in self._visor_buffer and "." not in self._visor_buffer:
                if not self._visor_buffer:
                    self._visor_buffer = "0,"
                else:
                    self._visor_buffer += ","
        elif key == "00":
            if self._visor_buffer and self._visor_buffer != "0":
                if "," in self._visor_buffer:
                    parts = self._visor_buffer.split(",")
                    if len(parts[1]) == 0:
                        self._visor_buffer += "00"
                    elif len(parts[1]) == 1:
                        self._visor_buffer += "0"
                else:
                    self._visor_buffer += "00"
        else:  # Dígitos '0'-'9'
            if self._visor_buffer == "0":
                self._visor_buffer = key
            else:
                if "," in self._visor_buffer:
                    parts = self._visor_buffer.split(",")
                    if len(parts[1]) < 2:
                        self._visor_buffer += key
                else:
                    if len(self._visor_buffer) < 8:
                        self._visor_buffer += key

        self._update_visor_display()

    def _get_visor_amount(self) -> Decimal:
        if not self._visor_buffer:
            return Decimal("0.00")
        try:
            clean_str = self._visor_buffer.replace(",", ".")
            return Decimal(clean_str).quantize(Decimal("0.01"))
        except (ValueError, InvalidOperation):
            return Decimal("0.00")

    def _update_visor_display(self) -> None:
        if not self._visor_buffer:
            self.visor_display.setText("$ 0,00")
            return

        if self._visor_buffer.endswith(","):
            val = self._get_visor_amount()
            formatted = format_currency(val)
            # Mantener la coma al final durante el tipeo
            self.visor_display.setText(f"{formatted[:-3]},")
        elif "," in self._visor_buffer:
            parts = self._visor_buffer.split(",")
            if len(parts[1]) == 1:
                val = self._get_visor_amount()
                formatted = format_currency(val)
                self.visor_display.setText(f"{formatted[:-1]}")
            else:
                self.visor_display.setText(format_currency(self._get_visor_amount()))
        else:
            self.visor_display.setText(format_currency(self._get_visor_amount()))

    def _on_quick_rubro_clicked(self, label: str, category: str) -> None:
        amount = self._get_visor_amount()
        if amount <= Decimal("0"):
            self._show_notice(
                "Tipee un importe en el teclado primero", is_error=True
            )
            return

        self.cart.add_quick_item(category=category, amount=amount, name=label)
        self._visor_buffer = ""
        self._update_visor_display()
        self._show_notice(f"Agregado {label}: {format_currency(amount)}", is_error=False)
        self._refresh_ui()

    def _on_increase_qty(self, index: int) -> None:
        if 0 <= index < self.cart.item_count:
            current_qty = self.cart.items[index].quantity
            self.cart.update_quantity(index, current_qty + Decimal("1"))
            self._refresh_ui()

    def _on_decrease_qty(self, index: int) -> None:
        if 0 <= index < self.cart.item_count:
            current_qty = self.cart.items[index].quantity
            if current_qty > Decimal("1"):
                self.cart.update_quantity(index, current_qty - Decimal("1"))
            else:
                self.cart.remove_item(index)
            self._refresh_ui()

    def _on_remove_item(self, index: int) -> None:
        if 0 <= index < self.cart.item_count:
            self.cart.remove_item(index)
            self._refresh_ui()

    def _on_print_sale_clicked(self) -> None:
        if self.cart.is_empty:
            self._show_notice("El carrito está vacío", is_error=True)
            return

        sale = self.cart.to_sale()
        saved_sale = self.sale_repo.create(sale)
        printed_text = self.printer.print_sale(saved_sale)

        self.last_saved_sale = saved_sale
        self.last_printed_ticket = printed_text

        total_str = format_currency(saved_sale.total or Decimal("0"))
        self.cart.clear()
        self._visor_buffer = ""
        self._update_visor_display()
        self._refresh_ui()

        self._show_notice(
            f"¡Venta #{saved_sale.id} cobrada ({total_str})!", is_error=False
        )

        if self.show_dev_dialogs:
            self._show_dev_ticket_dialog(saved_sale, printed_text)

    def _on_new_sale_clicked(self) -> None:
        if self.cart.is_empty:
            self._visor_buffer = ""
            self._update_visor_display()
            self._show_notice("Carrito limpio", is_error=False)
            return

        if self.confirm_clear:
            confirmed = ConfirmDialog.ask(
                parent=self,
                title="Nueva Venta",
                message="¿Desea cancelar la venta actual y limpiar el carrito?",
                confirm_text="Nueva Venta",
                cancel_text="Cancelar",
                color="danger",
            )
            if not confirmed:
                return

        self.cart.clear()
        self._visor_buffer = ""
        self._update_visor_display()
        self._refresh_ui()
        self._show_notice("Nueva venta iniciada", is_error=False)

    def _show_notice(
        self, message: str, is_error: bool = False, timeout_ms: int = 3000
    ) -> None:
        self.status_notice.setText(message)
        self.status_notice.setProperty("error", "true" if is_error else "false")
        self.status_notice.style().unpolish(self.status_notice)
        self.status_notice.style().polish(self.status_notice)
        self.status_notice.show()
        QTimer.singleShot(timeout_ms, self._clear_notice)

    def _clear_notice(self) -> None:
        self.status_notice.setText("")
        self.status_notice.hide()

    def _show_dev_ticket_dialog(self, sale: Sale, ticket_text: str) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle(f"Ticket Vista Previa - Venta #{sale.id}")
        dialog.setMinimumSize(400, 500)

        dlg_layout = QVBoxLayout(dialog)

        title = QLabel(f"Venta #{sale.id} Registrada")
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: #2ECC71;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        text_edit = QTextEdit()
        text_edit.setReadOnly(True)
        text_edit.setFontFamily("Courier New")
        text_edit.setStyleSheet(
            "background-color: #000000; color: #00FF00; font-size: 16px; padding: 10px;"
        )
        text_edit.setPlainText(ticket_text)

        btn_close = QPushButton("CERRAR")
        btn_close.setMinimumHeight(50)
        btn_close.setStyleSheet(
            "font-size: 18px; font-weight: bold; background-color: #007BFF; color: white;"
        )
        btn_close.clicked.connect(dialog.accept)

        dlg_layout.addWidget(title)
        dlg_layout.addWidget(text_edit)
        dlg_layout.addWidget(btn_close)

        dialog.exec()

    def _refresh_ui(self) -> None:
        # Limpiar lista anterior
        while self.cart_layout.count() > 0:
            item = self.cart_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if self.cart.is_empty:
            lbl_empty = QLabel("Carrito vacío")
            lbl_empty.setObjectName("cartEmptyLabel")
            lbl_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.cart_layout.addWidget(lbl_empty)
            self.btn_print.setEnabled(False)
        else:
            self.btn_print.setEnabled(True)
            for idx, item in enumerate(self.cart.items):
                widget = CartItemWidget(idx, item)
                widget.increase_requested.connect(self._on_increase_qty)
                widget.decrease_requested.connect(self._on_decrease_qty)
                widget.remove_requested.connect(self._on_remove_item)
                self.cart_layout.addWidget(widget)

        # Actualizar total
        total_val = self.cart.total
        self.lbl_total_amount.setText(format_currency(total_val))

        # Mantener el scroll arriba para ver el último ítem agregado
        self.scroll_to_top()
