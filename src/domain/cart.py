from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from src.constants import QUICK_RUBROS
from src.domain.models import CENT, CartItem, Product, Sale, round_money

_CATEGORY_LABELS = {category: label for label, category in QUICK_RUBROS}


@dataclass
class Cart:
    items: list[CartItem] = field(default_factory=list)

    @property
    def total(self) -> Decimal:
        """Suma de los subtotales de todos los ítems del carrito."""
        subtotals = (item.subtotal for item in self.items if item.subtotal is not None)
        return sum(subtotals, Decimal("0.00")).quantize(CENT, rounding=ROUND_HALF_UP)

    @property
    def item_count(self) -> int:
        """Cantidad de líneas/ítems distintos en el carrito."""
        return len(self.items)

    @property
    def total_units(self) -> Decimal:
        """Suma total de cantidades (unidades / kilos) en el carrito."""
        return sum((item.quantity for item in self.items), Decimal("0"))

    @property
    def is_empty(self) -> bool:
        return len(self.items) == 0

    def add_product(
        self,
        product: Product,
        quantity: Decimal | float | int | str = Decimal("1"),
    ) -> CartItem:
        """Agrega un producto al carrito. Si ya existe con el mismo código de barras,

        acumula la cantidad.
        """
        qty = Decimal(str(quantity))
        if qty <= Decimal("0"):
            raise ValueError("La cantidad a agregar debe ser mayor a cero")

        # Buscar si ya existe un ítem con el mismo código de barras
        for index, item in enumerate(self.items):
            if item.barcode and item.barcode == product.barcode:
                item.update_quantity(item.quantity + qty)
                # Mover al principio para confirmar visualmente el re-escaneo
                self.move_to_top(index)
                return item

        new_item = CartItem(
            barcode=product.barcode,
            name=product.name,
            unit_price=product.price,
            quantity=qty,
            category=product.category,
        )
        # El último ítem agregado se muestra arriba de todo (índice 0)
        self.items.insert(0, new_item)
        return new_item

    def add_quick_item(
        self,
        category: str,
        amount: Decimal | float | int | str,
        name: str | None = None,
    ) -> CartItem:
        """Agrega un ítem de importe directo (balanzas Systel o rubro rápido).

        Siempre crea una nueva línea ya que cada pesada/importe es independiente.
        """
        unit_price = round_money(amount)
        if unit_price <= Decimal("0"):
            raise ValueError("El importe del rubro rápido debe ser mayor a cero")

        category_clean = category.strip().lower()
        default_label = _CATEGORY_LABELS.get(category_clean, category.capitalize())
        item_name = name.strip() if name else default_label

        new_item = CartItem(
            barcode=None,
            name=item_name,
            unit_price=unit_price,
            quantity=Decimal("1"),
            category=category_clean,
        )
        # El último ítem agregado se muestra arriba de todo (índice 0)
        self.items.insert(0, new_item)
        return new_item

    def move_to_top(self, index: int) -> None:
        """Mueve el ítem del índice indicado a la primera posición de la lista."""
        if index < 0 or index >= len(self.items):
            raise IndexError("Índice de ítem fuera de rango")
        if index != 0:
            self.items.insert(0, self.items.pop(index))

    def update_quantity(
        self,
        index: int,
        quantity: Decimal | float | int | str,
    ) -> None:
        """Actualiza la cantidad del ítem en el índice indicado.

        Si la cantidad es <= 0, elimina el ítem.
        """
        if index < 0 or index >= len(self.items):
            raise IndexError("Índice de ítem fuera de rango")

        qty = Decimal(str(quantity))
        if qty <= Decimal("0"):
            self.remove_item(index)
        else:
            self.items[index].update_quantity(qty)

    def remove_item(self, index: int) -> CartItem:
        """Elimina y retorna el ítem en la posición dada."""
        if index < 0 or index >= len(self.items):
            raise IndexError("Índice de ítem fuera de rango")
        return self.items.pop(index)

    def clear(self) -> None:
        """Vacía todos los ítems del carrito."""
        self.items.clear()

    def to_sale(self, created_at: str | None = None) -> Sale:
        """Convierte el estado actual del carrito en una instancia de Sale.

        Realiza una copia defensiva de los ítems para aislar la venta de cambios posteriores.
        """
        if self.is_empty:
            raise ValueError("No se puede generar una venta con el carrito vacío")

        copied_items = [
            CartItem(
                name=item.name,
                unit_price=item.unit_price,
                quantity=item.quantity,
                barcode=item.barcode,
                category=item.category,
                subtotal=item.subtotal,
            )
            for item in self.items
        ]

        kwargs: dict[str, object] = {
            "items": copied_items,
            "total": self.total,
        }
        if created_at is not None:
            kwargs["created_at"] = created_at

        return Sale(**kwargs)  # type: ignore[arg-type]
