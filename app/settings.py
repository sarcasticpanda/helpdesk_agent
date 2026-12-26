import os
from dataclasses import dataclass, field
from email.utils import parseaddr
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
    # Customer email. No host means mail is off: emails are only kept in the admin Outbox.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = field(default="", repr=False)
    smtp_from: str = ""
    smtp_security: str = "starttls"  # starttls, ssl, or none

    @property
    def mail_enabled(self) -> bool:
        return bool(self.smtp_host)

    @property
    def mail_from(self) -> str:
        """The From address: HELPDESK_SMTP_FROM, else the SMTP username when it is an address."""
        if self.smtp_from:
            return self.smtp_from
        return self.smtp_username if "@" in self.smtp_username else "deskline@localhost"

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
            **smtp_from_env(),
        )


SMTP_SECURITY = ("starttls", "ssl", "none")


def smtp_from_env() -> dict:
    """HELPDESK_SMTP_HOST, _PORT, _USERNAME, _PASSWORD, _FROM and _SECURITY. An empty host leaves mail off."""
    security = (os.getenv("HELPDESK_SMTP_SECURITY") or "starttls").strip().lower()
    if security not in SMTP_SECURITY:
        raise ValueError("HELPDESK_SMTP_SECURITY must be starttls, ssl, or none.")
    port = (os.getenv("HELPDESK_SMTP_PORT") or "").strip()
    if port and not (port.isdigit() and 0 < int(port) < 65536):
        raise ValueError("HELPDESK_SMTP_PORT must be a port number such as 587.")
    sender = (os.getenv("HELPDESK_SMTP_FROM") or "").strip()
    if sender and ("@" not in parseaddr(sender)[1] or any(character in sender for character in "\r\n")):
        raise ValueError("HELPDESK_SMTP_FROM must be an address such as Deskline Support <help@example.com>.")
    return {
        "smtp_host": (os.getenv("HELPDESK_SMTP_HOST") or "").strip(),
        # Compose passes unset variables as empty strings, so an empty port means the usual port for the security.
        "smtp_port": int(port) if port else (465 if security == "ssl" else 587 if security == "starttls" else 25),
        "smtp_username": (os.getenv("HELPDESK_SMTP_USERNAME") or "").strip(),
        "smtp_password": os.getenv("HELPDESK_SMTP_PASSWORD") or "",
        "smtp_from": sender,
        "smtp_security": security,
    }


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
