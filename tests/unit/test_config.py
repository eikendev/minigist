from pathlib import Path
from unittest.mock import mock_open, patch

import pytest
import yaml

from minigist.config import AppConfig, PromptConfig, load_app_config, load_config_from_file
from minigist.constants import DEFAULT_PROMPT
from minigist.exceptions import ConfigError


def test_load_config_from_file_success(valid_config_dict):
    mock_yaml_content = yaml.dump(valid_config_dict)
    with patch("builtins.open", mock_open(read_data=mock_yaml_content)):
        result = load_config_from_file(Path("fake_path.yaml"))

    assert result == valid_config_dict


def test_load_config_from_file_empty():
    with (
        patch("builtins.open", mock_open(read_data="")),
        pytest.raises(ConfigError, match="Config file is empty"),
    ):
        load_config_from_file(Path("fake_path.yaml"))


def test_load_config_from_file_not_found():
    with (
        patch("builtins.open", side_effect=FileNotFoundError()),
        pytest.raises(ConfigError, match="Config file not found"),
    ):
        load_config_from_file(Path("nonexistent.yaml"))


def test_load_app_config_success(valid_config_dict, mock_config_path):
    with (
        patch("minigist.config.find_config_file", return_value=mock_config_path),
        patch("minigist.config.load_config_from_file", return_value=valid_config_dict),
    ):
        result = load_app_config(Path("some/path"))

        assert isinstance(result, AppConfig)
        assert str(result.miniflux.url) == "https://example.com/"
        assert result.miniflux.api_key == "test_miniflux_key"
        assert result.llm.api_key == "test_ai_key"
        assert result.llm.model == "test-model"
        assert result.fetch.limit == 50
        assert result.prompts[0].prompt == "Test prompt"


def test_load_app_config_validation_error(invalid_config_dict, mock_config_path):
    with (
        patch("minigist.config.find_config_file", return_value=mock_config_path),
        patch("minigist.config.load_config_from_file", return_value=invalid_config_dict),
        pytest.raises(ConfigError, match="Invalid or incomplete configuration"),
    ):
        load_app_config(Path("some/path"))


def test_load_app_config_config_error():
    with (
        patch(
            "minigist.config.find_config_file",
            side_effect=ConfigError("No valid config file found"),
        ),
        pytest.raises(ConfigError, match="No valid config file found"),
    ):
        load_app_config(Path("some/path"))


def _write_config(directory: Path, config_dict: dict) -> Path:
    config_path = directory / "config.yaml"
    config_path.write_text(yaml.dump(config_dict))
    return config_path


def test_load_app_config_reads_relative_prompt_file(valid_config_dict, tmp_path):
    prompts_dir = tmp_path / "prompts"
    prompts_dir.mkdir()
    (prompts_dir / "security.md").write_text("Summarize security impact.\n")
    valid_config_dict["prompts"] = [{"id": "default", "prompt_file": "prompts/security.md"}]
    config_path = _write_config(tmp_path, valid_config_dict)

    result = load_app_config(config_path)

    assert result.prompts[0].prompt == "Summarize security impact.\n"


def test_load_app_config_reads_absolute_prompt_file(valid_config_dict, tmp_path):
    prompt_path = tmp_path / "elsewhere" / "prompt.md"
    prompt_path.parent.mkdir()
    prompt_path.write_text("Absolute prompt")
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    valid_config_dict["prompts"] = [{"id": "default", "prompt_file": str(prompt_path)}]
    config_path = _write_config(config_dir, valid_config_dict)

    result = load_app_config(config_path)

    assert result.prompts[0].prompt == "Absolute prompt"


def test_load_app_config_keeps_inline_prompt_alongside_prompt_file(valid_config_dict, tmp_path):
    (tmp_path / "other.md").write_text("From file")
    valid_config_dict["prompts"] = [
        {"id": "default", "prompt": "Inline"},
        {"id": "other", "prompt_file": "other.md"},
    ]
    config_path = _write_config(tmp_path, valid_config_dict)

    result = load_app_config(config_path)

    assert [p.prompt for p in result.prompts] == ["Inline", "From file"]


def test_load_app_config_rejects_prompt_and_prompt_file(valid_config_dict, tmp_path):
    (tmp_path / "prompt.md").write_text("From file")
    valid_config_dict["prompts"] = [{"id": "default", "prompt": "Inline", "prompt_file": "prompt.md"}]
    config_path = _write_config(tmp_path, valid_config_dict)

    with pytest.raises(ConfigError, match="Prompt 'default' must not set both 'prompt' and 'prompt_file'"):
        load_app_config(config_path)


def test_load_app_config_missing_prompt_file(valid_config_dict, tmp_path):
    valid_config_dict["prompts"] = [{"id": "default", "prompt_file": "missing.md"}]
    config_path = _write_config(tmp_path, valid_config_dict)

    with pytest.raises(ConfigError, match="Could not read prompt file for prompt 'default'"):
        load_app_config(config_path)


def test_load_app_config_prompt_file_is_directory(valid_config_dict, tmp_path):
    (tmp_path / "prompts").mkdir()
    valid_config_dict["prompts"] = [{"id": "default", "prompt_file": "prompts"}]
    config_path = _write_config(tmp_path, valid_config_dict)

    with pytest.raises(ConfigError, match="Could not read prompt file"):
        load_app_config(config_path)


def test_load_app_config_empty_prompt_file(valid_config_dict, tmp_path):
    (tmp_path / "empty.md").write_text("  \n")
    valid_config_dict["prompts"] = [{"id": "default", "prompt_file": "empty.md"}]
    config_path = _write_config(tmp_path, valid_config_dict)

    with pytest.raises(ConfigError, match="Prompt file for prompt 'default' is empty"):
        load_app_config(config_path)


def test_prompt_config_defaults_without_prompt_or_prompt_file():
    prompt = PromptConfig(id="default")

    assert prompt.prompt == DEFAULT_PROMPT
    assert prompt.prompt_file is None
