import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

def _load_dotenv(env_path: Path) -> None:
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


_load_dotenv(BASE_DIR / ".env")


def parse_hex_or_int(val: str | int | None) -> int | None:
    if val is None:
        return None
    if isinstance(val, int):
        return val
    s = str(val).strip()
    if not s:
        return None
    try:
        return int(s, 0)
    except ValueError:
        try:
            return int(s, 16)
        except ValueError:
            return None


def parse_bool(val: str | None, default: bool = True) -> bool:
    if val is None:
        return default
    s = str(val).strip().lower()
    if s in ("true", "1", "yes", "y", "t", "on"):
        return True
    if s in ("false", "0", "no", "n", "f", "off"):
        return False
    return default


@dataclass(frozen=True)
class Settings:
    env: str = field(
        default_factory=lambda: os.getenv("APP_ENV", os.getenv("POS_ENV", "dev"))
    )
    window_width: int = field(
        default_factory=lambda: int(os.getenv("POS_WIDTH", "1280"))
    )
    window_height: int = field(
        default_factory=lambda: int(os.getenv("POS_HEIGHT", "720"))
    )
    db_path: Path = field(
        default_factory=lambda: Path(os.getenv("POS_DB_PATH", str(BASE_DIR / "pos.db")))
    )
    printer_mode: str = field(
        default_factory=lambda: os.getenv("POS_PRINTER_MODE", "mock")
    )
    printer_vendor_id: int | None = field(
        default_factory=lambda: parse_hex_or_int(
            os.getenv("PRINTER_VENDOR_ID", os.getenv("POS_PRINTER_VENDOR_ID", ""))
        )
    )
    printer_product_id: int | None = field(
        default_factory=lambda: parse_hex_or_int(
            os.getenv("PRINTER_PRODUCT_ID", os.getenv("POS_PRINTER_PRODUCT_ID", ""))
        )
    )
    printer_codepage: str = field(
        default_factory=lambda: os.getenv(
            "PRINTER_CODEPAGE", os.getenv("POS_PRINTER_CODEPAGE", "CP858")
        )
    )
    hide_cursor_in_prod: bool = field(
        default_factory=lambda: parse_bool(
            os.getenv("HIDE_CURSOR_IN_PROD", os.getenv("POS_HIDE_CURSOR", None)),
            default=True,
        )
    )
    ticket_width: int = 32  # Rollo 58 mm
    supabase_url: str = field(
        default_factory=lambda: os.getenv(
            "SUPABASE_URL", os.getenv("POS_SYNC_API_URL", "")
        )
    )
    supabase_key: str = field(
        default_factory=lambda: os.getenv("SUPABASE_KEY", "")
    )
    supabase_anon_key: str = field(
        default_factory=lambda: os.getenv(
            "SUPABASE_ANON_KEY", os.getenv("SUPABASE_KEY", "")
        )
    )
    pos_write_token: str = field(
        default_factory=lambda: os.getenv("POS_WRITE_TOKEN", "")
    )
    sync_interval_seconds: int = field(
        default_factory=lambda: int(
            os.getenv("SYNC_INTERVAL_SECONDS", os.getenv("POS_SYNC_INTERVAL_SEC", "300"))
        )
    )
    sync_timeout_seconds: float = field(
        default_factory=lambda: float(os.getenv("SYNC_TIMEOUT_SECONDS", "5"))
    )

    @property
    def is_prod(self) -> bool:
        return self.env == "prod"

    @property
    def sync_api_url(self) -> str:
        return self.supabase_url

    @property
    def sync_interval_sec(self) -> int:
        return self.sync_interval_seconds


settings = Settings()
