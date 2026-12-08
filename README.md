# Playlist Generator

Makes Apple Music playlists of the biggest hits: the UK top 10 first, topped up where needed
with Apple Music's own genre hits (mostly US). Pick the years, genres or styles, and how many
songs a year, check the list, and it makes the playlist in your Apple Music library. Made
for the Music Mike and Music Timeline games, for personal use.

**Page:** https://cmarchant.github.io/playlist-generator/

## Using it

1. **Sign in to Apple Music** (top right). The page uses your own account, through Apple's
   MusicKit, to make the playlist in your library.
2. **Choose** the years, songs a year, and any genres (Apple Music's, with their subgenres) or
   styles (MusicBrainz's, such as new wave or britpop). A main genre goes by each song's own
   genre (the first Apple lists); a subgenre counts wherever Apple lists it. With none ticked, every genre counts.
   Each genre shows how many hits it has in the years chosen, so thin ones are easy to spot.
   - **Songs from:** UK top 10 hits first, then Apple Music's genre hits (to start with); UK
     top 10 only; or Apple Music's genre hits only.
   - **Explicit lyrics:** clean only (the clean version where there is one, otherwise left
     out), the clean version where there is one, or explicit allowed.
   - **Most songs by one artist** in a year and in all.
   - **Leave out songs flagged:** see Flags below.
   - **Saved choices:** save, load, export and import sets of choices (kept in this browser).
3. **Build the list.** Each year shows its songs in chart order, with a 30-second preview, the
   chart details and any flags. **Swap** takes a song out and brings in the next one down.
   **Check against my library** warns about songs your library already has as another copy (see
   below). **Download the list** saves it as a spreadsheet (CSV).
4. **Make** a new playlist, or **update** one of yours: it shows what to add and what to remove,
   adds the new songs, and gives you a removal list for `tools/remove_songs.py` (web pages
   can't remove songs from a playlist).
5. **Make it public** in the Music app: open the playlist, choose *Share Playlist* (or tick
   *Show on My Profile and in Search*) and copy the link. Web pages can't do this either.

### Flags

| Flag | Means | Left out to start with |
| --- | --- | --- |
| Apple's year is 2+ years out | Apple Music dates the version two or more years from the year it charted. The games go by Apple's year, so players would be marked wrong. | Yes |
| Only on a compilation | Apple Music only has it on a compilation (greatest hits, NOW, a soundtrack). | Yes |
| Only another version | Apple Music only has a live, remixed or other version. | Yes |
| Apple's year is a year out | Usually the album came out the year before the single charted. The games go by Apple's year. | No |
| Re-issue | Only on a deluxe, anniversary or remastered edition of the album (the same recording). | No |
| Back in a later year | It came back into the top 10 later (a re-release, a Christmas return). It's listed under the year it first got there. | No |
| Peaked the next year | It entered the top 10 in one year and peaked in the next. | No |

### Your library

Adding a song your library already has (even another copy of it) adds *your* copy, with that
copy's date, or none. The game then files it under the wrong year, or leaves it out. The library
check finds these before you add, and after adding the page checks each song went in as the
version chosen.

## Where the songs come from

- **The UK charts:** every single that reached the UK top 10, from Wikipedia's *List of UK
  top-ten singles in &lt;year&gt;* pages (CC BY-SA 4.0). A song belongs to the year it first
  reached the top 10. Within a year, songs are ranked by weeks in the top 10 times how high
  they got (11 − peak).
- **Apple Music's genre hits:** Apple Music's own editorial playlists: the yearly series
  (*Pop Hits: 1955*–, *Country Hits: 1945*–, *Rock Hits: 1965*–, *Alternative Hits: 1977*–,
  *Hip-Hop/R&B Hits: 1982–2018*), the decade *Essentials* (*'80s Metal Essentials*) and the
  style *Essentials* (*Northern Soul*, *Roots Reggae*, *Disco*, *Synth-Pop* and about 50 more).
  These are mostly American hits. A song's year is the year of the yearly playlist it's in, or
  Apple's year if it's only in decade or style playlists. In each year they come after every UK
  hit, ranked by how many of Apple's playlists have them and how high. A UK hit that's also in
  Apple's playlists keeps its UK place and shows the playlists as well.
- **Apple Music versions:** each song is matched to the catalogue (UK store): the title and an
  artist must match; not a live, remixed, karaoke, cover or re-recorded version; the release year
  within a year of the chart year; the artist's own album or single over a compilation (even one
  dated the chart year exactly); the original album over a deluxe or remastered edition; then the
  closest year and the earliest. The clean version is kept too where Apple has one.
- **Styles:** MusicBrainz genres for each song's artists (found from the song's ISRC), and the
  style of any Apple Music style playlist the song is in.

## Updating the data (on the Mac)

In this order:

```bash
python3 tools/fetch_charts.py     # Wikipedia's charts → data/charts.json (a minute or two)
python3 tools/match_apple.py      # the UK hits → data/hits.json (about 40 minutes)
python3 tools/fetch_playlists.py  # Apple Music's genre playlists → data/playlists.json (5 minutes)
python3 tools/add_playlists.py    # adds their songs to data/hits.json (about an hour)
python3 tools/fetch_styles.py     # adds MusicBrainz styles (hours, at one request a second)
```

Each keeps what it has found in `tools/cache/` (not in git) and carries on if stopped, so after
a new year only the new songs are looked up. After changing the matching rules,
`python3 tools/match_apple.py --rerank` chooses again from the candidates kept, without
searching; then run `add_playlists.py` and `fetch_styles.py` again (both quick from the cache).

## The developer token

`token.js` holds an Apple Music developer token that only works on this site and
`http://localhost:8000`. It lasts six months; the page warns a month before it runs out. To
make a new one (it needs the MusicKit key in `~/.config/apple-music/`, which never goes in this
repo):

```bash
python3 tools/make_token.py
```

To try the page on the Mac: `python3 -m http.server 8000`, then open http://localhost:8000.
