---
# Not part of the GitHub Pages site
published: false
---
# Status: Playlist Generator

Where Playlist Generator stands, for whichever Claude account picks it up next, and for Chris's
dashboard. Keep it short: a line per item, with links to the repository's own docs for
detail. Keep the section headings as they are: the dashboard reads them. Makes Apple Music playlists of hits for Music Mike and Music Timeline. Public page: https://cmarchant.github.io/playlist-generator/

Seeded on 16 December 2026 from the repository's docs, commits and branches: check it.

## In progress

Account is the label of the Claude account doing it (Handbook, ACCOUNTS.md).

| Branch | What | Account | Pull request | Started |
|---|---|---|---|---|
| `claude/playlist-generator-status-b841a1` | Swap bug fix when updating a playlist; this file filled in | ? | [#5](https://github.com/cmarchant/playlist-generator/pull/5) | 21 Dec 2026 |

## Next

In priority order. Chris reorders this.

Suggested order, 21 Dec 2026: Chris to confirm.

1. Fix whatever the first real playlist turns up (see Waiting on Chris).
2. Early January 2027: refresh the data to complete 2026, which stops at 3 December (`README.md`, Updating the data). The charts script may need its saved 2026 page in `tools/cache/` cleared first.
3. Styles: 72% of songs have one. `tools/fetch_styles.py` saves a lookup MusicBrainz refused as "no style" and never retries it, so some gaps may be fillable.

## Waiting on Chris

- [ ] Sign in on the page, make a first real playlist and try it in Music Mike or Music Timeline.
- [ ] Delete the "Music Mike 1960-2026 backup 8 Dec 2026" playlist once happy with the Music Mike update.
- [ ] Renew the developer token before 6 June 2027 (`python3 tools/make_token.py`, on the Mac with the key). The page warns a month ahead.

## Recently done

- 21 Dec 2026: full status review recorded in `docs/status-2026-12-21.md`.
- 21 Dec 2026: updating a playlist: swapping a song after **Show the changes** no longer adds the old list. Checked in the browser with a stand-in for Apple Music, not a real account.
- 8 Dec 2026: first version: UK top 10 chart data, Apple Music genre hits as a second source, MusicBrainz styles, the web page.

## Gotchas

- Public repository: no keys or personal data in it.
- For personal use: it signs in to Chris's own Apple Music through MusicKit.
