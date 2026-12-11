## Problem 1: What do we refund?

A cancellation refund calculator for the support team. A deterministic Python engine works out supplier charges, the PYT fee, the cash refund and the credit note. A small web UI sits on top of it.

## Run it
```
python3 server.py            # then open http://localhost:8000
python3 run_all.py           # rebuilds results.csv and results.json for all 21 requests
python3 -m unittest discover -s tests    # 53 tests
python3 sensitivity.py       # rebuilds ASSUMPTIONS.md
```
Python 3.9 or newer. No third-party packages. Run every command from this folder, since paths are relative to it.

## What's in the folder
| File | What it is |
|---|---|
| `APPROACH.md` | The approach note |
| `ASSUMPTIONS.md` | Every decision marked Confirmed, Assumed or Unresolved, with what it is worth in rupees |
| `results.csv`, `results.json` | Results for all 21 cancellation requests |
| `engine.py` | Supplier rules and the refund calculation |
| `config.json` | One switch per open business question |
| `server.py`, `index.html` | Local web app (binds to 127.0.0.1 only) |
| `run_all.py`, `sensitivity.py` | Batch run and assumption impact table |
| `tests/` | Unit tests, including the worked examples |
| `data/` | The data pack as supplied |

## Reading the results
`ready` means the number can be processed. `needs_review` means a person must clear a reason first (genuine circumstances, an unresolved customer balance, or a day-boundary case). `duplicate` marks a repeat request. `refund_if_cash` and `credit_note_if_chosen` are the two options to offer the customer.

## Problem 2:
 Refer the Problem 2.pdf
