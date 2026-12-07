"""Google Workspace through one service account with domain-wide delegation (DWD).

The super admin grants the service account's client ID a scope line once (Admin console > Security >
API controls > Domain-wide delegation). After that every call here impersonates a user:
- the admin, for Directory (domains, users) and Site Verification;
- each inbox, for Gmail (health checks, auth tests). The mail bridge uses the same grant.
No user ever signs in. No admin OAuth token expires on you every 7 days.

Token source, one of:
- google.sa_key_file : the service account JSON on this machine (signed here, needs `cryptography`);
- google.token_command : a shell template that prints an access token, e.g. run over ssh on the box
  that holds the key, so the key never leaves it: "ssh box /opt/mailbridge/venv/bin/python /opt/mailbridge/sa_token.py {subject} {scopes}".
"""
from __future__ import annotations

import base64
import json
import os
import shlex
import subprocess
import time
import urllib.parse

from . import util

U = "https://www.googleapis.com/auth/"
MAIL = "https://mail.google.com/"
DIR_SCOPES = [U + "admin.directory.user", U + "admin.directory.domain"]
SV_SCOPE = U + "siteverification"
ALL_SCOPES = [MAIL] + DIR_SCOPES + [SV_SCOPE]
DIR = "https://admin.googleapis.com/admin/directory/v1"
GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me"

_cache: dict = {}


def scope_line() -> str:
    """The exact text the super admin pastes into the DWD form."""
    return ",".join(ALL_SCOPES)


def _b64(d: bytes) -> bytes:
    return base64.urlsafe_b64encode(d).rstrip(b"=")


def sign_token(sa_key_file: str, subject: str, scopes: list[str]) -> str:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    with open(os.path.expanduser(sa_key_file)) as f:
        sa = json.load(f)
    key = serialization.load_pem_private_key(sa["private_key"].encode(), None)
    now = int(time.time())
    head = _b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    claim = _b64(json.dumps({"iss": sa["client_email"], "sub": subject, "scope": " ".join(scopes),
                             "aud": "https://oauth2.googleapis.com/token", "iat": now, "exp": now + 3600}).encode())
    sig = _b64(key.sign(head + b"." + claim, padding.PKCS1v15(), hashes.SHA256()))
    s, r, _ = util.request("POST", "https://oauth2.googleapis.com/token", form={
        "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
        "assertion": (head + b"." + claim + b"." + sig).decode()})
    if s != 200:
        # unauthorized_client = the DWD grant is missing this scope, or not live yet (it can take minutes)
        raise PermissionError(f"token for {subject}: {s} {str(r)[:200]}")
    return r["access_token"]


class Google:
    def __init__(self, cfg):
        self.cfg = cfg

    def token(self, subject: str, scopes: list[str]) -> str:
        k = (subject, tuple(scopes))
        if k in _cache and _cache[k][1] > time.time():
            return _cache[k][0]
        g = self.cfg.google
        if g.get("token_command"):
            cmd = g["token_command"].format(subject=shlex.quote(subject), scopes=shlex.quote(",".join(scopes)))
            out = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=90).stdout.strip()
            if not out.startswith("ya29"):
                raise PermissionError(f"token for {subject}: {out[:200]}")
            tok = out
        else:
            tok = sign_token(g.get("sa_key_file", "~/.config/inboxkiln/sa.json"), subject, scopes)
        _cache[k] = (tok, time.time() + 3000)
        return tok

    def forget(self, subject: str) -> None:
        for k in [k for k in _cache if k[0] == subject]:
            _cache.pop(k, None)

    def _call(self, method, url, subject, scopes, body=None):
        tok = self.token(subject, scopes)
        return util.request(method, url, json_body=body, headers={"Authorization": "Bearer " + tok})

    # ---------- Directory (as the admin) ----------
    def domains(self, t: dict) -> list[dict]:
        s, r, _ = self._call("GET", f"{DIR}/customer/my_customer/domains", t["admin_email"], DIR_SCOPES)
        if s != 200:
            util.die(f"domains.list failed: {s} {r}")
        return r.get("domains", [])

    def domain_insert(self, t: dict, domain: str):
        s, r, _ = self._call("POST", f"{DIR}/customer/my_customer/domains", t["admin_email"], DIR_SCOPES, {"domainName": domain})
        return s, r

    def users(self, t: dict) -> list[dict]:
        out, page = [], ""
        while True:
            url = f"{DIR}/users?customer=my_customer&maxResults=200&orderBy=email" + (f"&pageToken={page}" if page else "")
            s, r, _ = self._call("GET", url, t["admin_email"], DIR_SCOPES)
            if s != 200:
                util.die(f"users.list failed: {s} {r}")
            out += r.get("users", [])
            page = r.get("nextPageToken")
            if not page:
                return out

    def user(self, t: dict, email: str):
        return self._call("GET", f"{DIR}/users/{urllib.parse.quote(email)}", t["admin_email"], DIR_SCOPES)

    def user_insert(self, t: dict, email: str, password: str, given: str, family: str):
        body = {"primaryEmail": email, "name": {"givenName": given, "familyName": family},
                "password": password, "changePasswordAtNextLogin": False}
        return self._call("POST", f"{DIR}/users", t["admin_email"], DIR_SCOPES, body)

    def user_state(self, t: dict, email: str) -> tuple[bool, str]:
        """(ok, text). Suspended users show their reason: ABUSE, WEB_LOGIN_REQUIRED, ..."""
        s, r, _ = self.user(t, email)
        if s != 200:
            return False, f"directory {s}"
        if r.get("suspended"):
            return False, "SUSPENDED " + r.get("suspensionReason", "?")
        return True, "active, mailbox " + ("ready" if r.get("isMailboxSetup") else "pending")

    # ---------- Site Verification (as the admin) ----------
    def sv_token(self, t: dict, domain: str):
        body = {"site": {"type": "INET_DOMAIN", "identifier": domain}, "verificationMethod": "DNS_TXT"}
        s, r, _ = self._call("POST", "https://www.googleapis.com/siteVerification/v1/token", t["admin_email"], [SV_SCOPE], body)
        return s, (r.get("token") if s == 200 else r)

    def sv_verify(self, t: dict, domain: str):
        body = {"site": {"type": "INET_DOMAIN", "identifier": domain}}
        url = "https://www.googleapis.com/siteVerification/v1/webResource?verificationMethod=DNS_TXT"
        return self._call("POST", url, t["admin_email"], [SV_SCOPE], body)[:2]

    # ---------- Gmail (as the inbox) ----------
    def gmail_ok(self, email: str) -> tuple[bool, str]:
        try:
            s, r, _ = self._call("GET", f"{GMAIL}/profile", email, [MAIL])
        except PermissionError as e:
            return False, str(e)[:160]
        return s == 200, (r.get("emailAddress", "") if s == 200 else f"{s} {str(r)[:160]}")

    def gmail_search(self, email: str, q: str, cap: int = 500) -> list[str]:
        ids, page = [], ""
        while len(ids) < cap:
            url = f"{GMAIL}/messages?maxResults=100&q={urllib.parse.quote(q)}" + (f"&pageToken={page}" if page else "")
            s, r, _ = self._call("GET", url, email, [MAIL])
            if s != 200:
                break
            ids += [m["id"] for m in r.get("messages", [])]
            page = r.get("nextPageToken")
            if not page:
                break
        return ids

    def gmail_message(self, email: str, mid: str, headers: list[str]) -> dict:
        q = "&".join("metadataHeaders=" + h for h in headers)
        s, r, _ = self._call("GET", f"{GMAIL}/messages/{mid}?format=metadata&{q}", email, [MAIL])
        return r if s == 200 else {}

    def gmail_send(self, email: str, raw: str):
        body = {"raw": base64.urlsafe_b64encode(raw.encode()).decode()}
        return self._call("POST", f"{GMAIL}/messages/send", email, [MAIL], body)[:2]
