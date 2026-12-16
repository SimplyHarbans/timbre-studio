# Receiving the studio's invoice export

A studio may resend yesterday's file if a confirmation goes missing. This offline receiver keeps a SQLite register across processes so the operator can repeat an import without counting the same invoice twice. It uses synthetic data and never sends invoices or collects money.

## Run from the repository root

Use Python 3 with the standard library. Start with a fresh report path and a dedicated register.

```sh
python3 pilot.py --out pilot-report.json
python3 -m billing pilot-report.json --db billing/register.sqlite3
python3 -m billing pilot-report.json --db billing/register.sqlite3
python3 -m unittest -v billing.test_register
```

With the default scenario the first call adds one invoice for NOK 540.00. The second reads the same file in a fresh process and returns this summary.

```json
{"status":"accepted","added":0,"replayed":1,"total":1,"currency":"NOK","added_minor":0}
```

`total` counts all registered invoices. `added_minor` counts only amounts added in this transaction. Replay the original file to retry. A fresh pilot run can produce different booking IDs for the same request. Use a separate register for an independent exercise.

## How to investigate a mismatch

Change only `invoices[0].amount_minor` to `54001` (NOK 540.01) in a copy of the report. Import the copy against the same database. The process exits 1 with `status` set to `rejected`, a reason and `total` set to null. The whole batch is rejected. Replay the original to confirm that only the original record remains. Keep the failed file for investigation and correct the source of the discrepancy before retrying.

## What the register checks

The receiver reads `timbre.pilot.v1` directly. It links each booking to its quoted terms and approval, retires a conflicting offer and checks the replacement has fresh consent. The booking, invoice and export event must agree on identifiers, customer, NOK currency and integer amount. Routing suggestions have no authority. Duplicate claims in one batch are rejected.

Direct confirmations need no recovery events. If a response was lost, the register requires a restart, a recovered receipt and a matching retry before the booking. The lost response, receipt and retry must refer to the approved quote and command. Both receipts must identify the exported booking. When supplied, the recovery counters must agree with the event trail and show no unresolved confirmations.

One SQLite transaction records new invoices and checks existing ones. A reused request, booking, quote or approval command cannot support a different invoice. Any changed claim under a known invoice ID aborts the transaction, including earlier inserts in that batch.

This exercise checks consistency within a synthetic export and against prior accepted records. It cannot authenticate the issuer or prove customer consent outside the supplied events. Use only local test data.
