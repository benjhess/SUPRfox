/* The Studio, part 2: header bar, media bin, tools, properties with the generation forms, keyboard. */

/* ---------------------------------------------------------------- small popover (uses SUPRfox's help window) */
function gPop(btn, node) {
  const p = $("#pop");
  if (popFor === btn) return closePop();
  closePop(); popFor = btn; btn.classList.add("on"); p.classList.add("gs-menu");
  p.replaceChildren(node); p.hidden = false;
  const r = btn.getBoundingClientRect(), w = Math.min(320, innerWidth - 24); p.style.width = w + "px";
  p.style.left = Math.max(12, Math.min(innerWidth - w - 12, r.right - w)) + "px";
  const h = p.offsetHeight; p.style.top = (r.bottom + 10 + h > innerHeight ? Math.max(8, r.top - h - 10) : r.bottom + 10) + "px";
}

/* ---------------------------------------------------------------- header bar */
function gsSaved() { const s = $("#gs-saved"); if (s) { s.textContent = G.saving ? tt("Saving...") : G.dirty ? tt("Unsaved") : tt("Saved"); s.classList.toggle("dirty", G.dirty || G.saving); } }
/* Icons of the header bar buttons (16 grid, lines only). Each kind has its own tool and the color of its clips in the timeline. */
const GS_ICON = {
  scene: '<rect x="2" y="3" width="12" height="10.4" rx="1.7"/><path d="M2 6.7h12M5 3.2l1.7 3.3M8.6 3.2l1.7 3.3"/>',
  text: '<path d="M3.4 4.8V3.3h9.2v1.5M8 3.3v9.4M6.1 12.7h3.8"/>',
  image: '<rect x="2" y="3" width="12" height="10" rx="1.8"/><circle cx="5.7" cy="6.4" r="1.1"/><path d="m2.7 11.5 3.1-2.9 2.3 2.1 2.1-2 3.1 2.9"/>',
  music: '<path d="M6.1 11.9V4.3l6.5-1.5v7.7"/><circle cx="4.4" cy="11.9" r="1.7"/><circle cx="10.9" cy="10.5" r="1.7"/>',
  speech: '<rect x="6" y="1.9" width="4" height="7.3" rx="2"/><path d="M3.6 7.6a4.4 4.4 0 0 0 8.8 0M8 12v2M5.8 14h4.4"/>',
  import: '<path d="M8 2.3v7.5M5 6.9l3 3 3-3M2.6 10.6v1.6a1.4 1.4 0 0 0 1.4 1.4h8a1.4 1.4 0 0 0 1.4-1.4v-1.6"/>',
};
function gsBar() {
  const bar = $("#gs-bar"); if (!bar || !G.doc) return;
  const fmt = (GFORMATS.find(([k]) => GSIZES[k][0] === G.doc.width && GSIZES[k][1] === G.doc.height) || [null, G.doc.width + " × " + G.doc.height])[1];
  const icon = kind => el("i", {html: '<svg viewBox="0 0 16 16" aria-hidden="true">' + GS_ICON[kind] + "</svg>"});
  const add = (label, title, fn, kind) => el("button", {class: "gs-add k-" + kind, title, onclick: fn}, icon(kind), label);
  const x = G.exportJob && gJob(G.exportJob), running = x && (x.status === "running" || x.status === "starting");
  gSet(bar,
    el("button", {class: "gs-back", title: tt("Back to project overview"), onclick: () => gsList()}, tt("‹ Projects")),
    el("input", {class: "gs-name", value: G.doc.name, spellcheck: "false", title: tt("Project name"), onchange: e => gCommit(d => { d.name = e.target.value.trim().slice(0, 80) || d.name; }, {keep: true})}),
    el("span", {class: "gs-chip", title: tt("Format of the film. You can change it in the properties (with nothing selected).")}, fmt + "  ·  " + G.doc.fps + " fps"),
    el("div", {class: "gs-adds"},
      add(tt("Scene"), tt("New scene as a placeholder at the end of the video track. You describe what happens, set start and end image, and have it generated."), gAddScene, "scene"),
      add("Text", tt("Insert a title, subtitle or lower third at the playhead"), gAddText, "text"),
      add(tt("Image"), tt("Generate an image and show it in the film, for example a logo or a still frame"), () => gAddGen("image"), "image"),
      add(tt("Music"), tt("Generate a song or instrumental with YuE2 and put it on the music track"), () => gAddGen("music"), "music"),
      add(tt("Speech"), tt("Have a text spoken (narrator, dialogue), with your saved voices or a random one. The clip lands on an audio track at the playhead."), () => gAddGen("speech"), "speech"),
      add("Import", tt("Bring in your own videos, images and audio files from your computer"), () => $("#gs-file").click(), "import")),
    el("span", {class: "gs-saved", id: "gs-saved"}),
    el("button", {class: "gs-q", id: "gs-q", title: tt("Queue: what the GPU is rendering now and what is still waiting. One click opens the list, a second one closes it."), onclick: e => { e.stopPropagation(); G.qopen = !G.qopen; gQKey = ""; gsQueue(); }},
      el("i", {class: "dot"}), tt("Queue"), el("span", {id: "gs-qtxt"})),
    el("button", {class: "gs-all", title: tt("Generates everything that is still missing: first planned start and end images, then scenes, music and speech. The jobs run one by one through the queue."), onclick: gGenerateAll}, tt("Generate all")),
    x && x.status === "done" && x.files[0] ? el("a", {class: "gs-dl", href: x.files[0].url, download: x.files[0].name, title: tt("Download the last exported film")}, icon("import"), tt("Download film")) : null,
    el("button", {class: "gs-export", id: "gs-export", title: tt("Render the film as MP4. This runs on the CPU, so the GPU stays free."), onclick: e => { e.stopPropagation(); running ? api("/api/jobs/" + G.exportJob + "/cancel", {}).catch(() => {}) : gExportMenu(e.currentTarget); }}, running ? "Export " + Math.floor((x.progress || 0) * 100) + " %" : tt("Export")));
  gsSaved(); gsQueue();
}
/* ---------------------------------------------------------------- queue in the studio
   The header button shows how much is pending and how far the running job is. A click opens the list. It stays open until you close it,
   so you can follow along while editing. Jobs of this project name their clip, and a click jumps there. */
let gQKey = "";
function gQOwner(j) {
  const s = j && j.studio; if (!s) return null;
  if (!G.doc || s.project !== G.doc.id) return {note: tt("other project")};
  const o = gOwner(s.clip, s.slot), part = ({first: tt("Start image"), last: tt("End image"), stems: "Stems"})[s.slot];
  if (!o) return {note: tt("Clip deleted")};
  return s.slot === "cast" ? {cast: o, note: tt("Cast: {0}", o.name || tt("unnamed"))} : {clip: o, note: gName(o) + (part ? "  ·  " + part : "")};
}
function gQGo(o) {
  if (o.cast) { G.bin = "cast"; gsSel([], o.cast.id); gsBin(); }
  else if (o.clip) { gsSel([o.clip.id]); if (G.t < o.clip.start || G.t >= o.clip.start + o.clip.dur) gSeek(o.clip.start); }
}
/* Details of a job as a window above the studio: status or result, plus references, full prompt and settings (jobDetail from app.js).
   This way you see in the studio what is being rendered without switching tabs. */
let gQD = null;
function gQDClose() { if (gQD) { gQD.root.remove(); gQD = null; } }
function gQDetail(id, o = {}) {
  gQDClose();
  const root = el("div", {class: "gs-pick gs-qd", onpointerdown: e => { if (e.target === root) gQDClose(); }});
  gQD = {id, root, key: "", job: o.job || null, file: o.file || null}; document.body.append(root); gQDRender();
}
function gQDRender() {
  if (!gQD) return;
  const j = st.byId[gQD.id] || gQD.job; if (!j) return gQDClose();
  const active = ["starting", "queued", "running"].includes(j.status), o = gQOwner(j), mine = o && (o.clip || o.cast), t = st.tick;
  const key = j.id + j.status + (j.files || []).length + ":" + (j.inputs || []).length;
  if (key !== gQD.key) {
    gQD.key = key;
    const f = j.status === "done" && j.files && (gQD.file && j.files.find(x => x.url === gQD.file.url) || j.files[0]), keep = gQD.root.firstChild ? gQD.root.firstChild.scrollTop : 0;
    const media = f ? el("div", {class: "qd-media"}, f.type === "video" ? el("video", {src: f.url, controls: true, playsinline: true, autoplay: !!gQD.job, loop: !!gQD.job}) : f.type === "audio" ? el("audio", {src: f.url, controls: true}) : el("img", {src: f.url, alt: "", title: tt("Click: view large"), onclick: () => bigOpen(media, j, f)})) : null;
    if (media && f.type !== "audio") media.append(bigBtn(media, j, f));
    const fail = !active && j.status !== "done" ? el("div", {class: "qd-fail"}, j.status === "canceled" ? tt("The job was canceled.") : say(j.error) || tt("That did not work.")) : null;
    const box = el("div", {class: "gs-qdbox"},
      el("div", {class: "qd-head"},
        el("div", {class: "who"},
          el("div", {class: "title"}, qName(j), el("span", {class: "tag acc"}, cmdLabel(j)), el("span", {class: "tag src"}, srcOf(j))),
          o ? el("div", {class: "own" + (mine ? "" : " off")}, o.note) : null),
        el("div", {class: "acts"},
          mine && el("button", {class: "act", title: tt("Closes the window and selects the clip in the timeline"), onclick: () => { gQDClose(); gQGo(o); }}, tt("Jump to clip")),
          f && G.doc && el("button", {class: "act", title: tt("Closes the window and puts the file into the timeline at the playhead"), onclick: () => { gQDClose(); gAddMedia(f); }}, tt("Insert at playhead")),
          active && el("button", {class: "act danger", onclick: () => cancel(j)}, tt("Cancel")),
          el("button", {class: "act", onclick: gQDClose}, tt("Close")))),
      active ? el("div", {class: "qd-live"}, el("b", {id: "gs-qd-pct"}), el("div", {class: "txt"}, el("span", {id: "gs-qd-phase"}), el("small", {id: "gs-qd-times"})), el("div", {class: "pb"}, el("i", {id: "gs-qd-bar", style: "width:0%"}))) : null,
      media, fail, jobDetail(j));
    gSet(gQD.root, box); box.scrollTop = keep;
  }
  if (active) {
    const cur = t && t.current && t.current.job === j.id ? t.current : null, pos = t ? t.queue.findIndex(x => x.job === j.id) : -1, q = pos >= 0 ? t.queue[pos] : null;
    const pct = $("#gs-qd-pct"), ph = $("#gs-qd-phase"), tm = $("#gs-qd-times"), bar = $("#gs-qd-bar"); if (!pct) return;
    pct.textContent = cur ? Math.floor(cur.pct) + " %" : pos > 0 ? tt("Position {0}", pos + 1) : tt("Up next");
    ph.textContent = cur ? say(cur.phase) + (cur.step ? tt("  ·  step {0} of {1}", cur.step[0], cur.step[1]) : "") : j.status === "starting" ? tt("Uploading and checking references") : pos > 0 ? tt("In the queue") : tt("Waiting for the GPU");
    tm.textContent = cur ? tt("running {0}{1}", fmt(cur.elapsed), cur.eta != null ? tt("  ·  about {0} left", fmt(cur.eta)) : "") : q && q.wait > 3 ? tt("starts in {0}", rough(q.wait)) : "";
    bar.style.width = (cur ? cur.pct : 0) + "%";
  }
}
function gsQueue() {
  gQDRender();
  const btn = $("#gs-q"); if (!btn || !G.doc) return;
  const t = st.tick, q = t ? t.queue.filter(x => st.byId[x.job]) : [], cur = t && t.current && q.some(x => x.job === t.current.job) ? t.current : null;
  const txt = $("#gs-qtxt"), label = q.length ? String(q.length) + (cur ? "  ·  " + Math.floor(cur.pct) + " %" : "") : "";
  if (txt.textContent !== label) txt.textContent = label;
  btn.classList.toggle("busy", !!q.length); btn.classList.toggle("on", !!G.qopen);
  let pan = $("#gs-qpanel");
  if (!G.qopen) { if (pan) pan.remove(); return; }
  const root = $("#gs");
  if (!pan || !pan.isConnected) { pan = el("div", {class: "gs-qpanel", id: "gs-qpanel", onclick: e => e.stopPropagation()}); root.append(pan); gQKey = ""; }
  const rr = root.getBoundingClientRect(), br = btn.getBoundingClientRect();
  pan.style.top = Math.round(br.bottom - rr.top + 8) + "px"; pan.style.right = Math.max(8, Math.round(rr.right - br.right - 60)) + "px";
  const recent = st.jobs.filter(j => !["starting", "queued", "running"].includes(j.status) && j.kind !== "lora").slice(0, 4);
  const key = G.doc.id + "|" + q.map(x => x.job + x.running).join() + "|" + recent.map(j => j.id + j.status).join() + "|" + [...G.sel].join();
  if (key !== gQKey) {
    gQKey = key;
    const mine = o => o && (o.clip || o.cast), sel = o => o && o.clip && G.sel.has(o.clip.id);
    const own = o => !o ? null : mine(o) ? el("button", {class: "own", title: tt("Jump to this clip"), onclick: e => { e.stopPropagation(); gQGo(o); }}, o.note) : el("div", {class: "own off"}, o.note);
    const kids = [el("div", {class: "qhead"}, el("b", {}, tt("Queue")), el("button", {title: tt("Close list"), onclick: () => { G.qopen = false; gsQueue(); }}, tt("Close")))];
    if (!q.length) kids.push(el("div", {class: "empty"}, tt("Nothing is rendering right now."), el("br"), tt("New jobs start immediately.")));
    for (const x of q) {
      const j = st.byId[x.job], o = gQOwner(j);
      kids.push(el("div", {class: "qcard" + (mine(o) ? " mine" : "") + (sel(o) ? " focus" : ""), "data-job": j.id, title: tt("Click: shows references, prompt and settings of this job"), onclick: () => gQDetail(j.id)},
        el("div", {class: "h"}, el("i", {class: "dot " + (x.running ? "busy" : "")}), qName(j), el("span", {class: "st"})),
        own(o),
        el("div", {class: "p"}, jobText(j)),
        el("div", {class: "tags"}, el("span", {class: "tag acc"}, cmdLabel(j)), el("span", {class: "tag src"}, srcOf(j)), tags(j).slice(0, 3).map(s => el("span", {class: "tag"}, s))),
        el("div", {class: "pb"}, el("i", {style: "width:0%"})),
        el("div", {class: "ft"}, el("span", {class: "info"}), el("button", {onclick: e => { e.stopPropagation(); cancel(j); }}, tt("Cancel")))));
    }
    if (recent.length) kids.push(el("div", {class: "sub"}, tt("Recently finished")), ...recent.map(j => { const o = gQOwner(j);
      return el("div", {class: "qcard done" + (mine(o) ? " mine" : ""), title: tt("Click: shows the result and details of this job"), onclick: () => gQDetail(j.id)},
        el("div", {class: "h"}, el("i", {class: "dot " + (j.status === "done" ? "ok" : "bad")}), qName(j), el("span", {class: "st"}, j.status === "done" ? (j.finished && j.started ? fmt(j.finished - j.started) : tt("done")) : j.status === "canceled" ? tt("canceled") : tt("Error"))),
        mine(o) ? own(o) : el("div", {class: "p"}, jobText(j))); }));
    const keep = pan.scrollTop; gSet(pan, ...kids); pan.scrollTop = keep;
  }
  q.forEach((x, i) => { const card = pan.querySelector('[data-job="' + x.job + '"]'); if (!card) return;
    const c = t.current && t.current.job === x.job ? t.current : null;
    card.querySelector(".st").textContent = c ? Math.floor(c.pct) + " %" : x.running ? tt("starting") : tt("Position {0}", i + 1);
    card.querySelector(".pb i").style.width = (c ? c.pct : 0) + "%";
    card.querySelector(".info").textContent = c ? say(c.phase) + (c.eta != null ? tt(", {0} left", fmt(c.eta)) : "") : x.running ? tt("preparing") : tt("starts in {0}, takes {1}", rough(x.wait), rough(x.est)); });
}
function gExportMenu(btn) {
  const o = G.xopt = G.xopt || {scale: 1, crf: 17};
  const row = (label, key, opts) => el("div", {class: "mrow"}, el("span", {}, label), el("div", {class: "seg"}, opts.map(([v, l]) => el("button", {class: o[key] === v ? "on" : "", onclick: e => { e.stopPropagation(); o[key] = v; popFor = null; gExportMenu(btn); }}, l))));
  const w = Math.round(G.doc.width * o.scale / 2) * 2, h = Math.round(G.doc.height * o.scale / 2) * 2, open = G.doc.clips.filter(c => c.gen && !c.src).length;
  gPop(btn, el("div", {}, el("b", {}, tt("Export film")),
    row(tt("Size"), "scale", [[1, tt("Full")], [0.5, tt("Half")], [0.25, tt("Draft")]]), row(tt("Quality"), "crf", [[17, tt("High")], [21, tt("Medium")], [26, tt("Small")]]),
    el("p", {}, tt("{0} × {1} pixels, {2} frames per second, {3} min, MP4 (H.264, AAC).{4}", w, h, G.doc.fps, gClock(gTotal(), false), open ? tt(" {0}{1} still empty and missing from the film.", open, open === 1 ? tt(" placeholder is") : tt(" placeholders are")) : "")),
    el("button", {class: "mgo", onclick: gExport}, tt("Start export"))));
}
async function gExport() {
  closePop();
  try { await gSave(); const r = await api("/api/studio/projects/" + G.doc.id + "/export", G.xopt || {}); G.exportJob = r.id; G.exportShown = false; gsBar(); toast(tt("Exporting. You can keep working.")); }
  catch (e) { toast(e.message, true); }
}

/* ---------------------------------------------------------------- new items into the timeline */
function gDefaults(md, v) {
  for (const f of SCHEMA[md]) if (f.def !== undefined && v[f.key] === undefined) v[f.key] = f.def;
  v.model = pickModel(st.meta ? st.meta[LIST[md]] || [] : [], v.model, LIST[md]) || v.model;
  if (md === "speech") { delete v.model; return v; }
  if (md !== "music" && !v._fmt) { v.aspect = gAspect(); v._fmt = true; if (md === "video") { const r = G.doc.width / G.doc.height; if (Math.abs(r - 16 / 9) > 0.02) { v.width = Math.round(Math.sqrt(0.9e6 * r) / 32) * 32; v.height = Math.round(Math.sqrt(0.9e6 / r) / 32) * 32; } } }
  return v;
}
function gAddScene() {
  gCommit(doc => {
    const tr = doc.tracks.filter(t => t.kind === "video").slice(-1)[0] || gAddTrack(doc, "video"), n = doc.clips.filter(c => c.type === "scene").length + 1;
    const c = {id: gid(), type: "scene", title: tt("Scene {0}", n), track: tr.id, start: r3(gTrackEnd(doc, tr.id)), dur: 5, fit: "cover", gen: {mode: "video", params: gDefaults("video", {seconds: 5}), status: "", job: null, takes: []}};
    doc.clips.push(c); G.sel = new Set([c.id]); G.pane[c.id] = "gen"; G.t = c.start;
  });
  gReveal();
}
function gAddText() {
  gCommit(doc => {
    const tr = gPickTrack(doc, "text", G.t, 4), c = {id: gid(), type: "text", track: tr.id, dur: 4, start: r3(gFreeStart(doc, tr.id, G.t, 4)), text: Object.assign({}, GTEXT, {content: tt("Your title")}), in: {type: "fade", dur: 0.4}, out: {type: "fade", dur: 0.4}};
    doc.clips.push(c); G.sel = new Set([c.id]); G.pane[c.id] = "text"; G.t = Math.max(G.t, c.start);
  });
}
function gAddGen(md) {
  gCommit(doc => {
    const type = md === "music" || md === "speech" ? "audio" : "image", dur = md === "music" ? Math.max(20, Math.min(120, Math.round(gTotal()) || 30)) : 5, at = md === "music" ? 0 : G.t;
    const tr = gPickTrack(doc, type, at, dur, null, md !== "speech"), p = gDefaults(md, md === "music" ? {seconds: Math.max(20, Math.min(360, Math.round(dur / 10) * 10))} : {});
    const c = {id: gid(), type, name: md === "music" ? tt("Music") : md === "speech" ? tt("Speech") : tt("Image"), track: tr.id, dur, start: r3(gFreeStart(doc, tr.id, at, dur)), gen: {mode: md, params: p, status: "", job: null, takes: []}};
    if (md === "image" && tr !== doc.tracks.filter(t => t.kind === "video").slice(-1)[0]) c.scale = 0.3;
    doc.clips.push(c); G.sel = new Set([c.id]); G.pane[c.id] = "gen";
  });
  gReveal();
}
function gReveal() { const c = gOne(), sc = $("#gs-scroll"); if (!c || !sc) return; const x = c.start * G.zoom; if (x < sc.scrollLeft || x > sc.scrollLeft + sc.clientWidth - GHEAD - 80) sc.scrollLeft = Math.max(0, x - 80); gFrame(); }

/* ---------------------------------------------------------------- media bin */
function gMedia() {
  const seen = new Set(), out = [], add = f => { if (f && f.token && !seen.has(f.token)) { seen.add(f.token); out.push(f); } };
  for (const f of G.doc.media || []) add(f);
  for (const m of G.doc.cast) { add(m.file); for (const f of (m.gen && m.gen.params && m.gen.params.refs) || []) add(f); }
  for (const c of G.doc.clips) { add(c.src); for (const t of (c.gen && c.gen.takes) || []) add(t.file); for (const k of ["first", "last", "refs"]) for (const f of (c.gen && c.gen.params && c.gen.params[k]) || []) add(f); }
  return out;
}
/* ---------------------------------------------------------------- “Project” bin: sorted by purpose instead of a loose pile */
const GBIN_TYPES = [["all", tt("All")], ["image", tt("Images")], ["video", "Videos"], ["audio", tt("Audio")]];
const gSay = t => String(t || "").replace(/\[[^\]]*\]|<[^>]+>/g, " ").replace(/^\s*[\w äöüÄÖÜß]{1,24}:\s/, "").replace(/\s+/g, " ").trim();
function gBinItems() {
  /* Everything in the project, with the place where it is needed. Outside the scenes each file appears only once: at its most important use. */
  const seen = new Set(), g = {scenes: [], speech: [], sound: [], clips: [], more: [], cast: [], old: []};
  const use = (f, x) => { if (!f || !f.token || !f.url) return null; seen.add(f.token); return Object.assign({}, f, x); };
  const mk = (f, x) => f && f.token && seen.has(f.token) ? null : use(f, x);
  const order = id => G.doc.tracks.findIndex(t => t.id === id), clips = G.doc.clips.slice().sort((a, b) => a.start - b.start || order(a.track) - order(b.track));
  let n = 0;
  for (const c of clips) {
    if (c.type === "text") continue;
    const p = (c.gen && c.gen.params) || {};
    if (c.type === "scene") {
      const no = String(++n).padStart(2, "0"), sc = {clip: c, no, title: gName(c), files: [], wait: []}, at = no + " " + sc.title;
      for (const [k, word] of [["first", "Start"], ["last", tt("End")]]) {
        const f = use((p[k] || [])[0], {label: word, note: at + ", " + (k === "first" ? tt("Start image") : tt("End image")), clipId: c.id}), r = (c.refs || {})[k];
        if (f) sc.files.push(f); else if (r && (r.status === "running" || r.status === "waiting")) sc.wait.push([word, tt("running")]); else if (r && r.status === "error") sc.wait.push([word, tt("Error")]);
      }
      const v = use(c.src, {label: c.src && c.src.type === "image" ? tt("Image") : "Video", note: at, clipId: c.id});
      if (v) sc.files.push(v); else if (c.gen && (c.gen.status === "running" || c.gen.status === "waiting")) sc.wait.push(["Video", tt("running")]); else if (c.gen && c.gen.status === "error") sc.wait.push(["Video", tt("Error")]);
      for (const f of p.refs || []) if (!f.cast) { const x = use(f, {label: tt("Reference"), note: tt("{0}, reference image", at), clipId: c.id}); if (x) sc.files.push(x); }
      g.scenes.push(sc);
    } else if (c.src) {
      const kind = c.type === "audio" ? (c.gen && c.gen.mode === "speech" ? "speech" : "sound") : "clips";
      const f = mk(c.src, {label: gName(c), sub: kind === "speech" ? gSay(p.prompt) : kind === "sound" && c.gen ? p.title || gSay(p.tags || p.prompt) : "", note: gName(c), clipId: c.id});
      if (f) g[kind].push(f);
    }
  }
  for (const m of G.doc.cast) { const f = use(m.file, {label: m.name, sub: GCAST[m.kind] || "Person", note: tt("{0} (cast)", m.name), castId: m.id}); if (f) g.cast.push(f); }
  for (const m of G.doc.cast) for (const r of (m.gen && m.gen.params && m.gen.params.refs) || []) { const f = mk(r, {label: tt("Reference: {0}", m.name), note: tt("Reference for {0}", m.name)}); if (f) g.cast.push(f); }
  for (const m of G.doc.media || []) { const f = mk(m, {label: m.name, note: m.name}); if (f) g.more.push(f); }
  for (const c of clips) { const lists = [(c.gen && c.gen.takes) || []].concat(Object.values(c.refs || {}).map(r => (r && r.takes) || []));
    for (const t of lists.flat()) { const f = mk(t && t.file, {label: gName(c), sub: tt("earlier version"), note: tt("{0}, earlier version", gName(c)), clipId: c.id}); if (f) g.old.push(f); } }
  return g;
}
/* Label per file, for the picker dialog: “03 The letter, start image” instead of a nameless image */
function gBinNotes() { const g = gBinItems(), m = new Map(); for (const f of g.scenes.flatMap(s => s.files).concat(g.speech, g.sound, g.clips, g.more, g.cast, g.old)) if (!m.has(f.token)) m.set(f.token, f.note || f.label); return m; }
function gReveal(c) {
  if (!c) return; gsSel([c.id]); const a = c.in && c.in.type && c.in.type !== "none" ? Math.min(c.in.dur || 0.5, c.dur / 2) : 0;
  gSeek(c.start + a + 0.01); const sc = $("#gs-scroll"); if (sc) sc.scrollLeft = Math.max(0, c.start * G.zoom - 60);
}
let gBinAud = null;
function gBinPlay(f, btn) {
  const same = gBinAud && gBinAud.tok === f.token;
  if (gBinAud) { gBinAud.a.pause(); if (gBinAud.btn) gBinAud.btn.textContent = "▶"; gBinAud = null; }
  if (same) return;
  const a = new Audio(f.url); gBinAud = {a, tok: f.token, btn}; btn.textContent = "■";
  a.onended = a.onerror = () => { if (gBinAud && gBinAud.a === a) { if (gBinAud.btn) gBinAud.btn.textContent = "▶"; gBinAud = null; } };
  a.play().catch(() => {});
}
function gsBinProject(bin) {
  if (bin.dataset.view !== "project" || !bin.querySelector(".gs-binbody")) {   // the search field stays in place, otherwise it loses focus while typing
    gSet(bin, gBinTabs(), el("div", {class: "gs-binbar"},
      el("input", {class: "gs-binq", type: "search", placeholder: tt("Search: scene, name, text..."), value: G.binQ || "", oninput: e => { G.binQ = e.target.value; gsBinProject(bin); }}),
      el("div", {class: "gs-bintypes"})), el("div", {class: "gs-binbody"}));
    bin.dataset.view = "project";
  }
  const g = gBinItems(), q = (G.binQ || "").trim(), ty = GBIN_TYPES.some(t => t[0] === G.binType) ? G.binType : "all";
  const hit = (f, more) => (ty === "all" || f.type === ty) && (!q || matches([f.label, f.sub, f.note, f.name, more].filter(Boolean).join(" "), q));
  const all = new Map(); for (const f of g.scenes.flatMap(s => s.files).concat(g.speech, g.sound, g.clips, g.more, g.cast, g.old)) all.set(f.token, f.type);
  const count = k => k === "all" ? all.size : [...all.values()].filter(t => t === k).length;
  gSet(bin.querySelector(".gs-bintypes"), GBIN_TYPES.map(([k, l]) => el("button", {class: ty === k ? "on" : "", disabled: !count(k) && ty !== k, title: k === "all" ? tt("Show all") : tt("Show only {0}", l),
    onclick: () => { G.binType = k; gsBinProject(bin); }}, l, el("small", {}, count(k)))));
  const once = (fn, t) => ({onclick: () => { clearTimeout(t); t = setTimeout(fn, 230); }, ondblclick: () => clearTimeout(t)});   // a click jumps to the clip, a double-click inserts
  const drag = f => ({draggable: "true", ondragstart: e => { e.dataTransfer.setData("application/x-gen-file", JSON.stringify(gSrc(f))); e.dataTransfer.effectAllowed = "copy"; }});
  const jump = f => f.castId ? () => gsSel([], f.castId) : f.clipId ? () => gReveal(gClip(f.clipId)) : null;
  const tip = f => tt("{0}\n{1} Drag: onto the timeline (dropped on a clip of the same kind, it replaces it) or into an image field. Double-click: insert at the playhead.", f.note || f.name, f.castId ? tt("Click: view in the cast.") : f.clipId ? tt("Click: jump to the clip.") : "");
  const tile = f => { const j = jump(f), o = j ? once(j) : {};
    return el("div", Object.assign({class: "gs-t t-" + f.type + (f.clipId && G.sel.has(f.clipId) ? " sel" : ""), "data-clip": f.clipId || null, title: tip(f), onclick: o.onclick, ondblclick: () => { if (o.ondblclick) o.ondblclick(); gAddMedia(f); }}, drag(f)),
      f.type === "video" ? el("video", {src: f.url + "#t=0.1", muted: true, preload: "metadata"}) : f.type === "audio" ? el("span", {class: "au"}, "♪") : el("img", {src: f.url, loading: "lazy", draggable: "false"}),
      el("span", {class: "l"}, f.label + (f.type !== "image" && f.dur ? " " + gClock(f.dur, false) : ""))); };
  const row = f => { const j = jump(f), o = j ? once(j) : {}, on = gBinAud && gBinAud.tok === f.token;
    const b = el("button", {class: "pl", title: tt("Listen"), onclick: e => { e.stopPropagation(); gBinPlay(f, b); }, ondblclick: e => e.stopPropagation()}, on ? "■" : "▶"); if (on) gBinAud.btn = b;
    return el("div", Object.assign({class: "gs-ar" + (f.clipId && G.sel.has(f.clipId) ? " sel" : ""), "data-clip": f.clipId || null, title: tip(f), onclick: o.onclick, ondblclick: () => { if (o.ondblclick) o.ondblclick(); gAddMedia(f); }}, drag(f)),
      b, el("div", {class: "tx"}, el("b", {}, f.label), f.sub ? el("span", {}, f.sub) : null), el("span", {class: "d"}, f.dur ? gClock(f.dur, false) : "")); };
  const item = f => f.type === "audio" ? row(f) : tile(f);
  const fold = G.binFold = G.binFold || {cast: true, old: true};
  const sec = (key, title, n, kids, hint) => !n ? null : el("section", {class: "gs-sec" + (fold[key] && !q ? " shut" : "")},
    el("button", {class: "gs-sech", title: hint || "", onclick: () => { fold[key] = !fold[key]; gsBinProject(bin); }}, el("i", {}, "▾"), el("b", {}, title), el("span", {}, n)), fold[key] && !q ? null : kids);
  const grid = list => { const pics = list.filter(f => f.type !== "audio"), aud = list.filter(f => f.type === "audio"); return [pics.length ? el("div", {class: "gs-tg"}, pics.map(tile)) : null, aud.map(row)]; };
  const scenes = g.scenes.map(s => { const name = s.no + " " + s.title, own = q && matches(name, q), fs = s.files.filter(f => own ? ty === "all" || f.type === ty : hit(f, name)), wait = ty === "all" && (!q || own) ? s.wait : [];
    return fs.length || wait.length || (ty === "all" && (!q || own)) ? el("div", {class: "gs-sc" + (G.sel.has(s.clip.id) ? " sel" : ""), "data-clip": s.clip.id},
      el("button", {class: "gs-sch", title: tt("{0} {1}\nClick: jump to the clip.", s.no, s.title), onclick: () => gReveal(s.clip)}, el("span", {class: "no"}, s.no), el("b", {}, s.title), el("span", {class: "d"}, gClock(s.clip.dur, false))),
      fs.length || wait.length ? el("div", {class: "gs-scf"}, fs.map(tile), wait.map(w => el("span", {class: "gs-wait" + (w[1] === tt("Error") ? " err" : "")}, w[0], el("small", {}, w[1])))) : el("div", {class: "gs-scnone"}, tt("no images yet"))) : null; }).filter(Boolean);
  const F = k => g[k].filter(f => hit(f)), body = bin.querySelector(".gs-binbody"), parts = [
    sec("scenes", tt("Scenes"), scenes.length, scenes, tt("Every scene with start image, end image and video, in film order")),
    sec("speech", tt("Speech"), F("speech").length, F("speech").map(row), tt("Speech clips on the timeline")),
    sec("sound", tt("Music and audio"), F("sound").length, F("sound").map(item), tt("Music and other audio clips on the timeline")),
    sec("clips", tt("Images and videos"), F("clips").length, grid(F("clips")), tt("Images and videos on the timeline that are not scenes")),
    sec("more", tt("More files"), F("more").length, grid(F("more")), tt("Imported or saved as a still frame, not on the timeline yet")),
    sec("cast", tt("Cast"), F("cast").length, grid(F("cast")), tt("Cast images and their references")),
    sec("old", tt("Earlier versions"), F("old").length, grid(F("old")), tt("Older results that are no longer in the film"))].filter(Boolean);
  gSet(body, parts,
    !all.size ? el("div", {class: "gs-hint"}, tt("Everything in the project collects here. Drag files from your computer onto the timeline or bring them in with “Import”.")) : !parts.length ? el("div", {class: "gs-hint"}, tt("There is nothing like that in this project.")) : null,
    G.uploading ? el("div", {class: "gs-hint"}, tt("Uploading...")) : null,
    parts.length ? el("div", {class: "gs-binfoot"}, tt("Click: jump to the clip. Drag: onto the timeline (dropped on a clip of the same kind, it replaces it) or into an image field. Double-click: insert at the playhead.")) : null);
}
/* The history in the bin, with the same search as in the sidebar of the other tabs. A click shows the result large with references, prompt and settings.
   A double-click inserts it, so the click waits briefly. */
function gsBinHistory(bin) {
  if (!bin.contains(HIST.head)) { gSet(bin, gBinTabs(), HIST.head, el("div", {class: "gs-mgrid"})); bin.dataset.view = "history"; HIST.show(bin.lastElementChild); }
  const box = bin.lastElementChild, lines = HIST.lines(), words = HIST.words(), top = box.scrollTop; if (box.dataset.rev === String(HIST.rev)) return;
  let clickT = 0;
  const open = (j, f) => () => { clearTimeout(clickT); clickT = setTimeout(() => gQDetail(j.id, {job: j, file: f}), 230); }, put = f => () => { clearTimeout(clickT); gAddMedia(f); };
  const tip = j => hitTip(j) + "\n" + tt("Click: view large, with prompt and settings. Drag: onto the timeline (dropped on a clip of the same kind, it replaces it) or into an image field. Double-click: insert at the playhead.");
  const tile = (j, f) => el("div", {class: "gs-m t-" + f.type + " ty-" + j.type, title: tip(j), ...dragFile(f), onclick: open(j, f), ondblclick: put(f),
    onmouseenter: e => { const v = e.currentTarget.querySelector("video"); if (v && !gQD) v.play().catch(() => {}); }, onmouseleave: e => { const v = e.currentTarget.querySelector("video"); if (v) v.pause(); }},
    f.type === "video" ? el("video", {src: f.url + "#t=0.1", muted: true, loop: true, preload: "metadata"}) : f.type === "audio" ? el("span", {class: "au"}, "♪") : el("img", {src: f.url, loading: "lazy", draggable: "false"}),
    f.type === "audio" && (songTitle(j) || jobText(j)) ? el("span", {class: "nm"}, (songTitle(j) || jobText(j)).slice(0, 60)) : null, el("span", {class: "b"}, shortModel(j)),
    el("span", {class: "k"}, (f.type === "audio" ? j.type === "stems" ? stemName(j, f) : typeName(j.type) : f.type === "video" ? "Video" : tt("Image")) + (f.dur ? " " + gClock(f.dur, false) : "")));
  box.classList.toggle("lines", lines); box.dataset.rev = HIST.rev;
  gSet(box, HIST.empty(), HIST.nodes(j => j.files.map(f => lines ? hitRow(j, f, {words, each: true, tip: tip(j), click: open(j, f), dbl: put(f)}) : tile(j, f))), HIST.tail()); box.scrollTop = top;
}
/* ---------------------------------------------------------------- cast in the bin */
function gCastCommit(fn, o) { gCommit(fn, o); gsBin(); }
function gCastAdd() {
  const m = {id: gid("k"), name: tt("New character"), kind: "person", file: null, gen: {params: gDefaults("image", {aspect: "1:1", _fmt: true}), status: "", job: null}};
  gCommit(doc => { doc.cast.push(m); G.sel = new Set(); }); G.bin = "cast"; gsSel([], m.id); gsBin();
  const nm = $("#gs-insphead .nm"); if (nm) { nm.focus(); nm.select(); }
}
/* The cast images large and uncropped, for browsing */
function gCastView(id) {
  const list = G.doc.cast.filter(m => m.file), i = list.findIndex(m => m.id === id);
  if (i >= 0) mediaBox(list.map(m => Object.assign({}, m.file, {type: "image", label: m.name + "  ·  " + (GCAST[m.kind] || "Person")})), i);
}
function gCastTile(m) {
  const t = gCastState(m);
  return el("div", {class: "gs-m gs-cm k-" + (m.kind || "person") + (G.castSel === m.id && !G.sel.size ? " sel" : ""), "data-id": m.id, draggable: m.file ? "true" : "false",
    title: tt("{0} ({1})\nClick: view and edit.{2} Drag: into an image field as a reference image.", m.name, GCAST[m.kind] || "Person", m.file ? tt(" Double-click: view large.") : ""),
    ondblclick: () => gCastView(m.id),
    ondragstart: e => { if (!m.file) return e.preventDefault(); e.dataTransfer.setData("application/x-gen-file", JSON.stringify(gCastRef(m))); e.dataTransfer.effectAllowed = "copy"; },
    onclick: () => gsSel([], m.id)},
    m.file ? el("img", {src: m.file.url, loading: "lazy", draggable: "false"}) : el("span", {class: "ph"}, (m.name || "?").trim().slice(0, 1).toUpperCase()),
    el("span", {class: "badge", hidden: !t, "data-k": t === tt("Error") ? "err" : "run"}, t), el("span", {class: "k"}, GCAST[m.kind] || "Person"), el("span", {class: "nm"}, m.name));
}
const gBinTabs = () => [el("input", {type: "file", id: "gs-file", hidden: true, multiple: true, accept: "image/*,video/*,audio/*,.flac,.m4a,.ogg", onchange: async e => { const fs = [...e.target.files]; e.target.value = ""; for (const f of fs) await gUpload(f); G.bin = "project"; gsBin(); }}),
  el("div", {class: "gs-bintabs"}, [["cast", tt("Cast")], ["project", tt("Project")], ["history", tt("History")]].map(([k, l]) => el("button", {class: G.bin === k ? "on" : "",
  title: k === "cast" ? tt("People, objects and locations of this film") : k === "project" ? tt("Everything in this project") : tt("Everything you have generated in SUPRfox"), onclick: () => { G.bin = k; gsBin(); }}, l)))];
function gsBin() {
  const bin = $("#gs-bin"); if (!bin || !G.doc) return;
  if (G.bin === "project") return gsBinProject(bin);
  if (G.bin === "history") return gsBinHistory(bin);
  bin.dataset.view = G.bin;
  gSet(bin, gBinTabs(),
    el("div", {class: "gs-mgrid"}, G.doc.cast.map(gCastTile),
      el("button", {class: "gs-m gs-castadd", title: tt("Create a person, object or location for this film"), onclick: gCastAdd}, el("i", {}, "+"), tt("New")),
      el("div", {class: "gs-hint"}, G.doc.cast.length ? tt("When generating an image, pick who or what appears in it under “Cast”.") : tt("Create the people, objects and locations here that appear in several scenes. Each gets an image (generated, from the history or from your computer). When you generate the scene images, just select them and they look the same everywhere."))));
}

/* ---------------------------------------------------------------- picker dialog: a click into an image field shows what already exists */
function gPick(o) {
  /* o: accept, max (free slots), multi, key (field), have (tokens in the field), pick(files), browse() */
  const doc = G.on && G.doc ? G.doc : null;       // outside the studio (Image, Video, Music, Speech tabs) there is only the history
  const word = ({image: tt("Image"), video: "Video", audio: tt("Audio")})[o.accept], cast = doc && o.accept === "image" ? doc.cast.filter(m => m.file) : [];
  const room = Math.max(1, o.max || 1), multi = !!o.multi && room > 1, link = o.key === "refs";
  const grid = el("div", {class: "gs-pickgrid"}), seg = el("div", {class: "seg"}), find = el("div", {class: "gs-pickfind"}), count = el("span", {class: "n"}), apply = el("button", {class: "act pri", onclick: () => done(S.sel)}, tt("Apply"));
  const root = el("div", {class: "gs-pick", onpointerdown: e => { if (e.target === root) S.close(); }}, el("div", {class: "gs-pickbox"},
    el("div", {class: "gs-pickhead"}, el("b", {}, tt("Choose {0}", lower(word))), seg, el("button", {class: "gs-pickx", title: tt("Close (Esc)"), onclick: () => S.close()}, "×")), find, grid,
    el("div", {class: "gs-pickfoot"}, el("button", {class: "act", title: tt("Upload a file from this computer"), onclick: () => { S.close(); o.browse(); }}, tt("Upload from computer")), count, multi ? apply : null)));
  const S = G.pick = {tab: !doc ? "history" : link && cast.length ? "cast" : gMedia().some(f => f.type === o.accept) ? "project" : "history", q: "", sel: [], close: () => { root.remove(); G.pick = null; }};
  const done = list => { S.close(); if (list.length) o.pick(list.map(f => link && f.cast ? Object.assign(gSrc(f), {cast: f.cast, label: f.label}) : gSrc(f))); };
  const notes = doc ? gBinNotes() : new Map(), tabs = doc ? [o.accept === "image" ? ["cast", tt("Cast")] : null, ["project", tt("Project")], ["history", tt("History")]].filter(Boolean) : [["history", tt("History")]];
  const hist = finder({kind: o.accept, changed: () => { if (S.tab === "history") S.hits(); }}), [field] = findField(tt("Search ..."), FI_BASIC, null, v => { S.q = v.trim(); S.hits(); });
  const used = f => (o.have || []).includes(f.token);
  const take = f => { if (used(f)) return; if (!multi) return done([f]); if (S.sel.some(x => x.token === f.token)) S.sel = S.sel.filter(x => x.token !== f.token); else if (S.sel.length < room) S.sel.push(f); else return toast(tt("This field only has room for {0} more.", room)); S.marks(); };
  const tile = (f, name, tip, type) => el("button", {type: "button", class: "gs-pt t-" + f.type + (type ? " ty-" + type : ""), "data-tok": f.token, disabled: used(f), title: used(f) ? tt("Already in this field") : tip || name || f.name, onclick: () => take(f)},
    f.type === "video" ? el("video", {src: f.url + "#t=0.1", muted: true, preload: "metadata"}) : f.type === "audio" ? el("span", {class: "au"}, "♪", type ? el("em", {}, typeName(type)) : null) : el("img", {src: f.url, loading: "lazy"}), name ? el("span", {class: "nm"}, name) : null, el("i", {class: "ck"}, "✓"));
  /* S.render builds the tab, S.hits fills it with what matches the search, S.marks shows what is selected. The search field stays where it is meanwhile. */
  S.render = () => {
    gSet(seg, tabs.map(([k, l]) => el("button", {class: S.tab === k ? "on" : "", onclick: () => { S.tab = k; S.render(); }}, l))); gSet(find, S.tab === "history" ? hist.head : field); grid.scrollTop = 0;
    if (S.tab === "history") hist.show(grid);
    S.hits(); if (matchMedia("(hover: hover)").matches) find.querySelector("input").focus();
  };
  S.hits = () => {
    const past = S.tab === "history", lines = past && hist.lines(), words = hist.words(), top = grid.scrollTop; grid.classList.toggle("lines", lines);
    if (past) gSet(grid, hist.empty(), hist.nodes(j => j.files.filter(f => f.type === o.accept).map(f => lines ? hitRow(j, f, {words, each: true, cls: used(f) ? " used" : "", tip: used(f) ? tt("Already in this field") : null, click: () => take(f)}) : tile(f, f.type === "image" ? "" : (songTitle(j) || jobText(j) || f.name) + (j.type === "stems" ? ": " + stemName(j, f) : ""), hitTip(j), j.type))), hist.tail());
    else {
      const all = S.tab === "cast" ? cast.map(gCastRef) : gMedia().filter(f => f.type === o.accept).map(f => notes.has(f.token) ? Object.assign({}, f, {label: notes.get(f.token)}) : f), list = all.filter(f => matches([f.label, f.note, f.name].filter(Boolean).join(" "), S.q));
      gSet(grid, list.map(f => tile(f, f.label || (f.type !== "image" ? f.name : ""), f.label || f.note)), list.length ? null : el("div", {class: "gs-hint"}, all.length ? tt("Nothing found.") : S.tab === "cast" ? tt("There are no images in the cast yet. Create people and objects under “Cast” in the bin on the left.") : tt("Nothing like that in this project yet.")));
    }
    grid.scrollTop = top; S.marks();
  };
  S.marks = () => {
    for (const x of grid.querySelectorAll("[data-tok]")) x.classList.toggle("on", S.sel.some(f => f.token === x.dataset.tok));
    count.textContent = multi ? tt("{0} of up to {1} selected", S.sel.length, room) : ""; apply.disabled = !S.sel.length;
  };
  document.body.append(root); S.render();
}

/* ---------------------------------------------------------------- tools above the timeline */
function gUnder() { return G.doc.clips.filter(c => G.t > c.start + 0.05 && G.t < c.start + c.dur - 0.05); }
function gActSplit() {
  const under = gUnder(), list = under.filter(c => G.sel.has(c.id)); const todo = list.length ? list : under;
  if (!todo.length) return toast(tt("There is nothing to split under the playhead."));
  gCommit(doc => { for (const c of todo) gSplitAt(doc, c, G.t); });
}
function gActDelete(ripple) {
  const list = gSel(); if (!list.length) return;
  gCommit(doc => { doc.clips = doc.clips.filter(c => !G.sel.has(c.id)); if (ripple) for (const c of list.slice().sort((a, b) => b.start - a.start)) gCloseGap(doc, c); G.sel = new Set(); });
}
function gActCopy(cut) {
  const list = gSel(); if (!list.length) return;
  const t0 = Math.min(...list.map(c => c.start)); G.board = list.map(c => Object.assign(JSON.parse(JSON.stringify(c)), {rel: c.start - t0}));
  if (cut) gActDelete(false); else toast(list.length === 1 ? tt("Clip copied.") : tt("{0} clips copied.", list.length));
  gsTools();
}
function gFresh(c) { const n = JSON.parse(JSON.stringify(c)); n.id = gid(); n.xf = 0; delete n.rel; delete n.stems; if (n.gen) { n.gen.job = null; if (n.gen.status === "running" || n.gen.status === "waiting") n.gen.status = n.src ? "done" : ""; for (const r of Object.values(n.refs || {})) { r.job = null; if (r.status === "running") r.status = ""; } } return n; }
function gActPaste() {
  if (!G.board.length) return;
  gCommit(doc => { const ids = []; for (const b of G.board) { const n = gFresh(b), start = G.t + b.rel, tr = gPickTrack(doc, n.type, start, n.dur, n.track); n.track = tr.id; n.start = r3(gFreeStart(doc, tr.id, start, n.dur)); doc.clips.push(n); ids.push(n.id); } G.sel = new Set(ids); });
}
function gActDup() {
  const list = gSel(); if (!list.length) return;
  gCommit(doc => { const ids = []; for (const c of list) { const n = gFresh(c); n.start = r3(gFreeStart(doc, c.track, c.start + c.dur, c.dur)); doc.clips.push(n); ids.push(n.id); } G.sel = new Set(ids); });
}
function gActDetach() {
  const list = gSel().filter(c => gKind(c.type) === "video" && c.src && c.src.type === "video" && c.src.audio !== false && !gv(c, "mute"));
  if (!list.length) return toast(tt("Select a video with audio for this."));
  gCommit(doc => { const ids = []; for (const c of list) {
    const tr = gPickTrack(doc, "audio", c.start, c.dur), a = {id: gid(), type: "audio", name: tt("Audio: {0}", gName(c)), src: c.src, track: tr.id, start: c.start, dur: c.dur, off: gv(c, "off"), speed: gv(c, "speed"), vol: gv(c, "vol"), afIn: gv(c, "afIn"), afOut: gv(c, "afOut"), pitch: gPitch(c)};
    if (c.eq) a.eq = JSON.parse(JSON.stringify(c.eq));
    doc.clips.push(a); c.mute = true; ids.push(a.id); } G.sel = new Set(ids); });
  toast(tt("The audio is now a separate clip on the audio track, and the video is muted."));
}
function gPrev(c) { return G.doc.clips.filter(k => k.track === c.track && k.id !== c.id && k.start <= c.start).sort((a, b) => b.start - a.start)[0]; }
function gActXfade() {
  const c = gOne(), prev = c && gPrev(c); if (!c || !prev) return toast(tt("Select the second of two clips on one track."));
  gCommit(doc => { const d = Math.min(gv(c, "xf") > 0 ? c.xf : 0.6, prev.dur / 2, c.dur / 2);
    gRipple(doc, c.track, c.start, (prev.start + prev.dur - d) - c.start, [prev.id]); c.xf = r3(d); c.afIn = r3(d); prev.afOut = r3(d); if (gKind(c.type) === "video") c.in = {type: (c.in && c.in.type !== "none" && c.in.type) || "fade", dur: r3(d)}; });
  toast(tt("Crossfade added. Type and duration are on the right under “Fade in”."));
}
async function gActFreeze() {
  const c = gUnder().concat(G.doc.clips.filter(k => G.t >= k.start && G.t < k.start + k.dur)).find(k => gKind(k.type) === "video" && k.src && k.src.type === "video" && (!G.sel.size || G.sel.has(k.id)));
  if (!c) return toast(tt("Move the playhead onto a video."));
  try { const f = await api("/api/studio/frame", {token: c.src.token, t: gv(c, "off") + (G.t - c.start) * gv(c, "speed")}); (G.doc.media = G.doc.media || []).unshift(gSrc(f)); G.bin = "project"; gDirty(); gsBin(); toast(tt("The still frame is in the media bin. Drag it onto the timeline or into a start or end image.")); }
  catch (e) { toast(e.message, true); }
}
function gsTools() {
  const box = $("#gs-tools"); if (!box || !G.doc) return;
  const n = G.sel.size, one = gOne(), b = (label, title, fn, off, cls) => el("button", {class: "tl " + (cls || ""), title, disabled: !!off, onclick: fn}, label);
  box.replaceChildren(
    b(tt("Undo##short"), tt("Undo (Ctrl+Z)"), () => gUndo(false), !G.undo.length), b(tt("Redo"), tt("Redo (Ctrl+Shift+Z)"), () => gUndo(true), !G.redo.length), el("i", {class: "sep"}),
    b(tt("Split"), tt("Cut at the playhead (S). With no selection, all clips under the playhead are split."), gActSplit),
    b(tt("Copy"), tt("Copy selection (Ctrl+C)"), () => gActCopy(false), !n), b(tt("Cut"), tt("Cut selection (Ctrl+X)"), () => gActCopy(true), !n),
    b(tt("Paste"), tt("Paste at the playhead (Ctrl+V)"), gActPaste, !G.board.length), b(tt("Duplicate"), tt("Insert the selection again right after it (Ctrl+D)"), gActDup, !n),
    b(tt("Delete"), tt("Delete selection (Del). The gap stays."), () => gActDelete(false), !n, "danger"), b(tt("Ripple delete"), tt("Delete selection and move everything after it up (Shift+Del)"), () => gActDelete(true), !n), el("i", {class: "sep"}),
    b(tt("Detach audio"), tt("Put a video's audio on an audio track as its own clip. Then you can cut and move picture and audio separately."), gActDetach, !n),
    b(tt("Crossfade"), tt("Let the selected clip fade in smoothly from the clip before it. It moves a bit over that clip's end to do so."), gActXfade, !one),
    b(tt("Still frame"), tt("Save the frame under the playhead as a photo in the media bin, for example as the start image of the next scene"), gActFreeze), el("span", {class: "grow"}),
    el("button", {class: "tl tog" + (G.snap ? " on" : ""), title: tt("Snap to clip edges and the playhead"), onclick: () => { G.snap = !G.snap; gsTools(); }}, tt("Snap")),
    b("−", tt("Zoom out timeline (Ctrl+mouse wheel)"), () => gZoom(G.zoom / 1.3)), el("input", {type: "range", class: "zoom", min: "6", max: "400", step: "1", value: String(Math.round(G.zoom)), style: "--fill:" + (Math.log(G.zoom / 6) / Math.log(400 / 6) * 100) + "%", title: tt("Timeline zoom"),
      oninput: e => gZoom(Number(e.target.value))}), b("+", tt("Zoom in timeline"), () => gZoom(G.zoom * 1.3)), b(tt("Fit all"), tt("Fit the whole film to the width"), gZoomFit));
}

/* ---------------------------------------------------------------- properties: building blocks */
function gField(label, ctl, o = {}) { return el("div", {class: "f" + (o.half ? " half" : "")}, el("div", {class: "lab"}, el("span", {}, label), o.val, o.help && qbtn(label, o.help)), ctl); }
function gSlider(c, label, cur, set, min, max, step, show, o = {}) {
  const val = el("span", {class: "val"}, show(cur)), fill = v => ((v - min) / (max - min) * 100) + "%";
  const inp = el("input", {type: "range", min, max, step, value: cur, style: "--fill:" + fill(cur), oninput: e => { const v = Number(e.target.value); e.target.style.setProperty("--fill", fill(v)); val.textContent = show(v); gCommit(() => set(v), {key: c.id + label, keep: true}); },
    ondblclick: () => { if (o.reset != null) { gCommit(() => set(o.reset)); } }});
  return gField(label, inp, {half: o.half, val, help: o.help});
}
function gChips(label, opts, cur, pick, o = {}) { return gField(label, el("div", {class: "chips small"}, opts.map(([v, l]) => el("button", {type: "button", class: cur === v ? "on" : "", onclick: () => pick(v)}, l))), o); }
function gToggle(label, on, fn, o = {}) { return el("div", {class: "f" + (o.half ? " half" : "")}, el("button", {type: "button", class: "toggle" + (on ? " on" : ""), onclick: fn}, el("i"), label)); }
function gNum(c, label, cur, set, o = {}) { return gField(label, el("input", {type: "number", value: cur, min: o.min, max: o.max, step: o.step || 0.1, onchange: e => { const v = Number(e.target.value); if (isFinite(v)) gCommit(() => set(v)); }}), {half: true, help: o.help}); }
function gColor(c, label, cur, set) { return gField(label, el("input", {type: "color", class: "gs-color", value: cur, oninput: e => gCommit(() => set(e.target.value), {key: c.id + label, keep: true})}), {half: true}); }
const gDiv = t => el("div", {class: "divider"}, t);
const ANIM_IN = [["none", tt("None")], ["fade", tt("Fade")], ["slide-left", tt("From left")], ["slide-right", tt("From right")], ["slide-up", tt("From top")], ["slide-down", tt("From bottom")], ["zoom", "Zoom"]];
const ANIM_OUT = [["none", tt("None")], ["fade", tt("Fade")], ["slide-left", tt("To left")], ["slide-right", tt("To right")], ["slide-up", tt("To top")], ["slide-down", tt("To bottom")], ["zoom", "Zoom"]];
const pct = v => Math.round(v * 100) + " %", secs = v => dec(v.toFixed(1)) + " s";

/* ---------------------------------------------------------------- audio: volume, transpose, equalizer, split stems */
const gHasSound = c => c.type === "audio" || !!(c.src && c.src.type === "video" && c.src.audio !== false);
/* Equalizer presets: [key, name, level per band in dB, high-pass in Hz, low-pass in Hz, purpose] */
const EQ_PRESETS = [
  ["flat", "Neutral", [0, 0, 0, 0, 0, 0, 0, 0, 0, 0], 0, 0, tt("No changes.")],
  ["phone", tt("Phone"), [0, 0, 0, 0, -2, 4, 6, 2, 0, 0], 400, 3200, tt("A voice like on a phone handset: no lows, no highs, boosted mids.")],
  ["radio", tt("Old radio"), [0, 0, 0, -2, 2, 4, 3, 0, 0, 0], 200, 5000, tt("Small speaker: thin and mid-heavy, but wider than a phone.")],
  ["megaphone", tt("Megaphone"), [0, 0, 0, 0, 3, 8, 6, 0, 0, 0], 500, 4000, tt("Narrow and sharp in the mids, like a public announcement.")],
  ["wall", tt("Next room"), [3, 3, 2, 0, -4, -9, -12, -14, -16, -18], 0, 600, tt("Muffled as through a wall: music or voices from next door.")],
  ["voice", tt("Clearer voice"), [0, 0, -1, -3, -1, 0, 2, 4, 2, 1], 80, 0, tt("Removes boom and improves intelligibility.")],
  ["warm", tt("Warmer voice"), [0, 1, 3, 2, 0, 0, -1, -1, -2, -2], 0, 0, tt("More body, less harshness.")],
  ["room", tt("Room for speech"), [0, 0, 0, 0, -1, -3, -5, -4, -1, 0], 0, 0, tt("For music under a speaker: lowers the range where voices sit.")],
  ["bass", tt("More bass"), [5, 6, 4, 2, 0, 0, 0, 0, 0, 0], 0, 0, tt("Boosts the lows.")],
  ["air", tt("More treble"), [0, 0, 0, 0, 0, 0, 1, 3, 5, 6], 0, 0, tt("More sparkle and air.")],
  ["loud", tt("Scooped"), [5, 4, 2, 0, -2, -2, 0, 2, 4, 5], 0, 0, tt("Bass and treble boosted, mids pulled back: sounds fuller at low volume.")],
  ["rumble", tt("Remove rumble"), [0, 0, 0, 0, 0, 0, 0, 0, 0, 0], 90, 0, tt("Cuts footsteps, wind and hum below 90 Hz.")],
  ["highpass", tt("High-pass"), [0, 0, 0, 0, 0, 0, 0, 0, 0, 0], 300, 0, tt("Only lets through what is above 300 Hz: thin, without bass. Set the limit with “Cut lows”.")],
  ["lowpass", tt("Low-pass"), [0, 0, 0, 0, 0, 0, 0, 0, 0, 0], 0, 2000, tt("Only lets through what is below 2 kHz: muffled, without highs. Set the limit with “Cut highs”.")]];
const EQ_LO = [0, 40, 60, 80, 90, 100, 120, 150, 200, 250, 300, 400, 500, 650, 800, 1000], EQ_HI = [0, 16000, 12000, 10000, 8000, 6500, 5000, 4000, 3200, 2500, 2000, 1500, 1000, 800, 600, 400];
const gHz = f => f >= 1000 ? dec(f / 1000) + " kHz" : f + " Hz", gDb = v => (v > 0 ? "+" : v < 0 ? "−" : "") + dec(Math.abs(v).toFixed(1)) + " dB";
/* Frequency response in dB at f: the same filter formulas (RBJ) that preview (BiquadFilter) and export (ffmpeg) use */
function gEqDb(e, f) {
  if (!e) return 0;
  const w = 2 * Math.PI * f / 48000, mag = (b, a) => 10 * Math.log10((Math.pow(b[0] + b[1] * Math.cos(w) + b[2] * Math.cos(2 * w), 2) + Math.pow(b[1] * Math.sin(w) + b[2] * Math.sin(2 * w), 2)) / (Math.pow(a[0] + a[1] * Math.cos(w) + a[2] * Math.cos(2 * w), 2) + Math.pow(a[1] * Math.sin(w) + a[2] * Math.sin(2 * w), 2)));
  let db = 0;
  e.g.forEach((g, i) => { if (Math.abs(g) < 0.05) return; const w0 = 2 * Math.PI * EQ_BANDS[i] / 48000, A = Math.pow(10, g / 40), al = Math.sin(w0) / (2 * EQ_Q), c0 = Math.cos(w0); db += mag([1 + al * A, -2 * c0, 1 - al * A], [1 + al / A, -2 * c0, 1 - al / A]); });
  for (const [fc, hp] of [[e.lo, true], [e.hi, false]]) { if (!fc) continue; const w0 = 2 * Math.PI * fc / 48000, al = Math.sin(w0) / (2 * 0.7071), c0 = Math.cos(w0), a = [1 + al, -2 * c0, 1 - al];
    db += 2 * mag(hp ? [(1 + c0) / 2, -(1 + c0), (1 + c0) / 2] : [(1 - c0) / 2, 1 - c0, (1 - c0) / 2], a); }
  return db;
}
function gEqEdit(c) { if (!c.eq) c.eq = {on: true, g: EQ_BANDS.map(() => 0), lo: 0, hi: 0}; c.eq.g = EQ_BANDS.map((_, i) => Number((c.eq.g || [])[i]) || 0); return c.eq; }
const gEqPreset = c => { const e = c.eq; return !e ? "flat" : (EQ_PRESETS.find(p => p[2].every((g, i) => Math.abs(g - (Number((e.g || [])[i]) || 0)) < 0.05) && p[3] === (e.lo || 0) && p[4] === (e.hi || 0)) || [""])[0]; };
/* The curve to grab: each point is a band, dragging up and down changes its level, double-click resets it */
function gEqGraph(c, onchange) {
  const cv = el("canvas", {class: "gs-eq", title: tt("Drag a point up or down: level of this band. Double-click: back to 0 dB.")}), read = el("span", {class: "val"}, ""), RANGE = 20, F0 = 20, F1 = 20000;
  const X = (f, w) => Math.log(f / F0) / Math.log(F1 / F0) * w, Y = (db, h) => h / 2 - db / RANGE * (h / 2 - 12);
  let hot = -1;
  const draw = () => {
    const r = cv.getBoundingClientRect(), d = window.devicePixelRatio || 1, w = Math.max(60, r.width), h = Math.max(60, r.height); if (cv.width !== Math.round(w * d)) { cv.width = Math.round(w * d); cv.height = Math.round(h * d); }
    const g = cv.getContext("2d"), css = getComputedStyle(cv), col = css.getPropertyValue("--gs-audio").trim() || "#5fe0b0", line = css.getPropertyValue("--line2").trim() || "#333", dim = css.getPropertyValue("--dim").trim() || "#777";
    const e = gEq(c), off = c.eq && c.eq.on === false, raw = c.eq ? {g: EQ_BANDS.map((_, i) => Number((c.eq.g || [])[i]) || 0), lo: c.eq.lo || 0, hi: c.eq.hi || 0} : null, shown = off ? raw : e;
    g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, w, h); g.lineWidth = 1; g.font = "9px ui-monospace, monospace"; g.textBaseline = "middle";
    for (const db of [-12, -6, 0, 6, 12]) { g.strokeStyle = line; g.globalAlpha = db === 0 ? 0.9 : 0.4; g.beginPath(); g.moveTo(0, Math.round(Y(db, h)) + 0.5); g.lineTo(w, Math.round(Y(db, h)) + 0.5); g.stroke(); g.globalAlpha = 1; g.fillStyle = dim; g.textAlign = "left"; if (db) g.fillText((db > 0 ? "+" : "−") + Math.abs(db), 3, Y(db, h) - 6); }
    g.textAlign = "center"; EQ_BANDS.forEach((f, i) => { g.strokeStyle = line; g.globalAlpha = 0.25; g.beginPath(); g.moveTo(Math.round(X(f, w)) + 0.5, 0); g.lineTo(Math.round(X(f, w)) + 0.5, h - 11); g.stroke(); g.globalAlpha = 1; g.fillStyle = dim; g.fillText(f >= 1000 ? f / 1000 + "k" : f, X(f, w), h - 5); });
    const pts = []; for (let x = 0; x <= w; x += 2) pts.push([x, Y(Math.max(-RANGE * 1.4, Math.min(RANGE * 1.4, gEqDb(shown, F0 * Math.pow(F1 / F0, x / w)))), h)]);
    g.globalAlpha = off ? 0.35 : 1; g.beginPath(); g.moveTo(0, Y(0, h)); pts.forEach(p => g.lineTo(p[0], p[1])); g.lineTo(w, Y(0, h)); g.closePath(); g.fillStyle = col; g.globalAlpha *= 0.16; g.fill();
    g.globalAlpha = off ? 0.35 : 1; g.beginPath(); pts.forEach((p, i) => i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])); g.strokeStyle = col; g.lineWidth = 2; g.lineJoin = "round"; g.stroke();
    EQ_BANDS.forEach((f, i) => { const v = raw ? raw.g[i] : 0; g.beginPath(); g.arc(X(f, w), Y(v, h), i === hot ? 6 : 4.5, 0, 7); g.fillStyle = i === hot ? "#fff" : col; g.fill(); g.lineWidth = 1.5; g.strokeStyle = "#08090a"; g.stroke(); });
    g.globalAlpha = 1;
    read.textContent = hot >= 0 ? gHz(EQ_BANDS[hot]) + ": " + gDb(raw ? raw.g[hot] : 0) : "";
  };
  const band = ev => { const r = cv.getBoundingClientRect(), x = ev.clientX - r.left; let best = 0; EQ_BANDS.forEach((f, i) => { if (Math.abs(X(f, r.width) - x) < Math.abs(X(EQ_BANDS[best], r.width) - x)) best = i; }); return best; };
  const put = ev => { const r = cv.getBoundingClientRect(), db = Math.max(-18, Math.min(18, (r.height / 2 - (ev.clientY - r.top)) / (r.height / 2 - 12) * RANGE)), v = Math.abs(db) < 0.6 ? 0 : Math.round(db * 2) / 2;
    gCommit(() => { const e = gEqEdit(c); e.on = true; e.g[hot] = v; delete e.preset; }, {key: c.id + "eq", keep: true}); draw(); };
  let drag = false;
  cv.addEventListener("pointerdown", ev => { hot = band(ev); drag = true; cv.setPointerCapture(ev.pointerId); put(ev); });
  cv.addEventListener("pointermove", ev => { if (drag) put(ev); else { const b = band(ev); if (b !== hot) { hot = b; draw(); } } });
  cv.addEventListener("pointerup", () => { if (drag) { drag = false; onchange(); } });
  cv.addEventListener("pointerleave", () => { if (!drag && hot >= 0) { hot = -1; draw(); } });
  cv.addEventListener("dblclick", ev => { hot = band(ev); gCommit(() => { gEqEdit(c).g[hot] = 0; }); });
  new ResizeObserver(draw).observe(cv); requestAnimationFrame(draw);
  return {cv, read, draw};
}
const PITCH_NAMES = {1: tt("semitone"), 2: tt("whole tone"), 3: tt("minor third"), 4: tt("major third"), 5: tt("perfect fourth"), 6: tt("tritone"), 7: tt("perfect fifth"), 8: tt("minor sixth"), 9: tt("major sixth"), 10: tt("minor seventh"), 11: tt("major seventh"), 12: tt("octave")};
const gPitchText = n => n === 0 ? "Original" : (n > 0 ? "+" : "−") + Math.abs(n) + (Math.abs(n) === 1 ? tt(" semitone") : tt(" semitones")) + (Math.abs(n) > 1 ? " (" + PITCH_NAMES[Math.abs(n)] + (n > 0 ? tt(" up") : tt(" down")) + ")" : n > 0 ? tt(" up") : tt(" down"));
function gPitchField(c) {
  const cur = gPitch(c), val = el("span", {class: "val"}, gPitchText(cur)), set = v => { v = Math.max(-12, Math.min(12, Math.round(v))); if (v !== gPitch(c)) gCommit(() => { c.pitch = v; }); }, fill = v => ((v + 12) / 24 * 100) + "%";
  const inp = el("input", {type: "range", min: -12, max: 12, step: 1, value: cur, style: "--fill:" + fill(cur), oninput: e => { const v = Number(e.target.value); e.target.style.setProperty("--fill", fill(v)); val.textContent = gPitchText(v); },
    onchange: e => set(Number(e.target.value)), ondblclick: () => set(0)});       // only on release: every step makes the computer re-render the audio
  const step = (d, t) => el("button", {type: "button", class: "gs-step", title: t, disabled: (d < 0 ? cur <= -12 : cur >= 12) || null, onclick: () => set(gPitch(c) + d)}, d < 0 ? "−" : "+");
  return gField(tt("Transpose"), el("div", {class: "gs-pitch"}, step(-1, tt("One semitone down")), inp, step(1, tt("One semitone up"))), {val,
    help: tt("Shifts the pitch in semitone steps, like the transpose function of a DAW. Tempo and length stay the same. Two semitones are a whole tone, twelve an octave. After each change the server re-renders the audio once, which takes a few seconds for a song. Only then can you hear it in the preview. Double-click the slider to restore the original.")});
}
function gStemsField(c) {
  const s = c.stems || {}, run = s.status === "running", ok = c.src && (c.src.type === "audio" || c.src.type === "video") && c.src.audio !== false;
  const help = tt("Stem splitting: splits this clip's audio into speech, music and sound effects (Bandit v2, local). The three stems then sit on audio tracks as separate clips at the same position, and this clip is muted. That way you can, for example, delete the music and keep the rest. Volume, equalizer and transpose carry over to the new clips.");
  const btn = run ? el("button", {type: "button", class: "act gs-wide", onclick: () => api("/api/jobs/" + s.job + "/cancel", {}).catch(e => toast(e.message, true))}, tt("Cancel splitting"))
    : el("button", {type: "button", class: "act gs-wide", disabled: !ok || null, title: ok ? "" : tt("This clip has no audio yet."), onclick: () => gStemsStart(c)}, tt("Split into speech, music and sound effects"));
  return [gDiv(tt("Split stems")), gField(run ? tt("Running") : "Stem Splitting", btn, {help, val: run ? el("span", {class: "val", id: "gs-stems-state"}, "") : null}),
    s.status === "error" && s.error ? el("div", {class: "f gs-help err"}, tt("Splitting failed: {0}", say(s.error))) : null,
    s.status === "done" ? el("div", {class: "f gs-help"}, tt("The stems of this clip are on the audio tracks as separate clips.")) : null].filter(Boolean);
}
async function gStemsStart(c) {
  const pid = G.doc.id;
  try {
    await gSave();
    const r = await api("/api/studio/projects/" + pid + "/stems", {clip: c.id}), cur = G.doc && G.doc.id === pid ? gClip(c.id) : null;
    if (cur) { cur.stems = Object.assign(cur.stems || {}, {job: r.job, status: "running", error: null}); gsTimeline(); gsInsp(); gsTick(); }
    toast(tt("Splitting stems. They will appear on the audio tracks automatically."));
  } catch (e) { toast(e.message, true); }
}
function gSoundForm(c) {
  const k = [gDiv(tt("Audio"))];
  if (!gHasSound(c)) return [el("div", {class: "f gs-help"}, tt("This clip has no audio."))];
  k.push(gSlider(c, tt("Volume"), gv(c, "vol"), v => { c.vol = v; }, 0, 2, 0.05, pct, {reset: 1, help: tt("100% is the audio as it is. Up to 200% it gets louder. Double-click the slider to restore 100%.")}), gToggle(tt("Mute"), gv(c, "mute"), () => gCommit(() => { c.mute = !gv(c, "mute"); })),
    gSlider(c, tt("Audio fade in"), gv(c, "afIn"), v => { c.afIn = v; }, 0, Math.min(8, c.dur), 0.1, secs, {half: true}), gSlider(c, tt("Audio fade out"), gv(c, "afOut"), v => { c.afOut = v; }, 0, Math.min(8, c.dur), 0.1, secs, {half: true}),
    gPitchField(c));
  const on = !!c.eq && c.eq.on !== false, cur = gEqPreset(c), graph = gEqGraph(c, () => gsInsp());
  const idx = (list, v) => Math.max(0, list.indexOf(list.reduce((a, b) => Math.abs(b - v) < Math.abs(a - v) ? b : a)));
  k.push(gDiv("Equalizer"),
    gToggle("Equalizer", on, () => gCommit(() => { const e = gEqEdit(c); e.on = !on; })),
    gChips(tt("Preset"), EQ_PRESETS.map(p => [p[0], p[1]]), on ? cur : null, v => gCommit(() => { const p = EQ_PRESETS.find(x => x[0] === v); c.eq = {on: true, g: p[2].slice(), lo: p[3], hi: p[4], preset: v}; }),
      {help: el("div", {class: "gs-eqhelp"}, EQ_PRESETS.slice(1).map(p => el("p", {}, el("strong", {}, p[1] + ": "), p[5])))}),
    gField(tt("Tone curve"), graph.cv, {val: graph.read, help: tt("Each point is a frequency band, from the bass on the left to the treble on the right. Drag a point up to boost the band, down to cut it (up to 18 dB). Double-click resets a band. The preview plays the curve right away, and the finished film uses the same filters.")}),
    gSlider(c, tt("Cut lows"), idx(EQ_LO, (c.eq && c.eq.lo) || 0), v => { const e = gEqEdit(c); e.on = true; e.lo = EQ_LO[v]; delete e.preset; graph.draw(); }, 0, EQ_LO.length - 1, 1, v => EQ_LO[v] ? tt("below {0}", gHz(EQ_LO[v])) : tt("off"), {half: true, reset: 0}),
    gSlider(c, tt("Cut highs"), idx(EQ_HI, (c.eq && c.eq.hi) || 0), v => { const e = gEqEdit(c); e.on = true; e.hi = EQ_HI[v]; delete e.preset; graph.draw(); }, 0, EQ_HI.length - 1, 1, v => EQ_HI[v] ? tt("above {0}", gHz(EQ_HI[v])) : tt("off"), {half: true, reset: 0}));
  k.push(...gStemsField(c));
  return k;
}

function gClipForm(c) {
  const k = [], vis = gKind(c.type) === "video", text = c.type === "text", sound = c.type === "audio" || (c.src && c.src.type === "video" && c.src.audio !== false), timed = c.src && (c.src.type === "video" || c.src.type === "audio");
  k.push(gNum(c, tt("Start (s)"), c.start, v => { c.start = r3(gFreeStart(G.doc, c.track, Math.max(0, v), c.dur, [c.id])); c.xf = 0; }, {min: 0, step: 0.1}),
    gNum(c, tt("Length (s)"), c.dur, v => { const max = timed && c.src.dur ? (c.src.dur - gv(c, "off")) / gv(c, "speed") : 3600, nx = Math.min(...G.doc.clips.filter(x => x.track === c.track && x.start > c.start + GEPS).map(x => x.start), Infinity); c.dur = r3(Math.max(0.1, Math.min(v, max, nx - c.start))); }, {min: 0.1, step: 0.1}));
  if (timed) k.push(gChips(tt("Speed"), [[0.25, "¼"], [0.5, "½"], [1, "normal"], [1.5, dec("1.5×")], [2, "2×"], [4, "4×"]], gv(c, "speed"), v => gCommit(doc => { const next = r3(c.dur * gv(c, "speed") / v); if (next > c.dur) gGrow(doc, c, next); c.dur = next; c.speed = v; }),
    {help: tt("Slow motion or fast motion. The clip gets longer or shorter to match, and the audio plays at the same speed.")}));
  if (c.src && c.src.type === "video" && typeof toVedit === "function") k.push(gField(tt("Change content"), el("button", {type: "button", class: "act gs-wide", onclick: () => toVedit(gSrc(c.src))}, tt("Edit in video editor")),
    {help: tt("Opens this clip's video in the Video tab under “Edit”: replace or remove things, swap the background, change by instruction, style, character, camera angle, day to night, cut out, sound effects, lip sync, aspect ratio, upscale, frame interpolation. The result lands in the history. Drag it from there onto this clip to replace it. The original is kept.")}));
  if (c.type === "audio") k.push(...gSoundForm(c));       // videos and scenes have their own “Audio” tab for that
  if (!vis) return k;
  k.push(gDiv(tt("Position and size")));
  if (!text) k.push(gChips(tt("Fit"), [["contain", tt("Show all of it")], ["cover", tt("Fill frame")]], gFit(c), v => gCommit(() => { c.fit = v; }), {help: tt("With a different aspect ratio, “Show all of it” leaves black bars. “Fill frame” crops the edges instead.")}));
  k.push(gSlider(c, tt("Size"), gv(c, "scale"), v => { c.scale = v; }, 0.05, 2.5, 0.01, pct, {reset: 1}),
    gField(tt("Position in frame"), el("div", {class: "gs-grid9"}, [-1, 0, 1].flatMap(y => [-1, 0, 1].map(x => el("button", {type: "button", title: tt("Place here"), class: Math.sign(gv(c, "x")) === x && Math.sign(gv(c, "y")) === y ? "on" : "", onclick: () => gCommit(() => {
      const b = gBoxOf(c), st2 = $("#gs-stage"), hw = b ? b.w / st2.clientWidth / 2 : 0.15, hh = b ? b.h / st2.clientHeight / 2 : 0.1; c.x = r3(x * Math.max(0, 0.5 - hw - 0.03)); c.y = r3(y * Math.max(0, 0.5 - hh - 0.04)); })})))),
      {half: true, help: tt("Places the clip in a corner, at an edge or in the center, with a small margin. You can move and resize it freely right in the preview.")}),
    gSlider(c, tt("Rotation"), gv(c, "rot"), v => { c.rot = v; }, -180, 180, 1, v => v + "°", {half: true, reset: 0}), gSlider(c, tt("Opacity"), gv(c, "opacity"), v => { c.opacity = v; }, 0, 1, 0.01, pct, {reset: 1}));
  if (!text) k.push(gToggle(tt("Mirror"), gv(c, "flipH"), () => gCommit(() => { c.flipH = !gv(c, "flipH"); }), {half: true}), gToggle(tt("Upside down"), gv(c, "flipV"), () => gCommit(() => { c.flipV = !gv(c, "flipV"); }), {half: true}));
  const anim = (key, label, opts) => { const a = c[key] || {type: "none", dur: 0.5};
    k.push(gChips(label, opts, a.type || "none", v => gCommit(() => { c[key] = {type: v, dur: a.dur || 0.5}; if (key === "in" && v === "none") c.xf = 0; })));
    if (a.type && a.type !== "none") k.push(gSlider(c, tt("Duration"), a.dur || 0.5, v => { c[key] = {type: a.type, dur: v}; if (key === "in" && gv(c, "xf") > 0) { const p = gPrev(c); if (p) { const d = Math.min(v, p.dur / 2, c.dur / 2); gRipple(G.doc, c.track, c.start, (p.start + p.dur - d) - c.start, [p.id]); c.xf = r3(d); } } }, 0.1, Math.min(4, c.dur / 2), 0.1, secs)); };
  k.push(gDiv(tt("Fades and motion"))); anim("in", gv(c, "xf") > 0 ? tt("Fade in (crossfade from the previous clip)") : tt("Fade in"), ANIM_IN); anim("out", tt("Fade out"), ANIM_OUT);
  k.push(gChips(tt("Motion in clip"), [["none", tt("None##f")], ["zoom-in", tt("Zoom in##motion")], ["zoom-out", tt("Zoom out##motion")], ["pan-left", tt("Pan left")], ["pan-right", tt("Pan right")]], gv(c, "motion"), v => gCommit(() => { c.motion = v; }),
    {help: tt("A slow camera move over the whole length of the clip. Brings still images to life.")}));
  if (!text) {
    const fx = Object.assign({}, GFX, c.fx), set = (key, v) => { c.fx = Object.assign({}, c.fx, {[key]: v}); };
    k.push(gDiv(tt("Effects")), gSlider(c, tt("Brightness"), fx.brightness, v => set("brightness", v), 0, 2, 0.01, pct, {half: true, reset: 1}), gSlider(c, tt("Contrast"), fx.contrast, v => set("contrast", v), 0, 2, 0.01, pct, {half: true, reset: 1}),
      gSlider(c, tt("Saturation"), fx.saturation, v => set("saturation", v), 0, 2, 0.01, pct, {half: true, reset: 1}), gSlider(c, tt("Blur"), fx.blur, v => set("blur", v), 0, 40, 0.5, v => String(v), {half: true, reset: 0}),
      gToggle(tt("Black and white"), fx.gray, () => gCommit(() => set("gray", !fx.gray)), {half: true}), gToggle("Sepia", fx.sepia, () => gCommit(() => set("sepia", !fx.sepia)), {half: true}),
      gToggle(tt("Vignette"), fx.vignette, () => gCommit(() => set("vignette", !fx.vignette)), {half: true}),
      el("div", {class: "f half"}, el("button", {class: "act", style: "width:100%;justify-content:center", onclick: () => gCommit(() => { delete c.fx; })}, tt("Reset effects"))));
  }
  return k;
}
const GFONTS = ["Unbounded", "Onest", "JetBrains Mono", "Arial", "Impact", "Georgia", "Times New Roman", "Courier New", "Verdana", "Trebuchet MS", "Comic Sans MS"];
/* ---------------------------------------------------------------- custom fonts
   The base fonts above are fixed. Custom fonts live on the server (/api/fonts), and the browser loads them as FontFace.
   Regular, Bold and Italic of a family share one name, the Bold and Italic toggles pick the file. There is no faux bold, so the preview matches the export. */
let GFACES = [];
function gFontsUse(d) {
  G.fonts = d.fonts || []; for (const f of GFACES) document.fonts.delete(f); GFACES = [];
  for (const fam of G.fonts) for (const st of fam.styles || []) {
    const ff = new FontFace(fam.name, 'url("' + st.url + '")', {weight: st.variable ? st.variable[0] + " " + st.variable[1] : st.bold ? "700" : "400", style: st.italic ? "italic" : "normal"});
    document.fonts.add(ff); GFACES.push(ff); ff.load().then(() => { if (G.on && G.doc) gFrame(); }, () => {});
  }
}
async function gFontsLoad() { try { gFontsUse(await api("/api/fonts")); } catch (e) { G.fonts = null; } }
const gFontOwn = name => (G.fonts || []).find(f => !f.base && f.name === name);
const gIsFont = f => /\.(ttf|otf|woff2?)$/i.test(f.name || "");
const gFontCuts = f => (f.styles || []).map(st => st.variable ? tt("Variable {0} to {1}{2}", st.variable[0], st.variable[1], st.italic ? tt(" italic") : "") : st.bold && st.italic ? tt("Bold italic") : st.bold ? tt("Bold") : st.italic ? tt("Italic") : "Normal").join(", ");
async function gFontsAdd(files, clip) {
  const list = [...files].filter(gIsFont); if (!list.length) return toast(tt("That is not a font file. TTF, OTF, WOFF and WOFF2 work."), true);
  const fd = new FormData(); for (const f of list) fd.append("file", f, f.name);
  try {
    const r = await fetch("/api/fonts", {method: "POST", body: fd}), d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(r.status === 404 || r.status === 405 ? tt("The server does not support custom fonts yet. SUPRfox needs to restart once.") : say(d.error) || tt("Error {0}", r.status));
    gFontsUse(d);
    const names = [...new Set(d.added.map(a => a.name))];
    toast(names.length === 1 ? tt("Font “{0}” added", names[0]) : tt("{0} fonts added: {1}", names.length, names.join(", ")));
    for (const e of d.errors || []) toast(say(e.error), true);
    const c = clip && gClip(clip.id) || (G.doc && G.sel.size === 1 ? gClip([...G.sel][0]) : null);
    if (c && c.type === "text") gCommit(() => { c.text = Object.assign({}, GTEXT, c.text, {font: names[0]}); }); else if (G.doc) gsInsp();
    if (G.fontDlg) G.fontDlg.render();
  } catch (e) { toast(e.message, true); }
}
function gFontPick(clip) { const inp = el("input", {type: "file", accept: ".ttf,.otf,.woff,.woff2", multiple: true, onchange: () => { if (inp.files.length) gFontsAdd(inp.files, clip); }}); inp.click(); }
async function gFontDel(f) {
  const used = G.doc ? G.doc.clips.filter(c => c.type === "text" && Object.assign({}, GTEXT, c.text).font === f.name).length : 0;
  if (!confirm(tt("Delete font “{0}”?{1}", f.name, used ? tt(" In this project, {0} back to the default font.", used === 1 ? tt("1 text clip uses it and will fall") : tt("{0} text clips use it and will fall", used)) : tt(" Texts that use it will then fall back to the default font.")))) return;
  try { gFontsUse(await api("/api/fonts/" + encodeURIComponent(f.name) + "/delete", {})); toast(tt("Font “{0}” deleted", f.name)); if (G.fontDlg) G.fontDlg.render(); if (G.doc) { gsInsp(); gFrame(); } } catch (e) { toast(e.message, true); }
}
function gFontDlg(clip) {
  if (G.fontDlg) return;
  const root = el("div", {class: "gs-pick gs-fontdlg", onpointerdown: e => { if (e.target === root) S.close(); }});
  const S = G.fontDlg = {close: () => { root.remove(); G.fontDlg = null; }};
  S.render = () => {
    const own = (G.fonts || []).filter(f => !f.base);
    root.replaceChildren(el("div", {class: "gs-pickbox"},
      el("div", {class: "gs-pickhead"}, el("b", {}, tt("Custom fonts")), el("button", {class: "act", onclick: S.close}, tt("Close"))),
      el("button", {type: "button", class: "gs-fontdrop", onclick: () => gFontPick(clip)}, el("b", {}, tt("Drag font files here")), el("span", {}, tt("or click to choose files. TTF, OTF, WOFF and WOFF2 work. Regular, Bold and Italic of a family are grouped under one name."))),
      el("div", {class: "gs-fontlist"}, own.length ? own.map(f => el("div", {class: "gs-fontrow"},
          el("div", {class: "smp", style: "font-family:'" + f.name + "',sans-serif;font-synthesis:none"}, "Aa Bb Cc 123"),
          el("div", {class: "inf"}, el("b", {}, f.name), el("small", {}, gFontCuts(f))),
          el("button", {class: "act danger", onclick: () => gFontDel(f)}, tt("Delete"))))
        : el("div", {class: "gs-hint"}, tt("No custom fonts yet. Drag a file into this window or anywhere in the Studio.")),
        el("div", {class: "gs-fontbase"}, tt("Built in and cannot be deleted: {0}.", GFONTS.join(", "))))));
  };
  document.body.append(root); S.render();
}
/* Font files can be dropped anywhere in the Studio. Other files go to the timeline or the fields as before. */
document.addEventListener("dragover", e => { if (G.on && e.dataTransfer && [...e.dataTransfer.types].includes("Files")) e.preventDefault(); });
document.addEventListener("drop", e => {
  if (!G.on || !e.dataTransfer || !e.dataTransfer.files.length) return;
  const fonts = [...e.dataTransfer.files].filter(gIsFont); if (!fonts.length) return;
  e.preventDefault(); e.stopPropagation(); gFontsAdd(fonts);
}, true);
document.addEventListener("drop", e => { if (G.on && e.dataTransfer && [...e.dataTransfer.types].includes("Files")) e.preventDefault(); });
function gTextForm(c) {
  const x = Object.assign({}, GTEXT, c.text), set = (key, v) => { c.text = Object.assign({}, GTEXT, c.text, {[key]: v}); };
  const preset = (label, t, clip) => el("button", {class: "act", onclick: () => gCommit(() => { c.text = Object.assign({}, GTEXT, c.text, t); Object.assign(c, clip); })}, label);
  const own = (G.fonts || []).filter(f => !f.base), mine = gFontOwn(x.font), fopt = (f, label) => { const o = el("option", {value: f, style: "font-family:'" + f + "'"}, label || f); o.selected = x.font === f; return o; };
  const cuts = mine ? mine.styles : [], vary = cuts.some(st => st.variable), lack = !mine ? "" : [x.bold && !vary && !cuts.some(st => st.bold) ? tt("bold") : "", x.italic && !cuts.some(st => st.italic) ? tt("italic") : ""].filter(Boolean).join(tt(" and no "));
  const ta = el("textarea", {rows: 3, spellcheck: "false", placeholder: tt("Your text. Press Enter to break lines."), oninput: e => gCommit(() => set("content", e.target.value), {key: c.id + "content", keep: true})}); ta.value = x.content;
  return [gField("Text", ta),
    gField(tt("Presets"), el("div", {class: "gs-presets"}, preset(tt("Title"), {size: 0.12, bold: true, bgOp: 0, shadow: 0.6, align: "center"}, {x: 0, y: 0}), preset(tt("Subtitles"), {size: 0.05, bold: false, bgOp: 0.6, bg: "#000000", shadow: 0, align: "center", font: "Onest"}, {x: 0, y: 0.38}),
      preset(tt("Lower third"), {size: 0.045, bold: true, bgOp: 0.85, bg: "#c8ff3d", color: "#0a0d02", shadow: 0, strokeW: 0, align: "left", font: "Onest"}, {x: -0.28, y: 0.34}))),
    gField(tt("Font"), el("select", {class: "gs-select", onchange: e => gCommit(() => set("font", e.target.value))}, GFONTS.map(f => fopt(f)), own.length ? el("optgroup", {label: tt("Custom fonts")}, own.map(f => fopt(f.name))) : null,
      !GFONTS.includes(x.font) && !mine ? fopt(x.font, tt("{0} (missing)", x.font)) : null), {half: true}),
    ...(G.fonts ? [gField(tt("Custom fonts"), el("div", {class: "gs-presets"}, el("button", {class: "act", title: tt("Choose a font file (TTF, OTF, WOFF, WOFF2). You can also just drag it into the window."), onclick: () => gFontPick(c)}, tt("+ File")),
      el("button", {class: "act", title: tt("View and delete custom fonts"), onclick: () => gFontDlg(c)}, tt("Manage"))), {half: true})] : []),
    ...(lack ? [el("div", {class: "f note"}, tt("“{0}” has no {1} style. Add the matching file and the toggle will work.", x.font, lack))] : []),
    gColor(c, tt("Color"), x.color, v => set("color", v)),
    gSlider(c, tt("Font size"), x.size, v => set("size", v), 0.02, 0.4, 0.005, v => tt("{0}% of frame height", Math.round(v * 100))),
    gToggle(tt("Bold"), x.bold, () => gCommit(() => set("bold", !x.bold)), {half: true}), gToggle(tt("Italic"), x.italic, () => gCommit(() => set("italic", !x.italic)), {half: true}),
    gChips(tt("Alignment"), [["left", tt("Left")], ["center", tt("Center")], ["right", tt("Right")]], x.align, v => gCommit(() => set("align", v))),
    gSlider(c, tt("Line spacing"), x.spacing, v => set("spacing", v), 0.8, 2, 0.05, v => dec(v.toFixed(2)), {half: true}), gSlider(c, tt("Shadow"), x.shadow, v => set("shadow", v), 0, 1.5, 0.05, pct, {half: true}),
    gSlider(c, tt("Outline##text"), x.strokeW, v => set("strokeW", v), 0, 0.15, 0.005, v => Math.round(v * 100) + " %", {half: true}), gColor(c, tt("Outline color"), x.stroke, v => set("stroke", v)),
    gSlider(c, tt("Background"), x.bgOp, v => set("bgOp", v), 0, 1, 0.05, pct, {half: true}), gColor(c, tt("Background color"), x.bg, v => set("bg", v))];
}

/* ---------------------------------------------------------------- properties: generate with the same fields as in the Image, Video and Music tabs */
function gTarget(c, slot) {
  if (slot === "cast") return c.gen = c.gen || {params: {}, status: "", job: null};
  if (slot === "main") return c.gen;
  c.refs = c.refs || {}; return c.refs[slot] = c.refs[slot] || {params: {}, status: "", job: null};
}
function gFormFor(c, slot) {
  const t = gTarget(c, slot), md = slot === "main" ? c.gen.mode : "image";
  t.params = gDefaults(md, t.params || {});
  FORM = {mode: md, values: t.params, clip: c.id, slot, onchange: (key, structural) => gFormChange(c, slot, key, structural)};
  return FORM;
}
function gFormChange(c, slot, key, structural) {
  const v = FORM.values;
  if (slot === "main" && key === "seconds" && !c.src && c.gen.mode !== "image") { const next = r3(Math.max(0.5, Number(v.seconds) || c.dur)); if (c.type === "scene" || next > c.dur) gGrow(G.doc, c, next); c.dur = next; gTidy(G.doc); gsTimeline(); }
  if (key === "first" || key === "last") gsTimeline();
  if (key === "refs") {       // a cast image was dragged in or removed: the selection follows the images
    const got = (v.refs || []).filter(r => r.cast).map(r => r.cast), open = (v._cast || []).filter(i => { const m = gCast(i); return m && !m.file; });
    v._cast = [...new Set(got.concat(open))]; gCastSync(G.doc);
  }
  gDirty();
  if (structural) gsInsp(); else gsGo();
}
const gCanRef = cx => { const rf = SCHEMA[FORM.mode].find(f => f.key === "refs" && f.multi); return !!rf && applies(rf, cx) && (val(rf.max, cx) ?? 9) > 0; };
function gPayload(c, slot) { const keep = FORM; gFormFor(c, slot); const why = problem(), p = collect(); if (gCanRef(ctx())) p._castok = true; FORM = keep; return why ? null : p; }
const gCastLack = p => { const l = ((p || {})._cast || []).map(gCast).filter(m => m && !m.file).map(m => m.name); return l.length ? tt("{0} no image yet", l.join(", ") + (l.length === 1 ? tt(" has") : tt(" have"))) : ""; };
function gCastRow(c, slot, canRef) {
  const p = gTarget(c, slot).params, list = G.doc.cast.filter(m => m.id !== c.id), img = FORM.mode === "image";
  if (!list.length) return img && slot !== "cast" ? el("div", {class: "f gs-casthint"}, tt("Does the same person or object appear in several images? "), el("button", {type: "button", onclick: gCastAdd}, tt("Add them to the cast")), tt(" and then select them here.")) : null;
  if (!canRef) return img ? el("div", {class: "f gs-casthint"}, tt("The cast needs a model that takes reference images, for example FLUX.3 Klein or Qwen 2.1.")) : null;
  const on = new Set(p._cast || []);
  return gField(tt("Cast"), el("div", {class: "gs-castrow"}, list.map(m => el("button", {type: "button", class: "gs-cc" + (on.has(m.id) ? " on" : "") + (m.file ? "" : " wait"),
    title: m.name + " (" + (GCAST[m.kind] || "Person") + ")" + (m.file ? "" : tt("\nNo image yet. You can select it already, and “Generate all” will create the image first.")),
    onclick: () => { p._cast = on.has(m.id) ? (p._cast || []).filter(i => i !== m.id) : (p._cast || []).concat([m.id]); gCastSync(G.doc); gDirty(); gsInsp(); }},
    m.file ? el("img", {src: m.file.url}) : el("i", {}, (m.name || "?").trim().slice(0, 1).toUpperCase()), el("span", {}, m.name)))),
    {help: tt("People, objects and locations from this film's cast (in the bin on the left). A click adds their image to the reference images, so they look the same in every scene. In the prompt, refer to them by the placeholder of their reference image. The placeholders are listed below the prompt for clicking. If a character gets a new image later, it applies everywhere automatically.")});
}
function gGenForm(c, slot) {
  gFormFor(c, slot);
  const cx = ctx(), md = FORM.mode, shown = SCHEMA[md].filter(f => visible(f, cx) && !(slot !== "main" && f.key === "count")), k = [], t = gTarget(c, slot);
  if (slot === "cast") {
    const used = gParamSets(G.doc).filter(([o, p]) => o !== c.id && (p._cast || []).includes(c.id)).length;
    if (c.file) k.push(el("button", {type: "button", class: "gs-castview", title: tt("Click: view large, use the arrow keys to browse the cast"), onclick: () => gCastView(c.id)}, el("img", {src: c.file.url, alt: c.name || ""})));
    k.push(gChips(tt("Type"), Object.entries(GCAST), c.kind || "person", v => gCastCommit(() => { c.kind = v; })),
      gField(tt("Image"), dropzone({files: c.file ? [c.file] : [], max: 1, accept: "image", key: "castfile", onchange: list => gCastCommit(() => { c.file = list[0] ? gSrc(list[0]) : null; })}),
        {help: tt("This is what the person, object or location looks like. Click the field to choose an image from the project or history or to upload one, or generate a new one below. A clear image against a calm background works best.")}),
      el("div", {class: "f gs-casthint"}, used ? tt("Used in {0}{1}. A new image applies there automatically.", used, used === 1 ? tt(" image") : tt(" images##dative")) : tt("Not used anywhere yet. Select the character under “Cast” when you generate an image.")),
      gDiv(c.file ? tt("Regenerate image") : tt("Generate image")));
    if (t.error) k.push(el("div", {class: "f note err"}, say(t.error)));
  } else if (slot !== "main") {
    const cur = (c.gen.params[slot] || [])[0], word = slot === "first" ? tt("Start image") : tt("End image");
    const nb = slot === "first" ? gPrev(c) : G.doc.clips.filter(x => x.track === c.track && x.start >= c.start + c.dur - 0.05 && x.id !== c.id).sort((a, b) => a.start - b.start)[0];
    k.push(gField(tt("{0} of the scene", word), dropzone({files: cur ? [cur] : [], max: 1, accept: "image", key: slot, onchange: list => { c.gen.params[slot] = list; gDirty(); gsTimeline(); gsInsp(); }}),
      {help: tt("With this image the scene {0}. Click the field to choose an image from the project or history or to upload one. You can also drag one in from the bin or generate a new one below: it then lands here automatically.", slot === "first" ? tt("begins") : tt("ends"))}));
    if (nb && nb.src && nb.src.type === "video") k.push(el("div", {class: "f"}, el("button", {class: "act", style: "width:100%;justify-content:center", title: tt("This way the scene connects seamlessly to the neighboring clip."), onclick: async () => {
      try { const f = await api("/api/studio/frame", {token: nb.src.token, t: slot === "first" ? gv(nb, "off") + nb.dur * gv(nb, "speed") - 0.05 : gv(nb, "off")}); c.gen.params[slot] = [gSrc(f)]; gDirty(); gsTimeline(); gsInsp(); } catch (e) { toast(e.message, true); } }},
      slot === "first" ? tt("Use last frame of previous clip") : tt("Use first frame of next clip"))));
    k.push(gDiv(tt("Regenerate {0}", lower(word))));
  } else if (c.gen.mode === "video") {
    const m = cx.m, max = m && m.h3 ? 15 : 20;
    if (!c.src && c.dur > max + 0.01) k.push(el("div", {class: "f note"}, tt("The placeholder is {0} s long, but {1} can do at most {2} s. The scene will be {3} s long, and the rest of the track moves up.", dec(c.dur.toFixed(1)), m ? m.name : tt("the model"), max, max)));
    if (t.error) k.push(el("div", {class: "f note err"}, say(t.error)));
  }
  if (slot !== "main" && slot !== "cast" && t.error) k.push(el("div", {class: "f note err"}, say(t.error)));
  if (slot === "main" && c.gen.mode !== "video" && t.error) k.push(el("div", {class: "f note err"}, say(t.error)));
  const row = gCastRow(c, slot, gCanRef(cx)), plain = shown.filter(f => !f.expert), at = Math.max(0, plain.findIndex(f => f.key === "refs") + 1 || plain.findIndex(f => f.key === "prompt") + 2) - 1;
  plain.forEach((f, i) => { if (row && i === Math.max(0, at)) k.push(row); k.push(field(f, cx)); });
  if (row && at >= plain.length) k.push(row);
  const ex = shown.filter(f => f.expert);
  if (ex.length) k.push(gDiv(tt("Fine-tuning")), ...ex.map(f => field(f, cx)));
  if (slot === "cast") k.push(gDiv(tt("Cleanup")), el("div", {class: "f"}, el("button", {class: "act danger", style: "width:100%;justify-content:center", title: tt("Removes the entry. Images it was already used in are kept, only the selection disappears there."), onclick: () => { gCastCommit(doc => { doc.cast = doc.cast.filter(x => x.id !== c.id); G.castSel = null; }); }}, tt("Remove from cast"))));
  const takes = slot === "main" ? c.gen.takes || [] : [];
  if (takes.length > 1) k.push(gDiv(tt("Earlier versions")), el("div", {class: "f"}, el("div", {class: "gs-takes"}, takes.map(tk => el("button", {class: c.src && c.src.token === tk.file.token ? "on" : "", title: tt("Put this version into the timeline"), onclick: () => gCommit(doc => gSetSrc(doc, c, tk.file))},
    tk.file.type === "video" ? el("video", {src: tk.file.url + "#t=0.1", muted: true, preload: "metadata"}) : tk.file.type === "audio" ? el("span", {}, "♪") : el("img", {src: tk.file.url}))))));
  return grouped(k, cx, md);
}
let gGoKey = "";
const gWhy = (c, slot, t, waitRef) => t.status === "waiting" ? tt("Waiting for an image that is needed here") : waitRef ? tt("The reference image is still being generated") : G.uploading || st.uploading ? tt("Uploading file...") : gCanRef(ctx()) && gCastLack(t.params) || problem();
function gsGo() {
  const go = $("#gs-go"); if (!go || !G.doc) return;
  if (!FORM) { gGoKey = ""; go.hidden = true; return; }
  const c = gOwner(FORM.clip, FORM.slot); if (!c) return;
  const slot = FORM.slot, t = gTarget(c, slot), run = t.status === "running", waitRef = slot === "main" && Object.values(c.refs || {}).some(r => r.status === "running");
  const why = run ? "" : gWhy(c, slot, t, waitRef), tk = st.tick, off = !!why || !!(tk && !tk.comfy_up);
  const label = run ? tt("Cancel") : slot === "cast" ? (c.file ? tt("Regenerate image") : tt("Generate image")) : slot === "first" ? tt("Generate start image") : slot === "last" ? tt("Generate end image") : c.gen.mode === "music" ? (c.src ? tt("Regenerate music") : tt("Generate music")) : c.gen.mode === "speech" ? (c.src ? tt("Regenerate speech") : tt("Generate speech")) : c.gen.mode === "image" ? (c.src ? tt("Regenerate image") : tt("Generate image")) : c.src ? tt("Regenerate scene") : tt("Generate scene");
  const key = [c.id, slot, label, off, why].join("|");
  if (key !== gGoKey) {
    gGoKey = key; go.hidden = false;
    go.replaceChildren(el("div", {class: "gorow"}, el("button", {class: "gobtn" + (run ? " stop" : ""), disabled: !run && off, onclick: gGoClick}, label)), el("div", {class: "gofoot"}, el("div", {class: "gosub", id: "gs-gosub"}), slot === "main" && c.gen.mode === "music" && aceLink()));
  }
  gsGoState();
}
function gsGoState() {
  const sub = $("#gs-gosub"); if (!sub || !FORM) return;
  const c = gOwner(FORM.clip, FORM.slot); if (!c) return;
  const t = gTarget(c, FORM.slot), tk = st.tick, n = tk ? tk.queue.length : 0;
  const waitRef = FORM.slot === "main" && Object.values(c.refs || {}).some(r => r.status === "running"), why = gWhy(c, FORM.slot, t, waitRef);
  sub.textContent = t.status === "running" ? (() => { const cur = tk && tk.current; return cur && cur.job === t.job ? say(cur.phase) + "  ·  " + Math.floor(cur.pct) + " %" + (cur.eta != null ? tt("  ·  {0} left", fmt(cur.eta)) : "") : tt("Waiting for the GPU"); })()
    : tk && !tk.comfy_up ? tt("ComfyUI is not reachable") : why ? why : !n ? tt("Queue is free, starts immediately") : tt("{0} ahead, {1} wait", n === 1 ? tt("1 job") : tt("{0} jobs", n), rough(tk.wait));
  if ((t.status === "running") !== (gGoKey.split("|")[2] === tt("Cancel"))) gsGo();
}
/* The button stays while the project reloads (change from elsewhere, undo): so look up clip and job state only on click,
   never from the moment the button was drawn. Otherwise the new job ends up on a clip that no longer exists. */
function gGoClick() {
  if (!FORM || !G.doc) return;
  const slot = FORM.slot, c = gOwner(FORM.clip, slot); if (!c) return;
  const t = gTarget(c, slot);
  if (t.status === "running") api("/api/jobs/" + t.job + "/cancel", {}).catch(e => toast(e.message, true)); else gGenerate(c, slot);
}
async function gGenerate(c, slot) {
  try {
    const pid = G.doc.id, p = collect(); p.studio = {project: pid, clip: c.id, slot};
    const pre = slot === "main" && c.type === "scene" ? gLookOf(c, "ref") : null;
    if (pre && pre.pre) p.look_pre = JSON.parse(gLookStr(pre));      // look already on the start image: the state from the editor, even if it is not saved yet
    const r = await api("/api/jobs", p), cur = G.doc && G.doc.id === pid ? gOwner(c.id, slot) : null;
    if (!cur) return;       // project switched in the meantime: the server has recorded the job on the clip
    const t = gTarget(cur, slot);
    t.job = r.id; t.status = "running"; t.error = null; gDirty(); gsTimeline(); gsGo(); gsTick(); if (slot === "cast") gsBin();
  } catch (e) { toast(e.message, true); }
}
async function gGenerateAll() {
  const payloads = {}; let n = 0;
  for (const m of G.doc.cast) if (!m.file && m.gen && (m.gen.params || {}).prompt && !["running", "waiting"].includes(m.gen.status)) { const p = gPayload(m, "cast"); if (p) { payloads[m.id] = {cast: p}; n++; } }
  for (const c of G.doc.clips) { if (!c.gen) continue; const o = {};
    for (const slot of Object.keys(c.refs || {})) if ((c.refs[slot].params || {}).prompt && !(c.gen.params[slot] || []).length) { const p = gPayload(c, slot); if (p) { o[slot] = p; n++; } }
    if (!c.src && c.gen.status !== "running") { const keep = FORM; gFormFor(c, "main"); const v = FORM.values, ok = (v.prompt || "").trim() && ctx().m && ctx().m.installed; const p = ok ? collect() : null; if (p && gCanRef(ctx())) p._castok = true; FORM = keep; if (p) { o.main = p; n++; } }
    if (Object.keys(o).length) payloads[c.id] = o; }
  if (!n) return toast(tt("There is nothing to generate: every scene already has its video or has no description yet."));
  try {
    await gSave();
    const r = await api("/api/studio/projects/" + G.doc.id + "/ops", {ops: [{op: "generate_all", payloads}], client: G.client});
    gsLoad(r.doc); gsBin(); toast(r.started.length ? tt("{0} started. The scenes fill in one by one.", r.started.length + (r.started.length === 1 ? tt(" job") : tt(" jobs"))) : tt("There was nothing left to generate."));
    for (const f of r.failed || []) toast((f.name ? f.name + ": " : "") + say(f.error), true);
  } catch (e) { toast(e.message, true); }
}

/* ---------------------------------------------------------------- properties: assembly */
/* ---------------------------------------------------------------- look: color grade for the project or a clip */
let LOOKS = null, LOOK_LUTS = [];
function gLooksLoad() {
  if (LOOKS === null) { LOOKS = []; api("/api/studio/looks").then(d => { LOOKS = localized(d.presets); LOOK_LUTS = d.luts || []; if (G.on && G.doc) gsInsp(); }).catch(() => { LOOKS = null; }); }
  return LOOKS || [];
}
/* Custom LUTs (.cube): upload, then done(id) selects the first new one */
function gLutPick(done) {
  const inp = el("input", {type: "file", accept: ".cube", multiple: true, onchange: async () => {
    if (!inp.files.length) return;
    const fd = new FormData(); for (const f of inp.files) fd.append("file", f, f.name);
    try {
      const r = await fetch("/api/studio/luts", {method: "POST", body: fd}), d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(r.status === 404 || r.status === 405 ? tt("The server does not support LUTs yet. SUPRfox needs to restart once.") : say(d.error) || tt("Error {0}", r.status));
      LOOK_LUTS = d.luts || [];
      toast(d.added.length === 1 ? tt("LUT “{0}” {1}", d.added[0].name, d.added[0].replaced ? tt("replaced") : tt("imported")) : tt("{0} LUTs imported", d.added.length));
      for (const e of d.errors || []) toast(say(e.error), true);
      done(d.added[0].id);
    } catch (e) { toast(e.message, true); }
  }});
  inp.click();
}
async function gLutDel(l, after) {
  if (!confirm(tt("Delete LUT “{0}”? Looks that use it will then render without it.", l.name))) return;
  try { const d = await api("/api/studio/luts/" + encodeURIComponent(l.id) + "/delete", {}); LOOK_LUTS = d.luts || []; toast(tt("LUT “{0}” deleted", l.name)); after(); } catch (e) { toast(e.message, true); }
}
/* The five dominant colors of an image (k-means on 40 x 40 points), from dark to light, width by share */
function gPalette(img, box) {
  try {
    const n = 40, cv = el("canvas", {width: n, height: n}), g = cv.getContext("2d", {willReadFrequently: true}); g.drawImage(img, 0, 0, n, n);
    const d = g.getImageData(0, 0, n, n).data, px = []; for (let i = 0; i < d.length; i += 4) px.push([d[i], d[i + 1], d[i + 2]]);
    const lum = p => 0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2], sorted = px.slice().sort((a, b) => lum(a) - lum(b));
    let cen = [0.1, 0.3, 0.5, 0.7, 0.9].map(q => sorted[Math.floor(q * (sorted.length - 1))].slice()), cnt = [];
    for (let it = 0; it < 8; it++) {
      const sum = cen.map(() => [0, 0, 0, 0]);
      for (const p of px) { let bi = 0, bd = 1e9; for (let i = 0; i < cen.length; i++) { const c = cen[i], dd = (p[0] - c[0]) ** 2 + (p[1] - c[1]) ** 2 + (p[2] - c[2]) ** 2; if (dd < bd) { bd = dd; bi = i; } } const s = sum[bi]; s[0] += p[0]; s[1] += p[1]; s[2] += p[2]; s[3]++; }
      cen = cen.map((c, i) => sum[i][3] ? [sum[i][0] / sum[i][3], sum[i][1] / sum[i][3], sum[i][2] / sum[i][3]] : c); cnt = sum.map(s => s[3]);
    }
    const out = cen.map((c, i) => ({c, n: cnt[i]})).filter(x => x.n > 0).sort((a, b) => lum(a.c) - lum(b.c));
    box.replaceChildren(...out.map(x => { const hex = "#" + x.c.map(v => Math.round(v).toString(16).padStart(2, "0")).join("");
      return el("i", {style: "background:" + hex + ";flex:" + Math.max(0.6, x.n / px.length * 5).toFixed(2), title: tt("{0}  ·  {1}% of the image", hex, Math.round(x.n / px.length * 100))}); }));
  } catch (e) { box.replaceChildren(); }
}
function gHsl(h, s, l) { const a = s * Math.min(l, 1 - l), f = n => { const k = (n + h / 30) % 12; return Math.round(255 * (l - a * Math.max(-1, Math.min(k - 3, 9 - k, 1)))).toString(16).padStart(2, "0"); }; return "#" + f(0) + f(8) + f(4); }
/* Still frame under the playhead with the look being set. Follows the sliders while dragging; the preview above only renders after release. */
function gLookThumb(c, get, onPick) {
  const st = gStills(c), f = c.src || (st && st.a);
  if (!f || !f.token || f.type === "audio") return {node: null, refresh() {}, pick() {}};
  const t = c.src && c.src.type === "video" ? gv(c, "off") + Math.max(0, Math.min(c.dur - 0.05, G.t - c.start)) * gv(c, "speed") : 0;
  const url = L => "/api/studio/lookframe?token=" + encodeURIComponent(f.token) + "&t=" + t.toFixed(2) + "&max=720" + (L ? "&look=" + encodeURIComponent(gLookStr(L)) : "");
  const eff = () => { const L = Object.assign({}, GLOOK, get()); if (c.type === "scene" && c.src && c.src.pre) { L.hard = 0; L.glow = 0; } return gLookNeutral(L) ? null : L; };
  const img = el("img", {class: "gs-lookimg", draggable: "false", alt: tt("Still frame with look"), src: url(eff())}), hint = el("div", {class: "gs-help", style: "display:none"}, tt("Click the color in the image that should stay. The image is shown without the look."));
  const pal = el("div", {class: "gs-pal", title: tt("The five dominant colors of this image")});
  img.addEventListener("load", () => gPalette(img, pal));
  let timer = null, picking = false;
  const refresh = () => { clearTimeout(timer); timer = setTimeout(() => { if (!picking && img.isConnected) img.src = url(eff()); }, 140); };
  const pick = () => { picking = !picking; img.classList.toggle("pick", picking); hint.style.display = picking ? "" : "none"; img.src = url(picking ? null : eff()); };
  img.addEventListener("click", e => {
    if (!picking || !img.naturalWidth) return;
    const r = img.getBoundingClientRect(), cv = el("canvas", {width: img.naturalWidth, height: img.naturalHeight}), g = cv.getContext("2d"); g.drawImage(img, 0, 0);
    const x = Math.max(2, Math.min(cv.width - 3, Math.round((e.clientX - r.left) / r.width * cv.width))), y = Math.max(2, Math.min(cv.height - 3, Math.round((e.clientY - r.top) / r.height * cv.height)));
    const d = g.getImageData(x - 2, y - 2, 5, 5).data; let R = 0, Gn = 0, B = 0; for (let i = 0; i < d.length; i += 4) { R += d[i]; Gn += d[i + 1]; B += d[i + 2]; }
    R /= 25 * 255; Gn /= 25 * 255; B /= 25 * 255; const mx = Math.max(R, Gn, B), mn = Math.min(R, Gn, B), dd = mx - mn;
    if (dd / (mx + 1e-5) < 0.3 || mx < 0.1) { toast(tt("This spot is almost gray or black. Please pick a strongly colored spot."), true); return; }
    const h = ((mx === R ? ((Gn - B) / dd) % 6 : mx === Gn ? (B - R) / dd + 2 : (R - Gn) / dd + 4) * 60 + 360) % 360;
    picking = false; onPick(Math.round(h));
  });
  return {node: el("div", {class: "f"}, img, hint, pal), refresh, pick};
}
function gLookForm(c) {
  const presets = gLooksLoad(), own = !!c.look && typeof c.look === "object", mode = own ? (c.look.off ? "off" : "own") : "project";
  const proj = G.doc.look && typeof G.doc.look === "object" ? G.doc.look : null, cur = mode === "own" ? c.look : mode === "project" ? proj : null;
  const L = Object.assign({}, GLOOK, cur || {}), temp = Object.assign({}, L), k = [gDiv("Look")];
  const write = fn => { const v = Object.assign({}, GLOOK, (mode === "own" ? c.look : G.doc.look) || {}); delete v.preset; delete v.off; fn(v); if (mode === "own") c.look = v; else G.doc.look = v; };
  const others = G.doc.clips.filter(x => ["scene", "video", "image"].includes(x.type) && !(x.look && typeof x.look === "object")).length;
  k.push(gChips(tt("Applies to this clip"), [["project", tt("Same as project")], ["own", tt("Custom look")], ["off", tt("No look")]], mode, v => gCommit(() => {
    if (v === "project") delete c.look; else if (v === "off") c.look = {off: true}; else c.look = Object.assign({}, GLOOK, proj || {}); }),
    {help: tt("A look is the color grade of the picture: black and white, keep a single color, a color palette for shadows, midtones and highlights, hard contrast, glow, vignette, grain, your own LUT. It is only a setting on the clip, the file stays as it is. “Same as project” uses the look that applies to the whole film. “Custom look” sets this clip on its own, “No look” leaves it out. Texts never get a look.")}));
  if (mode === "off") { k.push(el("div", {class: "f gs-help"}, tt("This clip stays without a look, even if the project has one."))); return k; }
  k.push(el("div", {class: "f gs-help"}, mode === "project" ? tt("What you set here applies to the whole film: {0}", others === 1 ? tt("to the one picture clip that has no look of its own.") : tt("to all {0} picture clips that have no look of their own.", others)) : tt("These settings apply to this clip only.")));
  const isNone = !cur || gLookNeutral(L), chip = (id, name, help, fn) => el("button", {type: "button", class: id === (isNone ? "" : L.preset || "?") ? "on" : "", title: help, onclick: () => gCommit(fn)}, name);
  k.push(gField(tt("Preset"), el("div", {class: "chips small"}, chip("", tt("None##m"), tt("Without a look"), () => { if (mode === "own") c.look = Object.assign({}, GLOOK); else delete G.doc.look; }),
    presets.map(p => chip(p.id, p.name, p.help, () => write(v => { const pre = v.pre; Object.assign(v, GLOOK, p.look, {preset: p.id, pre}); })))),
    {help: tt("Ready-made looks to click. You can then adjust every slider further.")}));
  const thumb = gLookThumb(c, () => temp, h => gCommit(() => write(v => { v.keep = true; v.hue = h; if (!(v.gray > 0)) v.gray = 1; })));
  if (thumb.node) k.push(thumb.node);
  const sl = (label, key, min, max, step, show, o = {}) => { const val = el("span", {class: "val"}, show(L[key])), fill = v => ((v - min) / (max - min) * 100) + "%";
    const inp = el("input", {type: "range", min, max, step, value: L[key], style: "--fill:" + fill(L[key]), oninput: e => { const v = Number(e.target.value); e.target.style.setProperty("--fill", fill(v)); val.textContent = show(v); temp[key] = v; if (o.live) o.live(v); thumb.refresh(); },
      onchange: e => { const v = Number(e.target.value); gCommit(() => write(x => { x[key] = v; })); }, ondblclick: () => gCommit(() => write(x => { x[key] = GLOOK[key]; }))});      // only on release: then the computer re-renders the preview
    return gField(label, inp, {half: o.half, val, help: o.help}); };
  const col = (label, key, fallback, extra) => gField(label, el("input", {type: "color", class: "gs-color", value: gHex(L[key]) ? L[key] : fallback, oninput: e => { temp[key] = e.target.value; if (extra) extra(temp); thumb.refresh(); },
    onchange: e => gCommit(() => write(x => { x[key] = e.target.value; if (extra) extra(x); }))}), {half: true});
  const tog = (label, key, o = {}) => gToggle(label, !!L[key], () => gCommit(() => write(x => { x[key] = !L[key]; if (o.on && x[key]) o.on(x); })), {half: o.half});
  const deg = v => Math.round(v) + "°";
  k.push(gDiv(tt("Color")), sl(tt("Remove color"), "gray", 0, 1, 0.01, pct, {help: tt("100% makes the picture black and white, 0% leaves the colors as they are.")}),
    tog(tt("Keep one color"), "keep", {on: x => { if (!(x.gray > 0)) x.gray = 1; }}));
  if (L.keep) {
    const sw = el("i", {class: "gs-sw", style: "background:" + gHsl(L.hue, 0.8, 0.5)});
    k.push(el("div", {class: "f"}, el("button", {type: "button", class: "act gs-wide", disabled: !thumb.node || null, onclick: () => thumb.pick()}, tt("Pick color from image"))),
      sl(tt("Hue"), "hue", 0, 360, 1, deg, {half: true, live: v => { sw.style.background = gHsl(v, 0.8, 0.5); }, help: tt("Which color stays: 0° and 360° are red, 120° green, 240° blue. The easiest way is “Pick color from image”.")}),
      sl(tt("Width"), "width", 4, 90, 1, deg, {half: true, help: tt("How far neighboring hues are included. Narrow hits only this exact hue, wide also takes orange and pink along with red, for example. Pale and very dark areas always stay gray.")}),
      el("div", {class: "f gs-swrow"}, sw, el("span", {class: "gs-help"}, tt("This color stays"))),
      gToggle(tt("Pull to a fixed hue"), gHex(L.target), () => gCommit(() => write(x => { x.target = gHex(x.target) ? "" : gHsl(x.hue, 0.75, 0.5); x.shine = ""; }))));
    if (gHex(L.target)) k.push(col(tt("Target color"), "target", "#e02145", x => { x.shine = ""; }), sl(tt("Brightness"), "bright", 0.4, 1.6, 0.01, pct, {half: true}),
      el("div", {class: "f gs-help"}, tt("Everything in the kept range gets exactly this hue, brightness comes from the image, and specular highlights stay bright. That way the color looks the same in every scene, even if the video model delivers it differently.")));
  }
  /* Split toning: shadows, midtones and highlights each get their own color. Stored per range is a shift of three numbers (shR ... hiB),
     shown as color and strength. Dragging only the strength keeps the exact direction, even if it was set through the API. */
  const split = (label, p, fallback, help) => {
    const cur = gSplitGet(L, p), mem = G.splitCol = G.splitCol || {}, show = v => Math.round(v / 0.3 * 100) + " %", fill = v => (v / 0.3 * 100) + "%";
    if (cur.amt > 0) mem[p] = cur.hex;       // dragged to zero and up again: the previous color is still there
    let hex = cur.amt > 0 ? cur.hex : mem[p] || fallback, dir = cur.dir || gSplitDir(hex), amt = cur.amt;
    const set = x => ["R", "G", "B"].forEach((ch, i) => { x[p + ch] = Math.round(dir[i] * amt * 1e4) / 1e4; });
    const val = el("span", {class: "val"}, show(amt));
    const color = el("input", {type: "color", class: "gs-color", value: hex, oninput: e => { hex = mem[p] = e.target.value; dir = gSplitDir(hex); if (amt > 0) { set(temp); thumb.refresh(); } },
      onchange: e => { hex = mem[p] = e.target.value; dir = gSplitDir(hex); if (amt > 0) gCommit(() => write(set)); }});
    const rng = el("input", {type: "range", min: 0, max: 0.3, step: 0.005, value: Math.min(0.3, amt), style: "--fill:" + fill(Math.min(0.3, amt)),
      oninput: e => { amt = Number(e.target.value); e.target.style.setProperty("--fill", fill(amt)); val.textContent = show(amt); set(temp); thumb.refresh(); },
      onchange: e => { amt = Number(e.target.value); gCommit(() => write(set)); }, ondblclick: () => { amt = 0; gCommit(() => write(set)); }});
    return [gField(label, color, {half: true, help}), gField(tt("Strength"), rng, {half: true, val})];
  };
  k.push(gDiv(tt("Color palette")), el("div", {class: "f gs-help"}, tt("Shadows, midtones and highlights each get their own color. This creates a cinema look with a fixed palette, for example teal in the shadows and amber in the highlights.")),
    ...split(tt("Shadows"), "sh", "#2c7f99", tt("Color for the dark parts of the picture. Strongest in deep black, fading out toward the midtones. Gray as a color has no effect.")),
    ...split(tt("Midtones"), "mid", "#c9a26a", tt("Color for the middle brightness values, usually skin and surfaces. Even a little is clearly visible.")),
    ...split(tt("Highlights"), "hi", "#f0b45a", tt("Color for the bright parts of the picture such as lamps, windows and shine.")),
    sl(tt("Saturation"), "sat", 0, 2, 0.01, pct, {half: true, help: tt("How strong the colors are. 100% leaves them as they are, below that they get paler, above that richer. Applied before the color palette.")}),
    sl(tt("Color contrast"), "con", 0, 0.5, 0.01, v => Math.round(v * 200) + " %", {half: true, help: tt("Gentle contrast curve after coloring, per color channel. It also strengthens the palette colors. The contrast curve further down works before coloring and only on brightness.")}));
  k.push(gDiv(tt("Contrast")), sl(tt("Black point"), "black", 0, 0.4, 0.01, pct, {half: true, help: tt("Everything darker becomes pure black.")}), sl(tt("White point"), "white", 0.6, 1, 0.01, pct, {half: true, help: tt("Everything brighter becomes pure white.")}),
    sl(tt("Lift blacks"), "lift", 0, 0.3, 0.005, v => Math.round(v * 1000) / 10 + " %", {half: true, help: tt("Pure black becomes dark gray, like a matte film print. Even 2 to 5% make a difference.")}),
    sl(tt("Dim whites"), "ceil", 0.7, 1, 0.005, v => Math.round((1 - v) * 1000) / 10 + " %", {half: true, help: tt("Pure white gets slightly darker, so highlights look softer. All the way to the right, white stays white.")}),
    sl(tt("Contrast curve"), "curve", 0, 1, 0.01, pct, {half: true, help: tt("Gently more contrast: darks get darker, lights get lighter, the middle stays.")}),
    sl(tt("Hardness"), "hard", 0, 1, 0.01, pct, {half: true, help: tt("Hard contrast as in “Sin City”: shadows close up into black, highlights blow out. Above 50%, faces lose detail.")}),
    sl(tt("Glow"), "glow", 0, 1, 0.01, pct, {half: true, help: tt("Bright areas bloom softly into their surroundings.")}), sl(tt("Vignette"), "vignette", 0, 0.5, 0.01, v => Math.round(v * 200) + " %", {half: true, help: tt("Darkens the picture toward the edges.")}),
    gDiv("Material"), sl(tt("Grain"), "grain", 0, 1, 0.01, pct, {half: true, help: tt("Film grain that changes with every frame. Even 10% is clearly visible.")}),
    sl(tt("Tint"), "tintAmt", 0, 1, 0.01, pct, {half: true, help: tt("Tints the picture in one color, for example brownish for old film or bluish for cold. Pick the color next to it.")}));
  if (L.tintAmt > 0) k.push(col(tt("Tint color"), "tint", "#d2a56e"));
  /* Custom LUT (.cube): applied first, all sliders work on its result */
  const lutNow = LOOK_LUTS.find(l => l.id === L.lut), lutSel = el("select", {class: "sel", onchange: e => { const v = e.target.value; gCommit(() => write(x => { x.lut = v; if (v && !(x.lutAmt > 0)) x.lutAmt = 1; })); }},
    el("option", {value: ""}, tt("None##f")), LOOK_LUTS.map(l => el("option", {value: l.id}, l.name)), L.lut && !lutNow ? el("option", {value: L.lut}, tt("{0} (missing)", L.lut)) : null);
  lutSel.value = L.lut || "";
  k.push(gDiv(tt("Lookup table (LUT)")), gField(tt("LUT"), lutSel, {help: tt("A ready-made LUT in .cube format, as used by editing software and cameras. It colors the picture first, and all sliders above work on its result. Imported LUTs are available in all projects.")}),
    el("div", {class: "f" + (lutNow ? " half" : "")}, el("button", {type: "button", class: "act gs-wide", onclick: () => gLutPick(id => gCommit(() => write(x => { x.lut = id; if (!(x.lutAmt > 0)) x.lutAmt = 1; })))}, tt("Import (.cube)"))));
  if (lutNow) k.push(el("div", {class: "f half"}, el("button", {type: "button", class: "act gs-wide danger", onclick: () => gLutDel(lutNow, () => gsInsp())}, tt("Delete LUT"))),
    sl(tt("LUT strength"), "lutAmt", 0, 1, 0.01, pct, {help: tt("100% applies the LUT fully, below that it is blended with the picture.")}));
  else if (L.lut) k.push(el("div", {class: "f gs-help"}, tt("This LUT no longer exists on the server. The look renders without it.")));
  if (c.type === "scene") k.push(gDiv(tt("Video model")), tog(tt("Apply look to the start image already"), "pre"),
    el("div", {class: "f gs-help"}, tt("For scenes with a start image: the video model gets the start image (and the end image) with the full look already applied and carries it through the video. The finished video then only gets color, vignette and grain, so hardness and glow are not added twice. Applies to videos you generate from now on.{0}", c.src && c.src.pre ? tt(" This video was made that way.") : "")));
  k.push(el("div", {class: "f"}, el("button", {type: "button", class: "act gs-wide", disabled: isNone || null, onclick: () => gCommit(() => { if (mode === "own") c.look = Object.assign({}, GLOOK); else delete G.doc.look; })}, mode === "own" ? tt("Reset this clip's look") : tt("Remove project look"))));
  return k;
}
function gPanes(c) {
  const snd = gKind(c.type) === "video" && c.type !== "text" && gHasSound(c) ? [["sound", tt("Audio")]] : [];       // videos with audio: volume, equalizer and so on in their own tab
  const look = ["scene", "video", "image"].includes(c.type) ? [["look", "Look"]] : [];       // color grade: picture clips only, texts stay as they are
  if (c.type === "scene") return [["gen", tt("Scene")], ["first", tt("Start image")], ["last", tt("End image")], ["clip", tt("Clip")], ...snd, ...look];
  if (c.gen) return [["gen", c.gen.mode === "music" ? tt("Music") : c.gen.mode === "speech" ? tt("Speech") : tt("Image")], ["clip", c.gen.mode === "music" || c.gen.mode === "speech" ? tt("Audio") : tt("Clip")], ...snd, ...look];
  if (c.type === "text") return [["text", "Text"], ["clip", tt("Position and fades")]];
  return snd.length || look.length ? [["clip", tt("Clip")], ...snd, ...look] : [["clip", ""]];
}
function gsInsp() {
  const body = $("#gs-insp"), head = $("#gs-insphead"); if (!body || !G.doc) return;
  const top = body.scrollTop, c = gOne(), prevKey = body.dataset.key; FORM = null; closePop();
  if (G.sel.size && G.castSel) { G.castSel = null; if (G.bin === "cast") gsBin(); }
  const m = !G.sel.size && G.castSel ? gCast(G.castSel) : null;
  if (m) {
    gSet(head, el("div", {class: "ttl"}, el("i", {class: "kd t-cast"}, tt("Cast")),
      el("input", {class: "nm", value: m.name, spellcheck: "false", title: tt("Name in the cast"), onchange: e => gCastCommit(() => { m.name = e.target.value.trim().slice(0, 60) || m.name; }, {keep: true})})));
    body.dataset.key = "cast" + m.id;
    body.replaceChildren(...gGenForm(m, "cast"));
    body.scrollTop = prevKey === body.dataset.key ? top : 0;
    return gsGo();
  }
  if (!c) {
    head.replaceChildren(el("b", {}, G.sel.size ? tt("{0} clips selected", G.sel.size) : tt("Project")));
    body.dataset.key = "p";
    body.replaceChildren(...(G.sel.size ? [el("div", {class: "f gs-help"}, tt("You can move, copy, duplicate and delete several clips together. For properties, select a single clip."))] : [
      gChips("Format", GFORMATS, (GFORMATS.find(([k]) => GSIZES[k][0] === G.doc.width && GSIZES[k][1] === G.doc.height) || [])[0], v => gCommit(d => { d.width = GSIZES[v][0]; d.height = GSIZES[v][1]; gStageFit(); gsBar(); }),
        {help: tt("Aspect ratio and size of the finished film. Clips keep their position in the frame. New scenes and images are generated to match the format.")}),
      gChips(tt("Frames per second"), [[24, "24"], [25, "25"], [30, "30"], [60, "60"]], G.doc.fps, v => gCommit(d => { d.fps = v; gsBar(); })),
      el("div", {class: "f gs-help"}, el("b", {}, tt("How it works")),
        el("p", {}, tt("Use “Scene” to create placeholders: drag the length, describe what happens, generate or drag in start and end image, then generate the scene. The video appears exactly where the placeholder is.")),
        el("p", {}, tt("Move clips with the mouse, also to other tracks. Drag their edges to shorten or lengthen them. In the preview you can grab images, logos and texts directly.")),
        el("p", {class: "keys"}, tt("Space: play  ·  S: split  ·  Del: delete  ·  Shift+Del: close gap  ·  Ctrl+C, X, V, D: copy, cut, paste, duplicate  ·  Ctrl+Z: undo  ·  Arrows: frame by frame  ·  Alt while dragging: copy  ·  Ctrl+mouse wheel: zoom")))]));
    $("#gs-go").hidden = true; gGoKey = ""; return;
  }
  const panes = gPanes(c), cur = panes.some(p => p[0] === G.pane[c.id]) ? G.pane[c.id] : panes[0][0], key = c.id + cur;
  gSet(head,
    el("div", {class: "ttl"}, el("i", {class: "kd t-" + c.type}, ({scene: tt("Scene"), video: "Video", image: tt("Image"), audio: tt("Audio"), text: "Text"})[c.type]),
      c.type === "text" ? el("b", {}, gName(c)) : el("input", {class: "nm", value: gName(c), spellcheck: "false", title: tt("Clip name"), onchange: e => gCommit(() => { const v = e.target.value.trim().slice(0, 80); if (c.type === "scene") c.title = v || c.title; else c.name = v || c.name; }, {keep: true})})),
    panes.length > 1 ? el("div", {class: "seg" + (panes.length > 4 ? " tight" : "")}, panes.map(([k, l]) => el("button", {class: cur === k ? "on" : "", onclick: () => { G.pane[c.id] = k; gsInsp(); }}, l,
      (k === "first" || k === "last") && ((c.gen.params[k] || []).length ? el("i", {class: "dot ok"}) : (c.refs || {})[k] && c.refs[k].status === "running" ? el("i", {class: "dot busy"}) : null)))) : null);
  body.dataset.key = key;
  body.replaceChildren(...(cur === "gen" ? gGenForm(c, "main") : cur === "first" || cur === "last" ? gGenForm(c, cur) : cur === "text" ? gTextForm(c) : cur === "sound" ? gSoundForm(c) : cur === "look" ? gLookForm(c) : gClipForm(c)));
  body.scrollTop = prevKey === key ? top : 0;
  gsGo();
}

/* ---------------------------------------------------------------- keyboard */
document.addEventListener("keydown", e => {
  if (G.pick) { if (e.key === "Escape") { e.preventDefault(); G.pick.close(); } return; }
  if (gQD) { if (e.key === "Escape") { e.preventDefault(); gQDClose(); } return; }       // job window open: no editor keyboard shortcuts
  if (!G.on || !G.doc || e.target.closest("input, textarea, select, [contenteditable]")) return;
  const mod = e.metaKey || e.ctrlKey, k = e.key.toLowerCase(), f = 1 / G.doc.fps; let hit = true;
  if (gIsFull()) {       // in full screen the timeline is not visible: only play, seek and exit, nothing that changes the film
    if (k === " ") G.playing ? gPause() : gPlay(); else if ((k === "f" && !mod) || k === "escape") gFull();
    else if (k === "arrowleft") gSeek(G.t - (e.shiftKey ? 1 : f)); else if (k === "arrowright") gSeek(G.t + (e.shiftKey ? 1 : f));
    else if (k === "home") gSeek(0); else if (k === "end") gSeek(gTotal()); else hit = false;
    if (hit) { e.preventDefault(); gFullWake(); }
    return;
  }
  if (k === "f" && !mod) { e.preventDefault(); gFull(); return; }
  if (k === " ") G.playing ? gPause() : gPlay();
  else if (mod && k === "z") gUndo(e.shiftKey); else if (mod && k === "y") gUndo(true);
  else if (mod && k === "c") gActCopy(false); else if (mod && k === "x") gActCopy(true); else if (mod && k === "v") gActPaste(); else if (mod && k === "d") gActDup();
  else if (mod && k === "a") gsSel(G.doc.clips.map(c => c.id));
  else if (mod) hit = false;
  else if (k === "s") gActSplit(); else if (k === "delete" || k === "backspace") gActDelete(e.shiftKey);
  else if (k === "arrowleft") gSeek(G.t - (e.shiftKey ? 1 : f)); else if (k === "arrowright") gSeek(G.t + (e.shiftKey ? 1 : f));
  else if (k === "home") gSeek(0); else if (k === "end") gSeek(gTotal());
  else if (k === "+" || k === "=") gZoom(G.zoom * 1.3); else if (k === "-") gZoom(G.zoom / 1.3);
  else if (k === "escape") gsSel([]);
  else hit = false;
  if (hit) e.preventDefault();
});
window.addEventListener("beforeunload", () => { if (G.dirty && G.doc) navigator.sendBeacon("/api/studio/projects/" + G.doc.id, new Blob([JSON.stringify({doc: G.doc, rev: G.rev, client: G.client})], {type: "application/json"})); });
