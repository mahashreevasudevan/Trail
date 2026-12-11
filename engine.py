"""PYT cancellation refund engine. Deterministic rules, Decimal money, every number traceable."""
import csv, re, json, os
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_EVEN
from zoneinfo import ZoneInfo
D = 'data/'
rd = lambda f: list(csv.DictReader(open(D + f, newline='')))
BK = {r['booking_id']: r for r in rd('bookings.csv')}
CP = {}
for r in rd('components.csv'): CP.setdefault(r['booking_id'], []).append(r)
PAY = {}
for r in rd('payments.csv'): PAY.setdefault(r['booking_id'], []).append(r)
FX = {(r['date'], r['currency']): Decimal(r['inr_per_unit']) for r in rd('fx_rates.csv')}
TZ = {c: z for z, cs in {'Asia/Kolkata': 'Delhi Mumbai Chennai Bengaluru', 'Asia/Makassar': 'Ubud Denpasar Seminyak',
      'Asia/Singapore': 'Singapore', 'Asia/Bangkok': 'Bangkok Krabi Phuket',
      'Europe/Paris': 'Paris Interlaken Amsterdam Zurich'}.items() for c in cs.split()}
IST = ZoneInfo('Asia/Kolkata')
# One switch per open question. Edit config.json when the answer comes back, nothing else changes.
CFG = {'charge_basis': 'sell', 'fx_date': 'request', 'fee_when_fully_charged': 'cap', 'fee_cap_basis': 'sell_remaining', 'fee_slabs': 'flat',
       'slab_boundary': 'lower', 'shortfall': 'collect', 'shortfall_decision': 'pending', 'allocation': 'pro_rata', 'goodwill': 'suggest',
       'sup403': 'nonrefundable', 'sup109_window': 'respect', 'visa_insurance_unknown': 'assume_charged'}
if os.path.exists('config.json'): CFG.update(json.load(open('config.json')))
def rnd(x): return int(Decimal(str(x)).quantize(Decimal(1), ROUND_HALF_EVEN))   # one rounding rule everywhere
# Supplier rules: fn(d, h) -> (pct_of_sell, fixed_fee_per_unit, ccy, unit). d = calendar days before, h = hours before.
# Anything not exact in the supplier text is marked in VAGUE.
R = {
 'SUP-101': lambda d, h: (0 if d >= 3 else 100,),
 'SUP-102': lambda d, h: (0 if d > 7 else 50 if d >= 3 else 100,),
 'SUP-103': lambda d, h: (0 if d >= 10 else 50 if d >= 5 else 100,),
 'SUP-104': lambda d, h: (0 if h >= 72 else 100,),
 'SUP-105': lambda d, h: (0 if d >= 7 else 100,),
 'SUP-106': lambda d, h: (100,),
 'SUP-107': lambda d, h: (0 if d >= 5 else 100,),
 'SUP-108': lambda d, h: (0 if d >= 14 else 30 if d >= 7 else 100,),
 'SUP-109': lambda d, h: (0 if d > 7 else 100,),
 'SUP-110': lambda d, h: (0 if d >= 2 else 100,),
 'SUP-201': lambda d, h: (0 if h >= 24 else 100,),
 'SUP-202': lambda d, h: (100,), 'SUP-203': lambda d, h: (100,), 'SUP-206': lambda d, h: (100,),
 'SUP-204': lambda d, h: (0 if h >= 48 else 100,),
 'SUP-205': lambda d, h: (0 if d >= 2 else 50,),
 'SUP-207': lambda d, h: (0 if h >= 24 else 100,),
 'SUP-301': lambda d, h: (0,) if h >= 24 else (0, 1500, 'THB', 'transfer'),
 'SUP-302': lambda d, h: (0 if h >= 12 else 100,),
 'SUP-303': lambda d, h: (0 if d >= 1 else 100,),
 'SUP-304': lambda d, h: (0 if h >= 48 else 100,),
 'SUP-401': lambda d, h: (100,),
 'SUP-402': lambda d, h: (0, 200, 'SGD', 'pax'),
 'SUP-403': lambda d, h: (0, 150, 'USD', 'pax'),
 'SUP-404': lambda d, h: (0,) if h > 24 else (0, 120, 'EUR', 'pax'),
 'SUP-405': lambda d, h: (0,) if h >= 72 else (0, 3500, 'INR', 'pax'),
 'SUP-406': lambda d, h: (100,),
 'SUP-407': lambda d, h: (0, 75, 'EUR', 'pax'),
 'SUP-501': lambda d, h: (100,), 'SUP-601': lambda d, h: (100,),
 'SUP-299': lambda d, h: (100,),
}
DAYRULE = {'SUP-101','SUP-102','SUP-103','SUP-105','SUP-107','SUP-108','SUP-109','SUP-110','SUP-205','SUP-303'}
VAGUE = {'SUP-299': 'has no policy on file', 'SUP-109': 'policy gives no charge amount', 'SUP-403': 'policy is contracted in INR but quotes its fee in USD'}
# Refund-reason triage. Never changes the policy number, only suggests goodwill for a human to approve.
GENUINE = re.compile(r'medical|hospital|bed rest|doctor|health|not feeling well|emergency|death|passed away|bereave|funeral|demise', re.I)   # suggestion for team lead only

FXFLAG = []
def fx_info(day, ccy):
    """Returns (rate, date actually used, was_fallback). Looks back at most 7 days, then refuses."""
    if ccy == 'INR': return Decimal(1), day, False
    d0 = datetime.strptime(day, '%Y-%m-%d')
    for k in range(7):
        dd = (d0 - timedelta(days=k)).strftime('%Y-%m-%d')
        if (dd, ccy) in FX: return FX[(dd, ccy)], dd, k > 0
    raise ValueError(f'No {ccy} rate within 7 days before {day}')
def fx(day, ccy):
    r, used, fb = fx_info(day, ccy)
    if fb: FXFLAG.append(f'No {ccy} rate for {day}, used {used}.')
    return r
def pay_date(b): return min(p['payment_date'] for p in PAY[b])
def pay_total(b, upto=None): return sum(int(p['amount_inr']) for p in PAY.get(b, []) if upto is None or p['payment_date'] <= upto)   # only money received by the request date
def fee_pct(v, c=None):
    c = c or CFG; lo = c['slab_boundary'] == 'lower'; v = Decimal(v); L1, L2 = Decimal(100000), Decimal(200000)
    if c['fee_slabs'] == 'tiered':
        return rnd(min(v, L1) * Decimal('0.05') + max(0, min(v, L2) - L1) * Decimal('0.03') + max(0, v - L2) * Decimal('0.01'))
    r = Decimal('0.05') if (v <= L1 if lo else v < L1) else Decimal('0.03') if (v <= L2 if lo else v < L2) else Decimal('0.01')
    return rnd(v * r)
def inr(n):
    s = str(abs(int(n))); s = (re.sub(r'(\d)(?=(\d\d)+$)', r'\1,', s[:-3]) + ',' + s[-3:]) if len(s) > 3 else s
    return ('-' if n < 0 else '') + '\u20b9' + s
COND = {'SUP-501': ('visa_submitted', 'visa application is submitted'), 'SUP-601': ('insurance_issued', 'insurance policy is issued')}

def evaluate(bid, cancel, req_at, choice='refund', reason='', cfg=None, state=None):
    c0 = {**CFG, **(cfg or {})}; state = state or {}
    if bid not in BK: raise ValueError(f'Unknown booking {bid}')
    if choice not in ('refund', 'credit'): raise ValueError('Choice must be refund or credit')
    try: req = datetime.strptime(req_at, '%Y-%m-%d %H:%M').replace(tzinfo=IST)
    except (ValueError, TypeError): raise ValueError('Request time must look like 2026-12-03 11:00 (IST)')
    b = BK[bid]; comps = CP[bid]; valid = {c['component_id'] for c in comps}
    if cancel == 'ALL': ids = set(valid)
    else:
        ids = set(cancel)
        if not ids: raise ValueError('Select at least one component')
        if ids - valid: raise ValueError(f'Component IDs not on {bid}: {sorted(ids - valid)}')
    FXFLAG.clear(); rows = []; flags = []; review = []
    fxday = {'request': req.strftime('%Y-%m-%d'), 'booking': b['booking_date'], 'payment': pay_date(bid)}[c0['fx_date']]
    for c in comps:
        cid = c['component_id']
        if cid not in ids: continue
        sid = c['supplier_id']; sell = int(c['sell_price_inr']); z = ZoneInfo(TZ[c['city']])
        svc = datetime.strptime(c['service_date'] + ' ' + (c['service_time_local'] or '23:59'), '%Y-%m-%d %H:%M').replace(tzinfo=z)   # date-only services count as used only once the day has passed
        rl = req.astimezone(z); h = (svc - rl).total_seconds() / 3600; d = (svc.date() - rl.date()).days
        row = dict(id=cid, type=c['type'], supplier=c['supplier_name'], sid=sid, service=f"{c['service_date']} {c['service_time_local']}".strip(),
                   sell=sell, hours_before=round(h, 1), days_before=d)
        if h <= 0:
            row.update(status='used', charge=0, note='Already started or used, cannot be cancelled and not refunded.'); rows.append(row); continue
        res = R[sid](d, h)
        if sid == 'SUP-403' and c0['sup403'] == 'nonrefundable': res = (100,)   
        if sid == 'SUP-109' and c0['sup109_window'] == 'ignore': res = (100,)
        pct = res[0]
        if sid in COND:
            st = state.get(COND[sid][0])
            if st is False: review.append(f"{cid}: the {COND[sid][1]} condition is not met, and the supplier file gives no refund rule for that case. A provisional 100% is shown. Do not process.")
            elif st is None:
                row['assumed'] = True; flags.append(f"{cid}: {sid} is non-refundable once the {COND[sid][1]}. The data does not say, so this is assumed.")
                if c0['visa_insurance_unknown'] == 'block': review.append(f'{cid}: confirm the {COND[sid][1]} before processing.')
        m = re.search(r'\((\d+) pax', c['description']); pax = int(m.group(1)) if m else int(b['travellers'])
        if len(res) > 1:
            unit = 1 if res[3] == 'transfer' else pax; rate, used, fb = fx_info(fxday, res[2]); raw = Decimal(res[1]) * unit * rate
            charge = min(rnd(raw), sell); note = f"Fixed fee {res[2]} {res[1]:,} x {unit} {res[3]} at {rate} = Rs {rnd(raw):,}" + (' (capped at sell price)' if raw > sell else '')
            row['fx'] = dict(fee=f"{res[2]} {res[1]:,}", per=res[3], count=unit, requested_date=fxday, used_date=used, source='fallback' if fb else 'published', rate=str(rate), inr=rnd(raw), rounding='half-even')
            if fb: FXFLAG.append(f'No {res[2]} rate for {fxday}, used {used}.')
        else:
            base = Decimal(sell) if c0['charge_basis'] == 'sell' else Decimal(c['supplier_cost']) * fx_info(fxday, c['supplier_currency'])[0]
            charge = min(rnd(base * pct / 100), sell); note = (f"{pct}% of {'sell price' if c0['charge_basis'] == 'sell' else 'supplier cost'}") if pct else 'Free cancellation window'
        if sid in VAGUE and pct == 100:
            note += ' (ASSUMED non-refundable, not a confirmed supplier term)'; row['assumed'] = True
            flags.append(f"{cid}: {sid} {VAGUE[sid]}. Treated as non-refundable on PYT's instruction, not a confirmed supplier term.")
        if sid in DAYRULE and sid != 'SUP-109':
            alt = R[sid](h / 24, h)[0]
            if alt != pct: review.append(f"{cid}: sits on a day boundary ({pct}% by calendar days, {alt}% by 24h blocks). Confirm with supplier.")
        row.update(status='cancel', charge=charge, pct=pct, note=note); rows.append(row)
    live = [r for r in rows if r['status'] == 'cancel']
    value = sum(r['sell'] for r in live); sup = sum(r['charge'] for r in live)
    base = sum(r['sell'] for r in live if r['charge'] < r['sell']) if c0['fee_when_fully_charged'] == 'exclude' else value
    total = int(b['total_value_inr']); paid = pay_total(bid, req.strftime('%Y-%m-%d')); later = pay_total(bid) - paid
    alloc = (rnd(Decimal(paid) * value / total) if c0['allocation'] == 'pro_rata' else max(0, paid - (total - value))) if total else 0
    genuine = bool(GENUINE.search(reason)); goodwill_cost = 0
    if genuine and choice == 'refund': review.append('Reason looks genuine (medical or bereavement). Team lead approval needed before any exception. The amount shown is the standard policy amount.')
    fee = 0 if choice == 'credit' else fee_pct(base, c0)
    if genuine and choice == 'refund' and c0['goodwill'] in ('waive_fee', 'absorb_supplier'):
        goodwill_cost += fee; fee = 0
        if c0['goodwill'] == 'absorb_supplier': goodwill_cost += sup; sup = 0
    room = max(0, value - sup) if c0['fee_cap_basis'] == 'sell_remaining' else max(0, alloc - sup)   # PYT cannot charge more than the sell value suppliers have not already kept
    if c0['fee_when_fully_charged'] != 'apply' and fee > room:
        flags.append(f'PYT fee capped at {inr(room)}, the sell value the suppliers have not already kept.'); fee = room
    net = alloc - sup - fee; owed = max(0, -net); absorbed = 0
    if owed and c0['shortfall'] == 'absorb': absorbed, owed = owed, 0
    out = max(0, net)
    if owed: flags.append(f'Supplier charges and fee exceed what the customer has paid towards these services. Customer owes Rs {owed:,}.')
    if absorbed: flags.append(f'Shortfall of Rs {absorbed:,} absorbed by PYT.')
    if (owed or absorbed) and c0['shortfall_decision'] == 'pending': review.append(f'Balance of Rs {owed or absorbed:,}. Whether to collect or absorb it is a business decision that is still open.')
    if later: flags.append(f'Rs {later:,} of payments dated after this request is not counted.')
    if paid < total: flags.append(f'Part-paid booking: Rs {paid:,} of Rs {total:,} received. Payments allocated pro rata across components.')
    if any(r['status'] == 'used' for r in rows): flags.append('Some selected services were already used and are excluded.')
    if goodwill_cost: flags.append(f'Goodwill applied, costing PYT Rs {goodwill_cost:,}. Needs approval.')
    flags += list(dict.fromkeys(FXFLAG))
    r = dict(booking=bid, customer=b['customer'], destination=b['destination'], choice=choice, reason=reason, rows=rows, value=value, supplier_charges=sup,
             pyt_fee=fee, paid=paid, total=total, allocated_paid=alloc, refund=out if choice == 'refund' else 0, credit_note=out if choice == 'credit' else 0,
             money_received=paid, outstanding_booking_balance=total - paid, recoverable_from_customer=owed,
             customer_owes=owed, absorbed=absorbed, goodwill=genuine, goodwill_cost=goodwill_cost, flags=flags, review=review,
             status='needs_review' if review else 'ready', can_process=not review,
             fee_if_flat=fee_pct(base, {**c0, 'fee_slabs': 'flat'}), fee_if_tiered=fee_pct(base, {**c0, 'fee_slabs': 'tiered'}))
    if genuine and choice == 'refund':
        r['goodwill_options'] = {'approver': 'Team lead', 'refund_if_pyt_fee_waived': max(0, alloc - sup), 'refund_if_all_charges_absorbed': alloc}
    return r

def explain(r, cn):
    """Plain wording for the customer. Template only, the figures come from the engine."""
    live = [x for x in r['rows'] if x['status'] == 'cancel']; kinds = ', '.join(sorted({x['type'] for x in live}))
    t = [f"Your cancellation covers {len(live)} service{'s' if len(live) != 1 else ''} ({kinds})."]
    t.append(f"Supplier cancellation charges come to {inr(r['supplier_charges'])}" + (f" and our cancellation fee is {inr(r['pyt_fee'])}." if r['pyt_fee'] else '.'))
    if r['customer_owes']: t.append(f"That is more than the {inr(r['allocated_paid'])} you have paid towards these services, so {inr(r['customer_owes'])} remains payable.")
    else:
        t.append(f"Your cash refund would be {inr(r['refund'])}.")
        if cn['credit_note']: t.append(f"Alternatively you can take a credit note of {inr(cn['credit_note'])}, valid for 12 months, and we waive our cancellation fee.")
    if any(x['status'] == 'used' for x in r['rows']): t.append('Services that have already started are not included.')
    return ('DRAFT, not for sending until the review items are cleared. ' if not r['can_process'] else '') + ' '.join(t)
