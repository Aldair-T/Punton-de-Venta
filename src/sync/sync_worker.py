from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, QThread, pyqtSignal

from src.data.repositories import ProductRepository
from src.sync.client import CatalogSyncClient, SupabaseRestClient

if TYPE_CHECKING:
    from pathlib import Path

logger = logging.getLogger(__name__)


class SyncWorker(QThread):
    """Hilo de fondo para sincronización periódica offline-first contra Supabase.

    Ejecuta las llamadas de red (HTTP) y SQLite totalmente en el hilo secundario
    usando threading.Event para la espera periódica, garantizando que el hilo principal
    de la UI nunca se congele.
    """

    status_changed = pyqtSignal(bool)
    catalog_updated = pyqtSignal(int)

    def __init__(
        self,
        client: CatalogSyncClient | None = None,
        product_repo: ProductRepository | None = None,
        db_path: Path | str | None = None,
        interval_seconds: int = 300,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.client = client
        self.product_repo = product_repo or ProductRepository()
        self.db_path = db_path
        self.interval_seconds = max(1, interval_seconds)
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()

    @property
    def is_stopped(self) -> bool:
        return self._stop_event.is_set()

    def run(self) -> None:
        """Ciclo de ejecución en hilo secundario."""
        if self._stop_event.is_set():
            return

        # Corrida inicial al arrancar el hilo
        self.sync_once()

        # Bucle de espera no bloqueante usando threading.Event.
        # request_sync() despierta el hilo para forzar un ciclo inmediato.
        while not self._stop_event.is_set() and not self.isInterruptionRequested():
            self._wake_event.wait(timeout=self.interval_seconds)
            self._wake_event.clear()
            if self._stop_event.is_set() or self.isInterruptionRequested():
                break
            self.sync_once()

    def request_sync(self) -> None:
        """Solicita un ciclo de sincronización inmediato sin bloquear al llamador."""
        self._wake_event.set()

    def sync_once(self) -> int:
        """Ejecuta una iteración de sincronización.

        Retorna la cantidad de productos insertados o actualizados.
        Ante errores de red, timeouts o falta de credenciales, emite status_changed(False)
        sin alterar la base de datos local.
        """
        if self._stop_event.is_set() or self.isInterruptionRequested():
            return 0

        if self.client is None:
            self.status_changed.emit(False)
            return 0

        if isinstance(self.client, SupabaseRestClient) and (
            not self.client.url or not self.client.key
        ):
            self.status_changed.emit(False)
            return 0

        self._upload_pending_products()

        try:
            since = self.product_repo.get_sync_metadata("last_sync_at")
            products = self.client.fetch_products(since=since)

            if self._stop_event.is_set() or self.isInterruptionRequested():
                return 0

            new_last_sync: str | None = None
            if products:
                new_last_sync = max(p.updated_at for p in products)

            count = self.product_repo.upsert_products_atomic(
                products, last_sync_at=new_last_sync
            )

            self.status_changed.emit(True)
            self.catalog_updated.emit(count)
            return count

        except Exception as exc:
            logger.warning("Fallo en sincronización periódica: %s", exc)
            self.status_changed.emit(False)
            return 0

    def _upload_pending_products(self) -> int:
        """Intenta subir la cola local de productos nuevos.

        Si un ítem falla (red caída, timeout, error HTTP) se corta el lote y se
        conserva en `pending_product_uploads` para el próximo ciclo.
        """
        if self.client is None or not getattr(
            self.client, "supports_pending_uploads", False
        ):
            return 0

        uploaded = 0
        for upload in self.product_repo.get_pending_uploads():
            if self._stop_event.is_set() or self.isInterruptionRequested():
                break
            try:
                sent = self.client.upload_pending_product(upload)
            except Exception as exc:
                logger.warning(
                    "Fallo al subir producto pendiente %s: %s",
                    upload.barcode,
                    exc,
                )
                break
            if not sent:
                break
            self.product_repo.delete_pending_upload(upload.barcode)
            uploaded += 1
        return uploaded

    def stop(self, timeout_ms: int = 1500) -> None:
        """Detiene el hilo secundario de forma limpia e instantánea."""
        self._stop_event.set()
        self._wake_event.set()
        self.requestInterruption()
        self.quit()
        if not self.wait(timeout_ms):
            self.terminate()
            self.wait(500)
