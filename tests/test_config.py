import json

import pytest

from translator_lens.config import AppConfig, load_config, save_config


def test_load_config_returns_defaults_when_file_missing(tmp_path) -> None:
    assert load_config(tmp_path / "missing.json") == AppConfig()


def test_save_and_load_config_round_trip(tmp_path) -> None:
    path = tmp_path / "config.json"
    config = AppConfig(source_lang="es", target_lang="en", always_on_top=False, overlay_opacity=0.5)

    save_config(config, path)

    assert json.loads(path.read_text(encoding="utf-8"))["source_lang"] == "es"
    assert load_config(path) == config


def test_config_validates_opacity() -> None:
    with pytest.raises(ValueError, match="overlay_opacity"):
        AppConfig(overlay_opacity=0.0).validate()
