"""Sketch -> 3D server.

Two modes:
- Local (python server.py / start.bat): serves the page on http://localhost:5178 and relays
  Cloudflare calls with the keys each visitor typed in the page's settings.
- Hosted (e.g. Render): set these environment variables and the page only asks for a passcode;
  the keys never reach the browser.
    GEMINI_API_KEY   free key from aistudio.google.com/apikey
    CF_ACCOUNT_ID    Cloudflare account ID
    CF_API_TOKEN     Cloudflare token with Workers AI permission
    ACCESS_CODE      passcode your team types in the page
    CF_MODEL         optional default, e.g. black-forest-labs/flux-2-klein-9b
"""
import hmac
import json
import os
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
ON_HOST = 'PORT' in os.environ                       # Render (and most hosts) set PORT
PORT = int(os.environ.get('PORT', 5178))
GEMINI_KEY = os.environ.get('GEMINI_API_KEY', '').strip()
CF_ACCOUNT = os.environ.get('CF_ACCOUNT_ID', '').strip()
CF_TOKEN = os.environ.get('CF_API_TOKEN', '').strip()
ACCESS_CODE = os.environ.get('ACCESS_CODE', '').strip()
CF_MODEL = os.environ.get('CF_MODEL', '').strip()
HOSTED = bool(GEMINI_KEY and CF_ACCOUNT and CF_TOKEN)  # keys live on the server
MAX_BODY = 25 * 1024 * 1024
SAFE = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_./')

if ON_HOST and HOSTED and not ACCESS_CODE:
    raise SystemExit('Refusing to start: set ACCESS_CODE so strangers cannot use your keys.')


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    # ---- static: only the page itself (never server.py or other files) ----
    def do_GET(self):
        path = self.path.split('?')[0]
        if path in ('/', '/index.html'):
            self.path = '/index.html'
            return super().do_GET()
        if path == '/api/config':
            return self._json(200, {'hosted': HOSTED, 'needsCode': HOSTED and bool(ACCESS_CODE), 'cfModel': CF_MODEL})
        if path == '/healthz':
            return self._json(200, {'ok': True})
        if not ON_HOST and path.startswith('/test-images/'):   # local testing only
            return super().do_GET()
        self.send_error(404)

    def do_POST(self):
        path = self.path.split('?')[0]
        n = int(self.headers.get('Content-Length', 0) or 0)
        if n > MAX_BODY:
            return self._json(413, {'error': {'message': 'Upload too large'}})
        body = self.rfile.read(n)

        if path == '/api/check':
            return self._json(200 if self._code_ok() else 401, {'ok': self._code_ok()})

        if path.startswith('/api/gemini/'):                 # hosted only: add the server's Gemini key
            if not HOSTED:
                return self._json(404, {'error': {'message': 'Server has no Gemini key'}})
            if not self._code_ok():
                return self._json(401, {'error': {'message': 'Wrong or missing team passcode'}})
            model = path[len('/api/gemini/'):]
            if not model or not set(model) <= SAFE:
                return self._json(400, {'error': {'message': 'Bad model name'}})
            return self._relay(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
                               body, {'Content-Type': 'application/json', 'x-goog-api-key': GEMINI_KEY}, timeout=170)

        if path.startswith('/cf/'):                          # Cloudflare Workers AI
            model = path[len('/cf/'):]
            if not model or not set(model) <= SAFE:
                return self._json(400, {'success': False, 'errors': [{'message': 'Bad model name'}]})
            if HOSTED:
                if not self._code_ok():
                    return self._json(401, {'success': False, 'errors': [{'message': 'Wrong or missing team passcode'}]})
                account, token = CF_ACCOUNT, 'Bearer ' + CF_TOKEN
            else:
                account = self.headers.get('X-CF-Account', '').strip()
                token = self.headers.get('Authorization', '')
                if not account or not token or not set(account) <= SAFE:
                    return self._json(400, {'success': False, 'errors': [{'message': 'Missing Cloudflare account ID / token'}]})
            return self._relay(f'https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/@cf/{model}',
                               body, {'Authorization': token, 'Content-Type': self.headers.get('Content-Type', 'application/json')}, timeout=180)

        self.send_error(404)

    # ---- helpers ----
    def _code_ok(self):
        if not ACCESS_CODE:
            return not ON_HOST          # no passcode is only allowed on your own PC
        return hmac.compare_digest(self.headers.get('X-Access-Code', '').strip().encode(), ACCESS_CODE.encode())

    def _relay(self, url, body, headers, timeout):
        req = urllib.request.Request(url, data=body, method='POST', headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                self._send(r.status, r.read(), r.headers.get('Content-Type', 'application/json'))
        except urllib.error.HTTPError as e:
            self._send(e.code, e.read(), e.headers.get('Content-Type', 'application/json'))
        except Exception as e:  # network / timeout
            self._json(502, {'success': False, 'errors': [{'message': f'Server could not reach the API: {e}'}],
                             'error': {'message': f'Server could not reach the API: {e}'}})

    def _json(self, code, obj):
        self._send(code, json.dumps(obj).encode(), 'application/json')

    def _send(self, code, data, ctype):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)


if __name__ == '__main__':
    host = '0.0.0.0' if ON_HOST else '127.0.0.1'
    mode = 'hosted (keys on server, passcode required)' if HOSTED else 'local (keys typed in the page)'
    print(f'Sketch -> 3D on http://{"localhost" if not ON_HOST else host}:{PORT}  [{mode}]', flush=True)
    ThreadingHTTPServer((host, PORT), Handler).serve_forever()
