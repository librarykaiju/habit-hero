"""Sends phone alerts from Cloudflare, in place of push.py's thread and pywebpush.

push.py still decides what to send, to whom and when. This file only does the
encryption (RFC 8291) and signing (RFC 8292) with the runtime's own WebCrypto,
and posts with fetch.
"""

import hashlib
import hmac
import json
import os
import time
from urllib.parse import urlparse

import cfcrypto
import push

RECORD_SIZE = 4096


def _new_pair() -> tuple[str, str]:
    private, public = cfcrypto.p256_pair()
    return push._b64(private), push._b64(public)


def install():
    push.available = lambda: True
    push._new_pair = _new_pair


def configure(zone, contact: str | None):
    push.ZONE = zone
    push.CONTACT = (contact or "").strip() or push.CONTACT


# ---------------------------------------------------------------------------
# Encryption: everything except the three WebCrypto calls is plain Python
# ---------------------------------------------------------------------------


def _hmac(key: bytes, data: bytes) -> bytes:
    return hmac.new(key, data, hashlib.sha256).digest()


def content_keys(shared: bytes, auth: bytes, device_public: bytes, our_public: bytes, salt: bytes) -> tuple[bytes, bytes]:
    """The one-time AES key and nonce for a message."""
    ikm = _hmac(_hmac(auth, shared), b"WebPush: info\0" + device_public + our_public + b"\x01")
    prk = _hmac(salt, ikm)
    return (_hmac(prk, b"Content-Encoding: aes128gcm\0\x01")[:16],
            _hmac(prk, b"Content-Encoding: nonce\0\x01")[:12])


def body_header(salt: bytes, our_public: bytes) -> bytes:
    return salt + RECORD_SIZE.to_bytes(4, "big") + bytes([len(our_public)]) + our_public


def token_text(private_claims: dict) -> str:
    """The part of a VAPID token that gets signed."""
    head = push._b64(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    return head + "." + push._b64(json.dumps(private_claims, separators=(",", ":")).encode())


def _js(value):
    import js
    from pyodide.ffi import to_js
    return to_js(value, dict_converter=js.Object.fromEntries)


def _bytes(buffer) -> bytes:
    return bytes(buffer) if isinstance(buffer, (bytes, bytearray, memoryview)) else bytes(buffer.to_py())


async def encrypt(data: bytes, p256dh: str, auth: str) -> bytes:
    import js
    subtle = js.crypto.subtle
    curve = {"name": "ECDH", "namedCurve": "P-256"}
    device_public, secret = push._unb64(p256dh), push._unb64(auth)
    pair = await subtle.generateKey(_js(curve), False, _js(["deriveBits"]))
    our_public = _bytes(await subtle.exportKey("raw", pair.publicKey))
    device_key = await subtle.importKey("raw", _js(device_public), _js(curve), False, _js([]))
    algorithm = js.Object.new()
    algorithm.name, algorithm.public = "ECDH", device_key
    shared = _bytes(await subtle.deriveBits(algorithm, pair.privateKey, 256))
    salt = os.urandom(16)
    key, nonce = content_keys(shared, secret, device_public, our_public, salt)
    aes = await subtle.importKey("raw", _js(key), "AES-GCM", False, _js(["encrypt"]))
    sealed = _bytes(await subtle.encrypt(_js({"name": "AES-GCM", "iv": nonce}), aes, _js(data + b"\x02")))
    return body_header(salt, our_public) + sealed


async def sign(text: str, private_key: str, public_key: str) -> str:
    import js
    subtle = js.crypto.subtle
    point = push._unb64(public_key)
    jwk = {"kty": "EC", "crv": "P-256", "d": push._b64(push._unb64(private_key).rjust(32, b"\0")),
           "x": push._b64(point[1:33]), "y": push._b64(point[33:]), "ext": True}
    curve = {"name": "ECDSA", "namedCurve": "P-256", "hash": "SHA-256"}
    key = await subtle.importKey("jwk", _js(jwk), _js(curve), False, _js(["sign"]))
    return push._b64(_bytes(await subtle.sign(_js(curve), key, _js(text.encode()))))


_tokens: dict = {}


async def auth_header(private_key: str, public_key: str, endpoint: str) -> str:
    url = urlparse(endpoint)
    aud, now = f"{url.scheme}://{url.netloc}", time.time()
    cached = _tokens.get((private_key, aud))
    if not cached or cached[0] < now:
        text = token_text({"sub": push.CONTACT, "aud": aud, "exp": int(now) + 2 * push.TOKEN_SECONDS})
        token = text + "." + await sign(text, private_key, public_key)
        cached = _tokens[(private_key, aud)] = (now + push.TOKEN_SECONDS, f"vapid t={token},k={public_key}")
    return cached[1]


async def post(url: str, headers: dict, body: bytes) -> int:
    import js
    # "manual": push services never redirect, so don't follow one elsewhere.
    options = _js({"method": "POST", "headers": headers, "body": body, "redirect": "manual"})
    options.signal = js.AbortSignal.timeout(push.SEND_TIMEOUT * 1000)
    response = await js.fetch(url, options)
    if response.body:
        await response.body.cancel()
    return response.status


def outcome(status: int) -> str:
    """The same rules as push.send."""
    if 200 <= status < 300:
        return "ok"
    if status in (404, 410):
        return "gone"
    return "retry" if status == 429 or status >= 500 else "failed"


async def send(device: dict, alert: dict, pair: dict, ttl: int) -> str:
    host = urlparse(device["endpoint"]).hostname
    try:
        body = await encrypt(json.dumps(alert).encode(), device["p256dh"], device["auth"])
        headers = {"Authorization": await auth_header(pair["private_key"], pair["public_key"], device["endpoint"]),
                   "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "TTL": str(ttl)}
    except Exception as e:
        print(f"Push to {host} failed: {type(e).__name__}")
        return "failed"
    try:
        status = await post(device["endpoint"], headers, body)
    except Exception as e:
        print(f"Push to {host} failed: {type(e).__name__}")
        return "retry"
    result = outcome(status)
    if result != "ok":
        # The device address is private to its owner, so only the service's name is logged.
        print(f"Push to {host} answered with status {status}")
    return result
