# Assumptions and what each one is worth

**Confirmed:** Decisions supported by the supplier policies, worked examples or clarifications received during the assignment.

**Assumed:** Decisions made where the available information was incomplete. These are based on the available data, supplier terms, business logic and the most practical way to handle the case.

**Unresolved:** Decisions where the available information does not clearly support one approach over another.

Current values live in `config.json`. When an assumption changes, edit the relevant value and run `python3 run_all.py`.

Measured on the 20 distinct requests (CR-9005 duplicates CR-9004). Net change is the total movement in what customers receive, after what they owe. The `block` switch changes processing status, not money.

| Decision in force | Why | Source | Status | Switch | Alternative | Requests changed | Net change to customers |
|---|---|---|---|---|---|---|---|
| Refunds calculated on customer sell price | The worked examples use this approach, and it was confirmed during the assignment | Worked examples and assignment clarification | Confirmed | `charge_basis` | `cost` | 18 | Rs +131,839 |
| No PYT fee on value the supplier already keeps | No additional fee can be charged once the supplier takes 100% | Assignment clarification | Confirmed | `fee_when_fully_charged` | `apply` | 2 | Rs -1,506 |
| Genuine cases go to a team lead, never auto-applied | Genuine cases require human review. Keyword matching is used only as a suggestion | Assignment clarification | Confirmed | `goodwill` | `waive_fee` | 6 | Rs +29,028 |
| SUP-299 non-refundable (no policy on file) | Assumed non-refundable based on the clarification for the missing supplier policy | Assignment clarification | Confirmed | none | none | 0 | Rs 0 |
| SUP-403 non-refundable, USD fee ignored | The clarification covered all three suppliers. Applying it to Emirates is an interpretation of that clarification | Assignment clarification and interpretation | Assumed | `sup403` | `usd_fee` | 3 | Rs +291,170 |
| SUP-109 is 100% inside its 7-day window and free outside it | The supplier text only charges within 7 days. The clarification supplied the missing amount, not a removal of the window | Supplier text and assignment clarification | Assumed | `sup109_window` | `ignore` | 2 | Rs -213,770 |
| FX at the cancellation request date (IST) | The supplier fee becomes payable when the customer cancels, so the cancellation request date is used for conversion | Business logic | Assumed | `fx_date` | `booking` | 11 | Rs +6,643 |
| PYT fee capped at the sell value suppliers have not kept | Applies the confirmed fee rule to each cancellation and matches worked example 1 | Worked example and interpretation of assignment clarification | Assumed | `fee_cap_basis` | `paid_balance` | 3 | Rs +11,870 |
| Fee slabs flat on the whole cancelled value | The fee table is interpreted as applying one rate to the entire cancelled value | PYT cancellation policy | Unresolved | `fee_slabs` | `tiered` | 16 | Rs -76,000 |
| Exactly Rs 1,00,000 is in the 5% slab | The lower slab includes its upper limit | PYT cancellation policy | Unresolved | `slab_boundary` | `upper` | 0 | Rs +0 |
| Customer owes the shortfall, case held for review | Supplier charges are calculated on the full service value, while the customer may have paid only an advance. The difference is held for review | Payment data and supplier charges | Unresolved | `shortfall` | `absorb` | 3 | Rs +235,534 |
| Advance spread pro rata across components | A proportional allocation is used when payments are not linked to specific services | Payment and component data | Unresolved | `allocation` | `remaining_first` | 1 | Rs -4,104 |
| Visa and insurance treated as already submitted or issued | The data does not specify their status. Blocking would hold 13 of 21 requests | Supplier text and available data | Assumed | `visa_insurance_unknown` | `block` | 0 | Rs +0 |
