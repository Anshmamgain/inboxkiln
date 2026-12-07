# Troubleshooting

Find the symptom, read the cause, do the fix. Every row is something we hit.

| Symptom | Cause | Fix |
|---|---|---|
| Spaceship: `Payment method is not available` | The API pays only from the account balance, and it is empty | Top up under Billing, re-run `domains buy`. Nothing was charged. |
| Spaceship or Instantly: HTTP 403 with Cloudflare error 1010 | Python's default User-Agent is blocked | Use the engine's HTTP helper; it sends a browser-like User-Agent. |
| `dns check`: SPF `BAD (2)` | Spaceship's PUT adds, never removes; an old SPF survived | Delete the old SPF record. Exactly one `v=spf1` per domain. |
| Token error `unauthorized_client` | The delegation grant lacks a scope, or is not live yet | Paste the full `ws scopes` line in the grant. Wait 5 to 10 minutes. |
| Directory API 412 `Domain user limit reached` | Trial licence cap or plan user cap | Start paid service, or move to a plan with a higher cap, or open a new tenant. |
| User suspended `WEB_LOGIN_REQUIRED` | Google wants a human web sign-in with a phone check | `kiln.py signin <email>`, sign in at mail.google.com, then `kiln.py onboard <email>`. |
| User suspended `ABUSE`, `users.update suspended:false` returns 412 `adminCannotUnsuspend` | Users created too fast; no API can lift an abuse suspension | A human signs in per user with Google's checks, or delete them. Create users slower next time. |
| Instantly shows the inbox active with 100% DNS vitals, but warm-up "sent" stays 0 and Gmail answers `421 4.3.0` | Google has flagged the account; IMAP and DNS still pass | Trust the DATA probe, not the dashboard. Rest the inbox or replace it. |
| Right after delete and recreate: SMTP drops after AUTH, IMAP hangs, nothing logged | The bridge holds the old user's cached token for up to 1 hour | Wait for `access_token_expiry` in the token cache to pass. A restart does not help. |
| Bridge will not start: `No section` | An inbox was removed from the config but not from the token cache | `kiln.py bridge remove <email>` removes both. |
| Instantly marks bridge inboxes "connection error" within an hour | They were added as provider_code 2 (Google) | Re-add as provider_code 1 (IMAP/SMTP). The engine does this. |
| Instantly API `400` on a call with no body | Instantly rejects an empty body sent with a JSON content type | Send no content type without a body. The engine does this. |
| Gmail API "Mail service not enabled" for every user, admin included | The tenant's Workspace bill failed | Pay the bill in admin.google.com > Billing. Gmail returns within minutes. |
| Google "Message rejected" bounces at a warm-up score of 100 | Cold volume jumped faster than the inbox's age allows | Back to 5 a day, slow ramp on, +2 every 3 clean days. `kiln.py brake --pause` catches this daily. |
| Instantly warm-up status `-1` (banned) | Instantly removed the inbox from its warm-up pool | Contact Instantly support, or replace the address. |
| DKIM Generate shows the wrong domain's key | The console panel lags after switching domains | Wait for the key to change before you click anything. |
| Long user loop stopped for hours | It ran on a laptop that went to sleep | Run `kiln.py run` on the bridge server under `nohup`. |
| `ssh ... pkill -f <pattern>` kills your own ssh session | The pattern is in the remote shell's own command line | Kill by PID. |
| Bounce rate over 2% on a campaign | Unverified list, or catch-all domains | Verify before upload, drop catch-all addresses, pause inboxes at 3%. |
