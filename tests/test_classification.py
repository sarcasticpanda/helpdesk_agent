import json

import pytest

from app.classification import Classifier, detect_script, load_sample_rows
from app.settings import Settings


def sample(sample_id, body, language, category, urgency, *, split="train", group=None):
    return {
        "sample_id": sample_id,
        "scenario_group": group or sample_id,
        "split": split,
        "subject": "",
        "body": body,
        "language": language,
        "script": detect_script(body),
        "category": category,
        "urgency": urgency,
    }


def write_samples(path, rows):
    path.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows), encoding="utf-8")


@pytest.mark.parametrize(("subject", "body", "expected"), [
    ("Rechnung", "récu – 42", "latin"),
    ("मेरा खाता", "मदद चाहिए।", "devanagari"),
    ("অ্যাকাউন্ট", "সাহায্য দরকার।", "bengali"),
    ("अकाउंट", "password reset चाहिए", "mixed"),
    ("পেমেন্ট", "refund চাই", "mixed"),
    ("मदद चाहिए", "support@example.test https://example.test/abc", "devanagari"),
    ("🙂 123", "https://example.test/test", "unknown"),
])
def test_script_ignores_nonlinguistic_content(subject, body, expected):
    assert detect_script(subject, body) == expected


def test_missing_samples_preserve_script_and_abstain(tmp_path):
    prediction = Classifier(tmp_path / "missing.jsonl").predict("সাহায্য চাই", "সাড়া দিন")
    assert prediction.script == "bengali"
    assert (prediction.language, prediction.category, prediction.urgency) == (None, None, None)
    assert (prediction.language_confidence, prediction.category_confidence, prediction.urgency_confidence) == (0, 0, 0)
    assert not Classifier(tmp_path / "missing.jsonl").ready


def test_training_ignores_heldout_labels_and_accepts_a_typo(tmp_path):
    dataset = tmp_path / "tickets.jsonl"
    training = [
        sample("en1", "The duplicate card charge needs a refund", "en", "billing", "normal"),
        sample("en2", "Request a refund for duplicate payment charge", "en", "billing", "normal"),
        sample("hi1", "mera passwrd abhi turant badal do", "hi", "account", "urgent"),
        sample("hi2", "mera password abhi badalna hai turant", "hi", "account", "urgent"),
        sample("bn1", "amar password bodlate hobe ekhon", "bn", "account", "urgent"),
        sample("bn2", "amar password ekhoni reset korte hobe", "bn", "account", "urgent"),
    ]
    heldout = sample("test", "amar passwrd ekhon reset korte hobe", "en", "security", "high", split="test")
    write_samples(dataset, [*training, heldout])

    classifier = Classifier(dataset)
    assert classifier.ready
    expected = classifier.predict("", heldout["body"])
    assert expected.script == "latin"
    assert (expected.language, expected.category, expected.urgency) == ("bn", "account", "urgent")
    for score in (expected.language_confidence, expected.category_confidence, expected.urgency_confidence):
        assert 0.0 < score <= 1.0

    write_samples(dataset, training)
    assert Classifier(dataset).predict("", heldout["body"]) == expected


def test_group_cannot_cross_splits(tmp_path):
    dataset = tmp_path / "tickets.jsonl"
    write_samples(dataset, [
        sample("a", "Please return the duplicate payment", "en", "billing", "normal", group="same"),
        sample("b", "Please refund me for the extra charge", "en", "billing", "normal", split="test", group="same"),
    ])

    with pytest.raises(ValueError, match="crosses splits"):
        load_sample_rows(dataset)


@pytest.fixture(scope="module")
def trained():
    settings = Settings.load()
    return Classifier(settings.samples, extra=settings.training_extra)


@pytest.mark.parametrize("subject", ["", "help", "Account hacked", "Please help", "Login problem"])
def test_code_mixed_hinglish_reads_as_hindi_whatever_the_english_subject(trained, subject):
    # The README walkthrough message: Hindi grammar with English nouns. It must not read as English.
    result = trained.predict(subject, "mera account hack ho gaya, please help")
    assert (result.language, result.script) == ("hi", "latin")
    assert result.language_confidence >= 0.55


@pytest.mark.parametrize(("subject", "body", "language"), [
    ("hacked", "my account was hacked, please help", "en"),
    ("Office in Ho Chi Minh", "Our Ho Chi Minh office printer is broken since Monday", "en"),
    ("refund", "amar taka kete geche kintu order hoyni", "bn"),
    ("search thoda slow h", "customer list me search karne pe 4-5 sec lagta h. kaam chal raha h", "hi"),
])
def test_grammar_words_do_not_pull_other_messages_off_course(trained, subject, body, language):
    assert trained.predict(subject, body).language == language
