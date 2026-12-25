"""Lectura del Wi-Fi de clientes y armado del payload estándar ``WIFI:``.

El POS está desacoplado del router: un proceso externo (por ejemplo un script
programado en la Raspberry Pi) rota la contraseña a las 09:00 y 17:00 y deja el
resultado en ``data/wifi_guest.json``. Este servicio solo lee ese archivo, por lo
que nunca necesita credenciales del router ni conexión de red.

El archivo real está ignorado por git (``data/wifi_guest.json``) para que las
contraseñas no se suban a GitHub. En desarrollo, si el archivo no existe o está
vacío, se devuelven datos de ejemplo seguros para poder probar la UI.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from config import BASE_DIR

DEMO_SSID = "Almacen_Clientes"
DEMO_PASSWORD = "demo-1234"

#: Caracteres que el formato ``WIFI:`` exige escapar con barra invertida.
_WIFI_SPECIAL_CHARS = frozenset('\\;,:"')


@dataclass(frozen=True)
class WifiGuestInfo:
    """Datos del Wi-Fi de clientes listos para mostrar y dibujar en el QR."""

    ssid: str
    password: str
    updated_at: str = ""
    is_demo: bool = False


def default_wifi_guest_path() -> Path:
    """Ruta por defecto del archivo de credenciales del Wi-Fi de clientes."""
    return BASE_DIR / "data" / "wifi_guest.json"


def _demo_info() -> WifiGuestInfo:
    return WifiGuestInfo(
        ssid=DEMO_SSID,
        password=DEMO_PASSWORD,
        updated_at="",
        is_demo=True,
    )


def load_wifi_guest_info(path: Path | str | None = None) -> WifiGuestInfo:
    """Lee ``data/wifi_guest.json``.

    Si el archivo no existe, está vacío, no es JSON válido o no trae ``ssid`` y
    ``password``, devuelve datos de ejemplo con ``is_demo=True`` para que la UI
    siga siendo probable en la PC de desarrollo.
    """
    target = Path(path) if path is not None else default_wifi_guest_path()

    try:
        raw = target.read_text(encoding="utf-8").strip()
    except OSError:
        return _demo_info()

    if not raw:
        return _demo_info()

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return _demo_info()

    if not isinstance(data, dict):
        return _demo_info()

    ssid = str(data.get("ssid") or "").strip()
    password = str(data.get("password") or "").strip()
    if not ssid or not password:
        return _demo_info()

    updated_at = str(data.get("updated_at") or "").strip()
    return WifiGuestInfo(
        ssid=ssid,
        password=password,
        updated_at=updated_at,
        is_demo=False,
    )


def escape_wifi_value(value: str) -> str:
    """Escapa ``\\ ; , : "`` según la especificación del payload ``WIFI:``."""
    escaped: list[str] = []
    for char in value:
        if char in _WIFI_SPECIAL_CHARS:
            escaped.append("\\")
        escaped.append(char)
    return "".join(escaped)


def build_wifi_qr_payload(ssid: str, password: str) -> str:
    """Arma ``WIFI:T:WPA;S:<ssid>;P:<password>;;`` escapando caracteres especiales."""
    return (
        f"WIFI:T:WPA;"
        f"S:{escape_wifi_value(ssid)};"
        f"P:{escape_wifi_value(password)};;"
    )
