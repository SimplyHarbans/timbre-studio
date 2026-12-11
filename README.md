# Timbre · booking a rehearsal room reliably

[Try the interactive demo](https://simplyharbans.github.io/#timbre) · [Browse the portfolio](https://simplyharbans.github.io/)

A four-piece ensemble needs step-free access. Someone takes the quoted room. The next room costs more. The visitor approves it, then the network drops. Should the desk try again?

Timbre is a fictional studio for practising customer-facing engineering. Seven inbox deliveries become six requests. A conflict forces a new approval. The calendar process dies after saving the reservation. The desk recovers the receipt and hands one synthetic invoice to a separate register.

[Operator guide](PILOT.md) · [Inspect the recorded export](https://simplyharbans.github.io/pilot-report.json) · [Download the pilot with independent checks](https://simplyharbans.github.io/Timbre.zip)

## Run the entire shift in a browser

Download the bundle above or clone this repository. From the `timbre-studio` folder run

```sh
python3 live.py
```

Open the printed address on the same computer. Select **Start shift**, approve Birch, then approve Cedar. The local interface waits for your decisions while the calendar runs in a second process. Inspect the receipt and retry IDs, register the synthetic invoice, test a one-øre discrepancy and retry the original. Only one invoice should remain.

Save the report before pressing Ctrl-C. Run the same command again to try declining the replacement. Each server session owns one temporary shift and register. The public website runs its own smaller browser exercise and can open the saved report locally.

## Run a shift from the terminal

Python 3.11+ with the standard library is sufficient. Run from this directory with a fresh report name. On Windows substitute `py -3` for `python3`.

```sh
python3 pilot.py --out pilot-report.json
python3 -m billing pilot-report.json --db billing/register.sqlite3
python3 -m billing pilot-report.json --db billing/register.sqlite3
```

The first import should add one NOK 540 invoice. The second should add zero and replay one. The register is durable across invocations. Replay the same file for retries. Each new shift uses a fresh calendar and should use a separate register.

For a different outcome run `python3 pilot.py --interactive`. Approve Birch and decline the more expensive Cedar offer. The export should contain neither a reservation for the group nor an invoice. To inspect a file, choose **Pilot report** in the [browser exercise](https://simplyharbans.github.io/#timbre) and open your JSON locally.

## Try to break the handoff

The [cross-project runner](verify_shift.py) also needs Node 24 and the sibling directories included with the portfolio download. From the extracted `timbre-studio` directory run

```sh
python3 verify_shift.py --reconcile ../Angular2-/reconcile.ts --acceptance ../DataStructures_DesignPatterns_Python3/check_pilot.py
```

It feeds the same fresh report to the [TypeScript invoice checker](https://github.com/SimplyHarbans/Angular2-/blob/bbfaf6371ae6f5a90f348952c841be46e2863776/reconcile.ts), the [Python acceptance checks](https://github.com/SimplyHarbans/DataStructures_DesignPatterns_Python3/blob/b7910d2b8a79232ca296620d5277501da38c623e/check_pilot.py) and the [invoice register](billing/README.md). The runner increases the invoice by one øre, requires three independent rejections, then replays the original without duplicating the charge. These files run as local code. Use only trusted copies.

## Run the tests and explore the local calendar

```sh
python3 run_checks.py
python3 studio-lab/app.py
```

Open [the local desk](http://127.0.0.1:8765). Choose four players, 10:00 and step-free access. Simulate a competing booking. Confirm the original quote and inspect the conflict. Ask for another quote, accept the new price and save the receipt. Restart the server, refresh the same browser tab and retry. Compare the two booking IDs.

## Engineering decisions

| Question | Implementation | Evidence |
| --- | --- | --- |
| Did we already book the room? | [Booking desk](studio-lab) rechecks availability inside a transaction. The reservation and its receipt commit together. | Four-process contention, lost responses, failed writes and restart recovery |
| Which policy can we cite? | [Retrieval](policy-lab) checks venue, date, evidence strength and conflicting active clauses. | [18 authored examples](policy-lab/RESULTS.md), including one missed synonym |
| Can we understand a request without acting on it? | [Interpretation](interpret-lab) scores English and Norwegian responses against a typed contract. | 16 messages and an offline grader with its own tests |
| Can an inbox suggestion become a booking? | [Bilingual queue classifier](routing/README.md) runs in a separate step after the calendar closes. | 29/36 correct on synthetic held-out data. Four staff cases were misrouted. |
| Does a retry create a second bill? | [Invoice register](billing/README.md) validates approval and amount in one transaction. | Reimport, altered invoice and mixed-batch rollback tests |

## What the checks measure

The suite exercises the calendar, policy retrieval, interpretation, routing, pilot and register with automated tests and 12 quote scenarios. Plain keyword ranking gave 7 correct decisions on 18 authored cases. Adding scope rules and abstention gave 17. Both missed “bike” versus “bicycle”. These examples test specific design choices. More unseen questions and real users would be needed to estimate performance. The local classifier is advisory. Field proposals are authored fixtures. No live language model is connected.

## Limits and the next experiment

This is a local single-operator demo with a fictional calendar, one date and no payments. The standalone web calendar keeps its SQLite file on disk. The shift runner removes its temporary calendar when it finishes. To start a disposable calendar use `python3 studio-lab/app.py --database :memory:`.

For a future pilot I would first observe how coordinators handle requests today. I would track completed requests, incorrect bookings, handoffs, handling time and cost per accepted request. A repeated or unapproved booking would stop the pilot.

Built with AI assistance. The decisions, tests and synthetic fixtures are included for independent inspection.
