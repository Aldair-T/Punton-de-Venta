from __future__ import annotations

import textwrap
from datetime import datetime
from decimal import Decimal

from src.constants import STORE_NAME, STORE_SUBTITLE
from src.domain.models import Sale


def format_quantity(qty: Decimal | float | int) -> str:
    """Formatea la cantidad de un producto.

    Si es entero se muestra como entero ('2').
    Si es decimal se muestra con hasta 3 decimales sin ceros a la derecha ('0.75').
    """
    d = Decimal(str(qty))
    if d == d.to_integral_value():
        return str(int(d))
    return f"{d:.3f}".rstrip("0").rstrip(".")


def format_datetime_str(created_at: str) -> str:
    """Formatea la fecha/hora a 'DD/MM/YYYY HH:MM' si es ISO string válido."""
    try:
        dt = datetime.fromisoformat(created_at)
        return dt.strftime("%d/%m/%Y %H:%M")
    except (ValueError, TypeError):
        return str(created_at)[:16]


def format_ticket(sale: Sale, width: int = 32) -> str:
    """Formatea una venta en un ticket de texto plano adaptado a 58 mm (por defecto 32 columnas).

    Garantiza que ninguna línea supere los `width` caracteres manteniendo acentos y `ñ`.
    """
    lines: list[str] = []

    # Encabezado del comercio
    for name_line in textwrap.wrap(STORE_NAME, width=width):
        lines.append(name_line.center(width))

    if STORE_SUBTITLE:
        for sub_line in textwrap.wrap(STORE_SUBTITLE, width=width):
            lines.append(sub_line.center(width))

    lines.append("-" * width)

    # Fecha, hora y número de ticket
    date_str = format_datetime_str(sale.created_at)
    if sale.id is not None:
        info_line = f"Ticket #{sale.id} - {date_str}"
    else:
        info_line = f"Fecha: {date_str}"

    for info_sub in textwrap.wrap(info_line, width=width):
        lines.append(info_sub)

    lines.append("-" * width)

    # Lista de ítems
    if not sale.items:
        lines.append("Sin ítems".center(width))
    else:
        for item in sale.items:
            # Nombre del ítem (puede ocupar varias líneas de <= width chars)
            item_name_lines = textwrap.wrap(item.name, width=width)
            if not item_name_lines:
                item_name_lines = [""]
            lines.extend(item_name_lines)

            # Línea de detalle: cant x unit   subtotal
            qty_str = format_quantity(item.quantity)
            price_str = f"${item.unit_price:.2f}"
            subtotal_val = (
                item.subtotal
                if item.subtotal is not None
                else (item.quantity * item.unit_price)
            )
            subtotal_str = f"${subtotal_val:.2f}"

            left_part = f"  {qty_str} x {price_str}"
            spaces = width - len(left_part) - len(subtotal_str)

            if spaces >= 1:
                detail_line = left_part + (" " * spaces) + subtotal_str
                lines.append(detail_line)
            else:
                lines.append(left_part[:width])
                lines.append(subtotal_str.rjust(width))

    lines.append("-" * width)

    # Total de la venta
    total_val = sale.total if sale.total is not None else sale.calculate_total()
    total_str = f"${total_val:.2f}"
    label = "TOTAL:"
    spaces = width - len(label) - len(total_str)
    if spaces >= 0:
        lines.append(label + (" " * spaces) + total_str)
    else:
        lines.append(label)
        lines.append(total_str.rjust(width))

    lines.append("=" * width)

    return "\n".join(lines)
