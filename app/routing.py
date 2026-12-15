import re
import unicodedata
from dataclasses import dataclass, replace

from .classification import Classification
from .errors import Invalid, NotFound
from .labels import CATEGORIES, LANGUAGES, LABELS, QUEUES, SCRIPTS, URGENCIES  # noqa: F401 (re-exported)


DEFAULT_QUEUES = {"billing": "billing", "technical": "technical", "security": "security", "account": "account", "other": "general"}
MATCH_FIELDS = ("language", "script", "category", "urgency")

ACCOUNT_TERM = r"(?:accounts?|acounts?|accnt|acct|login\s+id)"
COMPROMISE_TERM = r"(?:hack(?:ed|d)?|compromis(?:ed|e))"
INCIDENT = re.compile(
    rf"\b(?:{ACCOUNT_TERM}[^.!?\n]{{0,30}}\b{COMPROMISE_TERM}|"
    rf"{COMPROMISE_TERM}[^.!?\n]{{0,25}}\b{ACCOUNT_TERM}|ransom\s*ware)\b|"
    r"(?:खाता|खाते|अकाउंट|एकाउंट).{0,25}(?:हैक|कब्ज़ा)|र[ैे]नसमवेयर|"
    r"(?:অ্যাকাউন্ট|একাউন্ট).{0,25}(?:হ্যাক|দখল)|র‍?্যান্?সমওয়্যা?র",
    re.IGNORECASE,
)
EDUCATIONAL = re.compile(
    rf"\b(?:what is|how to prevent|training (?:session|exercise)|awareness training|practice example|our simulation|"
    rf"{ACCOUNT_TERM} (?:was |is )?not {COMPROMISE_TERM}|no ransomware)\b|(?:क्या है|की ट्रेनिंग|की जानकारी|কীভাবে ঠেকাব|কী জিনিস|প্রশিক্ষণ)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Decision:
    queue: str
    reason: str
    effective: Classification


def is_security_incident(subject: str, body: str) -> bool:
    for clause in re.split(r"[.!?\n।]+", unicodedata.normalize("NFKC", f"{subject}\n{body}")):
        if INCIDENT.search(clause) and not EDUCATIONAL.search(clause):
            return True
    return False


def select_route(prediction: Classification, subject: str, body: str, rules: list[dict], threshold: float) -> Decision:
    if is_security_incident(subject, body):
        return Decision("security", "Account compromise or ransomware report", replace(prediction, category="security", urgency="urgent"))
    uncertain = [key for key in ("language", "category", "urgency") if not getattr(prediction, key) or getattr(prediction, f"{key}_confidence") < threshold]
    if uncertain:
        return Decision("triage", "Review needed for " + ", ".join(uncertain), prediction)
    for rule in rules:
        if all(not rule[key] or rule[key] == getattr(prediction, key) for key in MATCH_FIELDS):
            return Decision(rule["queue"], f"Rule {rule['name']}", prediction)
    return Decision(DEFAULT_QUEUES[prediction.category], "Default category queue", prediction)


# Stored routing policy ---------------------------------------------------------

@dataclass(frozen=True)
class Policy:
    threshold: float
    revision: int
    rules: list[dict]


def load_policy(db) -> Policy:
    """The confidence threshold, revision, and enabled rules in evaluation order."""
    settings = db.execute("SELECT threshold, revision FROM routing_settings WHERE id = 1").fetchone()
    rules = [dict(rule) for rule in db.execute("SELECT * FROM routing_rules WHERE enabled = 1 ORDER BY priority, id")]
    return Policy(settings["threshold"], settings["revision"], rules)


def _bump_revision(db) -> None:
    db.execute("UPDATE routing_settings SET revision = revision + 1 WHERE id = 1")


def set_threshold(db, threshold: float) -> str:
    if not 0 <= threshold <= 1:
        raise Invalid("Confidence must be between 0 and 1.")
    db.execute("UPDATE routing_settings SET threshold = ? WHERE id = 1", (threshold,))
    _bump_revision(db)
    return f"Confidence threshold set to {threshold:.2f}"


def save_rule(db, rule_id: int | None, name: str, priority: int | None, enabled: bool, filters: dict, queue: str) -> str:
    name = " ".join(name.split())
    if not name or len(name) > 70 or queue not in QUEUES or priority is None or not 0 <= priority <= 9999:
        raise Invalid("Enter a rule name, priority between 0 and 9,999, and destination queue.")
    if set(filters) != set(MATCH_FIELDS) or any(value and value not in LABELS[key] for key, value in filters.items()):
        raise Invalid("Choose a valid condition for each field.")
    values = (name, priority, int(enabled), *(filters[key] for key in MATCH_FIELDS), queue)
    if rule_id:
        updated = db.execute(
            "UPDATE routing_rules SET name=?, priority=?, enabled=?, language=?, script=?, category=?, urgency=?, queue=? WHERE id=?",
            (*values, rule_id),
        ).rowcount
        if not updated:
            raise NotFound("That routing rule no longer exists.")
    else:
        db.execute("INSERT INTO routing_rules(name, priority, enabled, language, script, category, urgency, queue) VALUES (?,?,?,?,?,?,?,?)", values)
    _bump_revision(db)
    return f"Saved rule {name}"


def delete_rule(db, rule_id: int | None) -> str:
    if not rule_id or not db.execute("DELETE FROM routing_rules WHERE id = ?", (rule_id,)).rowcount:
        raise NotFound("That routing rule no longer exists.")
    _bump_revision(db)
    return f"Removed rule {rule_id}"
