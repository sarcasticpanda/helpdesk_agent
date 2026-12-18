# Sample data and evaluation

Create 600 synthetic tickets that sound like distinct support requests. Use fictional addresses, realistic phrasing, and variations in sentence length, spelling, mixed scripts, transliteration, and formality. Include terse requests, code-switching, ambiguous cases, and examples where category and urgency differ, such as an ordinary password reset and suspected account compromise.

## Dataset plan

| Language and writing form | Total | Train | Validation | Held-out test |
| --- | ---: | ---: | ---: | ---: |
| English, Latin | 120 | 72 | 24 | 24 |
| Hindi, Devanagari or mixed native script | 120 | 72 | 24 | 24 |
| Hindi, Latin or Hinglish | 120 | 72 | 24 | 24 |
| Bangla, Bengali or mixed native script | 120 | 72 | 24 | 24 |
| Bangla, Latin or Banglish | 120 | 72 | 24 | 24 |
| **Total** | **600** | **360** | **120** | **120** |

Each writing form should cover all five categories and all proposed urgency levels. Start with 24 rows per category within each form and vary urgency with the scenario. Use the `script` field to distinguish single-script and genuinely mixed-script rows. For code-switching, label the primary language by meaningful wording and grammar. Keep deliberately indeterminate examples in a separate routing robustness fixture and expect Triage.

Every row includes `sample_id`, `scenario_group`, `split`, `subject`, `body`, `language`, `script`, `category`, and `urgency`. Use `scenario_group` to keep paraphrases, translations, and generated variations of the same scenario in a single split. Validate count, labels, duplicate text, and split membership before training. Log the reviewed sample IDs and label fixes. Keep the gold labels with the dataset and run normal predictions when loading tickets into the app.

## Classifier approach

1. Detect script from letters in the original Unicode text and preserve it as a separate output. Use a language identification library for a language signal and fit a character n-gram classifier for English, Hinglish, and Banglish text. Check the effect of script evidence on native-script tickets and compare against the library alone.
2. Start category and urgency classification with word and character n-gram models trained on the labelled rows. Preserve the confidence and raw predictions independently from safety escalation and routing. Tune confidence gates on validation rows, then send uncertain predictions to Triage.
3. Measure on the frozen test split once the approach is chosen. Record classifier settings, dataset version, run command, and any changes made after evaluating. A larger or regenerated holdout is needed for a fresh independent measurement after test-driven tuning.

## Accuracy results to publish

For each metric, divide the number of predictions matching the gold label by the number of evaluated tickets. Show the numerator and denominator. Count missing or uncertain predictions as incorrect for classifier accuracy and show their frequency separately. Group rows by the **gold** language. Report the full 600-ticket sample score to address the brief and the held-out score to show performance on unseen examples. Use uncached predictions and keep evaluation ground truth out of classifier inputs.

| Breakdown | Measurements |
| --- | --- |
| All tickets and English, Hindi, Bangla rows | Ticket count, language accuracy, category accuracy, and urgency accuracy |
| Hinglish and Banglish rows | The same counts and accuracies, with script accuracy visible |
| Routing outcomes | Security escalation checks and the percentage sent to Triage, separately from classifier accuracy |

Use the same table layout for each evaluation split. Include the overall 95% sample language target and actual score once measured, with the Hindi and Bangla native-script and romanised results visible. Leave percentage claims out of the README until the evaluator produces them.

## Changes tried after the first test measurement

On 16 December 2026 we looked for ways to raise held-out category and urgency accuracy, without reading the test split while choosing.

1. In the held-out data, every urgency phrase is new and every scenario is new. Plain grouped cross-validation leaked the phrases between folds and scored urgency at 100%, so we used a 3×3 cross-validation over the 480 training and validation rows that holds out a third of the scenarios and a third of the urgency phrases together.
2. Changing the regularisation strength (C from 2 to 128), the n-gram ranges, character-only or word-only features, a doubled subject, or body-only urgency text moved accuracy by at most about 2 points (category about 55%, urgency about 60%). Training on more scenarios helped more: category went from 45.8% to 55.2% to 58.3% as the training share grew from about 25% to 44% to 56% of the rows.
3. We then trained the shipped model on training and validation rows and measured the test split once. Category fell from 93/120 to 84/120 and urgency from 76/120 to 68/120, so the change was reverted. The scores published that day were the original train-only measurement. The scores in ACCURACY.md now come from the 17 December model described below.

The test split has now been used twice, so it is no longer a clean estimate for further tuning. The next real improvement needs more varied training tickets, such as more scenarios and more ways of saying how urgent something is, plus a regenerated holdout to measure it.

These experiments were one-off runs in a scratch folder. Their scripts were not kept in the repository, so the numbers above are a record of what was tried, not something `scripts/evaluate.py` reproduces.

## More varied training data and a fresh holdout (17 December)

The aim was to fix the cause found on 16 December: too few scenarios and too few ways of saying how urgent something is.

1. **More urgency wording.** Each urgency level now has 12 training phrasings instead of 4 and 4 validation phrasings instead of 2, all in five writing forms (`scripts/generate_samples.py`). Training and validation families are spread over every phrase. The 120 test rows are byte-for-byte unchanged, so the old and new test numbers compare like for like.
2. **New problem types for training only.** `data/training_extra.jsonl` holds 15 new issue families (3 per category, such as UPI payments stuck as pending, a 502 error on save, a phishing link clicked, closing an account, and a reseller partnership), in five forms and three urgencies: 225 rows. The 600 evaluation samples stay the same.
3. **Calibrated confidence.** With five categories, the raw scores were too low: on validation, guesses above 0.35 were already right 96% of the time, yet the gate was 0.45, so 80% of tickets went to Triage. Scores are now temperature-scaled on the validation split, so a score means about how often that guess is right. Scaling changes no predicted label. The default gate was then chosen from validation as the lowest value where at least 85% of auto-routed tickets get the right category: **0.55** (migration `004` moves an untouched 0.45 to 0.55).
4. **A blind fresh holdout.** A separate writer produced `data/fresh_holdout.jsonl`: 150 tickets, 30 per writing form, balanced by category and urgency, written without access to any training data, labels or code. It is used only for measurement.
5. **Realistic tester tickets.** Three bilingual testers (English–Hindi, Hindi–Bangla, Bangla–English) wrote 90 tickets the way people really type, with slang, SMS spellings and typos. They were measured once and then added to training as `data/tester_tickets.jsonl`, because realistic text was the biggest gap.

### Results on the blind fresh set

The fresh set was measured twice: once to compare the original model with the first new model, and once after the tester tickets were added. No setting was chosen by looking at it. Routing uses the default rules.

| Model | Language | Category | Urgency | Routed correctly | Triage | Wrong team |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original (16 Dec), gate 0.45 | 150/150 | 93/150 (62.0%) | 107/150 (71.3%) | 40 | 106 | 4 |
| More phrasing and families, calibrated, gate 0.55 | 150/150 | 91/150 (60.7%) | 119/150 (79.3%) | 64 | 59 | 27 |
| Plus tester tickets and the new Security rule, gate 0.55 (shipped) | 150/150 | 114/150 (76.0%) | 131/150 (87.3%) | 88 | 39 | 23 |

What this means for agents: twice as many tickets now reach the right team without anyone touching them, and Triage receives about a quarter of new tickets instead of most of them. The price is more misrouted tickets, about 15% of new tickets compared with 3% before. Agents correct those with a reason, and every correction shows in the routing accuracy report. Admins who prefer fewer wrong routes can raise the gate on the Routing page. At 0.65 the first new model sent 19 tickets to the wrong team and 90 to Triage.

Per-form figures are in [ACCURACY.md](ACCURACY.md). Romanised Bangla (Banglish) is the weakest form for category at 63.3%. The fresh set's script column shows 89.3% because its writer labelled Hindi and Bangla tickets containing Latin brand names (GST, UPI) as native script, while this app calls any ticket with both alphabets "mixed". The language is right on all 150.

### The synthetic test split, used a third time

On the unchanged synthetic test split, category rose from 93/120 to 96/120. Urgency fell from 76/120 to 68/120, and Triage fell from 70% to 43%. The test urgency phrases are few and very specific, so one model fitting them less closely moves that number a lot. The fresh set, with 150 varied tickets, is the better estimate.

### Security escalation

The three testers found that the hacked-account and ransomware rule missed everyday spellings and fired on harmless questions. Across their 24 real incidents it caught only 8, and it wrongly escalated 9 harmless questions. The rule now covers:

1. Short forms and spellings: acc, a/c, id, आईडी, আইডি, एकाउंट, এ্যাকাউন্ট, hak, हेक, কব্জা with or without the nukta, and ransomware misspellings in all three scripts.
2. Both word orders, so "किसी ने हैक कर लिया मेरा अकाउंट" is caught.
3. Takeovers described without the word "hack", such as "someone else is using my account" or a stranger changing the password.
4. Encrypted files together with a ransom demand.

Questions, training requests and denials such as "ransomware se kaise bache?" or "account hack hoy nai" no longer escalate, unless the same ticket also describes harm happening. On the testers' tickets the rule now catches 23 of 24 real incidents with no false alarms. That set guided the changes, so it is not an independent estimate. On the 600 samples and the extra training rows it raises no false alarms. The phrases are kept as tests in `tests/test_routing.py`.

On the blind fresh set, which never guided the rule, it fires on 2 of the 15 urgent security tickets and on none of the other 135. With the classifier included, 10 of the 15 reach Security as urgent, 4 go to Triage, and 1 goes to Technical. The rule is a safety net for clear reports, and the fresh set shows that most incidents still depend on the classifier.

## Operational reports

- Count tickets by their current effective language and category for a selected intake date range. Include an Uncertain group when a label is unresolved.
- Compare the original assigned queue with the latest queue judged correct for the initial decision. Divide matches by tickets whose initial routes have been reviewed. Display reviewed and total ticket counts alongside the result. A reroute from Triage to an owning queue can record a valid triage decision or an initial-routing error, as judged by the agent. Operational transfers do not change this metric.
- Measure first response time from ticket creation to the first public staff reply. Show the count with a reply, median response time, and the unanswered count for context. A draft or internal note leaves the ticket unanswered.

## Native-speaker reply review

Generate 20 drafts across Hindi and Bangla, including romanised cases, and arrange coverage with speakers of the languages reviewed. For every reviewed draft, record the ticket ID, language/script, issues, and any correction. Ask the reviewer to check meaning, tone, natural wording, script choice, usable next steps, and invented details or promises. Fix prompt or terminology issues, regenerate affected cases, and record the actual review outcome.
