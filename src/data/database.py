from __future__ import annotations

import sqlite3
from pathlib import Path

from config import settings

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Crea y configura una conexión SQLite con WAL, foreign keys y timeout."""
    target_path = str(db_path or settings.db_path)

    if target_path != ":memory:":
        Path(target_path).parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(target_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


def init_db(
    target: Path | str | sqlite3.Connection | None = None,
    schema_path: Path | str | None = None,
) -> sqlite3.Connection:
    """Inicializa las tablas e índices definidos en schema.sql.

    Acepta una ruta, None (usa config.settings.db_path) o una conexión existente.
    """
    if isinstance(target, sqlite3.Connection):
        conn = target
    else:
        conn = get_connection(target)

    sql_file = Path(schema_path) if schema_path else SCHEMA_PATH
    with open(sql_file, encoding="utf-8") as f:
        sql = f.read()

    conn.executescript(sql)
    conn.commit()
    return conn


def upsert_products_atomic(
    products: list,
    conn: sqlite3.Connection | None = None,
    last_sync_at: str | None = None,
) -> int:
    """Inserta o actualiza una lista de productos en una sola transacción SQLite atómica."""
    from src.data.repositories import ProductRepository

    repo = ProductRepository(conn)
    return repo.upsert_products_atomic(products, last_sync_at=last_sync_at)
