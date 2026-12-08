#!/usr/bin/env python3
"""Adds style tags from MusicBrainz (its curated genres, such as synth-pop,
new wave, britpop, northern soul) to each song in data/hits.json: its
artists' genres, the artists found from the song's ISRC (an ISRC lookup
can't include the recording's own genres, which are sparse anyway). MusicBrainz allows one request a second, so this takes a few
hours; it keeps what it has found in tools/cache/ and carries on from there.

    python3 tools/fetch_styles.py
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
HITS = os.path.join(HERE, "..", "data", "hits.json")
CACHE = os.path.join(HERE, "cache", "musicbrainz.json")
AGENT = "PlaylistGenerator/0.1 ( personal playlist tool )"
_last = [0.0]
_busy = [0]  # requests MusicBrainz turned away


def mb(path, params):
    for attempt in range(6):
        wait = 1.1 - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        url = f"https://musicbrainz.org/ws/2/{path}?" + urllib.parse.urlencode({**params, "fmt": "json"})
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):     # not known, or an ISRC MusicBrainz won't take
                return None
            if e.code in (429, 500, 502, 503, 504):
                # MusicBrainz turns requests away when busy: try again soon, then more slowly.
                _busy[0] += 1
                after = e.headers.get("Retry-After", "")
                time.sleep(int(after) if after.isdigit() else min(2 * (attempt + 1), 10))
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            _busy[0] += 1
            time.sleep(min(2 * (attempt + 1), 10))
    return None


def top(entity, n=5):
    """An entity's genres, most voted first."""
    g = sorted(entity.get("genres") or [], key=lambda g: -g.get("count", 0))
    return [x["name"] for x in g if x.get("count", 0) > 0][:n]


def merge(cache):
    """Writes the styles found so far into a fresh copy of data/hits.json."""
    hits = json.load(open(HITS))
    for s in hits["songs"]:
        c = cache["isrc"].get(s.get("isrc") or "", {})
        styles = list(c.get("genres") or [])
        for aid in c.get("artists", []):
            styles += [g for g in cache["artist"].get(aid, []) if g not in styles]
        if styles:
            s["styles"] = styles[:5]
        elif "styles" in s and not s["styles"]:
            del s["styles"]
    json.dump(hits, open(HITS, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    return sum(1 for s in hits["songs"] if s.get("styles")), len(hits["songs"])


def main():
    hits = json.load(open(HITS))
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {"isrc": {}, "artist": {}}
    songs = hits["songs"]
    # The UK hits first, then Apple's genre hits.
    songs.sort(key=lambda s: s.get("source", "uk") != "uk")
    todo, seen = [], set()
    for s in songs:
        i = s.get("isrc")
        if i and i not in cache["isrc"] and i not in seen:
            seen.add(i)
            todo.append(i)
    print(f"{len(songs)} songs; {len(todo)} ISRCs to look up.", flush=True)
    for n, isrc in enumerate(todo, 1):
        data = mb(f"isrc/{isrc}", {"inc": "artists"}) or {}
        artists = []
        for rec in data.get("recordings") or []:
            for credit in rec.get("artist-credit") or []:
                aid = credit.get("artist", {}).get("id")
                if aid and aid not in artists:
                    artists.append(aid)
        cache["isrc"][isrc] = {"genres": [], "artists": artists[:2]}
        for aid in artists[:2]:
            if aid not in cache["artist"]:
                a = mb(f"artist/{aid}", {"inc": "genres"}) or {}
                cache["artist"][aid] = top(a)
        if n % 100 == 0:
            json.dump(cache, open(CACHE, "w"))
        if n % 500 == 0:
            got, total = merge(cache)
            print(f"{n}/{len(todo)}; styles for {got} of {total} songs; "
                  f"{_busy[0]} turned away {time.strftime('%H:%M')}", flush=True)
    json.dump(cache, open(CACHE, "w"))
    got, total = merge(cache)
    print(f"Styles for {got} of {total} songs.")


if __name__ == "__main__":
    main()
