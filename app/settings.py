import os
from dataclasses import dataclass
from pathlib import Path

from .drafts import DraftModel

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib


ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Settings:
    database: Path = ROOT / "runtime" / "helpdesk.db"
    samples: Path = ROOT / "data" / "tickets.jsonl"
    training_extra: tuple[Path, ...] = (ROOT / "data" / "training_extra.jsonl", ROOT / "data" / "tester_tickets.jsonl")
    seed_samples: bool = True
    secure_cookies: bool = False
    drafts_endpoint: str = "http://127.0.0.1:11434/v1/chat/completions"
    drafts_model: str = "qwen3:4b-instruct"
    drafts_timeout: float = 45
    drafts_api_key: str | None = None
    drafts_provider: str = "auto"
    drafts_context_tokens: int = 4096
    drafts_fallbacks: tuple[DraftModel, ...] = ()
    # Off unless loaded from the environment, so test apps don't start the delivery loop.
    background_jobs: bool = False
    # The address customers and webhooks see, for links in emails, such as https://help.example.com.
    public_url: str = "http://127.0.0.1:8000"

    @property
    def draft_models(self) -> tuple[DraftModel, ...]:
        """The main draft model followed by its fallbacks, in the order drafts try them."""
        main = DraftModel(self.drafts_endpoint, self.drafts_model, self.drafts_api_key, self.drafts_provider,
                          self.drafts_timeout, self.drafts_context_tokens)
        return (main, *self.drafts_fallbacks)

    @classmethod
    def load(cls) -> "Settings":
        load_env_file(ROOT / ".env")
        path = Path(os.getenv("HELPDESK_SETTINGS", str(ROOT / "settings.toml")))
        default = cls()
        drafts = {}
        if path.is_file():
            with path.open("rb") as stream:
                drafts = tomllib.load(stream).get("drafts", {})
        fallbacks = fallback_models_from_env() + tuple(
            DraftModel(item["endpoint"], item["model"], os.getenv(item.get("api_key_env", "")) or None,
                       item.get("provider", "auto"), float(item.get("timeout_seconds", default.drafts_timeout)),
                       int(item.get("context_tokens", default.drafts_context_tokens)))
            for item in drafts.get("fallbacks", ())
        )
        return cls(
            database=Path(os.getenv("HELPDESK_DATABASE", str(default.database))),
            samples=Path(os.getenv("HELPDESK_SAMPLES", str(default.samples))),
            training_extra=tuple(Path(item) for item in os.getenv("HELPDESK_TRAINING_EXTRA", "").split(os.pathsep) if item)
            or default.training_extra,
            seed_samples=os.getenv("HELPDESK_SEED_SAMPLES", "1") == "1",
            secure_cookies=os.getenv("HELPDESK_SECURE_COOKIES", "0") == "1",
            drafts_endpoint=os.getenv("HELPDESK_MODEL_ENDPOINT", drafts.get("endpoint", default.drafts_endpoint)),
            drafts_model=os.getenv("HELPDESK_MODEL", drafts.get("model", default.drafts_model)),
            drafts_timeout=float(os.getenv("HELPDESK_MODEL_TIMEOUT", str(drafts.get("timeout_seconds", default.drafts_timeout)))),
            drafts_api_key=os.getenv("HELPDESK_MODEL_API_KEY"),
            drafts_provider=os.getenv("HELPDESK_MODEL_PROVIDER", drafts.get("provider", default.drafts_provider)),
            drafts_context_tokens=int(os.getenv("HELPDESK_MODEL_CONTEXT", str(drafts.get("context_tokens", default.drafts_context_tokens)))),
            drafts_fallbacks=fallbacks,
            background_jobs=os.getenv("HELPDESK_BACKGROUND_JOBS", "1") == "1",
            public_url=(os.getenv("HELPDESK_PUBLIC_URL", "").strip() or default.public_url).rstrip("/"),
        )


def fallback_models_from_env(limit: int = 3) -> tuple[DraftModel, ...]:
    """HELPDESK_FALLBACK_1_ENDPOINT, _MODEL, _API_KEY, _PROVIDER and _TIMEOUT, then _2_ and _3_."""
    models = []
    for number in range(1, limit + 1):
        prefix = f"HELPDESK_FALLBACK_{number}_"
        endpoint, model = os.getenv(prefix + "ENDPOINT", "").strip(), os.getenv(prefix + "MODEL", "").strip()
        if endpoint and model:
            # Compose passes unset variables as empty strings, so an empty value means the default too.
            models.append(DraftModel(endpoint, model, os.getenv(prefix + "API_KEY") or None,
                                     os.getenv(prefix + "PROVIDER") or "auto", float(os.getenv(prefix + "TIMEOUT") or "45")))
    return tuple(models)


def load_env_file(path: Path) -> None:
    """Read KEY=VALUE lines from a local .env file into the environment, never overriding variables already set.

    Docker Compose reads .env itself; this gives native installs the same file. Keys stay out of git.
    """
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, separator, value = line.strip().partition("=")
        if separator and key and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
