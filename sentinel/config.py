"""Runtime configuration (environment-overridable)."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    llm_base_url: str = os.getenv("SENTINEL_LLM_URL", "http://127.0.0.1:8080/v1")
    llm_model: str = os.getenv("SENTINEL_LLM_MODEL", "muse-glimmer-1.5-30b")
    reasoning_effort: str = os.getenv("SENTINEL_REASONING", "low")  # low|medium|high|xhigh
    request_timeout_s: float = float(os.getenv("SENTINEL_TIMEOUT", "1800"))
    temperature: float = float(os.getenv("SENTINEL_TEMPERATURE", "0.3"))

    # Governance thresholds used by the deterministic rules layer
    margin_floor_pct: float = float(os.getenv("SENTINEL_MARGIN_FLOOR", "18"))
    cpi_amber: float = 0.95
    cpi_red: float = 0.88
    spi_amber: float = 0.95
    spi_red: float = 0.85
    raid_stale_days: int = 14


settings = Settings()
