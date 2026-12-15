"""Local language, category, and urgency predictions for ticket intake."""

from __future__ import annotations

import csv
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from py3langid.langid import MODEL_FILE, LanguageIdentifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import FunctionTransformer

from . import labels


LANGUAGES = tuple(labels.LANGUAGES)
SCRIPTS = ("latin", "devanagari", "bengali")  # Writing systems with letters to count; "mixed" and "unknown" are derived.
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


def _word_tokens(text: str) -> list[str]:
    # Python's usual word regex splits vowel signs from Indic letters.
    tokens: list[str] = []
    token: list[str] = []
    for character in text:
        kind = unicodedata.category(character)[0]
        if kind in ("L", "N") or (kind == "M" and token):
            token.append(character)
        elif token:
            tokens.append("".join(token))
            token.clear()
    if token:
        tokens.append("".join(token))
    return tokens


def _character_features() -> TfidfVectorizer:
    return TfidfVectorizer(
        analyzer="char_wb", ngram_range=(2, 5), lowercase=False, sublinear_tf=True
    )


def _label_model() -> LogisticRegression:
    model = LogisticRegression(solver="lbfgs", max_iter=500)
    if "alpha" in model.get_params():
        return model.set_params(alpha=0.125)
    return model.set_params(C=8)


class Classifier:
    """Fit on the training split. The caller decides whether to act on scores."""

    def __init__(self, dataset: Path, *, use_script_evidence: bool = True):
        self._identifier: LanguageIdentifier | None = None
        self._language: Pipeline | None = None
        self._category: LogisticRegression | None = None
        self._urgency: LogisticRegression | None = None
        self._intent_features: FeatureUnion | None = None
        self._use_script_evidence = use_script_evidence

        try:
            samples = load_sample_rows(Path(dataset))
        except FileNotFoundError:
            return

        training = [sample for sample in samples if sample.split == "train"]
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

    def _language_evidence(self, texts: list[str]) -> list[list[float]]:
        features = []
        for text in texts:
            scores = dict(self._identifier.rank(text)) if self._identifier else {}
            evidence = [0.4 * scores.get(language, 0.0) for language in LANGUAGES]
            if self._use_script_evidence:
                counts = _script_counts(text)
                total = sum(counts.values()) or 1
                evidence.extend(1.5 * counts[script] / total for script in SCRIPTS)
            features.append(evidence)
        return features

    @staticmethod
    def _top(model, inputs) -> tuple[str | None, float]:
        if model is None:
            return None, 0.0
        probabilities = model.predict_proba(inputs)[0]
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
                category, category_confidence = self._top(self._category, intent)
                urgency, urgency_confidence = self._top(self._urgency, intent)
        return Classification(
            language, script, category, urgency,
            language_confidence, category_confidence, urgency_confidence,
        )
