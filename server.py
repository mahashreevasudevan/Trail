import json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs
import engine
class H(BaseHTTPRequestHandler):
    def do_GET(s):
        u = urlparse(s.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == '/api/results': body, ct = open('results.json', 'rb').read(), 'application/json'
        elif u.path == '/api/config': body, ct = json.dumps(engine.CFG).encode(), 'application/json'
        elif u.path == '/api/bookings': body, ct = json.dumps({b: [c['component_id'] + ' ' + c['description'] for c in engine.CP[b]] for b in engine.BK}).encode(), 'application/json'
        elif u.path == '/api/calc':
            try:
                cancel = 'ALL' if q['cancel'] == 'ALL' else [x for x in q['cancel'].split(',') if x]
                st = {k: {'yes': True, 'no': False}.get(q.get(p, '')) for k, p in (('visa_submitted', 'visa'), ('insurance_issued', 'ins'))}
                at = q['at'].replace('T', ' ')
                ref = engine.evaluate(q['booking'], cancel, at, 'refund', q.get('reason', ''), None, st)
                cn = engine.evaluate(q['booking'], cancel, at, 'credit', q.get('reason', ''), None, st)
                ref.update(credit_note_option=cn['credit_note'], credit_advantage=cn['credit_note'] - ref['refund'], customer_message=engine.explain(ref, cn)); body = json.dumps(ref).encode()
            except (ValueError, KeyError) as e: body = json.dumps({'error': str(e).strip("'\"")}).encode()
            ct = 'application/json'
        else: body, ct = open('index.html', 'rb').read(), 'text/html'
        s.send_response(200); s.send_header('Content-Type', ct); s.end_headers(); s.wfile.write(body)
    log_message = lambda *a: None
port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
print(f'Open http://localhost:{port}'); HTTPServer(('127.0.0.1', port), H).serve_forever()
