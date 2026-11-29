"""Settings repository reading and writing config.json."""
from __future__ import annotations

import json
from pathlib import Path

from core.models import AppSettings


class SettingsRepository:
    def __init__(self, config_path: Path) -> None:
        self.config_path = Path(config_path)

    def load(self) -> AppSettings:
        if not self.config_path.exists():
            settings = AppSettings()
            self.save(settings)
            return settings
        try:
            data = json.loads(self.config_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return AppSettings.from_dict(data)
        except (OSError, json.JSONDecodeError):
            pass
        return AppSettings()

    def save(self, settings: AppSettings) -> None:
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(
            json.dumps(settings.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
