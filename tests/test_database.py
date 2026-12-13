from src.data.database import get_connection, init_db


def test_init_db_in_memory() -> None:
    conn = init_db(":memory:")
    cursor = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='products'"
    )
    assert cursor.fetchone() is not None

    cursor = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='sales'"
    )
    assert cursor.fetchone() is not None

    cursor = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='sale_items'"
    )
    assert cursor.fetchone() is not None

    cursor = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='sync_metadata'"
    )
    assert cursor.fetchone() is not None


def test_get_connection_pragmas() -> None:
    conn = get_connection(":memory:")
    journal_mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
    foreign_keys = conn.execute("PRAGMA foreign_keys;").fetchone()[0]

    assert journal_mode.lower() in ("memory", "wal")
    assert foreign_keys == 1
