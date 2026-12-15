# Platform and model decisions

## Platform and access

Deskline is a responsive web application. Windows, macOS, Linux, iOS, and Android devices can reach the same installation through a browser. The server runs locally with uv or as a Linux container with Docker Compose. One shared database and one HTTPS deployment let customers and agents use the same tickets from different devices. The current installer binds to `127.0.0.1` for local use. Cross-platform installation must be verified on each claimed host before release. [Docker Compose installation](https://docs.docker.com/compose/install/) · [Multi-platform images](https://docs.docker.com/build/building/multi-platform/)

| Integration | Current path | Later extension |
| --- | --- | --- |
| Customer reaches support | Link to the intake page from a website or portal | Installed browser shortcut or a scoped embedded form |
| Business sends support messages | Agent uploads or pastes the shared JSON format | Authenticated HTTPS `POST /api/v1/intake` with per-integration IDs, idempotency, and an OpenAPI contract |
| Team runs one shared workspace | Self-host one app and a SQLite volume. Back up data and put HTTPS in front of the app for shared access | Use PostgreSQL when concurrent writers or multiple containers justify it |

[FastAPI OpenAPI support](https://fastapi.tiangolo.com/tutorial/first-steps/) · [SQLite deployment criteria](https://sqlite.org/whentouse.html) · [Browser app installation](https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Making_PWAs_installable)

## Models by job

| Job | Selected baseline | Alternative to benchmark |
| --- | --- | --- |
| Script detection | Unicode letters determine Latin, Bengali, Devanagari, mixed, or uncertain | Unicode Script and Script_Extensions when supported language coverage grows |
| Language detection | `py3langid` supplies a generic signal. A CPU classifier combines local character patterns and script evidence | IndicLID’s Roman and native models if independent mixed-language tests show a gap |
| Category and urgency | Separate CPU logistic regression models trained on character and word n-grams. Report all scores independently | Compare a frozen multilingual encoder such as `multilingual-e5-small` on fresh labelled tickets before adding its runtime and weights |
| Security routing | A tested application policy recognises explicit compromise or ransomware reports before ordinary routing rules | Extend the policy from reviewed failure cases and validate benign and negated wording |
| Editable agent replies | `qwen3:4b` through a local Ollama OpenAI-compatible endpoint | Test a configured hosted model on the same transcripts and speaker-reviewed rubric if CPU latency or reply quality misses the target |

[Unicode script properties](https://unicode.org/reports/tr24/) · [py3langid](https://pypi.org/project/py3langid/) · [TF–IDF features](https://scikit-learn.org/stable/modules/generated/sklearn.feature_extraction.text.TfidfVectorizer.html) · [IndicLID](https://github.com/ai4bharat/indiclid) · [Multilingual E5](https://huggingface.co/intfloat/multilingual-e5-small) · [Qwen3](https://qwenlm.github.io/blog/qwen3/) · [Ollama Qwen3 4B](https://ollama.com/library/qwen3:4b)

## Messy and mixed-language messages

Keep the original message in the customer and agent thread. For classification, make a separate Unicode-normalised, case-folded copy, mask links and email addresses as language evidence, and preserve Indic vowel signs and combining marks. Character fragments provide some tolerance for `acount`, `pasword`, and informal forms such as `hoye geche` versus `hoye gese`. The app does not rewrite a customer’s words. Evaluate actual typos and transliteration alternatives on independent data before adding any dictionary corrections.

Language and script are separate labels. `mera account band hai` is Hindi in Latin script. `amar account lock hoye geche` is Bangla in Latin script. The classifier uses surrounding language cues when it sees English support words such as `account`. For unclear text or poor category and urgency confidence, route to Triage and let an agent adjust the labels before drafting. In the current synthetic results, the generic language library alone missed all Hinglish and Banglish rows, while the trained classifier identified them. The held-out category and urgency scores were weaker and 70% went to Triage. Real mixed-language accuracy requires new independently labelled tickets. [Measured sample results](ACCURACY.md)

## Future voice pilot

Voice is outside the assessment scope. Add it behind a separate opt-in flow if required later. Let a customer record or upload a short clip, transcribe it, show the text for correction, and submit the confirmed text through the existing intake. Keep the audio language, transcript script, and preferred reply script separate. A spoken message has no original writing script.

| Candidate | Why benchmark it |
| --- | --- |
| Sarvam `saaras:v4` in `codemix` mode | Supports Hindi, Bangla, and English audio and preserves English words in Latin script with Indic-script text. Try this first for short clips |
| Deepgram `nova-3` with `language=multi` | Hosted challenger with code-switching and language labels. Check support language hints and support-term accuracy |
| Whisper `large-v3` via faster-whisper | Offline baseline when audio needs to stay local. Benchmark `large-v3-turbo` for latency. Measure switches inside a sentence explicitly |

[Sarvam Saaras](https://docs.sarvam.ai/api/api-guides-tutorials/models/saaras) · [Deepgram Nova-3 language prompting](https://developers.deepgram.com/docs/nova-3-language-prompting) · [Whisper model variants](https://github.com/openai/whisper) · [faster-whisper](https://github.com/SYSTRAN/faster-whisper)

Use roughly 70–100 clips across at least 10 speakers. Include native and code-switched speech, quiet and noisy rooms, mobile microphones, support IDs and product names, and West Bengal and Bangladeshi accents if both are part of the customer base. Compare word and character error rates by language and switch pattern, exact support-term recognition, routing agreement against manually transcribed text, and 95th-percentile latency. Select a model after comparing the pilot results.
