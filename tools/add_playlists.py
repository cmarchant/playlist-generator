#!/usr/bin/env python3
"""Adds the songs from Apple Music's genre playlists (data/playlists.json) to
data/hits.json, after the UK top 10 songs: run it after match_apple.py.

    python3 tools/add_playlists.py

- A song already there as a UK hit isn't added again: the UK song gets the
  playlist as another source (and its style, from a style playlist).
- A song's year is the year of the yearly playlist it's in ("Country Hits:
  1985"); a song only in decade or style playlists takes Apple's year.
- Each song gets the same checks as the UK hits. Where the playlist's
  version is a compilation, another version or two or more years out, or
  explicit, the catalogue is searched for the artist's original (and a clean
  version).
- In each year these songs come after every UK hit, ranked by how many of
  Apple's playlists have them and how high.
Checks are kept in tools/cache/playlist_checks.jsonl, so it carries on if stopped.
"""
import collections
import concurrent.futures
import json
import os
import threading

import applemusic as am
import match_apple as m

HERE = os.path.dirname(os.path.abspath(__file__))
PLAYLISTS = os.path.join(HERE, "..", "data", "playlists.json")
HITS = os.path.join(HERE, "..", "data", "hits.json")
CACHE = os.path.join(HERE, "cache", "playlist_checks.jsonl")
WEIGHT = {"year": 1.0, "decade": 0.6, "style": 0.4}


def key(title, artist):
    return am.normalise(title) + "|" + am.normalise(m.lead_artist(artist))


def as_candidate(s):
    c = dict(s)
    c["year"] = int(s["releaseDate"][:4]) if s.get("releaseDate") else None
    return c


def check(entry):
    """Choose the version to use for one playlist song."""
    s, year = entry["song"], entry["year"]
    c = as_candidate(s)
    if not c["year"]:
        return {"key": entry["key"], "pick": None}
    m.mark_compilations([c])
    want = year or c["year"]
    needs_search = (m.other_version(c, s["title"]) or m.compilation(c, s["title"]) or c["explicit"]
                    or abs(c["year"] - want) >= 2)
    found = [c]
    if needs_search:
        for f in m.find(s["artist"], s["title"], want):
            if f["id"] != c["id"]:
                found.append(f)
    title_s = {"year": want, "title": s["title"], "artist": s["artist"], "rank": 0}
    r = m.choose({**title_s, "entered": "", "peakDate": ""}, found)
    r["key"] = entry["key"]
    r["year"] = want
    return r


def slim(s):
    """Leaves out what the page fetches from Apple itself (the cover and
    preview), and the chart's names where they're Apple's too."""
    s = {k: v for k, v in s.items() if k not in ("preview", "artwork") and v not in (None, [], "")}
    for mine, apple in (("chartTitle", "title"), ("chartArtist", "artist")):
        if s.get(mine) == s.get(apple):
            s.pop(mine, None)
    return s


def main():
    playlists = json.load(open(PLAYLISTS))["playlists"]
    hits = json.load(open(HITS))
    uk = [s for s in hits["songs"] if s.get("source", "uk") == "uk"]
    by_id, by_isrc, by_key = {}, {}, {}
    for s in uk:
        s["sources"], s["playlistStyles"] = [], []
        for i in (s["id"], s.get("cleanId")):
            if i:
                by_id[i] = s
        if s.get("isrc"):
            by_isrc[s["isrc"]] = s
        by_key[key(s.get("chartTitle", s["title"]), s.get("chartArtist", s["artist"]))] = s
        by_key[key(s["title"], s["artist"])] = s

    # Every playlist song, gathered by song.
    songs = collections.OrderedDict()
    for p in playlists:
        n = len(p["songs"]) or 1
        for pos, s in enumerate(p["songs"]):
            k = key(s["title"], s["artist"])
            ukhit = by_id.get(s["id"]) or by_isrc.get(s.get("isrc")) or by_key.get(k)
            if ukhit:
                if p["name"] not in ukhit["sources"]:
                    ukhit["sources"].append(p["name"])
                if p["kind"] == "style" and p["series"].lower() not in ukhit["playlistStyles"]:
                    ukhit["playlistStyles"].append(p["series"].lower())
                continue
            e = songs.setdefault(k, {"key": k, "song": s, "in": [], "years": collections.Counter()})
            e["in"].append((p["name"], p["kind"], pos, n, p["series"]))
            if p["kind"] == "year":
                e["years"][p["year"]] += 1
    for e in songs.values():
        e["year"] = e["years"].most_common(1)[0][0] if e["years"] else None
        e["score"] = sum(WEIGHT[kind] * (1 - 0.5 * pos / n) for _, kind, pos, n, _ in e["in"])
    print(f"{len(songs)} songs from Apple's playlists not among the UK hits.", flush=True)

    done = {}
    if os.path.exists(CACHE):
        for line in open(CACHE):
            r = json.loads(line)
            done[r["key"]] = r
    todo = [e for e in songs.values() if e["key"] not in done]
    print(f"{len(done)} checked before, {len(todo)} to check.", flush=True)
    lock, n = threading.Lock(), 0
    with open(CACHE, "a") as out, concurrent.futures.ThreadPoolExecutor(4) as pool:
        for r in pool.map(check, todo):
            with lock:
                done[r["key"]] = r
                out.write(json.dumps(r, ensure_ascii=False) + "\n")
                n += 1
                if n % 200 == 0:
                    out.flush()
                    print(f"{n}/{len(todo)}", flush=True)

    styles = m.styles_for()
    extra, seen_ids = [], set(by_id)
    for e in songs.values():
        r = done.get(e["key"])
        if not r or not r.get("pick") or r["pick"]["id"] in seen_ids:
            continue
        p = r["pick"]
        seen_ids.add(p["id"])
        year = r["year"]
        flags = []
        off = abs(p["year"] - year)
        if off >= 2:
            flags.append("apple-year")
        elif off == 1:
            flags.append("year-out")
        if r["compilation"]:
            flags.append("compilation")
        elif m.reissue(p, e["song"]["title"]):
            flags.append("reissue")
        if r["otherVersion"]:
            flags.append("other-version")
        extra.append({
            "source": "apple", "year": year, "score": round(e["score"], 3),
            "chartTitle": e["song"]["title"], "chartArtist": e["song"]["artist"],
            "id": p["id"], "title": p["title"], "artist": p["artist"], "album": p["album"],
            "appleYear": p["year"], "releaseDate": p["releaseDate"], "explicit": p["explicit"],
            "cleanId": r["clean"]["id"] if r.get("clean") else None,
            "genres": p["genres"], "preview": p.get("preview"), "artwork": p.get("artwork"),
            "isrc": p.get("isrc"), "flags": flags, "styles": styles(p.get("isrc")),
            "sources": [name for name, *_ in e["in"]],
            "playlistStyles": sorted({series.lower() for _, kind, _, _, series in e["in"] if kind == "style"}),
        })
    # Rank them after the UK hits of their year.
    uk_count = collections.Counter(s["year"] for s in uk)
    by_year = collections.defaultdict(list)
    for s in extra:
        by_year[s["year"]].append(s)
    for y, lst in by_year.items():
        lst.sort(key=lambda s: -s["score"])
        for i, s in enumerate(lst, 1):
            s["rank"] = uk_count[y] + i
    for s in uk:
        s["source"] = "uk"
    hits["songs"] = [slim(s) for s in uk + extra]
    hits["source"] = ("UK top 10 singles from Wikipedia (CC BY-SA 4.0) and Apple Music's genre playlists, "
                      "matched to Apple Music (GB)")
    json.dump(hits, open(HITS, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"Wrote data/hits.json: {len(uk)} UK hits and {len(extra)} songs from Apple's playlists.")


if __name__ == "__main__":
    main()
