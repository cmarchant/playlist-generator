#!/usr/bin/env python3
"""Removes the songs in a removal list (downloaded from the web page's
"Update one of mine") from the playlist, through the Music app on this Mac:
Apple Music doesn't let web pages remove songs from a playlist.

    python3 tools/remove_songs.py removals.json            # trial run
    python3 tools/remove_songs.py removals.json --apply    # backs up, then removes

Each song is found by title and artist (then album and length), and removed
by its place in the playlist. The playlist is copied to "<name> backup
<date>" first. Your library is never touched. The first run makes macOS ask
to let it control Music.
"""
import datetime
import json
import subprocess
import sys

import applemusic as am


def jxa(script):
    r = subprocess.run(["osascript", "-l", "JavaScript", "-e", script], capture_output=True, text=True, timeout=1800)
    if r.returncode:
        sys.exit(f"Music app: {r.stderr.strip()}")
    return json.loads(r.stdout) if r.stdout.strip() else None


def playlist_js(name):
    return f"""
const Music = Application("Music");
const found = Music.userPlaylists.whose({{name: {json.dumps(name)}}})();
if (found.length !== 1) throw new Error("Found " + found.length + " playlists called " + {json.dumps(name)});
const p = found[0];
"""


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    plan = json.load(open(sys.argv[1]))
    name = plan["playlist"]
    entries = jxa(playlist_js(name) + """
const t = p.tracks;
const n = t.name(), a = t.artist(), al = t.album(), d = t.duration(), ids = t.persistentID();
JSON.stringify(n.map((x, i) => [x, a[i], al[i], d[i], ids[i]]));
""")
    taken, picks, missing = set(), [], []
    for s in plan["remove"]:
        wt, wa, wal = am.normalise(s["title"]), am.artist_words(s["artist"]), am.normalise(s.get("album") or "")
        length = (s.get("durationMs") or 0) / 1000
        best = None
        for i, (n, a, al, d, pid) in enumerate(entries):
            if i in taken or am.normalise(n) != wt or not (am.artist_words(a) & wa):
                continue
            score = (am.normalise(al) != wal, abs((d or 0) - length) > 3)
            if best is None or score < best[0]:
                best = (score, i)
        if best is None:
            missing.append(s)
        else:
            taken.add(best[1])
            picks.append(best[1])
    print(f"“{name}”: {len(entries)} songs. To remove {len(plan['remove'])}: found {len(picks)}, not found {len(missing)}.")
    for s in missing:
        print(f"  not found: {s['artist']}: {s['title']}")
    if "--apply" not in sys.argv:
        print("Trial run: nothing changed. Run with --apply to remove them.")
        return
    backup = f"{name} backup {datetime.date.today():%-d %b %Y}"
    r = subprocess.run(["osascript", "-e", f"""
tell application "Music"
  if not (exists user playlist {json.dumps(backup)}) then
    set b to make new user playlist with properties {{name:{json.dumps(backup)}}}
    duplicate every track of user playlist {json.dumps(name)} to b
  end if
  return count of tracks of user playlist {json.dumps(backup)}
end tell"""], capture_output=True, text=True, timeout=1800)
    if r.returncode or int(r.stdout.strip() or 0) != len(entries):
        sys.exit(f"The backup didn't work ({r.stderr.strip() or r.stdout.strip()}): nothing removed.")
    print(f"Backed up to “{backup}”.")
    order = sorted(((i, entries[i][4]) for i in picks), reverse=True)
    removed = jxa(playlist_js(name) + f"""
let removed = 0;
for (const [i, pid] of {json.dumps(order)}) {{
  const t = p.tracks[i];
  if (t.persistentID() !== pid) throw new Error("The playlist changed at song " + i + "; stopped after " + removed);
  Music.delete(t);
  removed++;
}}
JSON.stringify(removed);
""")
    print(f"Removed {removed}. “{name}” now has {len(entries) - removed} songs.")


if __name__ == "__main__":
    main()
