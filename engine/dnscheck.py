"""Read-only DNS checks from public DNS (Google DNS-over-HTTPS), so results match what receivers see."""
from __future__ import annotations

import re
import urllib.parse

from . import util

TYPES = {"A": 1, "MX": 15, "TXT": 16, "NS": 2}


def resolve(name: str, rtype: str) -> list[str]:
    s, r, _ = util.request("GET", "https://dns.google/resolve?" + urllib.parse.urlencode({"name": name, "type": rtype}), timeout=20)
    if s != 200 or not isinstance(r, dict):
        return []
    want = TYPES[rtype]
    out = []
    for a in r.get("Answer", []):
        if a.get("type") == want:
            d = a.get("data", "")
            if rtype == "TXT" and d.startswith('"'):  # long TXT comes back as several quoted strings: join them
                d = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', d))
            out.append(d.strip())
    return out


def check(domain: str, bridge_host: str | None = None) -> dict:
    mx = resolve(domain, "MX")
    txt = resolve(domain, "TXT")
    spf = [t for t in txt if t.lower().startswith("v=spf1")]
    dmarc = [t for t in resolve("_dmarc." + domain, "TXT") if t.lower().startswith("v=dmarc1")]
    dkim = [t for t in resolve("google._domainkey." + domain, "TXT") if "p=" in t and ("DKIM1" in t or "k=rsa" in t)]
    ns = resolve(domain, "NS")
    res = {
        "domain": domain,
        "mx_google": bool(mx) and all("google.com" in m.lower() for m in mx),
        "spf_ok": len(spf) == 1 and "_spf.google.com" in spf[0],
        "spf_count": len(spf),
        "dmarc": (dmarc[0].split(";")[1].strip() if dmarc and ";" in dmarc[0] else ("yes" if dmarc else "")),
        "dkim": bool(dkim),
        "ns": ",".join(sorted({n.rstrip(".").split(".", 1)[-1] for n in ns})),
    }
    res["ok"] = res["mx_google"] and res["spf_ok"] and bool(dmarc) and res["dkim"]
    return res
