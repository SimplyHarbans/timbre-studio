# Timbre · booking a rehearsal room reliably

[Try the interactive demo](https://harbans-grewal.jocundkoi8192.chatgpt.site/#timbre) · [Browse the portfolio](https://harbans-grewal.jocundkoi8192.chatgpt.site/)

A five-piece ensemble needs step-free access. Someone takes the quoted room. The next room costs more. The visitor approves it, then the network drops. Should the desk try again?

Timbre is an independent engineering project about those decisions. It combines a working Python and SQLite booking service, a retrieval benchmark and a bilingual evaluation for model responses. All examples are fictional.

## Start here

Requires Python 3.11 or later. No pip install, API keys or external services. On Windows, substitute `py -3` for `python3`.

```sh
python3 run_checks.py
python3 studio-lab/app.py
```

Open [the local desk](http://127.0.0.1:8765). Choose four players, 10:00 and step-free access. Simulate a competing booking. Confirm the original quote and inspect the conflict. Ask for another quote, accept the new price and save the receipt. Restart the server, refresh the same browser tab and retry. Compare the two booking IDs.

## Three engineering decisions

| Question | Implementation | Evidence |
| --- | --- | --- |
| Did we already book the room? | [Booking desk](studio-lab) rechecks availability inside a transaction. The reservation and its receipt commit together. | Four-process contention, lost responses, failed writes and restart recovery |
| Which policy can we cite? | [Retrieval](policy-lab) checks venue, date, evidence strength and conflicting active clauses. | [18 authored examples](policy-lab/RESULTS.md), including one missed synonym |
| Can we understand a request without acting on it? | [Interpretation](interpret-lab) scores English and Norwegian responses against a typed contract. | 16 messages and an offline grader with its own tests |

## What the checks measure

The offline suite includes 16 booking tests, 12 quote scenarios, seven retrieval tests and seven grader tests. Plain keyword ranking gave 7 correct decisions on 18 authored cases. Adding scope rules and abstention gave 17. Both missed “bike” versus “bicycle”. These examples test specific design choices. More unseen questions and real users would be needed to estimate performance. No model has been scored or connected to the calendar.

## Limits and the next experiment

This is a local single-operator demo with a fictional calendar, one date and no payments. The SQLite file stays on disk. To start a disposable calendar use `python3 studio-lab/app.py --database :memory:`.

For a future pilot I would first observe how coordinators handle requests today. I would track completed requests, incorrect bookings, handoffs, handling time and cost per accepted request. A repeated or unapproved booking would stop the pilot.

Built with AI assistance. The decisions, tests and synthetic fixtures are included for independent inspection.
