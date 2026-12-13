import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Settings:
    env: str = os.getenv("POS_ENV", "dev")  # "dev" | "prod"
    window_width: int = int(os.getenv("POS_WIDTH", "1280"))
    window_height: int = int(os.getenv("POS_HEIGHT", "720"))
    db_path: Path = Path(os.getenv("POS_DB_PATH", str(BASE_DIR / "pos.db")))
    printer_mode: str = os.getenv("POS_PRINTER_MODE", "mock")  # "mock" | "escpos"
    ticket_width: int = 32  # Rollo 58 mm
    supabase_url: str = os.getenv("SUPABASE_URL", os.getenv("POS_SYNC_API_URL", ""))
    supabase_key: str = os.getenv("SUPABASE_KEY", "")
    sync_interval_seconds: int = int(
        os.getenv("SYNC_INTERVAL_SECONDS", os.getenv("POS_SYNC_INTERVAL_SEC", "300"))
    )
    sync_timeout_seconds: float = float(os.getenv("SYNC_TIMEOUT_SECONDS", "5"))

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