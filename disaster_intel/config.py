"""Central, OS-independent configuration.

Every path is a :class:`pathlib.Path` resolved from the repository root (or an
environment override), so the platform behaves identically on Linux, macOS
and Windows. The previous code base hard-coded Windows separators
(``r'database\\natural_disasters_bda.db'``) and silently failed elsewhere.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Public Google Drive file holding the silver-layer SQLite database
# (too large for git; see `python -m disaster_intel fetch-db`).
DEFAULT_DB_DRIVE_ID = "18m5ivJIkBem3Q1lSo8fNoHYutDohSiFJ"
DEFAULT_DB_SHA256 = "faa678bdf1d9696106350c2966ed766c088c863e348d8063e270e9694a425f54"


def _path_env(name: str, default: Path) -> Path:
    value = os.environ.get(name)
    return Path(value).expanduser().resolve() if value else default


def _bool_env(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    data_root: Path = field(default_factory=lambda: _path_env("DI_DATA_ROOT", REPO_ROOT / "BDA"))
    sqlite_path: Path | None = None
    gold_path: Path | None = None
    frontend_dist: Path = field(
        default_factory=lambda: _path_env("DI_FRONTEND_DIST", REPO_ROOT / "frontend" / "dist")
    )
    # Natural-language engine
    use_embeddings: bool = field(default_factory=lambda: _bool_env("DI_USE_EMBEDDINGS", False))
    llm_model: str = field(default_factory=lambda: os.environ.get("DI_LLM_MODEL", "claude-opus-5-5"))
    llm_enabled: bool = field(
        default_factory=lambda: _bool_env("DI_LLM_ENABLED", bool(os.environ.get("ANTHROPIC_API_KEY")))
    )
    query_timeout_s: float = field(default_factory=lambda: float(os.environ.get("DI_QUERY_TIMEOUT_S", "10")))
    max_result_rows: int = field(default_factory=lambda: int(os.environ.get("DI_MAX_ROWS", "5000")))
    cors_origins: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            o.strip()
            for o in os.environ.get("DI_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
            if o.strip()
        )
    )

    def __post_init__(self) -> None:
        if self.sqlite_path is None:
            object.__setattr__(
                self,
                "sqlite_path",
                _path_env("DI_SQLITE_PATH", self.data_root / "database" / "natural_disasters_bda.db"),
            )
        if self.gold_path is None:
            object.__setattr__(self, "gold_path", _path_env("DI_GOLD_PATH", self.data_root / "lakehouse" / "gold"))

    @property
    def events_path(self) -> Path:
        return self.gold_path / "disaster_events"

    @property
    def manifest_path(self) -> Path:
        return self.gold_path / "manifest.json"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
