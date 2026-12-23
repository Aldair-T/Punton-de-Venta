from __future__ import annotations

import sqlite3
from decimal import Decimal

from src.data.database import get_connection
from src.domain.models import (
    CartItem,
    PendingProductUpload,
    Product,
    Sale,
    round_money,
)


class ProductRepository:
    def __init__(self, conn: sqlite3.Connection | None = None) -> None:
        self.conn = conn if conn is not None else get_connection()

    def get_by_barcode(self, barcode: str) -> Product | None:
        """Busca un producto por su código de barras exacto."""
        cursor = self.conn.execute(
            """
            SELECT barcode, name, price, category, updated_at
            FROM products
            WHERE barcode = ?
            """,
            (barcode.strip(),),
        )
        row = cursor.fetchone()
        if not row:
            return None
        return Product(
            barcode=row["barcode"],
            name=row["name"],
            price=round_money(row["price"]),
            category=row["category"],
            updated_at=row["updated_at"],
        )

    def search_by_name(self, query: str, limit: int = 50) -> list[Product]:
        """Busca productos por coincidencia parcial en el nombre (case-insensitive)."""
        pattern = f"%{query.strip()}%"
        cursor = self.conn.execute(
            """
            SELECT barcode, name, price, category, updated_at
            FROM products
            WHERE name LIKE ?
            ORDER BY name ASC
            LIMIT ?
            """,
            (pattern, limit),
        )
        return [
            Product(
                barcode=row["barcode"],
                name=row["name"],
                price=round_money(row["price"]),
                category=row["category"],
                updated_at=row["updated_at"],
            )
            for row in cursor.fetchall()
        ]

    def list_all(self, limit: int = 1000) -> list[Product]:
        """Lista todos los productos ordenados por nombre."""
        cursor = self.conn.execute(
            """
            SELECT barcode, name, price, category, updated_at
            FROM products
            ORDER BY name ASC
            LIMIT ?
            """,
            (limit,),
        )
        return [
            Product(
                barcode=row["barcode"],
                name=row["name"],
                price=round_money(row["price"]),
                category=row["category"],
                updated_at=row["updated_at"],
            )
            for row in cursor.fetchall()
        ]

    def upsert(self, product: Product) -> None:
        """Inserta o actualiza un producto por su código de barras."""
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO products (barcode, name, price, category, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(barcode) DO UPDATE SET
                    name = excluded.name,
                    price = excluded.price,
                    category = excluded.category,
                    updated_at = excluded.updated_at
                """,
                (
                    product.barcode,
                    product.name,
                    float(product.price),
                    product.category,
                    product.updated_at,
                ),
            )

    def upsert_many(self, products: list[Product]) -> int:
        """Inserta o actualiza una lista de productos en una única transacción."""
        if not products:
            return 0
        data = [
            (
                p.barcode,
                p.name,
                float(p.price),
                p.category,
                p.updated_at,
            )
            for p in products
        ]
        with self.conn:
            self.conn.executemany(
                """
                INSERT INTO products (barcode, name, price, category, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(barcode) DO UPDATE SET
                    name = excluded.name,
                    price = excluded.price,
                    category = excluded.category,
                    updated_at = excluded.updated_at
                """,
                data,
            )
        return len(data)

    def count(self) -> int:
        """Devuelve el total de productos registrados."""
        cursor = self.conn.execute("SELECT COUNT(*) FROM products")
        return int(cursor.fetchone()[0])

    def get_sync_metadata(self, key: str) -> str | None:
        """Obtiene un valor de la tabla sync_metadata según su clave."""
        cursor = self.conn.execute(
            "SELECT value FROM sync_metadata WHERE key = ?",
            (key,),
        )
        row = cursor.fetchone()
        return str(row["value"]) if row else None

    def set_sync_metadata(self, key: str, value: str) -> None:
        """Establece o actualiza un valor en la tabla sync_metadata."""
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO sync_metadata (key, value)
                VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, str(value)),
            )

    def upsert_products_atomic(
        self,
        products: list[Product],
        last_sync_at: str | None = None,
    ) -> int:
        """Inserta o actualiza una lista de productos en una única transacción SQLite atómica.

        Si ocurre algún error en cualquier inserción, toda la transacción se revierte
        sin dejar la base de datos a medias.
        Opcionalmente actualiza la metadata 'last_sync_at' dentro de la misma transacción.
        """
        if not products and not last_sync_at:
            return 0

        data = [
            (
                p.barcode,
                p.name,
                float(p.price),
                p.category,
                p.updated_at,
            )
            for p in products
        ]

        with self.conn:
            if data:
                self.conn.executemany(
                    """
                    INSERT INTO products (barcode, name, price, category, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(barcode) DO UPDATE SET
                        name = excluded.name,
                        price = excluded.price,
                        category = excluded.category,
                        updated_at = excluded.updated_at
                    """,
                    data,
                )
            if last_sync_at is not None:
                self.conn.execute(
                    """
                    INSERT INTO sync_metadata (key, value)
                    VALUES (?, ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value
                    """,
                    ("last_sync_at", str(last_sync_at)),
                )

        return len(data)

    def delete_by_barcode(self, barcode: str) -> bool:
        """Elimina un producto por su código de barras. Retorna True si existía."""
        with self.conn:
            cursor = self.conn.execute(
                "DELETE FROM products WHERE barcode = ?",
                (barcode.strip(),),
            )
            return cursor.rowcount > 0

    def save_product_and_enqueue(self, product: Product) -> None:
        """Guarda el producto localmente y lo encola para subirlo a Supabase.

        Ambas operaciones se ejecutan en una única transacción SQLite para que el
        producto esté disponible al instante en el Verificador y nunca se pierda
        la intención de subirlo al servidor.
        """
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO products (barcode, name, price, category, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(barcode) DO UPDATE SET
                    name = excluded.name,
                    price = excluded.price,
                    category = excluded.category,
                    updated_at = excluded.updated_at
                """,
                (
                    product.barcode,
                    product.name,
                    float(product.price),
                    product.category,
                    product.updated_at,
                ),
            )
            self.conn.execute(
                """
                INSERT INTO pending_product_uploads (
                    barcode, name, price, category, created_at
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(barcode) DO UPDATE SET
                    name = excluded.name,
                    price = excluded.price,
                    category = excluded.category,
                    created_at = excluded.created_at
                """,
                (
                    product.barcode,
                    product.name,
                    float(product.price),
                    product.category,
                    product.updated_at,
                ),
            )

    def get_pending_uploads(self, limit: int = 100) -> list[PendingProductUpload]:
        """Lista los productos encolados para subir, del más viejo al más nuevo."""
        cursor = self.conn.execute(
            """
            SELECT barcode, name, price, category, created_at
            FROM pending_product_uploads
            ORDER BY created_at ASC, barcode ASC
            LIMIT ?
            """,
            (limit,),
        )
        return [
            PendingProductUpload(
                barcode=row["barcode"],
                name=row["name"],
                price=round_money(row["price"]),
                category=row["category"],
                created_at=row["created_at"],
            )
            for row in cursor.fetchall()
        ]

    def delete_pending_upload(self, barcode: str) -> bool:
        """Quita un producto de la cola de subida. Retorna True si existía."""
        with self.conn:
            cursor = self.conn.execute(
                "DELETE FROM pending_product_uploads WHERE barcode = ?",
                (barcode.strip(),),
            )
            return cursor.rowcount > 0

    def count_pending_uploads(self) -> int:
        """Devuelve la cantidad de productos esperando subirse a Supabase."""
        cursor = self.conn.execute("SELECT COUNT(*) FROM pending_product_uploads")
        return int(cursor.fetchone()[0])


class SaleRepository:
    def __init__(self, conn: sqlite3.Connection | None = None) -> None:
        self.conn = conn if conn is not None else get_connection()

    def create(self, sale: Sale) -> Sale:
        """Persiste una venta con sus líneas de detalle de forma atómica."""
        total = sale.total if sale.total is not None else sale.calculate_total()
        with self.conn:
            cursor = self.conn.execute(
                """
                INSERT INTO sales (created_at, total, synced)
                VALUES (?, ?, ?)
                """,
                (sale.created_at, float(total), 1 if sale.synced else 0),
            )
            sale_id = cursor.lastrowid
            items_data = [
                (
                    sale_id,
                    item.barcode,
                    item.name,
                    item.category,
                    float(item.quantity),
                    float(item.unit_price),
                    float(
                        item.subtotal
                        if item.subtotal is not None
                        else item.unit_price * item.quantity
                    ),
                )
                for item in sale.items
            ]
            self.conn.executemany(
                """
                INSERT INTO sale_items (
                    sale_id, barcode, name, category, quantity, unit_price, subtotal
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                items_data,
            )
        sale.id = sale_id
        return sale

    def get_by_id(self, sale_id: int) -> Sale | None:
        """Obtiene una venta completa con sus líneas de detalle por ID."""
        cursor = self.conn.execute(
            """
            SELECT id, created_at, total, synced
            FROM sales
            WHERE id = ?
            """,
            (sale_id,),
        )
        row = cursor.fetchone()
        if not row:
            return None

        items_cursor = self.conn.execute(
            """
            SELECT barcode, name, category, quantity, unit_price, subtotal
            FROM sale_items
            WHERE sale_id = ?
            ORDER BY id ASC
            """,
            (sale_id,),
        )
        items = [
            CartItem(
                barcode=i_row["barcode"],
                name=i_row["name"],
                category=i_row["category"],
                quantity=Decimal(str(i_row["quantity"])),
                unit_price=round_money(i_row["unit_price"]),
                subtotal=round_money(i_row["subtotal"]),
            )
            for i_row in items_cursor.fetchall()
        ]

        return Sale(
            id=row["id"],
            created_at=row["created_at"],
            total=round_money(row["total"]),
            synced=bool(row["synced"]),
            items=items,
        )

    def list_recent(self, limit: int = 50) -> list[Sale]:
        """Retorna las ventas más recientes con sus líneas."""
        cursor = self.conn.execute(
            "SELECT id FROM sales ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        sales: list[Sale] = []
        for row in cursor.fetchall():
            sale = self.get_by_id(row["id"])
            if sale is not None:
                sales.append(sale)
        return sales

    def get_unsynced(self, limit: int = 100) -> list[Sale]:
        """Obtiene las ventas pendientes de sincronización (synced = 0)."""
        cursor = self.conn.execute(
            "SELECT id FROM sales WHERE synced = 0 ORDER BY id ASC LIMIT ?",
            (limit,),
        )
        sales: list[Sale] = []
        for row in cursor.fetchall():
            sale = self.get_by_id(row["id"])
            if sale is not None:
                sales.append(sale)
        return sales

    def mark_as_synced(self, sale_ids: list[int]) -> int:
        """Marca una lista de ventas como sincronizadas (synced = 1)."""
        if not sale_ids:
            return 0
        placeholders = ",".join("?" for _ in sale_ids)
        with self.conn:
            cursor = self.conn.execute(
                f"UPDATE sales SET synced = 1 WHERE id IN ({placeholders})",
                sale_ids,
            )
            return cursor.rowcount

    def count(self) -> int:
        """Devuelve el total de ventas registradas."""
        cursor = self.conn.execute("SELECT COUNT(*) FROM sales")
        return int(cursor.fetchone()[0])


def upsert_products_atomic(
    products: list[Product],
    conn: sqlite3.Connection | None = None,
    last_sync_at: str | None = None,
) -> int:
    """Inserta o actualiza una lista de productos en una sola transacción SQLite atómica."""
    repo = ProductRepository(conn)
    return repo.upsert_products_atomic(products, last_sync_at=last_sync_at)
