# What do we refund? 

## Run it
`python3 server.py`, then open http://localhost:8000. Python 3.9+, no installs. `python3 run_all.py` rebuilds `results.csv` and `results.json` for all 21 requests. `python3 -m unittest discover -s tests` runs 53 tests.

## Problem
Team spends 30 to 40 minutes per case and gets it wrong both ways. They need a number they can trust and explain, so the tool is built around two ideas. Every figure has a visible reason, and anything the data can't settle stops a case from being processed instead of being guessed quietly.

## Design
The calculation is Python with Decimal arithmetic and one rounding rule (half to even, which reproduces both half-rupee cases in the worked examples). There is no LLM in the loop, because a refund must be exact and repeatable. Each supplier policy is encoded once as a rule in `engine.py`. A rule takes the days and hours between the request and the service, measured in the service's own timezone, and returns a percentage of sell price or a fixed per-passenger fee. The UI sits on top of the same engine through a small local server.

Each result shows the supplier charge per component with its reason, the PYT fee, the cash refund and the credit note side by side, and plain wording for the customer built from the same figures. Every open business question is one switch in `config.json`. `ASSUMPTIONS.md` marks each and shows what it moves.

## How a refund is worked out
1. Services already under way are excluded. A service with no time (visa, insurance) counts as used only once its day has passed.
2. Each cancelled component gets a supplier charge, as a percentage of sell price or a fixed foreign-currency fee.
3. The PYT fee is a slab percentage of the cancelled value, or nothing in the credit note case. It can't exceed the sell value the suppliers haven't already kept. the result is no fee, no refund and no debt for the customer.
4. Money received is counted only up to the request date, then spread pro rata across components.
5. Refund = paid toward the cancelled services, minus supplier charges, minus the PYT fee. If that is negative the customer owes it. Money received, supplier charges, the refund, the recoverable balance and any unpaid balance on the rest of the booking are kept as separate figures.

## FX
With sell price as the basis, foreign currency only matters for fixed fees on some flights and one transfer. The fee becomes payable on the day the customer cancels, so converting at the rate for that day in IST. If that day has no published rate the previous day is used, up to seven days back, and the row says "fallback". Past that the engine refuses. Each fixed fee shows its amount, quantity, date, rate and source.

## Handling what the data can't settle
-  sell price basis, no extra PYT fee on a 100% charge, genuine cases to a team lead, SUP-299 non-refundable.
- **SUP-109 (Alpine Lodge)** says charges apply within 7 days with no amount. Missing amount is treated as 100% and kept the supplier's 7-day window. Dropping the window would withhold Rs 2.1 lakh across two requests that the supplier would not charge. This is one line to confirm.
- **SUP-403 (Emirates):** non-refundable. The USD 150 reading would return Rs 2.9 lakh more across three requests.
- **Visa and insurance** are non-refundable once submitted or issued, and the data doesn't say. They are assumed charged and labelled on the row. A user can mark them not submitted, which blocks the case, since the supplier file has no rule for that. A strict mode that blocks every unknown would hold 13 of 21 requests.
- **Still unresolved:** fee slabs flat or tiered (tiered lowers fees by Rs 76,000 across 16 requests), whether customers who owe money should be charged (Rs 2.4 lakh), and how an advance covers a partial cancellation (CR-9001 only).

## What blocks a case
A result is `ready` or blocked, and blocked results say "Do not process yet" with the reason. Four things block. A genuine-looking reason needs the team lead. A customer balance has no collect-or-absorb decision. The request duplicates another. A rule sits on a day boundary. Invalid input never produces a result: unknown bookings, empty selections and component IDs that don't belong to the booking are rejected.

## Observations from data 
- Worked example 4 ends at Rs -694 because the fee lands on top of a 100% supplier charge.
- CR-9001 has a payment dated a week after the request, which must not count.
- CR-9004 and CR-9005 are the same request seven minutes apart.
- `fx_rates.csv` has no rates for 13 and 25 December.
- SUP-299 has no policy on file, and SUP-403 is contracted in INR but quotes its fee in USD.
- Request dates run past the pack's creation date, so calculated at the stated times.
- The flat fee slabs have a cliff. Cancelling Rs 1,00,001 of services costs less than cancelling Rs 99,999.

## AI usage
I used AI to explore the data and review the design.

## Limits
The live calculator has no duplicate protection, case history or approvals. Batch results catch duplicates, but a person using the UI could enter the same cancellation twice. A real version needs login, roles, a saved case lifecycle (calculated, review, approved, processed) and an audit log. The server binds to 127.0.0.1 only and the UI escapes the text it shows.
