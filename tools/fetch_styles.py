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
            if e.code == 404:
                return None
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(5 * 2 ** attempt)
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            time.sleep(5 * 2 ** attempt)
    return None


def top(entity, n=5):
    """An entity's genres, most voted first."""
    g = sorted(entity.get("genres") or [], key=lambda g: -g.get("count", 0))
    return [x["name"] for x in g if x.get("count", 0) > 0][:n]


def main():
    hits = json.load(open(HITS))
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {"isrc": {}, "artist": {}}
    songs = hits["songs"]
    todo = [s for s in songs if s.get("isrc") and s["isrc"] not in cache["isrc"]]
    print(f"{len(songs)} songs; {len(todo)} ISRCs to look up.", flush=True)
    for n, s in enumerate(todo, 1):
        data = mb(f"isrc/{s['isrc']}", {"inc": "artists"}) or {}
        recs = data.get("recordings") or []
        genres, artists = [], []
        for rec in recs:
            for credit in rec.get("artist-credit") or []:
                aid = credit.get("artist", {}).get("id")
                if aid and aid not in artists:
                    artists.append(aid)
        cache["isrc"][s["isrc"]] = {"genres": genres, "artists": artists[:2]}
        for aid in artists[:2]:
            if aid not in cache["artist"]:
                a = mb(f"artist/{aid}", {"inc": "genres"}) or {}
                cache["artist"][aid] = top(a)
        if n % 50 == 0:
            json.dump(cache, open(CACHE, "w"))
            print(f"{n}/{len(todo)}", flush=True)
    json.dump(cache, open(CACHE, "w"))
    hits = json.load(open(HITS))
    songs = hits["songs"]
    for s in songs:
        c = cache["isrc"].get(s.get("isrc") or "", {})
        styles = list(c.get("genres") or [])
        if not styles:
            for aid in c.get("artists", []):
                styles += [g for g in cache["artist"].get(aid, []) if g not in styles]
        s["styles"] = styles[:5]
    json.dump(hits, open(HITS, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"Styles for {sum(1 for s in songs if s['styles'])} of {len(songs)} songs.")


if __name__ == "__main__":
    main()
