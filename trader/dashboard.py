"""Loopback-only read-only dashboard. No broker or mutation endpoints."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import ipaddress
import json
from pathlib import Path
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parent


def make_server(trader,port=8810):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass
        def respond(self,status,payload,content_type,head=False):
            self.send_response(status)
            self.send_header("Content-Type",content_type)
            self.send_header("Content-Length",str(len(payload)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("X-Frame-Options","DENY")
            self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            if not head:
                self.wfile.write(payload)
        def dispatch(self,head=False):
            if self.headers.get("Host") not in {f"localhost:{self.server.server_port}",
                 f"{self.server.server_address[0]}:{self.server.server_port}"}:
                self.respond(403,b"Invalid host","text/plain",head)
                return
            path=urlsplit(self.path).path
            if path=="/api/state":
                self.respond(200,json.dumps(trader.snapshot(),allow_nan=False).encode(),"application/json",head)
            elif path in ("/","/dashboard.js","/dashboard.css"):
                filename,mime={"/":("index.html","text/html"),"/dashboard.js":("dashboard.js","text/javascript"),"/dashboard.css":("dashboard.css","text/css")}[path]
                self.respond(200,(ROOT/filename).read_bytes(),mime+"; charset=utf-8",head)
            else:
                self.respond(404,b"Not found","text/plain",head)
        def do_GET(self):
            self.dispatch()
        def do_HEAD(self):
            self.dispatch(True)
        def do_POST(self):
            self.respond(405,b"Read only","text/plain")
        do_DELETE=do_PUT=do_PATCH=do_POST
    return ThreadingHTTPServer((str(ipaddress.IPv4Address(0x7f000001)),port),Handler)
