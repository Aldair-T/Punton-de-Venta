from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

from config import BASE_DIR

logger = logging.getLogger(__name__)


@dataclass
class UpdateResult:
    ok: bool
    updated: bool
    message: str


@runtime_checkable
class AppUpdater(Protocol):
    """Protocolo base para el actualizador de la aplicación."""

    def update(self) -> UpdateResult:
        """Busca y aplica actualizaciones del sistema."""
        ...


class MockAppUpdater:
    """Actualizador simulado para desarrollo (APP_ENV=dev)."""

    def __init__(self, result: UpdateResult | None = None) -> None:
        self.last_action: str | None = None
        self._result = result or UpdateResult(
            ok=True,
            updated=True,
            message="Actualización descargada. Reiniciando POS (modo dev).",
        )

    def update(self) -> UpdateResult:
        self.last_action = "update"
        logger.info("[MockAppUpdater] Actualización simulada ejecutada.")
        return self._result


class LinuxAppUpdater:
    """Actualizador real para producción en Linux/Raspberry Pi (APP_ENV=prod)."""

    def __init__(self, project_dir: Path | None = None) -> None:
        self.project_dir = project_dir or BASE_DIR

    def update(self) -> UpdateResult:
        cmd = ["git", "pull", "--ff-only", "origin", "main"]
        logger.info("Buscando actualizaciones con: %s en %s", " ".join(cmd), self.project_dir)

        try:
            res = subprocess.run(
                cmd,
                cwd=self.project_dir,
                timeout=20,
                capture_output=True,
                text=True,
            )
        except subprocess.TimeoutExpired:
            logger.warning("Timeout al ejecutar git pull.")
            return UpdateResult(
                ok=False,
                updated=False,
                message=(
                    "Tiempo de espera agotado al buscar actualizaciones "
                    "(sin internet o conexión lenta)."
                ),
            )
        except (OSError, FileNotFoundError) as e:
            logger.error("Error al ejecutar git: %s", e)
            return UpdateResult(
                ok=False,
                updated=False,
                message=f"No se pudo ejecutar git para actualizar: {e}",
            )

        if res.returncode != 0:
            err_msg = (res.stderr or res.stdout or "").strip()
            logger.warning("git pull falló con código %s: %s", res.returncode, err_msg)
            return UpdateResult(
                ok=False,
                updated=False,
                message="Error al actualizar el sistema. Verificá la conexión a internet.",
            )

        output = (res.stdout or "") + (res.stderr or "")
        if "already up to date" in output.lower():
            logger.info("El sistema ya está actualizado.")
            return UpdateResult(
                ok=True,
                updated=False,
                message="El sistema ya está actualizado.",
            )

        # Descargó cambios
        logger.info("Actualización descargada. Reiniciando servicio pos-almacen.service...")
        try:
            subprocess.Popen(["systemctl", "--user", "restart", "pos-almacen.service"])
        except Exception as e:
            logger.error("Error al reiniciar el servicio systemctl: %s", e)

        return UpdateResult(
            ok=True,
            updated=True,
            message="Actualización descargada. Reiniciando POS...",
        )
