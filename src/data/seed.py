from __future__ import annotations

import json
from pathlib import Path

from src.data.database import init_db
from src.data.repositories import ProductRepository
from src.domain.models import Product

SEED_JSON_PATH = Path(__file__).resolve().parent / "seed_products.json"


def load_seed_products(
    repo: ProductRepository | None = None,
    json_path: Path | str | None = None,
) -> int:
    """Carga los productos desde seed_products.json en la base de datos."""
    file_path = Path(json_path) if json_path else SEED_JSON_PATH

    if not file_path.exists():
        raise FileNotFoundError(f"Archivo de semillas no encontrado: {file_path}")

    with open(file_path, encoding="utf-8") as f:
        data = json.load(f)

    products = [
        Product(
            barcode=item["barcode"],
            name=item["name"],
            price=item["price"],
            category=item.get("category", "almacen"),
        )
        for item in data
    ]

    if repo is None:
        conn = init_db()
        repo = ProductRepository(conn)

    return repo.upsert_many(products)


if __name__ == "__main__":
    conn = init_db()
    repository = ProductRepository(conn)
    total_loaded = load_seed_products(repository)
    print(f"Semilla cargada exitosamente: {total_loaded} productos.")
