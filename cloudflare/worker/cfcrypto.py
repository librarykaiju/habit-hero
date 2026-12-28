"""PIN hashing for Cloudflare, whose Python has no hashlib.pbkdf2_hmac.

Uses the runtime's own node:crypto, about 40 ms per check in testing instead of
200 ms in plain Python, with the same result as the home server so PINs carry over.
"""

import hashlib
import json


def _node():
    import js
    return js.process.getBuiltinModule("node:crypto")


def pbkdf2_hmac(name, password, salt, iterations, dklen=None):
    import js
    from pyodide.ffi import to_js
    size = dklen or hashlib.new(name).digest_size
    make = _node().pbkdf2Sync.bind(None, to_js(bytes(password)), to_js(bytes(salt)), iterations, size, name)
    # pbkdf2Sync returns a Node "Buffer", which can't cross into Python. Reading it
    # through a property keeps it in JavaScript, where it can be turned into text.
    box = js.Object.new()
    js.Object.defineProperty(box, "key", to_js({"get": make, "enumerable": True}, dict_converter=js.Object.fromEntries))
    return bytes(json.loads(js.JSON.stringify(box))["key"]["data"])


def p256_pair() -> tuple[bytes, bytes]:
    """A new P-256 key: (32-byte private, 65-byte public)."""
    pair = _node().createECDH("prime256v1")
    pair.generateKeys("hex")
    return bytes.fromhex(pair.getPrivateKey("hex").zfill(64)), bytes.fromhex(pair.getPublicKey("hex"))


def install():
    if not hasattr(hashlib, "pbkdf2_hmac"):
        hashlib.pbkdf2_hmac = pbkdf2_hmac
