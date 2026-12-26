# Work log

A plain record of what was done each day, what went wrong, and what was checked. Commit hashes point to the work in git history. Times are IST.

## Day 1 · Tuesday 15 December 2026

**Built:** the first working helpdesk, from an empty folder to a teams-based staff workspace, in nine commits.

1. Planned the project and the 5-day schedule (`5b783db`, plan in `docs/superpowers/plans/2026-12-15-helpdesk.md`).
2. Wrote 600 labelled synthetic tickets in five writing forms (English, Hindi, Hinglish, Bangla, Banglish) and trained the first language, category and urgency classifier with a held-out evaluation (`47d8e5c`).
3. Built the public ticket form, private customer threads, staff queues, internal notes, status changes, SLA timers, reports, JSON import and model-backed reply drafts (`6c65536`).
4. Packaged the app with Docker Compose and documented the model decisions (`8b7b857`). Translated the customer pages into Hindi and Bangla and added a routing preview (`69f939a`).
5. Added six teams with leads and members, team-scoped queues, ticket sharing, optional cross-team approvals, transfers and in-app notifications (`74ecb56`, tests in `d839e80`).
6. Ran a sweep of 12 Haiku tester agents with 2 Sonnet verifiers and an architecture review. They found 27 real defects, which were fixed. Access rules were then enforced in the database with triggers (`6781387`), and the teams model was documented (`fe2e0b4`).

**Checked:** automated test suite, Docker install, and the QA sweep.

## Day 2 · Wednesday 16 December 2026

**Built:** six commits.

1. Redesigned the ticket page: quick status buttons, a separate transfer form, an "Other teams" box where approval is clearly optional, SLA colours and the customer's other tickets. Saving from an old browser tab is now refused, so it can't undo a newer change (`623c890`).
2. Fixed AI reply drafts, which crashed with an 8 GB out-of-memory error on a normal laptop. Drafts now use Ollama's native API with a 4,096-token context and the `qwen3:4b-instruct` model (`df111ee`, `c4f90bb`).
3. Made drafts safer: no invented refund periods or timelines, no cut-off Hindi and Bangla replies, and a reply that opens by repeating the customer's message is trimmed, even when a word is respelled (`c4f90bb`, `7acc718`).
4. Showed confirmations after sending a reply or adding a note, and a plain message when the model runs out of memory (`63fbcea`).
5. Recorded the classifier experiments that did not help (`9600d99`).

**Checked:** a clean Docker install in 111 seconds, 103 automated tests, and a full Playwright browser test in all five writing forms (`docs/BROWSER_TEST.md`). The browser test found three bugs, which were fixed the same day.

**Went wrong:** training on train plus validation made the held-out test worse, so that change was reverted and written up. The laptop ran out of memory and disk during model loading.

## Day 3 · Thursday 17 December 2026

**Built:** six commits plus the draft work below.

1. More varied training data: 8 more urgency phrasings per level, 15 training-only issue families, and 90 realistic tickets written by bilingual testers. The 600 evaluation samples and the test split are unchanged (`d1afbc0`).
2. Calibrated confidence on the validation split, with the default Triage gate moved to 0.55 (`d1afbc0`, migration 004).
3. A blind fresh holdout of 150 tickets, written without seeing the training data. On it, category went from 62% to 76%, urgency from 71% to 87%, and Triage from 71% to 26% of tickets (`docs/DATA_AND_EVALUATION.md`).
4. Rewrote the hacked-account and ransomware rule for everyday spellings in all five writing forms. On the testers' tickets it now catches 23 of 24 real incidents with no false alarms (`b7b40e9`).
5. Applied 53 wording fixes from the bilingual review of the customer pages, translated every customer error, showed local times, and opened receipts in the language the ticket was written in (`c160962`).
6. Fixed 20 issues from the second QA sweep, each with a test (`817a8d4`).
7. Added the release zip script (`2ce4891`), the demo script, the language review record and the finishing plan.
8. Reviewed 20 Hindi and Bangla AI drafts with the three bilingual reviewers. None could be sent as is. The drafting prompt was rewritten with the reviewers' rules, worked examples and per-category next steps, and a check now blocks looping, wrong-script or English replies. The drafts were regenerated and reviewed again: the second reviewer rated round 2 better on 15 of 20 (8 small edits, 9 major, 3 unusable, against 0, 11 and 9). Banglish is still weak, and mixed Hindi-Bangla drafts are now blocked (`docs/LANGUAGE_REVIEW.md`).

**Checked:**

1. Agents: 14 Haiku testers ran about 1,000 checks and 2 Sonnet verifiers confirmed the findings. A Haiku auditor compared the repo with the requirements. Three bilingual testers covered English–Hindi, Hindi–Bangla and Bangla–English.
2. Browser: two Playwright passes with all four roles and five writing forms (`docs/BROWSER_TEST.md`).
3. Tests: the full suite passes with 211 tests, up from 103 on Day 2.

**Went wrong:**

1. The first new model routed more tickets correctly but did not improve category on the fresh set. Only the realistic tester tickets did.
2. The 4B local model writes poor Bangla and Banglish replies.
3. The fresh set has now been measured twice, both times recorded.

## Day 4 · Friday 18 December 2026

**Built:** three commits.

1. Version 1.0.0 in `pyproject.toml`, the README and the changelog, and the release zip `dist/helpdesk-1.0.0.zip` with its SHA-256 file (`4128e81`).
2. Fallback draft models: the main model and then up to three fallbacks, for example Groq, then Hugging Face, then local Ollama. A model that is down, busy, rejects its key or writes an unusable reply hands over to the next, and the page names the model used. Keys stay in a local `.env` file (`b71d102`).
3. Tickets with no detail about the problem now go to Triage. The demo rehearsal found that "Can someone call me back about this?" went to Security as urgent (`b71d102`).
4. Fixes from the release check: the release test skips outside git, the language picker works after a form error, Hindi and Bangla wording is consistent, Hindi and Bangla pages show 24-hour times, and the README matches the screen labels (`b71d102`).

**Checked:**

1. Fresh native install from the zip in an empty folder, with an empty package cache: working app with 600 samples in 56 seconds.
2. Docker install from the zip with no build cache: 86 seconds (43 to build, 43 to start healthy).
3. Seven release-check agents. The Docker flow agent ran 51 checks with no problems, covering languages, the Security rule, replies, notes, idempotent import, reports, and data surviving a restart. The contents agent confirmed the checksum, exactly 600 balanced samples, and no private files. The others found small issues in the docs, wording and tests, which a Sonnet verifier confirmed and which were fixed.
4. Demo rehearsal on the installed release, step by step, with Playwright.
5. Full test suite: 234 tests pass.

**Went wrong:** the first timed install measured 5.6 hours, because the laptop went to sleep in the middle of it. The Windows power log confirmed the sleep, so the measurement was thrown away and repeated.

## Day 5 · Saturday 19 December 2026

**Built:** the final documentation pass and the submission.

1. The README now has a **Known limits** section: category accuracy on fresh text, the local model's draft quality, and the missing human language review.
2. No human Hindi or Bangla speaker was available to check the 20 drafts, as the brief asks. The README, the language review, the browser test record and the model notes now say so plainly, instead of describing the review as still to come. The finishing plan marks the step as not done.
3. The finishing plan's Day 3 and Day 4 steps are ticked, and the first plan says it is kept as written.
4. The release zip `dist/helpdesk-1.0.0.zip` was rebuilt from the final commit.

**Checked:** the full test suite passes, and the release script confirmed the zip holds the source, the 600 samples and the docs, with nothing private.

**Submitted:** the release zip, the README and the demo video, in one Google Drive folder.


## Day 6 · Friday 25 and Saturday 26 December 2026

**Built:** release 1.1.0, after the 1.0.0 submission (`cc55db9` to `afd34b5`, and the final fix commit).

1. New design for every staff and customer page, in light and dark, from a written design review: one stylesheet, one green accent, red only for overdue or urgent and amber only for due soon or high, and layouts checked at 390, 1024 and 1440 pixels wide.
2. Queues rebuilt for agents working against reply deadlines: four count cards that filter the list, sorting by reply due time, filters for writing form, urgency, category and deadline, search inside messages, and **Take next ticket**. "Due soon" uses the same last-30% rule as the amber rows.
3. Ticket page rebuilt: a fact bar, one message box for replies and internal notes with the text kept in the browser until sent, and the option to send and set the status in one step.
4. Saved replies: 25 replies, five topics in each of the five writing forms, inserted into the message box without sending. Two bilingual AI reviews checked the wording.
5. **Show in English** for agents, and a reports page with a CSV export.
6. Fixes from an audit of 1.0.0, a code review, and four tester agents that used the app in a real browser. Examples: sign-in limits that locked out a whole address, a way to add fake fields to the request log, a lead who could add admins to a team, a second temporary password on reload, Hinglish with an English subject labelled English, and lost team changes after a failed edit.

**Checked:**

1. Full test suite: 433 tests pass, up from 234 at 1.0.0.
2. Browser checks with Playwright on a fresh database: every staff page and the customer pages at 1440, 1024 and 390 pixels, in light and dark, with no sideways scrolling and no console errors. The composer flow, saved replies in Hinglish and Bangla, language switching on the support form, and the Hindi customer page all worked.
3. The axe accessibility check finds no problems on any staff or customer page, in light and dark, at 1440 and 390 pixels. It first found that the report tables could not be scrolled with the keyboard on a phone, which was fixed.
4. The accuracy report was rebuilt after the language and Security rule changes, and its numbers did not move.
5. Two more tester agents rechecked every fix in a real browser, and a final code review read the whole change. They found a Security rule that sent "a life hack for my phone" and "Can someone help? I changed my password" to Security as urgent, a way around the sign-in limit with parallel guesses, and focus lost after saving. All were fixed with tests, and none of the 1,065 labelled tickets changed its Security decision.

**Went wrong:**

1. The first list of Hinglish grammar words sent one more fresh ticket to Triage. The list was widened with chat spellings, and the numbers matched the published report again.
2. Several fixes changed wording that tests checked, so nine tests failed until the tests and one message were brought back in line.
