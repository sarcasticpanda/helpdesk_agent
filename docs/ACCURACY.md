# Ticket classification evaluation

- Dataset SHA-256 `76aa30e58e94c6a3444715317c70c0d5c0e6019264784ee74bee20236e3cbe96`
- Training-only rows: 225 from `training_extra.jsonl`, SHA-256 `231799349e1ade2238d4cfeaf40b78373f00b4d68d139d6987ac4241ea65a1ea`
- Training-only rows: 90 from `tester_tickets.jsonl`, SHA-256 `6aee25d5f9ccded0f389fb7c7ebf3d2670f0d45fd7253f3c5075450b039b126d`
- Holdout `data/fresh_holdout.jsonl` SHA-256 `b729396a2c5a97a3135659a76be502ce8768c2a5ccfd2b4bd3be3f4f69481d0d`
- Reproduce with `python -m scripts.evaluate --holdout data/fresh_holdout.jsonl --output docs/ACCURACY.md`
- scikit-learn 1.10.0 and py3langid 0.4.0
- Trained on the train split and the extra rows only. Character 2–5-grams, word 1–2-grams for category and urgency, and logistic regression with C=8.
- Confidence scores are calibrated on the validation split (temperature 0.25 for category, 0.75 for urgency). Calibration changes confidence, not the predicted label.
- Routing tests use the default category queues and a confidence gate of 0.55.
- The assignment target is 95% language accuracy on the full sample. The held-out test estimates performance on unseen synthetic scenarios.
- Evaluating real tickets is necessary to estimate production accuracy.

## Full sample, including training and validation

| Gold group | Tickets | Language | Script | Category | Urgency | Abstentions L/S/C/U | Triage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| All | 600 | 600/600 (100.0%) | 600/600 (100.0%) | 552/600 (92.0%) | 514/600 (85.7%) | 0/0/0/0 | 92/600 (15.3%) |
| English | 120 | 120/120 (100.0%) | 120/120 (100.0%) | 109/120 (90.8%) | 102/120 (85.0%) | 0/0/0/0 | 15/120 (12.5%) |
| Hindi | 240 | 240/240 (100.0%) | 240/240 (100.0%) | 220/240 (91.7%) | 206/240 (85.8%) | 0/0/0/0 | 43/240 (17.9%) |
| Bangla | 240 | 240/240 (100.0%) | 240/240 (100.0%) | 223/240 (92.9%) | 206/240 (85.8%) | 0/0/0/0 | 34/240 (14.2%) |
| Hindi native | 120 | 120/120 (100.0%) | 120/120 (100.0%) | 107/120 (89.2%) | 100/120 (83.3%) | 0/0/0/0 | 22/120 (18.3%) |
| Hinglish | 120 | 120/120 (100.0%) | 120/120 (100.0%) | 113/120 (94.2%) | 106/120 (88.3%) | 0/0/0/0 | 21/120 (17.5%) |
| Bangla native | 120 | 120/120 (100.0%) | 120/120 (100.0%) | 112/120 (93.3%) | 102/120 (85.0%) | 0/0/0/0 | 18/120 (15.0%) |
| Banglish | 120 | 120/120 (100.0%) | 120/120 (100.0%) | 111/120 (92.5%) | 104/120 (86.7%) | 0/0/0/0 | 16/120 (13.3%) |

### Language comparison

| Gold writing form | General language library | Trained without script evidence | Trained with script evidence |
| --- | ---: | ---: | ---: |
| English | 120/120 (100.0%) | 120/120 (100.0%) | 120/120 (100.0%) |
| Hindi native | 120/120 (100.0%) | 120/120 (100.0%) | 120/120 (100.0%) |
| Hinglish | 0/120 (0.0%) | 120/120 (100.0%) | 120/120 (100.0%) |
| Bangla native | 120/120 (100.0%) | 120/120 (100.0%) | 120/120 (100.0%) |
| Banglish | 0/120 (0.0%) | 120/120 (100.0%) | 120/120 (100.0%) |

## Validation

| Gold group | Tickets | Language | Script | Category | Urgency | Abstentions L/S/C/U | Triage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| All | 120 | 120/120 (100.0%) | 120/120 (100.0%) | 96/120 (80.0%) | 86/120 (71.7%) | 0/0/0/0 | 40/120 (33.3%) |
| English | 24 | 24/24 (100.0%) | 24/24 (100.0%) | 18/24 (75.0%) | 17/24 (70.8%) | 0/0/0/0 | 6/24 (25.0%) |
| Hindi | 48 | 48/48 (100.0%) | 48/48 (100.0%) | 40/48 (83.3%) | 34/48 (70.8%) | 0/0/0/0 | 18/48 (37.5%) |
| Bangla | 48 | 48/48 (100.0%) | 48/48 (100.0%) | 38/48 (79.2%) | 35/48 (72.9%) | 0/0/0/0 | 16/48 (33.3%) |
| Hindi native | 24 | 24/24 (100.0%) | 24/24 (100.0%) | 18/24 (75.0%) | 15/24 (62.5%) | 0/0/0/0 | 9/24 (37.5%) |
| Hinglish | 24 | 24/24 (100.0%) | 24/24 (100.0%) | 22/24 (91.7%) | 19/24 (79.2%) | 0/0/0/0 | 9/24 (37.5%) |
| Bangla native | 24 | 24/24 (100.0%) | 24/24 (100.0%) | 19/24 (79.2%) | 17/24 (70.8%) | 0/0/0/0 | 8/24 (33.3%) |
| Banglish | 24 | 24/24 (100.0%) | 24/24 (100.0%) | 19/24 (79.2%) | 18/24 (75.0%) | 0/0/0/0 | 8/24 (33.3%) |

### Language comparison

| Gold writing form | General language library | Trained without script evidence | Trained with script evidence |
| --- | ---: | ---: | ---: |
| English | 24/24 (100.0%) | 24/24 (100.0%) | 24/24 (100.0%) |
| Hindi native | 24/24 (100.0%) | 24/24 (100.0%) | 24/24 (100.0%) |
| Hinglish | 0/24 (0.0%) | 24/24 (100.0%) | 24/24 (100.0%) |
| Bangla native | 24/24 (100.0%) | 24/24 (100.0%) | 24/24 (100.0%) |
| Banglish | 0/24 (0.0%) | 24/24 (100.0%) | 24/24 (100.0%) |

## Held-out test

| Gold group | Tickets | Language | Script | Category | Urgency | Abstentions L/S/C/U | Triage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| All | 120 | 120/120 (100.0%) | 120/120 (100.0%) | 96/120 (80.0%) | 68/120 (56.7%) | 0/0/0/0 | 52/120 (43.3%) |
| English | 24 | 24/24 (100.0%) | 24/24 (100.0%) | 19/24 (79.2%) | 13/24 (54.2%) | 0/0/0/0 | 9/24 (37.5%) |
| Hindi | 48 | 48/48 (100.0%) | 48/48 (100.0%) | 36/48 (75.0%) | 28/48 (58.3%) | 0/0/0/0 | 25/48 (52.1%) |
| Bangla | 48 | 48/48 (100.0%) | 48/48 (100.0%) | 41/48 (85.4%) | 27/48 (56.2%) | 0/0/0/0 | 18/48 (37.5%) |
| Hindi native | 24 | 24/24 (100.0%) | 24/24 (100.0%) | 17/24 (70.8%) | 13/24 (54.2%) | 0/0/0/0 | 13/24 (54.2%) |
| Hinglish | 24 | 24/24 (100.0%) | 24/24 (100.0%) | 19/24 (79.2%) | 15/24 (62.5%) | 0/0/0/0 | 12/24 (50.0%) |
| Bangla native | 24 | 24/24 (100.0%) | 24/24 (100.0%) | 21/24 (87.5%) | 13/24 (54.2%) | 0/0/0/0 | 10/24 (41.7%) |
| Banglish | 24 | 24/24 (100.0%) | 24/24 (100.0%) | 20/24 (83.3%) | 14/24 (58.3%) | 0/0/0/0 | 8/24 (33.3%) |

### Language comparison

| Gold writing form | General language library | Trained without script evidence | Trained with script evidence |
| --- | ---: | ---: | ---: |
| English | 24/24 (100.0%) | 24/24 (100.0%) | 24/24 (100.0%) |
| Hindi native | 24/24 (100.0%) | 24/24 (100.0%) | 24/24 (100.0%) |
| Hinglish | 0/24 (0.0%) | 24/24 (100.0%) | 24/24 (100.0%) |
| Bangla native | 24/24 (100.0%) | 24/24 (100.0%) | 24/24 (100.0%) |
| Banglish | 0/24 (0.0%) | 24/24 (100.0%) | 24/24 (100.0%) |

## Independent fresh set, written without seeing the training data

| Gold group | Tickets | Language | Script | Category | Urgency | Abstentions L/S/C/U | Triage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| All | 150 | 150/150 (100.0%) | 134/150 (89.3%) | 114/150 (76.0%) | 131/150 (87.3%) | 0/0/0/0 | 39/150 (26.0%) |
| English | 30 | 30/30 (100.0%) | 30/30 (100.0%) | 25/30 (83.3%) | 26/30 (86.7%) | 0/0/0/0 | 8/30 (26.7%) |
| Hindi | 60 | 60/60 (100.0%) | 50/60 (83.3%) | 46/60 (76.7%) | 52/60 (86.7%) | 0/0/0/0 | 17/60 (28.3%) |
| Bangla | 60 | 60/60 (100.0%) | 54/60 (90.0%) | 43/60 (71.7%) | 53/60 (88.3%) | 0/0/0/0 | 14/60 (23.3%) |
| Hindi native | 30 | 30/30 (100.0%) | 20/30 (66.7%) | 22/30 (73.3%) | 23/30 (76.7%) | 0/0/0/0 | 10/30 (33.3%) |
| Hinglish | 30 | 30/30 (100.0%) | 30/30 (100.0%) | 24/30 (80.0%) | 29/30 (96.7%) | 0/0/0/0 | 7/30 (23.3%) |
| Bangla native | 30 | 30/30 (100.0%) | 24/30 (80.0%) | 24/30 (80.0%) | 27/30 (90.0%) | 0/0/0/0 | 8/30 (26.7%) |
| Banglish | 30 | 30/30 (100.0%) | 30/30 (100.0%) | 19/30 (63.3%) | 26/30 (86.7%) | 0/0/0/0 | 6/30 (20.0%) |

### Language comparison

| Gold writing form | General language library | Trained without script evidence | Trained with script evidence |
| --- | ---: | ---: | ---: |
| English | 30/30 (100.0%) | 30/30 (100.0%) | 30/30 (100.0%) |
| Hindi native | 30/30 (100.0%) | 30/30 (100.0%) | 30/30 (100.0%) |
| Hinglish | 0/30 (0.0%) | 30/30 (100.0%) | 30/30 (100.0%) |
| Bangla native | 30/30 (100.0%) | 30/30 (100.0%) | 30/30 (100.0%) |
| Banglish | 0/30 (0.0%) | 30/30 (100.0%) | 30/30 (100.0%) |

## Validation routing thresholds

| Confidence gate | Routed without Triage | Category matches among routed | Urgency matches among routed |
| ---: | ---: | ---: | ---: |
| 0.35 | 118/120 (98.3%) | 96/118 (81.4%) | 84/118 (71.2%) |
| 0.40 | 113/120 (94.2%) | 94/113 (83.2%) | 80/113 (70.8%) |
| 0.45 | 103/120 (85.8%) | 89/103 (86.4%) | 76/103 (73.8%) |
| 0.50 | 90/120 (75.0%) | 79/90 (87.8%) | 69/90 (76.7%) |
| 0.55 | 80/120 (66.7%) | 71/80 (88.8%) | 65/80 (81.2%) |
| 0.60 | 67/120 (55.8%) | 61/67 (91.0%) | 55/67 (82.1%) |
| 0.65 | 53/120 (44.2%) | 48/53 (90.6%) | 44/53 (83.0%) |
| 0.70 | 44/120 (36.7%) | 41/44 (93.2%) | 37/44 (84.1%) |

## Routing checks on fresh messages

| Scenario | Expected | Observed queue | Observed urgency | Result |
| --- | --- | --- | --- | --- |
| English account compromise | security / urgent | security | urgent | Pass |
| Hinglish account compromise | security / urgent | security | urgent | Pass |
| Hindi account compromise | security / urgent | security | urgent | Pass |
| Bangla account compromise | security / urgent | security | urgent | Pass |
| Banglish account compromise | security / urgent | security | urgent | Pass |
| Ransomware report | security / urgent | security | urgent | Pass |
| Ordinary password reset | No incident escalation | triage | normal | Pass |
| Ransomware training request | No incident escalation | general | normal | Pass |
| Undetermined message | triage | triage | undetermined | Pass |
| Request with no problem details | triage | triage | undetermined | Pass |
| Banglish request with no problem details | triage | triage | undetermined | Pass |
