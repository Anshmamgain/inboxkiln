# config.json

Copy `config.example.json` to `config.json`. It is git-ignored. It holds no secrets: keys live in the env
file, passwords in the 600 CSVs under `paths.state_dir`.

| Key | Meaning |
|---|---|
| `sender.first_name`, `last_name` | The one real person every inbox sends as. |
| `sender.locals` | Address patterns, in order of preference. The first `inboxes_per_domain` are used. |
| `sender.inboxes_per_domain` | Default 4. A tenant can override it. |
| `tenants[].name` | Short label used in commands (`--tenant t1`) and in the CSV file name. |
| `tenants[].primary_domain` | The domain the Workspace was signed up with. |
| `tenants[].admin_email` | The super admin. Delegated Directory and Site Verification calls act as this user. |
| `tenants[].sending_domains` | Domains whose inboxes this tenant holds. The primary may be one of them. |
| `tenants[].max_users` | The plan's user cap, admin included. Default 20. |
| `tenants[].skip` | Full addresses never to create. |
| `dns.ttl` | 60 during setup, so changes apply in a minute. |
| `dns.dmarc_policy` | `none` to start. Move to `quarantine` once reports look clean. |
| `dns.dmarc_rua` | Where DMARC reports go. See the cross-domain note in the playbook. |
| `spaceship.registrant_contact_id` | Contact used for new domains. Empty = copy it from a domain already in the account. |
| `spaceship.years`, `auto_renew`, `privacy` | Registration terms. Auto-renew is off by default. |
| `google.sa_key_file` | Service account JSON on this machine. |
| `google.token_command` | Instead of a local key: a command that prints a token, with `{subject}` and `{scopes}`. |
| `bridge.host` | The bridge's public name, e.g. `mail.<admin domain>`. Instantly connects here. |
| `bridge.ssh` | `user@host` to manage the bridge remotely. Empty = the engine runs on the bridge itself. |
| `bridge.config_path`, `cache_path`, `service`, `sa_key_path` | Where `install.sh` put things. |
| `bridge.probe_host` | Where the DATA probe connects. `127.0.0.1` when running on the bridge. |
| `bridge.probe_rcpt` | RCPT address for the probe. Nothing is ever delivered to it. |
| `instantly.*` | Settings for new inboxes: cold limit, gap, slow ramp, warm-up limit, increment, reply rate. |
| `creation.gap_min_minutes`, `gap_max_minutes` | Wait between new users. 40 to 60. Do not go lower. |
| `prices.*` | Your real prices, for `plan`. USD. |
| `paths.state_dir`, `env_file` | Where the CSVs and the keys live. Both `chmod 600`. |

The env file (`~/.config/inboxkiln/.env`, `chmod 600`):

```
SPACESHIP_API_KEY=...
SPACESHIP_API_SECRET=...
INSTANTLY_API_KEY=...
```
