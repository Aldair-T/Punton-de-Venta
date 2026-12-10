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
    sync_api_url: str = os.getenv("POS_SYNC_API_URL", "")
    sync_interval_sec: int = int(os.getenv("POS_SYNC_INTERVAL_SEC", "300"))

    @property
    def is_prod(self) -> bool:
        return self.env == "prod"


settings = Settings()