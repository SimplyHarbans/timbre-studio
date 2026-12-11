# Timbre workshop policy benchmark

Synthetic cases. Each expected ID identifies one complete clause. A dash means abstain.

| Case | Expected | Plain search | Date and venue aware |
|---|---|---|---|
| Early schedule | H-01 | H-01 · supported | H-01 · supported |
| Change day | H-02 | H-01 · wrong scope | H-02 · supported |
| Other location | P-01 | H-01 · wrong scope | P-01 · supported |
| Venue absent | — | H-01 · wrong scope | — · correct abstention |
| Expired series | — | H-03 · wrong scope | — · correct abstention |
| Active series | H-03 | H-03 · supported | H-03 · supported |
| Future rule | — | H-03 · wrong scope | — · correct abstention |
| Different terms | P-03 | P-03 · supported | P-03 · supported |
| No relevant rule | — | P-03 · wrong scope | — · correct abstention |
| Shared policy | S-01 | S-01 · supported | S-01 · supported |
| Scope matters | P-04 | H-04 · wrong scope | P-04 · supported |
| Permission required | H-04 | H-04 · supported | H-04 · supported |
| Conflicting policies | — | P-05 · wrong source | — · correct abstention |
| Conflict ended | P-05 | P-05 · supported | P-05 · supported |
| Missing synonym | P-02 | — · miss | — · miss |
| Literal control | P-02 | P-02 · supported | P-02 · supported |
| Beyond calendar | — | H-04 · wrong scope | — · correct abstention |
| Underspecified topic | — | H-01 · wrong scope | — · correct abstention |

- **Plain search** scored 7/18. 7 supported citations, 0 correct abstentions, 1 missed, 10 unsupported answers.
- **Date and venue aware** scored 17/18. 10 supported citations, 7 correct abstentions, 1 missed, 0 unsupported answers.

## Source clauses

- [H-01 · Workshop entry · Harbor · 2030-01-01 to 2030-07-01 exclusive] Doors open 15 minutes before the workshop.
- [H-02 · Workshop entry · Harbor · 2030-07-01 to 2031-01-01 exclusive] Doors open 30 minutes before the workshop.
- [P-01 · Workshop entry · Pine · 2030-01-01 to 2031-01-01 exclusive] Doors open 10 minutes before the workshop.
- [P-02 · Bicycle storage · Pine · 2030-01-01 to 2031-01-01 exclusive] Bicycles must stay in the outdoor racks.
- [H-03 · Instrument rental · Harbor · 2030-03-01 to 2030-05-01 exclusive] Instrument rental costs NOK 50 for the spring series.
- [P-03 · Instrument rental · Pine · 2030-04-01 to 2031-01-01 exclusive] Instrument rental is included for adult participants.
- [H-04 · Video recording · Harbor · 2030-01-01 to 2031-01-01 exclusive] Video recording requires written permission from each performer.
- [P-04 · Video recording · Pine · 2030-01-01 to 2031-01-01 exclusive] Video recording is prohibited during sessions.
- [P-05 · Evening group limit · Pine · 2030-07-01 to 2031-01-01 exclusive] Evening group limit is 12 participants.
- [P-06 · Evening group limit · Pine · 2030-09-01 to 2030-12-01 exclusive] Evening group limit is 8 participants.
- [S-01 · Ticket transfer · * · 2030-01-01 to 2031-01-01 exclusive] Ticket transfer closes 24 hours before the event.
