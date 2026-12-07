"""Small helpers shared by every module: HTTP, private files, output."""
from __future__ import annotations

import json
import os
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

# Cloudflare in front of Spaceship and Instantly blocks Python's default User-Agent (error 1010).
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) inboxkiln/1.0"


def _ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # optional; fixes missing root certificates on some Python installs

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


CTX = _ssl_context()


def _parse(raw: bytes):
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except ValueError:
        return raw.decode(errors="ignore")[:800]


def request(method: str, url: str, *, json_body=None, form=None, headers=None, timeout: int = 40):
    """One HTTP call. Returns (status, parsed_body, headers). Never raises on HTTP errors."""
    h = {"User-Agent": UA}
    h.update(headers or {})
    data = None
    if json_body is not None:
        data = json.dumps(json_body).encode()
        h["Content-Type"] = "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form).encode()
        h["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
            return r.status, _parse(r.read()), {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        return e.code, _parse(e.read()), {k.lower(): v for k, v in (e.headers or {}).items()}


def write_private(path: str, text: str) -> None:
    """Write a file only its owner can read (600 from the moment it exists)."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.chmod(path, 0o600)


def die(msg: str, code: int = 1):
    print(msg, file=sys.stderr)
    raise SystemExit(code)


def table(rows: list[list], header: list[str]) -> str:
    """Plain text table, no dependencies."""
    cells = [[str(c) for c in header]] + [[str(c) for c in r] for r in rows]
    widths = [max(len(r[i]) for r in cells) for i in range(len(header))]
    line = lambda r: "  ".join(c.ljust(widths[i]) for i, c in enumerate(r)).rstrip()
    out = [line(cells[0]), "  ".join("-" * w for w in widths)]
    out += [line(r) for r in cells[1:]]
    return "\n".join(out)
