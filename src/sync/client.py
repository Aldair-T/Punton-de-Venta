from __future__ import annotations

import json
import logging
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from decimal import Decimal
from urllib.error import HTTPError, URLError

from src.domain.models import PendingProductUpload, Product, round_money

logger = logging.getLogger(__name__)


class CatalogSyncClient(ABC):
    """Interfaz base para clientes de sincronización de catálogo."""

    supports_pending_uploads: bool = False

    @abstractmethod
    def fetch_products(self, since: str | None = None) -> list[Product]:
        """Obtiene productos desde el servicio remoto.

        Si `since` es provisto (ISO 8601 string), retorna sólo los productos modificados
        con updated_at posterior a `since`.
        """
        pass

    def upload_pending_product(self, upload: PendingProductUpload) -> bool:
        """Envía un producto encolado al servidor. Por defecto no está soportado."""
        return False


class SupabaseRestClient(CatalogSyncClient):
    """Cliente REST para Supabase usando urllib.request sin dependencias externas."""

    supports_pending_uploads = True

    def __init__(
        self,
        url: str,
        key: str,
        timeout: float = 5.0,
        pos_write_token: str = "",
        anon_key: str | None = None,
    ) -> None:
        self.url = url.rstrip("/")
        self.key = key
        self.timeout = timeout
        self.pos_write_token = pos_write_token
        self.anon_key = anon_key if anon_key is not None else key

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

    def upload_pending_product(self, upload: PendingProductUpload) -> bool:
        """Sube un producto cargado en el POS mediante la RPC `upsert_product_pos`.

        Retorna True sólo si Supabase respondió 2xx. Ante fallas de red, timeout o
        errores HTTP el ítem queda en la cola local para el próximo ciclo.
        """
        if not self.url or not self.anon_key or not self.pos_write_token:
            return False

        endpoint = f"{self.url}/rest/v1/rpc/upsert_product_pos"
        payload = {
            "p_token": self.pos_write_token,
            "p_barcode": upload.barcode,
            "p_name": upload.name,
            "p_price": float(upload.price),
            "p_category": upload.category,
        }
        headers = {
            "apikey": self.anon_key,
            "Authorization": f"Bearer {self.anon_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        request = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                status = getattr(response, "status", 200)
                return 200 <= int(status) < 300
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            logger.warning(
                "No se pudo subir el producto %s, queda en cola: %s",
                upload.barcode,
                exc,
            )
            return False
