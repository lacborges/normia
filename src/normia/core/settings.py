"""What normia remembers between two sessions on this computer. Never part of a document."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Literal

from platformdirs import user_config_path
from pydantic import BaseModel, ConfigDict, Field, ValidationError

RECENT = 10


class Settings(BaseModel):
    model_config = ConfigDict(extra="ignore")

    recent: list[str] = Field(default_factory=list)  # newest first
    theme: Literal["system", "light", "dark"] = "system"
    geometry: str = ""  # base64, written by the window
    columns: list[int] = Field(default_factory=list)  # widths of the three parts of the window

    def add_recent(self, path: Path) -> None:
        name = str(path.resolve())
        self.recent = [name, *(other for other in self.recent if other != name)][:RECENT]


def settings_path() -> Path:
    folder = os.environ.get("NORMIA_CONFIG_DIR")
    return (
        Path(folder) if folder else user_config_path("normia", appauthor=False)
    ) / "settings.json"


def load_settings() -> Settings:
    """Damaged or missing settings are not worth an error message."""
    try:
        return Settings.model_validate_json(settings_path().read_text(encoding="utf-8"))
    except (OSError, ValidationError, UnicodeDecodeError):
        return Settings()


def save_settings(settings: Settings) -> None:
    path = settings_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(settings.model_dump(), indent=2), encoding="utf-8")
    except OSError:
        pass  # normia works without
