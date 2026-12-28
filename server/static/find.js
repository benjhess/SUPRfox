/* Searching the history and the log. The server does the searching (server/find.py), this file is what you see of it: the search field with its filters,
   the hits as tiles or lines, and the log. People type in the language of the interface but the server only knows the English names, so ask()
   translates between the two. */

/* ---------------------------------------------------------------- words */
/* How texts are compared: lower case and without accents, the same as find.fold() */
const fold = s => { s = String(s).toLowerCase(); return /^[\x00-\x7f]*$/.test(s) ? s : s.replace(/ß/g, "ss").replace(/×/g, "x").normalize("NFKD").replace(/\p{M}/gu, ""); };
const isoDay = (d, ago = 0) => { d = new Date(d || Date.now()); d.setDate(d.getDate() - ago); return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map(x => String(x).padStart(2, "0")).join("-"); };
/* fox|wolf -night steps:8  as  [{no, ways: [{text, field, value, exact}]}], with the same rules as find.Query */
function terms(q) {
  const bare = s => fold(s).replace(/"/g, "").replace(/^[\s,;]+|[\s,;]+$/g, "");
  return (String(q || "").match(/(?:[^\s"]|"[^"]*"?)+/g) || []).map(t => {
    const no = t.length > 1 && t[0] === "-";
    return {no, ways: (t.slice(no ? 1 : 0).match(/(?:[^|"]|"[^"]*"?)+/g) || []).map(w => {
      const m = /^([\p{L}_][\p{L}\d_]*):([\s\S]*)$/u.exec(w); return {text: bare(w), field: m ? fold(m[1]) : "", value: m ? bare(m[2]) : "", exact: w.includes('"')};
    }).filter(w => w.text)};
  }).filter(t => t.ways.length);
}
/* What people call things. word: stands for one of these conditions. field: a name in front of a colon. value: the names of choices in the forms,
   shown is the way back. unit: what a number with this unit is. */
let VOC = null;
const opName = k => ((((st.meta || {}).vedit || {}).ops || []).find(o => o.key === k) || {}).name;
const phrase = s => fold(s).replace(/[-\s]+/g, " ").trim();         // text-to-speech is text to speech
function vocabulary() {
  const day = isoDay(); if (VOC && VOC.meta === st.meta && VOC.day === day) return VOC;
  const v = VOC = {meta: st.meta, day, word: new Map(), field: new Map(), value: new Map(), shown: new Map(), unit: new Map()};
  const put = (map, names, ...to) => { for (const n of names.split(",")) { const k = phrase(n); map.set(k, [...new Set([...(map.get(k) || []), ...to])]); } };
  put(v.word, tt("image, images, picture, pictures, photo, photos##search"), "type:image");
  put(v.word, tt("video, videos, clip, clips, film, films##search"), "type:video");
  put(v.word, tt("music, song, songs, track, tracks##search"), "type:music");
  put(v.word, tt("speech, voiceover, narration, text to speech, tts##search"), "type:speech");
  put(v.word, tt("stems, stem, split tracks##search"), "type:stems");
  put(v.word, tt("audio, sound##search"), "type:music", "type:speech", "type:stems");
  put(v.word, tt("loop, loops, endless loop##search"), "loop:");
  put(v.word, tt("with vocals, sung##search"), "vocals:", "lyrics:");
  put(v.word, tt("upscaled, upscaling, enlarged##search"), "cmd:upscale", "cmd:vedit:upscale");
  put(v.word, tt("green screen, greenscreen##search"), "cmd:vedit:screen", "backdrop:green");
  put(v.word, tt("portrait format, upright format##search"), "orientation:portrait");
  put(v.word, tt("landscape format##search"), "orientation:landscape");
  put(v.word, tt("square, square format##search"), "orientation:square");
  put(v.word, tt("today##search"), "date:" + day); put(v.word, tt("yesterday##search"), "date:" + isoDay(0, 1));
  put(v.word, tt("agent, agents##search"), "by:agent"); for (const k in SRC) put(v.word, SRC[k], "by:" + k);
  for (const k in CMD_LABEL) put(v.word, CMD_LABEL[k], "cmd:" + k);
  for (const o of ((st.meta || {}).vedit || {}).ops || []) put(v.word, o.name, "cmd:vedit:" + o.key);
  for (const [k, names] of [["title", tt("title##search")], ["prompt", "prompt"], ["lyrics", tt("lyrics##search")], ["voice", tt("voice, voices, speaker##search")], ["model", tt("model##search")], ["project", tt("project##search")]]) {
    put(v.field, names, k); put(v.word, names, k + ":");          // "model klein": the first word only says what the second one is
  }
  put(v.field, tt("name##search"), "title", "project", "voice", "file", "input"); put(v.field, tt("type, category##search"), "type", "cmd"); put(v.field, tt("source, from##search"), "by");
  put(v.field, tt("file##search"), "file", "input"); put(v.field, tt("size##search"), "size"); put(v.field, tt("date##search"), "date"); put(v.field, "seed", "seed");
  for (const k in ARG_LABEL) put(v.field, ARG_LABEL[k], k);
  for (const f of Object.values(SCHEMA).flat()) {
    for (const [k, name] of Array.isArray(f.options) ? f.options : []) if (typeof name === "string" && k !== "") {
      put(v.value, name, f.key + ":" + k); v.shown.set(f.key + ":" + k, name); if (/^[a-z_]{3,}$/.test(k) && k !== "auto" && k !== "none") put(v.word, name, f.key + ":" + k);        // "female", but not "normal" for every image with one megapixel
    }
    if (f.type === "toggle" && ARG_LABEL[f.key]) put(v.word, ARG_LABEL[f.key], f.key + ":");
  }
  for (const k in ARG_UNIT) put(v.unit, ARG_UNIT[k], k);
  put(v.unit, "fps", "fps"); put(v.unit, tt("seconds, sec##search"), "seconds");
  return v;
}
/* "28 Dec", "Dec 28, 2026" or "December" the way the server writes a day: 2026-12-28 */
const MONTHS = [...Array(12).keys()].map(i => fold(new Date(2026, i, 1).toLocaleDateString(LOCALE, {month: "long"})));
function dated(text) {
  const m = /^(?:(\d\d?)\.? ?)?(\p{L}{3,})\.?(?: (\d\d?)\.?)?(?: (\d{4}))?$/u.exec(text), i = m ? MONTHS.findIndex(x => x.startsWith(m[2])) : -1, two = x => String(x).padStart(2, "0");
  if (i < 0 || m[1] && m[3]) return [];
  const day = m[1] || m[3], year = m[4] || "";
  if (!day && !year && (m[2] !== MONTHS[i] || /^(may|march)$/.test(m[2]))) return [];          // on its own, "Jan" is a name and "march" a word
  return ["date:" + year + "-" + two(i + 1) + (day ? "-" + two(day) : year ? "" : "-")];
}
/* A short word that stands for something only counts from the beginning of a word (^). Otherwise "agent" would bring up everything in magenta. */
const sought = w => (!w.exact && w.text.length < 6 && vocabulary().word.has(phrase(w.text)) ? "^" : "") + w.text;
/* The query for the server. Every word is still looked for as it was typed, plus what it stands for. */
function ask(q) {
  const {word, field, value, unit} = vocabulary(), list = terms(q), number = s => /^\d+([.,]\d+)?$/.test(s);
  const cond = (f, v) => f + ":" + (/[\s|]/.test(v) ? '"' + v + '"' : v), of = (map, k, v) => (map.get(k) || []).map(f => cond(f, v));
  const means = w => {
    const m = w.length === 1 && /^(\d+(?:[.,]\d+)?)([^\d.,].*)$/.exec(w[0]);         // 24fps
    return (word.get(phrase(w.join(" "))) || []).concat(dated(w.join(" ")), m ? of(unit, m[2], m[1]) : [], w.length === 2 && number(w[0]) ? of(unit, w[1], w[0]).concat(of(field, w[1], w[0])) : [], w.length === 2 && number(w[1]) ? of(field, w[0], w[1]) : []);
  };
  const begins = s => s.length < 4 ? [] : [...word].filter(([k, to]) => k.startsWith(s) && to[0].startsWith("type:")).flatMap(([, to]) => to);        // still typing "musi"
  const names = f => (field.get(f) || []).concat(!field.has(f) || f in ARG_LABEL ? f : []);
  const way = w => {
    if (!w.field) return ['"' + sought(w) + '"', ...(w.exact ? [] : means([w.text]))];
    return names(w.field).flatMap(f => { const v = [...(word.get(phrase(w.value)) || []), ...(value.get(phrase(w.value)) || [])].filter(x => w.value && x.startsWith(f + ":")); return v.length ? v : [cond(f, w.value)]; });
  };
  const out = [];
  for (let i = 0; i < list.length;) {
    let n = 4, ways = null;
    for (; n; n--) {                          // the longest run of words that means something: "text to video", "8 steps"
      const run = list.slice(i, i + n);
      if (run.length < n || run.some((t, k) => t.ways.length > 1 || t.ways[0].field || t.ways[0].exact || k && t.no)) continue;
      const w = run.map(t => t.ways[0].text), m = means(w); if (m.length) { ways = ['"' + (n > 1 ? w.join(" ") : sought(run[0].ways[0])) + '"', ...m]; break; }
    }
    if (!ways) { const t = list[i], w = t.ways[0]; n = 1; ways = t.ways.flatMap(way); if (!t.no && t.ways.length === 1 && !w.field && !w.exact) ways.push(...begins(w.text)); }
    out.push((list[i].no ? "-" : "") + [...new Set(ways)].join("|")); i += n;
  }
  return out.join(" ");
}
/* The query for other jobs with the same setting, the way someone would type it: steps:8. shown: the value as the interface shows it */
function argQuery(k, v, shown) {
  const label = ARG_LABEL[k] || "", name = /^[\p{L}_][\p{L}\d_]*$/u.test(label) && (vocabulary().field.get(fold(label)) || []).length === 1 ? label.toLowerCase() : k;
  v = v === true ? "" : typeof v === "number" ? dec(v) : [].concat((vocabulary().value.get(phrase(shown)) || []).includes(k + ":" + v) ? shown : v).join(", ").replace(/["|\s]+/g, " ").trim().slice(0, 60);
  return name + ":" + (v.includes(" ") ? '"' + v + '"' : v);
}
/* What was typed, for marking it in a text. text: how a word without a field is looked for */
const wanted = (q, text = w => w.text) => { const f = vocabulary().field, known = new Set([...f.keys(), ...[...f.values()].flat()]); return terms(q).filter(t => !t.no).flatMap(t => t.ways.map(w => known.has(w.field) ? w.value : text(w))).filter(Boolean); };
/* Where a word counts, the same as find._place(): a number only as a whole (a long one also from its beginning), one or two letters and ^words only at the beginning of a word */
function spot(w) {
  const start = w.length > 1 && w[0] === "^"; if (start) w = w.slice(1);
  const x = w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  if (/^-?\d+([.,]\d+)?$/.test(w)) return new RegExp("(?<![a-wyz\\d])(?<!\\d[.,])" + x.replace(/\\?[.,]/g, "[.,]") + (/^\d{5,}$/.test(w) ? "" : "(?!\\d|[.,]\\d)"), "gu");
  return new RegExp((start || w.length < 3 ? "(?<![\\p{L}\\d_])" : "") + x, "gu");
}
function marked(text, words) {
  text = String(text); if (!words.length) return [text];
  let low = fold(text), at = null, pos = 0; const hits = [], out = [];
  if (low.length !== text.length) { low = ""; at = []; for (let i = 0; i < text.length; i++) for (const c of fold(text[i])) { low += c; at.push(i); } }
  for (const w of words) for (const m of low.matchAll(spot(w))) { const i = m.index, k = i + m[0].length; hits.push(at ? [at[i], at[k - 1] + 1] : [i, k]); }
  for (const [a, b] of hits.sort((x, y) => x[0] - y[0])) if (b > pos) { out.push(text.slice(pos, Math.max(a, pos)), el("mark", {}, text.slice(Math.max(a, pos), b))); pos = b; }
  return [...out, text.slice(pos)].filter(x => x !== "");
}
/* The same conditions for texts that are already here: lines of the log, the files of a project */
const matches = (text, q) => { const low = fold(text); return terms(q).every(t => t.ways.some(w => spot(w.text).test(low)) !== t.no); };

/* ---------------------------------------------------------------- history */
const TYPES = [["all", tt("All##media")], ["image", tt("Images")], ["video", "Videos"], ["music", tt("Music")], ["speech", tt("Speech")], ["stems", "Stems"]];
const DAYS = [["1", tt("Today")], ["7", tt("Last 7 days")], ["30", tt("Last 30 days")], ["365", tt("Last 12 months")]];
const FOUND = {title: tt("Title"), prompt: "Prompt", lyrics: tt("Lyrics"), sent: tt("Prompt as sent to the model"), negative: tt("Negative prompt"), project: tt("Project"), voice: tt("Voice"), file: tt("File"), input: tt("References"), size: tt("Size"), orientation: tt("Orientation"), by: tt("Source")};
const FACES = {portrait: tt("Portrait format"), landscape: tt("Landscape format"), square: tt("Square")};
const typeName = k => (TYPES.find(t => t[0] === k) || [])[1] || k;
/* A day the short way: nothing for today, the year only if it is another one. A line never breaks inside of it. */
const dayOf = d => { const day = isoDay(d), now = isoDay(); return day === now ? "" : d.toLocaleDateString(LOCALE, {day: "numeric", month: "short", year: day.slice(0, 4) === now.slice(0, 4) ? undefined : "numeric"}).replace(/\s/g, "\u00a0"); };
const timeOf = d => d.toLocaleTimeString(LOCALE, {hour: "2-digit", minute: "2-digit"}).replace(/\s/g, "\u00a0");
const when = t => { const d = new Date(t * 1000); return dayOf(d) || timeOf(d); };
const FI_ICON = {find: '<circle cx="7" cy="7" r="4.5"/><path d="m10.5 10.5 3.5 3.5"/>', grid: '<path d="M2.5 2.5h4v4h-4zM9.5 2.5h4v4h-4zM2.5 9.5h4v4h-4zM9.5 9.5h4v4h-4z"/>', list: '<path d="M2.5 4h2M7 4h6.5M2.5 8h2M7 8h6.5M2.5 12h2M7 12h6.5"/>'};
const fiIcon = k => '<svg viewBox="0 0 16 16" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + FI_ICON[k] + "</svg>";

/* A search field with its explanation. Escape empties it first, only then the page gets to see the key. */
const FI_BASIC = [[tt("fox snow"), tt("both words, in any order")], ['"' + tt("red fox") + '"', tt("exactly these words in a row")], [tt("fox|wolf"), tt("one of the two")], ["-" + tt("night"), tt("without this word")]];
function findField(hint, rows, note, typed) {
  const how = el("span", {class: "fi-help"}, rows.map(([a, b]) => [el("code", {}, a), el("span", {}, b)]).flat(), note && el("em", {}, note));
  const input = el("input", {type: "search", placeholder: hint, "aria-label": tt("Search"), spellcheck: "false", autocomplete: "off", oninput: () => typed(input.value),
    onkeydown: e => { if (e.key !== "Escape") return; if (input.value) { e.stopPropagation(); e.preventDefault(); input.value = ""; typed(""); } else input.blur(); }});
  return [el("div", {class: "fi-q"}, el("i", {html: fiIcon("find")}), input, qbtn(tt("Search"), how)), input];
}
/* A search in the history: its field and filters (head) and the hits that are loaded so far (jobs). Where they go is up to the page: show() gets the box
   they scroll in, o.changed() has to draw them whenever rev has moved on. o.kind limits everything to files of one kind, for the picker dialog. */
function finder(o) {
  const none = {q: "", type: "all", model: "", cmd: "", by: "", days: ""}, F = {jobs: [], total: 0, more: false, facets: {}, error: "", busy: false, ready: false, box: null, rev: 0, ...none};
  let run = 0, timer = 0, seen = "", late = false, open = false, drawn = "", kept = {}, eye = null;
  const [field, input] = findField(tt("Title, prompt, model, seed ..."), FI_BASIC.concat([[tt("model:klein"), tt("only there. Also title, prompt, lyrics, voice, project, file, date")], [tt("steps:8"), tt("a setting, named as in the details of a result")]]),
    tt("The search goes through titles, prompts, lyrics, voices, models, settings and files. The / key takes you to this field."), v => { v = v.trim(); if (v === F.q) return; F.q = v; clearTimeout(timer); timer = setTimeout(() => F.load(), 160); });
  const types = el("div", {class: "fi-types"}), bar = el("div", {class: "fi-bar"}), panel = el("div", {class: "fi-panel"});
  F.head = el("div", {class: "find"}, field, types, bar, panel);
  const label = (k, v) => k === "model" ? say(v) : k === "cmd" ? cmdName(v) : k === "by" ? SRC[v] || v : (DAYS.find(d => d[0] === v) || [])[1];
  const finished = () => st.jobs.filter(j => j.status === "done" && j.files.length).map(j => j.id).join();
  const set = v => { Object.assign(F, v); if (v.q != null) input.value = v.q; F.sync(); F.load(); };
  F.only = v => set({...none, ...v});
  F.narrow = () => Object.keys(none).some(k => F[k] !== none[k]);
  F.words = () => wanted(F.q, sought);
  F.focus = () => { input.focus(); input.select(); };
  /* tiles or lines, remembered separately: pictures are found by looking, recordings by reading */
  const side = () => o.kind === "audio" || ["music", "speech", "stems"].includes(F.type) ? "audio" : "pics";
  F.lines = () => (st.view[side()] || (side() === "audio" ? "list" : "grid")) === "list";
  /* how: nothing = a new search, "older" = the next page, "again" = the same once more because there are new results */
  F.load = async how => {
    clearTimeout(timer); timer = 0; if (how !== "older") { late = false; seen = finished(); }
    const my = ++run, last = how === "older" && F.jobs[F.jobs.length - 1], p = {q: ask(F.q), type: F.type, model: F.model, cmd: F.cmd, by: F.by, kind: o.kind, before: last && last.created,
      after: F.days && new Date().setHours(0, 0, 0, 0) / 1000 - (F.days - 1) * 86400, limit: how === "again" ? Math.min(200, Math.max(60, F.jobs.length)) : 60};
    F.busy = true; F.head.classList.add("busy");
    let d = null, error = "";
    try { d = await api("/api/history?" + new URLSearchParams(Object.entries(p).filter(([, v]) => v))); } catch (e) { error = e.message; }
    if (my !== run) return;                   // there is a newer search by now
    if (d) {
      const got = d.jobs.filter(j => !H.gone.has(j.id)), end = d.jobs.length ? d.jobs[d.jobs.length - 1].created : 0, rest = how === "again" && d.more ? F.jobs.filter(j => j.created < end) : [];
      F.jobs = how === "older" ? F.jobs.concat(got) : got.concat(rest); if (!rest.length) F.more = d.more;
      F.total = d.total; F.facets = d.facets;
    } else { F.more = false; if (!how) F.jobs = []; }
    F.error = error; F.busy = false; F.ready = true; F.rev++; F.head.classList.remove("busy"); F.sync(); o.changed();
    if (!how && F.box) F.box.scrollTop = 0;
  };
  /* The live list has changed. If there is a new result, the hits are fetched again as soon as someone is looking. */
  F.check = () => { if (!F.ready || timer || finished() === seen) return; if (!F.head.offsetParent) { late = true; return; } seen = finished(); timer = setTimeout(() => F.load("again"), 200); };
  F.drop = id => { if (!F.jobs.some(j => j.id === id)) return; F.jobs = F.jobs.filter(j => j.id !== id); F.total--; F.rev++; F.sync(); seen = ""; };
  F.show = box => { if (box !== F.box) kept = {}; F.box = box; F.rev++; F.sync(); if (late) F.load("again"); else if (!F.ready && !F.busy) F.load(); };
  F.sync = () => {
    const now = JSON.stringify([F.type, F.model, F.cmd, F.by, F.days, F.facets, F.total, F.error, F.ready, open, F.lines()]); if (now === drawn) return; drawn = now;        // an open list of choices closes when it is built again
    const n = Object.fromEntries(F.facets.type || []), all = Object.values(n).reduce((a, b) => a + b, 0), on = ["model", "cmd", "by", "days"].filter(k => F[k]);
    const kinds = TYPES.filter(([k]) => !o.kind || o.kind === "audio" && k !== "image" && k !== "video"); types.hidden = !kinds.length; types.dataset.n = kinds.length;
    gSet(types, kinds.map(([k, l]) => { const c = k === "all" ? all : n[k] || 0; return el("button", {class: F.type === k ? "on" : "", "aria-pressed": String(F.type === k), disabled: F.ready && !c && k !== "all" && F.type !== k, onclick: () => set({type: k})}, l, el("small", {}, F.ready ? c.toLocaleString(LOCALE) : "·")); }));
    gSet(bar, el("button", {class: "fi-more" + (open ? " on" : ""), "aria-expanded": String(open), title: tt("Narrow down by model, kind of job, source and time"), onclick: () => { open = !open; F.sync(); }}, tt("Filters"), on.length ? el("b", {}, on.length) : null, el("i", {class: "chev"})),
      open ? null : on.map(k => el("button", {class: "fi-chip", title: tt("Remove this filter"), onclick: () => set({[k]: ""})}, el("span", {}, label(k, F[k])), "×")),
      el("div", {class: "fi-end"}, el("span", {class: "fi-n", role: "status"}, !F.ready || F.error ? "" : F.total === 1 ? tt("1 result") : tt("{0} results", F.total.toLocaleString(LOCALE))),
        el("span", {class: "fi-view"}, [["grid", tt("Show as tiles")], ["list", tt("Show as a list")]].map(([k, t]) => el("button", {class: F.lines() === (k === "list") ? "on" : "", title: t, "aria-label": t, html: fiIcon(k), onclick: () => { st.view[side()] = k; save(); F.rev++; F.sync(); o.changed(); }})))));
    const pick = (k, name, any, list) => { if (F[k] && !list.some(x => x[0] === F[k])) list = [[F[k], 0], ...list];
      return el("label", {}, el("span", {}, name), el("select", {class: "sel" + (F[k] ? " on" : ""), onchange: e => set({[k]: e.target.value})}, el("option", {value: ""}, any), list.map(([v, c]) => el("option", {value: v, selected: F[k] === v}, label(k, v) + (k === "days" ? "" : "  (" + c + ")"))))); };
    panel.hidden = !open;
    gSet(panel, open ? [pick("model", tt("Model"), tt("All##models"), F.facets.model || []), pick("cmd", tt("Type"), tt("All##jobs"), F.facets.cmd || []), pick("by", tt("Source"), tt("All##jobs"), F.facets.by || []), pick("days", tt("Created"), tt("Any time"), DAYS)] : null);
  };
  /* The hits as nodes. They are kept as long as it is the same search, so that one more page does not load every picture again. */
  F.nodes = make => { const key = F.q + "|" + F.lines(); if (kept.key !== key) kept = {key, map: new Map()}; return F.jobs.flatMap(j => { if (!kept.map.has(j.id)) kept.map.set(j.id, make(j)); return kept.map.get(j.id); }); };
  /* What to say when there are none, and the end of the list, which loads the next page as soon as it comes into view */
  F.empty = () => F.jobs.length ? null : el("div", {class: "empty"}, F.error || (!F.ready ? tt("Loading...") : F.narrow() ? tt("Nothing found.") : tt("Nothing created yet.")), F.ready && F.narrow() ? el("p", {}, el("button", {class: "act", onclick: () => F.only({})}, tt("Show everything again"))) : null);
  F.tail = () => {
    if (eye) eye.disconnect(); eye = null;
    const end = el("div", {class: "histmore"}, F.more ? tt("Loading older ones ...") : F.jobs.length && F.error || (F.jobs.length > 30 ? tt("That's everything.") : ""));
    if (F.more && F.box) { eye = new IntersectionObserver(es => { if (es.some(x => x.isIntersecting) && !F.busy) F.load("older"); }, {root: F.box, rootMargin: "400px"}); eye.observe(end); }
    return end;
  };
  return F;
}
/* A value the search came across, as it is shown elsewhere */
function hitValue(k, t, words) {
  if (k in FOUND) return marked(k === "by" ? SRC[t] || t : k === "orientation" ? FACES[t] || t : t, words);
  if (/^-?[\d.]+$/.test(t)) return el("mark", {}, dec(Number(t)) + (ARG_UNIT[k] || ""));
  return marked(t === k ? tt("on") : vocabulary().shown.get(k + ":" + t) || t, words);
}
/* Where the words were found, unless the line shows it anyway */
function hitWhy(j, words, head) {
  const name = k => k === "prompt" ? (j.type === "speech" ? "Text" : j.type === "music" ? tt("Style") : "Prompt") : FOUND[k] || ARG_LABEL[k] || k, shown = fold(head).slice(0, 80);
  return (j.found || []).filter(([k, t]) => !["model", "type", "cmd", "date"].includes(k) && !(k === "prompt" && j.type === "stems") && !shown.includes(fold(t.replace(/^… | …$/g, "")).slice(0, 60))).slice(0, 2)
    .map(([k, t]) => el("span", {class: "hwhy"}, el("i", {}, name(k)), " ", hitValue(k, t, words)));
}
const hitTip = j => (songTitle(j) ? songTitle(j) + " · " : "") + say(j.model_name) + ": " + jobText(j) + (j.found || []).filter(([k]) => !["title", "prompt", "model", "type", "cmd", "date"].includes(k)).map(([k, t]) => "\n" + (FOUND[k] || ARG_LABEL[k] || k) + ": " + t).join("");
/* A result as a line: picture or play button, title or prompt, what it is, where the words were found.
   o: words (to mark), click, dbl, tip, each (every file of a job gets a line of its own), cls */
function hitRow(j, f, o) {
  const part = o.each && j.files.length > 1 && j.type === "stems" ? stemName(j, f) : "", head = songTitle(j) || jobText(j).replace(/\s+/g, " ").trim() || f.name, long = f.dur || (j.ext || {}).seconds, on = gBinAud && gBinAud.tok === f.token, stop = e => e.stopPropagation();
  const play = f.type === "audio" ? el("button", {type: "button", class: "hplay", title: tt("Listen"), onclick: e => { stop(e); gBinPlay(f, play); }, ondblclick: stop}, on ? "■" : "▶") : null; if (on) gBinAud.btn = play;
  return el("div", {class: "hit ty-" + j.type + (o.cls || ""), "data-job": j.id, "data-tok": f.token, tabindex: "0", title: o.tip || hitTip(j), onclick: o.click, ondblclick: o.dbl, onkeydown: e => { if (e.key === "Enter" && e.target === e.currentTarget) o.click(e); }, ...dragFile(f)},
    el("span", {class: "hpic"}, play || (f.type === "video" ? el("video", {src: f.url + "#t=0.1", muted: true, preload: "metadata"}) : el("img", {src: f.url, loading: "lazy", draggable: "false", alt: ""})), !o.each && j.files.length > 1 ? el("small", {}, j.files.length) : null),
    el("span", {class: "htx"}, el("b", {}, marked(head, o.words)), el("small", {}, el("em", {}, j.kind === "audio" ? typeName(j.type) + (part ? ": " + part : "") : cmdLabel(j)), " · " + say(j.model_name).replace(/ \(.*\)$/, "") + pace(j) + (long && f.type !== "image" ? " · " + fmt(long) : "") + " · " + when(j.created)), hitWhy(j, o.words, head)),
    el("i", {class: "ck"}, "✓"));
}
/* Everything in the history that shares a value with the job on screen. The page behind it follows: in the Studio the library, otherwise the sidebar. */
function findAll(v) {
  HIST.only(v);
  if (st.tab === "studio") { gQDClose(); G.bin = "history"; gsBin(); } else { st.side = "history"; save(); renderSideTabs(); renderSide(); HIST.head.scrollIntoView({block: "nearest", behavior: "smooth"}); }
}

/* ---------------------------------------------------------------- log */
/* The server keeps the log over days. Here is the part of it that is loaded: the newest lines that match, older ones follow when you scroll up.
   The lines of SUPRfox itself (own) are shown translated and with the names of the commands instead of their keys, so the server cannot search them.
   They are few, for a search they are fetched once and looked through here. The programs write English, that is why "Fehler" also looks for "error". */
const LG_BAD = [...new Set(tt("error, errors, failed, failure##search").split(", ").concat("error", "failed", "exception"))];
const logAsk = q => q.replace(/"[^"]*"?|[^\s"|]+/g, t => { const no = t[0] === "-" ? "-" : ""; return LG_BAD.includes(fold(t.slice(no.length))) ? no + LG_BAD.join("|") : t; });
const LG = {q: "", lines: [], own: null, more: false, busy: false, run: 0, wait: [], head: null, box: null, day: ""};
const logText = e => e.src !== "studio" ? e.text : e.said || (e.said = say(e.text.replace(/, ([a-z\d-]+)(?=: | \()/, (m, k) => CMD_LABEL[k] ? ", " + CMD_LABEL[k] : m)));
const logHit = e => !LG.q || matches(logText(e) + "\n" + (e.src === "studio" ? e.text : ""), LG.q);
async function logLoad(older) {
  const my = ++LG.run, size = 300, body = $("#sidebody"), on = Object.keys(st.logFilter).filter(k => st.logFilter[k]), here = LG.q && on.includes("studio");
  const before = older && LG.lines.length ? LG.lines[0].n : Infinity, get = p => api("/api/log?" + new URLSearchParams(p));
  LG.busy = true; LG.head.classList.add("busy"); if (!older) LG.wait = [];
  let lines = [], more = false;
  try {
    const [d, own] = await Promise.all([get({q: LG.q, src: on.filter(k => !here || k !== "studio").join() || "none", before: before < Infinity ? before : "", limit: size}), here && (LG.own || get({src: "studio", limit: 50000}).then(x => x.lines))]);
    if (my !== LG.run) return;
    lines = d.lines; more = d.more;
    if (here) {
      LG.own = own; const from = more ? lines[0].n : 0; lines = lines.concat(own.filter(e => e.n >= from && e.n < before && logHit(e))).sort((a, b) => a.n - b.n);
      if (lines.length > size) { lines = lines.slice(-size); more = true; }
    }
  } catch (e) { if (my !== LG.run) return; toast(e.message, true); }
  const all = older ? lines.concat(LG.lines) : lines, last = all.length ? all[all.length - 1].n : 0, up = body.scrollHeight - body.scrollTop;
  LG.busy = false; LG.head.classList.remove("busy"); LG.more = more; LG.lines = all.concat(LG.wait.filter(e => !e.key && e.n > last)); LG.wait = [];
  if (!LG.box.isConnected) return;
  LG.day = ""; const words = wanted(LG.q);
  LG.box.replaceChildren(...LG.lines.flatMap(e => logRow(e, words)));
  if (!LG.lines.length) LG.box.append(el("div", {class: "empty"}, LG.q ? tt("Nothing found.") : tt("Nothing here yet.")));
  body.scrollTop = older ? body.scrollHeight - up : body.scrollHeight;
}
/* A line, with the date in front of the first one of a day */
function logRow(e, words) {
  const d = new Date(e.t * 1000), day = isoDay(d), first = day !== LG.day && (LG.day || day !== isoDay()); LG.day = day;
  const row = el("div", {class: "s-" + e.src + (e.job ? " lk" : ""), title: e.job && tt("Click: show this job"), onclick: e.job && (() => { if (!String(getSelection())) logOpen(e.job); })}, el("time", {}, d.toLocaleTimeString(LOCALE)), el("span", {}, marked(logText(e), words)));
  if (e.key) row.dataset.key = e.key;
  return first ? [el("div", {class: "day"}, d.toLocaleDateString(LOCALE, {weekday: "long", day: "numeric", month: "long"})), row] : [row];
}
function logLive(e) {
  if (e.src === "studio" && LG.own) LG.own.push(e);
  if (!LG.box || !LG.box.isConnected || !st.logFilter[e.src] || e.key && LG.q || !logHit(e)) return;
  if (LG.busy) return LG.wait.push(e);
  const body = $("#sidebody"), stick = body.scrollHeight - body.scrollTop - body.clientHeight < 60, last = LG.box.lastElementChild, rows = logRow(e, wanted(LG.q));
  if (last && last.classList.contains("empty")) last.remove();
  if (e.key && last && last.dataset.key === e.key) last.replaceWith(...rows); else LG.box.append(...rows);
  if (!e.key) LG.lines.push(e);
  if (!stick) return;
  if (LG.lines.length > 1200) { LG.lines = LG.lines.slice(-600); LG.more = true; while (LG.box.children.length > 600) LG.box.firstElementChild.remove(); }
  body.scrollTop = body.scrollHeight;
}
async function logOpen(id) { let j; try { j = await jobOf(id); } catch (e) { return toast(tt("This job is no longer in the history.")); } openJob(j); }
function logShow(body) {
  if (LG.head && body.contains(LG.head)) return;
  if (!LG.head) {
    let timer = 0;
    const [field] = findField(tt("Search the log ..."), FI_BASIC, tt("The log goes back several days. The search goes through all of it, not just the part you see here."), v => { v = logAsk(v.trim()); if (v === LG.q) return; LG.q = v; clearTimeout(timer); timer = setTimeout(() => logLoad(), 160); });
    const src = [["studio", "SUPRfox"], ["job", tt("Jobs")], ["comfy", "ComfyUI"]].map(([k, l]) => el("button", {class: st.logFilter[k] ? "on" : "", title: tt("Show or hide lines from this source"), onclick: e => { st.logFilter[k] = !st.logFilter[k]; e.target.classList.toggle("on", st.logFilter[k]); logLoad(); }}, l));
    LG.head = el("div", {class: "find"}, field, el("div", {class: "filters"}, src)); LG.box = el("div", {class: "log", id: "log"});
    body.addEventListener("scroll", () => { if (LG.box.isConnected && LG.more && !LG.busy && body.scrollTop < 200) logLoad(true); });
  }
  body.replaceChildren(LG.head, LG.box); logLoad();
}

/* The / key goes to the search field that is on screen, without one to the history */
document.addEventListener("keydown", e => {
  if (e.key !== "/" || e.metaKey || e.ctrlKey || e.altKey || e.target.closest("input, textarea, select, [contenteditable]") || mbox || gQD) return;
  const field = () => [...document.querySelectorAll(".fi-q input, .gs-binq")].filter(x => x.offsetParent).pop();
  if (!field() && st.tab !== "studio") { st.side = "history"; save(); renderSideTabs(); renderSide(); }
  if (field()) { e.preventDefault(); field().focus(); field().select(); }
});
