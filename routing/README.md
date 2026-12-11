# Where should a studio message go?

When the desk opens, staff have to distinguish new enquiries from questions about the venue, changes to existing bookings and billing issues. This local Python example suggests a queue for each inbox row. Staff retain the decision. The classifier has no access to the calendar, approvals or payments.

## Run from the project root

```sh
python3 -m routing
python3 -m routing fixtures/requests.json
python3 -m routing --evaluate
python3 -m unittest routing.test_routing
```

The first two commands read the same fictional inbox and return a JSON array of request IDs and queues. Duplicate rows stay in order so the caller can reconcile them with the input. Use opaque IDs. The CLI does not echo messages or customer fields. Only the text enters the classifier.

```python
from routing import suggest

suggest("Når åpner dørene?")  # policy
suggest("...")                 # staff
```

## Model and handoff

The model learns one centroid per queue from [60 synthetic messages](train.json), ten per language and queue. It case-folds the text, extracts character trigrams from each word, gives rarer trigrams more weight using inverse document frequency and normalizes each vector. The closest centroid by cosine similarity provides the suggestion. Only the fitted weights and centroids are cached.

An empty input, an input longer than 512 characters, a top score below 0.12 or a lead below 0.04 sends the message to staff. Scores measure similarity. They are uncalibrated. The training examples and thresholds were fixed before examining results on the separate [36 synthetic evaluation cases](heldout.json).

## What failed

Rows show the intended queue. Columns show the suggestion, including uncertain messages sent to staff.

| Intended | Booking | Policy | Staff |
| --- | ---: | ---: | ---: |
| Booking | 11 | 0 | 1 |
| Policy | 0 | 10 | 2 |
| Staff | 4 | 0 | 8 |

The classifier matched **29 of 36** intended queues. Always sending every case to staff matched **12 of 36**. Six of the classifier's staff suggestions came from abstention. The always-staff baseline preserves all twelve cases requiring staff. The classifier misses four of them.

The four messages incorrectly suggested for booking concerned a duplicate charge, a schedule change, missing equipment and a cancellation. Three other enquiries went to staff instead of their intended queue, covering a drum booth and two bicycle questions. The evaluation command prints every error by label, language and one-based position within its group.

These hand-authored examples measure behavior on this set only. A pilot would first record suggestions alongside independent desk decisions, review every missed escalation and evaluate any revised model on fresh cases. No customer outcome or time saving has been measured.

## Decide whether to rely on a suggestion

```sh
python3 -m routing.review --miss-cost 5 --details
python3 -m routing.review --miss-cost 10
python3 -m routing.review --json
```

The review scores three policies on the same [24 authored challenge messages](challenge.json), with four per language and intended queue. Existing reservations, billing problems, and hazards take precedence over generic questions about availability or the venue. The cases include paired messages with similar wording but different intent, alongside informal enquiries. The labels are authored expectations with a reason for each case.

The challenge was kept separate from the 60 development messages and the already-seen 36 historical cases above. Before running it, the comparison was fixed to the existing classifier, the same classifier with twice the required score lead (0.08 instead of 0.04), and staff-only routing. The trained model, existing thresholds, and live recommendations stay as they were. The wider margin is evaluated only in the review. The comparison did not tune on challenge results. The published challenge is now inspectable, so it should not be treated as a fresh holdout for future changes.

| Policy | Exact routes | Staff workload | Missed escalations | Unnecessary handoffs | Cost at 5:1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Existing classifier | 20/24 | 6 | 3 | 1 | 16 |
| Wider margin | 15/24 | 11 | 3 | 6 | 21 |
| Staff only | 8/24 | 24 | 0 | 16 | 16 |

Cost units are illustrative. Each missed staff escalation costs the chosen weight and each unnecessary staff handoff costs one. Booking-to-policy and policy-to-booking mistakes are counted separately. At 5:1 the existing classifier and staff-only tie overall. Staff-only leads in English (8 versus 11), while the existing classifier leads in Norwegian (5 versus 8). At 10:1 staff-only scores 16, compared with 31 for the baseline and 36 for the wider margin.

The wider margin sends five additional routine enquiries to staff and catches none of the three misses. Both classifiers send changes to confirmed sessions to booking in **EN-01** and **NO-01**. Both send a sparking socket to policy in **EN-03**. At a desk where a missed escalation outweighs the extra workload shown here, keep staff as the default and use the suggestions as a second opinion. The results describe this synthetic exercise and do not estimate customer outcomes, live error rates, or language-wide performance.
