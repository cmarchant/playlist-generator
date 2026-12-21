// Playlist Generator: picks the UK's biggest hits for each year from
// data/hits.json, lets you check and swap them, then makes the Apple Music
// playlist through MusicKit (you sign in with your own Apple Music account).
"use strict";

const API = "https://api.music.apple.com/v1";
const STORE = "gb";
// Apple Music's main genres in the UK store (catalog/gb/genres), with the two
// it files under another (Metal under Rock, K-Pop under Pop).
const MAIN_GENRES = ["Pop", "Rock", "Dance", "Electronic", "Hip-Hop/Rap", "R&B/Soul", "Alternative",
  "Singer/Songwriter", "Country", "Reggae", "Soundtrack", "Jazz", "Blues", "Classical", "Worldwide",
  "Children’s Music", "Metal", "K-Pop"];
const FLAGS = {
  "apple-year": ["Apple's year is 2+ years out", "Apple Music dates this version two or more years from the year it charted. The games go by Apple's year, so players would be marked wrong.", true],
  "compilation": ["Only on a compilation", "Apple Music only has this version on a compilation (greatest hits, NOW, a soundtrack), not the artist's own album or single.", true],
  "other-version": ["Only another version", "Apple Music only has a live, remixed or other version of this song.", true],
  "year-out": ["Apple's year is a year out", "Apple Music dates this version a year from the year it charted: often the album came out the year before the single. The games go by Apple's year.", false],
  "reissue": ["Re-issue", "Apple Music only has this on a deluxe, anniversary or remastered edition of the album (the same recording).", false],
  "reentry": ["Back in a later year", "This single came back into the top 10 in a later year (a re-release or a Christmas return). It's listed under the year it first got there.", false],
  "peak-year": ["Peaked the next year", "It entered the top 10 in one year and peaked in the next.", false],
};

const $ = (id) => document.getElementById(id);
const state = { hits: [], byYear: new Map(), genreTree: [], styles: [], picks: new Map(), skipped: new Set(),
  library: new Map(), music: null, signedIn: false, playlists: [], built: null };

// MARK: Names

function norm(text) {
  return (text || "").normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase()
    .replace(/\s*[([][^)\]]*(remaster|version|mix|edit|mono|stereo|single|feat|with |from |live)[^)\]]*[)\]]/g, "")
    .replace(/\s+(feat\.?|ft\.?|featuring)\s.*$/, "").replace(/&/g, " and ")
    .replace(/[^a-z0-9 ]+/g, "").replace(/\s+/g, " ").trim();
}
function artistWords(text) {
  const s = norm((text || "").toLowerCase().replace(/\b(and|with|x|vs)\b/g, ","));
  return new Set(s.split(" ").filter((w) => w && w !== "the" && w !== "and"));
}
function leadArtist(name) {
  return norm((name || "").split(/\s(?:featuring|feat\.|ft\.|&|and|with|vs\.?|x)\s|,/i)[0]);
}
function overlap(a, b) { for (const x of a) if (b.has(x)) return true; return false; }
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// MARK: Data

async function loadData() {
  const r = await fetch("data/hits.json", { cache: "no-cache" });
  const data = await r.json();
  state.hits = data.songs.map((s, i) => ({ flags: [], genres: [], reentries: [], ...s, i, lead: leadArtist(s.artist), genreSet: new Set(s.genres || []),
    styleSet: new Set([...(s.styles || []), ...(s.playlistStyles || [])]), source: s.source || "uk", sources: s.sources || [] }));
  for (const s of state.hits) {
    if (!state.byYear.has(s.year)) state.byYear.set(s.year, []);
    state.byYear.get(s.year).push(s);
  }
  for (const list of state.byYear.values()) list.sort((a, b) => a.rank - b.rank);
  const years = [...state.byYear.keys()].sort((a, b) => a - b);
  $("from").min = $("to").min = years[0];
  $("from").max = $("to").max = years.at(-1);
  // Start at the first year of the UK charts; Apple's playlists go back further.
  $("from").value = Math.min(...state.hits.filter((s) => s.source === "uk").map((s) => s.year));
  $("to").value = years.at(-1);
  $("dataInfo").textContent = `${state.hits.length.toLocaleString("en-GB")} songs, ${years[0]}–${years.at(-1)}.`;
  buildGenreTree();
  buildStyles();
}

// Each subgenre goes under the main genre it's most often listed with.
function buildGenreTree() {
  const together = new Map();
  for (const s of state.hits) {
    const mains = s.genres.filter((g) => MAIN_GENRES.includes(g));
    for (const g of s.genres) {
      if (MAIN_GENRES.includes(g)) continue;
      if (!together.has(g)) together.set(g, new Map());
      for (const m of mains) together.get(g).set(m, (together.get(g).get(m) || 0) + 1);
    }
  }
  const tree = new Map(MAIN_GENRES.map((m) => [m, []]));
  const other = [];
  for (const [g, counts] of together) {
    const best = [...counts].sort((a, b) => b[1] - a[1])[0];
    (best ? tree.get(best[0]) : other).push(g);
  }
  if (other.length) tree.set("Other", other);
  state.genreTree = [...tree].map(([main, subs]) => ({ main, subs: subs.sort() }));
  state.subsOf = new Map(state.genreTree.map((g) => [g.main, new Set(g.subs)]));
}

function buildStyles() {
  const n = new Map();
  for (const s of state.hits) for (const t of s.styleSet) n.set(t, (n.get(t) || 0) + 1);
  state.styles = [...n].filter(([, c]) => c >= 5).sort((a, b) => b[1] - a[1]).map(([t]) => t);
}

// MARK: Settings

function settings() {
  const genres = [...document.querySelectorAll("#genres input:checked")].map((c) => c.value);
  const styles = [...(state.selectedStyles || [])];
  const flags = [...document.querySelectorAll("#flagChecks input:checked")].map((c) => c.value);
  return {
    from: +$("from").value, to: +$("to").value, perYear: +$("perYear").value || 16, name: $("name").value.trim(),
    source: $("source").value,
    explicit: $("explicit").value, perArtistYear: +$("perArtistYear").value || 1,
    perArtistAll: +$("perArtistAll").value || 0, flags, genres, styles,
    match: document.querySelector("input[name=match]:checked").value,
  };
}

function applySettings(s) {
  for (const k of ["from", "to", "perYear", "name", "source", "explicit", "perArtistYear", "perArtistAll"]) if (k in s) $(k).value = s[k];
  document.querySelectorAll("#flagChecks input").forEach((c) => (c.checked = (s.flags || []).includes(c.value)));
  document.querySelectorAll("#genres input").forEach((c) => (c.checked = (s.genres || []).includes(c.value)));
  document.querySelector(`input[name=match][value=${s.match || "any"}]`).checked = true;
  state.selectedStyles = new Set(s.styles || []);
  drawStyles();
  drawCounts();
}

// A criterion is "main:Rock" (the genre and its subgenres), "sub:Hard Rock" or "style:new wave".
function criteria(st) {
  return [...st.genres.map((g) => g), ...st.styles.map((t) => "style:" + t)];
}
function meets(song, c) {
  if (c.startsWith("style:")) return song.styleSet.has(c.slice(6));
  if (c.startsWith("main:")) {
    // By the song's own genre (Apple lists it first): many soul and disco
    // records list Rock too, further down.
    const m = c.slice(5), first = song.genres[0];
    return first === m || !!state.subsOf.get(m)?.has(first);
  }
  return song.genreSet.has(c.slice(4));
}
function matches(song, st, crit) {
  if (!crit.length) return true;
  return st.match === "all" ? crit.every((c) => meets(song, c)) : crit.some((c) => meets(song, c));
}

// Which version of a song to add, or null to leave it out.
function versionOf(song, st) {
  if (!song.explicit || st.explicit === "allow") return { id: song.id, explicit: song.explicit };
  if (song.cleanId) return { id: song.cleanId, explicit: false, clean: true };
  return st.explicit === "clean-only" ? null : { id: song.id, explicit: true };
}

function eligible(song, st) {
  if (st.source === "uk" && song.source !== "uk") return false;
  if (st.source === "apple" && song.source === "uk" && !song.sources.length) return false;
  return !song.flags.some((f) => st.flags.includes(f)) && versionOf(song, st) !== null;
}

// MARK: Building the list

function build() {
  const st = settings();
  const crit = criteria(st);
  state.built = st;
  state.picks = new Map();
  const total = new Map();
  for (let y = st.from; y <= st.to; y++) {
    const picks = [];
    const yearCount = new Map();
    for (const s of state.byYear.get(y) || []) {
      if (picks.length >= st.perYear) break;
      if (state.skipped.has(s.i) || !eligible(s, st) || !matches(s, st, crit)) continue;
      if ((yearCount.get(s.lead) || 0) >= st.perArtistYear) continue;
      if (st.perArtistAll && (total.get(s.lead) || 0) >= st.perArtistAll) continue;
      yearCount.set(s.lead, (yearCount.get(s.lead) || 0) + 1);
      total.set(s.lead, (total.get(s.lead) || 0) + 1);
      picks.push(s);
    }
    state.picks.set(y, picks);
  }
  drawPreview();
  $("preview").hidden = false;
  $("make").hidden = false;
  updateMake();
}

// The next song down for a year that isn't already picked, within the limits.
function nextFor(year, st) {
  const crit = criteria(st);
  const picked = new Set([...state.picks.values()].flat().map((s) => s.i));
  const yearPicks = state.picks.get(year);
  const total = new Map();
  for (const s of [...state.picks.values()].flat()) total.set(s.lead, (total.get(s.lead) || 0) + 1);
  for (const s of state.byYear.get(year) || []) {
    if (picked.has(s.i) || state.skipped.has(s.i) || !eligible(s, st) || !matches(s, st, crit)) continue;
    if (yearPicks.filter((p) => p.lead === s.lead).length >= st.perArtistYear) continue;
    if (st.perArtistAll && (total.get(s.lead) || 0) >= st.perArtistAll) continue;
    return s;
  }
  return null;
}

function swap(year, i) {
  const picks = state.picks.get(year);
  const at = picks.findIndex((s) => s.i === i);
  state.skipped.add(i);
  picks.splice(at, 1);
  const next = nextFor(year, state.built);
  if (next) {
    picks.push(next);
    picks.sort((a, b) => a.rank - b.rank);
  }
  drawPreview();
  updateMake();
}

function allPicks() {
  const out = [];
  for (const [year, picks] of [...state.picks].sort((a, b) => a[0] - b[0]))
    for (const s of picks) out.push({ song: s, year, version: versionOf(s, state.built) });
  return out;
}

// MARK: Drawing

function drawFlags() {
  $("flagChecks").innerHTML = Object.entries(FLAGS).map(([k, [label, help, on]]) =>
    `<label class="inline" title="${esc(help)}"><input type="checkbox" value="${k}" ${on ? "checked" : ""}> ${esc(label)}</label>`).join("");
}

function drawGenres() {
  $("genres").innerHTML = state.genreTree.map((g) => `
    <details class="genre" data-main="${esc(g.main)}">
      <summary><input type="checkbox" value="main:${esc(g.main)}"> <b>${esc(g.main)}</b><span class="n"></span></summary>
      <div class="subs">${g.subs.map((s) =>
        `<label data-sub="${esc(s)}"><input type="checkbox" value="sub:${esc(s)}"> ${esc(s)} <span class="n"></span></label>`).join("")}</div>
    </details>`).join("");
  $("genres").querySelectorAll("summary input").forEach((c) => c.addEventListener("click", (e) => e.stopPropagation()));
}

// How many songs each genre and style has in the years chosen (and the flags left out).
function drawCounts() {
  const st = settings();
  const songs = [];
  for (let y = st.from; y <= st.to; y++) for (const s of state.byYear.get(y) || []) if (eligible(s, st)) songs.push(s);
  const years = Math.max(1, st.to - st.from + 1);
  const label = (n) => (n ? `${n.toLocaleString("en-GB")} · ${(n / years).toFixed(n / years < 10 ? 1 : 0)}/yr` : "none");
  for (const el of document.querySelectorAll("#genres details")) {
    const m = el.dataset.main;
    const n = songs.filter((s) => meets(s, "main:" + m)).length;
    el.querySelector("summary .n").textContent = label(n);
    el.classList.toggle("empty", !n);
    for (const l of el.querySelectorAll(".subs label")) {
      const k = songs.filter((s) => s.genreSet.has(l.dataset.sub)).length;
      l.querySelector(".n").textContent = k ? `(${k})` : "";
      l.classList.toggle("empty", !k);
    }
  }
  state.styleCounts = new Map();
  for (const s of songs) for (const t of s.styleSet) state.styleCounts.set(t, (state.styleCounts.get(t) || 0) + 1);
  drawStyles();
}

function drawStyles() {
  const q = $("styleSearch").value.trim().toLowerCase();
  const sel = state.selectedStyles || new Set();
  const counts = state.styleCounts || new Map();
  const shown = state.styles.filter((t) => sel.has(t) || ((!q || t.includes(q)) && counts.get(t)));
  $("styles").innerHTML = shown.slice(0, q ? 200 : 80).map((t) =>
    `<span class="chip ${sel.has(t) ? "on" : ""}" data-style="${esc(t)}">${esc(t)} <span class="n">${counts.get(t) || 0}</span></span>`).join("");
}

function flagBadges(s) {
  return s.flags.map((f) => {
    const extra = f === "apple-year" || f === "year-out" ? ` (Apple: ${s.appleYear})` : f === "reentry" ? ` (${s.reentries.join(", ")})` : "";
    return `<span class="flag ${FLAGS[f][2] ? "warn" : ""}" title="${esc(FLAGS[f][1])}">${esc(FLAGS[f][0])}${esc(extra)}</span>`;
  }).join("");
}

function art(url, size = 80) { return url ? url.replace("{w}", size).replace("{h}", size) : ""; }

function drawPreview() {
  const st = state.built;
  const all = allPicks();
  const short = [...state.picks].filter(([, p]) => p.length < st.perYear);
  $("summary").textContent = `${all.length.toLocaleString("en-GB")} songs, ${st.from}–${st.to}` +
    (short.length ? `. ${short.length} year${short.length > 1 ? "s have" : " has"} fewer than ${st.perYear}: not enough hits match.` : ".");
  $("years").innerHTML = [...state.picks].map(([year, picks]) => `
    <div class="year"><h3>${year} <small>${picks.length}</small>
      ${picks.length < st.perYear ? `<span class="short">${st.perYear - picks.length} short</span>` : ""}</h3>
    <table>${picks.map((s) => row(s, year, st)).join("")}</table></div>`).join("");
  loadCovers();
}

// Covers and previews come from Apple as the list is drawn (no sign-in
// needed), so the data file doesn't carry them.
async function loadCovers() {
  const want = allPicks().map((p) => p.song).filter((s) => s.artwork === undefined);
  for (let i = 0; i < want.length; i += 300) {
    const batch = want.slice(i, i + 300);
    try {
      const r = await fetch(`${API}/catalog/${STORE}/songs?ids=${batch.map((s) => s.id).join(",")}`,
        { headers: { Authorization: `Bearer ${window.DEVELOPER_TOKEN}` } });
      const data = r.ok ? await r.json() : { data: [] };
      const got = new Map((data.data || []).map((d) => [d.id, d.attributes || {}]));
      for (const s of batch) {
        const a = got.get(s.id) || {};
        s.artwork = a.artwork?.url || null;
        s.preview = a.previews?.[0]?.url || null;
        const img = document.querySelector(`img[data-id="${s.id}"]`);
        if (img && s.artwork) img.src = art(s.artwork);
        if (!s.preview) img?.closest("tr")?.querySelector("button[data-act=play]")?.setAttribute("disabled", "");
      }
    } catch (e) { console.warn(e); }
  }
}

function row(s, year, st) {
  const v = versionOf(s, st);
  const lib = state.library.get(v.id);
  const libBadge = lib === undefined ? "" : lib.ok
    ? `<span class="flag ok" title="Not in your library, or your library has this exact version.">Library: fine</span>`
    : `<span class="flag warn" title="${esc(lib.why)}">In your library as another copy</span>`;
  return `<tr data-year="${year}" data-i="${s.i}">
    <td class="art"><img loading="lazy" data-id="${s.id}" ${s.artwork ? `src="${esc(art(s.artwork))}"` : ""} alt=""></td>
    <td class="song"><b>${esc(s.title)}</b> · ${esc(s.artist)}${v.explicit ? ' <span class="flag e">Explicit</span>' : ""}
      ${v.clean ? '<span class="flag ok" title="The clean version will be added.">Clean version</span>' : ""}
      <div class="al">${esc(s.album)} · ${esc(s.releaseDate)}</div>${flagBadges(s)}${libBadge}</td>
    <td class="chart">${chartCell(s, year)}</td>
    <td class="acts"><button data-act="play" ${s.preview === null ? "disabled" : ""}>▶︎</button>
      <button data-act="swap" title="Swap for the next song down">Swap</button></td></tr>`;
}

function chartCell(s, year) {
  const also = s.sources.length ? `<span title="${esc(s.sources.join("\n"))}">` : "";
  if (s.source === "uk") return `UK No. ${s.peak} · ${s.weeks} wk${s.weeks === 1 ? "" : "s"} in top 10<br>#${s.rank} of ${year}` +
    (s.sources.length ? `<br>${also}Also in ${s.sources.length} Apple playlist${s.sources.length > 1 ? "s" : ""}</span>` : "");
  return `${also}Apple Music: ${esc(s.sources[0])}${s.sources.length > 1 ? ` +${s.sources.length - 1}` : ""}</span><br>#${s.rank} of ${year}`;
}

// MARK: Previews

let playing = null;
function play(s, button) {
  const p = $("player");
  if (!s.preview) return;
  if (playing === s.i) { p.pause(); playing = null; button.textContent = "▶︎"; return; }
  document.querySelectorAll("button[data-act=play]").forEach((b) => (b.textContent = "▶︎"));
  p.src = s.preview;
  p.play();
  playing = s.i;
  button.textContent = "❚❚";
  p.onended = () => { playing = null; button.textContent = "▶︎"; };
}

// MARK: Apple Music

async function apple(path, { method = "GET", body, params } = {}) {
  const url = new URL(API + path);
  for (const [k, v] of Object.entries(params || {})) url.searchParams.set(k, v);
  for (let attempt = 0; attempt < 5; attempt++) {
    const r = await fetch(url, { method, body: body ? JSON.stringify(body) : undefined, headers: {
      Authorization: `Bearer ${window.DEVELOPER_TOKEN}`, "Music-User-Token": state.music.musicUserToken,
      ...(body ? { "Content-Type": "application/json" } : {}) } });
    if (r.status === 429 || r.status >= 500) { await sleep(1000 * 2 ** attempt); continue; }
    if (!r.ok) throw new Error(`Apple Music said ${r.status} to ${path}`);
    const text = await r.text();
    return text ? JSON.parse(text) : null;
  }
  throw new Error(`Apple Music didn't answer ${path}`);
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let musicKitStarted = false;
async function setUpMusicKit() {
  if (musicKitStarted) return;
  musicKitStarted = true;
  if (!window.DEVELOPER_TOKEN) {
    $("who").textContent = "No developer token: run tools/make_token.py";
    return;
  }
  const left = (new Date(window.TOKEN_EXPIRES) - new Date()) / 864e5;
  if (left < 30) $("who").textContent = left < 0 ? "The developer token has run out: run tools/make_token.py"
    : `The developer token runs out in ${Math.ceil(left)} days: run tools/make_token.py`;
  if (left < 0) return;
  await MusicKit.configure({ developerToken: window.DEVELOPER_TOKEN, app: { name: "Playlist Generator", build: "1.0" } });
  state.music = MusicKit.getInstance();
  $("signin").disabled = false;
  if (state.music.isAuthorized) signedIn();
}

async function signIn() {
  if (state.signedIn) { await state.music.unauthorize(); location.reload(); return; }
  await state.music.authorize();
  if (state.music.isAuthorized) signedIn();
}

async function signedIn() {
  state.signedIn = true;
  $("who").textContent = "Signed in to Apple Music";
  $("signin").textContent = "Sign out";
  updateMake();
  try {
    state.playlists = [];
    let next = "/me/library/playlists?limit=100";
    while (next) {
      const page = await apple(next.replace(/^\/v1/, "").split("?")[0], { params: Object.fromEntries(new URLSearchParams(next.split("?")[1] || "")) });
      state.playlists.push(...(page.data || []).filter((p) => p.attributes?.canEdit));
      next = page.next;
    }
    state.playlists.sort((a, b) => a.attributes.name.localeCompare(b.attributes.name));
    $("playlists").innerHTML = state.playlists.map((p) => `<option value="${p.id}">${esc(p.attributes.name)}</option>`).join("");
  } catch (e) { console.warn(e); }
}

// MARK: Library check
// A catalogue song already in your library goes into a playlist as your
// library copy, with that copy's date (or none). So look each song up in the
// library by title, and warn where the copy there isn't this exact version.

async function libraryCheck() {
  if (!state.signedIn) return alert("Sign in to Apple Music first.");
  const picks = allPicks();
  let done = 0;
  $("checkStatus").textContent = "Checking…";
  const queue = picks.filter((p) => !state.library.has(p.version.id));
  async function worker() {
    while (queue.length) {
      const p = queue.shift();
      state.library.set(p.version.id, await checkOne(p.song, p.version.id));
      done++;
      if (done % 10 === 0) $("checkStatus").textContent = `Checked ${done} of ${picks.length}…`;
    }
  }
  try {
    await Promise.all([worker(), worker(), worker()]);
  } catch (e) {
    $("checkStatus").innerHTML = `<span class="err">${esc(e.message)}</span>`;
    return;
  }
  const bad = picks.filter((p) => !state.library.get(p.version.id)?.ok).length;
  $("checkStatus").textContent = bad ? `${bad} song${bad > 1 ? "s are" : " is"} in your library as another copy: swap them, or check the copy.` : "No problems with your library.";
  drawPreview();
}

async function checkOne(song, id) {
  const words = norm(song.title).split(" ");
  const term = words.slice(0, words[0].length < 4 ? 2 : 1).join(" ") || song.title;
  const res = await apple("/me/library/search", { params: { term, types: "library-songs", limit: 25 } });
  const want = norm(song.title), wa = artistWords(song.artist);
  const found = (res?.results?.["library-songs"]?.data || []).filter((l) =>
    norm(l.attributes.name) === want && overlap(artistWords(l.attributes.artistName), wa));
  if (!found.length) return { ok: true };
  const full = await apple("/me/library/songs", { params: { ids: found.map((l) => l.id).join(",") } });
  for (const l of full?.data || []) {
    const cat = l.attributes?.playParams?.catalogId;
    if (cat === id) return { ok: true };
  }
  const cats = (full?.data || []).map((l) => l.attributes?.playParams?.catalogId || "none");
  return { ok: false, why: `Your library has ${found.length} cop${found.length > 1 ? "ies" : "y"} of this song linked to another Apple Music version (${cats.join(", ")}). Adding it may add your copy, with its date.` };
}

// MARK: Making the playlist

function playlistName(st) {
  if (st.name) return st.name;
  const what = [...st.genres.map((g) => g.split(":")[1]), ...st.styles].slice(0, 3).join(", ");
  return `${st.source === "apple" ? "Hits" : "UK hits"} ${st.from}–${st.to}${what ? ": " + what : ""}`;
}

function description(st) {
  const what = [...st.genres.map((g) => g.split(":")[1]), ...st.styles];
  const today = new Date().toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
  const from = st.source === "uk" ? "The UK's biggest hits" : st.source === "apple" ? "The biggest genre hits" : "The UK's biggest hits, topped up with the biggest genre hits";
  return `${from}, ${st.perYear} a year, ${st.from}–${st.to}` + (what.length ? `, ${what.join(", ")}` : "") +
    `. Made with Playlist Generator on ${today}.`;
}

function updateMake() {
  // The list or the playlist has changed, so any changes shown are out of date.
  state.pendingUpdate = null;
  const mode = document.querySelector("input[name=mode]:checked").value;
  $("playlists").hidden = mode !== "update";
  $("go").textContent = mode === "update" ? "Show the changes" : "Create the playlist";
  $("go").disabled = !state.signedIn || !state.built;
  $("diff").innerHTML = state.signedIn ? "" : `<p class="note">Sign in to Apple Music (at the top) to make the playlist.</p>`;
}

async function playlistTracks(id) {
  const out = [];
  let offset = 0;
  for (;;) {
    const page = await apple(`/me/library/playlists/${id}/tracks`, { params: { limit: 100, offset } });
    out.push(...(page?.data || []));
    if (!page?.next) break;
    offset += 100;
  }
  return out;
}

async function addTracks(id, ids) {
  for (let i = 0; i < ids.length; i += 25) {
    await apple(`/me/library/playlists/${id}/tracks`, { method: "POST",
      body: { data: ids.slice(i, i + 25).map((x) => ({ id: x, type: "songs" })) } });
    $("result").textContent = `Added ${Math.min(i + 25, ids.length)} of ${ids.length}…`;
  }
}

async function go() {
  const st = state.built;
  const picks = allPicks();
  const mode = document.querySelector("input[name=mode]:checked").value;
  $("go").disabled = true;
  try {
    if (mode === "new") await createNew(st, picks);
    else if (state.pendingUpdate) await applyUpdate();
    else await showUpdate(picks);
  } catch (e) {
    $("result").innerHTML = `<p class="err">${esc(e.message)}</p>`;
  }
  $("go").disabled = false;
}

async function createNew(st, picks) {
  const ids = picks.map((p) => p.version.id);
  $("result").textContent = "Creating the playlist…";
  const made = await apple("/me/library/playlists", { method: "POST", body: {
    attributes: { name: playlistName(st), description: description(st) },
    relationships: { tracks: { data: ids.slice(0, 25).map((x) => ({ id: x, type: "songs" })) } } } });
  const id = made.data[0].id;
  await addTracks(id, ids.slice(25));
  await afterAdding(id, picks, playlistName(st));
}

async function showUpdate(picks) {
  const pid = $("playlists").value;
  const name = $("playlists").selectedOptions[0]?.textContent;
  $("result").textContent = "Reading the playlist…";
  const tracks = await playlistTracks(pid);
  const key = (t, a) => norm(t) + "|" + [...artistWords(a)].sort().join(" ");
  const haveCat = new Set(tracks.map((t) => t.attributes?.playParams?.catalogId).filter(Boolean));
  const haveKey = new Set(tracks.map((t) => key(t.attributes.name, t.attributes.artistName)));
  const wantCat = new Set(picks.map((p) => p.version.id));
  const wantKey = new Set(picks.map((p) => key(p.song.title, p.song.artist)));
  const add = picks.filter((p) => !haveCat.has(p.version.id) && !haveKey.has(key(p.song.title, p.song.artist)));
  const remove = tracks.filter((t) => !wantCat.has(t.attributes?.playParams?.catalogId) &&
    !wantKey.has(key(t.attributes.name, t.attributes.artistName)));
  state.pendingUpdate = { pid, name, add, remove, picks };
  $("diff").innerHTML = `
    <p><b>${esc(name)}</b> has ${tracks.length} songs. To match the list:</p>
    <p>Add ${add.length}:</p><ul>${add.map((p) => `<li>${p.year} ${esc(p.song.artist)}: ${esc(p.song.title)}</li>`).join("")}</ul>
    <p>Remove ${remove.length}:</p><ul>${remove.map((t) => `<li>${esc(t.attributes.artistName)}: ${esc(t.attributes.name)}</li>`).join("")}</ul>
    ${remove.length ? `<p class="note">Apple Music doesn't let web pages remove songs from a playlist. Add the new songs here, then
      <button class="link" id="dlRemove">download the removal list</button> and run
      <code>python3 tools/remove_songs.py removals.json</code> on your Mac (it backs the playlist up first).</p>` : ""}`;
  if (remove.length) $("dlRemove").onclick = () => download("removals.json", JSON.stringify({ playlist: name,
    remove: remove.map((t) => ({ title: t.attributes.name, artist: t.attributes.artistName, album: t.attributes.albumName,
      durationMs: t.attributes.durationInMillis })) }, null, 1));
  $("go").textContent = add.length ? `Add the ${add.length} new songs` : "Nothing to add";
  $("result").textContent = "";
  if (!add.length) state.pendingUpdate = null;
}

async function applyUpdate() {
  const u = state.pendingUpdate;
  await addTracks(u.pid, u.add.map((p) => p.version.id));
  state.pendingUpdate = null;
  $("go").textContent = "Show the changes";
  await afterAdding(u.pid, u.picks, u.name);
}

// Check every song went in as the version chosen, not a library copy.
async function afterAdding(id, picks, name) {
  $("result").textContent = "Checking what went in…";
  await sleep(3000);
  const tracks = await playlistTracks(id);
  const cats = new Set(tracks.map((t) => t.attributes?.playParams?.catalogId).filter(Boolean));
  const key = (t, a) => norm(t) + "|" + [...artistWords(a)].sort().join(" ");
  const odd = picks.filter((p) => !cats.has(p.version.id));
  const missing = odd.filter((p) => !tracks.some((t) => key(t.attributes.name, t.attributes.artistName) === key(p.song.title, p.song.artist)));
  const asCopy = odd.filter((p) => !missing.includes(p));
  $("result").innerHTML = `
    <p><b>${esc(name)}</b>: ${tracks.length} songs.</p>
    ${asCopy.length ? `<p class="err">${asCopy.length} went in as your library copy, which may have another date (or none):</p>
      <ul>${asCopy.map((p) => `<li>${p.year} ${esc(p.song.artist)}: ${esc(p.song.title)}</li>`).join("")}</ul>` : ""}
    ${missing.length ? `<p class="err">${missing.length} didn't go in (Apple Music may still be catching up: check again in a minute):</p>
      <ul>${missing.map((p) => `<li>${p.year} ${esc(p.song.artist)}: ${esc(p.song.title)}</li>`).join("")}</ul>` : ""}
    <div class="note"><b>To make it public:</b> in the Music app, open the playlist, choose <i>Share Playlist</i> (or tick
      <i>Show on My Profile and in Search</i>), and copy its link. Apple Music doesn't let web pages do this.</div>`;
}

// MARK: Presets and downloads

function presets() { return JSON.parse(localStorage.getItem("presets") || "{}"); }
function drawPresets() {
  $("presetList").innerHTML = `<option value="">Saved choices…</option>` +
    Object.keys(presets()).sort().map((n) => `<option>${esc(n)}</option>`).join("");
}
function download(name, text) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "application/octet-stream" }));
  a.download = name;
  a.click();
}

function exportList() {
  const rows = [["Year", "Rank", "Source", "Artist", "Title", "Album", "Apple year", "UK peak", "Weeks in top 10", "Apple Music ID", "Flags", "Apple playlists"]];
  for (const p of allPicks()) rows.push([p.year, p.song.rank, p.song.source === "uk" ? "UK top 10" : "Apple Music", p.song.artist,
    p.song.title, p.song.album, p.song.appleYear, p.song.peak ?? "", p.song.weeks ?? "", p.version.id, p.song.flags.join(" "),
    p.song.sources.join("; ")]);
  download(`${playlistName(state.built)}.csv`, rows.map((r) => r.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(",")).join("\n"));
}

// MARK: Start

function wire() {
  drawFlags();
  drawGenres();
  drawPresets();
  state.selectedStyles = new Set();
  drawCounts();
  const recount = () => drawCounts();
  for (const id of ["from", "to"]) $(id).addEventListener("change", recount);
  $("flagChecks").addEventListener("change", recount);
  $("explicit").addEventListener("change", recount);
  $("source").addEventListener("change", recount);
  $("styleSearch").addEventListener("input", drawStyles);
  $("styles").addEventListener("click", (e) => {
    const chip = e.target.closest(".chip");
    if (!chip) return;
    const t = chip.dataset.style;
    state.selectedStyles.has(t) ? state.selectedStyles.delete(t) : state.selectedStyles.add(t);
    drawStyles();
  });
  $("clearGenres").onclick = () => {
    document.querySelectorAll("#genres input").forEach((c) => (c.checked = false));
    state.selectedStyles.clear();
    drawStyles();
  };
  $("build").onclick = () => { state.skipped.clear(); build(); $("preview").scrollIntoView({ behavior: "smooth" }); };
  $("years").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const tr = b.closest("tr");
    const s = state.hits[+tr.dataset.i];
    if (b.dataset.act === "play") play(s, b);
    if (b.dataset.act === "swap") swap(+tr.dataset.year, s.i);
  });
  $("signin").onclick = () => signIn().catch((e) => alert(e.message || e));
  $("libraryCheck").onclick = libraryCheck;
  $("exportList").onclick = exportList;
  document.querySelectorAll("input[name=mode]").forEach((r) => r.addEventListener("change", updateMake));
  $("playlists").addEventListener("change", updateMake);
  $("go").onclick = go;
  $("savePreset").onclick = () => {
    const name = prompt("Save these choices as:", $("presetList").value || "");
    if (!name) return;
    const all = presets();
    all[name] = { ...settings(), styles: [...state.selectedStyles] };
    localStorage.setItem("presets", JSON.stringify(all));
    drawPresets();
    $("presetList").value = name;
  };
  $("loadPreset").onclick = () => { const p = presets()[$("presetList").value]; if (p) applySettings(p); };
  $("deletePreset").onclick = () => {
    const n = $("presetList").value;
    if (!n || !confirm(`Delete “${n}”?`)) return;
    const all = presets(); delete all[n];
    localStorage.setItem("presets", JSON.stringify(all));
    drawPresets();
  };
  $("exportPresets").onclick = () => download("playlist-presets.json", JSON.stringify(presets(), null, 1));
  $("importPresets").onchange = async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    localStorage.setItem("presets", JSON.stringify({ ...presets(), ...JSON.parse(await f.text()) }));
    drawPresets();
  };
}

loadData().then(wire).catch((e) => { document.querySelector("main").innerHTML = `<p class="err">Couldn't load the songs: ${esc(e.message)}</p>`; });
document.addEventListener("musickitloaded", () => setUpMusicKit().catch((e) => ($("who").textContent = "MusicKit: " + e.message)));
if (window.MusicKit) setUpMusicKit();
