from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(override=False)


class Settings:
    service_name: str = "blackswan-api"
    api_prefix: str = "/api/v1"
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./blackswan_local.db")
    data_dir: Path = Path(os.getenv("BLACKSWAN_DATA_DIR", "../data")).resolve()
    simulation_workers: int = max(1, int(os.getenv("SIMULATION_WORKERS", "2")))
    max_upload_bytes: int = 100 * 1024 * 1024


settings = Settings()
