from pathlib import Path

import pytest
from pydantic import ValidationError

from jarvis.config import DataSettings, LLMSettings, load_app_catalog, load_settings


def test_load_settings_and_environment_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_file = tmp_path / "settings.yaml"
    config_file.write_text(
        """
app:
  name: Test Jarvis
router:
  local_match_threshold: 0.8
  confirmation_threshold: 0.5
logging:
  directory: test-logs
""".strip(),
        encoding="utf-8",
    )
    monkeypatch.setenv("JARVIS_DEBUG", "true")

    settings = load_settings(config_file)

    assert settings.app.name == "Test Jarvis"
    assert settings.app.debug is True
    assert settings.router.allow_llm_fallback is False
    assert settings.logging.directory == Path("test-logs")
    assert settings.desktop.global_hotkey == "Ctrl+Alt+J"
    assert settings.desktop.minimize_to_tray is True


def test_load_app_catalog_validates_alias_configuration() -> None:
    catalog = load_app_catalog("config/app_aliases.yaml")

    assert {"chrome", "vscode", "notepad"}.issubset(catalog.apps)
    assert "谷歌浏览器" in catalog.apps["chrome"].aliases


def test_data_settings_enforce_resource_limits() -> None:
    settings = DataSettings()

    assert settings.output_directory == Path("data/outputs")
    assert settings.max_rows == 100_000
    with pytest.raises(ValidationError):
        DataSettings(max_file_size_mb=0)


def test_llm_settings_reject_non_http_base_url() -> None:
    with pytest.raises(ValidationError, match="base_url"):
        LLMSettings(base_url="file:///tmp/model")


def test_load_settings_rejects_reversed_thresholds(tmp_path: Path) -> None:
    config_file = tmp_path / "settings.yaml"
    config_file.write_text(
        """
router:
  local_match_threshold: 0.4
  confirmation_threshold: 0.6
""".strip(),
        encoding="utf-8",
    )

    with pytest.raises(ValidationError, match="confirmation_threshold"):
        load_settings(config_file)
