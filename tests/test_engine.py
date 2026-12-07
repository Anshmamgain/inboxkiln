"""Offline tests: no network, no keys. Run: python3 -m pytest -q"""
import datetime as dt
import json
import os
import stat
import sys
from decimal import Decimal

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import capacity, cli, spaceship, util  # noqa: E402
from engine.bridge import Bridge  # noqa: E402
from engine.config import Config  # noqa: E402

EXAMPLE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.example.json")


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    raw = json.load(open(EXAMPLE))
    raw["paths"] = {"state_dir": str(tmp_path), "env_file": str(tmp_path / ".env")}
    p = tmp_path / "config.json"
    p.write_text(json.dumps(raw))
    (tmp_path / ".env").write_text("SPACESHIP_API_KEY=k\nSPACESHIP_API_SECRET=s\nINSTANTLY_API_KEY=i\n")
    return Config(str(p))


# ---------- the maths ----------
def test_ramp_shape():
    assert [capacity.per_inbox_limit(d) for d in (0, 2, 3, 6, 21, 24, 99)] == [5, 5, 7, 9, 19, 20, 20]
    assert capacity.ramp_days_to_cap() == 24


def test_shape_respects_tenant_cap():
    s = capacity.shape(40)
    assert s["domains"] == 10 and s["tenants"] == 3 and s["seats"] == 43
    assert s["domain_daily_at_cap"] <= capacity.RULES["domain_daily_ceiling"]


def test_plan_sizes_for_the_ramp_not_the_cap():
    p = capacity.plan(leads=5000, touches=3, days=30, start=dt.date(2027, 1, 4))
    assert capacity._sent_within(p["inboxes"], 30, p["first_cold"], 7) >= 15000
    assert capacity._sent_within(p["inboxes"] - 1, 30, p["first_cold"], 7) < 15000
    assert p["schedule"][-1][2] == 15000
    assert p["first_cold"] == dt.date(2027, 1, 4) + dt.timedelta(days=1 + 21)


def test_weekdays_need_more_inboxes():
    a = capacity.plan(leads=5000, days=30, start=dt.date(2027, 1, 4))
    b = capacity.plan(leads=5000, days=30, start=dt.date(2027, 1, 4), send_days_per_week=5)
    assert b["inboxes"] > a["inboxes"]
    assert all(d.weekday() < 5 for d, n, _ in b["schedule"] if n)


# ---------- config and the private store ----------
def test_planned_inboxes_leave_room_for_admin(cfg):
    t = cfg.tenant()
    t["sending_domains"] = [f"d{i}.example" for i in range(6)]  # 6 x 4 = 24 wanted
    got = cfg.planned_inboxes(t)
    assert len(got) == 19 and t["admin_email"] not in got


def test_csv_is_private(cfg):
    t = cfg.tenant()
    cfg.save_rows(t, [{"email": "a@getacme.example", "password": "x", "created": "2027-01-01 10:00", "state": "live"}])
    mode = stat.S_IMODE(os.stat(cfg.csv_path(t)).st_mode)
    assert mode == 0o600
    assert cfg.row(t, "a@getacme.example")["state"] == "live"


def test_secret_reads_env_file_without_printing(cfg, capsys):
    assert cfg.secret("INSTANTLY_API_KEY") == "i"
    assert capsys.readouterr().out == ""


# ---------- purchase gates ----------
PRICE = {"domains": [{"domain": "getacme.example", "priceClass": "standard", "prices": {
    "register": [{"period": {"value": 1, "unit": "y"}, "priceInDefaultCurrency": {"finalPrice": {"amount": "9.48", "currency": "USD"}}}],
    "renew": [{"period": {"value": 1, "unit": "y"}, "priceInDefaultCurrency": {"finalPrice": {"amount": "11.18", "currency": "USD"}}}]}}]}


def fake_spaceship(calls):
    def req(method, url, json_body=None, form=None, headers=None, timeout=40):
        calls.append((method, url))
        if url.endswith("/domains/available"):
            return 200, {"domains": [{"domain": d, "result": "available", "premiumPricing": []} for d in json_body["domains"]]}, {}
        if url.endswith("/domains/pricing/query"):
            return 200, PRICE, {}
        if method == "POST" and "/domains/" in url:
            raise AssertionError("tried to buy without approval")
        return 404, {}, {}
    return req


def test_buy_refuses_without_exact_total(cfg, monkeypatch):
    calls = []
    monkeypatch.setattr(util, "request", fake_spaceship(calls))
    for total in (None, "9.47", "100"):
        with pytest.raises(SystemExit) as e:
            cli.cmd_domains(cfg, type("A", (), {"action": "buy", "domains": ["getacme.example"], "confirm_total": total, "allow_premium": False})())
        assert e.value.code == 3
    assert not any(m == "POST" and u.endswith("/domains/getacme.example") for m, u in calls)


def test_price_parsing():
    row = spaceship._price_row(PRICE["domains"][0], 1)
    assert row["register"] == Decimal("9.48") and row["renew"] == Decimal("11.18")
    assert spaceship._price_row(PRICE["domains"][0], 2)["register"] == Decimal("18.96")


def test_mail_records(cfg):
    recs = spaceship.mail_records("getacme.example", cfg)
    assert {"type": "MX", "name": "@", "exchange": "smtp.google.com", "preference": 1, "ttl": 60} in recs
    assert any(r["value"] == "v=spf1 include:_spf.google.com ~all" for r in recs if r["type"] == "TXT")
    assert any(r["name"] == "_dmarc" and r["value"].startswith("v=DMARC1; p=none") for r in recs)


def test_run_refuses_without_seat_approval(cfg, monkeypatch):
    class G:
        def users(self, t):
            return []
    class E:
        def __init__(self, c):
            self.g = G()
    monkeypatch.setattr(cli, "Engine", E)
    a = type("A", (), {"tenant": None, "confirm_seats": -1, "gap_min": None, "gap_max": None, "pending_limit": 1})()
    with pytest.raises(SystemExit) as e:
        cli.cmd_run(cfg, a)
    assert e.value.code == 3


# ---------- bridge ----------
def test_bridge_block_never_sets_permission_url(cfg):
    blk = Bridge(cfg).block("alex@getacme.example")
    assert "[alex@getacme.example]" in blk and "oauth2_flow = service_account" in blk
    assert "permission_url" not in blk


def test_parser_has_every_command():
    p = cli.build_parser()
    for c in cli.CMDS:
        assert c in p._subparsers._group_actions[0].choices
