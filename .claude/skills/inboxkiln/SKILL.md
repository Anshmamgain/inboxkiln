---
name: inboxkiln
description: Build cold email infrastructure on Google Workspace end to end and hand-hold the person through it. Size the fleet with real maths, buy domains on Spaceship, set MX/SPF/DKIM/DMARC by API, create Workspace users through domain-wide delegation (no mailbox logins), run the mail bridge on a small server, connect every inbox to Instantly, warm up and ramp. Use for "set up cold email inboxes", "buy sending domains", "how many inboxes do I need", "warm up my inboxes", "connect Workspace to Instantly", "mail bridge", or any step of that pipeline.
---

# Inboxkiln

You are running a cold email infrastructure build for the person in front of you. The repo holds the
tools (`kiln.py`) and the playbook. Your job: walk them through it phase by phase, do every step that has
an API, and make the few human steps short and exact.

Read these before Phase 1: `docs/the-maths.md`, `docs/playbook.md`. Open `docs/bridge.md` at Phase 6
and `docs/troubleshooting.md` the moment anything fails.

## Hard rules

1. **Money needs an explicit yes with the total first.** Domains (`domains buy`) and new Workspace
   seats (`run`) refuse to run until you pass the exact total or seat count. Show the person the list,
   the total and the monthly cost, wait for a clear yes in chat, then pass it. Never guess it, never
   reuse an old yes for a new list.
2. **Secrets never appear in chat.** Keys live in the env file (600). Inbox passwords live only in the
   600 CSVs in the state folder. Never print, paste, log or commit them. Never `cat` the env file,
   a CSV, `sa.json`, the bridge config or its token cache.
3. **Slow beats fast.** Users are created one every 40 to 60 minutes. A burst gets the whole tenant
   flagged. Never lower the gap to save time.
4. **Cold-only tenants.** Never add sending domains to the person's real company Workspace. The
   delegation grant covers every mailbox in a tenant, and a spam suspension can hit all of it.
5. **Warm-up score 100 is not permission to send.** Cold sending starts after 21 days, at 5 a day,
   and climbs by 2 every 3 clean days to 20.
6. **The first password that logs in through the bridge binds the inbox.** `onboard` adds the inbox
   to the bridge and to Instantly in one go. Never log in to a bridge inbox by hand before that.
7. Before any write to a shared Instantly workspace, name the person's own inboxes. Never use
   `include_all_emails`.

## Phase 0: size it (5 minutes)

Ask three things: how many leads, how many touches each (default 3), and by when. Then:

```
python3 kiln.py plan --leads 5000 --touches 3 --days 30 --weekly
```

Tell them, in plain words: inboxes, domains, tenants, one-off domain cost, monthly cost, the date of
the first cold email and the date the goal is done. Explain why: 4 inboxes per domain, 19 senders per
tenant, 21 days of warm-up, the 5 to 20 ramp. If the date is too late, the only real lever is more
inboxes sooner, never more mail per inbox. Agree the sender name (one real person) and the brand.

## Phase 1: keys and config

The person creates two keys and puts them in `~/.config/inboxkiln/.env` (chmod 600), using
`.env.example` as the template. You never see the values.
- **Spaceship:** spaceship.com > API manager > new key with domains read/write/billing and DNS records
  read/write.
- **Instantly:** Settings > Integrations > API keys > new v2 key with accounts access.

You write `config.json` from `config.example.json`: sender name and 4-5 address patterns, one tenant
per 19 senders, the admin domain, the bridge host (`mail.<admin domain>`). Run `python3 kiln.py doctor`.

## Phase 2: domains

```
python3 kiln.py names <brand> --check        # availability and live price
python3 kiln.py domains check <d1> <d2> ...  # the final list and its total
```

Pick .com names that read like the brand, no hyphens, never the main domain. You need one admin
(primary) domain per tenant plus the sending domains; the primary can send too.
Spaceship's API pays only from the account balance. Ask the person to top it up (Billing) to at least
the total, get their yes on the exact list and total, then:

```
python3 kiln.py domains buy <d1> <d2> ... --confirm-total <TOTAL>
```

## Phase 3: one Workspace tenant per 19 senders (human, about 10 minutes each)

The person signs up at workspace.google.com with the tenant's primary domain and an admin user (for
example `admin@`). When Google shows the verification TXT, you publish it:
`python3 kiln.py dns txt <primary> --value "google-site-verification=..."`. They pick a plan, add a
card, and start paid service (trials cap licences). Check the plan's user cap on their Billing page.

## Phase 4: service account and delegation (human, once)

1. console.cloud.google.com: a project **with no organisation** (an org policy often blocks key
   creation). Enable Admin SDK API, Site Verification API and Gmail API.
2. IAM > Service accounts > create one > Keys > Add key > JSON. Save it as `sa.json` (600) on the
   bridge server, or on this machine if the person prefers. Note its client ID (the long number).
3. In each tenant, the super admin opens Admin console > Security > Access and data control > API
   controls > Manage Domain Wide Delegation > Add new, and pastes the client ID and the scope line
   from `python3 kiln.py ws scopes`.

Prove it: `python3 kiln.py ws status --tenant t1` lists domains and users. `unauthorized_client`
means the grant is missing a scope or has not reached Google yet (wait 5 to 10 minutes).

## Phase 5: domains into Workspace, mail DNS

```
python3 kiln.py ws add-domains --tenant t1
python3 kiln.py ws verify --tenant t1      # verification TXT by API, then verify
python3 kiln.py dns mail --tenant t1       # MX, SPF, DMARC
```

DKIM has no Google API. For each domain the person (or you, driving their signed-in browser) opens
admin.google.com > Apps > Google Workspace > Gmail > Authenticate email, picks the domain, clicks
Generate new record (2048 bit), and copies the TXT value to a file. You publish it:
`python3 kiln.py dns dkim <domain> --value <file>`. Then they click Start authentication.
Finish with `python3 kiln.py dns check --tenant t1`: every row must read ok. Fix before going on.

## Phase 6: the mail bridge (docs/bridge.md)

Why it exists, in one breath: Instantly needs a password per inbox; Google gives none without a
human login per mailbox; the bridge trades a password for a delegation token, so nobody logs in.

1. A server: AWS EC2 t4g.small, Ubuntu 24.04 (or any VPS). Security group: 22, 80, 443, 993, 465.
2. `python3 kiln.py dns a <admin domain> --name mail --value <server IP>`
3. Copy `bridge/` and `sa.json` to the server, then `sudo HOST=mail.<admin domain> ./install.sh`.
4. Best practice: clone this repo on the server too and run Phases 7 and 8 there (`bridge.ssh` empty,
   `bridge.probe_host` 127.0.0.1). The key never leaves the box and a sleeping laptop stops nothing.

## Phase 7: users, slowly, each one connected as it lands

```
python3 kiln.py ws users --tenant t1                    # who will be made, seats, monthly cost
python3 kiln.py run --tenant t1 --confirm-seats <N>     # only after their yes on N seats
```

Run it on the server with `nohup ... &` and read its log. Per user it does: create, wait 120 s, read
Google's verdict, check Gmail, add the bridge block, DATA probe (354 = healthy), add to Instantly with
warm-up on. Exit codes: 0 done, 10 a user needs a human sign-in, 20 stop and read the log, 3 not
approved. Tenants can run in parallel; one tenant never runs two loops.

If a user comes back `WEB_LOGIN_REQUIRED`, Google wants one human web sign-in with a phone check.
`python3 kiln.py signin <email>` puts its password on the clipboard (never on screen); the person signs
in at mail.google.com (about 1 minute); then `python3 kiln.py onboard <email>`. If a tenant flags every
new user this way, stop adding users to it and open a new tenant instead.

The admin can send too: `python3 kiln.py adopt <admin>` then `onboard <admin>` (bridge-only password,
Google password untouched).

## Phase 8: warm-up, ramp, daily brake

- Days 0 to 21: warm-up only (10 a day, +1 daily, 30% replies). `python3 kiln.py instantly report`.
- Weekly: `python3 kiln.py health --probe` and one `python3 kiln.py authtest <a> <b>` per tenant
  (dkim, spf and dmarc must all read pass).
- From day 21: `python3 kiln.py instantly ramp`, read it to the person, then `--apply`. Re-run every
  3 days while `brake` stays clean.
- Every morning (cron on the server): `python3 kiln.py brake --pause`. It pauses any inbox with a
  Google 5.7.x reject or 3% bounce. Verified leads only; drop catch-all addresses.

## What to say at the end

Report: inboxes live (with `health`), domains passing (`dns check`), first cold date, the ramp dates,
and the person's ongoing jobs: keep the Workspace and Instantly bills paid (a failed card takes a
whole tenant down), verify every list, answer replies the same day.
