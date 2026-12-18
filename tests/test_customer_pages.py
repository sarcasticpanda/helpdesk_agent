"""Customer pages stay in the customer's language, including errors, and open in the language they wrote in."""

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.classification import Classification
from app.customer_copy import COPY, ERROR_KEYS
from app.main import create_app
from app.settings import Settings


class FixedLanguage:
    def __init__(self, language):
        self.language = language

    def predict(self, subject, body):
        script = {"hi": "devanagari", "bn": "bengali"}.get(self.language, "latin")
        return Classification(self.language, script, "technical", "normal", 0.99, 0.99, 0.99)


@pytest.fixture
def client(tmp_path):
    app = create_app(Settings(database=tmp_path / "helpdesk.db", samples=Path("missing.jsonl"), seed_samples=False))
    with TestClient(app) as client:
        yield client


def submit(client, language_field, query=""):
    return client.post(f"/tickets{query}", data={"email": "a@example.com", "subject": "অ্যাপ খুলছে না", "body": "সকাল থেকে অ্যাপ বন্ধ হয়ে যাচ্ছে।", "ui_language": language_field}, follow_redirects=False)


def test_every_language_has_every_customer_text():
    for language, copy in COPY.items():
        assert copy.keys() == COPY["en"].keys(), language
    assert set(ERROR_KEYS.values()) <= COPY["en"].keys()


def test_receipt_opens_in_the_ticket_language_unless_the_customer_chose_one(client):
    client.app.state.classifier = FixedLanguage("bn")
    assert submit(client, "").headers["location"].endswith("?lang=bn")
    assert submit(client, "hi").headers["location"].endswith("?lang=hi")
    page = client.get(submit(client, "").headers["location"])
    assert COPY["bn"]["received"] in page.text and 'aria-label="মূল মেনু"' in page.text and 'lang="bn"' in page.text


def test_intake_form_only_sends_a_language_the_customer_picked(client):
    assert 'name="ui_language" value=""' in client.get("/").text
    hindi = client.get("/?lang=hi").text
    assert 'name="ui_language" value="hi"' in hindi and 'action="/tickets?lang=hi"' in hindi


def test_rate_limit_page_is_translated(client):
    client.app.state.classifier = FixedLanguage("hi")
    for _ in range(12):
        submit(client, "hi", "?lang=hi")
    limited = submit(client, "hi", "?lang=hi")
    assert limited.status_code == 429
    assert COPY["hi"]["error_rate"] in limited.text and COPY["hi"]["error_title"] in limited.text
    assert "Too many attempts" not in limited.text


def test_missing_link_and_unknown_page_are_translated(client):
    assert COPY["bn"]["error_link"] in client.get("/customer/not-a-real-token?lang=bn").text
    assert COPY["hi"]["error_not_found"] in client.get("/tickets/nothing-here?lang=hi").text


def test_customer_server_errors_use_the_customer_language(tmp_path):
    app = create_app(Settings(database=tmp_path / "helpdesk.db", samples=Path("missing.jsonl"), seed_samples=False))

    @app.get("/customer/boom/{token}")
    def boom(token: str):
        raise RuntimeError("test failure")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/customer/boom/x?lang=bn")
    assert response.status_code == 500 and COPY["bn"]["error_server"] in response.text


def test_api_docs_are_not_served(client):
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404


def test_times_are_marked_up_for_local_display(client):
    client.app.state.classifier = FixedLanguage("en")
    page = client.get(submit(client, "en").headers["location"]).text
    assert re.search(r'<time datetime="\d{4}-\d\d-\d\dT[^"]+\+00:00">', page)
    assert '<script src="/static/local-time.js" defer></script>' in page


def test_language_picker_after_a_form_error_keeps_working(client):
    failed = client.post("/tickets?lang=hi", data={"email": "not-an-email", "subject": "x", "body": "y", "ui_language": "hi"})
    assert failed.status_code == 422 and 'href="?lang=bn"' in failed.text  # the picker links relative to /tickets
    switched = client.get("/tickets?lang=bn", follow_redirects=False)
    assert switched.status_code == 303 and switched.headers["location"] == "/?lang=bn"
    assert client.get("/tickets?lang=xx", follow_redirects=False).headers["location"] == "/"
