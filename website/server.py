#!/usr/bin/env python3
"""A read-only public website; passport data stays isolated in the Telegram bot."""
import json
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent

class PublicSiteHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; base-uri 'self'; form-action 'none'; "
            "frame-ancestors 'none'; object-src 'none'; connect-src 'self'; "
            "img-src 'self' data:; style-src 'self'; script-src 'self'"
        )
        self.send_header("Cache-Control", "public, max-age=300")
        super().end_headers()

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/healthz":
            payload = b'{"status":"ok","bookings":"not_connected"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        if path == "/privacy":
            self.path = "/privacy.html"
        elif path == "/":
            self.path = "/index.html"
        super().do_GET()

    def do_POST(self):
        """Never accept passports or any applicant data on this public site."""
        self.send_error(405, "The public website does not accept applications or uploads.")

    def log_message(self, format, *args):
        # Do not accidentally log URLs with query strings.
        msg = str(format) % args
        print("website: " + msg[:180], flush=True)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    if not 1 <= port <= 65535:
        raise SystemExit("Invalid port")
    httpd = ThreadingHTTPServer(("0.0.0.0", port), PublicSiteHandler)
    print(f"Visa Slots Antalya web running on port {port}", flush=True)
    httpd.serve_forever()
