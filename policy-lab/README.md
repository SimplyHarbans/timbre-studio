# Timbre · Which workshop policy applies?

A fictional music collective has two venues. The Harbor studio changed its door-opening time in July. Pine has a different rule and conflicting evening group limits. Staff need a dated clause they can show a visitor, or a reason to ask for clarification.

## Try it

With Python 3.11+ and no packages, run the following commands from this directory. Windows users can replace `python3` with `py -3`.

```sh
python3 benchmark.py --venue Harbor --date 2030-06-30 --ask "When do doors open?"
python3 benchmark.py --venue Harbor --date 2030-07-01 --ask "When do doors open?"
python3 benchmark.py --venue Pine --date 2030-10-01 --ask "Evening group limit?"
python3 benchmark.py
python3 -m unittest -v
```

The first two questions should return H-01 and H-02 with verbatim text. The third should abstain. The benchmark prints Markdown. The tests compare it to [the saved report](RESULTS.md). To refresh after an intentional change run `python3 benchmark.py > RESULTS.md` in a UTF-8 shell and review the diff.

## What changed?

Both methods count distinct overlapping words, with a second point for each title hit. Plain search takes the top match, breaking ties by ID. The challenger filters by venue and validity day first. Dates include the start and exclude the end. A star means both venues. Missing venue permits shared clauses only. The challenger also abstains for fewer than two shared terms, less than half the query covered, tied top scores or conflicting active text under the same section.

Each row in `cases.json` contains a label, venue, date, question and expected clause ID. A null ID means the system should abstain. The grader checks the exact clause against `policies.json`, confirms venue and date, and checks the expected ID. It counts correct abstentions, unsupported answers and missed answerable questions separately.

Plain search got 7 of 18 decisions right. The challenger got 17, including seven correct abstentions. Both missed “Where can I park my bike?” because the clause uses “bicycle storage.” These are authored synthetic examples. They favor temporal and scope checks, combine several interventions and provide no independent estimate of generalization. Literal word overlap cannot verify the meaning of a generated answer.

## Next experiment

Have a second person or coding assistant prepare unseen English and Norwegian paraphrases and irrelevant questions before tuning. Compare filtering alone, filtering plus abstention and optional model-assisted query expansion. A model can suggest search terms but cannot author source text, change venue or date, or resolve conflicting rules. Return the exact clause from the corpus. Evaluate false answers separately from coverage, capture latency and cost, and ask venue staff to adjudicate disputed labels before any real pilot.
