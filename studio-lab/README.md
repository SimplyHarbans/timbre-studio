# Timbre · The studio desk

Four musicians need step-free access. The cheapest room has stairs. A second group may take the accessible room while the first group decides. Worse, a coordinator might click **Confirm** just as the server connection drops. How do we recover without booking twice or accepting a higher price?

This local Python demo has one fictional date, three rooms, three start times and a real SQLite transaction. The studio has no external calendar, customers, payment service or live model connection. A handoff displays advice to contact the studio.

## Try it locally

Use Python 3.11 or later with the standard library. On Windows replace `python3` with `py -3`. From this folder run

```sh
python3 check.py
python3 app.py
```

Open [the local desk](http://127.0.0.1:8765) in a modern browser. Stop with Ctrl+C. The default calendar lives beside the code in `calendar.sqlite3` and survives restarts. For another run choose a new file with `python3 app.py --database rehearsal.sqlite3`. Open a fresh tab when switching calendars. Use `--database :memory:` for a disposable session without restart recovery.

## A two-minute walkthrough

1. Ask for 10:00, four people and step-free access. Birch is NOK 330. Cheaper Juniper has stairs. The decision log lists every eligible and available room.
2. Simulate a competing booking. Confirm the original quote. Notice how the desk records a conflict without booking a more expensive substitute.
3. Check again. Cedar costs NOK 540. Confirm and note the booking ID.
4. Stop and restart the server using the same database. Refresh the same tab. It looks up the receipt using the saved quote and command IDs. Retry the confirmation and compare the IDs. One reservation remains.
5. Ask for 16:00. All rooms are occupied. Hand the schedule decision back to the group.

## Why the receipt matters

| POST endpoint | What happens |
| --- | --- |
| `/quote` | Validate time, guest count and access preference. Save a two-minute offer with the original room and price. No room is held. |
| `/confirm` | Accept only a quote ID, command ID and explicit boolean approval. Serialise writers with SQLite, look for a prior receipt, recheck the offer and store the decision. |
| `/receipt` | Read a saved result with both IDs. A missing receipt may mean a request is still in flight. The browser offers a retry under the original command ID. Reloading cannot confirm a booking. |
| `/compete` | Occupy a quoted room to simulate a competing party. This is a local demonstration fixture. |

The primary key on room and slot prevents two winners. A unique quote ID keeps a second command for the same offer tied to the first booking. A command ID belongs to one quote. A replay returns the original decision, including expired or conflicting offers. The reservation and receipt commit together. If saving the receipt fails, the reservation rolls back. If only the response is lost, the receipt survives.

Each worker opens its own connection. A Python lock protects threads sharing a connection. SQLite's immediate transaction owns the cross-process write decision on the local file. The browser keeps the last two IDs in tab storage before the first confirmation attempt. Changing the form after a settled result clears that reference.

## Evidence and limits

[The test runner](check.py) checks 16 workflow and recovery cases plus [12 quote scenarios](scenarios.json). It races eight distinct quotes and their retries across four worker processes, forces a failure between the two writes, changes the list price, and reopens a calendar after a lost response. It also checks HTTP shapes, expiry, interpreter boundaries and approval. Tests use isolated temporary files or memory.

This demonstration trusts one local operator, one file, one date and a stable system clock. Closing the tab can lose the receipt reference. It lacks authentication, retention management, off-host backup, distributed coordination and an authoritative third-party booking integration. A real pilot would need an identified caller, verified access, an external confirmation and reconciliation contract, and a recovery process after device loss. Its throughput and customer benefit are unmeasured.

## Experiment with an interpreter

Have a model propose only the three request fields through `Interpreter.extract`. Keep quote validation, pricing and approval in the existing workflow. Try unseen English and Norwegian messages. Compare exact field agreement, unnecessary handoffs, coordinator effort and cost per accepted booking against the form. Treat an unauthorised or duplicate reservation as a reason to stop the pilot.
