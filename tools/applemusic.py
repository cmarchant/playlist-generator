"""Apple Music API: the developer token and catalogue search, shared by the
playlist tools. Nothing to install: the token is signed with the Mac's own
openssl.

The key (a MusicKit key from the developer account) is read from
~/.config/apple-music/AuthKey_<KEY_ID>.p8 and never copied anywhere else.
"""
import base64
import gzip
import json
import os
import re
import subprocess
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

TEAM_ID = "Y2WBYF7N87"
KEY_ID = "6XXJ937XV2"
KEY_PATH = os.path.expanduser(f"~/.config/apple-music/AuthKey_{KEY_ID}.p8")
STOREFRONT = "gb"
API = "https://api.music.apple.com/v1"


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _der_to_raw(der):
    """An ECDSA signature from openssl (DER) as the 64 bytes a JWT wants."""
    assert der[0] == 0x30
    i = 2 if der[1] < 0x80 else 2 + (der[1] & 0x7F)
    parts = []
    for _ in range(2):
        assert der[i] == 0x02
        n = der[i + 1]
        value = der[i + 2:i + 2 + n].lstrip(b"\0")
        parts.append(value.rjust(32, b"\0"))
        i += 2 + n
    return b"".join(parts)


_token = None


def developer_token():
    """A developer token for 12 hours (Apple allows up to six months)."""
    global _token
    if _token and _token[1] > time.time() + 60:
        return _token[0]
    now = int(time.time())
    header = _b64(json.dumps({"alg": "ES256", "kid": KEY_ID}).encode())
    claims = _b64(json.dumps({"iss": TEAM_ID, "iat": now, "exp": now + 12 * 3600}).encode())
    signing_input = f"{header}.{claims}".encode()
    der = subprocess.run(["openssl", "dgst", "-sha256", "-sign", KEY_PATH],
                         input=signing_input, capture_output=True, check=True).stdout
    token = f"{header}.{claims}.{_b64(_der_to_raw(der))}"
    _token = (token, now + 12 * 3600)
    return token


def get(path, params=None, user_token=None, method="GET", body=None):
    url = f"{API}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    headers = {"Authorization": f"Bearer {developer_token()}"}
    if user_token:
        headers["Music-User-Token"] = user_token
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    global _token
    for attempt in range(6):
        try:
            request = urllib.request.Request(url, headers=headers, data=data, method=method)
            with urllib.request.urlopen(request, timeout=60) as r:
                text = r.read()
                if text[:2] == b"\x1f\x8b":     # Apple sometimes sends it compressed unasked
                    text = gzip.decompress(text)
                return json.loads(text) if text.strip() else None
        except urllib.error.HTTPError as e:
            # Too many requests: wait and go again. A new key is turned down now
            # and then for a while after it's made: go again with a new token.
            # Apple's own servers timing out (5xx): go again too.
            if e.code in (401, 429, 500, 502, 503, 504) and attempt < 5:
                time.sleep(2 ** attempt)
                if e.code == 401:
                    _token = None
                    headers["Authorization"] = f"Bearer {developer_token()}"
                continue
            raise


def search_songs(term, limit=25):
    data = get(f"/catalog/{STOREFRONT}/search", {"term": term, "types": "songs", "limit": limit})
    return data.get("results", {}).get("songs", {}).get("data", [])


# MARK: Matching names

_EXTRAS = re.compile(
    r"\s*[\(\[][^\)\]]*(remaster|version|mix|edit|mono|stereo|single|feat\.?|ft\.|with |from |live|"
    r"re-?record|demo|deluxe|bonus|soundtrack|anniversary)[^\)\]]*[\)\]]", re.I)


def normalise(text):
    """A name with its accents, brackets of extras, "feat." part and punctuation taken off."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = _EXTRAS.sub("", text)
    text = re.sub(r"\s+(feat\.?|ft\.?|featuring)\s.*$", "", text)
    text = re.sub(r"\s+-\s+.*(remaster|version|mix|edit|live|mono|stereo).*$", "", text)
    text = text.replace("&", " and ")
    text = re.sub(r"[^a-z0-9 ]+", "", text)
    return re.sub(r"\s+", " ", text).strip()


def artist_words(text):
    """The words of every artist named: "Sam Fender & Olivia Dean" is two artists."""
    return set(normalise(re.sub(r"\b(and|with|x|vs)\b", ",", text.lower())).split()) - {"the", "and"}
