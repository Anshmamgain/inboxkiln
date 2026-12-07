# Playbook

The whole build, in order, with the traps we hit at each step. Your Claude follows
`.claude/skills/inboxkiln/SKILL.md`; this file is the same path for a human reader.

**Outcome:** N cold inboxes on Google Workspace, MX, SPF, DKIM and DMARC live on every domain, every
inbox in Instantly with warm-up on, and nobody ever signed in to a mailbox.

**What a human still does, once:** pay (domains, Workspace, Instantly), create two API keys, sign up
each Workspace tenant, create one service account key, paste one delegation grant per tenant, and
click Generate for DKIM on each domain. Everything else is a command.

---

## 0. Decide before you buy

```
python3 kiln.py plan --leads <N> --touches 3 --days <D> --weekly
```

- 4 inboxes per domain. 19 senders per tenant (the admin is the 20th user). Details: `docs/the-maths.md`.
- One real person's name on every inbox, in 4 or 5 address patterns: `alex@`, `alex.r@`, `arivera@`, `rivera@`, `hello@`.
- Domain names: `.com`, read like the brand (`getacme`, `tryacme`, `acmeteam`), no hyphens, no trademarks.
- **Keep your main domain out of cold email.** A burnt sending domain should cost you a sending domain, nothing more.

## 1. Domains (Spaceship)

```
python3 kiln.py names acme --check
python3 kiln.py domains check getacme.com tryacme.com ...
python3 kiln.py domains buy getacme.com tryacme.com ... --confirm-total 38.72
```

- Spaceship's API pays only from the account balance. Empty balance: "Payment method is not available",
  nothing charged. Top up under Billing first.
- There is no cart. Every register call is a real purchase. `domains buy` refuses to run until
  `--confirm-total` matches the live total to the cent.
- The registrant contact comes from `spaceship.registrant_contact_id`, or from a domain already in the account.
- Domains must stay on Spaceship's own nameservers for the DNS commands to work. If yours are elsewhere,
  publish the records from step 5 by hand and skip the `dns` commands.

## 2. Google Workspace: new, cold-only tenants

- One tenant per 19 senders. Sign up at workspace.google.com with the tenant's primary domain and an admin
  user. Publish the verification TXT Google shows with `kiln.py dns txt <domain> --value "..."`.
- **Never use your company's real Workspace.** The delegation grant covers every mailbox in the tenant, and
  an abuse flag can hit the whole tenant.
- Trials cap licences. Start paid service, and check the plan's maximum users on the Billing page.
- Keep the bill on a card that works. A failed payment switched Gmail off for a whole tenant of ours,
  admin included, while delegation tokens kept issuing, so nothing looked wrong from outside.

## 3. One service account, delegation in each tenant

1. console.cloud.google.com: a project **with no organisation** (the org policy
   `iam.disableServiceAccountKeyCreation` blocks keys in many orgs). Enable Admin SDK API,
   Site Verification API and Gmail API.
2. Create a service account and a JSON key. Keep it at `chmod 600`, ideally only on the bridge server.
3. In each tenant: Admin console > Security > Access and data control > API controls > Manage Domain Wide
   Delegation > Add new. Client ID = the key's `client_id`. Scopes = the line from `kiln.py ws scopes`.
4. `kiln.py ws status --tenant t1`. `unauthorized_client` means a scope is missing or the grant is not live
   yet (give it 5 to 10 minutes).

The grant lets the key act as **any** user in the tenant. That is the point, and the reason the tenant must
be cold-only and the key must stay on one machine.

## 4. Sending domains into the tenant

```
python3 kiln.py ws add-domains --tenant t1
python3 kiln.py ws verify --tenant t1
```

`verify` fetches each Site Verification token, publishes it as TXT, and asks Google to verify. With a 60 s
TTL this usually passes within 2 minutes. Re-run it for any domain that lags.

## 5. Mail DNS

```
python3 kiln.py dns mail --tenant t1
```

- Writes `MX @ smtp.google.com`, `TXT @ v=spf1 include:_spf.google.com ~all` and
  `TXT _dmarc v=DMARC1; p=none; rua=...; fo=1`.
- Spaceship's PUT adds records and never removes them. If a domain had an old SPF, delete it: two SPF records
  fail SPF. `dns check` flags it as `BAD (2)`.
- DMARC reports to an address on another domain only arrive if that domain authorises it
  (`<sending>._report._dmarc.<report domain> TXT "v=DMARC1"`), or accept no reports.

**DKIM has no Google API.** Per domain: admin.google.com > Apps > Google Workspace > Gmail > Authenticate email,
pick the domain, Generate new record (2048 bit, selector `google`), save the TXT value to a file, then
`kiln.py dns dkim <domain> --value <file>`, then click Start authentication.

Browser-agent notes for that page:
- The domain picker ignores synthetic clicks. Focus it, open with Enter, move with arrow keys, check
  `document.activeElement.dataset.value`, then press a real Return.
- After switching domain, the panel shows the previous domain's key for a few seconds. Wait for it to change.
- Generate usually needs two clicks. Going too fast across many domains drops some keys: check each.
- **Never press Generate on a domain that already signs.** It stops DKIM until you publish the new key.

Check from public DNS: `kiln.py dns check --tenant t1`. Every column must read ok.

## 6. The mail bridge

See `docs/bridge.md`. In short: a small Ubuntu server, an A record `mail.<admin domain>`, ports
80/443/993/465 open, the key at `/opt/mailbridge/sa.json`, then `sudo HOST=mail.<admin domain> ./install.sh`.

## 7. Users, one at a time, each connected as it lands

```
python3 kiln.py ws users --tenant t1
python3 kiln.py run --tenant t1 --confirm-seats 19
```

Per user, `run` does: create with a random password (saved to the 600 CSV first, never printed) >
wait 120 s > read Google's verdict > wait for Gmail > add the bridge block > DATA probe > add to Instantly
with warm-up on. Then it waits 40 to 60 minutes and does the next one.

- Run it on the server (`nohup python3 kiln.py run ... > run-t1.log 2>&1 &`). A laptop lid closed our loops for 3 hours once.
- Two tenants can run side by side. The bridge restarts take a lock, so they never collide.
- **WEB_LOGIN_REQUIRED:** Google wants one human sign-in with a phone check. `kiln.py signin <email>` puts the
  password on the clipboard; sign in at mail.google.com; accept the terms; `kiln.py onboard <email>`. About
  a minute each. If a tenant demands it for every new user, stop growing that tenant.
- **ABUSE or any other suspension:** the loop stops. Do not delete and recreate in a hurry. A recreated user
  with the same address leaves the bridge holding the old user's token for up to an hour; until it expires,
  SMTP drops after AUTH and IMAP hangs with nothing logged.
- **Admins can send too:** `kiln.py adopt admin@...` then `kiln.py onboard admin@...`. The bridge gets its own
  password; the Google password stays untouched.

## 8. Instantly

Inboxes go in as **provider_code 1 (IMAP/SMTP)** on the bridge host, 993 and 465, with the full address as
the username. Not provider 2 (Google): Instantly accepts it, then marks every bridge inbox as a connection
error within about an hour.

New inbox defaults (in `config.json`): cold limit 5, 10 minute gap, slow ramp on,
warm-up 10 a day, +1 daily, 30% reply rate. `kiln.py instantly report` shows status and warm-up placement.

**Never change an inbox's password in Instantly afterwards.** The bridge encrypts its stored token with
the first password it saw.

## 9. Warm-up, ramp, brake

- 21 days of warm-up. Then `kiln.py instantly ramp`, and `--apply` once the person agrees.
- Every 3 clean days, ramp again (+2, cap 20).
- Every morning: `kiln.py brake --pause` (cron on the server). Any Google 5.7.x reject or 3% bounce pauses the inbox.
- Weekly: `kiln.py health --probe` and `kiln.py authtest <a> <b>` per tenant.
- Verify every lead list before upload and drop catch-all addresses. Bounce is the fastest way to burn an inbox.

## Done checklist

- [ ] `ws status`: every domain verified, every user "mailbox ready", none suspended.
- [ ] `dns check`: MX, SPF (exactly one), DMARC and DKIM ok on every domain.
- [ ] `authtest`: dkim=pass spf=pass dmarc=pass for each tenant.
- [ ] Bridge, from outside: a good password works; a wrong password and an unknown address are refused.
- [ ] `health --probe`: every inbox active in Google, active in Instantly, warm-up on, probe 354.
