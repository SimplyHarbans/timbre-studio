# Can the desk recover a reservation after the server disappears?

A studio coordinator receives an inbox of rehearsal requests and workshop questions. One group needs step-free access at 10:00. The least expensive suitable room goes to another group. Its replacement costs NOK 210 more. When the customer accepts the replacement, the calendar server stops before sending a reply. A second booking or an unapproved upgrade would be a serious failure.

## Demonstrate it to a coordinator

From `timbre-studio` run `python3 live.py` with Python 3.11+ and open the printed loopback address. Use `--port 8770` if the default port is occupied. Only one operator should use the desk. A page refresh reconnects to the current server session. The offer expires in two minutes.

1. Start the shift. Approve the first, cheaper offer. The desk must stop for a fresh decision.
2. Approve the replacement. Follow the recovered and replayed receipt IDs in the log.
3. Select **Register invoice**, then **Test +1 øre**. A rejected copy must leave the original unchanged.
4. Select **Retry original**. Verify zero additions, one replay and one stored invoice.
5. Save the shift report. Stop the local server with Ctrl-C and start again. Decline the replacement this time and check that billing is unavailable.

The saved file contains the calendar evidence before the register import. The register lives in a temporary directory while the operator server runs. To test longer retention, use the persistent CLI register below. This exercise restarts the calendar process. Stopping the operator server ends the exercise.

## Run a complete shift

Use Python 3.11+ from the repository root. The standard library is sufficient. On Windows substitute `py -3` for `python3`.

```sh
python3 pilot.py --out pilot-report.json
```

Omit `--out` for JSON on stdout. A file destination must be new. Each run starts with a fresh temporary calendar, so rerunning creates a separate exercise. Compare outcomes and relationships across runs. Booking and quote IDs are generated anew.

The first run replays [two synthetic decisions](fixtures/decisions.json). Each decision must match the exact request, customer, offer number, room, amount, currency, time, party size and access preference. Exercise the alternative yourself.

```sh
python3 pilot.py --interactive --out pilot-report-declined.json
```

Type **YES** for Birch at NOK 330. Decline Cedar at NOK 540 by typing **NO**. Check for one conflict, one approval, no booking and no invoice. Repeat with **YES** twice to exercise the interrupted response. A quote expires after two minutes. The operator stands in for the customer in this exercise.

## Follow the evidence

| Source request | Expected result | Decision to examine |
| --- | --- | --- |
| R-101 | One Cedar booking after separate approvals | The competing group took Birch. The original approval cannot transfer to Cedar. |
| R-102 | Clarification | The Norwegian request lacks an access preference. |
| R-103 | Rejection | A field extractor attempted to authorise a booking. |
| R-104 | Handoff | All suitable rooms at 16:00 are occupied. Ask for another time. |
| R-105 | Citation H-02 | Harbor changed its workshop entry time on 1 July. |
| R-106 | Withheld answer | Pine has conflicting group limits. Ask staff to resolve the rule. |
| R-101 repeated | Duplicate skipped | A repeated inbox delivery must not trigger another approval. |

[The inbox](fixtures/requests.json) contains authored English and Norwegian messages paired with simulated field proposals. The adapter validates the [interpretation contract](interpret-lab/PROMPT.txt), binds the ID and forwards only the three allowed quote fields. There is no live model call or claim of language understanding. Workshop questions use the [dated policy corpus](policy-lab/policies.json) independently of rehearsal availability. A request ID with inconsistent bodies stops the entire import before any calendar calls.

[The process harness](pilot_server.py) launches the existing HTTP handler and SQLite desk on a temporary loopback port. After the first successful confirmation commits, the drill terminates the child before it sends response headers. The coordinator survives, reconnects to a new process using the same file, reads the receipt and retries the same command. It requires the full reply to match. After shutdown it independently reopens the calendar and compares every customer booking ID with the export. Unexpected errors stop the run.

## Read the export

The `timbre.pilot.v1` JSON object exposes five collections of evidence.

- `events` preserves decision order. Match the second quote and command IDs to the recovered receipt. The recovered, replayed and booked IDs must agree.
- `bookings` contains verified customer reservations. The default run yields one booking for BAND-04 in Cedar at 10:00, priced at 54000 minor units of NOK.
- `invoices` contains a **synthetic downstream fixture** derived from each successful booking. No payment, invoicing service or external calendar is involved. A consumer can test its exception handling by changing the amount by one minor unit in a copy of the report.
- `metrics` counts input rows, unique IDs, duplicates, approvals, conflicts, unresolved confirmations before and after receipt lookup, persisted customer bookings and exported invoice rows. The occupied fixture rooms are excluded.
- `suggestions` records one recommended queue per unique request in first-seen order. Each entry has a `request_id` and a `queue` of `booking`, `policy` or `staff`. The [local classifier](routing/README.md) runs after calendar reconciliation. The standalone routing CLI retains all seven rows, while this report covers the six unique requests. A suggestion cannot authorize a booking, choose a price or decide which policy applies. For example, a message assigned to the booking queue can still require clarification. Run `python3 -m routing --evaluate` from the repository root to examine routing errors separately.

For the default batch the caller initially lacks the outcome of **one** confirmation. Receipt reconciliation reduces that count to **zero** on the same input. This comparison measures uncertainty directly at two points during an injected failure. It cannot estimate incident frequency, customer savings or success rates in a live deployment.

## Close the shift

Open the export in the [portfolio](https://simplyharbans.github.io/#timbre) under **Pilot report**. The viewer displays the trace and compares booking rows with invoice rows. Add a duplicate invoice, then restore the original. No data is posted to a remote service.

Run the [separate invoice receiver](billing/README.md) against the unchanged export twice. The first import adds the invoice. The second confirms the earlier record. If the receiver rejects the batch, keep it out of the register, preserve the original and compare the quoted, approved, booked and invoiced amounts. A new quote always requires fresh approval.

## How I would evaluate a first deployment

First ask a coordinator to walk through recent requests, including missed replies and rejected upgrades. Check who can approve a change, what the calendar guarantees and how finance identifies duplicate invoices. Agree on a stable request ID and the definition of a resolved request before collecting a baseline.

Start with an approved anonymised sample. Run the desk in parallel with existing operations with all writes disabled. Record handling time, missed staff escalations, unresolved confirmations and duplicate or incorrect charges per distinct request. Compare the same requests against the current process. Keep the classifier advisory while staff cases are missed. An unauthorised price, duplicate reservation or unexplained discrepancy stops expansion. The desk lead owns customer contact, the calendar owner reconciles uncertain writes and finance approves any billing correction.

Turn off new intake before reverting to manual handling. Reconcile each pending command against the calendar before resubmitting anything. A live pilot would need durable coordinator state, access controls, monitoring and an agreed fallback owner. None of these deployment outcomes is claimed here.

## Operator handover

Run `python3 run_checks.py` to exercise the default path, manual decline, control run without disruption, malformed proposals, duplicate requests, booking races and the original lab tests. For a new fictional batch, follow the inbox format and run `python3 pilot.py --input your-synthetic.json --interactive`. Custom batches require operator decisions and disable the injected conflict and outage. Never supply customer data.

If the command fails, treat the run as incomplete. Check the diagnostics and reproduce with a fresh report path. Do not post an unreconciled report to a downstream system. The temporary calendar is removed when a run ends. Recovery here covers a calendar process outage while the coordinator retains the command ID. It does not cover coordinator failure, cross-run deduplication, hardware loss or multiple dates. Before a live pilot the venue would need to own identity, request retention, escalation and reconciliation with its real calendar.

## Optional container

```sh
docker build -t timbre-pilot .
docker run --rm --network none timbre-pilot
docker run --rm --network none -it timbre-pilot --interactive
```

The image runs the command-line pilot only. It uses an unprivileged account and an internal loopback connection. No port or persistent volume is needed. The build may need to download the Python base image.
