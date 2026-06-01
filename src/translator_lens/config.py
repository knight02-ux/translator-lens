from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path


APP_DIR_NAME = "TranslatorLens"


@dataclass(frozen=True, slots=True)
class AppConfig:
    source_lang: str = "auto"
    target_lang: str = "en"
    always_on_top: bool = True
    overlay_opacity: float = 0.25
    history_limit: int = 50

    def validate(self) -> "AppConfig":
        if not self.source_lang.strip():
            raise ValueError("source_lang cannot be empty")
        if not self.target_lang.strip():
            raise ValueError("target_lang cannot be empty")
        if not 0.05 <= self.overlay_opacity <= 1.0:
            raise ValueError("overlay_opacity must be between 0.05 and 1.0")
        if self.history_limit < 0:
            raise ValueError("history_limit cannot be negative")
        return self


def default_data_dir() -> Path:
    root = os.environ.get("LOCALAPPDATA")
    if root:
        return Path(root) / APP_DIR_NAME
    return Path.home() / f".{APP_DIR_NAME.lower()}"


def load_config(path: Path | None = None) -> AppConfig:
    config_path = path or default_data_dir() / "config.json"
    if not config_path.exists():
        return AppConfig()
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    allowed = {field.name for field in AppConfig.__dataclass_fields__.values()}
    data = {key: value for key, value in raw.items() if key in allowed}
    return AppConfig(**data).validate()


def save_config(config: AppConfig, path: Path | None = None) -> Path:
    validated = config.validate()
    config_path = path or default_data_dir() / "config.json"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(asdict(validated), indent=2), encoding="utf-8")
    return config_path
