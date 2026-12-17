import os
from dataclasses import dataclass
from pathlib import Path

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

    @classmethod
    def load(cls) -> "Settings":
        path = Path(os.getenv("HELPDESK_SETTINGS", str(ROOT / "settings.toml")))
        default = cls()
        drafts = {}
        if path.is_file():
            with path.open("rb") as stream:
                drafts = tomllib.load(stream).get("drafts", {})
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
        )
