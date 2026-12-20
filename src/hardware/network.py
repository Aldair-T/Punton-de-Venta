from __future__ import annotations

import logging
import re
import subprocess
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class NetworkStatus:
    ssid: str | None
    ip_address: str | None
    connected: bool


@dataclass(frozen=True)
class WifiNetwork:
    ssid: str
    signal: int
    saved: bool
    active: bool


@runtime_checkable
class NetworkController(Protocol):
    """Protocolo base para el control de conexiones de red y Wi-Fi."""

    def get_status(self) -> NetworkStatus:
        """Devuelve el estado de conexión actual (SSID, IP local, conectado)."""
        ...

    def list_networks(self) -> list[WifiNetwork]:
        """Devuelve el listado de redes Wi-Fi visibles y guardadas."""
        ...

    def connect(self, ssid: str, password: str | None = None) -> tuple[bool, str]:
        """Conecta a la red indicada. Retorna (éxito, mensaje descriptivo)."""
        ...


class MockNetworkController:
    """Controlador simulado para desarrollo (APP_ENV=dev)."""

    def __init__(
        self,
        current_ssid: str | None = "Almacen_WiFi",
        current_ip: str | None = "192.168.1.44",
        connected: bool = True,
    ) -> None:
        self._current_ssid = current_ssid
        self._current_ip = current_ip
        self._connected = connected
        self._networks: list[WifiNetwork] = [
            WifiNetwork(ssid="Almacen_WiFi", signal=90, saved=True, active=True),
            WifiNetwork(ssid="Red_Vecino_Fibertel", signal=65, saved=False, active=False),
            WifiNetwork(ssid="POS_Backup_4G", signal=78, saved=True, active=False),
            WifiNetwork(ssid="Telecom_Personal_5G", signal=42, saved=False, active=False),
        ]

    def get_status(self) -> NetworkStatus:
        return NetworkStatus(
            ssid=self._current_ssid,
            ip_address=self._current_ip,
            connected=self._connected,
        )

    def list_networks(self) -> list[WifiNetwork]:
        # Refresca la marca 'active' acorde a _current_ssid
        refreshed = []
        for net in self._networks:
            is_active = self._connected and (net.ssid == self._current_ssid)
            refreshed.append(
                WifiNetwork(
                    ssid=net.ssid,
                    signal=net.signal,
                    saved=net.saved,
                    active=is_active,
                )
            )
        return refreshed

    def connect(self, ssid: str, password: str | None = None) -> tuple[bool, str]:
        # Simulación: si se pasa password incorrecto de prueba
        if password == "error":
            return False, "Contraseña incorrecta (simulada)."

        # Buscar si ya existe o agregarla
        existing_idx = next(
            (i for i, n in enumerate(self._networks) if n.ssid == ssid), None
        )
        if existing_idx is not None:
            old = self._networks[existing_idx]
            self._networks[existing_idx] = WifiNetwork(
                ssid=old.ssid, signal=old.signal, saved=True, active=True
            )
        else:
            self._networks.append(
                WifiNetwork(ssid=ssid, signal=80, saved=True, active=True)
            )

        self._current_ssid = ssid
        self._connected = True
        self._current_ip = "192.168.1.44"
        return True, f"Conectado exitosamente a {ssid}."


class LinuxNetworkController:
    """Controlador real para Linux/Raspberry Pi (APP_ENV=prod) usando nmcli."""

    def __init__(self, timeout_seconds: float = 6.0) -> None:
        self.timeout = timeout_seconds

    def _run_nmcli(self, args: list[str]) -> str | None:
        """Intenta ejecutar nmcli con sudo -n primero y fallback a nmcli directo."""
        commands = [
            ["sudo", "-n", "/usr/bin/nmcli"] + args,
            ["nmcli"] + args,
        ]
        for cmd in commands:
            try:
                res = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=self.timeout,
                )
                if res.returncode == 0:
                    return res.stdout
                logger.warning(
                    "nmcli terminó con código %d: %s", res.returncode, res.stderr
                )
            except (subprocess.TimeoutExpired, OSError) as e:
                logger.warning("Fallo al ejecutar %s: %s", cmd, e)
                continue
        return None

    def get_status(self) -> NetworkStatus:
        try:
            # 1. Obtener conexión activa en Wi-Fi o general
            out = self._run_nmcli(["-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device"])
            active_ssid: str | None = None
            is_connected = False
            if out:
                for line in out.strip().splitlines():
                    parts = line.split(":")
                    if len(parts) >= 4:
                        dev_type, state, conn = parts[1], parts[2], parts[3]
                        if state == "connected" and conn and conn != "--":
                            is_connected = True
                            if dev_type == "wifi" or active_ssid is None:
                                active_ssid = conn

            # 2. Obtener IP local (primera IP v4 encontrada en interfaz activa)
            ip_out = self._run_nmcli(["-t", "-f", "IP4.ADDRESS", "device", "show"])
            ip_address: str | None = None
            if ip_out:
                for line in ip_out.strip().splitlines():
                    match = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", line)
                    if match:
                        found_ip = match.group(1)
                        if not found_ip.startswith("127."):
                            ip_address = found_ip
                            break

            return NetworkStatus(
                ssid=active_ssid,
                ip_address=ip_address,
                connected=is_connected,
            )
        except Exception as e:
            logger.error("Error inesperado en get_status: %s", e)
            return NetworkStatus(ssid=None, ip_address=None, connected=False)

    def list_networks(self) -> list[WifiNetwork]:
        try:
            # Redes guardadas (conexiones tipo 802-11-wireless)
            saved_ssids: set[str] = set()
            conn_out = self._run_nmcli(["-t", "-f", "NAME,TYPE", "connection", "show"])
            if conn_out:
                for line in conn_out.strip().splitlines():
                    parts = line.split(":")
                    if len(parts) >= 2 and (
                        "wireless" in parts[1] or "wifi" in parts[1]
                    ):
                        saved_ssids.add(parts[0])

            # Redes visibles en el aire
            wifi_out = self._run_nmcli(
                ["-t", "-f", "IN-USE,SSID,SIGNAL", "device", "wifi", "list"]
            )
            networks_by_ssid: dict[str, WifiNetwork] = {}
            if wifi_out:
                for line in wifi_out.strip().splitlines():
                    parts = line.split(":")
                    if len(parts) >= 3:
                        in_use = parts[0].strip() == "*"
                        ssid = parts[1].strip()
                        if not ssid or ssid == "--":
                            continue
                        try:
                            signal = int(parts[2].strip())
                        except ValueError:
                            signal = 0

                        is_saved = ssid in saved_ssids
                        # Guardamos la de mejor señal si aparece repetida (ej. 2.4 vs 5 GHz)
                        if ssid not in networks_by_ssid or (
                            signal > networks_by_ssid[ssid].signal
                        ):
                            networks_by_ssid[ssid] = WifiNetwork(
                                ssid=ssid,
                                signal=signal,
                                saved=is_saved,
                                active=in_use,
                            )

            # Agregar redes guardadas que quizás no se captaron en el escaneo
            for s_ssid in saved_ssids:
                if s_ssid not in networks_by_ssid:
                    networks_by_ssid[s_ssid] = WifiNetwork(
                        ssid=s_ssid, signal=0, saved=True, active=False
                    )

            # Ordenar: activa primero, luego por señal descendente
            return sorted(
                networks_by_ssid.values(),
                key=lambda n: (1 if n.active else 0, n.signal),
                reverse=True,
            )
        except Exception as e:
            logger.error("Error inesperado en list_networks: %s", e)
            return []

    def connect(self, ssid: str, password: str | None = None) -> tuple[bool, str]:
        try:
            # 1. Si no hay password, intentar conectar con conexión guardada
            if password:
                cmd_args = ["device", "wifi", "connect", ssid, "password", password]
            else:
                # Probar 'nmcli connection up <ssid>' primero si está guardada
                up_res = self._run_nmcli(["connection", "up", ssid])
                if up_res is not None:
                    return True, f"Conectado a {ssid}."
                cmd_args = ["device", "wifi", "connect", ssid]

            out = self._run_nmcli(cmd_args)
            if out is not None:
                return True, f"Conectado exitosamente a {ssid}."
            return False, f"No se pudo conectar a {ssid}. Verifique la señal o contraseña."
        except Exception as e:
            logger.error("Error inesperado al conectar a %s: %s", ssid, e)
            return False, f"Error al conectar: {e}"
