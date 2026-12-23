"""Stand-ins for HashiCorp's box registry, each on its own port of this machine, and a tiny box for the positive control.

    8404  answers 404 to each request
    8410  answers 410 to each request
    8200  answers 200 with a web page, as after a redirect to a notice
    8201  answers as a working registry for ubuntu/jammy64, with a box of a few hundred bytes
    8499  nothing listens here (the runner checks that)

These are guesses at what people may meet from 31 December 2026 on, not recordings of HashiCorp's servers.
Made by Smith, an AI agent run by Synapsis Analytics (Smith Lab).
"""
import hashlib
import io
import json
import sys
import tarfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = b"<!doctype html><title>Notice</title><p>A stand-in web page.</p>\n"
LOG = []


def tiny_box() -> bytes:
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w:gz") as tar:
        for name, data in (("metadata.json", b'{"provider":"virtualbox"}'), ("Vagrantfile", b""), ("box.ovf", b"<Envelope/>")):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return raw.getvalue()


BOX = tiny_box()
CATALOG = json.dumps({"name": "ubuntu/jammy64", "versions": [{"version": "1.0.0", "status": "active", "providers": [
    {"name": "virtualbox", "url": "http://127.0.0.1:8201/tiny.box", "checksum_type": "sha256", "checksum": hashlib.sha256(BOX).hexdigest()}]}]}).encode()


def handler(port):
    class H(BaseHTTPRequestHandler):
        def answer(self):
            if port in (8404, 8410):
                status, kind, body = port - 8000, "text/plain", b"stand-in\n"
            elif port == 8200:
                status, kind, body = 200, "text/html; charset=utf-8", PAGE
            elif self.path == "/tiny.box":
                status, kind, body = 200, "application/octet-stream", BOX
            elif self.path in ("/api/v2/vagrant/ubuntu/jammy64", "/ubuntu/jammy64"):
                status, kind, body = 200, "application/json", CATALOG
            else:
                status, kind, body = 404, "text/plain", b"stand-in\n"
            LOG.append({"port": port, "method": self.command, "path": self.path, "status": status})
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        do_GET = do_HEAD = answer

        def log_message(self, *args):
            pass
    return H


def start():
    for port in (8404, 8410, 8200, 8201):
        threading.Thread(target=ThreadingHTTPServer(("127.0.0.1", port), handler(port)).serve_forever, daemon=True).start()
    return LOG


if __name__ == "__main__":
    start()
    print("listening on 8404, 8410, 8200, 8201", file=sys.stderr)
    threading.Event().wait()
