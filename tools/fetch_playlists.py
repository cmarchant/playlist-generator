#!/usr/bin/env python3
"""Collects Apple Music's own genre playlists, the second source of songs
(after the UK top 10): the yearly "Country Hits: 1985" series and the decade
"'80s Metal Essentials" ones, curated by Apple Music's editors. Writes
data/playlists.json: each playlist and its songs, in order.

    python3 tools/fetch_playlists.py

These are mostly American hits (Country, R&B, Rock), used to fill a year
where not enough UK hits match the genres chosen.
"""
import datetime
import json
import os
import re

import applemusic as am

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "data", "playlists.json")
FIRST, LAST = 1955, datetime.date.today().year

# The yearly series: "<name>: <year>".
SERIES = ["Country Hits", "Rock Hits", "Alternative Hits", "Hip-Hop/R&B Hits", "Pop Hits", "R&B Hits",
          "Dance Hits", "Metal Hits", "Christian Hits", "Latin Hits", "Hard Rock Hits", "Soul Hits"]
# The decade series: "'80s <name> Essentials".
ESSENTIALS = ["Country", "Soul", "Funk", "Disco", "Reggae", "Dancehall", "Ska", "Metal", "Hard Rock", "Punk",
              "Indie", "Britpop", "Rock", "Classic Rock", "Alternative", "Blues", "Jazz", "Folk", "Dance",
              "House", "Techno", "Electronic", "Hip-Hop", "R&B", "Pop", "Singer/Songwriter", "Soft Rock",
              "Prog Rock", "New Wave", "Synth-Pop", "Grunge", "Emo", "Motown", "Northern Soul", "Latin",
              "K-Pop", "Gospel", "Christian", "Easy Listening", "Rap", "Pop Punk", "Goth", "Glam Rock",
              "Psychedelic Rock", "Rockabilly", "Doo-Wop", "Garage", "Drum & Bass", "Trance", "Eurodance",
              "Acoustic", "Love Songs", "Bluegrass", "Americana", "Quiet Storm", "Smooth Jazz", "Dubstep",
              "UK Garage", "Grime", "Afrobeats", "Jungle", "Big Beat", "Trip-Hop", "Shoegaze", "Post-Punk"]
# Style playlists: "<style> Essentials", any era. Named one by one, as
# "<artist> Essentials" playlists look the same.
STYLES = ["Disco", "Italo Disco", "Funk", "Motown", "Northern Soul", "Philly Soul", "Soul Singers", "Neo-Soul",
          "Roots Reggae", "Lovers Rock", "Dancehall", "Classic Ska", "Ska Revival", "Classic Punk", "Pop Punk",
          "Post-Punk", "New Wave", "Synth-Pop", "New Romantic", "British Invasion", "Classic Blues",
          "British Blues", "Electric Blues", "Folk", "Eurodance", "Classic House", "Acid House", "Dance Pop",
          "Jazz Standards", "Jazz Vocal", "Cool Jazz", "Smooth Jazz", "Acid Jazz", "Classic Rock", "Glam Rock",
          "Psychedelic Rock", "Prog Rock", "Hard Rock", "Heavy Metal", "Grunge", "Britpop", "Madchester",
          "Trip-Hop", "Big Beat", "Drum & Bass", "UK Garage", "Grime", "Jungle", "Trance", "Rockabilly",
          "Doo-Wop", "Rock & Roll", "Surf", "Girl Groups", "Singer-Songwriters", "Soft Rock", "Yacht Rock",
          "Quiet Storm", "Golden Age Hip-Hop", "Old School Hip-Hop", "Bluegrass", "Outlaw Country",
          "Classic Country", "Americana", "Gospel", "Latin Pop", "Salsa", "K-Pop", "Afrobeats", "Emo", "Shoegaze",
          "Indie Rock", "Indie Pop", "Dream Pop", "Electro", "Hi-NRG", "Boogie", "Swing", "Big Band", "Crooners",
          "Easy Listening", "Classical", "Film Scores", "Musicals", "Christmas"]
DECADES = ["’50s", "’60s", "’70s", "’80s", "’90s", "2000s", "2010s", "2020s"]


def apple_curated(p):
    return (p["attributes"].get("curatorName") or "").startswith("Apple Music")


def search(term):
    d = am.get(f"/catalog/{am.STOREFRONT}/search", {"term": term, "types": "playlists", "limit": 25})
    return [p for p in (d or {}).get("results", {}).get("playlists", {}).get("data", []) if apple_curated(p)]


def tracks(pid):
    out, path, params = [], f"/catalog/{am.STOREFRONT}/playlists/{pid}/tracks", {"limit": 100}
    while path:
        d = am.get(path, params)
        out += [t for t in (d or {}).get("data", []) if t.get("type") == "songs"]
        nxt = (d or {}).get("next")
        path, params = (nxt.replace("/v1", "", 1), None) if nxt else (None, None)
    return out


def song(t):
    a = t.get("attributes", {})
    return {"id": t["id"], "title": a.get("name", ""), "artist": a.get("artistName", ""),
            "album": a.get("albumName", ""), "releaseDate": a.get("releaseDate", ""),
            "explicit": a.get("contentRating") == "explicit", "isrc": a.get("isrc"),
            "genres": [g for g in a.get("genreNames", []) if g != "Music"],
            "preview": (a.get("previews") or [{}])[0].get("url"), "artwork": (a.get("artwork") or {}).get("url")}


def main():
    found = {}
    # Yearly series. One search per series and year finds the most.
    for s in SERIES:
        pat = re.compile(re.escape(s) + r": (\d{4})$")
        hits = 0
        for y in range(FIRST, LAST + 1):
            for p in search(f"{s}: {y}"):
                m = pat.fullmatch(p["attributes"]["name"].strip())
                if m and p["id"] not in found:
                    found[p["id"]] = {"id": p["id"], "name": p["attributes"]["name"], "kind": "year",
                                      "series": s, "year": int(m.group(1))}
                    hits += 1
            if y == FIRST + 5 and not hits:
                break                       # this series doesn't exist
        print(f"{s}: {hits} playlists", flush=True)
    # Decade Essentials.
    pat = re.compile(r"(’|')?((?:19|20)?\d0)s (.+) Essentials$")
    for g in ESSENTIALS:
        n = 0
        for dec in DECADES:
            for p in search(f"{dec} {g} Essentials"):
                m = pat.fullmatch(p["attributes"]["name"].strip().replace("'", "’"))
                if m and p["id"] not in found and m.group(3).lower() == g.lower():
                    d = m.group(2)
                    start = int(d) if len(d) == 4 else (1900 + int(d) if int(d) >= 20 else 2000 + int(d))
                    found[p["id"]] = {"id": p["id"], "name": p["attributes"]["name"], "kind": "decade",
                                      "series": g, "decade": start}
                    n += 1
        print(f"Essentials, {g}: {n}", flush=True)
    for g in STYLES:
        for p in search(f"{g} Essentials"):
            if p["attributes"]["name"].strip().lower() == f"{g} essentials".lower() and p["id"] not in found:
                found[p["id"]] = {"id": p["id"], "name": p["attributes"]["name"].strip(), "kind": "style",
                                  "series": g}
                print(f"Style: {g}", flush=True)
                break
    print(f"{len(found)} playlists; fetching their songs…", flush=True)
    for i, p in enumerate(found.values(), 1):
        p["songs"] = [song(t) for t in tracks(p["id"])]
        if i % 50 == 0:
            print(f"{i}/{len(found)}", flush=True)
    json.dump({"made": datetime.date.today().isoformat(), "playlists": list(found.values())},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"Wrote data/playlists.json: {len(found)} playlists, "
          f"{sum(len(p['songs']) for p in found.values())} songs.")


if __name__ == "__main__":
    main()
