"""Config, secrets and the private inbox store.

config.json  : what you are building (domains, sender name, tenants). Safe to read, git-ignored anyway.
.env file    : API keys only. Bare KEY=value lines, chmod 600. Never printed.
inbox CSVs   : one per tenant, email + generated password + state. chmod 600. Never printed.
"""
from __future__ import annotations

import csv
import io
import json
import os

from . import util

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIELDS = ["email", "password", "created", "state"]


def _expand(p: str) -> str:
    return os.path.expanduser(p) if p else p


class Config:
    def __init__(self, path: str | None = None):
        self.path = path or os.environ.get("KILN_CONFIG") or os.path.join(ROOT, "config.json")
        if not os.path.exists(self.path):
            util.die(f"No config at {self.path}. Copy config.example.json to config.json and fill it in.")
        with open(self.path) as f:
            self.raw = json.load(f)
        r = self.raw
        self.sender = r["sender"]
        self.tenants = r["tenants"]
        self.dns = r.get("dns", {})
        self.spaceship = r.get("spaceship", {})
        self.google = r.get("google", {})
        self.bridge = r.get("bridge", {})
        self.instantly = r.get("instantly", {})
        self.creation = r.get("creation", {})
        self.prices = r.get("prices", {})
        paths = r.get("paths", {})
        self.state_dir = _expand(paths.get("state_dir", "~/.config/inboxkiln"))
        self.env_file = _expand(paths.get("env_file", os.path.join(self.state_dir, ".env")))

    # ---------- tenants and addresses ----------
    def tenant(self, name: str | None = None) -> dict:
        if not name:
            return self.tenants[0]
        for t in self.tenants:
            if t["name"] == name:
                return t
        util.die(f"No tenant named {name!r} in config.json")

    def sending_domains(self, t: dict) -> list[str]:
        return list(t["sending_domains"])

    def all_sending_domains(self) -> list[str]:
        out = []
        for t in self.tenants:
            out += [d for d in t["sending_domains"] if d not in out]
        return out

    def planned_inboxes(self, t: dict) -> list[str]:
        """Every sender address for this tenant, capped so users (admin included) stay under max_users."""
        per = int(t.get("inboxes_per_domain", self.sender.get("inboxes_per_domain", 4)))
        locals_ = self.sender["locals"][:per]
        out = [f"{l}@{d}" for d in t["sending_domains"] for l in locals_]
        out = [e for e in out if e not in t.get("skip", []) and e != t["admin_email"]]
        room = int(t.get("max_users", 20)) - 1  # the admin is a user too
        return out[:room]

    # ---------- secrets ----------
    def secret(self, name: str, required: bool = True) -> str | None:
        """Read a key from the process env, then the env file. Never print the result."""
        if os.environ.get(name):
            return os.environ[name]
        if os.path.exists(self.env_file):
            with open(self.env_file) as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("export "):
                        line = line[7:].strip()
                    if line.startswith(name + "="):
                        return line.split("=", 1)[1].strip().strip('"').strip("'")
        if required:
            util.die(f"{name} is missing. Add a line {name}=... to {self.env_file} (chmod 600).")
        return None

    # ---------- inbox store ----------
    def csv_path(self, t: dict) -> str:
        return os.path.join(self.state_dir, f"inboxes-{t['name']}.csv")

    def rows(self, t: dict) -> list[dict]:
        p = self.csv_path(t)
        if not os.path.exists(p):
            return []
        with open(p) as f:
            return [{k: r.get(k, "") for k in FIELDS} for r in csv.DictReader(f)]

    def save_rows(self, t: dict, rows: list[dict]) -> None:
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
        util.write_private(self.csv_path(t), buf.getvalue())

    def row(self, t: dict, email: str) -> dict | None:
        return next((r for r in self.rows(t) if r["email"] == email), None)

    def set_state(self, t: dict, email: str, state: str) -> None:
        rows = self.rows(t)
        for r in rows:
            if r["email"] == email:
                r["state"] = state
        self.save_rows(t, rows)

    def tenant_of(self, email: str) -> dict:
        dom = email.split("@")[1]
        for t in self.tenants:
            if dom in t["sending_domains"] or dom == t["primary_domain"]:
                return t
        util.die(f"{email}: its domain is in no tenant in config.json")
