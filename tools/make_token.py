#!/usr/bin/env python3
"""Makes the developer token the web page uses, and writes it to token.js.

    python3 tools/make_token.py

The token is signed with your MusicKit key (~/.config/apple-music/, never in
this repo), lasts six months (Apple's limit), and only works on the pages
listed in ORIGINS, so it's safe to publish. Run this again before it runs
out: the page says when that is.
"""
import base64
import datetime
import json
import os
import subprocess
import time

import applemusic as am

ORIGINS = ["https://cmarchant.github.io", "http://localhost:8000"]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "token.js")
DAYS = 180


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def main():
    now = int(time.time())
    exp = now + DAYS * 86400
    header = b64(json.dumps({"alg": "ES256", "kid": am.KEY_ID}).encode())
    claims = b64(json.dumps({"iss": am.TEAM_ID, "iat": now, "exp": exp, "origin": ORIGINS}).encode())
    der = subprocess.run(["openssl", "dgst", "-sha256", "-sign", am.KEY_PATH],
                         input=f"{header}.{claims}".encode(), capture_output=True, check=True).stdout
    token = f"{header}.{claims}.{b64(am._der_to_raw(der))}"
    until = datetime.date.fromtimestamp(exp)
    with open(OUT, "w") as f:
        f.write("// Made by tools/make_token.py. Only works on " + ", ".join(ORIGINS) + ".\n")
        f.write(f'window.DEVELOPER_TOKEN = "{token}";\nwindow.TOKEN_EXPIRES = "{until.isoformat()}";\n')
    print(f"Wrote token.js; it works until {until:%-d %B %Y}.")


if __name__ == "__main__":
    main()
