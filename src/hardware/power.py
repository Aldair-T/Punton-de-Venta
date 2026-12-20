import logging
import subprocess
from typing import Protocol, runtime_checkable

logger = logging.getLogger(__name__)


@runtime_checkable
class PowerController(Protocol):
    """Protocolo base para el control de energía del equipo."""

    def shutdown(self) -> None:
        """Apaga el equipo."""
        ...

    def reboot(self) -> None:
        """Reinicia el equipo."""
        ...


class MockPowerController:
    """Controlador simulado para desarrollo (APP_ENV=dev)."""

    def __init__(self) -> None:
        self.last_action: str | None = None

    def shutdown(self) -> None:
        self.last_action = "shutdown"
        msg = (
            "[MockPowerController] Solicitud de apagado recibida "
            "(no se apaga la PC en modo dev)."
        )
        print(msg)
        logger.info(msg)

    def reboot(self) -> None:
        self.last_action = "reboot"
        msg = (
            "[MockPowerController] Solicitud de reinicio recibida "
            "(no se reinicia la PC en modo dev)."
        )
        print(msg)
        logger.info(msg)


class LinuxPowerController:
    """Controlador real para producción en Linux/Raspberry Pi (APP_ENV=prod)."""

    def shutdown(self) -> None:
        commands = [
            ["sudo", "-n", "/usr/sbin/poweroff"],
            ["systemctl", "poweroff"],
        ]
        self._execute_with_fallback(commands, action_name="apagado")

    def reboot(self) -> None:
        commands = [
            ["sudo", "-n", "/usr/sbin/reboot"],
            ["systemctl", "reboot"],
        ]
        self._execute_with_fallback(commands, action_name="reinicio")

    def _execute_with_fallback(
        self, commands: list[list[str]], action_name: str
    ) -> None:
        for cmd in commands:
            try:
                logger.info("Ejecutando comando de %s: %s", action_name, " ".join(cmd))
                subprocess.Popen(cmd)
                return
            except (OSError, FileNotFoundError) as e:
                logger.warning(
                    "Fallo al ejecutar %s con comando %s: %s", action_name, cmd, e
                )
                continue

        logger.error("No se pudo ejecutar ninguna alternativa para %s", action_name)
