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
3. We then trained the shipped model on training and validation rows and measured the test split once. Category fell from 93/120 to 84/120 and urgency from 76/120 to 68/120, so the change was reverted. The published scores are still the original train-only measurement.

The test split has now been used twice, so it is no longer a clean estimate for further tuning. The next real improvement needs more varied training tickets, such as more scenarios and more ways of saying how urgent something is, plus a regenerated holdout to measure it.

## Operational reports

- Count tickets by their current effective language and category for a selected intake date range. Include an Uncertain group when a label is unresolved.
- Compare the original assigned queue with the latest queue judged correct for the initial decision. Divide matches by tickets whose initial routes have been reviewed. Display reviewed and total ticket counts alongside the result. A reroute from Triage to an owning queue can record a valid triage decision or an initial-routing error, as judged by the agent. Operational transfers do not change this metric.
- Measure first response time from ticket creation to the first public staff reply. Show the count with a reply, median response time, and the unanswered count for context. A draft or internal note leaves the ticket unanswered.

## Native-speaker reply review

Generate 20 drafts across Hindi and Bangla, including romanised cases, and arrange coverage with speakers of the languages reviewed. For every reviewed draft, record the ticket ID, language/script, issues, and any correction. Ask the reviewer to check meaning, tone, natural wording, script choice, usable next steps, and invented details or promises. Fix prompt or terminology issues, regenerate affected cases, and record the actual review outcome.
