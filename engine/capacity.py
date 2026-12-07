"""The maths: how many domains, tenants and inboxes a send plan needs, what it costs, and when it lands.

Every default below comes from our own fleet (155 inboxes, 37 domains, 6 Workspace tenants).
docs/the-maths.md shows the evidence behind each number.
"""
from __future__ import annotations

import datetime as dt
import math

RULES = {
    # shape of the fleet
    "inboxes_per_domain": 4,      # we ran 4 and 5; 5 x 30/day = 150/day per domain was our ceiling
    "domain_daily_ceiling": 150,  # cold sends a day across all inboxes on one domain
    "users_per_tenant": 20,       # the cheapest Workspace plan we were offered caps users at 20, admin included
    # per inbox
    "ramp_start": 5,              # first cold day, after warm-up
    "ramp_step": 2,               # +2 a day ...
    "ramp_every_days": 3,         # ... every 3 clean days (0 Google rejects, bounce under 2%)
    "ramp_cap": 20,               # steady state for a young inbox
    "mature_cap": 30,             # 8+ month old inboxes ran 25-30 clean; 30 still drew rejects on some
    "warmup_days": 21,            # 14 is the floor; 21 is what we plan on
    "create_gap_minutes": 50,     # one new user every 40-60 minutes per tenant
    # list quality
    "bounce_target_pct": 1.0,
    "bounce_google_line_pct": 2.0,
    "bounce_pause_pct": 3.0,      # auto-pause an inbox at this, or at any 5.7.x reject
    # outcomes per lead, from 18,561 contacted
    "reply_pct": 1.8,
    "interested_pct": 0.55,
}

PRICES = {  # USD defaults; override in config.json "prices" with what your Billing page shows
    "domain_year": 10.0,          # .com first year on Spaceship was about $9.50 in Dec 2026
    "seat_month": 7.0,            # Google Workspace per user; check your own plan and region
    "bridge_month": 12.0,         # AWS t4g.small on demand; enough for 100+ inboxes
    "instantly_month": 0.0,       # your Instantly plan; add it if you want it in the total
}


def per_inbox_limit(day: int, r=RULES) -> int:
    """Cold sends allowed on cold day `day` (0 = first cold day), on the ramp."""
    return min(r["ramp_start"] + r["ramp_step"] * (day // r["ramp_every_days"]), r["ramp_cap"])


def ramp_days_to_cap(r=RULES) -> int:
    steps = math.ceil((r["ramp_cap"] - r["ramp_start"]) / r["ramp_step"])
    return steps * r["ramp_every_days"]


def shape(inboxes: int, r=RULES) -> dict:
    per_dom = r["inboxes_per_domain"]
    senders_per_tenant = r["users_per_tenant"] - 1
    domains = math.ceil(inboxes / per_dom)
    tenants = math.ceil(inboxes / senders_per_tenant)
    return {"inboxes": inboxes, "domains": domains, "tenants": tenants, "seats": inboxes + tenants,
            "senders_per_tenant": senders_per_tenant,
            "domain_daily_at_cap": per_dom * r["ramp_cap"]}


def plan(leads: int = 0, touches: int = 3, days: int | None = None, per_day: int | None = None,
         inboxes: int | None = None, start: dt.date | None = None, send_days_per_week: int = 7,
         r=RULES, prices=None) -> dict:
    """Size a fleet from a goal. Give one of: inboxes, per_day, or leads + days."""
    prices = {**PRICES, **(prices or {})}
    start = start or dt.date.today()
    sends = leads * touches
    setup_days = math.ceil((r["users_per_tenant"] - 1) * r["create_gap_minutes"] / 60 / 24)
    first_cold = start + dt.timedelta(days=setup_days + r["warmup_days"])
    if inboxes is None:
        if per_day is not None:
            inboxes = math.ceil(per_day / r["ramp_cap"])
        elif leads and days:
            # size for the ramp, not the cap: young inboxes start at 5 a day
            inboxes = max(1, math.ceil(sends / (days * r["ramp_cap"])))
            while _sent_within(inboxes, days, first_cold, send_days_per_week, r) < sends:
                inboxes += 1
        else:
            raise ValueError("give inboxes, per_day, or leads and days")
    s = shape(inboxes, r)

    # walk the ramp day by day until every send is out
    done, day, cold_day, sched = 0, 0, 0, []
    while sends and done < sends and day < 3650:
        date = first_cold + dt.timedelta(days=day)
        if date.weekday() >= send_days_per_week:
            cap = 0  # no sends, and the ramp does not move
        else:
            cap = inboxes * per_inbox_limit(cold_day, r)
            cold_day += 1
        done += cap
        sched.append((date, cap, min(done, sends)))
        day += 1
    finish = sched[-1][0] if sched else None

    cost_once = s["domains"] * prices["domain_year"]
    cost_month = s["seats"] * prices["seat_month"] + prices["bridge_month"] + prices["instantly_month"]
    return {
        **s,
        "leads": leads, "touches": touches, "sends": sends,
        "steady_per_day": inboxes * r["ramp_cap"],
        "steady_per_month": inboxes * r["ramp_cap"] * 30 * send_days_per_week // 7,
        "setup_days": setup_days, "warmup_days": r["warmup_days"],
        "first_cold": first_cold, "ramp_days_to_cap": ramp_days_to_cap(r), "finish": finish,
        "schedule": sched,
        "cost_domains_year": round(cost_once, 2), "cost_month": round(cost_month, 2),
        "replies": round(leads * r["reply_pct"] / 100), "interested": round(leads * r["interested_pct"] / 100),
        "prices": prices,
    }


def _sent_within(inboxes: int, days: int, first_cold: dt.date, spw: int, r=RULES) -> int:
    total, cold_day = 0, 0
    for d in range(days):
        if (first_cold + dt.timedelta(days=d)).weekday() < spw:
            total += inboxes * per_inbox_limit(cold_day, r)
            cold_day += 1
    return total


def weekly(schedule: list) -> list[tuple]:
    """Collapse the daily schedule into (week starting, sends that week, running total)."""
    out = []
    for i in range(0, len(schedule), 7):
        chunk = schedule[i : i + 7]
        out.append((chunk[0][0], sum(c[1] for c in chunk), chunk[-1][2]))
    return out


def report(p: dict) -> str:
    L = []
    if p["sends"]:
        L.append(f"Goal: {p['leads']:,} leads x {p['touches']} touches = {p['sends']:,} emails")
    L += [
        f"Fleet: {p['inboxes']} inboxes on {p['domains']} domains in {p['tenants']} Workspace tenant(s), {p['seats']} seats (admins included)",
        f"Steady state: {p['steady_per_day']:,} cold emails a day, about {p['steady_per_month']:,} a month",
        f"Per domain at full ramp: {p['domain_daily_at_cap']} a day (ceiling 150)",
        f"Cost: about ${p['cost_domains_year']:,.0f} once for domains (1 year), then about ${p['cost_month']:,.0f} a month",
        f"Setup: about {p['setup_days']} day(s) to create users slowly, then {p['warmup_days']} days of warm-up",
        f"First cold email: {p['first_cold']:%d %b %Y}. Full ramp after another {p['ramp_days_to_cap']} days",
    ]
    if p["finish"]:
        L.append(f"Last email of the goal goes out: {p['finish']:%d %b %Y}")
        L.append(f"Expect about {p['replies']} replies and {p['interested']} interested leads (our rates: 1.8% and 0.55% of leads)")
    return "\n".join(L)
