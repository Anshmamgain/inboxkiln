"""The mail bridge: lets Instantly log in to every inbox with a plain password, with no Google sign-in.

Instantly  --IMAP 993 / SMTP 465, password-->  bridge (emailproxy on a small server)
bridge     --XOAUTH2 with a DWD token------->  imap.gmail.com / smtp.gmail.com

Google's own servers still send every email, signed with your DKIM. See docs/bridge.md.

Rules the bridge enforces, and that you must keep:
- The FIRST password that logs in to an inbox binds it. Add the inbox to Instantly straight after
  adding it to the bridge, and let nobody else log in first.
- Never set permission_url in an account block. It turns password binding off.
- Removing an inbox means removing its block from the config AND its section from the token cache,
  or the bridge will not start.
"""
from __future__ import annotations

import shlex
import smtplib
import socket
import ssl
import subprocess
import time

BLOCK = """
[{email}]
token_url = https://oauth2.googleapis.com/token
oauth2_scope = https://mail.google.com/
oauth2_flow = service_account
client_id = file
client_secret = {sa_path}
"""


class Bridge:
    def __init__(self, cfg):
        self.cfg = cfg
        b = cfg.bridge
        self.host = b.get("host", "")
        self.ssh = b.get("ssh", "")
        self.config_path = b.get("config_path", "/opt/mailbridge/emailproxy.config")
        self.cache_path = b.get("cache_path", "/opt/mailbridge/token-cache.config")
        self.service = b.get("service", "mailbridge")
        self.sa_path = b.get("sa_key_path", "/opt/mailbridge/sa.json")
        self.probe_host = b.get("probe_host") or self.host

    def block(self, email: str) -> str:
        return BLOCK.format(email=email, sa_path=self.sa_path)

    def _run(self, script: str, timeout: int = 180) -> str:
        cmd = ["bash", "-c", script] if not self.ssh else ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", self.ssh, script]
        for _ in range(3):  # one ssh call in a long run can drop silently: retry an empty answer
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout.strip()
            if out:
                return out
            time.sleep(10)
        return out

    def add(self, email: str) -> str:
        """Append the account block (with a backup and a lock), restart, report the service state."""
        cfgp, blk = shlex.quote(self.config_path), shlex.quote(self.block(email))
        script = f"""set -e
exec 9>/tmp/inboxkiln-bridge.lock; flock -w 120 9   # two runs never restart the bridge at once
if grep -qF {shlex.quote('[' + email + ']')} {cfgp}; then echo exists; exit 0; fi
cp -p {cfgp} {cfgp}.bak-$(date +%Y%m%d-%H%M%S)
printf '%s' {blk} >> {cfgp}
sudo systemctl restart {shlex.quote(self.service)}; sleep 8; systemctl is-active {shlex.quote(self.service)}"""
        return self._run(script)

    def remove(self, email: str) -> str:
        """Drop the account block and its token-cache section, then restart."""
        py = (
            "import sys\n"
            "def drop(p, name):\n"
            "    out, skip = [], False\n"
            "    for line in open(p).read().splitlines(True):\n"
            "        s = line.strip()\n"
            "        if s.startswith('[') and s.endswith(']'):\n"
            "            skip = s == '[' + name + ']'\n"
            "        if not skip:\n"
            "            out.append(line)\n"
            "    open(p, 'w').write(''.join(out))\n"
            "drop(sys.argv[1], sys.argv[3]); drop(sys.argv[2], sys.argv[3])\n"
        )
        script = f"""set -e
exec 9>/tmp/inboxkiln-bridge.lock; flock -w 120 9
cp -p {shlex.quote(self.config_path)} {shlex.quote(self.config_path)}.bak-$(date +%Y%m%d-%H%M%S)
python3 -c {shlex.quote(py)} {shlex.quote(self.config_path)} {shlex.quote(self.cache_path)} {shlex.quote(email)}
sudo systemctl restart {shlex.quote(self.service)}; sleep 8; systemctl is-active {shlex.quote(self.service)}"""
        return self._run(script)

    def probe(self, email: str, password: str, rcpt: str | None = None) -> tuple[int, str]:
        """The real health test. Log in through the bridge, send MAIL, RCPT and DATA, then close the
        socket before any body: nothing is delivered. 354 = Google will take mail from this inbox.
        421 4.3.0 = Google has flagged it, even when IMAP login, DNS and Instantly all look fine."""
        rcpt = rcpt or self.cfg.bridge.get("probe_rcpt") or email
        ctx = ssl.create_default_context()
        if self.probe_host != self.host:  # e.g. 127.0.0.1 on the bridge box itself
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        s = smtplib.SMTP_SSL(self.probe_host, 465, context=ctx, timeout=60)
        try:
            s.login(email, password)
            s.mail(email)
            s.rcpt(rcpt)
            code, msg = s.docmd("DATA")
        finally:
            try:
                s.sock.close()  # close before any body: nothing is delivered
            except OSError:
                pass
        return code, msg.decode(errors="ignore")[:80]

    def probe_retry(self, email: str, password: str, tries: int = 3) -> tuple[int, str]:
        """Retry only connection errors (a bridge restart drops sockets), never a real SMTP answer."""
        last = ""
        for _ in range(tries):
            try:
                return self.probe(email, password)
            except smtplib.SMTPResponseException as e:  # a real answer (bad login, refused RCPT): report it
                return e.smtp_code, (e.smtp_error.decode(errors="ignore") if isinstance(e.smtp_error, bytes) else str(e.smtp_error))[:80]
            except (OSError, smtplib.SMTPException, socket.timeout) as e:
                last = str(e)[:100]
                time.sleep(30)
        return 0, f"probe failed {tries} times: {last}"
