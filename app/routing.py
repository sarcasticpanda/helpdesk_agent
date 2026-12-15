import re
import unicodedata
from dataclasses import dataclass, replace

from .classification import Classification


CATEGORIES = {
    "billing": "Billing",
    "technical": "Technical",
    "security": "Security incident",
    "account": "Account",
    "other": "Other",
}
QUEUES = {
    "triage": "Triage",
    "security": "Security",
    "billing": "Billing",
    "technical": "Technical",
    "account": "Account",
    "general": "General",
}
LANGUAGES = {"en": "English", "hi": "Hindi", "bn": "Bangla"}
SCRIPTS = {"latin": "Latin", "devanagari": "Devanagari", "bengali": "Bengali", "mixed": "Mixed", "unknown": "Uncertain"}
URGENCIES = {"normal": "Normal", "high": "High", "urgent": "Urgent"}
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
