import csv, json
from engine import *
reqs = list(csv.DictReader(open(D + 'cancellation_requests.csv', newline='')))
out, seen = [], {}
for q in reqs:
    cancel = 'ALL' if q['cancel'] == 'ALL' else [x.strip() for x in q['cancel'].split(',')]
    key = (q['booking_id'], str(cancel))
    dup = seen.get(key)
    seen.setdefault(key, q['request_id'])
    ref = evaluate(q['booking_id'], cancel, q['requested_at_ist'], 'refund', q['reason'])
    cn = evaluate(q['booking_id'], cancel, q['requested_at_ist'], 'credit', q['reason'])
    ref.update(request_id=q['request_id'], requested_at=q['requested_at_ist'], cancel=q['cancel'], credit_note_option=cn['credit_note'],
               duplicate_of=dup, credit_advantage=cn['credit_note'] - ref['refund'])
    if dup: ref.update(status='duplicate', can_process=False); ref['review'].insert(0, f'Duplicate of {dup}. Do not process twice.')
    if dup: ref['flags'].insert(0, f'Duplicate of {dup} (same booking, same scope, minutes apart). Process once.')
    ref['customer_message'] = explain(ref, cn)
    out.append(ref)
json.dump(out, open('results.json', 'w'), indent=1)
with open('results.csv', 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['request_id','booking','cancel','requested_at','value_cancelled','supplier_charges','pyt_fee','paid','refund_if_cash','credit_note_if_chosen','customer_owes','status','can_process','goodwill_team_lead_review','review_reasons','flags','customer_message'])
    for r in out: w.writerow([r['request_id'],r['booking'],r['cancel'],r['requested_at'],r['value'],r['supplier_charges'],r['pyt_fee'],r['paid'],r['refund'],r['credit_note_option'],r['customer_owes'],r['status'],r['can_process'],'yes' if r['goodwill'] else '',' | '.join(r['review']),' | '.join(r['flags']),r['customer_message']])
for r in out:
    print(r['request_id'],r['booking'],r['cancel'][:14],'val',r['value'],'sup',r['supplier_charges'],'fee',r['pyt_fee'],'paid',r['paid'],'->refund',r['refund'],'credit',r['credit_note_option'],'owes',r['customer_owes'],'GW' if r['goodwill'] else '', 'feeflat/marg',r['fee_if_flat'],r['fee_if_tiered'])
    for x in r['flags']: print('     !',x[:140])
