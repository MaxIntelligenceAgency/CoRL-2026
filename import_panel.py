"""A one-use localhost form for the timestamped workshop transcript."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs
from pathlib import Path
import re
import secrets
import sys

target = Path(sys.argv[1]).resolve() / 'Captions' / 'Grounded 4D - Tencent [2O7akLqkbc].raw.txt'
token = '/' + secrets.token_urlsafe(20)


class Import(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != token:
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(b'<h1>CoRL local transcript import</h1><form method=post>'
                          b'<textarea name=text aria-label="Tencent transcript" rows=20 cols=90></textarea>'
                          b'<button>Save transcript locally</button></form>')

    def do_POST(self):
        size = int(self.headers['Content-length'])
        if self.path != token or size > 2000000 or self.headers.get('Origin') != base:
            return self.send_error(403)
        text = parse_qs(self.rfile.read(size).decode())['text'][0].replace('\r\n','\n')
        rows = text.strip().split('\n\n')
        if not all(re.fullmatch(r'[^\n]+\n(?:\d+:)?\d\d:\d\d\n[^\n]+',r) for r in rows):
            return self.send_error(400)
        with target.open('x') as f:
            f.write(text)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(f'Saved {len(rows)} turns in Captions.'.encode())
        self.server.done = True


with HTTPServer(('127.0.0.1',0), Import) as server:
    base = f'http://127.0.0.1:{server.server_port}'
    print(base+token, flush=True)
    server.timeout = 180
    server.handle_timeout = lambda: setattr(server, 'done',True)
    while not getattr(server,'done',False):
        server.handle_request()
