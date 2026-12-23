from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def round_money(value: Decimal | float | int | str) -> Decimal:
    """Convierte y redondea un valor monetario a 2 decimales con ROUND_HALF_UP."""
    if isinstance(value, Decimal):
        dec = value
    else:
        dec = Decimal(str(value))
    return dec.quantize(CENT, rounding=ROUND_HALF_UP)


def format_currency(value: Decimal | float | int | str, force_decimals: bool = True) -> str:
    """Formatea un valor a representación monetaria argentina ($ X.XXX,XX).

    - force_decimals=True: muestra siempre 2 decimales ($ 1.250,50 / $ 0,00).
    - force_decimals=False: omite decimales si es entero ($ 1.250).
    """
    if isinstance(value, Decimal):
        dec = round_money(value)
    else:
        dec = round_money(Decimal(str(value)))

    is_neg = dec < 0
    abs_dec = abs(dec)
    int_part = int(abs_dec)
    cents = int(round((abs_dec - int_part) * 100))
    if cents >= 100:
        int_part += 1
        cents = 0

    formatted_int = f"{int_part:,}".replace(",", ".")
    prefix = "-$ " if is_neg else "$ "

    if not force_decimals and cents == 0:
        return f"{prefix}{formatted_int}"
    return f"{prefix}{formatted_int},{cents:02d}"


@dataclass
class Product:
    barcode: str
    name: str
    price: Decimal
    category: str = "almacen"
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def __post_init__(self) -> None:
        self.barcode = str(self.barcode).strip()
        self.name = str(self.name).strip()
        self.price = round_money(self.price)
        self.category = str(self.category).strip().lower()


@dataclass
class PendingProductUpload:
    """Producto cargado localmente que todavía debe subirse a Supabase."""

    barcode: str
    name: str
    price: Decimal
    category: str = "almacen"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def __post_init__(self) -> None:
        self.barcode = str(self.barcode).strip()
        self.name = str(self.name).strip()
        self.price = round_money(self.price)
        self.category = str(self.category).strip().lower()


@dataclass
class CartItem:
    name: str
    unit_price: Decimal
    quantity: Decimal = Decimal("1")
    barcode: str | None = None
    category: str = "almacen"
    subtotal: Decimal | None = None

    def __post_init__(self) -> None:
        if self.barcode is not None:
            cleaned = str(self.barcode).strip()
            self.barcode = cleaned if cleaned else None
        self.name = str(self.name).strip()
        self.unit_price = round_money(self.unit_price)
        self.quantity = Decimal(str(self.quantity))
        self.category = str(self.category).strip().lower()
        if self.subtotal is None:
            self.subtotal = round_money(self.quantity * self.unit_price)
        else:
            self.subtotal = round_money(self.subtotal)

    def update_quantity(self, new_quantity: Decimal | float | int | str) -> None:
        """Actualiza la cantidad y recalcula el subtotal."""
        self.quantity = Decimal(str(new_quantity))
        self.subtotal = round_money(self.quantity * self.unit_price)


@dataclass
class Sale:
    items: list[CartItem] = field(default_factory=list)
    id: int | None = None
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    total: Decimal | None = None
    synced: bool = False

    def __post_init__(self) -> None:
        if self.total is None:
            self.total = self.calculate_total()
        else:
            self.total = round_money(self.total)

    def calculate_total(self) -> Decimal:
        """Calcula el total sumando los subtotales de cada ítem."""
        subtotals = (item.subtotal for item in self.items if item.subtotal is not None)
        return sum(subtotals, Decimal("0.00")).quantize(CENT, rounding=ROUND_HALF_UP)
