# Was the original booking billed at the quoted price?

Run from the Timbre repository root with Python 3.11+ and SQLite JSON functions. No package install is needed.

```sh
python3 -B sql-proof/check.py
```

The default exercise runs the synthetic pilot, recovers Cedar after the calendar interruption and submits the same invoice twice. The [SQL query](reconcile.sql) should find one match at NOK 540.00. In memory, the exercise adds NOK 0.01 to the invoice, then removes the invoice. Reopening the original files must return the original match.

To investigate a saved synthetic desk instead, stop the desk after registering an invoice and supply its data directory.

```sh
python3 -B sql-proof/check.py .timbre-desk
```

Both source databases open read-only. The register is copied into memory. Stop the desk first because the two files do not share a point-in-time snapshot. Exit 0 means a nonempty match, 1 means an empty or discrepant result and 2 means the sources could not be read. A missing register file is unavailable evidence, distinct from a register missing one invoice.

The query starts with the union of calendar and invoice booking IDs so an unmatched record survives the joins. It checks the quote and receipt references before comparing integer amounts. Positive deltas mean the invoice is higher. Hold a discrepancy for coordinator review before any retry. This check cannot prove consent or payment, or detect records absent from both sources.
