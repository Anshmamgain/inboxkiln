#!/usr/bin/env python3
"""Print a domain-wide-delegation access token, so the service account key never leaves this server.

    /opt/mailbridge/venv/bin/python /opt/mailbridge/sa_token.py <user@domain> <scope1,scope2>

Point Inboxkiln at it from your laptop with google.token_command, e.g.
    "ssh ubuntu@mail.yourdomain.com /opt/mailbridge/venv/bin/python /opt/mailbridge/sa_token.py {subject} {scopes}"
"""
import base64, json, sys, time, urllib.error, urllib.parse, urllib.request

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

KEY = "/opt/mailbridge/sa.json"
sub, scopes = sys.argv[1], sys.argv[2].replace(",", " ")
sa = json.load(open(KEY))
key = serialization.load_pem_private_key(sa["private_key"].encode(), None)
b = lambda d: base64.urlsafe_b64encode(d).rstrip(b"=")
now = int(time.time())
head = b(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
claim = b(json.dumps({"iss": sa["client_email"], "sub": sub, "scope": scopes,
                      "aud": "https://oauth2.googleapis.com/token", "iat": now, "exp": now + 3600}).encode())
sig = b(key.sign(head + b"." + claim, padding.PKCS1v15(), hashes.SHA256()))
form = urllib.parse.urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                               "assertion": (head + b"." + claim + b"." + sig).decode()}).encode()
try:
    print(json.loads(urllib.request.urlopen("https://oauth2.googleapis.com/token", data=form, timeout=30).read())["access_token"])
except urllib.error.HTTPError as e:
    print("ERR", e.code, e.read().decode()[:300])
    sys.exit(1)
