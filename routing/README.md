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
