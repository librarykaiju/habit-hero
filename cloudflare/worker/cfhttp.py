"""Runs heroes.Handler without a network socket: a request in, a response out."""

import io
from http.client import HTTPMessage

import heroes


class WorkerHandler(heroes.Handler):
    def __init__(self, method: str, path: str, headers, body: bytes):
        # Deliberately not calling super().__init__, which would read from a socket.
        self.command, self.path = method, path
        self.requestline = f"{method} {path.split('?')[0]} HTTP/1.1"
        self.request_version = "HTTP/1.1"
        self.client_address = ("", 0)
        self.close_connection = True
        self.directory = heroes.STATIC_DIR
        self.headers = HTTPMessage()
        for name, value in headers:
            if name.lower() != "content-length":
                self.headers[name] = value
        self.headers["Content-Length"] = str(len(body))
        self.rfile, self.wfile = io.BytesIO(body), io.BytesIO()
        self._headers_buffer = []
        self.status, self.out_headers = 500, []

    def log_message(self, fmt, *args):
        print(f"{self.command} {self.path.split('?')[0]} {args[1] if len(args) > 1 else ''}")

    def send_response(self, code, message=None):
        self.log_request(code)
        self.status = int(code)

    def send_header(self, keyword, value):
        if keyword.lower() == "set-cookie":
            value += "; Secure"
        self.out_headers.append((keyword, str(value)))

    def flush_headers(self):
        self._headers_buffer = []


def run(method: str, path: str, headers, body: bytes) -> tuple[int, list, bytes]:
    h = WorkerHandler(method, path, headers, body)
    if method == "GET":
        h.do_GET()
    elif method == "POST":
        h.do_POST()
    else:
        h._err(405, "Method not allowed")
    return h.status, h.out_headers, h.wfile.getvalue()
