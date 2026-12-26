"""Local language, category, and urgency predictions for ticket intake."""

from __future__ import annotations

import csv
import json
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from py3langid.langid import MODEL_FILE, LanguageIdentifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import FunctionTransformer

from . import labels
from .text import word_tokens


LANGUAGES = tuple(labels.LANGUAGES)
SCRIPTS = ("latin", "devanagari", "bengali")  # Writing systems with letters to count; "mixed" and "unknown" are derived.
# Romanised Hindi and Bangla grammar words: pronouns, verb endings and joining words that English doesn't use.
# Code-mixed tickets borrow English nouns ("mera account hack ho gaya, please help"), but these words show which
# language the sentence is built in. Words both languages share, or that are also English ("the", "to", "par"), are left out.
GRAMMAR_WORDS = {
    "hi": frozenset("""mera meri mere mujhe mujhko hai hain tha thi nahi nahin nhi kya kyun kyon ho hua hui hue gaya gayi gaye
        gya raha rahi rahe rha rhi karo karna karne karke krna kr kiya kiye ko se ka ke pe aap apna apni apne hum hamara humara
        kab kaise kahan abhi bhi lekin magar wala wali chahiye kuch koi thoda bahut lagta lagti hota hoti jata jati sakta sakte
        pata kaam chal yeh woh aur toh diya liya hu hoon hun mein""".split()),
    "bn": frozenset("""amar ami amake amader apnar apni apnake hoyeche hoyni hocche hoye hoy korte korchi korechi korlam korle
        korbo korun kintu theke ache achhe nei keno kore holo hobe dite pacchi parchi jonno ekhono ekhon ekta tai bujhte gele
        geche jacche dekhte kichu onek kemon bolchi""".split()),
}
CATEGORIES = tuple(labels.CATEGORIES)
URGENCIES = tuple(labels.URGENCIES)
SPLITS = ("train", "validation", "test")

ADDRESS_OR_URL = re.compile(
    r"https?://[^\s<>]+|www\.[^\s<>]+|[\w.+-]+@[\w.-]+\.[\w.-]+", re.IGNORECASE
)


@dataclass(frozen=True)
class Classification:
    language: str | None
    script: str
    category: str | None
    urgency: str | None
    language_confidence: float
    category_confidence: float
    urgency_confidence: float


@dataclass(frozen=True)
class Sample:
    sample_id: str
    scenario_group: str
    split: str
    subject: str
    body: str
    language: str
    script: str
    category: str
    urgency: str


def load_sample_rows(dataset: Path) -> list[Sample]:
    """Read labelled CSV, JSON, or JSON Lines and reject obvious leakage."""
    with dataset.open(encoding="utf-8-sig", newline="") as stream:
        if dataset.suffix.lower() == ".csv":
            records = list(csv.DictReader(stream))
        elif dataset.suffix.lower() == ".jsonl":
            records = [json.loads(line) for line in stream if line.strip()]
        else:
            records = json.load(stream)

    if not isinstance(records, list):
        raise ValueError("The sample dataset must contain a list of tickets.")

    samples: list[Sample] = []
    sample_ids: set[str] = set()
    ticket_texts: set[tuple[str, str]] = set()
    group_splits: dict[str, str] = {}
    fields = tuple(Sample.__dataclass_fields__)
    allowed_labels = {
        "split": SPLITS,
        "language": LANGUAGES,
        "script": (*SCRIPTS, "mixed"),
        "category": CATEGORIES,
        "urgency": URGENCIES,
    }
    for index, record in enumerate(records, start=1):
        if not isinstance(record, dict) or any(
            not isinstance(record.get(field), str) for field in fields
        ):
            raise ValueError(f"Sample row {index} is missing required text fields.")
        sample = Sample(**{field: record[field] for field in fields})
        for field, values in allowed_labels.items():
            if getattr(sample, field) not in values:
                raise ValueError(f"Sample {sample.sample_id!r} has an invalid {field}.")
        if not sample.sample_id.strip() or not sample.scenario_group.strip():
            raise ValueError(f"Sample row {index} needs an ID and a scenario group.")
        if sample.sample_id in sample_ids:
            raise ValueError(f"Duplicate sample ID {sample.sample_id!r}.")

        ticket_text = (_normalized(sample.subject), _normalized(sample.body))
        if not any(ticket_text) or ticket_text in ticket_texts:
            raise ValueError(f"Sample {sample.sample_id!r} has blank or duplicate text.")
        if group_splits.setdefault(sample.scenario_group, sample.split) != sample.split:
            raise ValueError(f"Scenario {sample.scenario_group!r} crosses splits.")

        samples.append(sample)
        sample_ids.add(sample.sample_id)
        ticket_texts.add(ticket_text)
    return samples


def load_training_extra(paths: Sequence[Path], samples: list[Sample]) -> list[Sample]:
    """Training-only rows from other files. Missing files are skipped. Rows must not repeat a scenario or text."""
    groups = {sample.scenario_group for sample in samples}
    texts = {(_normalized(sample.subject), _normalized(sample.body)) for sample in samples}
    extra: list[Sample] = []
    for path in paths:
        if not Path(path).is_file():
            continue
        rows = load_sample_rows(Path(path))
        for sample in rows:
            if sample.split != "train":
                raise ValueError(f"Extra training row {sample.sample_id!r} must use the train split.")
            if sample.scenario_group in groups or (_normalized(sample.subject), _normalized(sample.body)) in texts:
                raise ValueError(f"Extra training row {sample.sample_id!r} repeats a scenario or text from another file.")
        groups.update(sample.scenario_group for sample in rows)
        texts.update((_normalized(sample.subject), _normalized(sample.body)) for sample in rows)
        extra.extend(rows)
    return extra


def _normalized(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text.casefold()).split())


def _ticket_text(subject: str, body: str) -> str:
    return _normalized(ADDRESS_OR_URL.sub(" ", f"{subject}\n{body}"))


def _script_counts(text: str) -> dict[str, int]:
    counts = dict.fromkeys(SCRIPTS, 0)
    for character in text:
        if character.isalpha():
            script = unicodedata.name(character, "").partition(" ")[0].lower()
            if script in counts:
                counts[script] += 1
    return counts


def detect_script(subject: str, body: str = "") -> str:
    """Find the writing system from letters, ignoring address and URL text."""
    text = ADDRESS_OR_URL.sub(" ", f"{subject}\n{body}")
    present = [script for script, count in _script_counts(text).items() if count]
    if not present:
        return "unknown"
    return present[0] if len(present) == 1 else "mixed"


_word_tokens = word_tokens


# Words that say nothing about what the problem is, in the five writing forms. A ticket made only of these
# ("Please help", "Can someone call me back?", "ekta somossa ache, phone koren") gives the model nothing to
# route on, yet calibrated scores can still look confident, so routing sends it to Triage.
GENERIC_WORDS = frozenset(unicodedata.normalize("NFC", word) for word in """
a an the i me my we our you your this that it is are was be am to of for in on at with about from by and or but so
please pls plz kindly help hello hi hey dear sir madam team support someone somebody anyone can could would will
need want get call back phone contact question query issue problem asap urgent urgently now immediately today soon
thanks thank regards ok okay what why how when where who any some there here do does did have has had not no yes
just also very still again ticket tickets tiket number reply update status message msg
mera meri mere mujhe hum humein aap aapka koi kuch kya hai hain ho tha thi kar karo kijiye karein karna bhai yaar
jaldi abhi turant madad baat samasya dikkat sawal ek ye yeh woh wo nahi na bhi aur ko ka ki ke se mein me par pe
ami amar amake amra amader apni apnar ekta ekti kichu keno ache achhe hobe korun koren korben kore din den dada apu
sahajjo shahajjo kotha somossa shomossa proshno ekhoni ekhuni taratari ar o nai e te ta ektu
मैं मेरा मेरी मेरे मुझे हम हमें आप आपका कोई कुछ क्या है हैं हो था थी कर करो कीजिए करें करना कृपया भाई जल्दी अभी
तुरंत मदद कॉल फोन फ़ोन बात समस्या दिक्कत परेशानी सवाल एक यह ये वह वो नहीं न भी और को का की के से में पर नमस्ते
धन्यवाद टिकट नंबर जवाब
আমি আমার আমাকে আমরা আমাদের আপনি আপনার একটা একটি কিছু কী কি কেন আছে হবে করুন করেন করবেন করে দিন প্লিজ দয়া
সাহায্য ফোন কল কথা সমস্যা প্রশ্ন এখনই তাড়াতাড়ি আর ও না নেই এ তে টা নমস্কার ধন্যবাদ একটু টিকিট নম্বর উত্তর
""".split())


def has_problem_words(subject: str, body: str) -> bool:
    """True when the ticket says something about the problem beyond greetings, requests for help, and numbers."""
    return any(not token.isdigit() and token not in GENERIC_WORDS for token in _word_tokens(_ticket_text(subject, body)))


def _character_features() -> TfidfVectorizer:
    return TfidfVectorizer(
        analyzer="char_wb", ngram_range=(2, 5), lowercase=False, sublinear_tf=True
    )


def _label_model() -> LogisticRegression:
    model = LogisticRegression(solver="lbfgs", max_iter=500)
    if "alpha" in model.get_params():
        return model.set_params(alpha=0.125)
    return model.set_params(C=8)


TEMPERATURES = np.round(np.arange(0.1, 3.01, 0.05), 2)


def _probabilities(model: LogisticRegression, features, temperature: float = 1.0) -> np.ndarray:
    """Class probabilities with the logits divided by a temperature (1.0 leaves them unchanged)."""
    scores = np.asarray(model.decision_function(features), dtype=float)
    if scores.ndim == 1:  # two classes: one logit for the second class
        scores = np.column_stack([np.zeros_like(scores), scores])
    scores = scores / temperature
    scores -= scores.max(axis=1, keepdims=True)
    exponents = np.exp(scores)
    return exponents / exponents.sum(axis=1, keepdims=True)


def fit_temperature(model: LogisticRegression, features, labels_: list[str]) -> float:
    """Temperature that best fits held-out rows (lowest log loss), so a score of 0.6 means right about 60% of the time.
    Labels the model never saw in training are skipped."""
    index = {label: position for position, label in enumerate(model.classes_)}
    rows = [position for position, label in enumerate(labels_) if label in index]
    if len(rows) < 10:
        return 1.0
    targets = np.array([index[labels_[position]] for position in rows])
    subset = features[rows]
    losses = [
        -np.log(_probabilities(model, subset, temperature)[np.arange(len(rows)), targets] + 1e-12).mean()
        for temperature in TEMPERATURES
    ]
    return float(TEMPERATURES[int(np.argmin(losses))])


class Classifier:
    """Fit on the training split plus optional training-only rows, and calibrate scores on the validation split.
    The caller decides whether to act on scores."""

    def __init__(
        self, dataset: Path, *, extra: Sequence[Path] = (), use_script_evidence: bool = True, calibrate: bool = True,
    ):
        self._identifier: LanguageIdentifier | None = None
        self._language: Pipeline | None = None
        self._category: LogisticRegression | None = None
        self._urgency: LogisticRegression | None = None
        self._intent_features: FeatureUnion | None = None
        self._use_script_evidence = use_script_evidence
        self.temperatures = {"category": 1.0, "urgency": 1.0}

        try:
            samples = load_sample_rows(Path(dataset))
        except FileNotFoundError:
            return

        training = [sample for sample in samples if sample.split == "train"] + load_training_extra(extra, samples)
        texts = [_ticket_text(sample.subject, sample.body) for sample in training]
        if not any(texts):
            return

        languages = [sample.language for sample in training]
        if len(set(languages)) >= 2:
            self._identifier = LanguageIdentifier.from_model_file(MODEL_FILE, norm_probs=True)
            language_features = FeatureUnion([
                ("characters", _character_features()),
                ("evidence", FunctionTransformer(self._language_evidence)),
            ])
            self._language = Pipeline(
                [
                    ("features", language_features),
                    ("labels", _label_model()),
                ]
            ).fit(texts, languages)

        categories = [sample.category for sample in training]
        urgencies = [sample.urgency for sample in training]
        if len(set(categories)) < 2 and len(set(urgencies)) < 2:
            return

        self._intent_features = FeatureUnion([
            ("characters", _character_features()),
            ("words", TfidfVectorizer(
                tokenizer=_word_tokens, token_pattern=None, ngram_range=(1, 2),
                lowercase=False, sublinear_tf=True,
            )),
        ])
        features = self._intent_features.fit_transform(texts)
        if len(set(categories)) >= 2:
            self._category = _label_model().fit(features, categories)
        if len(set(urgencies)) >= 2:
            self._urgency = _label_model().fit(features, urgencies)

        # Calibrate on validation rows: the training rows are fit too closely to say how sure the model should be.
        validation = [sample for sample in samples if sample.split == "validation"]
        if calibrate and validation:
            held_out = self._intent_features.transform([_ticket_text(sample.subject, sample.body) for sample in validation])
            for key, model in (("category", self._category), ("urgency", self._urgency)):
                if model is not None:
                    self.temperatures[key] = fit_temperature(model, held_out, [getattr(sample, key) for sample in validation])

    @property
    def ready(self) -> bool:
        """True when language, category and urgency models were all trained."""
        return None not in (self._language, self._category, self._urgency)

    def _language_evidence(self, texts: list[str]) -> list[list[float]]:
        features = []
        for text in texts:
            scores = dict(self._identifier.rank(text)) if self._identifier else {}
            evidence = [0.4 * scores.get(language, 0.0) for language in LANGUAGES]
            tokens = _word_tokens(text) or [""]
            evidence.extend(1.5 * sum(token in GRAMMAR_WORDS[language] for token in tokens) / len(tokens) for language in GRAMMAR_WORDS)
            if self._use_script_evidence:
                counts = _script_counts(text)
                total = sum(counts.values()) or 1
                evidence.extend(1.5 * counts[script] / total for script in SCRIPTS)
            features.append(evidence)
        return features

    @staticmethod
    def _top(model, inputs, temperature: float | None = None) -> tuple[str | None, float]:
        if model is None:
            return None, 0.0
        if temperature is None:
            probabilities = model.predict_proba(inputs)[0]
        else:
            probabilities = _probabilities(model, inputs, temperature)[0]
        index = probabilities.argmax()
        return str(model.classes_[index]), float(probabilities[index])

    def library_language(self, subject: str, body: str) -> str | None:
        """Return the general-purpose library's top label for comparison."""
        text = _ticket_text(subject, body)
        if self._identifier and text:
            label, _ = self._identifier.classify(text)
            return label if label in LANGUAGES else None
        return None

    def predict(self, subject: str, body: str) -> Classification:
        script = detect_script(subject, body)
        if script == "unknown":
            return Classification(None, script, None, None, 0.0, 0.0, 0.0)

        text = _ticket_text(subject, body)
        language, language_confidence = self._top(self._language, [text])
        category, category_confidence = None, 0.0
        urgency, urgency_confidence = None, 0.0
        if self._intent_features is not None:
            intent = self._intent_features.transform([text])
            if intent.nnz:
                category, category_confidence = self._top(self._category, intent, self.temperatures["category"])
                urgency, urgency_confidence = self._top(self._urgency, intent, self.temperatures["urgency"])
        return Classification(
            language, script, category, urgency,
            language_confidence, category_confidence, urgency_confidence,
        )
