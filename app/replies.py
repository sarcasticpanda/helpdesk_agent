"""Saved replies: ready-made answers staff start a ticket reply from.

Each reply is written in one of the five forms customers write in (English, Hindi,
Hinglish, Bangla, Banglish), so a ticket offers replies in its own form first. A
reply can be kept for one team; admins see every reply. Only admins add, edit, or
remove replies. Write functions take an open write connection so the change and
its history entry commit together.
"""

import unicodedata

from .audit import audit
from .display import writing_form
from .errors import Forbidden, Invalid, NotFound
from .labels import CATEGORIES, QUEUES
from .sla import utc_now
from .text import clean_text


MAX_TITLE, MAX_BODY = 80, 2000
SQLITE_INT = range(-2 ** 63, 2 ** 63)
# Page headings and form choices for the five writing forms, in display order.
FORM_LABELS = {
    ("en", "latin"): "English",
    ("hi", "devanagari"): "Hindi (Devanagari)",
    ("hi", "latin"): "Hinglish (Hindi in Latin letters)",
    ("bn", "bengali"): "Bangla (Bengali script)",
    ("bn", "latin"): "Banglish (Bangla in Latin letters)",
}
FORM_ORDER = {form: index for index, form in enumerate(FORM_LABELS)}
NATIVE_SCRIPTS = {"devanagari": ("\u0900", "\u097f", "Devanagari"), "bengali": ("\u0980", "\u09ff", "Bengali")}


def form_key(language: str, script: str) -> str:
    """The value a form field sends for a writing form, such as ``hi-latin``."""
    return f"{language}-{script}"


FORM_KEYS = {form_key(*form): form for form in FORM_LABELS}


def _letter_scripts(text: str) -> dict[str, int]:
    """How many letters and vowel signs the text has in Devanagari, Bengali, and other scripts (mostly Latin)."""
    counts = dict.fromkeys(("devanagari", "bengali", "other"), 0)
    for character in text:
        if not (character.isalpha() or unicodedata.category(character) in ("Mn", "Mc")):
            continue
        script = next((name for name, (low, high, _) in NATIVE_SCRIPTS.items() if low <= character <= high), "other")
        counts[script] += 1
    return counts


def _check_script(body: str, language: str, script: str) -> None:
    """Refuse text filed under the wrong writing form, so a Bangla ticket is never offered Hindi first.

    Replies in Devanagari or Bengali must be mostly in that script and must not mix
    the two. Replies in Latin letters may quote a word in another script, nothing more.
    The limits match the checks drafts get in app/drafts.py.
    """
    counts = _letter_scripts(body)
    total = max(sum(counts.values()), 1)
    name = writing_form(language, script)
    if script in NATIVE_SCRIPTS:
        other_native = "bengali" if script == "devanagari" else "devanagari"
        if counts[other_native]:
            raise Invalid("This reply mixes Devanagari and Bengali letters. Keep each reply in one script.")
        if counts[script] / total < 0.5:
            raise Invalid(f"{name} replies must be in {NATIVE_SCRIPTS[script][2]} letters. Choose the writing form the text is written in.")
    elif (counts["devanagari"] + counts["bengali"]) / total > 0.1:
        raise Invalid(f"{name} replies must be in Latin letters (a to z). Choose the writing form the text is written in.")


def clean_reply(fields: dict) -> dict:
    """Validated reply fields: title, body, language, script, category (or None) and team (or None)."""
    title = clean_text(fields.get("title"))
    body = clean_text(fields.get("body"), multiline=True)
    language, script = fields.get("language"), fields.get("script")
    category, team = fields.get("category") or None, fields.get("team") or None
    if not 1 <= len(title) <= MAX_TITLE:
        raise Invalid(f"Enter a title of 1 to {MAX_TITLE} characters.")
    if not body:
        raise Invalid("Enter the reply text.")
    if len(body) > MAX_BODY:
        raise Invalid(f"Keep the reply text to {MAX_BODY:,} characters or fewer. It has {len(body):,} now.")
    if (language, script) not in FORM_LABELS:
        raise Invalid("Choose one of the five writing forms.")
    if category is not None and category not in CATEGORIES:
        raise Invalid("Choose a category from the list.")
    if team is not None and team not in QUEUES:
        raise Invalid("Choose a team from the list.")
    _check_script(body, language, script)
    return {"title": title, "body": body, "language": language, "script": script, "category": category, "team": team}


def _require_admin(actor: dict) -> None:
    if actor["role"] != "admin":
        raise Forbidden("Only admins can add, edit, or remove saved replies.")


def _existing(db, reply_id: int):
    reply = db.execute("SELECT * FROM saved_replies WHERE id = ?", (reply_id,)).fetchone() if reply_id in SQLITE_INT else None
    if not reply:
        raise NotFound("That saved reply could not be found. Someone may have removed it.")
    return reply


def _as_dict(row) -> dict:
    reply = dict(row)
    form = (reply["language"], reply["script"])
    reply.update(writing_form=writing_form(*form), form_label=FORM_LABELS[form], form_key=form_key(*form))
    return reply


def can_use(staff: dict, reply) -> bool:
    """Admins use every reply. Others use replies for every team and for the teams they are in."""
    return staff["role"] == "admin" or reply["team"] is None or reply["team"] in staff["teams"]


def list_replies(db, staff: dict | None = None) -> list[dict]:
    """Every saved reply in writing-form order, then by title. Given a person, only the replies they may use."""
    rows = db.execute("SELECT * FROM saved_replies ORDER BY title COLLATE NOCASE, id").fetchall()
    replies = [_as_dict(row) for row in rows if staff is None or can_use(staff, row)]
    return sorted(replies, key=lambda reply: FORM_ORDER[(reply["language"], reply["script"])])


def save_reply(db, actor: dict, reply_id: int | None, fields: dict) -> int:
    """Add a reply (``reply_id`` None) or update one. Returns its id. Admins only."""
    _require_admin(actor)
    if reply_id is not None:
        _existing(db, reply_id)
    reply = clean_reply(fields)
    duplicate = db.execute(
        "SELECT 1 FROM saved_replies WHERE language = ? AND script = ? AND title = ? COLLATE NOCASE AND id IS NOT ?",
        (reply["language"], reply["script"], reply["title"], reply_id),
    ).fetchone()
    if duplicate:
        raise Invalid(f"There is already a reply called \"{reply['title']}\" in {FORM_LABELS[(reply['language'], reply['script'])]}. "
                      "Choose another title.")
    now = utc_now().isoformat()
    values = (reply["title"], reply["body"], reply["language"], reply["script"], reply["category"], reply["team"])
    if reply_id is None:
        reply_id = db.execute(
            "INSERT INTO saved_replies(title, body, language, script, category, team, created_by, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (*values, actor["id"], now, now),
        ).lastrowid
        audit(db, None, actor["id"], "Saved reply added", _described(reply))
    else:
        db.execute("UPDATE saved_replies SET title = ?, body = ?, language = ?, script = ?, category = ?, team = ?, updated_at = ? "
                   "WHERE id = ?", (*values, now, reply_id))
        audit(db, None, actor["id"], "Saved reply updated", _described(reply))
    return reply_id


def delete_reply(db, actor: dict, reply_id: int) -> None:
    """Remove a reply. Admins only."""
    _require_admin(actor)
    reply = _existing(db, reply_id)
    db.execute("DELETE FROM saved_replies WHERE id = ?", (reply_id,))
    audit(db, None, actor["id"], "Saved reply removed", _described(reply))


def _described(reply) -> str:
    """``Password reset steps (Hinglish)``, for the history."""
    return f"{reply['title']} ({writing_form(reply['language'], reply['script'])})"


def ticket_form(ticket) -> tuple[str | None, str | None]:
    """The writing form a ticket's replies should use. Mixed-script Hindi or Bangla uses the native script, as drafts do."""
    language, script = ticket["language"], ticket["script"]
    if script == "mixed" and language in ("hi", "bn"):
        script = "devanagari" if language == "hi" else "bengali"
    return language, script


def replies_for_ticket(db, staff: dict, ticket) -> list[dict]:
    """The replies this person may use on a ticket, best first.

    Replies in the ticket's own writing form come first (``matches`` is True), then
    the same language in its other script (Hindi for a Hinglish ticket), then the
    other forms in their usual order. Within each form, replies for the ticket's
    category come first, then replies for any category, then the rest.
    """
    form = ticket_form(ticket)
    category = ticket["category"]

    def rank(reply: dict) -> tuple:
        reply_form = (reply["language"], reply["script"])
        closeness = 0 if reply_form == form else 1 if reply["language"] == form[0] else 2
        topic = 0 if category and reply["category"] == category else 1 if reply["category"] is None else 2
        return closeness, FORM_ORDER[reply_form], topic, reply["title"].casefold(), reply["id"]

    fields = ("id", "title", "body", "language", "script", "category", "team", "writing_form")
    replies = sorted(list_replies(db, staff), key=rank)
    return [{**{key: reply[key] for key in fields}, "matches": (reply["language"], reply["script"]) == form} for reply in replies]


def reply_text(db, staff: dict, reply_id: int) -> str:
    """The body of a reply this person may use. Another team's reply is reported as not found."""
    reply = _existing(db, reply_id)
    if not can_use(staff, reply):
        raise NotFound("That saved reply could not be found. Someone may have removed it.")
    return reply["body"]
