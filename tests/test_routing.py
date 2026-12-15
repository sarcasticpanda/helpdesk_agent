import pytest

from app.classification import Classification
from app.routing import is_security_incident, select_route


@pytest.mark.parametrize("message", [
    "mera acount hack ho gaya",
    "amar account hackd hoye geche",
    "আমার অ্যাকাউন্ট হ্যাক হয়েছে",
    "मेरा अकाउंट हैक हो गया",
    "Ransomware encrypted our files",
])
def test_clear_security_reports_escalate_before_low_confidence(message):
    unknown = Classification(None, "unknown", None, None, 0, 0, 0)
    result = select_route(unknown, "Help", message, [], 0.45)
    assert (result.queue, result.effective.category, result.effective.urgency) == ("security", "security", "urgent")


@pytest.mark.parametrize("message", [
    "What is ransomware?",
    "Our ransomware awareness training is tomorrow.",
    "My acount was not hacked. I forgot my password.",
    "Regular password reset needed.",
])
def test_benign_context_does_not_force_security_escalation(message):
    assert not is_security_incident("Question", message)


def test_first_matching_rule_and_confidence_gate():
    billing = Classification("en", "latin", "billing", "normal", 0.9, 0.85, 0.7)
    rules = [{"language": None, "script": None, "category": "billing", "urgency": None, "name": "Billing triage", "queue": "general"}]
    assert select_route(billing, "Invoice duplicated", "Please check", rules, 0.45).queue == "general"
    assert select_route(billing, "Invoice duplicated", "Please check", rules, 0.75).queue == "triage"
