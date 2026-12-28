#!/usr/bin/env python3
"""End-to-end check of phone alerts from the local Worker (started as in compare_servers.py).

Pretends to be a phone and a push service: signs up for alerts, has another hero send a
message, then opens what the Worker posts with the same libraries phones' services are tested with.
Needs the packages in requirements.txt.
"""

import base64
import json
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import http_ece
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from py_vapid import Vapid02

ROOT = Path(__file__).resolve().parents[2]
got, answers = [], []


def b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


class Sink(BaseHTTPRequestHandler):
    def do_POST(self):
        got.append((time.time(), dict(self.headers.items()), self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(answers.pop(0) if answers else 201)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


def wait_for(count, seconds):
    end = time.time() + seconds
    while len(got) < count and time.time() < end:
        time.sleep(0.2)
    return len(got) >= count


def main():
    base, family = sys.argv[1], sys.argv[2]
    secrets = dict(x.split("=", 1) for x in (ROOT / "cloudflare/.dev.vars").read_text().splitlines() if "=" in x)
    entry = json.loads(secrets["FAMILIES"].strip("'"))[family]
    threading.Thread(target=HTTPServer(("127.0.0.1", 8795), Sink).serve_forever, daemon=True).start()
    cookie = ""

    def call(path, body=None, token=None):
        nonlocal cookie
        headers = {"Content-Type": "application/json", "Cookie": cookie, **({"Authorization": "Bearer " + token} if token else {})}
        req = urllib.request.Request(base + "/api" + path, None if body is None else json.dumps(body).encode(), headers)
        with urllib.request.urlopen(req, timeout=30) as r:
            if path == "/gate":
                cookie = r.headers["Set-Cookie"].split(";")[0]
            return json.loads(r.read())

    call("/gate", {"passcode": entry["passcode"]})
    gm = call("/players", {"name": "Ada", "pin": "4321", "party_name": "T"})
    call("/settings", {"quiet_start": "00:00", "quiet_end": "00:00"}, gm["token"])
    call("/players", {"name": "Bo", "pin": "1111", "is_kid": True, "party_id": gm["player"]["party_id"]}, gm["token"])
    kid = call("/login", {"name": "Bo", "pin": "1111"})
    key = ec.generate_private_key(ec.SECP256R1())
    auth = b"0123456789abcdef"
    point = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    call("/push/subscribe", {"endpoint": "https://web.push.apple.com/made-up", "keys": {"p256dh": b64(point), "auth": b64(auth)}}, gm["token"])
    server_key = call("/payload", None, gm["token"])["push"]["public_key"]

    def opened(i):
        _, headers, body = got[i]
        headers = {k.lower(): v for k, v in headers.items()}
        assert headers["content-encoding"] == "aes128gcm" and int(headers["ttl"]) >= 60, headers
        assert headers["x-real-address"] == "https://web.push.apple.com/made-up"
        assert Vapid02.verify(headers["authorization"]), "the signature is wrong"
        assert headers["authorization"].endswith("k=" + server_key)
        return json.loads(http_ece.decrypt(body, private_key=key, auth_secret=auth, version="aes128gcm"))

    call("/message", {"body": "the secret text"}, kid["token"])
    assert wait_for(1, 15), "no alert arrived"
    alert = opened(0)
    assert alert["title"] == "New message from Bo" and "secret" not in json.dumps(alert), alert
    print("message alert: arrived, signed, opened:", alert["title"])

    call("/push/test", {}, gm["token"])
    assert wait_for(2, 15), "no test alert"
    print("test alert:", opened(1)["title"])

    time.sleep(6)
    assert len(got) == 2, "alerts were sent twice"
    answers.append(503)
    call("/message", {"body": "again"}, kid["token"])
    assert wait_for(3, 15)
    first = got[2][0]
    assert wait_for(4, 80), "it did not try again"
    print(f"busy push service: tried again after {got[3][0] - first:.0f} seconds")
    answers.append(410)
    call("/message", {"body": "gone"}, kid["token"])
    assert wait_for(5, 15)
    time.sleep(1)
    try:
        call("/push/test", {}, gm["token"])
        raise SystemExit("a phone that is gone was not forgotten")
    except urllib.error.HTTPError as e:
        assert e.code == 400
    print("phone that is gone: forgotten")


if __name__ == "__main__":
    main()
