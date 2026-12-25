import json

import httpx
import pytest

from app import drafts


LOCAL_ENDPOINT = "http://localhost:11434/v1/chat/completions"
CUSTOMER_TURN = {"author": "customer", "body": "আমার account locked. Help করবেন?"}


def _mock_provider(monkeypatch, *, document=None, status=200, raw=None, documents=None):
    """Fake the model endpoint. ``documents`` gives one response per call, in order."""
    calls = []

    def post(url, *, json, headers, timeout):
        calls.append((url, json, headers, timeout))
        request = httpx.Request("POST", url)
        if raw is not None:
            return httpx.Response(status, content=raw, request=request)
        return httpx.Response(status, json=documents[len(calls) - 1] if documents else document, request=request)

    monkeypatch.setattr(drafts.httpx, "post", post)
    return calls


REPLY_IN = {"latin": "Reply text.", "devanagari": "आपकी शिकायत मिल गई है।", "bengali": "আপনার অভিযোগ পেয়েছি।"}


def _thread(request):
    """The JSON thread sits on the second line of the user message."""
    return json.loads(request["messages"][1]["content"].splitlines()[1])


def _completion(content, finish_reason="stop"):
    return {"choices": [{"message": {"content": content}, "finish_reason": finish_reason}]}


def test_local_provider_receives_public_context_and_returns_only_the_reply(monkeypatch):
    reply = "আপনার account access সমস্যার কথা জানানোর জন্য ধন্যবাদ। কী error দেখাচ্ছে?"
    calls = _mock_provider(monkeypatch, document=_completion(f"<think>hidden</think>\n{reply}\n"))
    thread = [
        {**CUSTOMER_TURN, "email": "customer@example.test"},
        {"author": "agent", "body": "private note", "visibility": "internal"},
        {"author": "internal", "body": "another private note"},
        {"author": "agent", "body": "Thanks for the details."},
    ]

    result = drafts.generate_draft(thread, "bn", "mixed", endpoint=LOCAL_ENDPOINT, model="qwen3:4b")

    assert result == reply
    url, body, headers, timeout = calls[0]
    assert url == LOCAL_ENDPOINT
    assert headers == {}
    assert timeout == 45
    assert body["model"] == "qwen3:4b"
    assert body["reasoning_effort"] == "none"
    assert body["stream"] is False
    assert body["max_tokens"] > 0
    assert "Bangla (Bengali)" in body["messages"][0]["content"]
    assert "script mix" in body["messages"][0]["content"]
    assert _thread(body) == [
        CUSTOMER_TURN,
        {"author": "staff", "body": "Thanks for the details."},
    ]


@pytest.mark.parametrize(
    ("language", "script", "expected_language", "expected_script"),
    [
        ("en", "latin", "English", "Latin"),
        ("hi", "latin", "Hindi", "romanized"),
        ("hi", "devanagari", "Hindi", "Devanagari"),
        ("bn", "latin", "Bangla", "romanized"),
        ("bn", "bengali", "Bangla", "Bengali script"),
    ],
)
def test_hosted_provider_uses_configured_endpoint_and_output_language(
    monkeypatch, language, script, expected_language, expected_script
):
    calls = _mock_provider(monkeypatch, document=_completion(REPLY_IN[script]))
    endpoint = "https://api.openai.com/v1/chat/completions"

    assert drafts.generate_draft(
        [CUSTOMER_TURN], language, script, endpoint=endpoint, model="example-model", api_key="test-key", timeout=8
    ) == REPLY_IN[script]

    url, body, headers, timeout = calls[0]
    assert url == endpoint
    assert headers == {"Authorization": "Bearer test-key"}
    assert timeout == 8
    assert body["model"] == "example-model"
    assert body["max_completion_tokens"] > 0
    assert "reasoning_effort" not in body
    system_prompt = body["messages"][0]["content"]
    assert f"Write in {expected_language}" in system_prompt
    assert expected_script in system_prompt


def test_keeps_customer_context_when_many_staff_messages_follow(monkeypatch):
    calls = _mock_provider(monkeypatch, document=_completion(REPLY_IN["bengali"]))
    thread = [CUSTOMER_TURN] + [{"author": "staff", "body": f"Reply {i}"} for i in range(20)]

    drafts.generate_draft(thread, "bn", "bengali", endpoint=LOCAL_ENDPOINT, model="example-model")

    context = _thread(calls[0][1])
    assert len(context) == 8
    assert context[0] == CUSTOMER_TURN
    assert context[-1] == {"author": "staff", "body": "Reply 19"}


@pytest.mark.parametrize(
    ("status", "expected_message"),
    [(401, "credentials"), (404, "could not be found"), (429, "busy"), (503, "HTTP 503")],
)
def test_http_errors_omit_provider_response_text(monkeypatch, status, expected_message):
    _mock_provider(monkeypatch, status=status, raw=b"private provider detail")

    with pytest.raises(drafts.DraftError, match=expected_message) as raised:
        drafts.generate_draft([CUSTOMER_TURN], "bn", "mixed", endpoint=LOCAL_ENDPOINT, model="example-model")

    assert "private provider detail" not in str(raised.value)


@pytest.mark.parametrize(
    ("error_type", "expected_message"),
    [(httpx.ReadTimeout, "timed out"), (httpx.ConnectError, "unreachable")],
)
def test_transport_errors_are_reported_without_raw_details(monkeypatch, error_type, expected_message):
    def post(*args, **kwargs):
        raise error_type("private provider detail")

    monkeypatch.setattr(drafts.httpx, "post", post)

    with pytest.raises(drafts.DraftError, match=expected_message) as raised:
        drafts.generate_draft([CUSTOMER_TURN], "bn", "mixed", endpoint=LOCAL_ENDPOINT, model="example-model")

    assert "private provider detail" not in str(raised.value)


@pytest.mark.parametrize(
    "document",
    [
        {"choices": []},
        _completion(None),
        _completion(" "),
        _completion("Reply cut short", "length"),
        _completion("<think>Still thinking"),
        _completion("X" * 2_001),
    ],
)
def test_unusable_provider_results_raise_draft_error(monkeypatch, document):
    _mock_provider(monkeypatch, document=document)

    with pytest.raises(drafts.DraftError, match="write the reply manually"):
        drafts.generate_draft([CUSTOMER_TURN], "bn", "mixed", endpoint=LOCAL_ENDPOINT, model="example-model")


@pytest.mark.parametrize("provider, endpoint", [
    ("ollama", "http://ollama:11434/v1/chat/completions"),
    ("auto", LOCAL_ENDPOINT),
    ("auto", "http://ollama:8080/v1/chat/completions"),
])
def test_ollama_uses_native_chat_with_a_capped_context(monkeypatch, provider, endpoint):
    calls = _mock_provider(monkeypatch, document={"message": {"content": "Aapki report mil gayi hai."}, "done_reason": "stop"})
    reply = drafts.generate_draft([CUSTOMER_TURN], "hi", "latin", endpoint=endpoint, model="qwen3:4b-instruct",
                                  provider=provider, context_tokens=2048)
    url, request, _, _ = calls[0]
    assert reply == "Aapki report mil gayi hai."
    assert url.endswith("/api/chat") and request["options"]["num_ctx"] == 2048
    assert request["options"]["num_predict"] >= 600 and request["keep_alive"]
    assert "reasoning_effort" not in request


def test_cut_off_ollama_reply_is_rejected(monkeypatch):
    _mock_provider(monkeypatch, document={"message": {"content": "Okay, let me think about"}, "done_reason": "length"})
    with pytest.raises(drafts.DraftError, match="complete reply"):
        drafts.generate_draft([CUSTOMER_TURN], "bn", "mixed", endpoint=LOCAL_ENDPOINT, model="qwen3:4b", provider="ollama")


def test_openai_hosted_requests_keep_the_default_temperature(monkeypatch):
    calls = _mock_provider(monkeypatch, document=_completion("Reply text."))
    drafts.generate_draft([CUSTOMER_TURN], "en", "latin", endpoint="https://api.openai.com/v1/chat/completions",
                          model="example-model", api_key="test-key")
    local = _mock_provider(monkeypatch, document=_completion("Reply text."))
    drafts.generate_draft([CUSTOMER_TURN], "en", "latin", endpoint=LOCAL_ENDPOINT, model="example-model")
    assert "temperature" not in calls[0][1]
    assert 0 < local[0][1]["temperature"] < 1


@pytest.mark.parametrize("content, expected", [
    ("Mera account hack ho gaya hai, koi aur login kar raha hai. Please help jaldi.\n\nKya aapne naya device dekha?",
     "Kya aapne naya device dekha?"),
    ("mera account hack ho gaya, koi aur login kar raha hai. please help jaldi \u2014 thanks for writing. Order number?",
     "Thanks for writing. Order number?"),
    ("Aapka account secure karne mein hum madad karenge.", "Aapka account secure karne mein hum madad karenge."),
    ("Mera account hack ho gaya, koi aur login kar raha hai. Hum turant check karenge. Naya device dikha?",
     "Mera account hack ho gaya, koi aur login kar raha hai. Hum turant check karenge. Naya device dikha?"),
])
def test_reply_that_repeats_the_customer_is_trimmed(monkeypatch, content, expected):
    customer = {"author": "customer", "body": "mera account hack ho gaya, koi aur login kar raha hai. please help jaldi"}
    _mock_provider(monkeypatch, document={"message": {"content": content}, "done_reason": "stop"})
    assert drafts.generate_draft([customer], "hi", "latin", endpoint=LOCAL_ENDPOINT, model="m", provider="ollama") == expected


def test_reply_that_only_repeats_the_customer_is_rejected(monkeypatch):
    customer = {"author": "customer", "body": "amar payment hoye geche kintu order confirm hoyni"}
    _mock_provider(monkeypatch, document={"message": {"content": "Amar payment hoye geche kintu order confirm hoyni."},
                                          "done_reason": "stop"})
    with pytest.raises(drafts.DraftError, match="usable reply"):
        drafts.generate_draft([customer], "bn", "latin", endpoint=LOCAL_ENDPOINT, model="m", provider="ollama")


def test_short_customer_messages_are_not_treated_as_echoes():
    assert drafts.drop_echo("Help please. We can look into it.", "Help please") == "Help please. We can look into it."


def test_out_of_memory_on_the_model_server_gets_a_plain_message(monkeypatch):
    _mock_provider(monkeypatch, status=500, raw=b'{"error":"llama-server reported out-of-memory during startup: '
                                               b'failed to allocate CUDA_Host buffer of size 979935744"}')
    with pytest.raises(drafts.DraftError) as raised:
        drafts.generate_draft([CUSTOMER_TURN], "en", "latin", endpoint=LOCAL_ENDPOINT, model="m", provider="ollama")
    assert "enough memory" in str(raised.value) and "979935744" not in str(raised.value)


def test_respelled_echo_from_a_real_banglish_draft_is_trimmed():
    customer = "amar payment hoye geche kintu order confirm hoyni, taka kete niyeche"
    draft = ("Amar payment hoye gese kintu order confirm hoyni, taka kete niyeche\u2014thanks for sharing. "
             "Could you please confirm your order number?")
    assert drafts.drop_echo(draft, customer) == "Thanks for sharing. Could you please confirm your order number?"


@pytest.mark.parametrize(("draft", "language", "script", "problem"), [
    ("Bhai kono kore kore dekhe. Kono kore kore dekhe. Kono kore kore dekhe.", "bn", "latin", "repeats"),
    ("We are sorry about the double charge. Please send the transaction ID so we can check it.", "hi", "latin", "English"),
    ("We are sorry about the double charge. Please send the transaction ID so we can check it.", "bn", "bengali", "script"),
    ("आपकी शिकायत मिल गई है। कृपया ट्रांज़ैक्शन आईडी भेजें।", "hi", "latin", "script"),
    ("Aap er registered email ta pathan, amra dekhbo.", "bn", "latin", "mixes"),
    ("Aapka payment check karenge, kintu UTR ID bhej dijiye.", "hi", "latin", "mixes"),
    ("कृपया जाँच करें। कृपया जाँच करें। कृपया जाँच करें।", "hi", "devanagari", "repeats"),
])
def test_broken_drafts_are_recognised(draft, language, script, problem):
    assert problem in drafts.unusable_reason(draft, language, script)


@pytest.mark.parametrize(("draft", "language", "script"), [
    ("Payment mein hui pareshani ke liye sorry. Kripya transaction ID aur payment ki date bhej dijiye.", "hi", "latin"),
    ("Hum aapka issue ache se check karenge. Kripya order ID bhej dijiye.", "hi", "latin"),
    ("Payment niye apnar oshubidhar jonno amra dukkhito. Transaction ID ta pathan, amra dekhchi.", "bn", "latin"),
    ("আপনার অসুবিধার জন্য আমরা দুঃখিত। ট্রানজ্যাকশন আইডি আর OTP ছাড়া অন্য তথ্য পাঠান।", "bn", "bengali"),
    ("Sorry about the trouble. Could you send the invoice number?", "en", "latin"),
    # Ordinary phrases used three times. Splitting on Python's \w broke these words into single letters,
    # so they looked like a loop and good Hindi and Bangla drafts were thrown away.
    ("संपर्क करने के लिए धन्यवाद। परेशानी के लिए माफ़ी चाहते हैं। जाँच के लिए ट्रांज़ैक्शन ID भेजें।", "hi", "devanagari"),
    ("যোগাযোগ করার জন্য ধন্যবাদ। অসুবিধার জন্য আমরা দুঃখিত। দেখার জন্য ট্রানজ্যাকশন আইডি পাঠান।", "bn", "bengali"),
])
def test_good_drafts_pass_the_usability_check(draft, language, script):
    assert drafts.unusable_reason(draft, language, script) == ""


def test_a_broken_draft_is_retried_once_then_reported(monkeypatch):
    looping = _completion("Kono kore kore dekhe. Kono kore kore dekhe. Kono kore kore dekhe.")
    good = _completion("Apnar oshubidhar jonno amra dukkhito. Transaction ID ta pathan, amra dekhchi.")
    calls = _mock_provider(monkeypatch, documents=[looping, good])
    assert drafts.generate_draft([CUSTOMER_TURN], "bn", "latin", endpoint=LOCAL_ENDPOINT, model="m").startswith("Apnar")
    assert len(calls) == 2

    calls = _mock_provider(monkeypatch, documents=[looping, looping])
    with pytest.raises(drafts.DraftError, match="could not write a usable reply"):
        drafts.generate_draft([CUSTOMER_TURN], "bn", "latin", endpoint=LOCAL_ENDPOINT, model="m")
    assert len(calls) == 2


def test_prompt_carries_role_examples_and_category_next_steps(monkeypatch):
    calls = _mock_provider(monkeypatch, document=_completion("Payment mein pareshani ke liye sorry, kripya UTR ID bhej dijiye."))
    drafts.generate_draft([CUSTOMER_TURN], "hi", "latin", endpoint=LOCAL_ENDPOINT, model="m", category="billing")
    prompt = calls[0][1]["messages"][0]["content"]
    assert "Never write as the customer" in prompt and "aap in Hindi" in prompt
    assert "UTR ID" in prompt and "[AGENT: confirm" in prompt
    assert "Kripya invoice number" in prompt  # the Hinglish example, not the Devanagari one
    assert "कृपया इनवॉइस" not in prompt


GROQ = drafts.DraftModel("https://api.groq.com/openai/v1/chat/completions", "big-model", "groq-key")
HF = drafts.DraftModel("https://router.huggingface.co/v1/chat/completions", "other-model", "hf-key")
LOCAL = drafts.DraftModel("http://127.0.0.1:11434/v1/chat/completions", "qwen3:4b-instruct", provider="ollama")


def _by_host(monkeypatch, answers):
    """Fake each host: an int is an HTTP error status, a string is the reply text."""
    calls = []

    def post(url, *, json, headers, timeout):
        calls.append(url)
        host = next(host for host in answers if host in url)
        request = httpx.Request("POST", url)
        answer = answers[host]
        if isinstance(answer, int):
            return httpx.Response(answer, content=b"down", request=request)
        document = {"message": {"content": answer}, "done_reason": "stop"} if "11434" in url else _completion(answer)
        return httpx.Response(200, json=document, request=request)

    monkeypatch.setattr(drafts.httpx, "post", post)
    return calls


def test_fallback_uses_the_next_model_when_one_is_down(monkeypatch):
    calls = _by_host(monkeypatch, {"groq": 503, "huggingface": "Apnar oshubidhar jonno amra dukkhito. Transaction ID ta pathan.", "11434": "unused"})
    draft, used = drafts.draft_with_fallbacks([CUSTOMER_TURN], "bn", "latin", (GROQ, HF, LOCAL))
    assert used == HF and draft.startswith("Apnar")
    assert [url.split("/")[2] for url in calls] == ["api.groq.com", "router.huggingface.co"]


def test_fallback_skips_a_model_whose_reply_is_unusable(monkeypatch):
    looping = "Kono kore kore dekhe. Kono kore kore dekhe. Kono kore kore dekhe."
    _by_host(monkeypatch, {"groq": looping, "huggingface": 429, "11434": "Apnar oshubidhar jonno amra dukkhito. Transaction ID ta pathan."})
    draft, used = drafts.draft_with_fallbacks([CUSTOMER_TURN], "bn", "latin", (GROQ, HF, LOCAL))
    assert used == LOCAL and "amra dukkhito" in draft


def test_when_every_model_fails_the_agent_gets_one_plain_message(monkeypatch):
    _by_host(monkeypatch, {"groq": 503, "huggingface": 401, "11434": 500})
    with pytest.raises(drafts.DraftError, match="None of the 3 draft models could write a reply"):
        drafts.draft_with_fallbacks([CUSTOMER_TURN], "bn", "latin", (GROQ, HF, LOCAL))


def test_a_thread_without_a_customer_message_is_not_retried_on_other_models(monkeypatch):
    calls = _by_host(monkeypatch, {"groq": "x", "huggingface": "x", "11434": "x"})
    with pytest.raises(drafts.DraftError, match="Add a customer message"):
        drafts.draft_with_fallbacks([{"author": "staff", "body": "Hello"}], "en", "latin", (GROQ, HF))
    assert calls == []


def test_model_labels_never_include_the_key():
    assert GROQ.label == "big-model on api.groq.com" and "groq-key" not in GROQ.label


def test_translation_sends_worked_examples_then_the_message_with_a_strict_setting(monkeypatch):
    calls = _mock_provider(monkeypatch, document={"message": {"content": '"My money was deducted twice."'}, "done_reason": "stop"})
    english = drafts.translate_to_english("Mera paisa do baar kat gaya", LOCAL)
    assert english == "My money was deducted twice."  # quotes the model echoed back are removed
    request = calls[0][1]
    roles = [message["role"] for message in request["messages"]]
    assert roles == ["system", "user", "assistant", "user", "assistant", "user", "assistant", "user"]
    last = request["messages"][-1]["content"]
    assert '"Mera paisa do baar kat gaya"' in last and last.endswith("Translate this message into English.")
    assert request["options"]["temperature"] == 0.0 and request["options"]["num_predict"] == 1_200


@pytest.mark.parametrize(("translation", "usable"), [
    ("Mera paisa do baar kat gaya hai, kripya refund kijiye.", False),  # Hinglish handed back untranslated
    ("Amar taka dubar kete geche, apnar team ki dekhbe? Amader jonno", False),  # Banglish handed back
    ("My money was deducted twice. Please refund it. Order 4471, name Hai Nguyen.", True),
])
def test_translation_that_is_still_hinglish_or_banglish_is_refused(monkeypatch, translation, usable):
    _mock_provider(monkeypatch, document={"message": {"content": translation}, "done_reason": "stop"})
    if usable:
        assert drafts.translate_to_english("source text", LOCAL) == translation
    else:
        with pytest.raises(drafts.DraftError, match="usable English translation"):
            drafts.translate_to_english("source text", LOCAL)


def test_long_messages_are_cut_before_translation_and_failures_speak_about_translation(monkeypatch):
    calls = _mock_provider(monkeypatch, document={"message": {"content": "A long message."}, "done_reason": "stop"})
    drafts.translate_to_english("क" * 5_000, LOCAL)
    assert "क" * drafts.TRANSLATION_SOURCE_CHARS + '"' in calls[0][1]["messages"][-1]["content"]
    assert "क" * (drafts.TRANSLATION_SOURCE_CHARS + 1) not in calls[0][1]["messages"][-1]["content"]
    _mock_provider(monkeypatch, status=503, document={"error": "busy"})
    with pytest.raises(drafts.DraftError) as raised:
        drafts.translate_with_fallbacks("Mera paisa", (GROQ, LOCAL))
    assert "translate this message" in str(raised.value) and "write the reply" not in str(raised.value)
