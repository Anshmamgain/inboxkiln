<p align="center">
  <a href="#quickstart"><picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/hero-dark.svg">
    <img alt="Inboxkiln. Cold domains in. Warm inboxes out. Your Claude buys the domains, builds Google Workspace inboxes by API and warms them in Instantly. Nobody logs in to a mailbox. 40 inboxes in 14 hours, 0 mailbox logins, 155 inboxes live." src=".github/assets/hero-light.svg" width="100%">
  </picture></a>
</p>

<p align="center">
  <a href="#quickstart"><b>Quickstart</b></a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="docs/the-maths.md">The maths</a> ·
  <a href="docs/playbook.md">Playbook</a> ·
  <a href="#faq">FAQ</a>
</p>

<p align="center">
  <a href="https://github.com/Anshmamgain/inboxkiln/actions/workflows/tests.yml"><img alt="Tests" src="https://img.shields.io/github/actions/workflow/status/Anshmamgain/inboxkiln/tests.yml?style=flat-square&label=tests"></a>
  <img alt="MIT licence" src="https://img.shields.io/badge/licence-MIT-FF5A1F?style=flat-square">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-16110D?style=flat-square&logo=python&logoColor=white">
  <img alt="Runs in Claude Code" src="https://img.shields.io/badge/runs%20in-Claude%20Code-D97757?style=flat-square">
  <img alt="Tested on 155 live inboxes" src="https://img.shields.io/badge/tested%20on-155%20live%20inboxes-FFB347?style=flat-square">
</p>

## You know this fortnight

You buy ten domains. You make forty Google Workspace users by hand. Then you log in to every single
inbox: the phone check, the terms, the Allow button, 2-step, an app password, paste it into Instantly.
Fifty logins. Two weeks. And when it is finally done, Google suspends half the users because you made
them too fast.

**Not anymore.** Tell your Claude how many leads you have. Inboxkiln sizes the fleet, buys the domains,
writes every DNS record, creates the users by API and connects each inbox to Instantly with warm-up on.
You never open a mailbox.

| The usual way | With Inboxkiln |
|---|---|
| About 2 weeks of setup | 40 inboxes live in 14 hours |
| A login, phone check and app password per inbox | **0 mailbox logins** |
| Users made in a burst, then suspended for abuse | One user every 40 to 60 minutes: 0 of 40 suspended |
| Warm-up says 100, then Google rejects your cold sends | A real send test per inbox, and a 5 to 20 a day ramp |
| Guessing how many inboxes you need | `kiln.py plan` gives inboxes, cost and the date your last email goes out |

## Watch it run

<p align="center">
  <img alt="An example run: Claude sizes the fleet, buys the domains after your yes, sets DNS and Workspace, creates users slowly, and every inbox goes live in Instantly with zero mailbox logins." src=".github/assets/demo.svg" width="100%">
</p>

<sub>An example run with placeholder domains. Every step is a real command in this repo.</sub>

## Quickstart

```bash
git clone https://github.com/Anshmamgain/inboxkiln && cd inboxkiln
claude
```

Then say:

```
Set up cold email inboxes for <your brand>. I have 5,000 leads for January.
```

Claude follows [`.claude/skills/inboxkiln/SKILL.md`](.claude/skills/inboxkiln/SKILL.md) phase by phase. It does
every step that has an API, and it stops for your yes before it spends money. What only you do, once:

1. Pay: domains, Google Workspace, Instantly.
2. Make two API keys (Spaceship and Instantly) and put them in a private env file.
3. Sign up each Workspace and paste one domain-wide delegation grant.
4. Click "Generate" for DKIM on each domain (Google has no API for it).

No Claude? `pip install -r requirements.txt`, then `python3 kiln.py -h` and the [playbook](docs/playbook.md).

## How it works

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/how-dark.svg">
    <img alt="Buy domains by the Spaceship API. Set MX, SPF, DKIM and DMARC. Create Workspace users by delegation. Run the bridge. Connect Instantly. Ramp. The bridge takes Instantly's password and hands Gmail a delegation token, and Google's own servers send every email." src=".github/assets/how-light.svg" width="100%">
  </picture>
</p>

**Why a bridge?** Instantly needs a password per inbox. Google gives none without a human login per
mailbox, and plain IMAP passwords are gone. The bridge is one small server running
[email-oauth2-proxy](https://github.com/simonrob/email-oauth2-proxy): Instantly logs in with a password,
the bridge swaps it for a token minted through domain-wide delegation, and Gmail sends the mail with your
DKIM. One server carried 107 of our inboxes. Setup takes about 15 minutes: [docs/bridge.md](docs/bridge.md).

## What you get

- **The number before you spend.** `plan` sizes the fleet for the warm-up ramp, not the cap, and prints the cost and the date of your first and last email.
- **Domains from the terminal.** Live price and availability. Nothing is bought until you approve the exact total.
- **No mailbox logins.** Users are created by API through domain-wide delegation and connected through the bridge.
- **No speed flags.** One new user every 40 to 60 minutes. The loop stops at the first suspension and tells you why.
- **Health you can trust.** A real SMTP send test per inbox (`354` means Google takes mail, `421` means flagged), even when the dashboard says 100.
- **A brake that saves inboxes.** Every morning it pauses any inbox with a Google reject or a bounce rate over 3%.
- **Lives in Claude Code.** A skill that walks anyone through the whole build, plus a CLI for every step.

## Proof

This is the toolkit behind our own outbound. Numbers from the live fleet on 7 Dec 2026:

| | |
|---|---|
| **155** | inboxes active in Instantly |
| **37** | sending domains |
| **107** | inboxes running through one small bridge server |
| **8,383** | warm-up emails in one week, every one in the inbox, 0 in spam |
| **40 in 14 hours** | from 8 new domains: 0 logins, 0 suspensions, 0 failed send tests |
| **66 rejects in 80 minutes** | what Google did when we skipped the ramp once. Now the ramp is built in |

The rules we learned, with the evidence for each: [docs/the-maths.md](docs/the-maths.md).

| Rule | Number |
|---|---|
| Inboxes per domain | 4 (5 at most) |
| Senders per Workspace tenant | 19 (the 20th user is the admin) |
| Warm-up before cold email | 21 days |
| First cold day | 5 a day, then +2 every 3 clean days, up to 20 |
| Gap between new users | 40 to 60 minutes |
| Bounce line | 2% (the brake fires at 3%) |
| Ceiling per domain | 150 cold emails a day |

## Every step is a command

| Step | Command |
|---|---|
| Size it | `python3 kiln.py plan --leads 5000 --touches 3 --days 30 --weekly` |
| Find names | `python3 kiln.py names <brand> --check` |
| Buy | `python3 kiln.py domains buy <domains> --confirm-total <total>` |
| Workspace | `python3 kiln.py ws add-domains`, `ws verify`, `ws scopes` |
| DNS | `python3 kiln.py dns mail`, `dns dkim`, `dns check` |
| Users | `python3 kiln.py run --tenant t1 --confirm-seats 19` |
| Bridge | `sudo HOST=mail.<your domain> bridge/install.sh`, `python3 kiln.py bridge probe` |
| Instantly | `python3 kiln.py instantly report`, `instantly ramp --apply` |
| Health | `python3 kiln.py health --probe`, `brake --pause`, `authtest <a> <b>` |

## FAQ

**Is Inboxkiln a warm-up tool?**
No. Instantly does the warm-up. Inboxkiln builds the inboxes, connects them, and tells you when each one is
ready for cold email and how much it can send.

**Why not buy pre-made inboxes from a reseller?**
You can. With Inboxkiln you own the Workspace tenants, the domains and the DKIM keys outright, nobody
else's sending shares your tenant, and you can move or cancel at any time.

**Does it work with Smartlead or another sending tool?**
The bridge speaks standard IMAP and SMTP, so any tool that takes IMAP/SMTP accounts can use it. The
connect step is written for Instantly's API.

**Is the bridge safe?**
Each inbox binds to the first password that logs in, and every other password is refused. The service
account key stays on the bridge server with `chmod 600`. Details in [docs/bridge.md](docs/bridge.md).

**Is this within Google's rules?**
It uses Google's own admin APIs and domain-wide delegation, the feature Google built for admins, and Gmail
sends every email. You are still responsible for what you send: verified lists, an honest sender and a
working opt-out, under the law where your leads live.

**What does it cost?**
`plan` prints it for your goal. As a guide: about $10 a domain a year, your Workspace plan per seat, about
$12 a month for the bridge server (an AWS t4g.small), plus your Instantly plan.

**Do I need Claude?**
No. Every step is a command, and the [playbook](docs/playbook.md) is the same path for a human.

## Docs

[Playbook](docs/playbook.md) · [The maths](docs/the-maths.md) · [The bridge](docs/bridge.md) · [Troubleshooting](docs/troubleshooting.md) · [Config](docs/config.md)

Tests: `python3 -m pytest -q` (offline, no keys needed).

---

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset=".github/assets/logo-dark.svg"><img alt="Inboxkiln" src=".github/assets/logo-light.svg" width="180"></picture><br>
  Built by <a href="https://anshmamgain.com"><b>Ansh Mamgain</b></a>. MIT licence.
</p>
