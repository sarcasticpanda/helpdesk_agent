"""Draft model settings: the main model, fallbacks from the environment or settings file, and a local .env file."""

from app import settings as settings_module
from app.settings import Settings, load_env_file


def test_fallbacks_come_from_numbered_environment_variables(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_module, "ROOT", tmp_path)
    monkeypatch.setenv("HELPDESK_SETTINGS", str(tmp_path / "missing.toml"))
    monkeypatch.setenv("HELPDESK_MODEL_ENDPOINT", "https://api.groq.com/openai/v1/chat/completions")
    monkeypatch.setenv("HELPDESK_MODEL", "groq-model")
    monkeypatch.setenv("HELPDESK_FALLBACK_1_ENDPOINT", "https://router.huggingface.co/v1/chat/completions")
    monkeypatch.setenv("HELPDESK_FALLBACK_1_MODEL", "hf-model")
    monkeypatch.setenv("HELPDESK_FALLBACK_1_API_KEY", "hf-key")
    monkeypatch.setenv("HELPDESK_FALLBACK_2_ENDPOINT", "http://127.0.0.1:11434/v1/chat/completions")
    monkeypatch.setenv("HELPDESK_FALLBACK_2_MODEL", "qwen3:4b-instruct")
    models = Settings.load().draft_models
    assert [model.model for model in models] == ["groq-model", "hf-model", "qwen3:4b-instruct"]
    assert models[1].api_key == "hf-key" and models[2].api_key is None


def test_fallbacks_from_the_settings_file_read_keys_from_named_variables(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_module, "ROOT", tmp_path)
    for name in ("HELPDESK_FALLBACK_1_ENDPOINT", "HELPDESK_FALLBACK_1_MODEL"):
        monkeypatch.delenv(name, raising=False)
    config = tmp_path / "settings.toml"
    config.write_text(
        '[drafts]\nmodel = "main"\n\n[[drafts.fallbacks]]\nendpoint = "https://router.huggingface.co/v1/chat/completions"\n'
        'model = "hf-model"\napi_key_env = "MY_HF_TOKEN"\ntimeout_seconds = 20\n', encoding="utf-8")
    monkeypatch.setenv("HELPDESK_SETTINGS", str(config))
    monkeypatch.setenv("MY_HF_TOKEN", "secret")
    fallback = Settings.load().draft_models[1]
    assert (fallback.model, fallback.api_key, fallback.timeout) == ("hf-model", "secret", 20)


def test_env_file_fills_missing_variables_without_overriding_real_ones(monkeypatch, tmp_path):
    env = tmp_path / ".env"
    env.write_text('# keys stay local\nHELPDESK_TEST_A="from file"\nHELPDESK_TEST_B=from file\n', encoding="utf-8")
    monkeypatch.delenv("HELPDESK_TEST_A", raising=False)
    monkeypatch.setenv("HELPDESK_TEST_B", "already set")
    load_env_file(env)
    import os
    assert os.environ["HELPDESK_TEST_A"] == "from file" and os.environ["HELPDESK_TEST_B"] == "already set"
    monkeypatch.delenv("HELPDESK_TEST_A")
