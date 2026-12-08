#!/usr/bin/env python3
"""Every single that reached the UK top 10, 1960 to now, from Wikipedia's
"List of UK top-ten singles in <year>" pages (CC BY-SA), read through
Wikipedia's own API. Writes data/charts.json.

    python3 tools/fetch_charts.py

Pages are kept in tools/cache/ so a second run doesn't fetch them again.
Each song belongs to the year it first reached the top 10; later years it
came back (a re-release, a Christmas return) are kept as re-entries.
"""
import datetime
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

import wikitables

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache")
OUT = os.path.join(HERE, "..", "data", "charts.json")
FIRST, LAST = 1960, datetime.date.today().year
AGENT = "PlaylistGenerator/0.1 (personal playlist tool)"


def page(year):
    path = os.path.join(CACHE, f"uk-top10-{year}.html")
    if os.path.exists(path) and year < LAST:
        return open(path, encoding="utf-8").read()
    q = urllib.parse.urlencode({"action": "parse", "page": f"List of UK top-ten singles in {year}",
                                "prop": "text", "format": "json", "formatversion": 2, "redirects": 1})
    req = urllib.request.Request(f"https://en.wikipedia.org/w/api.php?{q}", headers={"User-Agent": AGENT})
    for attempt in range(8):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.load(r)
            break
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt == 7:
                raise
            # Asked to slow down: wait as long as Wikipedia says, or longer each time.
            time.sleep(int(e.headers.get("Retry-After") or 0) or 10 * 2 ** attempt)
    if "parse" not in data:
        return None
    text = data["parse"]["text"]
    os.makedirs(CACHE, exist_ok=True)
    open(path, "w", encoding="utf-8").write(text)
    time.sleep(3)
    return text


def date(text):
    text = re.sub(r"\[.*?\]", "", text).strip()
    for fmt in ("%d %B %Y", "%B %d, %Y"):
        try:
            return datetime.datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def number(text):
    m = re.match(r"\d+", text.strip())
    return int(m.group()) if m else None


def titles(cell):
    """ "A"/"B" (a double A-side) is two songs; marks like ‡ and (#7) go."""
    found = re.findall(r"[\"“]([^\"”]+)[\"”]", cell)
    return [t.strip() for t in found] or [re.sub(r"[‡†*◁]|\(#\d+\)", "", cell).strip()]


def year_rows(year, html):
    tabs = wikitables.tables(html)
    main = [t for t in tabs if t and any("Weeks in top 10" in c[0] for c in t[0])]
    if not main:
        return []
    rows, section = [], None
    head = [c[0] for c in main[0][0]]
    col = {name: next(i for i, h in enumerate(head) if h.startswith(name))
           for name in ("Entered", "Weeks in top 10", "Single", "Artist", "Peak", "Peak reached")}
    for r in main[0][1:]:
        cells = [c[0] for c in r]
        if len(set(cells)) == 1:            # a heading row: "Singles in 1984"
            m = re.search(r"(\d{4})", cells[0])
            section = int(m.group(1)) if m else section
            continue
        if section != year or len(cells) < len(head):
            continue
        for title in titles(cells[col["Single"]]):
            rows.append({
                "title": title,
                "artist": re.sub(r"\s+", " ", cells[col["Artist"]]).strip(),
                "entered": date(cells[col["Entered"]]),
                "peak": number(cells[col["Peak"]]),
                "peakDate": date(cells[col["Peak reached"]]),
                "weeks": number(cells[col["Weeks in top 10"]]),
            })
    return rows


def key(s):
    t = re.sub(r"[^a-z0-9]", "", s["title"].lower())
    a = re.sub(r"[^a-z0-9]", "", re.split(r"\s(?:featuring|feat\.|ft\.|&|and|with|vs\.?)\s|,", s["artist"].lower())[0])
    return t, a


def main():
    songs, by_key, counts = [], {}, {}
    for year in range(FIRST, LAST + 1):
        html = page(year)
        if not html:
            print(year, "no page")
            continue
        rows = year_rows(year, html)
        counts[year] = len(rows)
        for s in rows:
            k = key(s)
            if k in by_key:                  # came back in a later year
                first = by_key[k]
                if year != first["year"]:
                    first.setdefault("reentries", []).append(
                        {"year": year, "peak": s["peak"], "weeks": s["weeks"]})
                continue
            s["year"] = year
            # Weeks in the top 10, weighted by how high it got.
            s["score"] = (s["weeks"] or 1) * (11 - (s["peak"] or 10))
            by_key[k] = s
            songs.append(s)
        print(year, len(rows), flush=True)
    for y in counts:
        ranked = sorted((s for s in songs if s["year"] == y), key=lambda s: (-s["score"], s["peak"] or 99))
        for i, s in enumerate(ranked, 1):
            s["rank"] = i
    json.dump({"source": "Wikipedia, List of UK top-ten singles in <year> (CC BY-SA 4.0)",
               "made": datetime.date.today().isoformat(), "songs": songs},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(songs)} songs written to data/charts.json")


if __name__ == "__main__":
    main()
