from __future__ import annotations

import json
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from decimal import Decimal

from src.domain.models import Product, round_money


class CatalogSyncClient(ABC):
    """Interfaz base para clientes de sincronización de catálogo."""

    @abstractmethod
    def fetch_products(self, since: str | None = None) -> list[Product]:
        """Obtiene productos desde el servicio remoto.

        Si `since` es provisto (ISO 8601 string), retorna sólo los productos modificados
        con updated_at posterior a `since`.
        """
        pass


class SupabaseRestClient(CatalogSyncClient):
    """Cliente REST para Supabase usando urllib.request sin dependencias externas."""

    def __init__(
        self,
        url: str,
        key: str,
        timeout: float = 5.0,
    ) -> None:
        self.url = url.rstrip("/")
        self.key = key
        self.timeout = timeout

    def fetch_products(self, since: str | None = None) -> list[Product]:
        if not self.url or not self.key:
            raise ValueError("Faltan credenciales de Supabase (URL o KEY vacías)")

        endpoint = f"{self.url}/rest/v1/products"
        params: dict[str, str] = {
            "select": "barcode,name,price,category,updated_at",
        }
        if since:
            params["updated_at"] = f"gt.{since}"

        query_string = urllib.parse.urlencode(params)
        full_url = f"{endpoint}?{query_string}"

        headers = {
            "apikey": self.key,
            "Authorization": f"Bearer {self.key}",
            "Accept": "application/json",
        }

        req = urllib.request.Request(full_url, headers=headers, method="GET")

        with urllib.request.urlopen(req, timeout=self.timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))

        if not isinstance(payload, list):
            raise ValueError(f"Respuesta inesperada de Supabase: {payload}")

        products: list[Product] = []
        for item in payload:
            products.append(
                Product(
                    barcode=str(item["barcode"]),
                    name=str(item["name"]),
                    price=round_money(Decimal(str(item["price"]))),
                    category=str(item.get("category", "almacen")),
                    updated_at=str(item["updated_at"]),
                )
            )

        return products
