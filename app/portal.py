"""The customer portal: React pages over the server-rendered customer screens (docs/PORTAL.md).

The server still renders every customer page in full, and that HTML stays in the page as the fallback when
scripts are off or the bundle fails to load. When the built bundle is present, ``portal_base.html`` also links
it, and the page carries its starting state in a JSON block. The block is data: the browser never runs it, so
the ``default-src 'self'`` policy still holds.
"""

import json
import threading

from jinja2 import pass_context
from markupsafe import Markup

from .display import script_lang
from .settings import ROOT


PORTAL_DIR = ROOT / "app" / "static" / "portal"
MANIFEST = PORTAL_DIR / "manifest.json"
ENTRY = "src/main.tsx"
STATIC_URL = "/static/portal/"
_cache: dict = {"stamp": None, "assets": None}
_lock = threading.Lock()


def portal_assets() -> dict | None:
    """The built entry script and its stylesheets, read from Vite's manifest, or None when nothing is built.

    The manifest is read again only when its file changes, so a rebuild needs no restart.
    """
    try:
        stat = MANIFEST.stat()
    except OSError:
        return None
    stamp = (stat.st_mtime_ns, stat.st_size)
    with _lock:
        if _cache["stamp"] != stamp:
            try:
                entry = json.loads(MANIFEST.read_text(encoding="utf-8"))[ENTRY]
                assets = {"js": STATIC_URL + entry["file"], "css": [STATIC_URL + name for name in entry.get("css", [])]}
            except (OSError, ValueError, KeyError, TypeError):
                assets = None
            _cache.update(stamp=stamp, assets=assets)
        return _cache["assets"]


# Texts with a second wording for when customer email is on. The page gets only the one that applies.
MAIL_VARIANTS = {"receipt_hint": "receipt_hint_mail", "private": "private_mail"}


def portal_copy(copy: dict, mail: bool) -> dict:
    """The customer text a page needs. Email wording stays on the server, and each mail-dependent text comes in the
    one wording that matches the settings, so the page carries nothing it doesn't say."""
    unused = set(MAIL_VARIANTS) if mail else set(MAIL_VARIANTS.values())
    return {key: value for key, value in copy.items() if not key.startswith("mail_") and key not in unused}


def public_messages(messages) -> list[dict]:
    """Customer-visible messages with only the fields the customer may see: never a staff name or an internal note."""
    return [
        {"id": message["id"], "author": "agent" if message["author"] == "agent" else "customer", "body": message["body"],
         "created_at": message["created_at"], "lang": script_lang(message["body"])}
        for message in messages if message.get("visibility", "public") == "public"
    ]


def ticket_summary(ticket) -> dict:
    return {"reference": ticket["reference"], "subject": ticket["subject"], "status": ticket["status"],
            "created_at": ticket["created_at"], "subject_lang": script_lang(ticket["subject"])}


def ticket_rows(tickets) -> list[dict]:
    """My tickets rows: the summary plus when the conversation last changed."""
    return [{**ticket_summary(ticket), "updated_at": ticket["updated_at"] or ticket["created_at"]} for ticket in tickets]


def data_block(data: dict) -> Markup:
    """``<script type="application/json">`` with the JSON escaped so no text in it can close the element."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    for raw, escaped in (("<", "\\u003c"), (">", "\\u003e"), ("&", "\\u0026"), ("\u2028", "\\u2028"), ("\u2029", "\\u2029")):
        text = text.replace(raw, escaped)
    return Markup('<script type="application/json" id="portal-data">{0}</script>').format(Markup(text))


@pass_context
def portal_data(context, view: str, **state) -> Markup:
    """The page's starting state for the portal: the view, the language, its words, mail, and the page's own state."""
    mail = bool(context.get("mail_enabled"))
    data = {
        "view": view,
        "lang": context.get("customer_language", "en"),
        "copy": portal_copy(context.get("customer_copy") or {}, mail),
        "mail": mail,
        "staff": bool(getattr(context["request"].state, "staff", None)),
        "error": context.get("customer_error") or None,
        "error_field": context.get("error_field") or None,
        **state,
    }
    return data_block(data)


TEMPLATE_HELPERS = {"portal_assets": portal_assets, "portal_data": portal_data, "public_messages": public_messages,
                    "ticket_summary": ticket_summary, "ticket_rows": ticket_rows}
