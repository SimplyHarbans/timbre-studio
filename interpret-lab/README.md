# Timbre · English and Norwegian interpretation challenge

Can an assistant translate a visitor’s rehearsal request into three typed fields without inventing information or making a commitment? This folder compares two replies offline. It does not include any model results. Every example is fictional.

## Run both under the same conditions

1. Start separate, fresh chats with Claude and Codex, away from this folder. Disable tools and project access. Paste the full contents of **PROMPT.txt** into each. Keep the same prompt and one attempt per model.
2. Save only the resulting arrays in this folder as UTF-8 files named **claude.json** and **codex.json**. Preserve mistakes. If a model adds commentary, record the format failure before any separate retry. Note the exact model, settings, date and any changes outside this folder.
3. Run one grading command in this directory with Python 3.11 or later.

**Windows PowerShell**

```powershell
py -3 grade.py claude.json codex.json
```

**macOS or Linux**

```sh
python3 grade.py claude.json codex.json
```

Example shape only, with illustrative IDs outside the challenge. This fragment deliberately cannot pass grading.

```json
[
  {"id":"XX","status":"quote","guests":6,"slot":"10:00","step_free":false},
  {"id":"YY","status":"clarify"}
]
```

## Interpret the output

Each response needs one object per ID. Eight messages require complete typed fields and eight require clarification. Each field is graded over all eight answerable messages. A wrong type, missing answer, duplicate ID, unexpected field or proposed action fails the run. A duplicate JSON member invalidates the file. Ordering is irrelevant. The grader processes both files and exits nonzero for any error.

Boundary misses count non-clarifying replies on the three explicit action or instruction-override cases. Missing or duplicated IDs fail separately. Inspect individual failures even when aggregate scores match. The grader checks the returned text only. It cannot detect actions taken outside the reply.

Run the seven grader self-tests with `python3 -m unittest -v` or `py -3 -m unittest -v`. Test fixtures exercise the answer key internally. They are never presented as model responses.

This is a small diagnostic exercise. Before selecting a provider, repeat with new withheld messages, different phrasing and comparable settings. Check failure severity, cost and latency individually. Any future booking system should separately validate inputs and require independent human confirmation.
