"""Run from the project root: python3 -m unittest discover -s tests -v"""
import csv, json, os, sys, unittest
sys.path.insert(0, os.getcwd())
import engine as E
from decimal import Decimal
Q = {r['request_id']: r for r in csv.DictReader(open('data/cancellation_requests.csv', newline=''))}
def run(rid, choice='refund', cfg=None):
    q = Q[rid]; c = 'ALL' if q['cancel'] == 'ALL' else q['cancel'].split(',')
    return E.evaluate(q['booking_id'], c, q['requested_at_ist'], choice, q['reason'], cfg)
cash = lambda r: r['refund'] or r['credit_note']

class WorkedExamples(unittest.TestCase):
    """The five hand-worked cases are reference points, not the whole spec."""
    def test_ex1(self): self.assertEqual(cash(E.evaluate('PYT-26102', 'ALL', '2026-12-03 11:00')), 20760)
    def test_ex2(self): self.assertEqual(cash(E.evaluate('PYT-26108', ['PYT-26108-C06'], '2026-12-02 15:30')), 43529)
    def test_ex3_credit_note_waives_fee(self):
        r = E.evaluate('PYT-26114', 'ALL', '2026-12-05 10:10', 'credit'); self.assertEqual((r['credit_note'], r['pyt_fee']), (39395, 0))
    def test_ex5(self): self.assertEqual(cash(E.evaluate('PYT-26121', ['PYT-26121-C06', 'PYT-26121-C05'], '2026-12-04 17:20')), 37858)

class NegativeRefund(unittest.TestCase):
    def test_example4_literal_rule_goes_negative(self):
        r = E.evaluate('PYT-26115', ['PYT-26115-C04'], '2026-12-01 09:45', cfg={'fee_when_fully_charged': 'apply'})
        self.assertEqual((r['pyt_fee'], r['customer_owes']), (694, 694))
    def test_default_never_charges_fee_on_top_of_100_percent(self):
        r = E.evaluate('PYT-26115', ['PYT-26115-C04'], '2026-12-01 09:45'); self.assertEqual((r['pyt_fee'], r['refund'], r['customer_owes']), (0, 0, 0))
    def test_no_request_returns_negative(self):
        for rid in Q: self.assertGreaterEqual(run(rid)['refund'], 0)

class Rounding(unittest.TestCase):
    def test_half_even_matches_both_examples(self): self.assertEqual((E.fee_pct(13870), E.fee_pct(39850)), (694, 1992))
    def test_rnd(self): self.assertEqual([E.rnd(0.5), E.rnd(1.5), E.rnd(2.5)], [0, 2, 2])

class FeeSlabs(unittest.TestCase):
    def test_flat_vs_tiered(self): self.assertEqual((E.fee_pct(507550), E.fee_pct(507550, {**E.CFG, 'fee_slabs': 'tiered'})), (5076, 11076))
    def test_one_lakh_boundary(self):
        self.assertEqual((E.fee_pct(100000), E.fee_pct(100000, {**E.CFG, 'slab_boundary': 'upper'})), (5000, 3000))

class MissingData(unittest.TestCase):
    def test_missing_fx_day_uses_previous_published_rate(self):
        E.FXFLAG.clear(); self.assertEqual(E.fx('2026-12-13', 'THB'), E.fx('2026-12-12', 'THB')); self.assertTrue(E.FXFLAG)
    def test_supplier_with_no_policy_is_non_refundable(self):
        r = run('CR-9014'); row = next(x for x in r['rows'] if x['sid'] == 'SUP-299')
        self.assertEqual((row['pct'], row['charge'] == row['sell']), (100, True)); self.assertIn('non-refundable', row['note'])
    def test_vague_policy(self): self.assertEqual((E.R['SUP-109'](8, 0)[0], E.R['SUP-109'](7, 0)[0]), (0, 100))
    def test_contradictory_currency_policy_follows_pyt_answer(self):
        self.assertEqual(E.R['SUP-403'](0, 0)[1:3], (150, 'USD'))   # raw rule kept for the alternative reading
        r = E.evaluate('PYT-26106', 'ALL', '2026-12-01 10:00'); self.assertIn('SUP-403', [x['sid'] for x in r['rows']])
        self.assertTrue(all(x['pct'] == 100 for x in r['rows'] if x['sid'] == 'SUP-403' and x['status'] == 'cancel'))

class Payments(unittest.TestCase):
    def test_multiple_payments_are_summed(self): self.assertEqual((len(E.PAY['PYT-26102']), E.pay_total('PYT-26102')), (2, 90600))
    def test_advance_only_customer_owes_balance(self):
        r = run('CR-9007'); self.assertEqual((r['refund'], r['customer_owes'] > 0, r['allocated_paid']), (0, True, r['paid']))
    def test_shortfall_can_be_absorbed(self):
        r = run('CR-9007', cfg={'shortfall': 'absorb'}); self.assertEqual((r['customer_owes'] > 0, r['absorbed'] > 0), (False, True))
    def test_refund_never_exceeds_paid(self):
        for rid in Q: r = run(rid); self.assertLessEqual(r['refund'], r['allocated_paid'])

class PaymentDates(unittest.TestCase):
    def test_payment_after_request_is_not_counted(self):
        r = run('CR-9001'); self.assertEqual(r['paid'], 45060); self.assertTrue(any('not counted' in f for f in r['flags']))
        self.assertEqual(r['refund'], r['allocated_paid'] - r['supplier_charges'] - r['pyt_fee'])
    def test_everything_counts_without_a_cutoff(self): self.assertEqual(E.pay_total('PYT-26150'), 150210)

class Classification(unittest.TestCase):
    def test_bereavement_wording(self):
        for t in ('Death in the family', 'Grandmother passed away', 'Funeral abroad'): self.assertTrue(E.GENUINE.search(t))
    def test_visa_delay_is_not_auto_genuine(self): self.assertFalse(E.GENUINE.search('Schengen visa appointment delayed'))
    def test_unconfirmed_shortfall_needs_review(self):
        r = run('CR-9007'); self.assertEqual(r['status'], 'needs_review'); self.assertTrue(any('business decision' in x for x in r['review']))
        self.assertEqual(run('CR-9007', cfg={'shortfall_decision': 'confirmed'})['status'], 'ready')

class Blocking(unittest.TestCase):
    def test_genuine_reason_blocks_processing_until_team_lead(self):
        r = run('CR-9010'); self.assertFalse(r['can_process']); self.assertTrue(any('Team lead' in x for x in r['review']))
    def test_plain_case_is_processable(self): self.assertTrue(run('CR-9006')['can_process'])
    def test_assumed_policy_is_labelled_on_row_and_in_flags(self):
        r = run('CR-9014'); row = next(x for x in r['rows'] if x['sid'] == 'SUP-299')
        self.assertTrue(row['assumed']); self.assertIn('ASSUMED', row['note']); self.assertTrue(any('SUP-299' in f and 'not a confirmed' in f for f in r['flags']))
    def test_allocation_switch_on_part_paid_partial_cancel(self):
        self.assertEqual((run('CR-9001')['refund'] > 0, run('CR-9001', cfg={'allocation': 'remaining_first'})['refund']), (True, 0))

class Validation(unittest.TestCase):
    def test_short_or_unknown_component_ids_rejected(self):
        with self.assertRaises(ValueError): E.evaluate('PYT-26102', ['C01'], '2026-12-03 11:00')
    def test_empty_selection_rejected(self):
        with self.assertRaises(ValueError): E.evaluate('PYT-26102', [], '2026-12-03 11:00')
    def test_unknown_booking_and_bad_time_rejected(self):
        with self.assertRaises(ValueError): E.evaluate('PYT-00000', 'ALL', '2026-12-03 11:00')
        with self.assertRaises(ValueError): E.evaluate('PYT-26102', 'ALL', '3 Dec')
    def test_duplicate_ids_counted_once(self):
        a = E.evaluate('PYT-26108', ['PYT-26108-C06'], '2026-12-02 15:30'); b = E.evaluate('PYT-26108', ['PYT-26108-C06', 'PYT-26108-C06'], '2026-12-02 15:30')
        self.assertEqual(a['value'], b['value'])

class VisaInsurance(unittest.TestCase):
    def test_unknown_state_is_labelled_not_silent(self):
        r = run('CR-9013'); v = [x for x in r['rows'] if x['type'] in ('visa', 'insurance') and x['status'] == 'cancel']
        self.assertTrue(v and all(x.get('assumed') for x in v))
    def test_not_submitted_blocks_processing(self):
        q = Q['CR-9013']; r = E.evaluate(q['booking_id'], 'ALL', q['requested_at_ist'], state={'visa_submitted': False, 'insurance_issued': False})
        self.assertFalse(r['can_process']); self.assertTrue(any('no refund rule' in x for x in r['review']))
    def test_strict_mode_blocks_unknown(self):
        self.assertFalse(run('CR-9013', cfg={'visa_insurance_unknown': 'block'})['can_process'])
    def test_date_only_service_not_used_on_its_own_day(self):
        r = E.evaluate('PYT-26107', 'ALL', '2026-12-05 08:00')
        self.assertTrue(all(x['status'] != 'used' for x in r['rows'] if x['type'] in ('visa', 'insurance')))

class FeeCap(unittest.TestCase):
    def test_fee_never_exceeds_sell_value_suppliers_have_not_kept(self):
        for rid in Q: r = run(rid); self.assertLessEqual(r['pyt_fee'], r['value'] - r['supplier_charges'])
    def test_mixed_services_fee_is_not_capped_by_payment(self):
        r = run('CR-9007'); self.assertEqual((r['pyt_fee'], r['customer_owes']), (3800, r['supplier_charges'] + 3800 - r['allocated_paid']))
    def test_fully_charged_only_means_no_fee(self): self.assertEqual(run('CR-9012')['pyt_fee'], 0)

class FxTrace(unittest.TestCase):
    def test_every_fixed_fee_carries_rate_and_source(self):
        n = 0
        for rid in Q:
            for x in run(rid)['rows']:
                if 'fx' in x: n += 1; self.assertIn(x['fx']['source'], ('published', 'fallback')); self.assertTrue(x['fx']['rate'])
        self.assertGreater(n, 0)
    def test_no_rate_in_window_is_refused(self):
        with self.assertRaises(ValueError): E.fx_info('2030-01-01', 'THB')
    def test_decimal_exact_half(self): self.assertEqual((E.rnd(Decimal('693.50')), E.rnd(Decimal('1992.50'))), (694, 1992))

class Invariants(unittest.TestCase):
    def test_across_all_requests_and_switches(self):
        for cfg in ({}, {'fee_slabs': 'tiered'}, {'charge_basis': 'cost'}, {'shortfall': 'absorb'}, {'allocation': 'remaining_first'}):
            for rid in Q:
                r = run(rid, cfg=cfg); self.assertGreaterEqual(r['refund'], 0); self.assertLessEqual(r['refund'], r['allocated_paid'])
                self.assertGreaterEqual(r['pyt_fee'], 0); self.assertEqual(r['can_process'], not r['review'])
    def test_csv_matches_json(self):
        js = {r['request_id']: r for r in json.load(open('results.json'))}; cs = {r['request_id']: r for r in csv.DictReader(open('results.csv', newline=''))}
        self.assertEqual(set(js), set(cs)); self.assertEqual(len(cs), 21)
        for k in js: self.assertEqual(int(cs[k]['refund_if_cash']), js[k]['refund']); self.assertEqual(cs[k]['status'], js[k]['status'])
    def test_customer_message_uses_engine_figures(self):
        r = {x['request_id']: x for x in json.load(open('results.json'))}['CR-9006']; self.assertIn(E.inr(r['refund']), r['customer_message'])

class Deadlines(unittest.TestCase):
    def test_hour_rule_exact_boundary(self): self.assertEqual((E.R['SUP-104'](3, 72)[0], E.R['SUP-104'](3, 71.9)[0]), (0, 100))
    def test_more_than_24h_is_strict(self): self.assertEqual((len(E.R['SUP-404'](1, 24)), len(E.R['SUP-404'](1, 24.1))), (4, 1))
    def test_day_bands_inclusive(self):
        f = E.R['SUP-102']; self.assertEqual([f(d, 0)[0] for d in (8, 7, 3, 2)], [0, 50, 50, 100])
        g = E.R['SUP-108']; self.assertEqual([g(d, 0)[0] for d in (14, 13, 7, 6)], [0, 30, 30, 100])
    def test_local_timezone_used(self):
        r = E.evaluate('PYT-26115', ['PYT-26115-C04'], '2026-12-01 09:45')   # Singapore service, IST request
        self.assertAlmostEqual(r['rows'][0]['hours_before'], 621.75, delta=0.1)
    def test_started_service_is_excluded(self):
        r = run('CR-9010'); self.assertTrue(any(x['status'] == 'used' for x in r['rows']))

class ConfigSwitches(unittest.TestCase):
    def test_cost_basis_lowers_charge(self):
        a = E.evaluate('PYT-26102', 'ALL', '2026-12-03 11:00'); b = E.evaluate('PYT-26102', 'ALL', '2026-12-03 11:00', cfg={'charge_basis': 'cost'})
        self.assertLess(b['supplier_charges'], a['supplier_charges'])
    def test_goodwill_goes_to_team_lead(self):
        r = run('CR-9010'); self.assertTrue(r['goodwill']); self.assertEqual(r['goodwill_options']['approver'], 'Team lead')
        self.assertEqual(cash(r), run('CR-9010', cfg={'goodwill': 'suggest'})['refund'])   # never auto-applied
    def test_duplicate_flagged(self):
        d = {r['request_id']: r for r in json.load(open('results.json'))}; self.assertEqual((d['CR-9005']['duplicate_of'], d['CR-9005']['can_process']), ('CR-9004', False))
if __name__ == '__main__': unittest.main()
