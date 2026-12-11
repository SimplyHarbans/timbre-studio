-- One row per booking ID in either system. Occupied fixture slots have no ID.
-- main = invoice register snapshot, studio = read-only calendar database.
WITH ids AS (
    SELECT booking_id FROM studio.calendar WHERE booking_id IS NOT NULL
    UNION
    SELECT booking_id FROM main.register
),
pairs AS (
    SELECT ids.booking_id, c.room, b.invoice_id,
           json_extract(q.offer, '$.room.nok') * 100 AS quoted_ore,
           json_extract(b.claim, '$[0].amount_minor') AS billed_ore,
           CASE
               WHEN c.booking_id IS NULL THEN 'orphan_invoice'
               WHEN b.booking_id IS NULL THEN 'missing_invoice'
               WHEN b.quote_id IS NOT c.quote_id
                 OR json_extract(r.result, '$.status') IS NOT 'booked'
                 OR json_extract(r.result, '$.booking_id') IS NOT c.booking_id
                 OR json_extract(b.claim, '$[0].booking_id') IS NOT c.booking_id
                 OR json_extract(b.claim, '$[0].invoice_id') IS NOT b.invoice_id
                   THEN 'reference_mismatch'
               WHEN json_type(q.offer, '$.room.nok') IS NOT 'integer'
                 OR json_type(b.claim, '$[0].amount_minor') IS NOT 'integer'
                 OR json_extract(b.claim, '$[0].currency') IS NOT 'NOK'
                   THEN 'invalid_money'
           END AS issue
    FROM ids
    LEFT JOIN studio.calendar AS c ON c.booking_id = ids.booking_id
    LEFT JOIN studio.quotes AS q ON q.id = c.quote_id
    LEFT JOIN main.register AS b ON b.booking_id = ids.booking_id
    LEFT JOIN studio.receipts AS r ON r.command_id = b.command_id AND r.quote_id = c.quote_id
)
SELECT booking_id, room, invoice_id, quoted_ore, billed_ore,
       CASE WHEN issue IS NULL THEN billed_ore - quoted_ore END AS delta_ore,
       COALESCE(issue, CASE WHEN billed_ore = quoted_ore THEN 'matched' ELSE 'amount_mismatch' END) AS outcome
FROM pairs
ORDER BY booking_id;
