# Timbre · Booking recovery with Python and SQL

[Portfolio in one minute](https://simplyharbans.github.io/#overview) · [How I would handle a missing confirmation at the desk](https://simplyharbans.github.io/blog/invisible-booking/)

## The reservation committed. The coordinator saw no reply.

A second attempt should recover the same reservation at the accepted price. This implementation lets me stop the process, restart it and compare the receipt with the stored booking and finance records.

[Run the portfolio checks](verify_portfolio.py) · [Inspect the SQL](sql-proof/reconcile.sql) · [Read the pilot criteria](PILOT.md)

This repository contains the Python pilot and its original desk format. The current signed-in Spring application has its own database. Choose the checker that understands the export you have.

[Open the original desk](https://simplyharbans.github.io/desk/) · [Run the Spring service](https://github.com/SimplyHarbans/studio-schedule-approvals/tree/main/intake) · [Verify the current format](https://github.com/SimplyHarbans/timbre-acceptance/tree/master/workspace-review)

## Reproduce a lost confirmation across a process restart

For a standalone run, use Python 3.11+ and follow the [restart exercise](#run-the-entire-shift-in-a-browser). Check the recovered room and price against the approved offer, then register the invoice and choose **Retry original**. The register should still contain one invoice. The optional [cross-project checks](#run-the-cross-project-checks) also need seven sibling projects, Node 24 and a full JDK 17 or newer.

## Original desk exercise and case-review format

[Open the desk](https://simplyharbans.github.io/desk/) · [Customer problem and pilot criteria](https://simplyharbans.github.io/desk/#field) · [Evaluate AI intake](https://simplyharbans.github.io/desk/#ai)

- Use the [guest desk](https://simplyharbans.github.io/desk/) for the steps below. In the [Spring Boot 4.2 staff application](https://github.com/SimplyHarbans/studio-schedule-approvals/tree/main/intake), sign in, review the request and choose **Open classic desk** to use the same case format. **Create workspace request** starts a different workflow with its [own verifier](https://github.com/SimplyHarbans/timbre-acceptance/tree/master/workspace-review).
- Agree to Birch, let another band take it and approve Cedar. Lose the confirmation, reload, recover, then retry. The case keeps the original booking ID.
- Choose **Use the other room’s price for both**. In the guest desk, open the React and Angular comparison from the case. Both billing records say NOK 330. The agreement says NOK 540. Return to the desk, correct the difference and sign off.
- [Independently check the signed-off case](https://github.com/SimplyHarbans/timbre-acceptance/tree/master/case-review) from the JSON export. The file records a simulation, with no real musician identity or payment.

## Reproduce a process failure locally

The Python pilot in this repository runs a separate rehearsal shift with a bilingual inbox and a local booking calendar. Seven inbox deliveries become six requests. A conflict forces a new approval. The calendar process dies after saving the reservation. The desk recovers the receipt and hands one synthetic invoice to a separate register.

[Operator guide](PILOT.md) · [Queue suggestion review](routing/README.md)

[**Trace Cedar in React and Angular**](https://simplyharbans.github.io/studio-workspace/) · [**Would you release this change?**](https://simplyharbans.github.io/decision-study/) · [**Download the source bundle**](https://simplyharbans.github.io/Timbre.zip)

## Follow one decision across systems

Two records agree on NOK 330. The customer accepted Cedar at NOK 540. Should the invoice go out? Try the [recorded release comparison](https://simplyharbans.github.io/decision-study/) and inspect both checker outputs.

```mermaid
flowchart TD
    A["Musician approves Cedar"] --> B["Calendar commits booking and receipt"]
    B --> C{"Reply received?"}
    C -->|No| D["Recover the original receipt"]
    C -->|Yes| E["Confirmed booking"]
    D --> E
    E --> F["Invoice register"]
    E --> G["Shift report"]
    G --> H["Compare booking and invoice"]
    G --> I["Check approved terms and events"]
    F --> J["Audit against the stored quote"]
    B --> J
```

**Why two checks?** [TypeScript](https://github.com/SimplyHarbans/timbre-invoice-review) can prove that two rows agree. [Python](https://github.com/SimplyHarbans/timbre-acceptance) checks the expected terms of this specific scenario. The independent [SQL comparison](sql-proof/reconcile.sql) reads the calendar, quote, receipt and register from SQLite. Run `python3 -B sql-proof/check.py` to compare a replay with a NOK 0.01 overcharge and a missing invoice. The altered cases run in memory.

**How many bookings?** The [Kotlin reviewer](https://github.com/SimplyHarbans/submission-outcomes/tree/main/kotlin-review) connects the recovered receipt and retry to the original command. Three activity records describe one booking. Conflicting identifiers withhold the count.

**Who can move a booking?** [React](https://github.com/SimplyHarbans/studio-schedule-review) drafts a proposed room change. [Java](https://github.com/SimplyHarbans/studio-schedule-approvals) reviews it against a separate snapshot. The decision is for planning only. The separate Spring Security exercise demonstrates a second reviewer.

**What does the browser run?** [Independently built React and Angular panels](https://github.com/SimplyHarbans/simplyharbans.github.io/tree/main/studio-workspace) share a booking ID and read a recorded export. The [guest desk](https://simplyharbans.github.io/desk/) simulates a lost reply in browser storage. Run the Python desk below to see the calendar process actually exit.

## Run the cross-project checks

Extract the [source bundle](https://simplyharbans.github.io/Timbre.zip) and run this from `timbre-studio` with Python 3.11+, Node 24 and a full JDK 17 or newer. The runner executes local sibling sources, so use trusted checkouts.

```sh
python3 -B verify_portfolio.py
```

The [runner](verify_portfolio.py) passes one fresh synthetic shift through the two checkers, register, activity counter and scheduling rules. It also runs two separate studies. [Java calendar snapshots](https://github.com/SimplyHarbans/room-conflict-checker) feed a [JavaScript availability cache](https://github.com/SimplyHarbans/room-availability-cache). A [venue validator](https://github.com/SimplyHarbans/room-outline-validator) identifies crossed walls. These examples use their own fixtures. The browser builds, Kotlin reviewer and Spring approvals have separate checks described in their repositories.

## Run the entire shift in a browser

From the repository root, run with Python 3.11 or later.

```sh
python3 live.py
```

Open the coordinator link printed in the terminal on the same computer. Start the shift, review Birch, and save Cedar’s private recovery link before deciding on the replacement. A complete shift includes a downloadable report and the synthetic invoice register.

To demonstrate the loss of both the desk and the browser, use a fresh directory and the interruption flag.

```sh
python3 live.py --data-dir .timbre-desk/interruption --interrupt-after-commit
```

Approve Birch, save Cedar’s link outside the browser, then approve Cedar at NOK 540. The calendar and desk exit after the booking commits and before the desk sees the booking response. Close the browser, then restart on the same port with the same data directory.

```sh
python3 live.py --data-dir .timbre-desk/interruption
```

Open the saved recovery link in a fresh browser session. It shows the original booking ID, Cedar at 10:00, and the approved NOK 540.00 price. Open the **new** coordinator link and choose **Register invoice**. Select **Add NOK 0.01** to test a copy, then **Retry original**. The register retains one invoice. Select **Save recovered handoff** for a single-confirmation export, then use the [operator guide](PILOT.md#check-the-recovered-handoff) to check it independently.

## Run a shift from the terminal

Python 3.11+ with the standard library is sufficient. Run from this directory with a fresh report name. On Windows substitute `py -3` for `python3`.

```sh
python3 pilot.py --out pilot-report.json
python3 -m billing pilot-report.json --db billing/register.sqlite3
python3 -m billing pilot-report.json --db billing/register.sqlite3
```

The first import should add one NOK 540 invoice. The second should add zero and replay one. The register is durable across invocations. Replay the same file for retries. Each new shift uses a fresh calendar and should use a separate register.

For a different outcome run `python3 pilot.py --interactive`. Approve Birch and decline the more expensive Cedar offer. The export should contain neither a reservation for the group nor an invoice. To inspect the JSON, open [Timbre in the engineering studies](https://simplyharbans.github.io/engineering/#timbre). Expand **Try the booking, billing and policy exercises**, choose **Pilot report** and select the file under **Inspect your own run**. The file stays in the browser.

## Try to break the handoff

The [cross-project runner](verify_shift.py) also needs Node 24 and the sibling checker directories. From `timbre-studio` run

```sh
python3 verify_shift.py --reconcile ../timbre-invoice-review/reconcile.ts --acceptance ../timbre-acceptance/check_pilot.py
```

It feeds the same fresh report to the [TypeScript invoice checker](https://github.com/SimplyHarbans/timbre-invoice-review/blob/7bd735095a0e2206f6b1205fb4e04f4b155e836a/reconcile.ts), the [Python acceptance checks](https://github.com/SimplyHarbans/timbre-acceptance/blob/623b252c4656fc5c40570261cd8d344b70b096e9/check_pilot.py) and the [invoice register](billing/README.md). The runner raises the invoice from NOK 540.00 to NOK 540.01. All three checks must reject the change. Replaying the original must leave one invoice in the register. See the [recorded TypeScript and Python results](https://simplyharbans.github.io/decision-study/?case=invoice). These files run as local code. Use only trusted copies.

## Decide how to route the inbox

```sh
python3 -m routing.review --miss-cost 5 --details
```

Compare the existing advisory classifier, a wider similarity margin, and sending everything to staff. The [queue review](routing/README.md) explains the cost assumptions, the 24 new synthetic cases, and why a wider margin still misses some staff requests.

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
| Can an inbox suggestion become a booking? | [Bilingual queue classifier](routing/README.md) runs in a separate step after the calendar closes. | Historical 29/36 plus a separate bilingual challenge with escalation costs. |
| Does a retry create a second bill? | [Invoice register](billing/README.md) validates approval and amount in one transaction. | Reimport, altered invoice and mixed-batch rollback tests |

## What the checks measure

The suite exercises the calendar, policy retrieval, interpretation, routing, pilot and register with automated tests and 12 quote scenarios. Plain keyword ranking gave 7 correct decisions on 18 authored cases. Adding scope rules and abstention gave 17. Both missed “bike” versus “bicycle”. These examples test specific design choices. More unseen questions and real users would be needed to estimate performance. The local classifier is advisory. Field proposals are authored fixtures. No live language model is connected.

## Limits and the next experiment

This is a local single-operator demo with a fictional calendar, one date and no payments. The standalone web calendar keeps its SQLite file on disk. The shift runner removes its temporary calendar when it finishes. To start a disposable calendar use `python3 studio-lab/app.py --database :memory:`.

For a future pilot I would first observe how coordinators handle requests today. I would track completed requests, incorrect bookings, handoffs, handling time and cost per accepted request. A repeated or unapproved booking would stop the pilot.

Built with AI assistance. The decisions, tests and synthetic fixtures are included for independent inspection.

---

[Harbans Singh Grewal](https://github.com/SimplyHarbans) · [Software Delivery Intelligence](https://simplyharbans.github.io/ai-engineering/#walkthrough) · [Studio architecture](https://simplyharbans.github.io/timbre/) · [All components](https://simplyharbans.github.io/#projects) · [Engineering blog](https://simplyharbans.github.io/blog/) · [CV](https://simplyharbans.github.io/cv/)
