#!/usr/bin/env bash
# One-shot install of the mail bridge on a fresh Ubuntu 24.04 server (AWS EC2 t4g.small or any VPS).
#
#   1. Point an A record for your bridge host (e.g. mail.yourdomain.com) at this server.
#   2. Open ports 80, 443, 993 and 465 in the cloud firewall (the EC2 security group).
#   3. Copy your service account key to /opt/mailbridge/sa.json (chmod 600), then run:
#        sudo HOST=mail.yourdomain.com ./install.sh
#
# What it does: Python venv with emailproxy, Caddy for a free TLS certificate, a daily cert sync,
# the systemd unit, and ufw rules if ufw is active. Safe to re-run.
set -euo pipefail
: "${HOST:?set HOST=mail.yourdomain.com (an A record that already points at this server)}"
DIR=/opt/mailbridge
RUNAS=${SUDO_USER:-ubuntu}
HERE=$(cd "$(dirname "$0")" && pwd)

apt-get update -y
apt-get install -y python3-venv caddy

mkdir -p "$DIR/tls"
chown -R "$RUNAS:$RUNAS" "$DIR"
sudo -u "$RUNAS" python3 -m venv "$DIR/venv"
sudo -u "$RUNAS" "$DIR/venv/bin/pip" install --quiet --upgrade pip
sudo -u "$RUNAS" "$DIR/venv/bin/pip" install --quiet emailproxy google-auth requests cryptography
install -o "$RUNAS" -g "$RUNAS" -m 700 "$HERE/sa_token.py" "$DIR/sa_token.py"

# TLS: Caddy fetches and renews a Let's Encrypt certificate for $HOST; we copy it for the bridge.
if ! grep -q "^$HOST " /etc/caddy/Caddyfile 2>/dev/null; then
  printf '\n%s {\n  respond "ok" 200\n}\n' "$HOST" >> /etc/caddy/Caddyfile
fi
systemctl reload caddy || systemctl restart caddy
sed "s/^HOST=.*/HOST=$HOST/; s/^RUNAS=.*/RUNAS=$RUNAS/" "$HERE/mailbridge-cert" > /usr/local/bin/mailbridge-cert
chmod 755 /usr/local/bin/mailbridge-cert
echo "17 4 * * * root /usr/local/bin/mailbridge-cert" > /etc/cron.d/mailbridge-cert
for i in $(seq 1 30); do /usr/local/bin/mailbridge-cert && [ -s "$DIR/tls/cert.crt" ] && break; sleep 5; done
[ -s "$DIR/tls/cert.crt" ] || { echo "No certificate yet. Check that $HOST points here and port 80 is open, then re-run."; exit 1; }

# Config: start from the example once; Inboxkiln appends one block per inbox after that.
if [ ! -f "$DIR/emailproxy.config" ]; then
  install -o "$RUNAS" -g "$RUNAS" -m 600 "$HERE/emailproxy.config.example" "$DIR/emailproxy.config"
fi
[ -f "$DIR/sa.json" ] && chmod 600 "$DIR/sa.json" && chown "$RUNAS:$RUNAS" "$DIR/sa.json" || echo "Reminder: copy the service account key to $DIR/sa.json (chmod 600)."

sed "s/^User=.*/User=$RUNAS/" "$HERE/mailbridge.service" > /etc/systemd/system/mailbridge.service
systemctl daemon-reload
systemctl enable --now mailbridge

if ufw status 2>/dev/null | grep -q "Status: active"; then
  ufw allow 80/tcp; ufw allow 443/tcp; ufw allow 993/tcp; ufw allow 465/tcp
fi
systemctl is-active mailbridge && echo "Bridge is up on $HOST:993 (IMAP) and $HOST:465 (SMTP)."
