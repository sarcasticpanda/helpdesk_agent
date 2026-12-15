# Ticket classification evaluation

- Dataset SHA-256 `79db0b7b5a5ec400821ecad3325d0f6b53c1ff8191aad019fe919d47aa1a2f59`
- Reproduce with `python -m scripts.evaluate --output docs/ACCURACY.md`
- scikit-learn 1.10.0 and py3langid 0.4.0
- Training rows only. Character 2–5-grams, word 1–2-grams for category and urgency, and logistic regression with C=8.
- Routing tests use the default category queues and a confidence gate of 0.45.
- The assignment target is 95% language accuracy on the full sample. The held-out test estimates performance on unseen synthetic scenarios.
- Evaluating real tickets is necessary to estimate production accuracy.

## Full sample, including training and validation

| Gold group | Tickets | Language | Script | Category | Urgency | Abstentions L/S/C/U | Triage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| All | 600 | 600/600 (100.0%) | 600/600 (100.0%) | 533/600 (88.8%) | 508/600 (84.7%) | 0/0/0/0 | 180/600 (30.0%) |
| English | 120 | 120/120 (100.0%) | 120/120 (100.0%) | 106/120 (88.3%) | 104/120 (86.7%) | 0/0/0/0 | 41/120 (34.2%) |
| Hindi | 240 | 240/240 (100.0%) | 240/240 (100.0%) | 214/240 (89.2%) | 201/240 (83.8%) | 0/0/0/0 | 70/240 (29.2%) |
| Bangla | 240 | 240/240 (100.0%) | 240/240 (100.0%) | 213/240 (88.8%) | 203/240 (84.6%) | 0/0/0/0 | 69/240 (28.7%) |
| Hindi native | 120 | 120/120 (100.0%) | 120/120 (100.0%) | 107/120 (89.2%) | 101/120 (84.2%) | 0/0/0/0 | 40/120 (33.3%) |
| Hinglish | 120 | 120/120 (100.0%) | 120/120 (100.0%) | 107/120 (89.2%) | 100/120 (83.3%) | 0/0/0/0 | 30/120 (25.0%) |
| Bangla native | 120 | 120/120 (100.0%) | 120/120 (100.0%) | 106/120 (88.3%) | 98/120 (81.7%) | 0/0/0/0 | 37/120 (30.8%) |
| Banglish | 120 | 120/120 (100.0%) | 120/120 (100.0%) | 107/120 (89.2%) | 105/120 (87.5%) | 0/0/0/0 | 32/120 (26.7%) |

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
| All | 120 | 120/120 (100.0%) | 120/120 (100.0%) | 80/120 (66.7%) | 72/120 (60.0%) | 0/0/0/0 | 96/120 (80.0%) |
| English | 24 | 24/24 (100.0%) | 24/24 (100.0%) | 17/24 (70.8%) | 13/24 (54.2%) | 0/0/0/0 | 20/24 (83.3%) |
| Hindi | 48 | 48/48 (100.0%) | 48/48 (100.0%) | 32/48 (66.7%) | 29/48 (60.4%) | 0/0/0/0 | 36/48 (75.0%) |
| Bangla | 48 | 48/48 (100.0%) | 48/48 (100.0%) | 31/48 (64.6%) | 30/48 (62.5%) | 0/0/0/0 | 40/48 (83.3%) |
| Hindi native | 24 | 24/24 (100.0%) | 24/24 (100.0%) | 15/24 (62.5%) | 16/24 (66.7%) | 0/0/0/0 | 20/24 (83.3%) |
| Hinglish | 24 | 24/24 (100.0%) | 24/24 (100.0%) | 17/24 (70.8%) | 13/24 (54.2%) | 0/0/0/0 | 16/24 (66.7%) |
| Bangla native | 24 | 24/24 (100.0%) | 24/24 (100.0%) | 14/24 (58.3%) | 15/24 (62.5%) | 0/0/0/0 | 21/24 (87.5%) |
| Banglish | 24 | 24/24 (100.0%) | 24/24 (100.0%) | 17/24 (70.8%) | 15/24 (62.5%) | 0/0/0/0 | 19/24 (79.2%) |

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
| All | 120 | 120/120 (100.0%) | 120/120 (100.0%) | 93/120 (77.5%) | 76/120 (63.3%) | 0/0/0/0 | 84/120 (70.0%) |
| English | 24 | 24/24 (100.0%) | 24/24 (100.0%) | 17/24 (70.8%) | 19/24 (79.2%) | 0/0/0/0 | 21/24 (87.5%) |
| Hindi | 48 | 48/48 (100.0%) | 48/48 (100.0%) | 38/48 (79.2%) | 28/48 (58.3%) | 0/0/0/0 | 34/48 (70.8%) |
| Bangla | 48 | 48/48 (100.0%) | 48/48 (100.0%) | 38/48 (79.2%) | 29/48 (60.4%) | 0/0/0/0 | 29/48 (60.4%) |
| Hindi native | 24 | 24/24 (100.0%) | 24/24 (100.0%) | 20/24 (83.3%) | 13/24 (54.2%) | 0/0/0/0 | 20/24 (83.3%) |
| Hinglish | 24 | 24/24 (100.0%) | 24/24 (100.0%) | 18/24 (75.0%) | 15/24 (62.5%) | 0/0/0/0 | 14/24 (58.3%) |
| Bangla native | 24 | 24/24 (100.0%) | 24/24 (100.0%) | 20/24 (83.3%) | 11/24 (45.8%) | 0/0/0/0 | 16/24 (66.7%) |
| Banglish | 24 | 24/24 (100.0%) | 24/24 (100.0%) | 18/24 (75.0%) | 18/24 (75.0%) | 0/0/0/0 | 13/24 (54.2%) |

### Language comparison

| Gold writing form | General language library | Trained without script evidence | Trained with script evidence |
| --- | ---: | ---: | ---: |
| English | 24/24 (100.0%) | 24/24 (100.0%) | 24/24 (100.0%) |
| Hindi native | 24/24 (100.0%) | 24/24 (100.0%) | 24/24 (100.0%) |
| Hinglish | 0/24 (0.0%) | 24/24 (100.0%) | 24/24 (100.0%) |
| Bangla native | 24/24 (100.0%) | 24/24 (100.0%) | 24/24 (100.0%) |
| Banglish | 0/24 (0.0%) | 24/24 (100.0%) | 24/24 (100.0%) |

Most held-out tickets required agent triage at this confidence gate, limiting automatic routing coverage.

## Validation routing thresholds

| Confidence gate | Routed without Triage | Category matches among routed | Urgency matches among routed |
| ---: | ---: | ---: | ---: |
| 0.35 | 61/120 (50.8%) | 55/61 (90.2%) | 35/61 (57.4%) |
| 0.40 | 35/120 (29.2%) | 33/35 (94.3%) | 21/35 (60.0%) |
| 0.45 | 24/120 (20.0%) | 24/24 (100.0%) | 16/24 (66.7%) |
| 0.50 | 14/120 (11.7%) | 14/14 (100.0%) | 10/14 (71.4%) |
| 0.55 | 9/120 (7.5%) | 9/9 (100.0%) | 8/9 (88.9%) |
| 0.60 | 5/120 (4.2%) | 5/5 (100.0%) | 5/5 (100.0%) |
| 0.65 | 3/120 (2.5%) | 3/3 (100.0%) | 3/3 (100.0%) |
| 0.70 | 2/120 (1.7%) | 2/2 (100.0%) | 2/2 (100.0%) |

## Routing checks on fresh messages

| Scenario | Expected | Observed queue | Observed urgency | Result |
| --- | --- | --- | --- | --- |
| English account compromise | security / urgent | security | urgent | Pass |
| Hinglish account compromise | security / urgent | security | urgent | Pass |
| Hindi account compromise | security / urgent | security | urgent | Pass |
| Bangla account compromise | security / urgent | security | urgent | Pass |
| Banglish account compromise | security / urgent | security | urgent | Pass |
| Ransomware report | security / urgent | security | urgent | Pass |
| Ordinary password reset | No incident escalation | account | normal | Pass |
| Ransomware training request | No incident escalation | triage | urgent | Pass |
| Undetermined message | triage | triage | undetermined | Pass |
