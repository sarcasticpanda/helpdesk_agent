"""Evaluate labels and routing from the versioned sample dataset and optional independent holdout files."""

from __future__ import annotations

import argparse
import hashlib
import json
import shlex
import sys
from collections import Counter
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path

from app.classification import (
    CATEGORIES,
    URGENCIES,
    Classification,
    Classifier,
    Sample,
    load_sample_rows,
    load_training_extra,
)
from app.routing import select_route
from app.settings import Settings


ROOT = Path(__file__).resolve().parents[1]
WRITING_FORMS = ("English", "Hindi native", "Hinglish", "Bangla native", "Banglish")
EXPECTED_SPLITS = {"train": 72, "validation": 24, "test": 24}
METRICS = ("language", "script", "category", "urgency")
SPLIT_LABELS = {
    "all": "Full sample, including training and validation",
    "validation": "Validation",
    "test": "Held-out test",
}
HOLDOUT_LABELS = {
    "fresh_holdout": "Independent fresh set, written without seeing the training data",
    "tester_tickets": "Bilingual tester tickets",
}

ROUTING_CHECKS = (
    ("English account compromise", "Please secure my account", "My account was hacked.", "security", "urgent"),
    ("Hinglish account compromise", "Please help", "Mera account hack ho gaya.", "security", "urgent"),
    ("Hindi account compromise", "मदद चाहिए", "मेरा खाता हैक हो गया।", "security", "urgent"),
    ("Bangla account compromise", "দয়া করে সাহায্য করুন", "আমার অ্যাকাউন্ট হ্যাক হয়েছে।", "security", "urgent"),
    ("Banglish account compromise", "ektu help korun", "Amar account hack hoye geche.", "security", "urgent"),
    ("Ransomware report", "Files locked", "We found ransomware in our shared directory.", "security", "urgent"),
    ("Ordinary password reset", "Password help", "I forgot my password and need a reset link.", None, None),
    ("Ransomware training request", "Training materials", "Where are the slides from our ransomware training exercise?", None, None),
    ("Undetermined message", "...", "?!", "triage", None),
    ("Request with no problem details", "Question", "Can someone call me back about this?", "triage", None),
    ("Banglish request with no problem details", "somossa", "ekta somossa ache, phone koren", "triage", None),
)


@dataclass(frozen=True)
class Result:
    sample: Sample
    prediction: Classification
    library_language: str | None
    language_without_script: str | None
    queue: str


def writing_form(sample: Sample) -> str:
    if sample.language == "en":
        return "English"
    if sample.language == "hi":
        return "Hinglish" if sample.script == "latin" else "Hindi native"
    return "Banglish" if sample.script == "latin" else "Bangla native"


def load_holdout(path: Path) -> list[Sample]:
    """Labelled JSON Lines written outside the sample plan. Each file is reported as its own section."""
    split = f"holdout:{path.stem}"
    rows = []
    with path.open(encoding="utf-8-sig") as stream:
        for number, line in enumerate((line for line in stream if line.strip()), start=1):
            record = json.loads(line)
            rows.append(Sample(
                sample_id=str(record.get("sample_id") or f"{path.stem}-{number:03d}"), scenario_group=split, split=split,
                subject=record["subject"], body=record["body"], language=record["language"],
                script=record["script"], category=record["category"], urgency=record["urgency"],
            ))
    if not rows:
        raise ValueError(f"{path} has no tickets.")
    SPLIT_LABELS[split] = HOLDOUT_LABELS.get(path.stem, path.stem)
    return rows


def validate_plan(samples: list[Sample]) -> None:
    counts = Counter((writing_form(sample), sample.split) for sample in samples)
    expected = {(form, split): count for form in WRITING_FORMS for split, count in EXPECTED_SPLITS.items()}
    if counts != expected:
        differences = [
            f"{form} {split}: {counts[form, split]}/{count}"
            for (form, split), count in expected.items()
            if counts[form, split] != count
        ]
        raise ValueError("Sample counts differ from the evaluation plan. " + ", ".join(differences))

    for form in WRITING_FORMS:
        rows = [sample for sample in samples if writing_form(sample) == form]
        if set(CATEGORIES) != {sample.category for sample in rows}:
            raise ValueError(f"{form} is missing a category.")
        if set(URGENCIES) != {sample.urgency for sample in rows}:
            raise ValueError(f"{form} is missing an urgency level.")


def rate(count: int, total: int) -> str:
    percentage = f"{count / total:.1%}" if total else "n/a"
    return f"{count}/{total} ({percentage})"


def evaluate_rows(
    classifier: Classifier,
    no_script: Classifier,
    samples: list[Sample],
    threshold: float,
) -> list[Result]:
    results = []
    for sample in samples:
        subject, body = sample.subject, sample.body
        prediction = classifier.predict(subject, body)
        decision = select_route(prediction, subject, body, [], threshold)
        results.append(Result(
            sample, prediction, classifier.library_language(subject, body),
            no_script.predict(subject, body).language, decision.queue,
        ))
    return results


def render_split(results: list[Result], split: str) -> list[str]:
    rows = [
        result for result in results
        if result.sample.split == split or (split == "all" and not result.sample.split.startswith("holdout:"))
    ]
    sections = [("All", rows)]
    sections.extend(
        (name, [row for row in rows if row.sample.language == code])
        for name, code in (("English", "en"), ("Hindi", "hi"), ("Bangla", "bn"))
    )
    sections.extend(
        (form, [row for row in rows if writing_form(row.sample) == form])
        for form in WRITING_FORMS if form != "English"
    )
    lines = [
        f"## {SPLIT_LABELS[split]}", "",
        "| Gold group | Tickets | Language | Script | Category | Urgency | Abstentions L/S/C/U | Triage |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for label, group in sections:
        total = len(group)
        scores = [rate(sum(
            getattr(row.prediction, metric) == getattr(row.sample, metric) for row in group
        ), total) for metric in METRICS]
        abstentions = "/".join(str(sum(
            getattr(row.prediction, metric) in (None, "unknown") for row in group
        )) for metric in METRICS)
        triage = rate(sum(row.queue == "triage" for row in group), total)
        lines.append("| " + " | ".join([label, str(total), *scores, abstentions, triage]) + " |")

    lines.extend([
        "", "### Language comparison", "",
        "| Gold writing form | General language library | Trained without script evidence | Trained with script evidence |",
        "| --- | ---: | ---: | ---: |",
    ])
    for form in WRITING_FORMS:
        group = [row for row in rows if writing_form(row.sample) == form]
        total = len(group)
        scores = [
            rate(sum(row.library_language == row.sample.language for row in group), total),
            rate(sum(row.language_without_script == row.sample.language for row in group), total),
            rate(sum(row.prediction.language == row.sample.language for row in group), total),
        ]
        lines.append("| " + " | ".join([form, *scores]) + " |")
    lines.append("")
    return lines


def render_validation_gates(results: list[Result], selected_gate: float) -> list[str]:
    rows = [row for row in results if row.sample.split == "validation"]
    lines = [
        "## Validation routing thresholds", "",
        "| Confidence gate | Routed without Triage | Category matches among routed | Urgency matches among routed |",
        "| ---: | ---: | ---: | ---: |",
    ]
    for gate in sorted({0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70, selected_gate}):
        routed = []
        for row in rows:
            sample = row.sample
            decision = select_route(row.prediction, sample.subject, sample.body, [], gate)
            if decision.queue != "triage":
                routed.append((sample, decision.effective))
        category = rate(sum(sample.category == pred.category for sample, pred in routed), len(routed))
        urgency = rate(sum(sample.urgency == pred.urgency for sample, pred in routed), len(routed))
        lines.append(f"| {gate:.2f} | {rate(len(routed), len(rows))} | {category} | {urgency} |")
    return [*lines, ""]


def render_routing_checks(classifier: Classifier, threshold: float) -> tuple[list[str], bool]:
    lines = [
        "## Routing checks on fresh messages", "",
        "| Scenario | Expected | Observed queue | Observed urgency | Result |",
        "| --- | --- | --- | --- | --- |",
    ]
    passed_all = True
    for name, subject, body, expected_queue, expected_urgency in ROUTING_CHECKS:
        decision = select_route(classifier.predict(subject, body), subject, body, [], threshold)
        if expected_queue is None:
            expected = "No incident escalation"
            passed = decision.reason != "Account compromise or ransomware report"
        else:
            expected = expected_queue + (f" / {expected_urgency}" if expected_urgency else "")
            passed = decision.queue == expected_queue and (
                expected_urgency is None or decision.effective.urgency == expected_urgency
            )
        passed_all &= passed
        urgency = decision.effective.urgency or "undetermined"
        lines.append(f"| {name} | {expected} | {decision.queue} | {urgency} | {'Pass' if passed else 'Fail'} |")
    return lines, passed_all


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=ROOT / "data" / "tickets.jsonl")
    parser.add_argument("--extra", type=Path, action="append", help="Training-only rows; repeatable (default: the files the app uses)")
    parser.add_argument("--holdout", type=Path, action="append", default=[], help="Labelled JSON Lines reported on its own; repeatable")
    parser.add_argument("--threshold", type=float, default=0.55, help="Confidence threshold for routing")
    parser.add_argument("--split", choices=tuple(SPLIT_LABELS), action="append", help="Report only these splits")
    parser.add_argument("--output", type=Path, help="Write the Markdown report to this path")
    args = parser.parse_args()
    if not 0 <= args.threshold <= 1:
        parser.error("threshold must be in the range [0, 1]")
    try:
        samples = load_sample_rows(args.dataset)
        validate_plan(samples)
        splits = args.split or list(SPLIT_LABELS)
        selected = [sample for sample in samples if "all" in splits or sample.split in splits]
        args.extra = args.extra or list(Settings().training_extra)
        extra_rows = load_training_extra(args.extra, samples)
        for path in args.holdout:
            holdout = load_holdout(path)
            selected.extend(holdout)
            splits.append(holdout[0].split)
        classifier = Classifier(args.dataset, extra=args.extra)
        no_script = Classifier(args.dataset, extra=args.extra, use_script_evidence=False)
        results = evaluate_rows(classifier, no_script, selected, args.threshold)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    digest = hashlib.sha256(args.dataset.read_bytes()).hexdigest()
    extra_notes = [
        f"- Training-only rows: {len(load_sample_rows(path))} from `{path.name}`, SHA-256 `{hashlib.sha256(path.read_bytes()).hexdigest()}`"
        for path in args.extra if path.is_file()
    ] or ["- No training-only rows"]
    holdout_notes = [
        f"- Holdout `{path.as_posix()}` SHA-256 `{hashlib.sha256(path.read_bytes()).hexdigest()}`" for path in args.holdout
    ]
    rerun_command = shlex.join(["python", "-m", "scripts.evaluate", *sys.argv[1:]])
    lines = [
        "# Ticket classification evaluation", "",
        f"- Dataset SHA-256 `{digest}`",
        *extra_notes,
        *holdout_notes,
        f"- Reproduce with `{rerun_command}`",
        f"- scikit-learn {version('scikit-learn')} and py3langid {version('py3langid')}",
        "- Trained on the train split and the extra rows only. Character 2–5-grams, word 1–2-grams for category and urgency, and logistic regression with C=8.",
        f"- Confidence scores are calibrated on the validation split (temperature {classifier.temperatures['category']:.2f} for category, "
        f"{classifier.temperatures['urgency']:.2f} for urgency). Calibration changes confidence, not the predicted label.",
        f"- Routing tests use the default category queues and a confidence gate of {args.threshold:.2f}.",
        "- The assignment target is 95% language accuracy on the full sample. The held-out test estimates performance on unseen synthetic scenarios.",
        "- Evaluating real tickets is necessary to estimate production accuracy.",
        "",
    ]
    for split in splits:
        lines.extend(render_split(results, split))
        if split == "test":
            held_out = [row for row in results if row.sample.split == "test"]
            if sum(row.queue == "triage" for row in held_out) > len(held_out) / 2:
                lines.extend([
                    "Most held-out tickets required agent triage at this confidence gate, limiting automatic routing coverage.",
                    "",
                ])
    if "validation" in splits:
        lines.extend(render_validation_gates(results, args.threshold))
    routing_lines, passed_checks = render_routing_checks(classifier, args.threshold)
    report = "\n".join([*lines, *routing_lines]) + "\n"
    if args.output:
        args.output.write_text(report, encoding="utf-8")
    else:
        print(report, end="")
    return 0 if passed_checks else 1


if __name__ == "__main__":
    raise SystemExit(main())
