"""Inboxkiln command line. Run `python3 kiln.py -h`, or read .claude/skills/inboxkiln/SKILL.md."""
from __future__ import annotations

import argparse
import datetime as dt
import os
import random
import secrets
import shutil
import stat
import subprocess
import sys
import time
from decimal import Decimal

from . import capacity, dnscheck, util
from .config import ROOT, Config

ADMIN_NOTE = "The admin is a seat too. Inbox passwords stay in the 600 CSV and are never printed."


def now() -> str:
    return time.strftime("%Y-%m-%d %H:%M")


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# ---------------------------------------------------------------- doctor / plan / names
def cmd_doctor(cfg: Config, a):
    ok = True
    print(f"config: {cfg.path}")
    for t in cfg.tenants:
        n = len(cfg.planned_inboxes(t))
        print(f"tenant {t['name']}: primary {t['primary_domain']}, admin {t['admin_email']}, "
              f"{len(t['sending_domains'])} sending domains, {n} planned inboxes (+1 admin = {n + 1} of {t.get('max_users', 20)} users)")
    print(f"env file: {cfg.env_file}")
    if os.path.exists(cfg.env_file) and stat.S_IMODE(os.stat(cfg.env_file).st_mode) & 0o077:
        print("  WARNING: env file is readable by others. Run: chmod 600", cfg.env_file); ok = False
    for k in ("SPACESHIP_API_KEY", "SPACESHIP_API_SECRET", "INSTANTLY_API_KEY"):
        print(f"  {k}: {'set' if cfg.secret(k, required=False) else 'MISSING'}")
    g = cfg.google
    if g.get("token_command"):
        print("google: token_command set (key stays on the box)")
    else:
        p = os.path.expanduser(g.get("sa_key_file", "~/.config/inboxkiln/sa.json"))
        if os.path.exists(p):
            mode = stat.S_IMODE(os.stat(p).st_mode)
            print(f"google: service account key found{'' if not mode & 0o077 else ' (WARNING: chmod 600 it)'}")
        else:
            print(f"google: no service account key at {p} and no token_command"); ok = False
    try:
        import cryptography  # noqa: F401
        print("python: cryptography installed")
    except ImportError:
        print("python: cryptography MISSING (pip install cryptography), needed to sign Google tokens"); ok = False
    host = cfg.bridge.get("host")
    if host:
        ips = dnscheck.resolve(host, "A")
        print(f"bridge: {host} -> {', '.join(ips) or 'NOT RESOLVING'}")
    print("doctor:", "ok" if ok else "fix the lines above")


def cmd_plan(cfg, a):
    r = {**capacity.RULES}
    start = dt.date.fromisoformat(a.start) if a.start else None
    p = capacity.plan(leads=a.leads or 0, touches=a.touches, days=a.days, per_day=a.per_day, inboxes=a.inboxes,
                      start=start, send_days_per_week=5 if a.weekdays else 7, r=r, prices=cfg.prices if cfg else None)
    print(capacity.report(p))
    if a.weekly and p["schedule"]:
        print()
        print(util.table([[f"{w:%d %b}", f"{n:,}", f"{tot:,}"] for w, n, tot in capacity.weekly(p["schedule"])],
                         ["week of", "sends", "running total"]))


def cmd_names(cfg: Config, a):
    b = a.brand.lower().replace(" ", "")
    pre = ["get", "try", "join", "hey", "meet", "the", "go", "with"]
    suf = ["hq", "team", "labs", "works", "studio", "co", "app", "now"]
    names = [f"{p}{b}.com" for p in pre] + [f"{b}{s}.com" for s in suf]
    if not a.check:
        print("\n".join(names))
        print("\nRules: .com only, no hyphens, no trademarks, never your main domain. Add --check for live price and availability.")
        return
    from .spaceship import Spaceship
    sp = Spaceship(cfg)
    av = sp.availability(names)
    free = [d for d in names if av.get(d) == "available"]
    pr = sp.prices(free) if free else {}
    rows = [[d, av.get(d), pr.get(d, {}).get("class", ""), _money(pr.get(d, {}).get("register")), _money(pr.get(d, {}).get("renew"))] for d in names]
    print(util.table(rows, ["domain", "status", "class", "1st year", "renewal"]))


def _money(v):
    return "" if v is None else f"{v:.2f}"


# ---------------------------------------------------------------- domains
def cmd_domains(cfg: Config, a):
    from .spaceship import Spaceship, buy_total
    sp = Spaceship(cfg)
    domains = a.domains or cfg.all_sending_domains()
    av = sp.availability(domains)
    if a.action == "check":
        free = [d for d in domains if av.get(d) == "available"]
        pr = sp.prices(free) if free else {}
        rows = [[d, av[d], pr.get(d, {}).get("class", ""), _money(pr.get(d, {}).get("register")),
                 _money(pr.get(d, {}).get("renew")), pr.get(d, {}).get("currency", "")] for d in domains]
        print(util.table(rows, ["domain", "status", "class", "1st year", "renewal", "cur"]))
        if pr:
            print(f"\nTotal to register the {len(free)} available: {buy_total(pr):.2f} {next(iter(pr.values()))['currency']} (plus any tax)")
        return
    # ---- buy: a real purchase. Gated on an exact total the human has seen and approved.
    free = [d for d in domains if av.get(d) == "available"]
    for d in domains:
        if d not in free:
            print(f"skip {d}: {av.get(d)}")
    if not free:
        util.die("Nothing to buy.")
    pr = sp.prices(free, years=int(cfg.spaceship.get("years", 1)))
    premium = [d for d in free if pr[d]["class"] != "standard"]
    if premium and not a.allow_premium:
        util.die(f"Premium-priced, not bought without --allow-premium: {', '.join(premium)}")
    total = buy_total(pr)
    cur = next(iter(pr.values()))["currency"]
    print(util.table([[d, _money(pr[d]["register"]), _money(pr[d]["renew"])] for d in free], ["domain", "pay now", "renewal/yr"]))
    print(f"\nTOTAL NOW: {total:.2f} {cur} (plus any tax). Auto-renew: {bool(cfg.spaceship.get('auto_renew', False))}. Paid from the Spaceship balance.")
    if a.confirm_total is None or Decimal(a.confirm_total).quantize(Decimal("0.01")) != total.quantize(Decimal("0.01")):
        util.die("\nNOT BOUGHT. Show the person this list and total, get an explicit yes, then re-run with "
                 f"--confirm-total {total:.2f}", 3)
    contact = sp.contact_id()
    for d in free:
        status, detail = sp.register(d, contact)
        log(d, status, detail)
        if status == "failed" and "Payment method" in detail:
            util.die("The Spaceship balance is empty. A human tops it up under Billing, then re-run. Nothing was charged for this domain.")


# ---------------------------------------------------------------- dns
def cmd_dns(cfg: Config, a):
    if a.action == "check":
        doms = a.domains or (cfg.all_sending_domains() if a.all or not a.tenant else cfg.sending_domains(cfg.tenant(a.tenant)))
        rows, bad = [], 0
        for d in doms:
            c = dnscheck.check(d)
            bad += not c["ok"]
            rows.append([d, "ok" if c["mx_google"] else "NO", "ok" if c["spf_ok"] else f"BAD ({c['spf_count']})",
                         c["dmarc"] or "NO", "ok" if c["dkim"] else "NO", c["ns"]])
        print(util.table(rows, ["domain", "MX", "SPF", "DMARC", "DKIM", "nameservers"]))
        print(f"\n{len(doms) - bad} of {len(doms)} fully set up")
        return
    from .spaceship import Spaceship
    sp = Spaceship(cfg)
    if a.action == "mail":
        doms = a.domains or (cfg.all_sending_domains() if a.all else cfg.sending_domains(cfg.tenant(a.tenant)))
        for d in doms:
            log(d, *sp.dns_put(d, sp.mail_records(d)))
    elif a.action == "txt":
        log(a.domains[0], *sp.txt(a.domains[0], a.value, name=a.name))
    elif a.action == "a":
        log(a.domains[0], *sp.a_record(a.domains[0], a.name, a.value))
    elif a.action == "dkim":
        with open(os.path.expanduser(a.value)) as f:
            log(a.domains[0], *sp.dkim(a.domains[0], f.read().strip()))


# ---------------------------------------------------------------- workspace
def cmd_ws(cfg: Config, a):
    from .google import Google, scope_line
    if a.action == "scopes":
        print("Admin console > Security > Access and data control > API controls > Manage Domain Wide Delegation > Add new")
        print("Client ID: the service account's Unique ID (a long number, from the JSON key's client_id)")
        print("OAuth scopes (paste as one line):")
        print(scope_line())
        return
    g, t = Google(cfg), cfg.tenant(a.tenant)
    if a.action == "status":
        for d in g.domains(t):
            print("domain", d["domainName"], "primary" if d.get("isPrimary") else "", "verified" if d.get("verified") else "NOT verified")
        users = g.users(t)
        for u in users:
            st = ("SUSPENDED " + u.get("suspensionReason", "?")) if u.get("suspended") else ("mailbox ready" if u.get("isMailboxSetup") else "mailbox pending")
            print("user", u["primaryEmail"], st)
        print(f"{len(users)} of {t.get('max_users', 20)} users")
    elif a.action == "add-domains":
        have = {d["domainName"] for d in g.domains(t)}
        for d in cfg.sending_domains(t):
            if d in have:
                print(d, "already added"); continue
            s, r = g.domain_insert(t, d)
            log(d, "added" if s == 200 else f"FAILED {s} {str(r)[:200]}")
    elif a.action == "verify":
        from .spaceship import Spaceship
        sp = Spaceship(cfg)
        doms = {d["domainName"]: d for d in g.domains(t)}
        for d in cfg.sending_domains(t):
            if doms.get(d, {}).get("verified"):
                print(d, "verified"); continue
            s, tok = g.sv_token(t, d)
            if s != 200:
                log(d, "token FAILED", str(tok)[:200]); continue
            sp.txt(d, tok)
            time.sleep(5)
            for _ in range(12):  # 60 s TTL: usually verifies within a minute or two
                s, r = g.sv_verify(t, d)
                if s == 200:
                    log(d, "VERIFIED"); break
                time.sleep(15)
            else:
                log(d, "not verified yet; DNS may be slow. Re-run this step later.")
    elif a.action == "users":
        planned = cfg.planned_inboxes(t)
        existing = {u["primaryEmail"] for u in g.users(t)}
        new = [e for e in planned if e not in existing]
        price = float(cfg.prices.get("seat_month", capacity.PRICES["seat_month"]))
        print(f"planned senders: {len(planned)}, already in Google: {len(planned) - len(new)}, to create: {len(new)}")
        for e in new:
            print("  new:", e)
        print(f"New seats: {len(new)} x ${price:.2f} = about ${len(new) * price:.2f} a month. {ADMIN_NOTE}")
        print(f"To create them slowly: python3 kiln.py run --tenant {t['name']} --confirm-seats {len(new)}")


# ---------------------------------------------------------------- the slow create-and-connect loop
class Engine:
    def __init__(self, cfg: Config):
        from .bridge import Bridge
        from .google import Google
        from .instantly import Instantly
        self.cfg, self.g, self.b, self.i = cfg, Google(cfg), Bridge(cfg), Instantly(cfg)

    def create(self, t: dict, email: str) -> None:
        rows = self.cfg.rows(t)
        if any(r["email"] == email for r in rows):
            util.die(f"{email} already has a row; use onboard")
        pw = secrets.token_urlsafe(18)
        rows.append({"email": email, "password": pw, "created": now(), "state": "creating"})
        self.cfg.save_rows(t, rows)  # saved before the API call, so a crash never loses a password
        s, r, _ = self.g.user_insert(t, email, pw, self.cfg.sender["first_name"], self.cfg.sender["last_name"])
        if s == 412:
            self.cfg.set_state(t, email, "plan-cap")
            util.die(f"{email}: 412, the Workspace plan's user cap is reached. Fix the plan, then re-run.", 20)
        if s != 200:
            self.cfg.set_state(t, email, f"create-{s}")
            util.die(f"{email}: create failed {s} {str(r)[:200]}", 20)
        self.cfg.set_state(t, email, "created")
        log(email, "created (password saved to the 600 CSV, not shown)")

    def onboard(self, t: dict, email: str) -> None:
        """Directory check -> Gmail reachable -> bridge block -> DATA probe -> Instantly + warm-up."""
        r = self.cfg.row(t, email)
        if not r:
            util.die(f"{email}: no CSV row. Use create, or adopt for an existing user.")
        ok, msg = self.g.user_state(t, email)
        log(email, "directory:", msg)
        if not ok:
            self.cfg.set_state(t, email, "needs-signin" if "WEB_LOGIN_REQUIRED" in msg else msg)
            raise SystemExit(2)
        for _ in range(20):  # a new mailbox can take a few minutes to exist
            ok, msg = self.g.gmail_ok(email)
            if ok:
                break
            log(email, "gmail not ready:", msg[:100])
            self.g.forget(email)
            time.sleep(45)
        else:
            self.cfg.set_state(t, email, "gmail-not-ready")
            raise SystemExit(3)
        log(email, "gmail ok; bridge:", self.b.add(email))
        time.sleep(3)
        code, msg = self.b.probe_retry(email, r["password"])
        log(email, "probe", code, msg)
        if code != 354:
            self.cfg.set_state(t, email, f"probe-{code}")
            raise SystemExit(4)
        s, body = self.i.account(email)
        if s != 200:
            s, body = self.i.add(email, r["password"])
            if s != 200:
                self.cfg.set_state(t, email, f"instantly-{s}")
                util.die(f"{email}: Instantly add failed {s} {str(body)[:200]}", 5)
            self.i.warmup_enable([email])
        self.cfg.set_state(t, email, "live")
        log(email, "LIVE: in Instantly, warm-up on")

    def finish_pending(self, t: dict) -> list[str]:
        """Retry users waiting on a slow mailbox or a human web sign-in. Returns those still waiting."""
        waiting = []
        for r in self.cfg.rows(t):
            if r["state"] not in ("created", "needs-signin", "gmail-not-ready"):
                continue
            ok, msg = self.g.user_state(t, r["email"])
            if not ok and "WEB_LOGIN_REQUIRED" in msg:
                self.cfg.set_state(t, r["email"], "needs-signin")
                waiting.append(r["email"])
                continue
            if not ok:
                log("EVENT STOP", r["email"], msg)
                raise SystemExit(20)
            try:
                self.onboard(t, r["email"])
            except SystemExit as e:
                log("EVENT STOP onboard failed", r["email"], e.code)
                raise SystemExit(20)
        return waiting


def cmd_run(cfg: Config, a):
    """Create the tenant's users one at a time with a random 40-60 minute gap, connecting each as it lands.
    Stops on any suspension other than WEB_LOGIN_REQUIRED, any failed probe, or too many users waiting
    on a human sign-in. Run it on the bridge server under nohup: a laptop that sleeps stops it."""
    e, t = Engine(cfg), cfg.tenant(a.tenant)
    existing = {u["primaryEmail"] for u in e.g.users(t)}
    have_rows = {r["email"] for r in cfg.rows(t)}
    todo = [x for x in cfg.planned_inboxes(t) if x not in existing and x not in have_rows]
    price = float(cfg.prices.get("seat_month", capacity.PRICES["seat_month"]))
    if todo and a.confirm_seats != len(todo):
        print(f"{len(todo)} new users = {len(todo)} new seats, about ${len(todo) * price:.2f} a month.")
        util.die(f"NOT STARTED. Show the person this number, get an explicit yes, then re-run with --confirm-seats {len(todo)}", 3)
    gmin = int(a.gap_min or cfg.creation.get("gap_min_minutes", 40))
    gmax = int(a.gap_max or cfg.creation.get("gap_max_minutes", 60))
    log(f"tenant {t['name']}: {len(todo)} to create, one every {gmin}-{gmax} min")
    # the gap counts from the newest user in the CSV, so a restarted run never creates two back to back
    stamps = [r["created"] for r in cfg.rows(t) if r["created"][:2] == "20"]
    last = max([time.mktime(time.strptime(x, "%Y-%m-%d %H:%M")) for x in stamps] + [0.0])
    for email in todo:
        waiting = e.finish_pending(t)
        if len(waiting) >= a.pending_limit:
            log("EVENT needs-signin", " ".join(waiting))
            raise SystemExit(10)
        due = last + random.randint(gmin, gmax) * 60
        while time.time() < due:
            time.sleep(min(300, max(1, due - time.time())))
        e.create(t, email)
        last = time.time()
        time.sleep(120)  # Google flags fast; read the verdict before going on
        ok, msg = e.g.user_state(t, email)
        log(email, "after 120 s:", msg)
        if not ok and "WEB_LOGIN_REQUIRED" in msg:
            cfg.set_state(t, email, "needs-signin")
            continue
        if not ok:
            cfg.set_state(t, email, msg)
            log("EVENT STOP", email, msg)
            raise SystemExit(20)
        try:
            e.onboard(t, email)
        except SystemExit as x:
            log("EVENT STOP onboard failed", email, x.code)
            raise SystemExit(20)
    waiting = e.finish_pending(t)
    log("EVENT done" if not waiting else "EVENT all created; waiting for sign-in: " + " ".join(waiting))
    raise SystemExit(0 if not waiting else 10)


def cmd_onboard(cfg: Config, a):
    Engine(cfg).onboard(cfg.tenant_of(a.email), a.email)


def cmd_adopt(cfg: Config, a):
    """An existing Google user (the admin, say) gets a bridge-only password. Its Google password is untouched."""
    from .google import Google
    t = cfg.tenant_of(a.email)
    rows = cfg.rows(t)
    if any(r["email"] == a.email for r in rows):
        print(a.email, "already has a row"); return
    ok, msg = Google(cfg).user_state(t, a.email)
    if not ok:
        util.die(f"{a.email}: {msg}")
    rows.append({"email": a.email, "password": secrets.token_urlsafe(18), "created": "existing user", "state": "created"})
    cfg.save_rows(t, rows)
    print(a.email, "bridge-only password saved (not shown). Next: python3 kiln.py onboard", a.email)


def cmd_signin(cfg: Config, a):
    """WEB_LOGIN_REQUIRED: Google wants one human web sign-in with a phone check. Put the password on the
    clipboard (never on screen); the person signs in at mail.google.com, then run onboard."""
    t = cfg.tenant_of(a.email)
    r = cfg.row(t, a.email)
    if not r:
        util.die("no row")
    tool = shutil.which("pbcopy") or shutil.which("wl-copy") or shutil.which("xclip")
    if not tool:
        util.die("No clipboard tool found. Read the password from the 600 CSV yourself; it is never printed here.")
    args = [tool] + (["-selection", "clipboard"] if tool.endswith("xclip") else [])
    subprocess.run(args, input=r["password"].encode(), check=True)
    print(f"Password for {a.email} is on the clipboard. Sign in at https://mail.google.com, pass the phone check, accept the terms.")
    print(f"Then: python3 kiln.py onboard {a.email}")


# ---------------------------------------------------------------- bridge
def cmd_bridge(cfg: Config, a):
    from .bridge import Bridge
    b = Bridge(cfg)
    if a.action == "block":
        print(b.block(a.email)); return
    if a.action == "add":
        print(a.email, b.add(a.email)); return
    if a.action == "remove":
        print(a.email, b.remove(a.email)); return
    if a.action == "probe":
        targets = []
        if a.email:
            t = cfg.tenant_of(a.email)
            targets = [(a.email, cfg.row(t, a.email))]
        else:
            for t in ([cfg.tenant(a.tenant)] if a.tenant else cfg.tenants):
                targets += [(r["email"], r) for r in cfg.rows(t) if r["state"] == "live"]
        bad = 0
        for email, r in targets:
            code, msg = b.probe_retry(email, r["password"])
            bad += code != 354
            print(f"{email:45} {code} {msg}")
        print(f"\n{len(targets) - bad} of {len(targets)} pass (354 = Google takes mail; 421 = flagged)")


# ---------------------------------------------------------------- instantly
def cmd_instantly(cfg: Config, a):
    from .instantly import STATUS, WARMUP, Instantly
    i = Instantly(cfg)
    tenants = [cfg.tenant(a.tenant)] if a.tenant else cfg.tenants
    mine = {r["email"]: (t, r) for t in tenants for r in cfg.rows(t)}
    if a.action == "add":
        have = {x["email"] for x in i.accounts()}
        for email, (t, r) in mine.items():
            if email in have or r["state"] not in ("probe-354", "live"):
                continue
            s, body = i.add(email, r["password"])
            log(email, s, "" if s == 200 else str(body)[:200])
    elif a.action == "warmup":
        emails = [e for e, (t, r) in mine.items() if r["state"] == "live"]
        print("warm-up enable", *i.warmup_enable(emails))
    elif a.action == "report":
        rows = []
        for x in sorted((x for x in i.accounts() if x["email"] in mine), key=lambda x: x["email"]):
            w = x.get("warmup") or {}
            rows.append([x["email"], STATUS.get(x.get("status"), x.get("status")), WARMUP.get(x.get("warmup_status"), x.get("warmup_status")),
                         x.get("daily_limit"), f"{w.get('limit')}/+{w.get('increment')}/{w.get('reply_rate')}%"])
        print(util.table(rows, ["inbox", "status", "warm-up", "cold/day", "warm-up limit/+/reply"]))
        s, w = i.warmup_analytics(sorted(mine))
        if s == 200:
            agg = w.get("aggregate_data") or {}
            sent = sum(v.get("sent", 0) for v in agg.values())
            inbox = sum(v.get("landed_inbox", 0) for v in agg.values())
            spam = sum(v.get("landed_spam", 0) for v in agg.values())
            print(f"\nwarm-up sent {sent:,}, inbox {inbox:,}, spam {spam:,}")
    elif a.action == "ramp":
        r = capacity.RULES
        rows = []
        for email, (t, row) in sorted(mine.items()):
            if row["state"] != "live" or row["created"] == "existing user":
                continue
            age = (dt.datetime.now() - dt.datetime.strptime(row["created"], "%Y-%m-%d %H:%M")).days
            cold_day = age - r["warmup_days"]
            limit = 0 if cold_day < 0 else capacity.per_inbox_limit(cold_day)
            rows.append([email, age, "warming" if cold_day < 0 else f"cold day {cold_day}", limit])
            if a.apply and limit:
                s, _ = i.patch(email, {"daily_limit": limit})
                rows[-1].append("set" if s == 200 else f"FAILED {s}")
        print(util.table(rows, ["inbox", "age (days)", "stage", "cold/day"] + (["apply"] if a.apply else [])))
        if not a.apply:
            print("\nNothing changed. Add --apply to set these limits. Only ramp an inbox after 3 clean days (0 rejects, bounce under 2%).")


# ---------------------------------------------------------------- health, brake, auth test
def cmd_health(cfg: Config, a):
    from .bridge import Bridge
    from .google import Google
    from .instantly import STATUS, WARMUP, Instantly
    g, i, b = Google(cfg), Instantly(cfg), Bridge(cfg)
    accts = {x["email"]: x for x in i.accounts()}
    rows, bad = [], 0
    for t in ([cfg.tenant(a.tenant)] if a.tenant else cfg.tenants):
        for r in cfg.rows(t):
            ok, msg = g.user_state(t, r["email"])
            x = accts.get(r["email"])
            st = STATUS.get(x.get("status"), x.get("status")) if x else "NOT IN INSTANTLY"
            wu = WARMUP.get(x.get("warmup_status"), x.get("warmup_status")) if x else ""
            row = [r["email"], "active" if ok else msg, st, wu, (x or {}).get("daily_limit", "")]
            if a.probe:
                code, _ = b.probe_retry(r["email"], r["password"])
                row.append(code)
                ok = ok and code == 354
            bad += not (ok and st == "active" and wu == "on")
            rows.append(row)
    print(util.table(rows, ["inbox", "google", "instantly", "warm-up", "cold/day"] + (["probe"] if a.probe else [])))
    print(f"\nproblems: {bad}")


def cmd_brake(cfg: Config, a):
    """Daily auto-brake. Reads each inbox's last 24 h in Gmail: sends, bounces, Google 5.7.x rejects.
    Flags any inbox at 3% bounce or any reject; --pause pauses it in Instantly."""
    from .google import Google
    from .instantly import Instantly
    g = Google(cfg)
    i = Instantly(cfg) if a.pause else None
    stop = capacity.RULES["bounce_pause_pct"]
    rows, flagged = [], 0
    for t in ([cfg.tenant(a.tenant)] if a.tenant else cfg.tenants):
        for r in cfg.rows(t):
            if r["state"] != "live":
                continue
            e = r["email"]
            sent = len(g.gmail_search(e, "in:sent newer_than:1d"))
            bids = g.gmail_search(e, "from:(mailer-daemon OR postmaster) newer_than:1d", cap=100)
            rejects = sum(1 for m in bids if any(k in g.gmail_message(e, m, ["Subject"]).get("snippet", "")
                                                  for k in ("5.7.", "Message rejected")))
            pct = 100 * len(bids) / sent if sent else 0.0
            hit = rejects > 0 or (sent >= 10 and pct >= stop)
            flagged += hit
            act = ""
            if hit and i:
                s, _ = i.pause(e)
                act = "paused" if s == 200 else f"pause FAILED {s}"
            rows.append([e, sent, len(bids), f"{pct:.1f}%", rejects, "STOP" if hit else "ok", act])
    print(util.table(rows, ["inbox", "sent 24h", "bounces", "bounce %", "5.7.x", "verdict", "action"]))
    print(f"\n{flagged} inbox(es) over the line. Sent counts include warm-up, so real cold bounce is higher than shown.")


def cmd_authtest(cfg: Config, a):
    """Send one plain mail between two of your own inboxes and read the receiver's verdict: dkim, spf, dmarc."""
    import re
    import urllib.parse as up
    from .google import Google
    g = Google(cfg)
    tag = "auth check " + time.strftime("%H%M%S")
    raw = (f"From: {cfg.sender['first_name']} {cfg.sender['last_name']} <{a.sender}>\r\nTo: {a.to}\r\nSubject: {tag}\r\n"
           "Content-Type: text/plain; charset=utf-8\r\n\r\nInternal DNS check between two of our own inboxes.\r\n")
    s, r = g.gmail_send(a.sender, raw)
    if s != 200:
        util.die(f"send failed {s} {r}")
    for _ in range(12):
        time.sleep(10)
        ids = g.gmail_search(a.to, f'subject:"{tag}" in:anywhere', cap=5)
        if ids:
            m = g.gmail_message(a.to, ids[0], ["Authentication-Results", "DKIM-Signature"])
            hs = {h["name"]: h["value"] for h in m.get("payload", {}).get("headers", [])}
            ar = hs.get("Authentication-Results", "")
            v = {k: (re.search(k + r"=(\w+)", ar) or [None, "?"])[1] for k in ("dkim", "spf", "dmarc")}
            print(a.sender.split("@")[1], " ".join(f"{k}={v[k]}" for k in v))
            return
    util.die(f"{tag} not received in 2 minutes")


# ---------------------------------------------------------------- parser
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="kiln", description="Cold email infrastructure on Google Workspace, end to end.")
    p.add_argument("--config", help="path to config.json (default: ./config.json or $KILN_CONFIG)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="check config, keys and tools (prints no secrets)")

    s = sub.add_parser("plan", help="the maths: inboxes, domains, tenants, cost and dates for a goal")
    s.add_argument("--leads", type=int)
    s.add_argument("--touches", type=int, default=3)
    s.add_argument("--days", type=int, help="calendar days you want the campaign done in, after warm-up")
    s.add_argument("--per-day", type=int, help="cold emails a day you want at full ramp")
    s.add_argument("--inboxes", type=int, help="size from a fleet you already have")
    s.add_argument("--start", help="YYYY-MM-DD you buy the domains (default today)")
    s.add_argument("--weekdays", action="store_true", help="send Monday to Friday only")
    s.add_argument("--weekly", action="store_true", help="print the week-by-week send schedule")

    s = sub.add_parser("names", help="suggest sending domain names for a brand")
    s.add_argument("brand")
    s.add_argument("--check", action="store_true", help="live availability and price on Spaceship")

    s = sub.add_parser("domains", help="check or buy domains on Spaceship")
    s.add_argument("action", choices=["check", "buy"])
    s.add_argument("domains", nargs="*")
    s.add_argument("--confirm-total", help="the exact total the person approved; required to buy")
    s.add_argument("--allow-premium", action="store_true")

    s = sub.add_parser("dns", help="mail DNS on Spaceship, or check any domain from public DNS")
    s.add_argument("action", choices=["mail", "check", "txt", "a", "dkim"])
    s.add_argument("domains", nargs="*")
    s.add_argument("--tenant")
    s.add_argument("--all", action="store_true")
    s.add_argument("--name", default="@", help="record name for txt / a")
    s.add_argument("--value", help="TXT value, A address, or for dkim a file holding the key")

    s = sub.add_parser("ws", help="Google Workspace through domain-wide delegation")
    s.add_argument("action", choices=["scopes", "status", "add-domains", "verify", "users"])
    s.add_argument("--tenant")

    s = sub.add_parser("run", help="create users slowly and connect each one (the main loop)")
    s.add_argument("--tenant")
    s.add_argument("--confirm-seats", type=int, default=-1, help="the number of new seats the person approved")
    s.add_argument("--gap-min", type=int)
    s.add_argument("--gap-max", type=int)
    s.add_argument("--pending-limit", type=int, default=1, help="stop when this many users wait for a human sign-in")

    for name, h in (("onboard", "connect one existing user: check, bridge, probe, Instantly"),
                    ("adopt", "give an existing Google user (e.g. the admin) a bridge-only password"),
                    ("signin", "password to clipboard for a WEB_LOGIN_REQUIRED user")):
        s = sub.add_parser(name, help=h)
        s.add_argument("email")

    s = sub.add_parser("bridge", help="mail bridge blocks and the DATA probe")
    s.add_argument("action", choices=["block", "add", "remove", "probe"])
    s.add_argument("email", nargs="?")
    s.add_argument("--tenant")

    s = sub.add_parser("instantly", help="Instantly: add, warm-up, ramp, report")
    s.add_argument("action", choices=["add", "warmup", "ramp", "report"])
    s.add_argument("--tenant")
    s.add_argument("--apply", action="store_true")

    s = sub.add_parser("health", help="one table: Google suspension, Instantly status, warm-up, optional probe")
    s.add_argument("--tenant")
    s.add_argument("--probe", action="store_true")

    s = sub.add_parser("brake", help="daily bounce and reject check; --pause to pause offenders")
    s.add_argument("--tenant")
    s.add_argument("--pause", action="store_true")

    s = sub.add_parser("authtest", help="prove dkim, spf and dmarc pass between two of your inboxes")
    s.add_argument("sender")
    s.add_argument("to")
    return p


CMDS = {"doctor": cmd_doctor, "plan": cmd_plan, "names": cmd_names, "domains": cmd_domains, "dns": cmd_dns,
        "ws": cmd_ws, "run": cmd_run, "onboard": cmd_onboard, "adopt": cmd_adopt, "signin": cmd_signin,
        "bridge": cmd_bridge, "instantly": cmd_instantly, "health": cmd_health, "brake": cmd_brake, "authtest": cmd_authtest}


def main(argv=None):
    a = build_parser().parse_args(argv)
    optional = a.cmd == "plan" or (a.cmd == "names" and not a.check) or (a.cmd == "dns" and a.action == "check" and a.domains)
    path = a.config or os.environ.get("KILN_CONFIG") or os.path.join(ROOT, "config.json")
    cfg = Config(path) if (not optional or os.path.exists(path)) else None
    if a.cmd == "dns" and a.action in ("txt", "a", "dkim") and (len(a.domains) != 1 or not a.value):
        util.die("give exactly one domain and --value")
    if a.cmd == "bridge" and a.action != "probe" and not a.email:
        util.die("give an email")
    CMDS[a.cmd](cfg, a)


if __name__ == "__main__":
    main(sys.argv[1:])
