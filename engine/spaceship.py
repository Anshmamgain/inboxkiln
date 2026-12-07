"""Spaceship registrar API: availability, prices, registration and DNS records.

Docs: https://docs.spaceship.dev  Keys: SPACESHIP_API_KEY, SPACESHIP_API_SECRET (API manager, with
domains:read, domains:write, domains:billing, dnsrecords:read, dnsrecords:write).

Facts we learned the hard way:
- Registration by API pays ONLY from the Spaceship account balance, never the card. An empty balance
  answers "Payment method is not available" and charges nothing. A human tops up under Billing first.
- There is no cart. Every POST /domains/{domain} is a real purchase.
- PUT /dns/records with force=true ADDS or updates. It never removes. Check for duplicate SPF records.
"""
from __future__ import annotations

import time
from decimal import Decimal

from . import util

BASE = "https://spaceship.dev/api/v1"


class Spaceship:
    def __init__(self, cfg):
        self.cfg = cfg
        self.ttl = int(cfg.dns.get("ttl", 60))
        self.h = {
            "X-Api-Key": cfg.secret("SPACESHIP_API_KEY"),
            "X-Api-Secret": cfg.secret("SPACESHIP_API_SECRET"),
        }

    def call(self, method, path, body=None):
        return util.request(method, BASE + path, json_body=body, headers=self.h, timeout=40)

    # ---------- buying ----------
    def availability(self, domains: list[str]) -> dict[str, str]:
        out = {}
        for i in range(0, len(domains), 20):  # the API takes at most 20 per call
            s, r, _ = self.call("POST", "/domains/available", {"domains": domains[i : i + 20]})
            if s != 200:
                util.die(f"availability check failed: {s} {r}")
            out.update({d["domain"]: d["result"] for d in r["domains"]})
        return out

    def prices(self, domains: list[str], years: int = 1) -> dict[str, dict]:
        """{domain: {class, register, renew, currency}} for `years` of registration."""
        out = {}
        for i in range(0, len(domains), 20):
            s, r, _ = self.call("POST", "/domains/pricing/query", {"domains": domains[i : i + 20]})
            if s != 200:
                util.die(f"price check failed: {s} {r}")
            for d in r.get("domains", []):
                out[d["domain"]] = _price_row(d, years)
        return out

    def contact_id(self) -> str:
        """Registrant contact: config value, else the registrant of a domain already in the account."""
        cid = self.cfg.spaceship.get("registrant_contact_id")
        if cid:
            return cid
        s, r, _ = self.call("GET", "/domains?take=1&skip=0")
        items = r.get("items", []) if s == 200 else []
        if items:
            s, info, _ = self.call("GET", f"/domains/{items[0]['name']}")
            reg = (info.get("contacts") or {}).get("registrant") if s == 200 else None
            if reg:
                return reg
        util.die("No registrant contact. Save one in Spaceship (or PUT /v1/contacts) and set "
                 "spaceship.registrant_contact_id in config.json.")

    def register(self, domain: str, contact: str) -> tuple[str, str]:
        sp = self.cfg.spaceship
        body = {
            "autoRenew": bool(sp.get("auto_renew", False)),
            "years": int(sp.get("years", 1)),
            "privacyProtection": {"level": sp.get("privacy", "high"), "userConsent": True},
            "contacts": {"registrant": contact, "admin": contact, "tech": contact, "billing": contact},
        }
        s, r, h = self.call("POST", f"/domains/{domain}", body)
        if s != 202:
            return "failed", f"{s} {r}"
        op = h.get("spaceship-async-operationid", "")
        for _ in range(30):
            time.sleep(4)
            s, r, _ = self.call("GET", f"/async-operations/{op}")
            if s == 200 and r.get("status") in ("success", "failed"):
                return r["status"], str(r.get("details") or "")[:200]
        return "pending", f"operation {op} still pending; check it later"

    # ---------- DNS ----------
    def dns_get(self, domain: str) -> list[dict]:
        s, r, _ = self.call("GET", f"/dns/records/{domain}?take=100&skip=0")
        if s != 200:
            util.die(f"{domain}: DNS read failed {s} {r}")
        return r.get("items", [])

    def dns_put(self, domain: str, items: list[dict]):
        s, r, _ = self.call("PUT", f"/dns/records/{domain}", {"force": True, "items": items})
        return s, r

    def dns_delete(self, domain: str, items: list[dict]):
        s, r, _ = self.call("DELETE", f"/dns/records/{domain}", items)
        return s, r

    def mail_records(self, domain: str) -> list[dict]:
        return mail_records(domain, self.cfg, self.ttl)

    def txt(self, domain: str, value: str, name: str = "@"):
        return self.dns_put(domain, [{"type": "TXT", "name": name, "value": value, "ttl": self.ttl}])

    def a_record(self, domain: str, name: str, ip: str):
        return self.dns_put(domain, [{"type": "A", "name": name, "address": ip, "ttl": self.ttl}])

    def dkim(self, domain: str, value: str):
        """Keep exactly one google._domainkey TXT: drop old values, then add this one."""
        old = [{"type": "TXT", "name": i["name"], "value": i["value"]} for i in self.dns_get(domain)
               if i.get("type") == "TXT" and i.get("name") == "google._domainkey" and i.get("value") != value]
        if old:
            self.dns_delete(domain, old)
        return self.txt(domain, value, name="google._domainkey")


def mail_records(domain: str, cfg, ttl: int = 60) -> list[dict]:
    rua = cfg.dns.get("dmarc_rua")
    policy = cfg.dns.get("dmarc_policy", "none")
    dmarc = f"v=DMARC1; p={policy}" + (f"; rua=mailto:{rua}" if rua else "") + "; fo=1"
    return [
        {"type": "MX", "name": "@", "exchange": "smtp.google.com", "preference": 1, "ttl": ttl},
        {"type": "TXT", "name": "@", "value": "v=spf1 include:_spf.google.com ~all", "ttl": ttl},
        {"type": "TXT", "name": "_dmarc", "value": dmarc, "ttl": ttl},
    ]


def _price_row(d: dict, years: int) -> dict:
    def pick(kind):
        rows = (d.get("prices") or {}).get(kind) or []
        exact = [p for p in rows if p["period"]["unit"] == "y" and p["period"]["value"] == years]
        one = [p for p in rows if p["period"]["unit"] == "y" and p["period"]["value"] == 1]
        if exact:
            p, mult = exact[0], 1
        elif one:
            p, mult = one[0], years
        else:
            return None, None
        fp = p["priceInDefaultCurrency"]["finalPrice"]
        return Decimal(fp["amount"]) * mult, fp["currency"]

    reg, cur = pick("register")
    ren, _ = pick("renew")
    return {"class": d.get("priceClass", "?"), "register": reg, "renew": ren, "currency": cur}


def buy_total(prices: dict[str, dict]) -> Decimal:
    return sum((p["register"] for p in prices.values() if p["register"] is not None), Decimal("0"))
