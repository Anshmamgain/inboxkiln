# The maths

Every number here comes from one fleet we built and ran: **155 inboxes on 37 sending domains, spread
across several Google Workspace tenants, all active in Instantly on 7 Dec 2026.** Domain names, people and clients are left
out. `python3 kiln.py plan` runs these rules for your goal.

## The rules

| Question | Answer | Why we believe it |
|---|---|---|
| Inboxes per domain | **4** (5 at most) | We ran 4 and 5. At 5 inboxes x 30 a day = 150 a day per domain, we stopped adding: that is our ceiling for one domain's reputation. |
| Users per tenant | **20, admin included = 19 senders** | The cheapest Workspace plan we were offered caps a tenant at 20 users. A 21st user gets created but never gets a working mailbox. Higher plans lift the cap; check your Billing page. |
| How to create users | **One every 40 to 60 minutes** | 19 users created in fast bursts: all 19 suspended for abuse within 3 weeks. 40 users created one every 40 to 60 minutes: 0 suspended. |
| Warm-up before cold | **21 days** (14 is the floor) | Our recovering inboxes went back to 100% inbox placement 8 to 10 days after a block, but new inboxes need the full window. |
| First cold day | **5 a day** | See the ramp below. |
| Ramp | **+2 a day every 3 clean days, cap 20** | 19 inboxes, 20 days old, warm-up score 100: we turned the slow ramp off and set 30 a day. Google refused 66 sends in 80 minutes ("Message rejected"). |
| Steady state | **20 a day** for a young inbox, 25 to 30 for 8+ month inboxes | Our 8 to 9 month inboxes ran 20 to 25 a day at 0 to 0.6% bounce. At 30 a day, some drew Google rejects and went back to 20. |
| Clean day | 0 Google rejects and bounce under 2% | Google's line is about 2%. `kiln.py brake` pauses an inbox at 3% or at any 5.7.x reject. |
| List quality | **Verified leads only, catch-all dropped, target under 1% bounce** | Across 23,792 campaign sends: 3.8% bounce. Two campaigns on unverified lists: 586 bounces on 8,859 sends (6.6%). Small unverified lists hit 9.9%, 15.3% and 39.4%. |
| What to expect | **1.8% of leads reply, 0.55% are interested** | 18,561 leads contacted: 329 replies, 102 interested. |

## What warm-up does and does not tell you

- In one week our fleet sent 8,383 warm-up emails. Every one landed in the inbox, 0 in spam.
- That is necessary, not sufficient. The 66 rejects above happened at a warm-up score of 100.
- The real health test is the DATA probe: log in through the bridge, send MAIL, RCPT and DATA, and close
  the socket before any body. `354` means Google will take mail from that inbox. `421 4.3.0` means it is
  flagged, even when IMAP login, DNS checks and Instantly's status all look fine. `kiln.py bridge probe`.

## The ramp, day by day

| Cold day | 0-2 | 3-5 | 6-8 | 9-11 | 12-14 | 15-17 | 18-20 | 21-23 | 24+ |
|---|---|---|---|---|---|---|---|---|---|
| Per inbox | 5 | 7 | 9 | 11 | 13 | 15 | 17 | 19 | 20 |

An inbox reaches 20 a day on cold day 24, which is about 45 days after its user was created.
Because of the ramp, size a fleet for the ramp, not the cap. The calculator does this.

## Worked example

5,000 leads, 3 touches, done within 30 days of the first cold email, sending 7 days a week:

```
$ python3 kiln.py plan --leads 5000 --touches 3 --days 30 --start 2027-01-04
Goal: 5,000 leads x 3 touches = 15,000 emails
Fleet: 37 inboxes on 10 domains in 2 Workspace tenant(s), 39 seats (admins included)
Steady state: 740 cold emails a day, about 22,200 a month
Per domain at full ramp: 80 a day (ceiling 150)
Cost: about $100 once for domains (1 year), then about $285 a month
Setup: about 1 day(s) to create users slowly, then 21 days of warm-up
First cold email: 26 Jan 2027. Full ramp after another 24 days
Last email of the goal goes out: 24 Feb 2027
Expect about 90 replies and 28 interested leads (our rates: 1.8% and 0.55% of leads)
```

At the cap alone, 15,000 in 30 days looks like 25 inboxes. With the ramp it takes 37. Send Monday to
Friday only (`--weekdays`) and it takes 60.

Prices are defaults: about $10 a .com for year one on Spaceship (we paid $9.48 to $9.68 in Dec 2026),
$7 a seat a month, $12 a month for the bridge server (AWS t4g.small on demand). Put your own in `config.json` under `prices`.

## Other numbers worth knowing

- **Speed of a clean build:** 8 newly bought domains to 40 warming inboxes in about 14 hours, with
  0 suspensions, 0 failed probes and 0 mailbox logins. The slow user loop sets that pace on purpose.
- **One bridge, 107 inboxes.** A small server is plenty. It also costs less than any per-inbox tool.
- **Billing is a single point of failure.** A blocked card took one tenant's Gmail down for every user,
  admin included ("Mail service not enabled"), until the bill was paid. Delegation tokens still issued,
  so nothing looked wrong from the outside.
- **Tenants differ.** One tenant began demanding a human web sign-in (WEB_LOGIN_REQUIRED) for every new
  user, even a single user after 2 quiet weeks. Others never did. When a tenant does this, stop growing
  it and open a new one.
