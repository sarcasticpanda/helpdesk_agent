"""Small presentation helpers shared by the templates."""

from datetime import datetime

from markupsafe import Markup, escape

from .sla import utc_now


def utc_text(value: str | None) -> str:
    """``2026-12-25 13:17 UTC``: the fallback shown before ``local-time.js`` runs, and its hover text."""
    return value[:16].replace("T", " ") + " UTC" if value else ""


def when(value: str | None) -> Markup:
    """A ``<time>`` element. ``local-time.js`` rewrites it in the reader's time zone and keeps UTC on hover."""
    if not value:
        return Markup("")
    return Markup('<time datetime="{0}">{1}</time>').format(escape(value), utc_text(value))


def ago(value: str | None, now: datetime | None = None) -> str:
    """How long ago a moment was, in compact words: ``just now``, ``12 min ago``, ``3 h ago``, ``5 d ago``."""
    if not value:
        return ""
    seconds = max(0, ((now or utc_now()) - datetime.fromisoformat(value)).total_seconds())
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{int(seconds // 60)} min ago"
    if seconds < 86400:
        return f"{int(seconds // 3600)} h ago"
    return f"{int(seconds // 86400)} d ago"


WRITING_FORMS = {
    ("en", "latin"): "English",
    ("hi", "devanagari"): "Hindi",
    ("hi", "latin"): "Hinglish",
    ("bn", "bengali"): "Bangla",
    ("bn", "latin"): "Banglish",
}
LANGUAGE_NAMES = {"en": "English", "hi": "Hindi", "bn": "Bangla"}


def writing_form(language: str | None, script: str | None) -> str:
    """The way a customer wrote: English, Hindi, Hinglish, Bangla or Banglish, or a plain fallback."""
    if (language, script) in WRITING_FORMS:
        return WRITING_FORMS[(language, script)]
    if language in LANGUAGE_NAMES:
        return f"{LANGUAGE_NAMES[language]}, mixed script" if script == "mixed" else LANGUAGE_NAMES[language]
    return "Language uncertain"


def script_lang(text: str | None) -> str:
    """``bn`` or ``hi`` when the text is written in Bengali or Devanagari letters, otherwise ``""``.

    Customer text keeps its own ``lang`` so browsers and screen readers pick the right font and voice.
    Hinglish and Banglish are written in Latin letters, so they return ``""`` and follow the page.
    """
    for character in text or "":
        if "\u0980" <= character <= "\u09ff":
            return "bn"
        if "\u0900" <= character <= "\u097f":
            return "hi"
    return ""


def text_attrs(text: str | None) -> Markup:
    """`` dir="auto"`` plus ``lang`` when known, for any element that shows customer-written text."""
    language = script_lang(text)
    return Markup(' dir="auto" lang="{0}"').format(language) if language else Markup(' dir="auto"')


def icon(name: str, label: str = "") -> Markup:
    """A Phosphor icon from ``/static/icons.svg``. Decorative unless a label is given, which screen readers then read."""
    if label:
        return Markup('<svg class="icon" role="img" aria-label="{1}"><use href="/static/icons.svg#{0}"></use></svg>').format(name, label)
    return Markup('<svg class="icon" aria-hidden="true" focusable="false"><use href="/static/icons.svg#{0}"></use></svg>').format(name)


def initials(name: str | None) -> str:
    """Up to two letters for an avatar: ``Support agent`` gives ``SA``, ``admin`` gives ``A``."""
    words = [word for word in (name or "").replace("_", " ").split() if word[:1].isalnum()]
    return "".join(word[0] for word in words[:2]).upper() or "?"


TEMPLATE_HELPERS = {"when": when, "ago": ago, "writing_form": writing_form, "utc_text": utc_text, "text_attrs": text_attrs,
                    "icon": icon, "initials": initials}
