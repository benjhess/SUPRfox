/* The Studio: the video editor of SUPRfox. Part 1: project, timeline, preview.
   The rules for clips (track occupancy, crossfade, adding results) are the same in gst.py, which also renders the export.
   Times are seconds; position and size are fractions of the frame (x, y = offset of the center, scale 1 = fills the frame). */
const G = {on: false, list: null, formats: {}, doc: null, rev: 0, client: Math.random().toString(36).slice(2, 10), sel: new Set(), t: 0, playing: false,
  zoom: 60, snap: true, dirty: false, timer: null, saving: false, undo: [], redo: [], board: [], pane: {}, bin: "project",
  layers: new Map(), jobs: {}, fetching: {}, info: {}, strips: new Map(), exportJob: null, lastKey: null, lastAt: 0, uploading: 0};
const GDEF = {off: 0, speed: 1, vol: 1, mute: false, afIn: 0, afOut: 0, x: 0, y: 0, scale: 1, rot: 0, opacity: 1, fit: "contain", flipH: false, flipV: false, motion: "none", xf: 0, pitch: 0};
/* Equalizer: ten bands an octave apart, plus high-pass (lo) and low-pass (hi). Same values and curves as in the export (gst.py, eq_filters). */
const EQ_BANDS = [31, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000], EQ_Q = 1.41;
const STEMS = [["speech", tt("Speech")], ["music", tt("Music")], ["effects", tt("Sound effects")]];
const gPitch = c => Math.max(-12, Math.min(12, Math.round(Number(c.pitch) || 0)));
function gEq(c) {
  const e = c.eq; if (!e || e.on === false) return null;
  const g = EQ_BANDS.map((_, i) => Math.max(-24, Math.min(24, Number((e.g || [])[i]) || 0))), lo = e.lo > 0 ? Math.max(20, Math.min(2000, e.lo)) : 0, hi = e.hi > 0 ? Math.max(200, Math.min(20000, e.hi)) : 0;
  return lo || hi || g.some(x => Math.abs(x) > 0.05) ? {g, lo, hi} : null;
}
/* Audio of a clip for the preview: if transposed, it comes from the server as a finished version (same filter as in the export) */
/* Look: color mood of a picture clip, on the project (doc.look) or on the clip (c.look; missing = same as the project, {off: true} = none).
   Same as in gst.py (LOOK, look_of, look_neutral). The preview fetches the rendered version from the server, same chain as in the export. */
const GLOOK = {gray: 0, keep: false, hue: 350, width: 28, target: "", shine: "", bright: 1, black: 0, white: 1, curve: 0, hard: 0, glow: 0, vignette: 0, grain: 0, tint: "", tintAmt: 0,
  sat: 1, shR: 0, shG: 0, shB: 0, midR: 0, midG: 0, midB: 0, hiR: 0, hiG: 0, hiB: 0, con: 0, lift: 0, ceil: 1, lut: "", lutAmt: 1, pre: false};
const GSPLIT = ["shR", "shG", "shB", "midR", "midG", "midB", "hiR", "hiG", "hiB"];
const gHex = v => /^#[0-9a-f]{6}$/i.test(v || "");
const gLookNeutral = L => !(L.gray > 0 || (L.tintAmt > 0 && gHex(L.tint)) || (L.keep && (gHex(L.target) || Math.abs(L.bright - 1) > 1e-3)) || L.black > 0 || L.white < 1 || L.curve > 0 || L.hard > 0 || L.glow > 0 || L.vignette > 0 || L.grain > 0
  || Math.abs(L.sat - 1) > 1e-3 || L.con > 0 || L.lift > 0 || L.ceil < 1 || GSPLIT.some(k => Math.abs(L[k]) > 1e-4) || (L.lut && L.lutAmt > 0));
/* Split toning: per brightness range (sh, mid, hi) a color shift made of three numbers. The UI shows it as color and strength. */
function gSplitGet(L, p) {
  const v = ["R", "G", "B"].map(ch => Number(L[p + ch]) || 0), amt = Math.max(...v.map(Math.abs));
  if (amt < 1e-4) return {amt: 0, hex: "", dir: null};
  return {amt, dir: v.map(x => x / amt), hex: "#" + v.map(x => Math.round(255 * Math.max(0, Math.min(1, 0.5 + 0.5 * x / amt))).toString(16).padStart(2, "0")).join("")};
}
function gSplitDir(hex) {       // the direction of a color without its brightness; gray has none
  const c = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255), m = (c[0] + c[1] + c[2]) / 3, d = c.map(v => v - m), mx = Math.max(...d.map(Math.abs));
  return mx < 0.02 ? [0, 0, 0] : d.map(v => v / mx);
}
function gLookOf(c, stage) {
  if (!G.doc || !["scene", "video", "image"].includes(c.type)) return null;
  let L = c.look && typeof c.look === "object" ? c.look : G.doc.look;
  if (!L || typeof L !== "object" || L.off) return null;
  L = Object.assign({}, GLOOK, L);
  if (stage !== "ref" && c.type === "scene" && c.src && c.src.pre) { L.hard = 0; L.glow = 0; }      // the video model has already taken over hardness and glow from the start image
  return gLookNeutral(L) ? null : L;
}
const gLookStr = L => L ? JSON.stringify(Object.keys(GLOOK).filter(k => k !== "pre").reduce((o, k) => { o[k] = L[k]; return o; }, {})) : "";
const gLookUrl = (f, L, max) => L && f.token ? "/api/studio/media?token=" + encodeURIComponent(f.token) + "&look=" + encodeURIComponent(gLookStr(L)) + "&max=" + (max || 1280) : f.url;
/* Picture and audio of a clip for the preview: with a look or transposed it comes finished from the server (same filters as in the export) */
const gMediaUrl = c => { const L = c.type === "audio" ? null : gLookOf(c), semi = c.src.type === "image" ? 0 : gPitch(c);
  return !c.src.token || (!L && !semi) ? c.src.url : L ? gLookUrl(c.src, L) + (semi ? "&semi=" + semi : "") : "/api/studio/pitch?token=" + encodeURIComponent(c.src.token) + "&semi=" + semi; };
const GFX = {brightness: 1, contrast: 1, saturation: 1, blur: 0, gray: false, sepia: false, vignette: false};
const GTEXT = {content: "Text", font: "Unbounded", size: 0.09, color: "#ffffff", bold: true, italic: false, align: "center", stroke: "#000000", strokeW: 0, shadow: 0.5, bg: "#000000", bgOp: 0, spacing: 1.15};
const GFORMATS = [["16:9", tt("Landscape 16:9")], ["9:16", tt("Portrait 9:16")], ["1:1", tt("Square")], ["4:3", "4:3"], ["21:9", tt("Cinema 21:9")]];
const GSIZES = {"16:9": [1920, 1080], "9:16": [1080, 1920], "1:1": [1080, 1080], "4:3": [1440, 1080], "21:9": [2520, 1080]};
const GASPECT = {"1:1": 1, "2:3": 2 / 3, "3:2": 3 / 2, "3:4": 3 / 4, "4:3": 4 / 3, "9:16": 9 / 16, "16:9": 16 / 9, "21:9": 21 / 9};
const GHEAD = 172, GLANE = {video: 62, audio: 50}, GEPS = 0.001;
const gSet = (node, ...kids) => node.replaceChildren(...kids.flat().filter(k => k != null && k !== false));     // otherwise replaceChildren writes null as text
const gv = (c, k) => c[k] == null ? GDEF[k] : c[k];
const r3 = v => Math.round(v * 1000) / 1000;
const gid = (p = "c") => p + Math.random().toString(16).slice(2, 10).padEnd(8, "0");
const gKind = type => type === "audio" ? "audio" : "video";
const gTotal = () => G.doc ? Math.max(0, ...G.doc.clips.map(c => c.start + c.dur)) : 0;
const gClip = id => G.doc.clips.find(c => c.id === id);
const gTrack = id => G.doc.tracks.find(t => t.id === id);
const gSel = () => G.doc.clips.filter(c => G.sel.has(c.id));
const gOne = () => G.doc && G.sel.size === 1 ? gClip([...G.sel][0]) : null;
const gClock = (s, frac = true) => { s = Math.max(0, s); const m = Math.floor(s / 60), r = s - m * 60; return m + ":" + (frac ? r.toFixed(2) : String(Math.floor(r))).padStart(frac ? 5 : 2, "0"); };
const gAspect = () => { const r = G.doc.width / G.doc.height; return Object.keys(GASPECT).reduce((a, k) => Math.abs(Math.log(GASPECT[k] / r)) < Math.abs(Math.log(GASPECT[a] / r)) ? k : a, "16:9"); };
const gSrc = f => ({name: f.name, token: f.token, url: f.url, type: f.type, dur: f.dur ?? null, w: f.w ?? null, h: f.h ?? null, audio: f.audio ?? null});
/* The server and scripts store their default names in English, so a project reads right in both languages. */
const gNamed = n => { const m = /^(Scene|Image|Music|Speech|Audio|Text and logos)( \d+)?$/.exec(n || ""); return m ? ({Scene: tt("Scene"), Image: tt("Image"), Music: tt("Music"), Speech: tt("Speech"), Audio: tt("Audio"), "Text and logos": tt("Text and logos")})[m[1]] + (m[2] || "") : n; };
const gName = c => c.type === "scene" ? gNamed(c.title) || tt("Scene") : c.type === "text" ? ((c.text || {}).content || "Text").split("\n")[0] : gNamed(c.name) || (c.src && c.src.name) || ({video: "Video", image: tt("Image"), audio: tt("Audio")})[c.type];

/* ---------------------------------------------------------------- Rules (same as gst.py) */
function gSpan(c) { return [c.start + Math.min(gv(c, "xf"), c.dur / 2), c.start + c.dur]; }
function gIsFree(doc, tid, start, dur, ignore = []) {
  return !doc.clips.some(c => { if (c.track !== tid || ignore.includes(c.id)) return false; const [a, b] = gSpan(c); return start < b - GEPS && start + dur > a + GEPS; });
}
function gTrackEnd(doc, tid) { return Math.max(0, ...doc.clips.filter(c => c.track === tid).map(c => c.start + c.dur)); }
function gFreeStart(doc, tid, start, dur, ignore = []) {
  start = Math.max(0, start);
  if (gIsFree(doc, tid, start, dur, ignore)) return start;
  let cand = [];
  for (const c of doc.clips) if (c.track === tid && !ignore.includes(c.id)) cand.push(c.start + c.dur, c.start - dur);
  cand = cand.filter(x => x >= -GEPS && gIsFree(doc, tid, Math.max(0, x), dur, ignore));
  return cand.length ? Math.max(0, cand.reduce((a, x) => Math.abs(x - start) < Math.abs(a - start) ? x : a)) : gTrackEnd(doc, tid);
}
function gRipple(doc, tid, at, delta, ignore = []) { for (const c of doc.clips) if (c.track === tid && !ignore.includes(c.id) && c.start >= at - 0.01) c.start = r3(Math.max(0, c.start + delta)); }
/* New length for a clip: everything behind it moves along, also a clip that already crossfades into it. Same as grow and close_gap in gst.py. */
function gGrow(doc, c, dur) { const delta = dur - c.dur; c.dur = dur; gRipple(doc, c.track, c.start + 0.02, delta, [c.id]); }
/* Closes the space of a clip that has just been removed; what it shared with its neighbors in a crossfade was not its own space */
function gCloseGap(doc, c) {
  const after = doc.clips.filter(x => x.track === c.track && x.start > c.start).map(x => x.start);
  const shared = Math.min(gv(c, "xf"), c.dur / 2) + (after.length ? Math.max(0, c.start + c.dur - Math.min(...after)) : 0);
  gRipple(doc, c.track, c.start + 0.02, shared - c.dur);
}
function gTidy(doc) {
  for (const c of doc.clips) { c.start = r3(Math.max(0, c.start)); c.dur = r3(Math.max(0.05, c.dur)); }
  for (const t of doc.tracks) {
    const row = doc.clips.filter(c => c.track === t.id).sort((a, b) => a.start - b.start);
    row.forEach((c, i) => { if (gv(c, "xf") > 0 && (i === 0 || row[i - 1].start + row[i - 1].dur <= c.start + GEPS)) c.xf = 0; });
  }
  doc.clips.sort((a, b) => a.start - b.start || (a.id < b.id ? -1 : 1));
  gCastSync(doc);
  return doc;
}
/* ---------------------------------------------------------------- Cast: the film's people, objects and locations
   doc.cast = [{id, name, kind, file, gen}]. Form values remember the chosen cast in _cast (ids); this turns into entries in
   refs with the field cast. When a character gets a new image, it shows up in all scenes that use it. Same as in gst.py. */
const GCAST = {person: "Person", object: tt("Object"), place: tt("Location"), style: tt("Style")};
const gCast = id => (G.doc.cast || []).find(m => m.id === id);
const gOwner = (id, slot) => slot === "cast" ? gCast(id) : gClip(id);
const gCastRef = m => Object.assign(gSrc(m.file), {cast: m.id, label: m.name || ""});
function gParamSets(doc) {
  const out = [];
  for (const c of doc.clips) { if (c.gen) out.push([c.id, c.gen.params = c.gen.params || {}]); for (const r of Object.values(c.refs || {})) if (r) out.push([c.id, r.params = r.params || {}]); }
  for (const m of doc.cast) if (m.gen) out.push([m.id, m.gen.params = m.gen.params || {}]);
  return out;
}
function gCastSync(doc) {
  doc.cast = doc.cast || [];
  const cast = new Map(doc.cast.map(m => [m.id, m]));
  for (const [owner, p] of gParamSets(doc)) {
    const chosen = p._cast || [], want = doc.cast.map(m => m.id).filter(i => chosen.includes(i) && i !== owner);      // order of the cast, not of the clicks
    const refs = p.refs || [];
    if (!want.length && !refs.some(r => r && r.cast)) { delete p._cast; continue; }
    p.refs = want.filter(i => cast.get(i).file).map(i => gCastRef(cast.get(i))).concat(refs.filter(r => !r.cast));       // cast first, in its order from the library panel
    if (want.length) p._cast = want; else delete p._cast;
  }
  return doc;
}
function gAddTrack(doc, kind, name) {
  const n = doc.tracks.filter(t => t.kind === kind).length + 1, t = {id: gid(kind === "video" ? "v" : "a"), kind, name: name || (kind === "video" ? "Video " + n : tt("Audio {0}", n))};
  if (kind === "video") doc.tracks.unshift(t); else doc.tracks.push(t);
  return t;
}
function gPickTrack(doc, type, start, dur, want, gen) {
  const kind = gKind(type), tracks = doc.tracks.filter(t => t.kind === kind);
  if (want) { const t = doc.tracks.find(x => x.id === want); if (t && t.kind === kind && gIsFree(doc, t.id, start, dur)) return t; }
  if (!tracks.length) return gAddTrack(doc, kind);
  const order = type === "scene" || type === "video" || (type === "audio" && gen) ? tracks.slice().reverse() : tracks;
  return order.find(t => gIsFree(doc, t.id, start, dur)) || gAddTrack(doc, kind);
}
/* Fit: whatever the clip says. Otherwise a medium fills the frame if its aspect ratio nearly fits (generated videos are 1280x704, not 16:9). */
function gFit(c) { if (c.fit) return c.fit; const s = c.src || {}; return s.w && s.h && Math.abs((s.w / s.h) / (G.doc.width / G.doc.height) - 1) < 0.06 ? "cover" : "contain"; }
function gSetSrc(doc, c, f, job) {
  c.src = gSrc(f);
  if (c.gen && job) { const takes = (c.gen.takes || []).filter(t => t.job !== job); c.gen.takes = takes.concat([{job, file: c.src}]).slice(-12); }
  if ((f.type === "video" || f.type === "audio") && f.dur) {
    const old = c.dur, next = r3(f.dur / gv(c, "speed"));
    c.off = 0;
    if (Math.abs(next - old) > 0.02) { if (next > old || c.type === "scene") gGrow(doc, c, next); c.dur = next; }
  }
  return c;
}
function gSplitAt(doc, c, at) {
  if (!(c.start + 0.05 < at && at < c.start + c.dur - 0.05)) return null;
  const b = JSON.parse(JSON.stringify(c)), cut = at - c.start;
  b.id = gid(); b.start = r3(at); b.dur = r3(c.dur - cut); b.off = r3(gv(c, "off") + cut * gv(c, "speed")); c.dur = r3(cut);
  b.xf = 0; b.afIn = 0; c.afOut = 0; delete b.in; delete c.out;
  if (b.gen) {
    if (b.src) { delete b.gen; delete b.refs; if (b.type === "scene") { b.type = "video"; b.name = b.title || b.name; delete b.title; } }
    else { b.gen = Object.assign({}, b.gen, {job: null, status: "", takes: []}); for (const r of Object.values(b.refs || {})) { r.job = null; r.status = ""; } }
  }
  doc.clips.push(b);
  return b;
}

/* ---------------------------------------------------------------- Load, save, undo */
function gsToggle(on) {
  if (on === G.on) return;
  G.on = on; document.body.classList.toggle("studio", on); $("#gs").hidden = !on;
  if (!on) { if (G.playing) gPause(); FORM = null; gLayersClear(); return; }
  const last = localStorage.getItem("gs_last");
  if (G.doc) gsRender(); else if (last) gsOpen(last).catch(() => gsList()); else gsList();
}
async function gsList() {
  if (G.dirty) await gSave();
  try { const d = await api("/api/studio/projects"); G.list = d.projects; G.formats = d.formats; } catch (e) { toast(e.message, true); G.list = G.list || []; }
  if (G.playing) gPause(); gLayersClear(); FORM = null; G.doc = null; localStorage.removeItem("gs_last"); gsRender();
}
async function gsOpen(id) { const d = await api("/api/studio/projects/" + id); G.undo = []; G.redo = []; G.sel = new Set(); G.castSel = null; G.bin = "project"; G.t = 0; G.pane = {}; gsLoad(d); localStorage.setItem("gs_last", id); }
function gsLoad(d) {
  d.cast = d.cast || []; if (G.castSel && !d.cast.some(m => m.id === G.castSel)) G.castSel = null;
  G.doc = d; G.rev = d.rev; G.dirty = false; G.sel = new Set([...G.sel].filter(id => gClip(id))); G.t = Math.min(G.t, gTotal());
  gsRender(); gsJobs();
}
async function gsNew(fmt) {
  try { const d = await api("/api/studio/projects", {name: tt("New project"), format: fmt}); G.undo = []; G.redo = []; G.sel = new Set(); G.t = 0; gsLoad(d); localStorage.setItem("gs_last", d.id); }
  catch (e) { toast(e.message, true); }
}
function gDirty() { G.dirty = true; clearTimeout(G.timer); G.timer = setTimeout(gSave, 700); gsSaved(); }
async function gSave() {
  clearTimeout(G.timer);
  if (!G.doc || !G.dirty || G.saving) return;
  G.saving = true; G.dirty = false; const id = G.doc.id;
  try {
    const r = await fetch("/api/studio/projects/" + id, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({doc: G.doc, rev: G.rev, client: G.client})});
    const d = await r.json().catch(() => ({}));
    if (r.status === 409 && d.doc) { if (G.doc && G.doc.id === id) { G.saving = false; gsLoad(d.doc); toast(tt("The project was changed elsewhere and has been reloaded.")); return; } }
    else if (!r.ok) throw new Error(say(d.error) || tt("Saving failed"));
    else if (G.doc && G.doc.id === id) { G.rev = d.rev; if (d.patch && d.patch.length) { gPatch(d.patch); gsTimeline(); gsGo(); } }
  } catch (e) { G.dirty = true; G.saving = false; gsSaved(); toast(e.message, true); return; }
  G.saving = false; if (G.dirty) gDirty(); gsSaved();
}
/* Every change goes through here: remember the state (undo), change, clean up, save, redraw.
   o.key merges quick sequences (sliders) into one undo step, o.keep leaves the properties panel as it is. */
function gCommit(fn, o = {}) {
  const now = Date.now();
  if (!(o.key && G.lastKey === o.key && now - G.lastAt < 1500)) { G.undo.push(JSON.stringify(G.doc)); if (G.undo.length > 120) G.undo.shift(); G.redo = []; }
  G.lastKey = o.key || null; G.lastAt = now;
  fn(G.doc); gTidy(G.doc); gDirty(); gsTimeline(); if (!o.keep) gsInsp(); gsTools(); gFrame();
  clearTimeout(G.binT); G.binT = setTimeout(() => { if (G.on && G.doc && G.bin === "project") gsBin(); }, 500);   // the project library follows the edit, without redrawing on every drag
}
function gUndo(redo) {
  const from = redo ? G.redo : G.undo, to = redo ? G.undo : G.redo;
  if (!from.length) return;
  to.push(JSON.stringify(G.doc)); const d = JSON.parse(from.pop()); d.rev = G.doc.rev; G.doc = d; G.lastKey = null;
  G.sel = new Set([...G.sel].filter(id => gClip(id))); gDirty(); gsRender(); gsJobs();
}
function gPatch(list) { for (const p of list) { if (p.slot === "stems") { const c = gClip(p.clip); if (c) c.stems = Object.assign(c.stems || {}, p.set); continue; } const c = gOwner(p.clip, p.slot), t = c && c.gen && (p.slot === "main" || p.slot === "cast" ? c.gen : (c.refs || {})[p.slot]); if (t) Object.assign(t, p.set); } if (list.some(p => p.slot === "cast")) gsBin(); }
function gsEvent(d) {
  if (!G.on) return;
  if (!G.doc) { if (G.list) api("/api/studio/projects").then(r => { G.list = r.projects; if (!G.doc) gsRender(); }).catch(() => {}); return; }
  if (d.id !== G.doc.id || d.client === G.client) return;
  if (d.deleted) { G.dirty = false; toast(tt("This project was deleted.")); return gsList(); }
  if (d.patch && d.patch.length) {      // the server has entered a job (scene started after its reference images)
    gPatch(d.patch); gsTimeline(); gsGo();
    if (d.rev === G.rev + 1 && !G.dirty && !G.saving) { G.rev = d.rev; return; }
  }
  if (d.rev > G.rev && !G.dirty && !G.saving) api("/api/studio/projects/" + d.id).then(doc => { if (G.doc && G.doc.id === doc.id && doc.rev > G.rev) gsLoad(doc); }).catch(() => {});
}

/* ---------------------------------------------------------------- Add job results */
const gJob = id => st.byId[id] !== undefined ? st.byId[id] : G.jobs[id];
function gNeedInfo(f) {
  if (f.dur != null || f.type === "image") return f;
  const k = f.token; if (G.info[k]) return Object.assign({}, f, G.info[k]);
  if (G.info[k] === undefined) { G.info[k] = null; api("/api/probe?token=" + encodeURIComponent(k)).then(d => { G.info[k] = d; gsJobs(); }).catch(() => { G.info[k] = {dur: 5}; gsJobs(); }); }
  return null;
}
function gFetchJob(id) {      // ask one by one for jobs that are no longer in the live list
  if (G.fetching[id]) return; G.fetching[id] = true;
  fetch("/api/jobs/" + id).then(r => r.status === 404 ? null : r.ok ? r.json() : Promise.reject()).then(d => { G.jobs[id] = d; if (d && ["starting", "queued", "running"].includes(d.status)) setTimeout(() => { delete G.fetching[id]; delete G.jobs[id]; }, 5000); gsJobs(); }).catch(() => { delete G.fetching[id]; });
}
function gStemsApply(doc, c, files) {
  let n = 0;
  for (const [key, label] of STEMS) {
    const f = files[key]; if (!f) continue;
    let id = c.id + "-" + key, k = 1; while (doc.clips.some(x => x.id === id)) id = c.id + "-" + key + (++k);
    const a = {id, type: "audio", name: gName(c) + " · " + label, start: c.start, dur: c.dur, src: {name: f.name, token: f.token, url: f.url, type: "audio", dur: f.dur ?? (c.src || {}).dur ?? null, w: null, h: null, audio: true}};
    for (const q of ["off", "speed", "vol", "afIn", "afOut", "pitch"]) if (c[q] != null) a[q] = c[q];
    if (c.eq) a.eq = JSON.parse(JSON.stringify(c.eq));
    a.track = gPickTrack(doc, "audio", a.start, a.dur).id; doc.clips.push(a); n++;
  }
  if (n) c.mute = true;
  return n;
}
function gSettle() {
  let changed = false;
  for (const c of G.doc.clips.slice()) {
    const sm = c.stems;
    if (sm && sm.status === "running" && sm.job) {       // split stems: three new audio clips, the clip is muted (same as in gst.settle)
      const j = gJob(sm.job);
      if (j === undefined) gFetchJob(sm.job);
      else {
        if (j === null) { sm.status = "error"; sm.error = tt("The job no longer exists."); }
        else if (j.status === "done") {
          const names = (j.ext || {}).stems || {}, got = {}; for (const [k, n] of Object.entries(names)) { const f = (j.files || []).find(x => x.name === n); if (f) got[k] = f; }
          if (gStemsApply(G.doc, c, got)) { sm.status = "done"; sm.error = null; } else { sm.status = "error"; sm.error = tt("The job returned no tracks."); }
        } else if (j.status === "error" || j.status === "canceled") { sm.status = "error"; sm.error = (j.error || tt("Canceled.")).slice(0, 400); }
        if (sm.status !== "running") changed = true;
      }
    }
    const gen = c.gen; if (!gen) continue;
    for (const [slot, s] of [["main", gen], ...Object.entries(c.refs || {})]) {
      if (!s || s.status !== "running" || !s.job) continue;
      const j = gJob(s.job);
      if (j === undefined) { gFetchJob(s.job); continue; }
      if (j === null) { s.status = "error"; s.error = tt("The job no longer exists."); }
      else if (j.status === "done") {
        const kind = slot === "main" ? ({video: "video", image: "image", music: "audio", speech: "audio"})[gen.mode] : "image";
        let f = (j.files || []).find(x => x.type === kind);
        if (f) { f = gNeedInfo(f); if (!f) continue; }
        if (!f) { s.status = "error"; s.error = tt("The job returned no matching file."); }
        else if (slot === "main") { gSetSrc(G.doc, c, f, j.id); s.status = "done"; s.error = null; }
        else { (gen.params = gen.params || {})[slot] = [gSrc(f)]; s.status = "done"; s.error = null; }
      } else if (j.status === "error" || j.status === "canceled") { s.status = "error"; s.error = (j.error || tt("Canceled.")).slice(0, 400); }
      else continue;
      changed = true;
    }
  }
  for (const m of G.doc.cast) {
    const s = m.gen; if (!s || s.status !== "running" || !s.job) continue;
    const j = gJob(s.job);
    if (j === undefined) { gFetchJob(s.job); continue; }
    if (j === null) { s.status = "error"; s.error = tt("The job no longer exists."); }
    else if (j.status === "done") { const f = (j.files || []).find(x => x.type === "image"); if (f) { m.file = gSrc(f); s.status = "done"; s.error = null; } else { s.status = "error"; s.error = tt("The job returned no image."); } }
    else if (j.status === "error" || j.status === "canceled") { s.status = "error"; s.error = (j.error || tt("Canceled.")).slice(0, 400); }
    else continue;
    changed = true;
  }
  return changed;
}
function gsJobs() {
  if (!G.on || !G.doc) return;
  if (gSettle()) { gTidy(G.doc); gDirty(); gsTimeline(); gsBin(); gsInsp(); gFrame(); }
  gsTick();
  const x = G.exportJob && gJob(G.exportJob);
  if (x && x.status === "done" && !G.exportShown) { G.exportShown = true; gsBar(); toast(tt("Export done: {0}", (x.files[0] || {}).name), false, [tt("Download"), () => { const a = el("a", {href: x.files[0].url, download: x.files[0].name}); document.body.append(a); a.click(); a.remove(); }]); }
  else if (x && (x.status === "error" || x.status === "canceled") && !G.exportShown) { G.exportShown = true; gsBar(); toast(tt("Export failed: {0}", say(x.error) || ""), true); }
}
/* State of a clip for display: [text, fraction 0 to 1 or null, kind] */
function gState(c) {
  const gen = c.gen, sm = c.stems; if (!gen && !sm) return null;
  const live = s => { const cur = st.tick && st.tick.current; if (cur && cur.job === s.job) return [say(cur.phase), cur.pct / 100]; const q = st.tick ? st.tick.queue.findIndex(x => x.job === s.job) : -1; return [q > 0 ? tt("waiting, position {0}", q + 1) : tt("waiting for the GPU"), null]; };
  if (sm && sm.status === "running") { const [p, n] = live(sm); return [n != null ? tt("Splitting stems") : tt("Split stems: {0}", p), n, "run"]; }
  if (!gen) return null;
  if (gen.status === "running") { const [p, n] = live(gen); return [p, n, "run"]; }
  for (const [k, r] of Object.entries(c.refs || {})) if (r.status === "running") { const [p, n] = live(r); return [(k === "first" ? tt("Start image: ") : tt("End image: ")) + p, n, "run"]; }
  if (gen.status === "waiting") return [tt("waiting for the reference image"), null, "run"];
  if (Object.values(c.refs || {}).some(r => r.status === "waiting")) return [tt("waiting for the cast"), null, "run"];
  if (gen.status === "error") return [tt("Error"), null, "err"];
  if (Object.values(c.refs || {}).some(r => r.status === "error")) return [tt("Image failed"), null, "err"];
  return c.src ? null : [tt("Placeholder"), null, "ph"];
}
/* Is a job pending for this clip? "wait": queued, "run": rendering now, "": nothing. Timeline, library panel and preview mark such clips. */
function gBusy(c) { const s = c && gState(c); return s && s[2] === "run" ? (s[1] != null ? "run" : "wait") : ""; }
function gBusyMark(e, mode) { if ((e.dataset.busy || "") !== mode) { if (mode) e.dataset.busy = mode; else delete e.dataset.busy; } }
function gCastState(m) {
  const s = m.gen || {}, cur = st.tick && st.tick.current;
  if (s.status === "running") return cur && cur.job === s.job ? Math.floor(cur.pct) + " %" : tt("waiting");
  return s.status === "waiting" ? tt("waiting") : s.status === "error" && !m.file ? tt("Error") : "";
}
function gsTick() {
  if (!G.on || !G.doc) return;
  gsQueue();
  for (const e of document.querySelectorAll("#gs-bin .gs-cm")) { const m = gCast(e.dataset.id), b = e.querySelector(".badge"), t = m ? gCastState(m) : ""; if (b) { b.textContent = t; b.hidden = !t; b.dataset.k = t === tt("Error") ? "err" : "run"; } }
  for (const e of document.querySelectorAll("#gs-lanes .gs-clip.gen")) {
    const c = gClip(e.dataset.id), s = c && gState(c), b = e.querySelector(".badge"), p = e.querySelector(".prog");
    if (b) { b.hidden = !s; if (s) { b.textContent = s[0] + (s[1] != null ? " " + Math.floor(s[1] * 100) + " %" : ""); b.dataset.k = s[2]; } }
    if (p) p.style.width = s && s[1] != null ? s[1] * 100 + "%" : "0";
    gBusyMark(e, gBusy(c));
  }
  const ss = document.getElementById("gs-stems-state"), sc = ss && gOne(), sv = sc && sc.stems && sc.stems.status === "running" ? gState(sc) : null;
  if (ss) ss.textContent = sv ? (sv[1] != null ? Math.floor(sv[1] * 100) + " %" : sv[0].replace(tt("Split stems: {0}", ""), "")) : "";
  for (const e of document.querySelectorAll("#gs-bin [data-clip]")) gBusyMark(e, gBusy(gClip(e.dataset.clip)));
  const stage = $("#gs-stage");
  if (stage) {   // the preview says when a clip under the playhead is being regenerated
    const hot = G.doc.clips.filter(c => c.gen && G.t >= c.start - GEPS && G.t < c.start + c.dur).map(c => [c, gState(c)]).filter(x => x[1] && x[1][2] === "run");
    const pick = hot.find(x => G.sel.has(x[0].id)) || hot[0], txt = pick ? gName(pick[0]) + ": " + pick[1][0] + (pick[1][1] != null ? " " + Math.floor(pick[1][1] * 100) + " %" : "") : "";
    if ((stage.dataset.busy || "") !== txt) stage.dataset.busy = txt;
    stage.classList.toggle("busy-run", !!pick && pick[1][1] != null);
  }
  const x = G.exportJob && gJob(G.exportJob), xb = $("#gs-export");
  if (xb && x && x.status === "running") xb.textContent = "Export " + Math.floor((x.progress || 0) * 100) + " %";
  gsGoState();
}

/* ---------------------------------------------------------------- Resize areas by dragging
   Library panel, properties and timeline have a divider to drag. The sizes apply to this browser (localStorage "gs_sizes"), not to the project. */
const GSIZE = {bin: ["--gs-binw", 150, 620], insp: ["--gs-inspw", 280, 760], tl: ["--gs-tlh", 130, 4000]};
function gSizes() { try { const s = JSON.parse(localStorage.getItem("gs_sizes") || "{}"); return s && typeof s === "object" ? s : {}; } catch (e) { return {}; } }
function gSizeApply() {
  const root = $("#gs"), s = gSizes(); if (!root) return;
  for (const k in GSIZE) { const v = +s[k]; if (v > 0) root.style.setProperty(GSIZE[k][0], Math.round(v) + "px"); else root.style.removeProperty(GSIZE[k][0]); }
}
function gSizeSave(k, v) { const s = gSizes(); if (v == null) delete s[k]; else s[k] = Math.round(v); try { localStorage.setItem("gs_sizes", JSON.stringify(s)); } catch (e) {} gSizeApply(); }
function gSplit(k, cls, title) {
  const h = el("div", {class: "gs-split " + cls, title, role: "separator"});
  h.addEventListener("dblclick", () => gSizeSave(k, null));
  h.addEventListener("pointerdown", e => {
    if (e.button !== 0) return; e.preventDefault();
    const root = $("#gs"), main = root.querySelector(".gs-main"), bin = $("#gs-bin"), insp = root.querySelector(".gs-insp"), tl = root.querySelector(".gs-tl"), [prop, lo, hi] = GSIZE[k], horiz = k === "tl";
    const box = (k === "bin" ? bin : k === "insp" ? insp : tl).getBoundingClientRect(), size0 = horiz ? box.height : box.width, p0 = horiz ? e.clientY : e.clientX, dir = k === "bin" ? 1 : -1;
    // the preview always keeps some room: 320 px width, 190 px height above the timeline
    const max = Math.max(lo, Math.min(hi, horiz ? root.clientHeight - 190 : Math.min(main.clientWidth - (k === "bin" ? insp : bin).getBoundingClientRect().width - 320, window.innerWidth * (k === "bin" ? 0.34 : 0.44))));
    let v = size0, moved = false; const body = document.body, mark = horiz ? "gs-sizing-h" : "gs-sizing-c";
    const move = ev => { const d = (horiz ? ev.clientY : ev.clientX) - p0; if (!moved && Math.abs(d) < 2) return; moved = true; v = Math.max(lo, Math.min(max, size0 + dir * d)); root.style.setProperty(prop, Math.round(v) + "px"); };
    const up = () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); window.removeEventListener("pointercancel", up); body.classList.remove(mark); h.classList.remove("on"); if (moved) gSizeSave(k, v); };
    body.classList.add(mark); h.classList.add("on");
    window.addEventListener("pointermove", move); window.addEventListener("pointerup", up); window.addEventListener("pointercancel", up);
  });
  return h;
}
/* Reorder tracks: drag the track header up or down. Video tracks stay among themselves (top = front of the picture), audio tracks too. */
function gTrackDown(e, tr) {
  if (e.button !== 0 || e.target.closest("button")) return;
  const lanes = $("#gs-lanes"), sc = $("#gs-scroll"), row = e.currentTarget.closest(".gs-row"), x0 = e.clientX, y0 = e.clientY; let on = false, to = null;
  const rows = () => [...lanes.children].map(r => { const l = r.querySelector(".gs-lane"); return {r, id: l.dataset.id, kind: l.dataset.kind}; }).filter(x => x.kind === tr.kind);
  const clear = () => { for (const r of lanes.children) r.classList.remove("drop-a", "drop-b"); };
  const move = ev => {
    if (!on) {
      const dy = Math.abs(ev.clientY - y0); if (dy < 6 || dy < Math.abs(ev.clientX - x0)) return;
      on = true; if (document.activeElement && document.activeElement !== document.body) document.activeElement.blur();
      document.body.classList.add("gs-dragging"); row.classList.add("lift");
    }
    ev.preventDefault();
    const sr = sc.getBoundingClientRect(); if (ev.clientY < sr.top + 46) sc.scrollTop -= 12; else if (ev.clientY > sr.bottom - 20) sc.scrollTop += 12;
    const list = rows(), from = list.findIndex(x => x.id === tr.id); let idx = list.length;
    for (let i = 0; i < list.length; i++) { const b = list[i].r.getBoundingClientRect(); if (ev.clientY < b.top + b.height / 2) { idx = i; break; } }
    clear(); to = idx === from || idx === from + 1 ? null : idx; if (to == null) return;
    if (idx < list.length) list[idx].r.classList.add("drop-a"); else list[list.length - 1].r.classList.add("drop-b");
  };
  const up = () => {
    window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); window.removeEventListener("pointercancel", up);
    if (!on) return; document.body.classList.remove("gs-dragging"); row.classList.remove("lift"); clear(); if (to == null) return;
    const at = to; gCommit(d => {
      const same = d.tracks.filter(t => t.kind === tr.kind), from = same.findIndex(t => t.id === tr.id); if (from < 0) return;
      const [it] = same.splice(from, 1); same.splice(at > from ? at - 1 : at, 0, it);
      let i = 0; d.tracks = d.tracks.map(t => t.kind === tr.kind ? same[i++] : t);
    });
  };
  window.addEventListener("pointermove", move); window.addEventListener("pointerup", up); window.addEventListener("pointercancel", up);
}

/* ---------------------------------------------------------------- Layout */
function gsRender() {
  const root = $("#gs"); if (!root || !G.on) return;
  if (!G.doc) { root.dataset.doc = ""; return gsListView(root); }
  if (root.dataset.doc !== G.doc.id) {
    root.dataset.doc = G.doc.id;
    root.replaceChildren(
      el("div", {class: "gs-bar", id: "gs-bar"}),
      el("div", {class: "gs-main"},
        el("aside", {class: "gs-bin", id: "gs-bin"}),
        el("div", {class: "gs-view", id: "gs-view"}, el("div", {class: "gs-stagewrap", id: "gs-stagewrap"}, el("div", {class: "gs-stage", id: "gs-stage"}, el("div", {class: "gs-selbox", id: "gs-selbox", hidden: true}, el("i", {class: "gs-selh"})))), el("div", {class: "gs-transport", id: "gs-transport"})),
        el("aside", {class: "gs-insp"}, el("div", {class: "gs-insphead", id: "gs-insphead"}), el("div", {class: "form gs-inspbody", id: "gs-insp"}), el("div", {class: "go", id: "gs-go"})),
        gSplit("bin", "c l", tt("Drag to make the library wider or narrower. Double-click for the default width.")), gSplit("insp", "c r", tt("Drag to make the properties wider or narrower. Double-click for the default width."))),
      el("div", {class: "gs-tl"}, gSplit("tl", "h", tt("Drag to make the timeline taller or shorter. Double-click for the default height.")), el("div", {class: "gs-tools", id: "gs-tools"}),
        el("div", {class: "gs-scroll", id: "gs-scroll"}, el("div", {class: "gs-inner", id: "gs-inner"},
          el("div", {class: "gs-row gs-rulerrow"}, el("div", {class: "gs-head gs-corner", id: "gs-corner"}), el("div", {class: "gs-ruler", id: "gs-ruler"})),
          el("div", {id: "gs-lanes"}), el("div", {class: "gs-ph", id: "gs-ph"}, el("i", {})), el("div", {class: "gs-snapline", id: "gs-snapline", hidden: true})))));
    gSizeApply(); gFontsLoad().then(() => { if (G.on && G.doc) { gsInsp(); gFrame(); } });
    const sc = $("#gs-scroll");
    sc.addEventListener("pointerdown", gDown);
    sc.addEventListener("wheel", e => { if (!(e.ctrlKey || e.metaKey)) return; e.preventDefault(); gZoom(G.zoom * (e.deltaY < 0 ? 1.15 : 1 / 1.15), e.clientX); }, {passive: false});
    sc.addEventListener("dragover", e => { if ([...e.dataTransfer.types].some(t => t === "Files" || t === "application/x-gen-file")) { e.preventDefault(); e.dataTransfer.dropEffect = "copy"; gDropMark(gDropTarget(e)); } });
    sc.addEventListener("dragleave", e => { if (!sc.contains(e.relatedTarget)) gDropMark(null); });
    sc.addEventListener("drop", gDrop);
    sc.addEventListener("dblclick", e => { const ce = e.target.closest(".gs-clip"); if (ce) { const c = gClip(ce.dataset.id); if (c) gSeek(Math.max(c.start, Math.min(G.t, c.start + c.dur - 0.01))); } });
    new ResizeObserver(gStageFit).observe($("#gs-stagewrap"));
    $("#gs-stage").addEventListener("pointerdown", gStageDown);
  }
  gsBar(); gsBin(); gsTools(); gsTimeline(); gsTransport(); gsInsp(); gStageFit();
}
function gsListView(root) {
  const fmtDate = t => t ? new Date(t * 1000).toLocaleString(LOCALE, {day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit"}) : "";
  root.replaceChildren(el("div", {class: "gs-home"},
    el("div", {class: "gs-hero"}, el("h1", {}, "Studio"), el("p", {}, tt("Plan scenes, generate images, videos and music right in the timeline, cut it all together and export the finished film."))),
    el("div", {class: "gs-newrow"}, el("span", {}, tt("New project")), GFORMATS.map(([k, l]) => el("button", {class: "gs-fmt", onclick: () => gsNew(k)}, el("i", {style: "aspect-ratio:" + k.replace(":", "/")}), l))),
    el("div", {class: "gs-projects"}, (G.list || []).length ? G.list.map(p => el("div", {class: "gs-proj", onclick: () => gsOpen(p.id).catch(e => toast(e.message, true))},
      el("div", {class: "pic"}, p.thumb ? (p.thumb.type === "video" ? el("video", {src: p.thumb.url + "#t=0.1", muted: true, preload: "metadata"}) : el("img", {src: p.thumb.url, loading: "lazy"})) : el("span", {}, tt("empty"))),
      el("div", {class: "inf"}, el("b", {}, p.name), el("small", {}, gClock(p.duration, false) + " min  ·  " + p.width + " × " + p.height + "  ·  " + fmtDate(p.updated))),
      el("button", {class: "del", title: tt("Delete project. The generated media stay in the history."), onclick: async e => { e.stopPropagation(); if (!confirm(tt("Delete project “{0}”? Its images, videos and songs stay in the history.", p.name))) return; try { await api("/api/studio/projects/" + p.id + "/delete", {}); G.list = G.list.filter(x => x.id !== p.id); gsRender(); } catch (er) { toast(er.message, true); } }}, tt("Delete"))))
      : el("div", {class: "gs-none"}, G.list ? tt("No project yet. Pick a format above to get started.") : tt("Loading ...")))));
}
/* Full screen preview: picture and control bar fill the whole window right away. If the browser also allows real full screen, they fill the
   display; if it refuses (embedded views do), they stay at window size. The bar hides while the mouse is idle. */
const gFullEl = () => document.fullscreenElement || document.webkitFullscreenElement || null;
const gIsFull = () => { const v = $("#gs-view"); return !!v && v.classList.contains("full"); };
let gFullTimer = 0, gFullReal = false;
function gFullWake() { const v = $("#gs-view"); if (!v) return; v.classList.remove("idle"); clearTimeout(gFullTimer); if (gIsFull()) gFullTimer = setTimeout(() => { if (gIsFull()) v.classList.add("idle"); }, 2500); }
function gFullSet(on) {
  const v = $("#gs-view"); if (!v) return;
  v.classList.toggle("full", !!on); v.classList.remove("idle"); clearTimeout(gFullTimer);
  v.removeEventListener("pointermove", gFullWake); v.removeEventListener("pointerdown", gFullWake);
  if (on) { v.addEventListener("pointermove", gFullWake); v.addEventListener("pointerdown", gFullWake); gFullWake(); }
  if (G.on && G.doc) { gsTransport(); gStageFit(); }
}
function gFull() {
  const v = $("#gs-view"); if (!v) return;
  if (gIsFull()) { if (gFullEl()) { try { (document.exitFullscreen || document.webkitExitFullscreen).call(document); } catch (e) {} } gFullReal = false; gFullSet(false); return; }
  gFullSet(true);
  const req = v.requestFullscreen || v.webkitRequestFullscreen;
  if (req) { try { const r = req.call(v); if (r && r.catch) r.catch(() => {}); } catch (e) {} }
}
function gFullChange() {       // entered real full screen or left it (for example with Escape)
  if (gFullEl() && gFullEl() === $("#gs-view")) { gFullReal = true; if (G.on && G.doc) gStageFit(); }
  else if (gFullReal) { gFullReal = false; gFullSet(false); }
}
document.addEventListener("fullscreenchange", gFullChange); document.addEventListener("webkitfullscreenchange", gFullChange);
const GS_FULL_ICON = ['<path d="M2.5 6V3.2a.7.7 0 0 1 .7-.7H6M10 2.5h2.8a.7.7 0 0 1 .7.7V6M13.5 10v2.8a.7.7 0 0 1-.7.7H10M6 13.5H3.2a.7.7 0 0 1-.7-.7V10"/>',
  '<path d="M6 2.5v2.8a.7.7 0 0 1-.7.7H2.5M13.5 6h-2.8a.7.7 0 0 1-.7-.7V2.5M10 13.5v-2.8a.7.7 0 0 1 .7-.7h2.8M2.5 10h2.8a.7.7 0 0 1 .7.7v2.8"/>'];
function gStageFit() {
  const wrap = $("#gs-stagewrap"), stage = $("#gs-stage"); if (!wrap || !G.doc) return;
  const pad = gIsFull() ? 0 : 24, ar = G.doc.width / G.doc.height, W = wrap.clientWidth - pad, H = wrap.clientHeight - pad, w = Math.max(40, Math.min(W, H * ar));
  stage.style.width = w + "px"; stage.style.height = w / ar + "px"; gFrame();
}

/* ---------------------------------------------------------------- Timeline */
function gZoom(z, anchorX) {
  const sc = $("#gs-scroll"), r = $("#gs-ruler").getBoundingClientRect(), ax = anchorX == null ? sc.getBoundingClientRect().left + GHEAD + (sc.clientWidth - GHEAD) / 2 : anchorX, t = Math.max(0, (ax - r.left) / G.zoom);
  G.zoom = Math.max(6, Math.min(400, z)); gsTimeline(); sc.scrollLeft = t * G.zoom - (ax - sc.getBoundingClientRect().left - GHEAD); gsTools();
}
function gZoomFit() { const sc = $("#gs-scroll"); G.zoom = Math.max(6, Math.min(400, (sc.clientWidth - GHEAD - 40) / Math.max(4, gTotal()))); gsTimeline(); sc.scrollLeft = 0; gsTools(); }
const gTimeAt = x => Math.max(0, (x - $("#gs-ruler").getBoundingClientRect().left) / G.zoom);
function gsTimeline() {
  const lanes = $("#gs-lanes"); if (!lanes || !G.doc) return;
  const sc = $("#gs-scroll"), W = Math.max((gTotal() + 20) * G.zoom, sc.clientWidth - GHEAD);
  $("#gs-inner").style.width = GHEAD + W + "px";
  // ruler
  const step = [0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300].find(s => s * G.zoom >= 74) || 600, ruler = $("#gs-ruler"), marks = [];
  for (let t = 0; t * G.zoom < W; t += step) marks.push(el("span", {style: "left:" + t * G.zoom + "px"}, gClock(t, step < 1).replace(/\.(\d)0$/, ".$1")));
  ruler.style.width = W + "px"; ruler.style.backgroundSize = step / (step >= 10 ? 5 : step === 5 ? 5 : 4) * G.zoom + "px 100%"; ruler.replaceChildren(...marks);
  $("#gs-corner").replaceChildren(el("button", {class: "mini", title: tt("New video track (sits on top of the others)"), onclick: () => gCommit(d => gAddTrack(d, "video"))}, tt("+ Video")), el("button", {class: "mini", title: tt("New audio track"), onclick: () => gCommit(d => gAddTrack(d, "audio"))}, tt("+ Audio")));
  lanes.replaceChildren(...G.doc.tracks.map(tr => {
    const clips = G.doc.clips.filter(c => c.track === tr.id), empty = !clips.length;
    const name = el("input", {class: "nm", value: gNamed(tr.name), spellcheck: "false", title: tt("Track name"), onchange: e => gCommit(() => { tr.name = e.target.value.slice(0, 40) || tr.name; }, {keep: true})});
    return el("div", {class: "gs-row"},
      el("div", {class: "gs-head k-" + tr.kind + (tr.mute ? " muted" : "") + (tr.hidden ? " hid" : ""), onpointerdown: e => gTrackDown(e, tr)}, el("i", {class: "kd", title: tt("Drag the track up or down to change the order.{0}", tr.kind === "video" ? tt(" The upper video track is in front in the picture.") : "")}, tr.kind === "video" ? tt("V##track") : tt("A##track")), name,
        tr.kind === "video" && el("button", {class: "tg" + (tr.hidden ? " on" : ""), title: tr.hidden ? tt("Show track again") : tt("Hide the picture of this track"), onclick: () => gCommit(() => { tr.hidden = !tr.hidden; }, {keep: true})}, tt("Off")),
        el("button", {class: "tg" + (tr.mute ? " on" : ""), title: tr.mute ? tt("Unmute this track") : tt("Mute this track"), onclick: () => gCommit(() => { tr.mute = !tr.mute; }, {keep: true})}, tt("Mute")),
        empty && G.doc.tracks.filter(t => t.kind === tr.kind).length > 1 && el("button", {class: "tg x", title: tt("Remove empty track"), onclick: () => gCommit(d => { d.tracks = d.tracks.filter(t => t.id !== tr.id); })}, "×")),
      el("div", {class: "gs-lane k-" + tr.kind + (tr.hidden ? " hid" : "") + (tr.mute ? " muted" : ""), "data-id": tr.id, "data-kind": tr.kind, style: "width:" + W + "px;height:" + GLANE[tr.kind] + "px"}, clips.map(gClipEl)));
  }));
  gPlayhead(); gDecor(); gsTick();
}
function gClipEl(c) {
  const st2 = gState(c), ph = c.gen && !c.src, p = (c.gen && c.gen.params) || {};
  const e = el("div", {class: "gs-clip t-" + c.type + (G.sel.has(c.id) ? " sel" : "") + (c.gen || c.stems ? " gen" : "") + (ph ? " ph" : "") + (gv(c, "mute") ? " mute" : ""), "data-id": c.id, "data-busy": gBusy(c) || null,
    style: "left:" + c.start * G.zoom + "px;width:" + Math.max(3, c.dur * G.zoom) + "px", title: gName(c) + "  ·  " + dec(c.dur.toFixed(2)) + " s"});
  const media = c.type === "text" ? null : c.src;
  if (media && (media.type === "video" || media.type === "audio")) e.append(el("canvas", {class: "deco"}));
  else if (media && media.type === "image") e.append(el("div", {class: "deco img", style: "background-image:url('" + media.url + "')"}));
  if (c.type === "scene") {
    const slot = (k, cls) => { const f = (p[k] || [])[0]; return f ? el("span", {class: "slot " + cls, style: "background-image:url('" + f.url + "')", title: k === "first" ? tt("Start image") : tt("End image")}) : null; };
    if (ph) e.append(...[slot("first", "a"), slot("last", "z")].filter(Boolean));
  }
  e.append(el("div", {class: "tx"}, el("b", {}, (c.type === "text" ? "T  " : "") + gName(c)), ph && p.prompt ? el("small", {}, p.prompt) : null));
  const fi = c.in && c.in.type && c.in.type !== "none" ? Math.min(c.in.dur || 0.5, c.dur / 2) : gKind(c.type) === "audio" ? gv(c, "afIn") : 0, fo = c.out && c.out.type && c.out.type !== "none" ? Math.min(c.out.dur || 0.5, c.dur / 2) : gKind(c.type) === "audio" ? gv(c, "afOut") : 0;
  if (fi > 0) e.append(el("i", {class: "fade in", style: "width:" + fi * G.zoom + "px"}));
  if (fo > 0) e.append(el("i", {class: "fade out", style: "width:" + fo * G.zoom + "px"}));
  if (c.gen || c.stems) e.append(el("span", {class: "badge", hidden: !st2, "data-k": st2 ? st2[2] : ""}, st2 ? st2[0] : ""), el("i", {class: "prog"}));
  e.append(el("i", {class: "gs-h l"}), el("i", {class: "gs-h r"}));
  return e;
}
function gStrip(url, dur) {
  const key = url; let s = G.strips.get(key);
  if (!s) { s = {img: new Image(), ok: false, n: Math.min(40, Math.max(1, Math.round(dur)))}; s.img.onload = () => { s.ok = true; gDecor(); }; s.img.src = url.replace("/files/", "/strip/"); G.strips.set(key, s); }
  return s;
}
/* Draw filmstrips and waveforms into the clips */
function gDecor() {
  const css = getComputedStyle(document.documentElement);
  for (const e of document.querySelectorAll("#gs-lanes .gs-clip")) {
    const cv = e.querySelector("canvas.deco"), c = gClip(e.dataset.id); if (!cv || !c || !c.src) continue;
    const w = Math.min(8000, Math.max(3, Math.round(c.dur * G.zoom))), h = GLANE[gKind(c.type)] - 6, sp = gv(c, "speed"), off = gv(c, "off"), dur = c.src.dur || c.dur;
    cv.width = w; cv.height = h; const g = cv.getContext("2d");
    if (c.src.type === "video" && c.type !== "audio") {
      const s = gStrip(c.src.url, dur); if (!s.ok) continue;
      const tw0 = s.img.naturalWidth / s.n, th0 = s.img.naturalHeight, tw = h * tw0 / th0;
      for (let x = 0; x < w; x += tw) { const t = off + (x + tw / 2) / G.zoom * sp, i = Math.max(0, Math.min(s.n - 1, Math.floor(t / dur * s.n))); g.drawImage(s.img, i * tw0, 0, tw0, th0, x, 0, tw, h); }
    } else {
      peaks(c.src.url, 2400).then(r => {
        if (cv.width !== w) return;
        const pk = r.peaks, n = pk.length, d = r.duration || dur; g.clearRect(0, 0, w, h); g.fillStyle = css.getPropertyValue(gv(c, "mute") ? "--dim" : "--gs-audio").trim() || "#5fe0b0";
        for (let x = 0; x < w; x++) { const a = Math.floor((off + x / G.zoom * sp) / d * n), b = Math.max(a + 1, Math.floor((off + (x + 1) / G.zoom * sp) / d * n)); let m = 0; for (let k = a; k < b && k < n; k++) if (pk[k] > m) m = pk[k]; const bh = Math.max(1, Math.pow(m, 0.8) * (h - 16)); g.fillRect(x, 14 + (h - 16 - bh) / 2, 1, bh); }
      }).catch(() => {});
    }
  }
}
function gPlayhead() { const p = $("#gs-ph"); if (p) p.style.transform = "translateX(" + (GHEAD + G.t * G.zoom) + "px)"; const tc = $("#gs-tc"); if (tc) tc.textContent = gClock(G.t) + "  /  " + gClock(gTotal()); }
function gsSel(ids, cast) {
  const was = G.castSel; G.castSel = cast || null; if (was !== G.castSel && G.bin === "cast") setTimeout(gsBin);
  G.sel = new Set(ids);
  for (const e of document.querySelectorAll("#gs-lanes .gs-clip")) e.classList.toggle("sel", G.sel.has(e.dataset.id));
  let first = null; for (const e of document.querySelectorAll("#gs-bin [data-clip]")) { const on = G.sel.has(e.dataset.clip); e.classList.toggle("sel", on); if (on && !first) first = e; }
  if (first && first.scrollIntoView) first.scrollIntoView({block: "nearest"});   // the library panel shows what belongs to the selected clip
  gsInsp(); gsTools(); gSelBox();
}

/* ---------------------------------------------------------------- Mouse in the timeline: playhead, moving, dragging the length */
function gSnapper(ignore) {
  const pts = [0, G.t]; for (const c of G.doc.clips) if (!ignore.includes(c.id)) pts.push(c.start, c.start + c.dur);
  const line = $("#gs-snapline");
  return {fix(t) { if (!G.snap) return [t, false]; let best = null; for (const p of pts) if (Math.abs(p - t) * G.zoom <= 8 && (best == null || Math.abs(p - t) < Math.abs(best - t))) best = p; return best == null ? [t, false] : [best, true]; },
    show(t) { line.hidden = t == null; if (t != null) line.style.transform = "translateX(" + (GHEAD + t * G.zoom) + "px)"; }};
}
function gDrag(e, move, up) {
  const m = ev => move(ev), u = ev => { window.removeEventListener("pointermove", m); window.removeEventListener("pointerup", u); window.removeEventListener("pointercancel", u); document.body.classList.remove("gs-dragging"); up(ev); };
  window.addEventListener("pointermove", m); window.addEventListener("pointerup", u); window.addEventListener("pointercancel", u); e.preventDefault();
}
function gDown(e) {
  if (e.button !== 0 || e.target.closest(".gs-head")) return;
  const ce = e.target.closest(".gs-clip"), h = e.target.closest(".gs-h");
  if (!ce) {   // empty area or ruler: set the playhead and drag it along
    if (!e.target.closest(".gs-ruler") && G.sel.size) gsSel([]);
    const was = G.playing; if (was) gPause();
    gSeek(gTimeAt(e.clientX)); gDrag(e, ev => gSeek(gSnapper([]).fix(gTimeAt(ev.clientX))[0]), () => { if (was) gPlay(); });
    return;
  }
  const c = gClip(ce.dataset.id); if (!c) return;
  if (e.shiftKey || e.metaKey || e.ctrlKey) { const s = new Set(G.sel); s.has(c.id) ? s.delete(c.id) : s.add(c.id); return gsSel([...s]); }
  const multi = G.sel.has(c.id) && G.sel.size > 1;
  if (!G.sel.has(c.id)) gsSel([c.id]);
  if (h) return gTrim(e, c, h.classList.contains("l"));
  gMove(e, c, multi);
}
function gMove(e, c, multi) {
  const x0 = e.clientX, y0 = e.clientY; let moving = false, d = 0, track = c.track, copy = false;
  const items = gSel().map(k => ({c: k, start: k.start})), ids = items.map(i => i.c.id), snap = gSnapper(ids), minStart = Math.min(...items.map(i => i.start));
  const els = new Map(items.map(i => [i.c.id, document.querySelector('#gs-lanes .gs-clip[data-id="' + i.c.id + '"]')]));
  gDrag(e, ev => {
    if (!moving && Math.hypot(ev.clientX - x0, ev.clientY - y0) < 4) return;
    moving = true; copy = ev.altKey; document.body.classList.add("gs-dragging");
    d = Math.max(-minStart, (ev.clientX - x0) / G.zoom);
    const [a, sa] = snap.fix(c.start + d), [b, sb] = snap.fix(c.start + c.dur + d);
    if (sa) d = a - c.start; else if (sb) d = b - c.start - c.dur;
    snap.show(sa ? a : sb ? b : null);
    if (items.length === 1) { const lane = (document.elementFromPoint(ev.clientX, ev.clientY) || document.body).closest(".gs-lane"); if (lane && lane.dataset.kind === gKind(c.type)) track = lane.dataset.id; }
    for (const i of items) { const x = els.get(i.c.id); if (!x) continue; x.style.left = (i.start + d) * G.zoom + "px"; if (items.length === 1) { const lane = document.querySelector('.gs-lane[data-id="' + track + '"]'); if (lane && x.parentNode !== lane) lane.append(x); } }
  }, () => {
    snap.show(null);
    if (!moving) { if (multi) gsSel([c.id]); return; }
    if (Math.abs(d) < 0.001 && track === c.track && !copy) return gsTimeline();
    gCommit(doc => {
      let list = items.map(i => i.c);
      if (copy) { list = list.map(k => { const n = JSON.parse(JSON.stringify(k)); n.id = gid(); if (n.gen) { n.gen.job = null; if (n.gen.status === "running" || n.gen.status === "waiting") n.gen.status = ""; } doc.clips.push(n); return n; }); G.sel = new Set(list.map(k => k.id)); }
      const open = list.map(k => k.id);
      for (const k of list.slice().sort((a, b) => d > 0 ? b.start - a.start : a.start - b.start)) {
        const tr = items.length === 1 ? track : k.track, want = k.start + d;
        k.track = tr; k.start = r3(gFreeStart(doc, tr, want, k.dur, copy ? [k.id] : open)); k.xf = 0;
        if (!copy) open.splice(open.indexOf(k.id), 1);
      }
    });
  });
}
function gTrim(e, c, left) {
  const s0 = c.start, d0 = c.dur, e0 = s0 + d0, off0 = gv(c, "off"), sp = gv(c, "speed"), x0 = e.clientX;
  const row = G.doc.clips.filter(k => k.track === c.track && k.id !== c.id), hasLen = c.src && (c.src.type === "video" || c.src.type === "audio") && c.src.dur;
  const prev = row.filter(k => k.start <= s0 + GEPS), next = row.filter(k => k.start > s0 + GEPS);
  const lo = gv(c, "xf") > 0 ? s0 : Math.max(0, ...prev.map(k => k.start + k.dur), hasLen ? s0 - off0 / sp : 0);
  const hi = Math.min(Infinity, ...next.map(k => k.start + gv(k, "xf")), hasLen ? s0 + (c.src.dur - off0) / sp : Infinity);
  const elc = document.querySelector('#gs-lanes .gs-clip[data-id="' + c.id + '"]'), snap = gSnapper([c.id]); let ns = s0, ne = e0, moved = false;
  gDrag(e, ev => {
    const dt = (ev.clientX - x0) / G.zoom; moved = moved || Math.abs(ev.clientX - x0) > 2; document.body.classList.add("gs-dragging");
    if (left) { let [t, s] = snap.fix(s0 + dt); ns = Math.max(lo, Math.min(e0 - 0.1, t)); snap.show(s && ns === t ? t : null); }
    else { let [t, s] = snap.fix(e0 + dt); ne = Math.min(hi, Math.max(s0 + 0.1, t)); snap.show(s && ne === t ? t : null); }
    elc.style.left = ns * G.zoom + "px"; elc.style.width = (ne - ns) * G.zoom + "px"; elc.title = dec((ne - ns).toFixed(2)) + " s";
    const b = elc.querySelector(".tx b"); if (b) b.dataset.len = dec((ne - ns).toFixed(1)) + " s";
  }, () => {
    snap.show(null); if (!moved) return;
    gCommit(() => {
      c.start = r3(ns); c.dur = r3(ne - ns); if (hasLen && left) c.off = r3(off0 + (ns - s0) * sp);
      if (c.gen && !c.src && c.gen.params && (c.gen.mode === "video" || c.gen.mode === "music")) c.gen.params.seconds = gSeconds(c, c.dur);
    });
  });
}
/* Length of a placeholder as a seconds value for generating: whole seconds within the model's limits */
function gSeconds(c, dur) {
  if (c.gen.mode === "music") return Math.max(20, Math.min(360, Math.round(dur / 10) * 10));
  const m = st.meta && (st.meta.video || []).find(x => x.key === c.gen.params.model);
  return Math.max(2, Math.min(m && m.h3 ? 15 : 20, Math.round(dur)));
}
/* Replace: a medium dragged onto a clip of the same kind swaps only its file. Position, track, audio, look and fades stay.
   While dragging, the content cannot be read, only the kind: for library tiles the drag start remembers it, for a file from your computer
   it is in the MIME type. With the Alt key held, it is inserted as before. */
document.addEventListener("dragstart", e => { let s = ""; try { s = e.dataTransfer.getData("application/x-gen-file"); } catch (er) {} G.dragType = s ? JSON.parse(s).type : null; });
document.addEventListener("dragend", () => { G.dragType = null; gDropMark(null); });
function gDragType(e) {
  const dt = e.dataTransfer;
  if ([...dt.types].includes("application/x-gen-file")) return G.dragType || null;
  const it = [...(dt.items || [])].filter(i => i.kind === "file"), m = it.length === 1 ? /^(video|image|audio)\//.exec(it[0].type || "") : null;
  return m ? m[1] : null;
}
const gCanReplace = (c, type) => !!c && !gBusy(c) && (type === "video" ? c.type === "video" || c.type === "scene" : (type === "image" || type === "audio") && c.type === type);
function gDropTarget(e) {
  if (e.altKey || !G.doc) return null;
  const ce = e.target.closest && e.target.closest(".gs-clip"), c = ce && gClip(ce.dataset.id);
  return c && gCanReplace(c, gDragType(e)) ? ce : null;
}
function gDropMark(ce) { for (const x of document.querySelectorAll("#gs-lanes .gs-clip.swap")) if (x !== ce) x.classList.remove("swap"); if (ce) ce.classList.add("swap"); }      // not "drop": that is the name of the file fields in the forms
async function gReplace(id, f, o = {}) {
  if (f.type !== "image" && f.dur == null) { try { f = Object.assign({}, f, await api("/api/probe?token=" + encodeURIComponent(f.token))); } catch (e) { return toast(e.message, true), null; } }
  const c = G.doc && gClip(id);
  if (!c || !gCanReplace(c, f.type)) return gAddMedia(f, o);      // the clip is gone by now or the file turned out to be something else: insert as usual
  const name = gName(c), was = c.dur, stems = c.stems && c.stems.status === "done";
  gCommit(() => {
    const old = c.src, sp = gv(c, "speed");
    c.src = gSrc(f);
    if (c.type !== "scene" && (!c.name || (old && c.name === old.name))) c.name = f.name;
    delete c.stems;
    if (c.gen) c.gen.takes = (c.gen.takes || []).filter(t => t.file && t.file.token !== f.token).concat([{job: "drop:" + f.token, file: c.src}]).slice(-12);     // goes to the earlier versions, so the way back stays open
    if (f.type !== "image" && f.dur) {       // same excerpt, as far as the new file reaches; if it is too short, the clip gets shorter and leaves a gap behind it
      const have = f.dur / sp; let off = old ? gv(c, "off") : 0;
      if (off / sp + c.dur > have + 0.02) off = Math.max(0, (have - c.dur) * sp);
      c.off = r3(off);
      if (c.dur > have - off / sp + 0.02) c.dur = r3(Math.max(0.05, have - off / sp));
    }
    G.sel = new Set([id]);
  });
  const sec = v => dec(v.toFixed(2)) + " s";
  toast(tt("Replaced “{0}”.{1}{2}", name, c.dur < was - 0.005 ? tt(" The new file is shorter: the clip is now {0} long instead of {1}.", sec(c.dur), sec(was)) : "", stems ? tt(" The split stems still belong to the old file.") : ""), false, [tt("Undo"), () => gUndo()]);
  return c;
}
async function gDrop(e) {
  e.preventDefault();
  const rep = gDropTarget(e), repId = rep && rep.dataset.id; gDropMark(null);
  const t = gTimeAt(e.clientX), lane = e.target.closest(".gs-lane"), own = e.dataTransfer.getData("application/x-gen-file"), place = {start: t, track: lane && lane.dataset.id};
  if (own) return repId ? gReplace(repId, JSON.parse(own), place) : gAddMedia(JSON.parse(own), place);
  const files = [...e.dataTransfer.files];
  if (repId && files.length === 1) { const up = await gUpload(files[0]); return up && gReplace(repId, up, place); }
  let at = t;
  for (const f of files) { const up = await gUpload(f); if (up) { const c = await gAddMedia(up, {start: at, track: lane && lane.dataset.id}); if (c) at = c.start + c.dur; } }
}
async function gUpload(file) {
  if (!/^(image|video|audio)\//.test(file.type) && !/\.(wav|mp3|flac|m4a|ogg|aac|mp4|mov|webm|mkv|png|jpe?g|webp)$/i.test(file.name)) { toast(tt("{0}: This file type does not work here.", file.name), true); return null; }
  G.uploading++; gsBin();
  try { const up = await upload(file, () => {}); (G.doc.media = G.doc.media || []).unshift(gSrc(up)); gDirty(); return up; }
  catch (er) { toast(file.name + ": " + er.message, true); return null; }
  finally { G.uploading--; gsBin(); }
}
/* Place a medium as a clip in the timeline: at the requested spot, otherwise at the playhead, always into a free gap */
async function gAddMedia(f, o = {}) {
  if (f.type !== "image" && f.dur == null) { try { f = Object.assign({}, f, await api("/api/probe?token=" + encodeURIComponent(f.token))); } catch (e) { return toast(e.message, true), null; } }
  const type = f.type, dur = type === "image" ? 5 : Math.max(0.1, f.dur || 5); let made = null;
  gCommit(doc => {
    const start = o.start ?? G.t, tr = gPickTrack(doc, type, start, dur, o.track);
    made = {id: gid(), type, name: f.name, src: gSrc(f), track: tr.id, dur: r3(dur), start: r3(gFreeStart(doc, tr.id, start, dur))};
    if (type === "image" && tr !== doc.tracks.filter(t => t.kind === "video").slice(-1)[0]) Object.assign(made, {scale: 0.3});    // smaller as an overlay (logo), full frame on the main track
    doc.clips.push(made); G.sel = new Set([made.id]);
  });
  return made;
}

/* ---------------------------------------------------------------- Preview: layers of video, image and text elements, in sync with the timeline */
function gGain(m) {
  try {
    audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)(); const g = audioCtx.createGain(), src = audioCtx.createMediaElementSource(m);
    // equalizer: source, two high-passes, ten peaking filters, two low-passes, level. The nodes are always there, gEqSet only sets their values.
    const mk = (type, f) => { const b = audioCtx.createBiquadFilter(); b.type = type; b.frequency.value = f; return b; };
    g.eq = {hp: [mk("allpass", 100), mk("allpass", 100)], bands: EQ_BANDS.map(f => { const b = mk("peaking", f); b.Q.value = EQ_Q; b.gain.value = 0; return b; }), lp: [mk("allpass", 8000), mk("allpass", 8000)], key: ""};
    [...g.eq.hp, ...g.eq.bands, ...g.eq.lp, g].reduce((a, b) => (a.connect(b), b), src); g.connect(audioCtx.destination); g.src = src; return g;
  } catch (e) { return null; }
}
function gEqSet(gain, c) {
  const q = gain && gain.eq; if (!q) return;
  const e = gEq(c), key = e ? e.g.join(",") + "|" + e.lo + "|" + e.hi : ""; if (q.key === key) return; q.key = key;
  const cut = (nodes, type, f) => nodes.forEach(n => { n.type = f ? type : "allpass"; if (f) { n.frequency.value = f; n.Q.value = -3.0103; } });      // Q in dB: -3 dB gives 0.7071 as in the export
  cut(q.hp, "highpass", e ? e.lo : 0); cut(q.lp, "lowpass", e ? e.hi : 0);
  q.bands.forEach((n, i) => { n.gain.value = e ? e.g[i] : 0; });
}
/* Scene placeholder: as long as the video does not exist yet, the start and end image stand in for it in the preview */
function gStills(c) {
  if (c.src || c.type !== "scene" || !c.gen || !c.gen.params) return null;
  const p = c.gen.params, a = (p.first || [])[0], b = (p.last || [])[0];
  return (a && a.url) || (b && b.url) ? {a: a && a.url ? a : b, b: a && a.url && b && b.url ? b : null, only: a && a.url ? (b && b.url ? "both" : "first") : "last"} : null;
}
function gLayerMake(c, kind, key) {
  let media, wrap = null;
  if (kind === "still") { const s = gStills(c), L = gLookOf(c, "ref"); media = el("div", {class: "gs-still"}, el("img", {src: gLookUrl(s.a, L), draggable: "false"}), s.b && el("img", {class: "b", src: gLookUrl(s.b, L), draggable: "false"})); }
  else if (kind === "video") media = el("video", {src: gMediaUrl(c), preload: "auto", playsinline: true});
  else if (kind === "audio") media = el("audio", {src: gMediaUrl(c), preload: "auto"});
  else if (kind === "image") media = el("img", {src: gMediaUrl(c), draggable: "false"});
  else media = el("div", {class: "gs-txt"});
  if (kind !== "audio") { wrap = el("div", {class: "gs-lay k-" + kind, "data-id": c.id}, media); $("#gs-stage").append(wrap); }
  const L = {key, kind, media, wrap, gain: kind === "video" || kind === "audio" ? gGain(media) : null};
  if (kind === "video") { media.addEventListener("seeked", () => { if (!G.playing) gSelBox(); }); media.addEventListener("loadeddata", () => { if (!G.playing) gFrame(); }); }
  G.layers.set(c.id, L);
  return L;
}
function gLayerDrop(id) { const L = G.layers.get(id); if (!L) return; try { if (L.media.pause) { L.media.pause(); L.media.removeAttribute("src"); L.media.load(); } } catch (e) {} if (L.gain) try { L.gain.disconnect(); if (L.gain.src) L.gain.src.disconnect(); if (L.gain.eq) [...L.gain.eq.hp, ...L.gain.eq.bands, ...L.gain.eq.lp].forEach(n => n.disconnect()); } catch (e) {} if (L.wrap) L.wrap.remove(); G.layers.delete(id); }
function gLayersClear() { for (const id of [...G.layers.keys()]) gLayerDrop(id); }
/* Motion and fades of a clip at time tau: same formulas as in the export (gst.export_plan) */
function gAnim(c, tau, sw, sh) {
  const sc = gv(c, "scale"), dur = c.dur; let z = 1, dx = 0, dy = 0, op = gv(c, "opacity");
  const mo = gv(c, "motion"), p = Math.max(0, Math.min(1, tau / dur));
  if (mo === "zoom-in") z *= 1 + 0.14 * p; else if (mo === "zoom-out") z *= 1.14 - 0.14 * p;
  else if (mo === "pan-left") { z *= 1.14; dx += 0.12 * sw * sc * (0.5 - p); } else if (mo === "pan-right") { z *= 1.14; dx -= 0.12 * sw * sc * (0.5 - p); }
  const vec = {"slide-left": [-1, 0], "slide-right": [1, 0], "slide-up": [0, -1], "slide-down": [0, 1]};
  const a = c.in || {}, b = c.out || {}, di = a.type && a.type !== "none" ? Math.min(a.dur || 0.5, dur / 2) : 0, dout = b.type && b.type !== "none" ? Math.min(b.dur || 0.5, dur / 2) : 0;
  if (di > 0) { const q = Math.min(1, Math.max(0, tau / di)), e = Math.pow(1 - q, 3); if (a.type === "fade" || a.type === "zoom") op *= q; if (a.type === "zoom") z *= 1 - 0.35 * e; if (vec[a.type]) { dx += vec[a.type][0] * sw * e; dy += vec[a.type][1] * sh * e; } }
  if (dout > 0) { const q = Math.min(1, Math.max(0, (tau - (dur - dout)) / dout)), e = Math.pow(q, 3); if (b.type === "fade" || b.type === "zoom") op *= 1 - q; if (b.type === "zoom") z *= 1 - 0.35 * e; if (vec[b.type]) { dx += vec[b.type][0] * sw * e; dy += vec[b.type][1] * sh * e; } }
  return {z, dx, dy, op};
}
function gLayerApply(L, c, tr, t, on, sw, sh, z0) {
  const tau = t - c.start, m = L.media;
  if (L.kind === "video" || L.kind === "audio") {
    const sp = gv(c, "speed"), target = gv(c, "off") + Math.max(0, tau) * sp;
    if (G.playing && on) { if (m.playbackRate !== sp) m.playbackRate = sp; if (m.paused) m.play().catch(() => {}); if (Math.abs(m.currentTime - target) > 0.3) m.currentTime = target; }
    else { if (!m.paused) m.pause(); if (!m.seeking && Math.abs(m.currentTime - target) > 0.03) { try { m.currentTime = target; } catch (e) {} } }
    let vol = gv(c, "mute") || tr.mute || !on || (L.kind === "video" && c.src.audio === false) ? 0 : gv(c, "vol");
    const fi = gv(c, "afIn"), fo = gv(c, "afOut");
    if (fi > 0) vol *= Math.min(1, Math.max(0, tau / fi)); if (fo > 0) vol *= Math.min(1, Math.max(0, (c.dur - tau) / fo));
    if (L.gain) { L.gain.gain.value = vol; gEqSet(L.gain, c); } else { m.volume = Math.min(1, vol); m.muted = vol === 0; }
  }
  if (L.kind === "audio") return;
  const w = L.wrap;
  if (!on || tr.hidden) { w.style.visibility = "hidden"; return; }
  const sc = gv(c, "scale"), a = gAnim(c, tau, sw, sh), fx = Object.assign({}, GFX, c.fx);
  w.style.visibility = "visible"; w.style.zIndex = z0; w.style.opacity = Math.max(0, Math.min(1, a.op));
  if (L.kind === "text") {
    const x = Object.assign({}, GTEXT, c.text), px = x.size * sh, house = {Unbounded: [400, 800], Onest: [400, 700], "JetBrains Mono": [400, 700]}[x.font];
    if (m.textContent !== x.content) m.textContent = x.content;
    m.style.cssText = "font-family:'" + x.font + "',Arial,sans-serif;" + (gFontOwn(x.font) ? "font-synthesis:none;" : "") + "font-size:" + px + "px;line-height:" + x.spacing + ";color:" + x.color + ";font-weight:" + (house ? house[x.bold ? 1 : 0] : x.bold ? 700 : 400) + ";font-style:" + (x.italic ? "italic" : "normal") +
      ";text-align:" + x.align + ";padding:.18em .35em;border-radius:.18em;background:" + gRgba(x.bg, x.bgOp) + (x.strokeW > 0 ? ";-webkit-text-stroke:" + 2 * x.strokeW + "em " + x.stroke + ";paint-order:stroke fill" : "") +
      (x.shadow > 0 ? ";text-shadow:0 .04em " + 0.24 * x.shadow + "em rgba(0,0,0," + 0.78 * Math.min(1, x.shadow) + ")" : "");
    w.style.width = w.style.height = "";
  } else {
    w.style.width = sw * sc + "px"; w.style.height = sh * sc + "px"; const fit = gFit(c) === "cover" ? "cover" : "contain";
    if (L.kind === "still") {   // fade softly from the start image to the end image to hint at how the scene develops
      for (const im of m.children) im.style.objectFit = fit;
      if (m.children[1]) { const q = Math.max(0, Math.min(1, (tau / c.dur - 0.2) / 0.6)); m.children[1].style.opacity = q * q * (3 - 2 * q); }
    } else m.style.objectFit = fit;
    m.style.transform = gv(c, "flipH") || gv(c, "flipV") ? "scale(" + (gv(c, "flipH") ? -1 : 1) + "," + (gv(c, "flipV") ? -1 : 1) + ")" : "";
    const f = (fx.brightness !== 1 ? "brightness(" + fx.brightness + ") " : "") + (fx.contrast !== 1 ? "contrast(" + fx.contrast + ") " : "") + (fx.saturation !== 1 ? "saturate(" + fx.saturation + ") " : "") + (fx.gray ? "grayscale(1) " : "") + (fx.sepia ? "sepia(1) " : "") + (fx.blur > 0 ? "blur(" + fx.blur * sh / 1080 + "px)" : "");
    m.style.filter = f; w.classList.toggle("vig", !!fx.vignette);
  }
  w.style.transform = "translate(" + (sw / 2 + gv(c, "x") * sw + a.dx) + "px," + (sh / 2 + gv(c, "y") * sh + a.dy) + "px) translate(-50%,-50%) rotate(" + gv(c, "rot") + "deg) scale(" + (L.kind === "text" ? sc * a.z : a.z) + ")";
}
function gRgba(hex, a) { let h = String(hex || "#000").replace("#", ""); if (h.length === 3) h = h.split("").map(x => x + x).join(""); const n = parseInt(h, 16) || 0; return "rgba(" + (n >> 16 & 255) + "," + (n >> 8 & 255) + "," + (n & 255) + "," + Math.max(0, Math.min(1, a || 0)) + ")"; }
function gFrame() {
  const stage = $("#gs-stage"); if (!stage || !G.doc || !G.on) return;
  const sw = stage.clientWidth, sh = stage.clientHeight, t = G.t, n = G.doc.tracks.length, want = new Set(); let shown = 0, draft = "";
  for (const c of G.doc.clips) {
    const st = gStills(c), tr = gTrack(c.track), kind = c.type === "text" ? "text" : c.src ? (c.type === "audio" ? "audio" : c.src.type) : st ? "still" : null;
    if (!tr || !kind || !(t >= c.start - 2.5 && t < c.start + c.dur)) continue;
    const on = t >= c.start && t < c.start + c.dur - 1e-4, key = kind + "|" + (c.src ? c.src.url + (kind === "video" || kind === "audio" ? "|" + gPitch(c) : "") : st ? st.a.url + "|" + (st.b ? st.b.url : "") : "") + (kind === "audio" || kind === "text" ? "" : "|" + gLookStr(gLookOf(c, st ? "ref" : "")));
    want.add(c.id); let L = G.layers.get(c.id);
    if (!L || L.key !== key) { gLayerDrop(c.id); L = gLayerMake(c, kind, key); }
    gLayerApply(L, c, tr, t, on, sw, sh, (n - G.doc.tracks.indexOf(tr)) * 100000 + Math.round(c.start * 100));
    if (on && kind === "video" && !tr.hidden && L.media.readyState < 2 && gLookOf(c)) draft = tt("Rendering the look");
    if (on && kind !== "audio" && !tr.hidden) { shown++; if (st) draft = st.only === "both" ? tt("Draft from start and end image") : st.only === "first" ? tt("Draft from the start image") : tt("Draft from the end image"); }
  }
  for (const id of [...G.layers.keys()]) if (!want.has(id)) gLayerDrop(id);
  stage.classList.toggle("blank", !shown);
  if (stage.dataset.draft !== draft) stage.dataset.draft = draft;
  gPlayhead(); gSelBox();
}
function gPlay() {
  if (!G.doc || gTotal() <= 0) return;
  if (G.t >= gTotal() - 0.02) G.t = 0;
  if (audioCtx && audioCtx.state === "suspended") audioCtx.resume();
  G.playing = true; G.p0 = performance.now(); G.t0 = G.t; gsTransport(); requestAnimationFrame(gLoop);
}
function gLoop() {
  if (!G.playing) return;
  G.t = G.t0 + (performance.now() - G.p0) / 1000; const T = gTotal();
  if (G.t >= T) { G.t = T; return gPause(); }
  gFrame();
  const sc = $("#gs-scroll"), x = GHEAD + G.t * G.zoom; if (x > sc.scrollLeft + sc.clientWidth - 40 || x < sc.scrollLeft + GHEAD) sc.scrollLeft = x - GHEAD - 60;
  requestAnimationFrame(gLoop);
}
function gPause() { G.playing = false; gFrame(); gsTransport(); }
function gSeek(t) { G.t = Math.max(0, Math.min(gTotal(), t)); if (G.playing) { G.p0 = performance.now(); G.t0 = G.t; } gFrame(); }
function gsTransport() {
  const box = $("#gs-transport"); if (!box) return;
  const f = 1 / G.doc.fps, b = (label, title, fn, cls) => el("button", {class: "tb " + (cls || ""), title, onclick: fn}, label);
  box.replaceChildren(b(tt("Start"), tt("Go to start (Home)"), () => gSeek(0)), b("‹", tt("Back one frame (left arrow)"), () => gSeek(G.t - f)),
    b(G.playing ? "Pause" : tt("Play"), tt("Play or pause (space bar)"), () => G.playing ? gPause() : gPlay(), "play" + (G.playing ? " on" : "")),
    b("›", tt("Forward one frame (right arrow)"), () => gSeek(G.t + f)), b(tt("End"), tt("Go to end"), () => gSeek(gTotal())), el("span", {class: "tc", id: "gs-tc"}),
    el("button", {class: "tb full", id: "gs-full", title: gIsFull() ? tt("Exit full screen (F or Escape)") : tt("Show preview in full screen (F)"), onclick: gFull, html: '<svg viewBox="0 0 16 16" aria-hidden="true">' + GS_FULL_ICON[gIsFull() ? 1 : 0] + "</svg>"}));
  gPlayhead();
}

/* ---------------------------------------------------------------- Preview: click, move and resize a clip */
function gBoxOf(c) {
  const L = G.layers.get(c.id), stage = $("#gs-stage"); if (!L || !L.wrap || L.wrap.style.visibility === "hidden") return null;
  const sw = stage.clientWidth, sh = stage.clientHeight, sc = gv(c, "scale"); let w, h;
  if (L.kind === "text") { w = L.wrap.offsetWidth * sc; h = L.wrap.offsetHeight * sc; }
  else { w = sw * sc; h = sh * sc; const im = L.kind === "still" ? L.media.firstChild : L.media, src = c.src || (gStills(c) || {}).a || {}; const r = src.w && src.h ? src.w / src.h : L.kind === "video" ? im.videoWidth / im.videoHeight : im.naturalWidth / im.naturalHeight; if (gFit(c) !== "cover" && r) { if (r > w / h) h = w / r; else w = h * r; } }
  return {cx: sw / 2 + gv(c, "x") * sw, cy: sh / 2 + gv(c, "y") * sh, w, h};
}
function gSelBox() {
  const box = $("#gs-selbox"); if (!box) return;
  const c = gOne(), b = c && !G.playing && gKind(c.type) === "video" ? gBoxOf(c) : null;
  box.hidden = !b; if (!b) return;
  box.style.width = b.w + "px"; box.style.height = b.h + "px"; box.style.transform = "translate(" + b.cx + "px," + b.cy + "px) translate(-50%,-50%) rotate(" + gv(c, "rot") + "deg)";
}
function gStageDown(e) {
  if (e.button !== 0) return;
  const stage = $("#gs-stage"), r = stage.getBoundingClientRect(), handle = e.target.closest(".gs-selh");
  let c = handle ? gOne() : null;
  if (!c) { const lay = document.elementsFromPoint(e.clientX, e.clientY).find(x => x.classList && x.classList.contains("gs-lay")); c = lay && gClip(lay.dataset.id); if (!c) { if (G.sel.size) gsSel([]); return; } if (!G.sel.has(c.id) || G.sel.size > 1) gsSel([c.id]); }
  if (G.playing) gPause();
  const x0 = gv(c, "x"), y0 = gv(c, "y"), s0 = gv(c, "scale"), px = e.clientX, py = e.clientY, key = "stage" + c.id + (handle ? "s" : "m");
  const cx = r.left + r.width / 2 + x0 * r.width, cy = r.top + r.height / 2 + y0 * r.height, d0 = Math.hypot(px - cx, py - cy) || 1; let moved = false;
  gDrag(e, ev => {
    if (!moved && Math.hypot(ev.clientX - px, ev.clientY - py) < 3) return; moved = true;
    gCommit(() => {
      if (handle) c.scale = r3(Math.max(0.02, Math.min(4, s0 * Math.hypot(ev.clientX - cx, ev.clientY - cy) / d0)));
      else { let x = x0 + (ev.clientX - px) / r.width, y = y0 + (ev.clientY - py) / r.height; if (Math.abs(x) < 0.012) x = 0; if (Math.abs(y) < 0.012) y = 0; c.x = r3(x); c.y = r3(y); }
    }, {key, keep: true});
  }, () => { if (moved) gsInsp(); });
}
