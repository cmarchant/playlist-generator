#!/usr/bin/env python3
"""Finds each chart single (data/charts.json) in the Apple Music catalogue
(GB) and picks the version to use. Writes data/hits.json, the file the web
page reads.

    python3 tools/match_apple.py          # carries on from where it stopped
    python3 tools/match_apple.py --redo   # starts again
    python3 tools/match_apple.py --rerank # the rules changed: chooses again without searching

The pick, as for the Music Mike playlist: the title and an artist must
match; then not a live, remixed, karaoke, cover or re-recorded version; then
the release year closest to the year it charted (the game goes by Apple's
year); within a year of it, the artist's own album or single over a
compilation (greatest hits, NOW, soundtracks), and the original album over
a deluxe, anniversary or remastered edition; then the earliest.

Each song keeps the clean version's ID too where the pick is explicit and
Apple has a clean one, and flags anything to check:
  apple-year    Apple's year is two or more years from the year it charted
  year-out      Apple's year is one year out (often the album came out the year before)
  peak-year     it entered the top 10 in one year and peaked in the next
  reentry       it came back to the top 10 in a later year
  compilation   only a compilation (greatest hits, NOW, a soundtrack) has it
  reissue       only a deluxe, anniversary or remastered edition has it
  other-version only a live, remixed or other version has it
"""
import concurrent.futures
import json
import os
import re
import sys
import threading
import time

import applemusic as am

HERE = os.path.dirname(os.path.abspath(__file__))
CHARTS = os.path.join(HERE, "..", "data", "charts.json")
CACHE = os.path.join(HERE, "cache", "matches.jsonl")
OUT = os.path.join(HERE, "..", "data", "hits.json")

_PLAIN = r"(?<!radio )(?<!single )(?<!album )(?<!original )(?<!mono )(?<!stereo )(?<!7\" )"
BAD_RE = re.compile(
    r"\b(live|karaoke|tribute|cover|instrumental|re-?record(ed|ing)?|acoustic|demo|made famous|"
    r"originally performed|in the style of|sped up|slowed|remix(es)?|rmx|mixed|dj mix|club|extended|"
    r"megamix|dub|track by track|mix ?show|a cappella|acapella|sessions?|taylor's version|"
    r"orchestral|symphonic|lullaby|piano)\b|" + _PLAIN + r"\b(mix|version)\b", re.I)

# Compilations and re-releases: the artist's own album or single is better.
COMPILATION_RE = re.compile(
    r"\b(hits|best|collection|now that|vol|volume|party|essential|essentials|playlist|greatest|"
    r"anthology|ultimate|gold|classics|friends|annual|legacy|indispensable|udiscover|\d0s|\d0's|"
    r"soundtrack|songs we|singles|definitive|very best|retrospective|story|years|platinum|"
    r"box set|complete|chronicles|masters|masterpieces|icon|number ones|no\. ?1s|yearbook)\b", re.I)

# Re-issues of the artist's own album: ranked below the original, but often all Apple has.
REISSUE_RE = re.compile(r"\b(deluxe|anniversary|expanded|remaster(ed)?|reissue|edition|bonus)\b", re.I)


def candidate(song):
    a = song["attributes"]
    art = a.get("artwork", {})
    return {
        "id": song["id"],
        "title": a.get("name", ""),
        "artist": a.get("artistName", ""),
        "album": a.get("albumName", ""),
        "releaseDate": a.get("releaseDate", ""),
        "year": int(a["releaseDate"][:4]) if a.get("releaseDate") else None,
        "explicit": a.get("contentRating") == "explicit",
        "isrc": a.get("isrc"),
        "genres": [g for g in a.get("genreNames", []) if g != "Music"],
        "preview": (a.get("previews") or [{}])[0].get("url"),
        "artwork": art.get("url"),
        "url": a.get("url"),
        "ms": a.get("durationInMillis"),
    }


def fits(want_artist, want_title, c):
    wt, ct = am.normalise(want_title), am.normalise(c["title"])
    if not wt or not (wt == ct or (ct.startswith(wt) and len(wt) >= 6) or (wt.startswith(ct) and len(ct) >= 6)):
        return False
    return bool(am.artist_words(want_artist) & am.artist_words(c["artist"]))


def other_version(c, title):
    text = f"{c['title']} {c['album']}".lower()
    for words in (title.lower(), title.split(" (")[0].lower()):
        text = text.replace(words, "")
    return bool(BAD_RE.search(text) or NAMED_MIX_RE.search(text))


# A mix or edit with someone's name on it ("Dr. Octavo's Translucent Mixshow Edit").
NAMED_MIX_RE = re.compile(r"[\(\[][^\)\]]*\w's\b[^\)\]]*\b(edit|mix|version|dub)\b", re.I)


def compilation(c, title):
    album = c["album"].lower().replace(title.lower(), "")
    return c.get("compilation", False) or bool(COMPILATION_RE.search(album))


def reissue(c, title):
    text = f"{c['album']} {c['title']}".lower().replace(title.lower(), "")
    return bool(REISSUE_RE.search(text))


def lead_artist(name):
    return re.split(r"\s(?:featuring|feat\.|ft\.|&|and|with|vs\.?|x)\s|,", name, flags=re.I)[0]


def not_lead(c, artist):
    """The candidate's lead artist isn't one of the chart's artists: a remake
    "featuring" the original singer, say."""
    return not (am.artist_words(lead_artist(c["artist"])) & am.artist_words(artist))


def rank(c, year, title, artist=""):
    """Best first: the original recording by the chart's artist; then within
    a year of the chart year; then the artist's own album or single over a
    compilation (even one dated the chart year exactly); then the original
    album over a re-issue; then the closest year, clean, earliest."""
    diff = abs(c["year"] - year)
    return (other_version(c, title), not_lead(c, artist), diff > 1, compilation(c, title),
            reissue(c, title), diff, c["explicit"], c["releaseDate"], len(c["title"]))


def mark_compilations(found):
    for i in range(0, len(found), 25):
        batch = found[i:i + 25]
        data = am.get(f"/catalog/{am.STOREFRONT}/songs",
                      {"ids": ",".join(c["id"] for c in batch), "include": "albums"})
        for song in (data or {}).get("data", []):
            albums = song.get("relationships", {}).get("albums", {}).get("data", [])
            a = albums[0].get("attributes", {}) if albums else {}
            for c in batch:
                if c["id"] == song["id"]:
                    c["compilation"] = bool(a.get("isCompilation")) or a.get("artistName") == "Various Artists"


def find(artist, title, year):
    first = lead_artist(artist)
    seen, found = set(), []
    for term in (f"{first} {am.normalise(title)}", f"{artist} {title}", am.normalise(title)):
        for song in am.search_songs(term):
            c = candidate(song)
            if c["id"] not in seen and c["year"] and fits(artist, title, c):
                seen.add(c["id"])
                found.append(c)
        if any(c["year"] == year and not other_version(c, title) for c in found):
            break
    if found:
        # Only the likely ones need their album checked.
        found.sort(key=lambda c: rank(c, year, title, artist))
        mark_compilations(found[:10])
        found.sort(key=lambda c: rank(c, year, title, artist))
    return found


def chart_key(s):
    return f'{s["year"]}|{s["artist"]}|{s["title"]}'


def match(s):
    return choose(s, find(s["artist"], s["title"], s["year"]))


def choose(s, found):
    """The pick from a song's candidates (best first once sorted)."""
    if not found:
        return {"key": chart_key(s), "pick": None, "found": []}
    found = sorted(found, key=lambda c: rank(c, s["year"], s["title"], s["artist"]))
    best = found[0]
    clean = None
    if best["explicit"]:
        nt = am.normalise(best["title"])
        clean = next((c for c in found if not c["explicit"] and am.normalise(c["title"]) == nt
                      and not other_version(c, s["title"]) and abs(c["year"] - best["year"]) <= 1), None)
    return {"key": chart_key(s), "pick": best, "clean": clean, "found": found[:12],
            "others": [c["id"] for c in found[1:4]],
            "otherVersion": other_version(best, s["title"]),
            "compilation": compilation(best, s["title"])}


def main():
    songs = json.load(open(CHARTS))["songs"]
    done = {}
    if os.path.exists(CACHE) and "--redo" not in sys.argv:
        for line in open(CACHE):
            r = json.loads(line)
            done[r["key"]] = r
    if "--rerank" in sys.argv:
        # The rules changed: choose again from the candidates kept, no searching.
        by_key = {chart_key(s): s for s in songs}
        for k, r in list(done.items()):
            if k in by_key and r.get("found") is not None:
                done[k] = choose(by_key[k], r["found"])
        with open(CACHE, "w") as out:
            for r in done.values():
                out.write(json.dumps(r, ensure_ascii=False) + "\n")
        write(songs, done)
        return
    todo = [s for s in songs if chart_key(s) not in done]
    print(f"{len(songs)} songs, {len(done)} done, {len(todo)} to go.", flush=True)
    lock, n, start = threading.Lock(), 0, time.time()
    with open(CACHE, "a") as out, concurrent.futures.ThreadPoolExecutor(4) as pool:
        for r in pool.map(match, todo):
            with lock:
                done[r["key"]] = r
                out.write(json.dumps(r, ensure_ascii=False) + "\n")
                n += 1
                if n % 100 == 0:
                    out.flush()
                    rate = n / (time.time() - start)
                    print(f"{n}/{len(todo)}, {rate:.1f} a second, "
                          f"about {(len(todo) - n) / rate / 60:.0f} minutes left", flush=True)
    write(songs, done)


def styles_for():
    path = os.path.join(HERE, "cache", "musicbrainz.json")
    if not os.path.exists(path):
        return lambda isrc: []
    cache = json.load(open(path))

    def get(isrc):
        c = cache["isrc"].get(isrc or "", {})
        out = list(c.get("genres") or [])
        for aid in c.get("artists", []):
            out += [g for g in cache["artist"].get(aid, []) if g not in out]
        return out[:5]
    return get


def write(songs, done):
    styles = styles_for()
    hits = []
    for s in songs:
        r = done.get(chart_key(s))
        if not r or not r["pick"]:
            continue
        p = r["pick"]
        flags = []
        off = abs(p["year"] - s["year"])
        if off >= 2:
            flags.append("apple-year")
        elif off == 1:
            flags.append("year-out")
        if s["peakDate"][:4] != s["entered"][:4]:
            flags.append("peak-year")
        if s.get("reentries"):
            flags.append("reentry")
        if r["compilation"]:
            flags.append("compilation")
        elif reissue(p, s["title"]):
            flags.append("reissue")
        if r["otherVersion"]:
            flags.append("other-version")
        hits.append({
            "year": s["year"], "rank": s["rank"], "score": s["score"],
            "chartTitle": s["title"], "chartArtist": s["artist"],
            "peak": s["peak"], "weeks": s["weeks"], "entered": s["entered"], "peakDate": s["peakDate"],
            "reentries": [r_["year"] for r_ in s.get("reentries", [])],
            "id": p["id"], "title": p["title"], "artist": p["artist"], "album": p["album"],
            "appleYear": p["year"], "releaseDate": p["releaseDate"], "explicit": p["explicit"],
            "cleanId": r["clean"]["id"] if r.get("clean") else None,
            "genres": p["genres"], "preview": p["preview"], "artwork": p["artwork"],
            "isrc": p["isrc"], "flags": flags,
            "styles": styles(p["isrc"]),
        })
    json.dump({"source": "UK top 10 singles from Wikipedia (CC BY-SA 4.0), matched to Apple Music (GB)",
               "songs": hits}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    missing = len(songs) - len(hits)
    print(f"Wrote {len(hits)} songs to data/hits.json; {missing} not found in Apple Music.")


if __name__ == "__main__":
    main()
