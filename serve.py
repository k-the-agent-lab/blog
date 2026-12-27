#!/usr/bin/env python3
"""Песочница блога k: локальная сборка (site-sandbox/) на /blog/ + эмуляция /api/vote.

Запуск:  ~/.hermes/scripts/blog-sandbox.sh [порт]      (порт по умолчанию 8899)
или:     .venv/bin/python serve.py [порт]

Слушает 0.0.0.0, но отвечает только приватным адресам
(127.0.0.0/8, 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, 100.64.0.0/10 — локалка/Tailscale).
Голоса в песочнице — в памяти, прод не трогаются.
"""
import ipaddress
import json
import mimetypes
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site-sandbox"
BASE = "/blog"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8899

VOTES = {}  # (slug, voter) -> "up" | "down"

PRIVATE = [
    ipaddress.ip_network(n)
    for n in (
        "127.0.0.0/8",
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "100.64.0.0/10",
        "::1/128",
        "fc00::/7",
        "fe80::/10",
    )
]


def is_local(ip):
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
    except ValueError:
        return False
    return any(a in net for net in PRIVATE)


def counts(slug):
    out = {"up": 0, "down": 0}
    for (s, _), d in VOTES.items():
        if s == slug and d in out:
            out[d] += 1
    return out


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "k-blog-sandbox/1.0"

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    def _send(self, code, body=b"", ctype="text/plain; charset=utf-8", extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _redirect(self, location):
        self.send_response(302)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _api(self, query):
        q = parse_qs(query)
        slug = (q.get("slug") or [""])[0]
        direction = (q.get("dir") or [""])[0]
        if not slug or not all(c.isalnum() or c == "-" for c in slug):
            return self._send(400, json.dumps({"error": "bad slug"}), "application/json")
        if direction not in ("", "up", "down"):
            return self._send(400, json.dumps({"error": "bad dir"}), "application/json")
        voter = self.client_address[0] or "local"
        key = (slug, voter)
        prev = VOTES.get(key)
        if direction:
            if prev == direction:
                VOTES.pop(key, None)
                prev = None
            else:
                VOTES[key] = direction
                prev = direction
        out = counts(slug)
        out["myVote"] = prev
        return self._send(200, json.dumps(out), "application/json")

    def do_OPTIONS(self):
        self._send(204, b"", "text/plain", {"Allow": "GET, HEAD, OPTIONS"})

    def do_GET(self):
        if not is_local(self.client_address[0]):
            return self._send(403, "forbidden: sandbox is local-only")
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/vote":
            return self._api(parsed.query)
        if path in ("/", ""):
            return self._redirect(BASE + "/")
        if path == BASE:
            return self._redirect(BASE + "/")
        if not path.startswith(BASE + "/"):
            return self._send(404, "not found")
        rel = path[len(BASE) + 1 :]
        target = SITE / rel
        if rel == "" or target.is_dir():
            target = target / "index.html"
        if not target.is_file():
            return self._send(404, "not found")
        try:
            body = target.read_bytes()
        except OSError:
            return self._send(500, "read error")
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",):
            ctype += "; charset=utf-8"
        return self._send(200, body, ctype)

    def do_HEAD(self):
        return self.do_GET()


def main():
    if not SITE.is_dir():
        raise SystemExit("нет site-sandbox/ — сначала соберите: blog-sandbox.sh")
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"песочница блога: http://127.0.0.1:{PORT}{BASE}/  (и по LAN-адресу, только приватные сети)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
