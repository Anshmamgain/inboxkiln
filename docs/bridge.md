# The mail bridge

## What it is

A small server that sits between Instantly and Gmail:

```
Instantly --IMAP 993 / SMTP 465, plain password--> bridge --XOAUTH2, delegation token--> imap.gmail.com / smtp.gmail.com
```

It runs [email-oauth2-proxy](https://github.com/simonrob/email-oauth2-proxy) (`emailproxy`, Apache 2.0) with
its `service_account` flow. For each login, it mints a Google token for that mailbox from your service
account, through domain-wide delegation, and passes the session through.

## Why you want it

To send through Instantly, every inbox needs one of three things:
1. **Google OAuth per inbox:** a human signs in to each mailbox and clicks Allow. 100 inboxes, 100 sign-ins.
2. **An app password per inbox:** needs 2-step verification enrolled per user, by hand.
3. **Plain IMAP passwords:** Google turned these off in March 2025.

The bridge removes all three. One delegation grant per tenant, and every inbox connects with a password the
engine generates. Google's own servers still send every email, signed with your DKIM, so deliverability is
the same as a normal Google connection. One small server carried 107 of our inboxes.

## Set it up on AWS (about 15 minutes)

1. **Launch:** EC2 > Launch instance > Ubuntu Server 24.04, arm64, `t4g.small` (2 GB). 10 GB disk is enough.
   Any VPS with Ubuntu 24.04 works the same.
2. **Elastic IP:** allocate one and attach it, so the address survives a stop and start.
3. **Security group, inbound:** 22 (your IP only), 80 and 443 (certificate), 993 and 465 (Instantly).
   If `ufw` is active on the box, `install.sh` opens the same ports there. Both firewalls must allow them.
4. **DNS:** `python3 kiln.py dns a <admin domain> --name mail --value <elastic IP>`
5. **Key:** `scp sa.json ubuntu@mail.<admin domain>:/tmp/ && ssh ubuntu@mail.<admin domain> 'sudo mkdir -p /opt/mailbridge && sudo mv /tmp/sa.json /opt/mailbridge/ && sudo chmod 600 /opt/mailbridge/sa.json'`
6. **Install:** copy the `bridge/` folder up, then `sudo HOST=mail.<admin domain> ./install.sh`.
   It installs emailproxy in a venv, gets a Let's Encrypt certificate through Caddy, syncs it daily,
   and starts the `mailbridge` systemd service.
7. **Run the engine there too (recommended):** clone this repo on the server, put `config.json`, the env
   file and the CSVs in place, set `bridge.ssh` to `""` and `bridge.probe_host` to `127.0.0.1`. The key
   never leaves the box, and long user loops survive your laptop sleeping.
   To drive it from a laptop instead, set `bridge.ssh` and `google.token_command`
   (`bridge/sa_token.py` prints tokens on the box over ssh).

## Rules that keep it safe

- **The first password binds the inbox.** Once an inbox has logged in with a password, the bridge refuses
  every other password. Until that first login, any password would bind it. `kiln.py onboard` adds the block
  and connects Instantly in one go, so there is no gap.
- **Never set `permission_url`** in an account block. It turns binding off: a wrong password resets the
  token and any password works.
- **Never change the password in Instantly afterwards.** The cached token is encrypted with it.
- **Remove an inbox properly:** `kiln.py bridge remove <email>` drops the block and its token-cache section.
  A block removed from only one of the two files stops the bridge from starting.
- **Lock it down:** the key is `chmod 600`, owned by the service user, and on this box only. The config and
  token cache are `600`. Instantly connects from changing AWS addresses, so 993/465 stay open to the world;
  password binding is what protects them.

## Check it

```
python3 kiln.py bridge probe --tenant t1      # 354 per inbox = Google will take mail
journalctl -u mailbridge -n 50               # service log
```

From outside, test three logins on 993: the right password works, a wrong password is refused, an address
that is not configured is refused.

If the bridge is down, sending and warm-up pause. Nothing lands in spam. Instantly shows connection errors
until it is back.
