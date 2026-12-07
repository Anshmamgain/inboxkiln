"""Instantly API v2: add inboxes through the bridge, warm-up, ramp, pause.

Key: INSTANTLY_API_KEY (Settings > Integrations > API, v2 key with accounts scope).

Facts we learned the hard way:
- Use provider_code 1 (IMAP/SMTP) for bridge inboxes. provider_code 2 (Google) is accepted, then
  within about an hour every bridge inbox shows a connection error. The label does not change
  deliverability: Google's servers send either way.
- Instantly rejects an empty body sent with a JSON content type. util.request only sets one with a body.
- In a shared workspace, every write names YOUR inboxes. Never use include_all_emails.
"""
from __future__ import annotations

import urllib.parse

from . import util

BASE = "https://api.instantly.ai/api/v2"
STATUS = {1: "active", 2: "paused", -1: "connection error", -2: "soft bounce error", -3: "sending error"}
WARMUP = {0: "off", 1: "on", -1: "banned", -2: "spam folder unknown", -3: "permanent suspension"}


class Instantly:
    def __init__(self, cfg):
        self.cfg = cfg
        self.h = {"Authorization": "Bearer " + cfg.secret("INSTANTLY_API_KEY")}

    def call(self, method, path, body=None):
        s, r, _ = util.request(method, BASE + path, json_body=body, headers=self.h, timeout=60)
        return s, r

    def accounts(self) -> list[dict]:
        out, after = [], ""
        while True:
            s, r = self.call("GET", "/accounts?limit=100" + (f"&starting_after={urllib.parse.quote(after)}" if after else ""))
            if s != 200:
                util.die(f"GET /accounts failed: {s} {r}")
            out += r.get("items", [])
            after = r.get("next_starting_after")
            if not after or not r.get("items"):
                return out

    def account(self, email: str):
        return self.call("GET", f"/accounts/{urllib.parse.quote(email)}")

    def add(self, email: str, password: str) -> tuple[int, object]:
        ins, snd, host = self.cfg.instantly, self.cfg.sender, self.cfg.bridge["host"]
        w = ins.get("warmup", {})
        body = {
            "email": email, "first_name": snd["first_name"], "last_name": snd["last_name"],
            "provider_code": 1,
            "imap_username": email, "imap_password": password, "imap_host": host, "imap_port": 993,
            "smtp_username": email, "smtp_password": password, "smtp_host": host, "smtp_port": 465,
            "daily_limit": int(ins.get("daily_limit", 5)),
            "sending_gap": int(ins.get("sending_gap", 10)),
            "enable_slow_ramp": bool(ins.get("slow_ramp", True)),
            "warmup": {"limit": int(w.get("limit", 10)), "increment": str(w.get("increment", "1")),
                       "reply_rate": int(w.get("reply_rate", 30))},
        }
        return self.call("POST", "/accounts", body)

    def warmup_enable(self, emails: list[str]):
        return self.call("POST", "/accounts/warmup/enable", {"emails": emails})

    def patch(self, email: str, body: dict):
        return self.call("PATCH", f"/accounts/{urllib.parse.quote(email)}", body)

    def pause(self, email: str):
        return self.call("POST", f"/accounts/{urllib.parse.quote(email)}/pause")

    def warmup_analytics(self, emails: list[str]):
        return self.call("POST", "/accounts/warmup-analytics", {"emails": emails})
