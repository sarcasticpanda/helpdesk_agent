import re
import unicodedata
from dataclasses import dataclass, replace

from .classification import Classification, has_problem_words
from .errors import Invalid, NotFound
from .labels import CATEGORIES, LANGUAGES, LABELS, QUEUES, SCRIPTS, URGENCIES  # noqa: F401 (re-exported)


DEFAULT_QUEUES = {"billing": "billing", "technical": "technical", "security": "security", "account": "account", "other": "general"}
MATCH_FIELDS = ("language", "script", "category", "urgency")


def _pattern(source: str) -> re.Pattern:
    """Compile after NFKC so patterns match the normalised ticket text (for example Bengali য় and Devanagari ज़)."""
    return re.compile(unicodedata.normalize("NFKC", source), re.IGNORECASE)


# Words people use for "my account", including short forms (acc, a/c, id) and Hindi and Bangla spellings,
# plus the email, social and payment accounts customers also call "my account".
ACCOUNT_TERM = (
    r"(?:\b(?:accounts?|acounts?|accnt|acct|acc|a/c|ids?|login(?:\s+id)?|profile|khata|khate|akaunt|ekaunt"
    r"|e-?mail|mail\s*id|g-?mail|yahoo|outlook|hotmail|facebook|fb|instagram|insta|whats\s*app|twitter|linkedin|telegram"
    r"|snapchat|upi|paytm|phone\s*pe|gpay|google\s+pay|net\s*banking|wallet)\b"
    r"|खाता|खाते|अकाउंट|एकाउंट|अकॉउंट|आईडी|आइडी|प्रोफ़?ाइल|ईमेल|जीमेल|फ़?ेसबुक|इंस्टाग्राम|व्हाट्स\s?[एऐ]प"
    r"|লগইন|অ্যাকাউন্ট|একাউন্ট|এ্যাকাউন্ট|আইডি|প্রোফাইল|ইমেইল|ইমেল|জিমেইল|ফেসবুক|ইনস্টাগ্রাম|হোয়াটসঅ্যাপ)"
)
# Devices and sites. People also say "hack" about these for tips and tricks ("a life hack for my phone"),
# so they count only next to a finished compromise (HACKED), not the bare word.
DEVICE_TERM = (
    r"(?:\b(?:phones?|mobiles?|laptops?|computers?|pcs?|systems?|servers?|websites?|site|devices?)\b"
    r"|फ़?ोन|मोबाइल|लैपटॉप|कंप्यूटर|वेबसाइट|ফোন|মোবাইল|ল্যাপটপ|কম্পিউটার|ওয়েবসাইট)"
)
# Taking an account over: hacked (and common misspellings), compromised, taken over, captured.
COMPROMISE_TERM = (
    r"(?:\b(?:hack(?:ed|d|ing|er)?|hak|compromis(?:ed|e)|taken\s+over|took\s+over|hijack(?:ed)?|kabz?j?a|dokhol"
    r"|control\s+niye\s+ni\w*|niye\s+ni(?:se|yeche|lo))\b"
    r"|हैक|हेक|कब्ज़?ा|हाईजैक|হ্যাক|হেক|দখল|নিয়ন্ত্রণ)"
)
RANSOMWARE = r"(?:\bransome?[\s-]?w[ae]re?s?\b|र[ैे](?:ं|न|ंन)्?सम\s?वे[यअ]र|(?:র\u200d?্যা|রে|রা)ন্?সা?মওয়(?:্যা|া)র)"
# A compromise that has happened: "hacked", "hack ho gaya", "hack kar liya", "hack hoye geche", "हैक हो गया", "হ্যাক হয়েছে".
# "hack karna", "hack karne ka tarika" and "হ্যাক শিখতে" are about doing it, so they don't count.
HACKED = (
    r"(?:\b(?:hacked|hackd|compromised|hijacked|taken\s+over|took\s+over"
    r"|(?:hack|hak)\s*(?:ho\s*(?:gay[aie]|gy[ai]|chuk[ai])|hu[ai]|hoy?e\s*(?:geche|gese|gechi|gelo|gelam)|hoy(?:eche|echi|ise|se)|hoise|hoisi"
    r"|(?:kar|kr)\s*(?:liya|lia|li|diya|dia|di)|kor(?:se|eche|e\s*(?:dise|diyeche|niyeche|nise|felse))))\b"
    r"|हैक\s+(?:हो\s*(?:गया|गई|गयी|गए|चुका|चुकी)|हुआ|हुई|कर\s*(?:लिया|दिया|ली|दी)|किया)"
    r"|হ্যাক(?:ড|\s+হয়ে\s*(?:গেছে|গেছি|গেল|গেলাম)|\s+হয়েছে|\s+হয়েছি|\s+হইছে|\s+করেছে|\s+করে\s*(?:দিয়েছে|ফেলেছে|নিয়েছে)))"
)
# The writer says they themselves were hacked, without naming an account: "I think I have been hacked".
SELF_HACKED = (
    r"(?:\b(?:i|we)(?:'ve|'m|\s+have|\s+had|\s+am|\s+was|\s+were|\s+got|\s+think\s+(?:i|we)(?:'ve|\s+have|\s+was|\s+got)?)+"
    r"(?:\s+been|\s+just)*\s+(?:hacked|compromised)\b"
    r"|\b(?:main|mai|mein|hum|ami|amra)\s+(?:bhi\s+)?(?:hack|hak)\s*(?:ho\s*(?:gay[aie]|gy[ai]|chuk[ai])|hu[ai]|hoy?e\s*(?:gechi|gelam)|hoyechi|hoisi)\b"
    r"|\b(?:mujhe|hume|humein|amake|amader)\s+(?:bhi\s+|ke\s+)?(?:hack|hak)\s*(?:(?:kar|kr)\s*(?:liya|lia|li|diya|dia|di)"
    r"|kor(?:se|eche|e\s*(?:dise|diyeche|felse)))\b"
    r"|(?:मैं|हम)\s+(?:भी\s+)?हैक\s+(?:हो\s*(?:गया|गई|गयी|गए|चुका|चुकी)|हुआ|हुई)|(?:मुझे|हमें)\s+(?:भी\s+)?हैक\s+(?:कर\s*(?:लिया|दिया|ली|दी)|किया)"
    r"|(?:আমি|আমরা)\s+হ্যাক(?:ড|\s+হয়ে\s*(?:গেছি|গেলাম)|\s+হয়েছি)|(?:আমাকে|আমাদের(?:কে)?)\s+হ্যাক\s+কর(?:েছে|ে\s*(?:দিয়েছে|ফেলেছে)))"
)
# Someone got into an account without permission, described without the word "hacked".
UNAUTHORISED = r"(?:\bunauthori[sz]ed\s+(?:login|log[\s-]?in|access|sign[\s-]?in)\b|अनधिकृत\s+(?:लॉगिन|पहुंच|एक्सेस)|অননুমোদিত\s+(?:লগইন|প্রবেশ|অ্যাক্সেস))"
# "hacked!! my email account" and "Hacked? My account." name the account after a "!" or "?", so only a full stop,
# danda or new line breaks a hack report. Questions and denials are checked per sentence (see ``is_security_incident``).
GAP = r"[^.\n।]"
INCIDENT = _pattern(
    rf"{ACCOUNT_TERM}{GAP}{{0,30}}{COMPROMISE_TERM}|{COMPROMISE_TERM}{GAP}{{0,30}}{ACCOUNT_TERM}|{RANSOMWARE}|{SELF_HACKED}"
    rf"|{DEVICE_TERM}{GAP}{{0,30}}{HACKED}|{HACKED}{GAP}{{0,30}}{DEVICE_TERM}"
    rf"|{UNAUTHORISED}{GAP}{{0,40}}{ACCOUNT_TERM}|{ACCOUNT_TERM}{GAP}{{0,40}}{UNAUTHORISED}"
)
# Someone else changed the password or recovery details, described without the word "hacked".
SOMEONE = r"(?:\b(?:someone|somebody|kisi\s*ne|koi\s+aur|onno\s+keu|keu|hacker)\b|किसी\s*ने|कोई\s+और|हैकर|কেউ|হ্যাকার)"
CREDENTIAL = r"(?:\b(?:password|passcode|pin|recovery\s+(?:e-?mail|mail|phone|number)|e-?mail|otp)\b|पासवर्ड|ईमेल|পাসওয়ার্ড|ইমেইল|ইমেল)"
CHANGED = (
    r"(?:\b(?:changed|is\s+changing|badal\s*(?:diya|di|dia|raha|rha|rhe)|change\s*(?:kar|kr)\s*(?:diya|di|dia|raha|rha|rhe)"
    r"|bodl[ae]\s*(?:dise|diyeche|disse|dicche|felse)|change\s*kore\s*(?:dise|diyeche|dicche|felse|felche))\b"
    r"|बदल\s*(?:दिया|दी|रहा|रहे)|बदले?\s+दिए|বদলে\s*দি\S*|বদলে\s*ফেল\S*)"
)
SOMEONE_ELSE = r"(?:\b(?:some(?:one|body)\s+else|koi\s+aur|kisi\s+aur|onno\s+keu|stranger)\b|कोई\s+और|किसी\s+और|অন্য\s+কেউ|অপরিচিত\s+কেউ)"
USING = r"(?:\b(?:using|uses|logged\s+in(?:to)?|logging\s+in|login\s+(?:kar|kr|kor)\w*|use\s+(?:kar|kr|kor)\w*|chala\s+raha)\b|चला\s+रहा|लॉगिन\s+कर|লগইন\s+কর|ব্যবহার\s+কর|ঢুক)"
# A takeover stays inside one sentence, so "Can someone help? I changed my password" is not someone else changing it.
SAME = r"[^.!?\n।]"
TAKEOVER = _pattern(
    rf"{SOMEONE}{SAME}{{0,80}}{CREDENTIAL}{SAME}{{0,40}}{CHANGED}|{SOMEONE}{SAME}{{0,80}}{CHANGED}{SAME}{{0,40}}{CREDENTIAL}"
    # The password comes first: "mera password kisi ne badal diya", "My password was changed by someone".
    rf"|{CREDENTIAL}{SAME}{{0,40}}{SOMEONE}{SAME}{{0,40}}{CHANGED}|{CREDENTIAL}{SAME}{{0,40}}{CHANGED}{SAME}{{0,20}}\bby\s+{SOMEONE}"
    rf"|{SOMEONE_ELSE}{SAME}{{0,40}}{USING}{SAME}{{0,40}}{ACCOUNT_TERM}|{SOMEONE_ELSE}{SAME}{{0,40}}{ACCOUNT_TERM}{SAME}{{0,40}}{USING}"
)
# Files encrypted together with a payment demand is ransomware even when the word itself is missing.
ENCRYPTED = _pattern(r"\bencrypt\w*|\.lock(?:ed|bit)\b|\block\s*bit\b|एन्?क्रिप्ट|এনক্রিপ্ট")
RANSOM_DEMAND = _pattern(
    r"\b(?:ransom|bitcoin|btc|crypto|decrypt\w*|taka\s+cha\w*|paise?\s+maa?ng\w*)\b|फिरौती|पैसे\s+मा[ँं]?ग|মুক্তিপণ|টাকা\s+চা"
)
# Questions, training and denials are not incidents, unless the same ticket shows harm happening.
EDUCATIONAL = _pattern(
    # "What is this?" and "ye kya hai?" are surprise, not a question about the topic.
    r"\b(?:what\s+is(?!\s+(?:this|that|happening|going\s+on)\b)|what\s+if|how\s+(?:to|do\s+(?:i|we|you)|can\s+(?:i|we|you))\s+(?:prevent|protect|avoid|stop|stay\s+safe|secure)"
    r"|ways?\s+to\s+(?:prevent|protect|avoid)|prevention\s+tips|best\s+practices|awareness|training|workshop|simulation|practice\s+example"
    r"|drill|(?:get|be)\s+hacked\s+if|(?<!\bye\s)(?<!\byeh\s)kya\s+(?:hai|hota)(?!\s+(?:ye|yeh|yah)\b)|kaise\s+bach\w*|se\s+bach\w*|bachne|ja+nkari|sikha\w*|kivabe\s+(?:bach|theka)\w*"
    r"|bachar\s+upay|theke\s+bach\w*|ki\s+jinish|ki\s*\?)"
    r"|क्या\s+है|कैसे\s+बच|से\s+बच|बचने|बचाव|जानकारी|ट्रेनिंग|प्रशिक्षण|सिखा|কী\s+জিনিস|কী\s*\?|ক[িী]ভাবে\s+(?:ঠেকা|বাঁচ)"
    r"|বাঁচার\s+উপায়|থেকে\s+বাঁচ|প্রশিক্ষণ|ট্রেনিং|সচেতন"
)
DENIAL = _pattern(
    r"\b(?:(?:not|never)\s+(?:been\s+)?(?:hacked|compromised)|(?:wasn'?t|isn'?t|hasn'?t\s+been)\s+(?:hacked|compromised)|no\s+ransomware"
    r"|hack\s*(?:nahi|nahin|nhi|na)\s*(?:hua|hui|hoga|kiya|ki)?|hack\s*(?:hoy\s*ni|hoyni|hoy\s*nai|hoini)"
    r"|nothing\s+(?:has\s+)?happened|kuch\s+nahi\s+hua|kichu\s+(?:hoy\s*nai|hoyni)|just\s+asking|no\s+problem\s+(?:yet|now|right\s+now)"
    r"|abhi\s+koi\s+problem\s+nahi)"
    r"|हैक\s*नहीं|कुछ\s+नहीं\s+हुआ|হ্যাক\s*(?:হয়নি|হয়\s*নি|হয়\s*নাই)|কিছু\s+হয়নি"
)
HARM = _pattern(
    r"\b(?:encrypt\w*|ransom\s+note|bitcoin|btc|locked\s+out|can(?:no|')?t\s+(?:log|sign)\s*in|still\s+logged\s+in|ekhono|abhi\s+bhi"
    r"|dhukte\s+par(?:chi|tesi|ci)\s+na|login\s+nahi\s+ho)\b|फिरौती|মুক্তিপণ|अभी\s+भी|এখনো|এনক্রিপ্ট|एन्?क्रिप्ट"
)


@dataclass(frozen=True)
class Decision:
    queue: str
    reason: str
    effective: Classification


SENTENCE_END = re.compile(r"[.!?\n।]+")


def _sentences(text: str, start: int, end: int) -> str:
    """The sentences a match touches, with their closing marks. An earlier "What is this?" or "Training starts Monday!"
    is its own sentence, so it doesn't turn the report after it into a question."""
    before = [mark.end() for mark in SENTENCE_END.finditer(text, 0, start)]
    after = SENTENCE_END.search(text, end)
    return text[before[-1] if before else 0:after.end() if after else len(text)]


def is_security_incident(subject: str, body: str) -> bool:
    """A hacked or taken-over account, or ransomware, in any of the five writing forms."""
    text = unicodedata.normalize("NFKC", f"{subject}\n{body}")
    reported = any(
        not EDUCATIONAL.search(context) and not DENIAL.search(context)
        for pattern in (INCIDENT, TAKEOVER) for match in pattern.finditer(text)
        for context in (_sentences(text, match.start(), match.end()),)
    )
    if not reported and not (ENCRYPTED.search(text) and RANSOM_DEMAND.search(text)):
        return False
    return not ((EDUCATIONAL.search(text) or DENIAL.search(text)) and not HARM.search(text))


def select_route(prediction: Classification, subject: str, body: str, rules: list[dict], threshold: float) -> Decision:
    if is_security_incident(subject, body):
        return Decision("security", "Account compromise or ransomware report", replace(prediction, category="security", urgency="urgent"))
    if not has_problem_words(subject, body):
        # With no problem described, a category or urgency is a guess (the model reads "please help" as urgent),
        # so Triage sees them as uncertain and the first reply gets the normal target.
        return Decision("triage", "Review needed: the message does not describe the problem yet",
                        replace(prediction, category=None, urgency=None))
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


class RuleError(Invalid):
    """A rule form problem about one field, so the page can point at that field."""

    def __init__(self, message: str, field: str | None = None):
        super().__init__(message)
        self.field = field


def save_rule(db, rule_id: int | None, name: str, priority: int | None, enabled: bool, filters: dict, queue: str) -> str:
    name = " ".join(name.split())
    if not name or len(name) > 70:
        raise RuleError("Enter a rule name of up to 70 characters.", "name")
    if priority is None or not 0 <= priority <= 9999:
        raise RuleError("Enter a priority from 0 to 9,999.", "priority")
    if queue not in QUEUES:
        raise RuleError("Choose a destination queue. It is the team that gets the matching tickets.", "queue")
    if set(filters) != set(MATCH_FIELDS) or any(value and value not in LABELS[key] for key, value in filters.items()):
        raise RuleError("Choose a valid condition for each field.")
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
