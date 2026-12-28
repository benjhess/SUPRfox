/* SUPRfox: web UI. No build step, no libraries. */
const $ = s => document.querySelector(s);
function el(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") e.className = v;
    else if (k === "style") e.style.cssText = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "html") e.innerHTML = v;
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids.flat()) if (k != null && k !== false) e.append(k.nodeType ? k : document.createTextNode(k));
  return e;
}
const fmt = s => { s = Math.max(0, Math.round(s)); return s >= 3600 ? Math.floor(s / 3600) + " h " + Math.round(s % 3600 / 60) + " min" : Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0"); };
const rough = s => s < 50 ? tt("under 1 min") : tt("about {0} min", Math.max(1, Math.round(s / 60)));
const gb = b => dec((b / 2 ** 30).toFixed(1));

const saved = JSON.parse(localStorage.getItem("suprfox") || "{}");
const st = {tab: saved.tab || "image", vmode: saved.vmode || "video", imode: saved.imode || "image", expert: !!saved.expert, side: saved.side || "queue", view: saved.view || {},
  editing: true, forms: Object.assign({image: {}, video: {}, layout: {}, vedit: {}, upscale: {}, inpaint: {}, music: {}, speech: {}}, saved.forms), meta: null, jobs: [], byId: {}, tick: null, focus: null, pick: 0,
  uploading: 0, logFilter: {studio: true, job: true, comfy: true}, lost: false, open: saved.open || {}, recent: saved.recent || {},
  lora: {projects: [], loras: [], families: [], cur: saved.lcur || null, proj: null, loaded: false, uploading: 0}};
const save = () => localStorage.setItem("suprfox", JSON.stringify({tab: st.tab, vmode: st.vmode, imode: st.imode, expert: st.expert, side: st.side, view: st.view, forms: st.forms, lcur: st.lora.cur, open: st.open, recent: st.recent}));
/* The Studio uses the same form fields for its clips: while FORM is set, all fields read and write there instead of in the tab.
   FORM = {mode, values, onchange(structural)} */
let FORM = null;
const mode = () => FORM ? FORM.mode : st.tab === "image" ? st.imode : st.tab === "music" ? "music" : st.tab === "speech" ? "speech" : st.vmode;
const imgTab = () => FORM ? ["image", "upscale", "inpaint"].includes(FORM.mode) : st.tab === "image";
const LIST = {image: "image", upscale: "upscale", inpaint: "inpaint", video: "video", layout: "video", music: "music"};
const vals = () => FORM ? FORM.values : st.forms[mode()];

function ctx() {
  const v = vals(), list = st.meta ? st.meta[LIST[mode()]] || [] : [];
  const m = mode() === "speech" ? st.meta && st.meta.speech : mode() === "layout" ? list.find(x => x.key === "ltx") : list.find(x => x.key === v.model);
  if (mode() === "image" && v) settleRefs(v, m);
  return {v, m, expert: st.expert, meta: st.meta || {control_versions: [], image: [], video: []}};
}
const val = (f, c) => typeof f === "function" ? f(c) : f;
/* Models without image input take a detour to use reference images. Which ones there are depends on what is installed: the form follows. */
const REF_STRENGTH = {via: 0.5, init: 0.6, control: 1};
function settleRefs(v, m) {
  const modes = (m && m.ref_modes) || [], vias = (m && m.vias) || [];
  if (modes.length && !modes.includes(v.ref_mode)) { v.ref_mode = modes[0]; v.strength = REF_STRENGTH[modes[0]] ?? v.strength; }
  if (vias.length && !vias.includes(v.via)) v.via = vias[0];
}
const extMode = c => mode() === "video" && has(c, "extend");
/* does the field apply right now? When extending a video, only the fields in EXT_KEYS do, and the length always does */
function applies(f, c) { return extMode(c) ? EXT_KEYS.has(f.key) && (f.key === "seconds" || !f.show || f.show(c)) : !f.show || f.show(c); }
function visible(f, c) { return (!f.expert || st.expert) && applies(f, c); }
/* The wanted model if it is installed, otherwise the server's choice for this kind of job, otherwise any installed one */
function pickModel(list, want, kind) {
  const def = ((st.meta || {}).defaults || {})[kind], ok = k => k && list.find(m => m.key === k && m.installed);
  return (ok(want) || ok(def) || list.find(m => m.installed) || list.find(m => m.key === (want || def)) || list[0] || {}).key;
}
function defaults() {
  for (const md of Object.keys(SCHEMA)) for (const f of SCHEMA[md]) if (f.def !== undefined && st.forms[md][f.key] === undefined) st.forms[md][f.key] = f.def;
  if (!st.meta) return;
  for (const k of ["image", "video", "music", "upscale", "inpaint"]) st.forms[k].model = pickModel(st.meta[k] || [], st.forms[k].model, k);
}
/* Placeholders for reference images: FLUX.3 Klein counts <ref_image_0>, Qwen <image1>. On a model change the prompt is rewritten into the new
   model's notation, the image number stays the same. Models without placeholders leave the text as it is. */
const TOKEN_RE = /<ref_image_(\d+)>|<image(\d+)>|<Picture (\d+)>/g;
const TOKEN_FMT = {image1: i => "<image" + (i + 1) + ">", ref_image_0: i => "<ref_image_" + i + ">", picture1: i => "<Picture " + (i + 1) + ">"};
function retoken(text, fmt) {
  if (!TOKEN_FMT[fmt]) return text || "";
  return (text || "").replace(TOKEN_RE, (m, a, b, c) => { const i = a !== undefined ? Number(a) : Number(b !== undefined ? b : c) - 1; return i < 0 ? m : TOKEN_FMT[fmt](i); });
}
/* Only MiniMax H3 Reference renders video from references. As soon as the first reference is in the form, the model switches by itself and
   remembers the previous one. Once the last reference is gone, the previous model comes back. */
const REF_KEYS = ["refs", "ref_videos", "ref_audios"];
function refModel(f, key, list) {
  const vids = st.meta && st.meta.video || [], ref = vids.find(m => m.ref && m.installed), cur = vids.find(m => m.key === f.model);
  const any = REF_KEYS.some(k => (k === key ? list || [] : f[k] || []).length > 0);
  if (any && ref && !(cur && cur.ref)) {
    if (f.extend && f.extend.length) return toast(tt("Reference images don't count when extending a video."), true);
    f.model_before_ref = f.model; f.model = ref.key; toast(tt("{0} handles references. The model has been switched.", ref.name));
  } else if (!any && cur && cur.ref && f.model_before_ref) {
    const back = vids.find(m => m.key === f.model_before_ref && m.installed); delete f.model_before_ref;
    if (back) { f.model = back.key; toast(tt("Without references, {0} renders again.", back.name)); }
  }
}
/* A start image gives the video its shape, unless another one than the default was chosen. With H3 Reference the server takes care of that. */
function startShape(f, first) {
  const m = (st.meta && st.meta.video || []).find(x => x.key === f.model);
  if ((first || []).length && !(m && m.ref) && (!f.aspect || f.aspect === "16:9")) f.aspect = "auto";
}
function setv(key, v, structural = true) {
  if (key === "model" && imgTab() && st.meta) {
    const m = (st.meta[LIST[mode()]] || []).find(x => x.key === v), old = vals().prompt || "", now = m ? retoken(old, m.ref_token) : old;
    if (now !== old) { vals().prompt = now; toast(tt("Placeholders in the prompt adjusted to {0}.", m.name)); }
    const was = (st.meta[LIST[mode()]] || []).find(x => x.key === vals().model), cur = vals().mp;
    if (m && mode() === "image" && (cur == null || Number(cur) === Number((was && was.mp_default) || 1))) vals().mp = m.mp_default || 1;
  }
  if (key === "model" && vals().model && vals().model !== v) {          // for the “Recent” quick pick in the model picker
    const md = mode(), old = vals().model; st.recent[md] = [old, ...(st.recent[md] || []).filter(k => k !== old && k !== v)].slice(0, 6);
  }
  if (key === "op" && mode() === "vedit" && vals().op !== v) {         // each type remembers its engine
    const f = vals(); f.engine_by = f.engine_by || {}; f.engine_by[f.op] = f.engine || ""; f.engine = f.engine_by[v] || ""; st.open["vedit.engine"] = false;
  }
  if (key === "ref_mode") vals().strength = REF_STRENGTH[v] ?? vals().strength;
  if (mode() === "video" && REF_KEYS.includes(key)) refModel(vals(), key, v);
  if (mode() === "vedit" && key === "refs" && (v || []).length && vals().engine && !VE_REF_ENGINES.includes(vals().engine)) {
    vals().engine = ""; toast(tt("With a reference image, the engine is back on “Automatic”."));
  }
  if (key === "model" && mode() === "video" && vals().model !== v) {      // picked by hand: this choice holds, even if references are still in the form
    const m = (st.meta && st.meta.video || []).find(x => x.key === v), f = vals();
    if (m && !m.ref && REF_KEYS.some(k => (f[k] || []).length)) toast(tt("The references stay in place but only count with MiniMax H3 Reference."));
    delete f.model_before_ref;
  }
  // In the Studio a video has the shape of the project, except for loops
  if (mode() === "video" && (key === "loop" && v || key === "first" && (vals().loop || !FORM && !(vals().first || []).length))) startShape(vals(), key === "first" ? v : vals().first);
  vals()[key] = v; if (FORM) return FORM.onchange(key, structural);
  save(); if (structural) renderForm(); renderGo(); if (mode() === "inpaint" && key === "image") { st.editing = true; renderStage(); }
  if (mode() === "vedit" && ["video", "op", "engine"].includes(key)) { st.editing = true; renderStage(); } }

/* ---------------------------------------------------------------- help and notifications */
let popFor = null;
function help(btn, title, text) {
  const p = $("#pop");
  if (popFor === btn) return closePop();
  closePop(); popFor = btn; btn.classList.add("on");
  p.replaceChildren(el("b", {}, title), text); p.hidden = false;
  const r = btn.getBoundingClientRect(), w = Math.min(300, innerWidth - 24);
  p.style.width = w + "px";
  p.style.left = Math.max(12, Math.min(innerWidth - w - 12, r.left - 20)) + "px";
  const h = p.offsetHeight; p.style.top = (r.bottom + 10 + h > innerHeight ? Math.max(8, r.top - h - 10) : r.bottom + 10) + "px";
}
function closePop() { if (popFor) popFor.classList.remove("on"); popFor = null; $("#pop").hidden = true; $("#pop").classList.remove("gs-menu"); }
document.addEventListener("click", e => { if (!e.target.closest(".q") && !e.target.closest("#pop")) closePop(); });
document.addEventListener("keydown", e => { if (e.key === "Escape") closePop(); });
const qbtn = (title, text) => el("button", {class: "q", type: "button", "aria-label": tt("Explanation of {0}", title), onclick: e => { e.stopPropagation(); help(e.currentTarget, title, text); }}, "?");
function toast(msg, err, action) {
  const t = el("div", {class: "toast" + (err ? " err" : "")}, msg, action && el("button", {class: "tact", onclick: () => { t.remove(); action[1](); }}, action[0]));
  $("#toasts").append(t); setTimeout(() => t.remove(), err || action ? 7000 : 3200);
}
async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} : {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(say(d.error) || tt("Error {0}", r.status));
  return d;
}

/* ---------------------------------------------------------------- header */
function renderTabs() {
  const lora = !!(st.meta && st.meta.lora_tab);      // the LoRA tab is off as long as the server doesn't enable it ("manage.py config set lora_tab true")
  if (st.tab === "lora" && st.meta && !lora) { st.tab = "image"; save(); }
  document.body.dataset.tab = st.tab;     // the phone view orders the LoRA tab differently (settings first, then images)
  $("#tabs").replaceChildren(...[["image", tt("Image")], ["video", "Video"], ["music", tt("Music")], ["speech", tt("Speech")], ["lora", "LoRA"], ["studio", "Studio"]].filter(([k]) => k !== "lora" || lora).map(([k, l]) => el("button", {class: (st.tab === k ? "on" : "") + (k === "studio" ? " studiotab" : ""), title: k === "speech" ? tt("Text to speech: stage directions in square brackets, your own voices from short clips, dialogues with several speakers") : k === "lora" ? tt("Train your own LoRAs: teach the model a person, a character, an object or a style") : k === "studio" ? tt("Video editor: plan scenes, create images, videos and music, edit and export as a film") : "", onclick: () => { st.tab = k; save(); renderAll(); if (k === "lora") loraRefresh(); if (k === "speech") voicesRefresh(); }}, l)));
  gsToggle(st.tab === "studio");
  $("#langswitch").replaceChildren(...Object.entries(LANGS).map(([k, l]) => el("button", {class: LANG === k ? "on" : "", lang: k, title: l, "aria-label": l, onclick: () => LANG !== k && setLang(k)}, k.toUpperCase())));
  $("#modeswitch").replaceChildren(...[[false, "Easy"], [true, "Expert"]].map(([k, l]) => el("button", {class: st.expert === k ? "on" : "", title: k ? tt("Show all settings") : tt("Show only the essentials"), onclick: () => { st.expert = k; save(); renderTabs(); renderForm(); renderGo(); if (st.tab === "studio") gsInsp(); }}, l)));
}
function renderSys() {
  const t = st.tick, box = $("#sys"), off = $("#offline");
  const s = t && t.system, used = s ? s.vram_total - s.vram_free : 0, busy = !!(t && t.current);
  const key = [!!t, t && t.comfy_up, busy, t && t.active && t.active.name, s && gb(used), st.lost].join("|");
  if (key === sysKey) return;           // rebuild only on changes, otherwise clicks get lost
  sysKey = key;
  if (st.lost) { off.hidden = false; off.replaceChildren(tt("The connection to the SUPRfox server is lost. The page will reconnect by itself.")); }
  else if (t && !t.comfy_up) { off.hidden = false; off.replaceChildren(tt("ComfyUI isn't running on the GPU machine right now."), el("button", {onclick: async () => { try { await api("/api/comfy/start", {}); toast(tt("ComfyUI is starting, this takes about half a minute.")); } catch (e) { toast(e.message, true); } }}, tt("Start ComfyUI"))); }
  else off.hidden = true;
  if (!t) return box.replaceChildren();
  box.replaceChildren(
    el("span", {class: "chip", title: busy ? tt("Rendering right now") : tt("Ready")}, el("i", {class: "dot " + (!t.comfy_up ? "bad" : busy ? "busy" : "ok")}), t.comfy_up ? (busy ? tt("Rendering") : tt("Ready")) : "Offline"),
    el("span", {class: "chip hide-lg", title: tt("This model is currently in VRAM. A different one is loaded automatically with the next job.")}, tt("Loaded:"), el("b", {}, t.active ? t.active.name : used > 3 * 2 ** 30 ? tt("still unknown") : tt("no model"))),
    s ? el("span", {class: "chip", title: tt("{0}: {1} of {2} GB VRAM in use", s.gpu, gb(used), gb(s.vram_total))}, "VRAM", el("span", {class: "vram"}, el("i", {style: "width:" + (used / s.vram_total * 100).toFixed(0) + "%"})), el("b", {}, gb(used) + " GB")) : "",
    el("button", {class: "chip btn hide-md", title: tt("Removes all models from VRAM, e.g. before gaming. The next job loads its model again."), onclick: async () => { if (st.tick.current && !confirm(tt("A job is running. Free it anyway?"))) return; try { await api("/api/free", {}); toast(tt("VRAM freed.")); } catch (e) { toast(e.message, true); } }}, tt("Free VRAM")));
}

/* ---------------------------------------------------------------- form */
function lab(f, c, extra) { const t = val(f.label, c); return el("div", {class: "lab"}, el("span", {}, t), qbtn(t, val(f.help, c)), extra); }
/* Pose reference: turns a photo into a faceless mannequin in the same pose. As a reference it only dictates the pose,
   so the model can't copy the face or body of the person in the photo. */
const POSE_PROMPT = "Replace the person in <image1> with a plain light gray featureless wooden artist mannequin (jointed drawing dummy) in exactly the same pose, same body position, same arm and leg placement, same head tilt, same camera angle and framing. The mannequin has a smooth blank egg-shaped head with no face and no hair, and wears no clothes. Plain white empty background, soft even light. No watermark, no text.";
const POSE = {wait: {}, busy: new Set()};
async function toPose(file, target) {
  const ok = k => st.meta && st.meta.image.find(x => x.key === k && x.installed && x.edit_installed), m = ok("qwen") || ok("qwen-turbo");
  if (!m) return toast(tt("The pose reference needs Qwen-Image 2.1."), true);
  try {
    const r = await api("/api/jobs", {mode: "image", model: m.key, prompt: POSE_PROMPT, refs: [file.token], aspect: "auto", mp: 1});
    if (target) { POSE.wait[r.id] = Object.assign({token: file.token}, target); POSE.busy.add(file.token); renderForm(); toast(tt("Creating pose reference. It will then replace the reference image.")); }
    else { st.focus = r.id; st.pick = 0; st.side = "queue"; st.editing = false; save(); renderSideTabs(); renderStage(true); }
  } catch (e) { toast(e.message, true); }
}
function poseCheck() {
  for (const [id, t] of Object.entries(POSE.wait)) {
    const j = st.byId[id]; if (!j || ["starting", "queued", "running"].includes(j.status)) continue;
    delete POSE.wait[id]; POSE.busy.delete(t.token);
    const list = st.forms[t.md][t.key] || [], i = list.findIndex(x => x.token === t.token);
    if (j.status === "done" && j.files.length) { if (i >= 0) { list[i] = j.files[0]; toast(tt("The pose reference is done and replaces the reference image.")); } }
    else toast(tt("The pose reference failed{0}", j.error ? ": " + say(j.error) : "."), true);
    save(); renderForm(); renderGo();
  }
}
function fileThumb(file, onremove, index, dim, onpose, onview) {
  const inner = file.type === "video" ? el("video", {src: file.url + "#t=0.1", muted: true, preload: "metadata"}) : file.type === "audio" ? "♪" : el("img", {src: file.url, loading: "lazy"});
  const busy = POSE.busy.has(file.token);
  return el("div", {class: "thumb" + (file.type === "audio" ? " audio" : "") + (dim ? " dimmed" : "") + (busy ? " busy" : ""), title: (file.label ? tt("{0} (from the cast)", file.label) : file.name) + (onview ? tt("\nClick: view large.") : ""), onclick: e => { e.stopPropagation(); if (onview) onview(); }}, inner,
    index != null && el("span", {class: "ix"}, index), file.label && el("span", {class: "cap"}, file.label), busy && el("span", {class: "posing"}, el("i", {})),
    onpose && file.type === "image" && !busy && el("button", {class: "pose", type: "button", title: tt("Pose reference: replaces this photo with a faceless mannequin in the same pose. That way the model takes only the pose, not the person's face or body."), onclick: e => { e.stopPropagation(); onpose(); }}, "Pose"), el("button", {class: "x", type: "button", title: tt("Remove"), onclick: e => { e.stopPropagation(); onremove(); }}, "×"));
}
function upload(file, onprogress) {
  return new Promise((ok, fail) => {
    const x = new XMLHttpRequest(), fd = new FormData(); fd.append("file", file);
    x.open("POST", "/api/upload"); x.upload.onprogress = e => e.lengthComputable && onprogress(Math.round(e.loaded / e.total * 100));
    x.onload = () => { let d = {}; try { d = JSON.parse(x.responseText); } catch (e) {} x.status < 300 ? ok(d) : fail(new Error(say(d.error) || tt("Upload failed"))); };
    x.onerror = () => fail(new Error(tt("Upload failed"))); x.send(fd);
  });
}
/* A result can be dragged into a file field (start image, end image, frame interpolation, references). Same format as in the Studio's media bin. */
const dragFile = f => ({draggable: "true", ondragstart: e => { e.dataTransfer.setData("application/x-gen-file", JSON.stringify(gSrc(f))); e.dataTransfer.effectAllowed = "copy"; }});
function dropzone(opts) {
  /* opts: files[], max, accept, multi, onchange(files), hintText, tokens(i) */
  const {files, max, accept} = opts, full = files.length >= max, disabled = max === 0;
  const input = el("input", {type: "file", accept: accept + "/*", multiple: opts.multi, hidden: true, onchange: e => take([...e.target.files])});
  let swapping = false;
  const picker = () => typeof gPick === "function";      // a click first shows what already exists: in the studio cast, project and history, otherwise the history. Uploading starts from there.
  const box = el("div", {class: "drop" + (disabled ? " off" : ""), onclick: () => { const swap = full && max === 1 && picker();        // a full single field can be refilled with a click
      if (disabled || full && !swap) return;
      if (picker()) gPick({accept, max: swap ? 1 : max - files.length, multi: opts.multi, key: opts.key, have: files.map(f => f.token), pick: list => opts.onchange(swap ? list.slice(0, 1) : files.concat(list).slice(0, max)), browse: () => { swapping = swap; input.click(); }}); else input.click(); },
    ondragover: e => { e.preventDefault(); if (!disabled) box.classList.add("over"); }, ondragleave: () => box.classList.remove("over"),
    ondrop: e => { e.preventDefault(); box.classList.remove("over"); if (disabled) return;
      const own = e.dataTransfer.getData("application/x-gen-file");       // from the Studio's media bin
      if (own) { const f = JSON.parse(own); if (f.type !== accept) return toast(tt("This field only takes: {0}", ({image: tt("Image"), video: "Video", audio: tt("Audio")})[accept]), true);
        if (files.some(x => x.token === f.token)) return toast(tt("That's already in this field."));
        if (!full) opts.onchange(files.concat([f])); else if (max === 1) opts.onchange([f]); else toast(tt("This field is full."), true);       // a full single field gets refilled
        return; }
      take([...e.dataTransfer.files]); }});
  async function take(list) {
    list = list.filter(f => f.type.startsWith(accept + "/") || accept === "audio" && /\.(wav|mp3|flac|m4a|ogg|aac)$/i.test(f.name));
    if (!list.length) return toast(tt("This field only takes: {0}", ({image: tt("Image"), video: "Video", audio: tt("Audio")})[accept]), true);
    const swap = swapping || full && max === 1;        // a full single field gets refilled
    if (full && !swap) return toast(tt("This field is full."), true);
    const out = swap ? [] : files.slice(); st.uploading++; renderGo();
    for (const f of list.slice(0, max - out.length)) {
      const ph = el("div", {class: "thumb loading"}, "0%"); box.insertBefore(ph, box.querySelector(".hint"));
      try { out.push(await upload(f, p => ph.textContent = p + "%")); } catch (e) { toast(f.name + ": " + e.message, true); }
      ph.remove();
    }
    st.uploading--; opts.onchange(swap && !out.length ? files.slice() : out);        // the upload failed: the old file stays
  }
  files.forEach((f, i) => box.append(fileThumb(f, () => opts.onchange(files.filter((_, k) => k !== i)), opts.tokens ? opts.tokens(i) : null, i >= max, opts.pose ? () => opts.pose(f) : null,
    () => mediaBox(files.map(x => Object.assign({}, x, {label: x.label || ({image: tt("Image"), video: "Video", audio: tt("Audio")})[x.type] || tt("File")})), i))));      // a click on the thumbnail shows it large and uncropped
  if (!full) box.append(el("span", {class: "hint"}, disabled ? tt("not available") : el("span", {html: tt("<b>Drag {0} here</b> or click", files.length ? tt("more files") : ({image: tt("an image"), video: tt("a video"), audio: tt("an audio file")})[accept])})));
  box.append(input);
  return box;
}
function px(c, f) {
  const a = c.v.aspect && ASPECT_SHAPE[c.v.aspect], mp = c.v.mp;
  if (!a || !mp) return "";
  const img = mode() === "image", mul = img ? (c.m && c.m.multiple || 16) : 32, ar = a[0] / a[1];
  // like ResolutionSelector in ComfyUI: a megapixel is 1024 x 1024. LTX starts at half the size in steps of 32, so its edges are divisible by 64
  const side = k => { const s = Math.round(Math.sqrt(mp * 1048576 * k) / mul) * mul; return img || (c.m && c.m.h3) ? s : Math.floor(s / 64) * 64; };
  return tt("about {0} × {1} pixels", side(ar), side(1 / ar));
}
const refToken = (c, i) => { const t = c.m && c.m.ref_token; return TOKEN_FMT[t] && !(c.m.ref_modes || []).length ? TOKEN_FMT[t](i) : null; };
function tokensFor(c) {
  const out = [];
  if (mode() === "image") (c.v.refs || []).slice(0, c.m ? c.m.max_refs : 0).forEach((_, i) => { const t = refToken(c, i); if (t) out.push(t); });
  if (mode() === "inpaint" && c.v.how !== "refine" && (c.v.refs || []).length) for (let i = 0; i <= Math.min(c.v.refs.length, Math.max(0, (c.m ? c.m.max_refs : 1) - 1)); i++) { const t = refToken(c, i); if (t) out.push(t); }
  if (mode() === "vedit" && veRefOk(c) && ["edit", "replace", "background"].includes(c.v.op)) (c.v.refs || []).forEach((_, i) => out.push("<Picture " + (i + 1) + ">"));
  if (mode() === "video" && c.m && c.m.ref) {
    (c.v.refs || []).forEach((_, i) => out.push("<Picture " + (i + 1) + ">")); (c.v.ref_videos || []).forEach((_, i) => out.push("<Video " + (i + 1) + ">"));
    if (st.expert) (c.v.ref_audios || []).forEach((_, i) => out.push("<Audio " + (i + 1) + ">"));
  }
  return out;
}
function paintTokens(ta, back, hint, c, write) {
  /* Draws colored areas behind the text field under each placeholder: green = points to an image, red = the image for it is missing,
     gray = the model doesn't understand this notation. The text itself stays in the text field above. */
  const md = mode(), fmt = c.m && c.m.ref_token, text = ta.value, esc = x => x.replace(/[&<>]/g, ch => ({"&": "&amp;", "<": "&lt;", ">": "&gt;"})[ch]);
  const count = {
    img: md === "image" ? Math.min((c.v.refs || []).length, c.m ? c.m.max_refs : 0) : md === "inpaint" ? ((c.v.image || []).length ? 1 + (c.v.refs || []).length : 0) : 0,
    Picture: (c.v.refs || []).length, Video: (c.v.ref_videos || []).length, Audio: st.expert ? (c.v.ref_audios || []).length : 0};
  const re = /<ref_image_(\d+)>|<image(\d+)>|<(Picture|Video|Audio) (\d+)>/g, miss = [], off = [];
  let out = "", last = 0, wrong = false;
  for (const m of text.matchAll(re)) {
    let cls = "ok";
    const pic = m[3] === "Picture" && imgTab();
    if (m[3] && !pic) { if (md === "image" || md === "inpaint") continue;
      if (md === "vedit") { if (m[3] === "Picture" && (Number(m[4]) < 1 || Number(m[4]) > (veRefOk(c) ? (c.v.refs || []).length : 0))) cls = "miss"; else if (m[3] === "Audio") continue; }
      else if (!(c.m && c.m.ref)) cls = "off"; else if (Number(m[4]) < 1 || Number(m[4]) > count[m[3]]) cls = "miss"; }
    else if (!imgTab()) continue;
    else {
      const kind = pic ? "picture1" : m[1] !== undefined ? "ref_image_0" : "image1", i = kind === "ref_image_0" ? Number(m[1]) : Number(pic ? m[4] : m[2]) - 1;
      if (!TOKEN_FMT[fmt] || (c.m.ref_modes || []).length) cls = "off";
      else if (kind !== fmt) { cls = "off"; wrong = true; }
      else if (i < 0 || i >= count.img) cls = "miss";
    }
    (cls === "miss" ? miss : cls === "off" ? off : []).push(m[0]);
    out += esc(text.slice(last, m.index)) + '<mark class="' + cls + '">' + esc(m[0]) + "</mark>"; last = m.index + m[0].length;
  }
  back.innerHTML = out + esc(text.slice(last)) + "\n ";
  back.style.right = Math.max(0, ta.offsetWidth - ta.clientWidth - 2) + "px"; back.scrollTop = ta.scrollTop;
  const lines = [], uniq = a => [...new Set(a)].join(", ");
  if (miss.length) lines.push(el("span", {}, tt("{0} to no image. Drop the image for it or remove the placeholder.", uniq(miss) + (new Set(miss).size > 1 ? tt(" point") : tt(" points")))));
  if (off.length && wrong) lines.push(el("span", {}, tt("{0} writes placeholders differently. ", c.m.name), el("button", {type: "button", onclick: () => write(retoken(text, fmt))}, tt("Adjust"))));
  else if (off.length) lines.push(el("span", {}, md === "video" ? tt("Placeholders only work with MiniMax H3 Reference.") : fmt === "style" ? tt("With Krea, images only set the style, placeholders have no effect here.") : tt("This model doesn't support placeholders. Describe the images in words.")));
  if (md === "video" && c.m && c.m.ref && count.Picture && !writes(c) && !/<Picture \d+>/.test(text))
    lines.push(el("span", {}, tt("Refer to the reference images in the prompt, e.g. “the woman from <Picture 1>”, or turn on “Rewrite prompt”.")));
  if (md === "inpaint" && c.v.how !== "refine" && (c.v.refs || []).length && refToken(c, 1) && !writes(c) && ![...text.matchAll(re)].some(m => m[0] !== refToken(c, 0)))
    lines.push(el("span", {}, tt("Refer to the reference image in the prompt, e.g. “the dog from {0}”, or turn on “Rewrite prompt”.", refToken(c, 1))));
  if (md === "vedit" && (c.v.refs || []).length && veRefOk(c) && ["edit", "replace"].includes(c.v.op) && !writes(c) && veEngine(c) !== "inpaint" && !/<Picture \d+>/.test(text))
    lines.push(el("span", {}, tt("Refer to the reference image in the prompt, e.g. “the dog from <Picture 1>”, or turn on “Rewrite prompt”.")));
  hint.hidden = !lines.length; hint.replaceChildren(...lines);
}
function field(f, c) {
  const v = c.v[f.key], wrap = el("div", {class: "f" + (f.half ? " half" : "") + (f.type === "prompt" ? " prompt" : "")});
  const note = val(f.note, c);
  if (f.type === "prompt" || f.type === "text") {
    const ta = el("textarea", {rows: f.rows || (f.type === "prompt" ? 5 : 2), placeholder: val(f.ph, c) || "", spellcheck: "false", oninput: e => { setv(f.key, e.target.value, false); auto(); }}, );
    ta.value = v || "";
    const auto = () => { ta.style.height = "auto"; ta.style.height = Math.min(360, ta.scrollHeight + 2) + "px"; };
    let paint = () => {};
    if (f.type === "prompt") {
      const back = el("div", {class: "hlback"}), hint = el("div", {class: "tokhint", hidden: true});
      const write = t => { ta.value = t; setv(f.key, t, false); auto(); paint(); };
      paint = mode() === "speech" ? () => paintSpeech(ta, back, hint, c) : () => paintTokens(ta, back, hint, c, write);
      if (mode() === "speech") ta.addEventListener("speakers", () => {        // the number of speakers changed: redraw buttons and dialogue field, keep the caret
        const a = ta.selectionStart, b = ta.selectionEnd, top = ta.scrollTop, had = document.activeElement === ta; FORM ? gsInsp() : renderForm();
        const n = $(speechBox() + " .f.prompt textarea"); if (n && had) { n.focus(); n.setSelectionRange(a, b); n.scrollTop = top; } });
      ta.addEventListener("input", paint); ta.addEventListener("scroll", () => { back.scrollTop = ta.scrollTop; });
      ta.addEventListener("keydown", e => {            // a placeholder is deleted as a whole
        if (e.key !== "Backspace" || ta.selectionStart !== ta.selectionEnd) return;
        const m = ta.value.slice(0, ta.selectionStart).match(/(<ref_image_\d+>|<image\d+>|<(?:Picture|Video|Audio) \d+>)$/);
        if (m) { e.preventDefault(); ta.setRangeText("", ta.selectionStart - m[1].length, ta.selectionStart, "end"); setv(f.key, ta.value, false); auto(); paint(); }
      });
      wrap.append(lab(f, c), el("div", {class: "hl"}, back, ta), hint);
    } else wrap.append(lab(f, c), ta);
    paint(); requestAnimationFrame(() => { auto(); paint(); });
    wrap._refit = () => { auto(); paint(); };
    if (f.type === "prompt" && mode() === "speech") wrap.append(speechPalette(ta, c, t => { setv(f.key, t, false); auto(); paint(); }));
    else if (f.type === "prompt") {
      const toks = tokensFor(c);
      if (toks.length) wrap.append(el("div", {class: "tokens", title: tt("Click to insert the placeholder into the prompt")}, toks.map(t => el("button", {type: "button", onclick: () => {
        const s = ta.selectionStart ?? ta.value.length; ta.setRangeText(t, s, ta.selectionEnd ?? s, "end"); setv(f.key, ta.value, false); ta.focus(); auto(); paint(); }}, t))));
    }
  } else if (f.type === "files") {
    const files = Array.isArray(v) ? v : [], max = f.multi ? (val(f.max, c) ?? 9) : 1;
    wrap.append(lab(f, c, f.multi && max > 0 && el("span", {class: "val"}, files.length + " / " + max)),
      dropzone({files, max, accept: f.accept, multi: f.multi, key: f.key, onchange: list => setv(f.key, list), pose: f.key === "refs" && imgTab() && !FORM ? (md => file => toPose(file, {md, key: f.key}))(mode()) : null,
        tokens: i => f.key === "refs" && mode() === "image" ? (c.m && c.m.ref_token === "style" ? tt("Style") : refToken(c, i) ? i + (c.m.ref_token === "ref_image_0" ? 0 : 1) : null)
          : f.key === "refs" && mode() === "inpaint" ? (refToken(c, i + 1) ? i + (c.m.ref_token === "ref_image_0" ? 1 : 2) : null) : f.multi ? i + 1 : null}));
  } else if (f.type === "ops") {
    veOpsField(f, c, wrap);
  } else if (f.type === "voices") {
    voicesField(f, c, wrap, lab(f, c));
  } else if (f.type === "orbit") {
    orbitField(f, c, wrap);
  } else if (f.type === "engines") {
    enginesField(f, c, wrap);
  } else if (f.type === "model" && modelField(f, c, wrap, v)) {
    /* long list: card with overview, see pick.js */
  } else if (f.type === "model") {
    const list = c.meta[LIST[mode()]] || [];
    wrap.append(lab(f, c), el("div", {class: "models"}, list.map(m => el("button", {type: "button", class: "model" + (m.key === v ? " on" : "") + (m.installed ? "" : " off") + (m.uncensored ? " unc" : ""),
      title: m.installed ? "" : howToGet(m), onclick: () => m.installed && setv("model", m.key)},
      el("span", {class: "n"}, m.name), el("span", {class: "t"}, m.installed ? m.tag : tt("not installed")), m.uncensored && el("span", {class: "u"}, "18+"),
      el("span", {class: "d"}, m.desc), el("span", {class: "lic"}, tt("License: {0}", m.license))))));
  } else if (f.type === "aspect") {
    const easy = ["1:1", "4:3", "16:9", "3:4", "9:16"], all = ["1:1", "4:3", "3:2", "16:9", "21:9", "3:4", "2:3", "9:16"];
    let opts = (st.expert ? all : easy).filter(a => c.meta.aspects ? c.meta.aspects.includes(a) : true);
    if (v && v !== "auto" && !opts.includes(v)) opts.push(v);
    const autoOk = f.auto && f.auto(c);
    if (v === "auto" && !autoOk) c.v[f.key] = f.def;
    const cur = c.v[f.key];
    wrap.append(lab(f, c), el("div", {class: "chips"},
      autoOk && el("button", {type: "button", class: cur === "auto" ? "on" : "", onclick: () => setv(f.key, "auto")}, f.autoLabel || tt("Match reference")),
      opts.map(a => { const [w, h] = ASPECT_SHAPE[a], k = 15 / Math.max(w, h); return el("button", {type: "button", class: cur === a ? "on" : "", onclick: () => setv(f.key, a)}, el("i", {class: "shape", style: "width:" + Math.round(w * k) + "px;height:" + Math.round(h * k) + "px"}), a); })));
  } else if (f.type === "mp") {
    const cur = Number(v);
    wrap.append(lab(f, c, el("span", {class: "val"}, dec(cur.toFixed(2).replace(/0$/, "")) + " MP")), el("div", {class: "chips"}, f.presets.map(([n, l]) => el("button", {type: "button", class: Math.abs(cur - n) < 0.001 ? "on" : "", onclick: () => setv(f.key, n)}, l, el("small", {}, dec(n) + " MP")))));
    if (st.expert) wrap.append(range(f, c, cur));
    const hint = px(c, f); if (hint && (c.v.aspect !== "auto")) wrap.append(el("div", {class: "pxhint"}, hint));
  } else if (f.type === "chips") {
    const opts = val(f.options, c), cur = String(c.v[f.key] ?? "");
    wrap.append(lab(f, c), el("div", {class: "chips"}, opts.map(([k, l, sw]) => el("button", {type: "button", class: cur === String(k) ? "on" : "", onclick: () => setv(f.key, k)}, sw && el("i", {class: "swatch", style: "background:" + sw}), l))));
  } else if (f.type === "select") {
    const sel = el("select", {class: "sel", onchange: e => setv(f.key, e.target.value)}, val(f.options, c).map(([k, l]) => el("option", {value: k}, l)));
    sel.value = String(v ?? ""); wrap.append(lab(f, c), sel);
  } else if (f.type === "toggle") {
    const off = f.off ? f.off(c) : "", on = !off && (f.eff ? f.eff(c) : v);
    wrap.append(el("button", {type: "button", class: "toggle" + (on ? " on" : "") + (off ? " off" : ""), title: off, onclick: () => off || setv(f.key, !on)}, el("i"), f.label, qbtn(f.label, val(f.help, c))));
    if (off) wrap.append(el("div", {class: "note"}, off));
  } else if (f.type === "number") {
    const inp = el("input", {type: "number", min: f.min, max: val(f.max, c), step: f.step, placeholder: val(f.ph, c) || "", oninput: e => setv(f.key, e.target.value === "" ? "" : Number(e.target.value), false)});
    inp.value = v ?? "";
    wrap.append(lab(f, c), f.unit ? el("div", {class: "unit"}, inp, el("span", {}, f.unit)) : inp);
  } else if (f.type === "range") {
    const cur = Math.min(Number(v), val(f.max, c));
    wrap.append(lab(f, c, el("span", {class: "val"}, dec(cur) + (f.unit ? " " + f.unit : ""))), range(f, c, cur));
  } else if (f.type === "seed") {
    const inp = el("input", {type: "number", min: 0, step: 1, placeholder: tt("random"), oninput: e => setv(f.key, e.target.value === "" ? "" : Number(e.target.value), false)});
    inp.value = v ?? "";
    wrap.append(lab(f, c), el("div", {class: "seedrow"}, inp, el("button", {type: "button", title: tt("Enter a random seed"), onclick: () => setv(f.key, Math.floor(Math.random() * 2 ** 32))}, "⚄"), el("button", {type: "button", title: tt("Clear (always random)"), onclick: () => setv(f.key, "")}, "×")));
  } else if (f.type === "keyframes") {
    const rows = Array.isArray(v) ? v : [];
    const upd = () => setv(f.key, rows.slice());
    wrap.append(lab(f, c), rows.map((r, i) => {
      const pos = el("input", {type: "text", placeholder: f.posPh, title: f.posLabel, oninput: e => { r.pos = e.target.value; setv(f.key, rows, false); }}); pos.value = r.pos ?? "";
      return el("div", {class: "kf"}, pos, dropzone({files: r.file ? [r.file] : [], max: 1, accept: "image", onchange: l => { r.file = l[0] || null; upd(); }}), el("button", {class: "rm", type: "button", title: tt("Remove row"), onclick: () => { rows.splice(i, 1); upd(); }}, "×"));
    }), el("button", {class: "add", type: "button", onclick: () => { rows.push({pos: "", file: null}); upd(); }}, tt("+ Add image")));
  }
  if (f.type === "loras") {
    const list = loraList(c), cur = (v || []).filter(l => list.some(x => x.name === l.name));
    wrap.append(lab(f, c), el("div", {class: "loras"}, list.map(l => {
      const on = cur.find(x => x.name === l.name), missing = on && l.trigger && !(c.v.prompt || "").toLowerCase().includes(l.trigger.toLowerCase());
      const out = el("span", {class: "val"}, on ? dec(on.strength.toFixed(2)) : "");
      const sl = on && el("input", {type: "range", min: 0.2, max: 1.5, step: 0.05, style: "--fill:" + ((on.strength - 0.2) / 1.3 * 100) + "%", title: tt("Strength: 1.0 is normal. Less gives the model more freedom, more pushes what was learned through harder."),
        oninput: e => { on.strength = Number(e.target.value); e.target.style.setProperty("--fill", ((on.strength - 0.2) / 1.3 * 100) + "%"); out.textContent = dec(on.strength.toFixed(2)); setv(f.key, cur, false); }});
      if (sl) sl.value = on.strength;
      return el("div", {class: "lorarow" + (on ? " on" : "")},
        el("button", {type: "button", class: "lorapick", title: l.steps ? tt("{0} steps, rank {1}, {2} MB", l.steps, l.rank, l.mb) : "", onclick: () => setv(f.key, on ? cur.filter(x => x.name !== l.name) : cur.concat({name: l.name, strength: 1}))},
          el("i"), el("span", {class: "n"}, l.label), l.trigger && el("code", {}, l.trigger), out),
        sl, missing && el("button", {type: "button", class: "loratrig", onclick: () => { setv("prompt", l.trigger + ((c.v.prompt || "").trim() ? ", " + c.v.prompt.trim() : " ")); }}, tt("Trigger word “{0}” is missing from the prompt. Insert", l.trigger)));
    })));
  }
  if (note) wrap.append(el("div", {class: "note"}, note));
  if (f.group) wrap.dataset.group = f.group;
  if (f.fold) foldable(wrap, f, c);
  return wrap;
}
/* Collapsible field: a click on the label collapses it, collapsed the row shows the start of the content */
function foldable(wrap, f, c) {
  const key = mode() + "." + f.key, head = wrap.querySelector(".lab"); if (!head) return;
  const prev = el("span", {class: "fprev"}), text = () => { const t = String(vals()[f.key] || "").replace(/\s+/g, " ").trim(); prev.textContent = t || tt("empty"); };
  head.prepend(el("i", {class: "chev"})); head.append(prev); head.title = tt("Click to expand or collapse the field");
  wrap.classList.add("fold"); if (st.open[key] === false) wrap.classList.add("shut"); text();
  head.addEventListener("click", e => {
    if (e.target.closest("button, a")) return;
    const shut = wrap.classList.toggle("shut"); st.open[key] = !shut; save(); text();
    if (!shut && wrap._refit) requestAnimationFrame(wrap._refit);
  });
}
/* Fields with the same group sit together in a collapsible box (closed until opened). The badge shows how many of them were changed. */
const GROUPS = {more: "More options"};
function grouped(kids, c, md) {
  const out = [];
  for (const k of kids) {
    const g = k && k.dataset && k.dataset.group, last = out[out.length - 1];
    if (!g) { out.push(k); continue; }
    if (last && last.dataset && last.dataset.box === g) { last.lastChild.append(k); continue; }
    const key = md + ".g." + g, fields = SCHEMA[md].filter(f => f.group === g && applies(f, c)), set = fields.filter(f => { const v = c.v[f.key]; return !(v === undefined || v === null || v === "" || v === (f.def ?? "")); });
    const box = el("div", {class: "fbox" + (st.open[key] ? "" : " shut")}); box.dataset.box = g;
    box.append(el("div", {class: "fboxhead", role: "button", tabindex: "0", title: tt("Click to expand or collapse the section"),
        onclick: e => { if (e.target.closest("button")) return; const shut = box.classList.toggle("shut"); st.open[key] = !shut; save(); if (!shut) box.querySelectorAll(".f").forEach(x => x._refit && requestAnimationFrame(x._refit)); },
        onkeydown: e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.currentTarget.click(); } }},
      el("i", {class: "chev"}), el("span", {}, GROUPS[g] || g), set.length ? el("span", {class: "cnt"}, tt("{0} active", set.length)) : null,
      set.length ? el("button", {type: "button", class: "fboxreset", title: tt("Resets all entries in this section"), onclick: () => { const v = vals(); for (const f of fields) { if (f.def !== undefined) v[f.key] = f.def; else delete v[f.key]; } if (FORM) FORM.onchange(fields[0].key, true); else { save(); renderForm(); } }}, tt("Reset")) : null),
      el("div", {class: "fboxbody"}, k));
    out.push(box);
  }
  return out;
}
function range(f, c, cur) {
  const min = f.min, max = val(f.max, c);
  const r = el("input", {type: "range", min, max, step: f.step, style: "--fill:" + ((cur - min) / (max - min) * 100) + "%", oninput: e => { const n = Number(e.target.value); e.target.style.setProperty("--fill", ((n - min) / (max - min) * 100) + "%"); const lv = e.target.closest(".f").querySelector(".val"); if (lv) lv.textContent = (f.type === "mp" ? dec(n.toFixed(2).replace(/0$/, "")) + " MP" : dec(n) + (f.unit ? " " + f.unit : "")); vals()[f.key] = n; save(); },
    onchange: () => renderForm()});
  r.value = cur; return r;
}
function renderForm() {
  if (st.tab === "studio") return;
  if (st.tab === "lora") return loraForm();
  lFormKey = "";
  const form = $("#form"), top = form.scrollTop, c = ctx(), md = mode();
  const kids = [];
  if (st.tab === "image") kids.push(el("div", {class: "f"}, el("div", {class: "lab"}, el("span", {}, tt("Type")), qbtn(tt("Type"), tt("Create: a new image from text, optionally with reference images. Edit: mark an area in the image (with the brush or automatic selection) and regenerate only that. Upscale: make an existing image larger and sharper, either true to the original or with invented detail."))),
    el("div", {class: "seg", style: "display:inline-flex"}, [["image", tt("Create")], ["inpaint", tt("Edit")], ["upscale", tt("Upscale")]].map(([k, l]) => el("button", {type: "button", class: st.imode === k ? "on" : "", onclick: () => { st.imode = k; st.editing = true; save(); renderAll(); }}, l)))));
  if (st.tab === "video") kids.push(el("div", {class: "f"}, el("div", {class: "lab"}, el("span", {}, tt("Type")), qbtn(tt("Type"), tt("Create: a new video from text, with a start image, start and end image, references or a control video. Edit: change an existing video, i.e. replace or remove things, swap the background, change it by instruction, change style, character, camera angle, day to night and frame, cut out the subject, create sound effects for the picture, move lips to a voice recording, plus upscale, frame interpolation and deflicker. Layout to Render: a simple 3D animation (e.g. from Blender) sets camera and geometry, look images define material and light. Layout to Render runs on LTX-2.5 and produces a video without sound."))),
    el("div", {class: "seg", style: "display:inline-flex"}, [["video", tt("Create")], ["vedit", tt("Edit")], ["layout", "Layout to Render"]].map(([k, l]) => el("button", {type: "button", class: st.vmode === k ? "on" : "", onclick: () => { st.vmode = k; st.editing = true; save(); renderAll(); }}, l)))));
  const shown = SCHEMA[md].filter(f => visible(f, c));
  kids.push(...shown.filter(f => !f.expert).map(f => field(f, c)));
  const ex = shown.filter(f => f.expert);
  if (ex.length) kids.push(el("div", {class: "divider"}, tt("Advanced settings")), ...ex.map(f => field(f, c)));
  form.replaceChildren(...grouped(kids, c, md)); form.scrollTop = top; closePop();
}
function collect() {
  const c = ctx(), md = mode(), p = {mode: md};
  for (const f of SCHEMA[md]) {
    if (!applies(f, c) || f.sendIf && !f.sendIf(c) || f.off && f.off(c)) continue;
    let v = (!f.expert || st.expert) ? c.v[f.key] : f.def;
    if (v === undefined || v === "" || v === null) continue;
    if (f.type === "files") { const max = f.multi ? (val(f.max, c) ?? 9) : 1; const t = (v || []).slice(0, max).map(x => x.token); if (!t.length) continue; v = f.multi ? t : t[0]; }
    if (f.type === "keyframes") { v = (v || []).filter(r => r.file && String(r.pos).trim()).map(r => ({pos: r.pos, file: r.file.token})); if (!v.length) continue; }
    if (f.type === "voices") { v = speechCast({voices: v}).map(id => voiceById(id) || isClip(id) ? id : ""); while (v.length && !v[v.length - 1]) v.pop(); if (!v.length) continue; }
    if (f.type === "range" || f.type === "number") v = Math.min(Number(v), val(f.max, c) ?? Infinity);
    if (f.type === "loras") { const ok = loraList(c); v = (v || []).filter(l => ok.some(x => x.name === l.name)); if (!v.length) continue; }
    p[f.key] = v;
  }
  if (md === "layout") delete p.model;
  if (md === "inpaint") { if (p.how !== "refine") delete p.denoise; delete p.how; }
  if (!p.custom) { if (md !== "video") { delete p.width; delete p.height; } } else { delete p.aspect; delete p.mp; }
  delete p.custom;
  return p;
}
function problem() {
  const c = ctx(), md = mode();
  if (!st.meta) return tt("Loading ...");
  if (st.uploading) return tt("Uploading file ...");
  edUse(md === "vedit" ? "video" : "image");
  if (md === "vedit") return veProblem(c);
  if (md === "speech") return speechProblem(c);
  if (md === "layout" ? !st.meta.layout : !(c.m && c.m.installed)) return howToGet(md === "layout" ? {pack: "ltx-layout"} : c.m);       // first of all: is there anything to compute with
  if (md === "inpaint") return !(c.v.image || []).length ? tt("Drag in an image first") : !ED.has || ED.key !== c.v.image[0].token ? tt("First mark an area in the image") : c.v.how !== "refine" && !(c.v.prompt || "").trim() ? tt("Describe what should appear there") : "";
  if (md === "music") return !(c.v.prompt || "").trim() ? tt("Describe the style first") : "";
  if (md === "upscale") return !(c.v.image || []).length ? tt("Drag in an image first") : "";
  if (md === "image" && c.m && c.m.min_refs && (c.v.refs || []).length < c.m.min_refs) return tt("This model needs {0} images", c.m.min_refs);
  if (!(c.v.prompt || "").trim() && !(md === "image" && c.m && c.m.default_prompt)) return tt("Write a prompt first");
  if (md === "layout" && !(c.v.layout_video || []).length) return tt("Layout video is missing");
  if (md === "layout" && !(c.v.first || []).length && !(c.v.last || []).length && !(c.v.keyframes || []).some(k => k.file)) return tt("At least one look image required");
  if (extMode(c) && c.m && c.m.ref) return tt("H3 Reference can't extend videos");
  if (md === "video" && !extMode(c) && (c.v.last || []).length && !(c.v.first || []).length && !(c.m && c.m.ref)) return tt("An end image needs a start image");
  return "";
}
let goKey = "", sysKey = "";
function renderGo() {
  if (st.tab === "studio") return gsGo();
  if (st.tab === "lora") return loraGo();
  if (lGoKey) { lGoKey = ""; goKey = ""; }
  const t = st.tick, why = problem(), n = t ? t.queue.length : 0;
  let sub = "";
  if (t && !t.comfy_up) sub = tt("ComfyUI not reachable");
  else if (why) sub = why;
  else if (!n) sub = tt("Queue is empty, starts right away");
  else sub = tt("{0} ahead, {1} wait", n === 1 ? tt("1 job") : tt("{0} jobs", n), rough(t.wait));
  const off = !!why || !!(t && !t.comfy_up), label = mode() === "upscale" ? tt("Upscale") : mode() === "inpaint" ? (vals().how === "refine" ? tt("Refine area") : tt("Regenerate area")) : st.tab === "image" ? tt("Create image") : st.tab === "music" ? tt("Create music") : st.tab === "speech" ? tt("Create speech") : mode() === "vedit" ? veGoLabel(ctx()) : extMode(ctx()) ? tt("Extend video") : tt("Create video"), key = [off, label, sub, n, !st.meta].join("|");
  if (key === goKey) return;            // rebuild only on changes, otherwise clicks get lost
  goKey = key;
  $("#go").replaceChildren(
    el("div", {class: "gorow"}, el("button", {class: "gobtn", disabled: off, onclick: submit}, label),
      el("button", {class: "newbtn", title: tt("Clears this form for something completely new: prompt, images, seed and settings go back to the start. The selected model stays, and so does the history."), onclick: resetForm}, tt("New"))),
    el("div", {class: "gofoot"}, el("div", {class: "gosub"}, t && t.comfy_up && !why && el("i", {class: "dot " + (n ? "busy" : "ok")}), sub),
      /* The license of Drama 3 wants exactly these words where people can see them, so they are neither translated nor put into a tooltip */
      st.tab === "speech" && el("div", {class: "gosub", title: st.meta ? tt("License: {0}", st.meta.speech.license) : ""}, "Built with Fish Audio"),
      st.tab === "music" && aceLink()));
}
/* The license of ACE Music wants its name with this link wherever music is made, whichever model is selected */
const aceLink = () => el("div", {class: "gosub"}, el("span", {}, "Built with ", el("a", {href: "https://acemusic.ai", target: "_blank", rel: "noopener"}, "ACE Music")));
function resetForm() {
  const md = mode(), old = st.forms[md], keep = old.model ? {model: old.model} : {};
  const mask = md === "inpaint" && ED.canvas && ED.has ? ED.canvas.toDataURL() : null;
  const focus = st.focus, pick = st.pick;
  st.forms[md] = keep; defaults(); st.focus = ""; st.pick = 0; if (md === "inpaint") { st.editing = true; edClear(); }
  if (md === "vedit") { st.editing = true; VE.key = null; }      /* "" = preview left empty on purpose (null would show the newest result) */
  save(); renderAll(); renderStage(true);
  toast(tt("All cleared. Your images stay in the gallery."), false, [tt("Undo"), () => { st.forms[md] = old; st.focus = focus; st.pick = pick; save(); renderAll(); renderStage(true); if (mask) setTimeout(() => { const im = new Image(); im.onload = () => { const c = ED.canvas; if (!c) return; edSnap(); c.getContext("2d").drawImage(im, 0, 0, c.width, c.height); edCheck(); renderGo(); }; im.src = mask; }, 600); }]);
}
async function submit() {
  try {
    const p = collect();
    if (p.mode === "inpaint") { st.uploading++; renderGo(); try { p.mask = (await upload(new File([await maskBlob()], "mask.png", {type: "image/png"}), () => {})).token; } finally { st.uploading--; renderGo(); } }
    if (p.mode === "vedit") await veSubmit(p);
    const r = await api("/api/jobs", p); st.focus = r.id; st.pick = 0; st.side = "queue"; st.editing = false; save(); renderSideTabs(); renderStage(true);
  }
  catch (e) { toast(e.message, true); }
}

/* ---------------------------------------------------------------- audio: waveform and player (the Studio also draws its audio tracks with it) */
const PEAKS = new Map();
let audioCtx = null;
/* Returns n peak values (0 to 1) of an audio or video file. Each file is decoded once and cached. */
function peaks(url, n = 600) {
  const key = url + "|" + n;
  if (!PEAKS.has(key)) PEAKS.set(key, (async () => {
    audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
    const buf = await audioCtx.decodeAudioData(await (await fetch(url)).arrayBuffer());
    const out = new Float32Array(n), ch = [...Array(Math.min(2, buf.numberOfChannels))].map((_, i) => buf.getChannelData(i)), per = buf.length / n;
    for (let i = 0; i < n; i++) { let m = 0; const a = Math.floor(i * per), b = Math.min(buf.length, Math.floor((i + 1) * per)), step = Math.max(1, Math.floor((b - a) / 200));
      for (const c of ch) for (let k = a; k < b; k += step) { const v = Math.abs(c[k]); if (v > m) m = v; } out[i] = m; }
    return {peaks: out, duration: buf.duration};
  })().catch(e => { PEAKS.delete(key); throw e; }));
  return PEAKS.get(key);
}
function drawPeaks(cv, pk, played = 0) {
  const dpr = window.devicePixelRatio || 1, w = cv.clientWidth, h = cv.clientHeight; if (!w || !h) return;
  if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }      // also when only the height changes: otherwise a remnant of the old drawing stays at the bottom
  const g = cv.getContext("2d"), css = getComputedStyle(document.documentElement), acc = css.getPropertyValue("--acc").trim(), dim = css.getPropertyValue("--line2").trim();
  g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h);
  const bar = 3, gap = 2, count = Math.floor(w / (bar + gap));
  for (let i = 0; i < count; i++) {
    const v = pk ? pk[Math.floor(i / count * pk.length)] : 0.04, bh = Math.max(2, Math.pow(v, 0.8) * (h - 8));
    g.fillStyle = i / count < played ? acc : dim; g.beginPath(); g.roundRect(i * (bar + gap), (h - bh) / 2, bar, bh, 1.5); g.fill();
  }
}
const jobText = j => (j.cmd === "stems" || j.cmd === "voice" ? say(j.prompt) : j.prompt) || "";      // the server names these two jobs itself, everything else is what someone typed
const songTitle = j => String(j && (j.params && j.params.title || j.args && j.args.title) || "").trim();
/* What is on a split track. The files are called "<title> Music.flac" and "<title> without Music.flac". */
const stemName = (j, f) => { const n = f.name.replace(/\.[^.]+$/, ""), title = songTitle(j), t = title && n.startsWith(title + " ") ? n.slice(title.length + 1) : n; return t.startsWith("without ") ? tt("without {0}", say(t.slice(8))) : say(t); };
/* The cards of a recording and its faster version differ in the speed behind the name of the model */
const pace = j => j.cmd === "speech" && (j.args || {}).speed > 1 ? " " + dec(j.args.speed) + "×" : "";
/* The model for the corner of a tile, where there is not much room */
const shortModel = j => (say(j.model_name) || "").replace(/ \(.*\)$/, "").replace("MiniMax ", "").replace("-Image", "") + pace(j);
/* Header of a queue card: a song with a title is named after the title, the model sits small next to it */
const qName = j => songTitle(j) ? [el("span", {class: "qt"}, songTitle(j)), el("span", {class: "qm"}, say(j.model_name) + pace(j))] : say(j.model_name) + pace(j);
/* File name for downloading: the song title, if there is one. A faster recording says so, otherwise it would have the name of the first one */
const songFile = (j, f) => { const t = songTitle(j).replace(/[\\/:*?"<>|]+/g, " ").trim(), s = j.cmd === "speech" && (j.args || {}).speed > 1 ? " " + j.args.speed + "x" : ""; return t ? t + s + (f.name.match(/\.[a-z0-9]+$/i) || [""])[0] : f.name; };
function audioPlayer(f, j) {
  const au = el("audio", {src: f.url, preload: "metadata"}), cv = el("canvas", {class: "wave"}), time = el("span", {class: "atime"}, "0:00"), btn = el("button", {class: "aplay", title: tt("Play or pause (space bar)")}, "▶");
  let pk = null;
  const paint = () => { drawPeaks(cv, pk, au.duration ? au.currentTime / au.duration : 0); const r = au.playbackRate || 1; time.textContent = fmt(au.currentTime / r) + " / " + (au.duration ? fmt(au.duration / r) : "0:00"); };
  peaks(f.url).then(r => { pk = r.peaks; paint(); }).catch(() => {});
  const loop = () => { if (!cv.isConnected) return; paint(); if (!au.paused) requestAnimationFrame(loop); };
  au.addEventListener("play", () => { btn.textContent = "❚❚"; loop(); }); au.addEventListener("pause", () => { btn.textContent = "▶"; paint(); });
  for (const ev of ["loadedmetadata", "seeked", "ratechange"]) au.addEventListener(ev, paint);
  btn.onclick = () => au.paused ? au.play() : au.pause();
  const seek = e => { const r = cv.getBoundingClientRect(); if (au.duration) au.currentTime = Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) * au.duration; };
  cv.addEventListener("pointerdown", e => { seek(e); cv.setPointerCapture(e.pointerId); cv.onpointermove = seek; });
  cv.addEventListener("pointerup", () => { cv.onpointermove = null; });
  new ResizeObserver(paint).observe(cv);
  const box = el("div", {class: "frame media audio", tabindex: "0"}, el("div", {class: "ahead"}, el("span", {class: "anote"}, j.cmd === "speech" ? "❝" : "♪"), el("div", {}, el("b", {}, songTitle(j) || say(j.model_name)), el("small", {}, (songTitle(j) ? say(j.model_name) + " · " : "") + (j.cmd === "stems" ? f.name.replace(/\.[^.]+$/, "") : j.cmd === "speech" ? tt("Speech{0}", j.args && j.args.voice_names ? " · " + j.args.voice_names : "") : j.args && j.args.vocals ? tt("Song with vocals") : "Instrumental")))), cv, el("div", {class: "abar"}, btn, time), au);
  box.addEventListener("keydown", e => { if (e.code === "Space") { e.preventDefault(); btn.onclick(); } });
  box.au = au; return box;
}

/* ---------------------------------------------------------------- preview */
const R = {cv: null, p: 0, target: 0, raf: 0, cells: null, cols: 0, rows: 0, off: null};
function animStart(cv, ar, n = 56) {
  R.cv = cv; R.cols = ar >= 1 ? n : Math.round(n * ar); R.rows = ar >= 1 ? Math.round(n / ar) : n;
  R.off = document.createElement("canvas"); R.off.width = R.cols; R.off.height = R.rows;
  R.cells = Float32Array.from({length: R.cols * R.rows}, () => Math.random());
  cancelAnimationFrame(R.raf); R.raf = requestAnimationFrame(animFrame);
}
function animFrame(ts) {
  if (!R.cv || !R.cv.isConnected) { R.cv = null; return; }
  R.p += (R.target - R.p) * 0.05;
  const {cols, rows, cells} = R, g = R.off.getContext("2d"), img = g.createImageData(cols, rows), d = img.data, t = ts / 1000, p = R.p;
  const tick = Math.floor(t * 14);
  for (let y = 0; y < rows; y++) for (let x = 0; x < cols; x++) {
    const i = y * cols + x, u = x / cols, v = y / rows;
    const a = 0.5 + 0.5 * Math.sin(u * 5.2 + t * 0.55 + Math.sin(v * 3.7 - t * 0.35) * 1.6);
    const b = 0.5 + 0.5 * Math.sin(v * 4.4 - t * 0.45 + Math.cos(u * 2.9 + t * 0.28) * 1.8);
    const k = Math.pow(a * b, 0.85);
    let r = 10 + k * 175, gr = 14 + k * 235, bl = 12 + k * 60 + (1 - a) * b * 70;
    const edge = cells[i] - p * 1.08;                        // cells "develop" bit by bit
    if (edge > 0) {
      const n = ((Math.sin((i + 1) * 12.9898 + tick * 78.233) * 43758.5453) % 1 + 1) % 1, nz = n * n * 150;
      const m = Math.min(1, edge * 6 + 0.25);
      r = r * (1 - m) * 0.6 + nz * m * 0.55; gr = gr * (1 - m) * 0.6 + nz * m * 0.6; bl = bl * (1 - m) * 0.6 + nz * m * 0.58;
    } else if (edge > -0.035) { r = 235; gr = 255; bl = 170; }  // a freshly developed cell flashes briefly
    const o = i * 4; d[o] = r; d[o + 1] = gr; d[o + 2] = bl; d[o + 3] = 255;
  }
  g.putImageData(img, 0, 0);
  const cv = R.cv, w = cv.clientWidth, h = cv.clientHeight;
  if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
  const c2 = cv.getContext("2d"); c2.imageSmoothingEnabled = false; c2.drawImage(R.off, 0, 0, w, h);
  R.raf = requestAnimationFrame(animFrame);
}
const PIC_AR = {};        // shape of the start images looked at so far, 0 while one is loading
function jobAr(j) {
  const a = j.args || {};
  if (a.width && a.height) return a.width / a.height;
  const s = ASPECT_SHAPE[a.aspect]; if (s) return s[0] / s[1];
  const pic = j.kind === "video" && jobInputs(j).find(f => f.type === "image" && (f.label === "Start image" || f.label === tt("Start image")));
  if (pic && PIC_AR[pic.url] === undefined) {
    const i = new Image(); PIC_AR[pic.url] = 0; i.src = pic.url;
    i.onload = () => { PIC_AR[pic.url] = i.naturalWidth / i.naturalHeight; if (st.focus === j.id) renderStage(true); };
  }
  return pic && PIC_AR[pic.url] || 16 / 9;
}
function fit(view, ar) {
  const frame = view.querySelector(".frame"); if (!frame) return;
  view.style.setProperty("--ar", ar);                                            // in narrow windows the height of the view follows from this ...
  frame.style.width = frame.style.height = "0";                                  // ... and must not follow from the frame that is being measured for
  const W = view.clientWidth, H = Math.max(200, view.clientHeight);
  let w = W, h = W / ar; if (h > H) { h = H; w = H * ar; }
  frame.style.width = Math.floor(w) + "px"; frame.style.height = Math.floor(h) + "px";
}
const ro = new ResizeObserver(() => { const v = $(".view"); if (v && v._ar) fit(v, v._ar); });
/* What a job did. The history filters by its key, for edited videos that is "vedit:replace" and so on. */
const cmdKey = j => j.cmd === "vedit" && (j.args || {}).op ? "vedit:" + j.args.op : j.cmd || "";
const cmdName = k => k.startsWith("vedit:") ? "Video: " + (opName(k.slice(6)) || k.slice(6)) : CMD_LABEL[k] || k;
const cmdLabel = j => j.cmd === "inpaint" && j.args && j.args.denoise && j.args.denoise < 1 ? tt("Area refined") : cmdName(cmdKey(j));
function tags(j) {
  const a = j.args || {}, t = [];
  if (j.cmd === "lora-train") return [a.images && tt("{0} images", a.images), a.steps && tt("{0} steps", a.steps), a.rank && tt("Rank {0}", a.rank), a.mp && a.mp + " MP"].filter(Boolean);
  if (j.cmd === "caption") return [];
  if (j.cmd === "inpaint") { if (a.denoise && a.denoise < 1) t.push(tt("Refined, strength {0}", dec(a.denoise)));
    if (a.refs) t.push(a.refs + (a.refs === 1 ? tt(" extra image") : tt(" extra images"))); if (a.mp && a.mp != 1) t.push(tt("Render size {0} MP", a.mp)); if (a.steps) t.push(tt("{0} steps", a.steps)); return t; }
  if (j.cmd === "upscale") { if (a.scale) t.push(dec(a.scale) + "×"); else if (a.mp) t.push(a.mp + " MP"); else t.push(j.model === "zimage" ? "4 MP" : "2×");
    if (j.model === "zimage" && a.denoise) t.push(tt("Creativity {0}", dec(a.denoise))); if (a.color && a.color !== "lab") t.push(a.color === "none" ? tt("no color matching") : tt("Color matching {0}", a.color)); return t; }
  if (a.width && a.height) t.push(a.width + " × " + a.height); else { if (a.aspect && a.aspect !== "auto") t.push(a.aspect); if (a.mp) t.push(a.mp + " MP"); }
  if (j.cmd === "speech") { if (j.ext && j.ext.seconds) t.push(fmt(j.ext.seconds) + " min"); if (a.chars) t.push(tt("{0} characters", a.chars)); const n = typeof a.speakers === "number" ? a.speakers : j.ext && j.ext.speakers; if (n > 1) t.push(tt("{0} speakers", n));
    t.push(a.voice_names ? tt("Voice: {0}", a.voice_names) : a.voices ? a.voices + (a.voices > 1 ? tt(" voices from clips") : tt(" voice from clip")) : tt("Random voice")); if (a.language) t.push(a.language.toUpperCase()); if (a.speed > 1) t.push(tt("Speed {0}×", dec(a.speed))); return t; }
  if (j.cmd === "music") { if (j.ext && j.ext.seconds) t.push(fmt(j.ext.seconds) + " min"); else if (a.seconds) t.push(tt("up to {0} s", a.seconds)); t.push(a.vocals ? tt("with vocals") : "instrumental");
    if (a.cover) t.push("Cover"); else if (a.own_abc) t.push(tt("own score")); else if (a.plan && a.plan !== "full") t.push(a.plan === "off" ? tt("no score") : tt("melody only")); if (a.steps) t.push(tt("{0} steps", a.steps)); return t; }
  if (j.cmd === "extend") { if (a.seconds) t.push("plus " + a.seconds + " s"); if (j.ext && j.ext.seconds) t.push(tt("now {0} s long", dec(Math.round(j.ext.seconds * 10) / 10))); }
  else if (j.kind === "video" && a.seconds) t.push(a.seconds + " s");
  if (a.count > 1) t.push(tt("{0} images", a.count));
  for (const [k, one, many] of [["refs", tt("Reference image"), tt("Reference images")], ["ref", tt("Reference image"), tt("Reference images")], ["ref_videos", tt("Reference video"), tt("Reference videos")], ["ref_video", tt("Reference video"), tt("Reference videos")], ["keyframes", "Keyframe", "Keyframes"], ["keyframe", "Keyframe", "Keyframes"]]) { const n = Array.isArray(a[k]) ? a[k].length : a[k]; if (n) t.push(n + " " + (n > 1 ? many : one)); }
  if (a.ref_mode) t.push(({via: tt("Reference via {0}", a.via || "qwen"), init: tt("as source image"), describe: tt("Reference described"), control: tt("composition only")})[a.ref_mode] + (a.strength ? tt(", strength {0}", dec(a.strength)) : ""));
  if (a.control) t.push(tt("Control video{0}", a.control_type ? " (" + a.control_type + ")" : ""));
  if (a.lora) for (const n of [].concat(a.lora).join(",").split(",").map(x => x.trim().split(":")[0]).filter(Boolean)) {
    const l = ((st.lora || {}).loras || []).find(x => x.name === n); t.push("LoRA " + (l ? l.label : n)); }
  if (a.steps) t.push(tt("{0} steps", a.steps)); if (a.cfg) t.push("CFG " + a.cfg); if (a.turbo) t.push("Turbo");
  return t;
}
const SRC = {studio: tt("Web UI"), agent: tt("AI agent"), comfyui: "ComfyUI"}, srcOf = j => SRC[j.by || j.source] || j.source;
function metaBlock(j, extra) {
  const dur = j.finished && j.started ? fmt(j.finished - j.started) : null;
  return el("div", {class: "meta"}, el("div", {class: "who"},
    el("div", {class: "title"}, say(j.model_name), el("span", {class: "tag acc"}, cmdLabel(j)), el("span", {class: "tag src"}, srcOf(j))),
    el("div", {class: "ptxt", title: jobText(j)}, jobText(j) || (j.cmd === "upscale" ? tt("The image is being rendered larger and sharper.") : j.cmd === "inpaint" ? tt("Details in the marked area refined.") : "")),
    el("div", {class: "tags"}, tags(j).map(x => el("span", {class: "tag"}, x)), j.seed != null && el("span", {class: "tag", title: tt("Seed of this result")}, "Seed " + j.seed), dur && el("span", {class: "tag"}, tt("Render time {0}", dur)))),
    el("div", {class: "acts"}, extra));
}
/* ---- Job details: what a waiting or running job renders. References (start image, end image, reference files), the whole prompt
   and all settings. The server reads the references from the ComfyUI graph (j.inputs), so they also show for jobs that don't
   come from the web UI. As long as the job hasn't reached ComfyUI yet, they come from the form (j.params). */
const ARG_LABEL = {aspect: tt("Aspect ratio##short"), width: tt("Width"), height: tt("Height"), mp: tt("Resolution"), seconds: tt("Length"), frames: "Frames", fps: tt("Frame rate"), steps: tt("Steps"), cfg: "CFG", seed: "Seed", turbo: "Turbo", count: tt("Count"),
  denoise: tt("Strength"), strength: tt("Reference strength"), ref_mode: tt("Reference effect"), via: tt("Pre-stage"), lora: "LoRA", lora_strength: tt("LoRA strength"), enhance: tt("Enhance prompt"), no_enhance: tt("Don't enhance prompt"),
  control_type: tt("Control video type"), control_strength: tt("Control video strength"), control_end: tt("Control video applies until"), control_version: tt("Control model"), canny: tt("Edge thresholds"), ref_strength: tt("Strength of references"), ref_size: tt("Size of references"),
  ref_mp: tt("Render size of references"), ref_video_audio: tt("Audio of reference videos"), style_strength: tt("Style reference strength"), scale: tt("Scale factor"), color: tt("Color matching"), grow: tt("Grow mask"), blur: tt("Soft mask edge"),
  crop: tt("Render crop only"), tail: tt("Lead-in frames"), chunk_frames: tt("Segment length"), overlap: tt("Overlap"), quality: tt("Quality"), guidance: tt("Guidance"), temperature: tt("Temperature"), top_p: "Top-p", bpm: "Tempo", key: tt("Key"),
  meter: tt("Time signature"), language: tt("Language"), format: tt("File format"), title: tt("Title"), vocal: tt("Vocals"), instrumental: "Instrumental", plan: tt("Score"), style_influence: tt("Style influence"), weirdness: tt("Weirdness"), variety: tt("Variety"),
  exclude: tt("Excluded"), layout_strength: tt("Layout strictness"), start: tt("Start in layout"), speakers: tt("Speakers"), chars: tt("Characters"), voice_names: tt("Voices"), voices: tt("Voices from clips"), keep: tt("Tracks"), mix: tt("Mix"),
  aspect_to: tt("Target format"), position: tt("Place of the video"), factor: tt("Frame interpolation"), slowmo: tt("Slow motion"), deflicker: tt("Strength"), audio: tt("Audio"), select_text: tt("Selection"), select: tt("Selection"), detail: tt("Render size"), static: tt("Selection stays still"), rewrite: tt("Rewrite prompt"), behind: tt("What is behind it"), shape: tt("Selection shape"),
  azimuth: tt("Camera sideways"), elevation: tt("Camera height"), azimuth_end: tt("Sideways at end"), elevation_end: tt("Height at end"), move: tt("Camera move"), camera: tt("Camera motion"), backdrop: tt("Background"), volume: tt("Volume"), passes: tt("Passes"),
  images: tt("Images"), rank: tt("Rank"), trigger: tt("Trigger word"), kind: tt("Learns"), what: tt("Selection"), resolution: tt("Render resolution"), threshold: tt("Threshold"), keep_pauses: tt("Keep pauses"), lines_at_once: tt("Lines at once"), speed: tt("Speaking speed"), voice_guidance: tt("Voice separation"),
  voice_length: tt("Length of the voice sample"), max_objects: tt("Objects at most"), loop: tt("As a seamless loop"), distance: tt("Camera distance"), insert_fit: tt("Fit"), insert_rotate: tt("Rotate"), insert_timing: tt("If the video is shorter or longer"), insert_audio: tt("Audio of inserted video"),
  insert_brightness: tt("Insert brightness"), key_color: tt("Color of the area"), key_tolerance: tt("Tolerance"), gloss: tt("Keep reflections")};
const ARG_ORDER = ["aspect", "width", "height", "mp", "seconds", "frames", "fps", "steps", "cfg", "seed", "turbo", "count", "denoise", "scale", "lora", "lora_strength"];
const ARG_SKIP = new Set(["image", "first", "last", "ref", "refs", "ref_video", "ref_videos", "ref_audio", "ref_audios", "control", "keyframe", "keyframes", "mask", "layout", "video", "file", "dataset", "negative", "points", "text", "lyrics", "vocals", "cover", "own_abc", "look_pre", "mode", "op", "op_name", "engine", "init", "frame_t", "sound", "insert", "captioner", "backdrop_image", "backdrop_video", "backdrop_file"]);
const ARG_UNIT = {azimuth: "°", elevation: "°", azimuth_end: "°", elevation_end: "°", mp: " MP", seconds: " s", fps: tt(" fps"), grow: " px", blur: " px", scale: "×", speed: "×", bpm: " BPM"};
const inLabel = f => { const m = /^(.*?)( \d+)?$/.exec(f.label || ""); return say(m[1]) + (m[2] || ""); };       // "Reference image 2" from the server
function jobInputs(j) {
  if (j.inputs && j.inputs.length) return j.inputs;
  const out = [], p = j.params, kind = t => /\.(mp4|webm|mov|mkv)$/i.test(t) ? "video" : /\.(wav|mp3|flac|m4a|ogg|aac|opus)$/i.test(t) ? "audio" : "image";
  const add = (t, label) => { if (t && typeof t === "object") t = t.token || t.file; if (typeof t === "string" && t.includes(":")) out.push({label, token: t, url: "/files/" + t.replace(":", "/"), name: t.slice(t.indexOf(":") + 1).split("/").pop(), type: kind(t)}); };
  if (p && SCHEMA[p.mode]) for (const fd of SCHEMA[p.mode]) {
    const v = p[fd.key]; if (!v) continue;
    const lab = ({refs: tt("Reference image"), ref_videos: tt("Reference video"), ref_audios: tt("Reference audio")})[fd.key] || (typeof fd.label === "string" ? fd.label : fd.key);
    if (fd.type === "files") [].concat(v).forEach((t, i, a) => add(t, fd.key === "image" && (p.mode === "inpaint" || p.mode === "upscale") ? tt("Source image") : a.length > 1 ? lab + " " + (i + 1) : lab));
    else if (fd.type === "keyframes") v.forEach((r, i) => add(r && r.file, "Keyframe " + (i + 1)));
  }
  if (p && typeof p.mask === "string") add(p.mask, tt("Mask"));
  if (!out.length && j.before) out.push({...j.before, label: tt("Source image")});
  if (j.mask && !out.some(f => f.label === tt("Mask"))) out.push({...j.mask, label: tt("Mask")});
  return out;
}
/* The settings of a job as [name, value, is the name just the key, what finds other jobs with this value] */
function jobFacts(j) {
  // values with a name in the form are shown with that name
  const opts = k => { const f = (SCHEMA[(j.params || {}).mode] || []).find(x => x.key === k) || {}; return f.names || (Array.isArray(f.options) ? f.options : []); }, named = (k, v) => (opts(k).find(o => String(o[0]) === String(v) && typeof o[1] === "string" && o[1] !== String(v)) || [])[1];
  const a = j.args || {}, val = (k, v) => named(k, v) || (v === true ? tt("on") : Array.isArray(v) ? v.join(", ") : typeof v === "number" ? dec(v) + (ARG_UNIT[k] || "") : String(v).length > 90 ? String(v).slice(0, 88) + " …" : String(v) + (ARG_UNIT[k] && /^[\d.,]+$/.test(String(v)) ? ARG_UNIT[k] : ""));
  const rows = [[tt("Model"), say(j.model_name), false, {model: j.model_name}], [tt("Type"), cmdLabel(j), false, {cmd: cmdKey(j)}], [tt("Source"), srcOf(j), false, {by: j.by || j.source}]];
  if (j.created) { const d = new Date(j.created * 1000); rows.push([tt("Queued"), [dayOf(d), tt("{0}##time", timeOf(d)).replace(" ", "\u00a0")].filter(Boolean).join(", "), false, {q: "date:" + isoDay(d)}]); }
  // suprfox.py also reports default values of options this job doesn't use at all: show control video and reference values only if there are any
  const ins = jobInputs(j), ctl = !!a.control || ins.some(f => f.label === "Control video"), refs = ["ref", "refs", "ref_video", "ref_videos", "ref_audio", "ref_audios"].some(k => a[k] && (!Array.isArray(a[k]) || a[k].length)) || ins.some(f => /^Reference/.test(f.label)), only = ((st.meta || {}).vedit || {}).only || {};       // which options of vedit say something about one kind of edit only, or never
  const used = k => !(/^(control_|canny$)/.test(k) && !ctl) && !(/^(ref_|style_strength$)/.test(k) && !refs) && !(j.cmd === "vedit" && k in only && !only[k].split(" ").includes(a.op)) && !(k === "denoise" && j.model === "seedvr2");
  const keys = Object.keys(a).filter(used).filter(k => !ARG_SKIP.has(k) && a[k] !== null && a[k] !== "" && a[k] !== false && typeof a[k] !== "object" || Array.isArray(a[k]) && !ARG_SKIP.has(k) && a[k].length && a[k].every(x => typeof x !== "object"));
  keys.sort((x, y) => { const i = ARG_ORDER.indexOf(x), k = ARG_ORDER.indexOf(y); return (i < 0 ? 99 : i) - (k < 0 ? 99 : k) || (ARG_LABEL[x] || x).localeCompare(ARG_LABEL[y] || y, LANG); });
  for (const k of keys) { const shown = val(k, a[k]); rows.push([ARG_LABEL[k] || k, shown, !ARG_LABEL[k], {q: argQuery(k, a[k], shown)}]); }
  if (j.seed != null && a.seed === undefined) rows.push(["Seed", String(j.seed), false, {q: "seed:" + j.seed}]);
  if (j.finished && j.started) rows.push([tt("Render time"), fmt(j.finished - j.started) + " min"]);
  return rows;
}
function copyText(text) {
  const ok = () => toast(tt("Copied to the clipboard.")), old = () => {     // without https there is no navigator.clipboard (SUPRfox runs on the home network over http)
    const t = el("textarea", {style: "position:fixed;left:-999px;top:0;opacity:0"}); t.value = text; document.body.append(t); t.select();
    let done = false; try { done = document.execCommand("copy"); } catch (e) {}
    t.remove(); done ? ok() : toast(tt("Copying didn't work. You can also select the text and copy it yourself."), true);
  };
  if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(text).then(ok, old); else old();
}
/* View a reference large: an overlay over the page instead of a new tab. Arrows step through all references of the job, Escape closes. */
let mbox = null;
function mediaBoxClose() { if (mbox) { window.removeEventListener("keydown", mbox.key, true); mbox.root.remove(); mbox = null; } }
function mediaBox(list, i) {
  mediaBoxClose();
  const root = el("div", {class: "mbox", onpointerdown: e => { if (e.target === root || e.target.classList.contains("mb-stage")) mediaBoxClose(); }});
  const go = d => { mbox.i = (mbox.i + d + list.length) % list.length; draw(); };
  const draw = () => {
    const f = list[mbox.i], many = list.length > 1;
    const media = f.type === "video" ? el("video", {src: f.url, controls: true, autoplay: true, loop: true, playsinline: true}) : f.type === "audio" ? el("audio", {src: f.url, controls: true, autoplay: true}) : el("img", {src: f.url, alt: inLabel(f)});
    root.replaceChildren(
      el("div", {class: "mb-top"},
        el("div", {class: "mb-name"}, el("b", {}, inLabel(f) || tt("Reference")), el("small", {}, f.name + (many ? tt("  ·  {0} of {1}", mbox.i + 1, list.length) : ""))),
        el("a", {class: "act", href: f.url, download: f.name}, tt("Download")),
        el("button", {class: "act", onclick: mediaBoxClose}, tt("Close"))),
      el("div", {class: "mb-stage"},
        many ? el("button", {class: "mb-nav prev", title: tt("Back (left arrow)"), onclick: () => go(-1)}, "‹") : null,
        media,
        many ? el("button", {class: "mb-nav next", title: tt("Next (right arrow)"), onclick: () => go(1)}, "›") : null));
  };
  const key = e => {
    e.stopPropagation();       // no key press should reach the page underneath (studio shortcuts, job window); the video player's keys pass through
    const onMedia = e.target.closest && e.target.closest("video, audio");
    if (e.key === "Escape") { e.preventDefault(); mediaBoxClose(); }
    else if (!onMedia && list.length > 1 && (e.key === "ArrowLeft" || e.key === "ArrowRight")) { e.preventDefault(); go(e.key === "ArrowLeft" ? -1 : 1); }
  };
  mbox = {root, i, key}; window.addEventListener("keydown", key, true); document.body.append(root); draw();
}
function jobDetail(j) {
  const ins = jobInputs(j), a = j.args || {}, p = j.params || {}, sec = (title, cls, ...kids) => el("section", {class: "jd-sec " + cls}, el("h3", {}, title), ...kids);
  const txt = (title, text, cls) => { text = String(text || "").trim(); return text ? el("section", {class: "jd-sec jd-txt " + (cls || "")}, el("div", {class: "jd-head"}, el("h3", {}, title),
    el("button", {class: "jd-copy", title: tt("Copies the whole text to the clipboard"), onclick: () => copyText(text)}, tt("Copy"))), el("div", {class: "jd-text"}, text)) : null; };
  const thumb = f => f.type === "video" ? el("video", {src: f.url + "#t=0.1", muted: true, preload: "metadata", playsinline: true}) : f.type === "audio" ? el("span", {class: "jd-note"}, "♪")
    : el("img", {src: f.url, alt: inLabel(f), loading: "lazy", onerror: e => { e.target.replaceWith(el("span", {class: "jd-note", title: tt("The file is no longer on the GPU machine")}, "?")); }});
  const neg = a.negative || p.negative, own = j.prompt && !/^(Split stems: |Prepare voice “)/.test(j.prompt);
  return el("div", {class: "jobdetail"},
    ins.length ? sec(tt("References"), "jd-wide", el("div", {class: "jd-ins"}, ins.map((f, i) => el("a", {class: "jd-in", href: f.url, title: tt("{0}: view large", f.name), onclick: e => { if (e.metaKey || e.ctrlKey || e.shiftKey) return; e.preventDefault(); e.stopPropagation(); mediaBox(ins, i); }}, el("span", {class: "jd-thumb"}, thumb(f)), el("b", {}, inLabel(f)), el("small", {}, f.name))))) : null,
    el("div", {class: "jd-col"}, txt(j.cmd === "speech" ? "Text" : j.kind === "audio" && j.cmd === "music" ? tt("Style") : "Prompt", own ? j.prompt : ""), txt(tt("Lyrics"), p.lyrics || a.lyrics), j.prompt_used && j.prompt_used !== j.prompt ? txt(tt("Prompt as sent to the model"), j.prompt_used) : null, txt(tt("Negative prompt"), neg, "neg")),
    sec(tt("Settings"), "jd-set", el("dl", {class: "jd-facts"}, jobFacts(j).map(([k, v, raw, same]) => el("div", {}, el("dt", {class: raw ? "raw" : ""}, k), el("dd", {}, same ? el("button", {title: tt("Show everything in the history with this value"), onclick: () => findAll(same)}, v) : v))))));
}
function useAs(file, tab, key, multi) {
  st.tab = tab; st.editing = false; if (tab === "video") st.vmode = "video"; else st.imode = "image";
  const f = st.forms[tab];
  if (multi && (f[key] || []).some(x => x.token === file.token)) { save(); renderAll(); return toast(tt("That image is already there as a reference image.")); }
  if (key === "first" && !(f.first || []).length) startShape(f, [file]);
  f[key] = multi ? (f[key] || []).concat([file]) : [file];
  if (tab === "video" && multi) { if (f[key].length > 9) f[key] = f[key].slice(-9); refModel(f, key, f[key]); }
  save(); renderAll(); toast(multi ? tt("Added as reference image.") : tt("Added as start image."));
}
/* View a result large, in the same overlay as the references: a button in the corner, for images also a click on the image.
   Whatever is playing underneath pauses meanwhile, otherwise a video plays twice. */
const BIG_ICON = '<svg viewBox="0 0 16 16" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9.5 2.5h4v4M13.5 2.5 9 7M6.5 13.5h-4v-4M2.5 13.5 7 9"/></svg>';
/* View large: steps through all finished images and videos of the history, newest first as in the grid, not just through the files
   of this job. While something is being searched for, it stays with the hits. */
function bigList(j, f) {
  const only = HIST.narrow(), hits = only && HIST.jobs.some(x => x.id === j.id), seen = new Set(), list = [];
  const jobs = (hits ? HIST.jobs : [j, ...st.jobs, ...(only ? [] : HIST.jobs)]).filter(x => x.id === j.id || (x.status === "done" && x.kind !== "lora" && (x.files || []).length && !H.gone.has(x.id)));
  for (const x of jobs.sort((a, b) => (b.created || 0) - (a.created || 0))) {
    if (seen.has(x.id)) continue; seen.add(x.id);
    for (const y of x.files || []) if (y.type !== "audio" || y.url === f.url) list.push(Object.assign({}, y, {label: say(x.model_name) || tt("Result")}));
  }
  return {list, i: Math.max(0, list.findIndex(y => y.url === f.url))};
}
function bigOpen(host, j, f) {
  if (host) host.querySelectorAll("video, audio").forEach(m => m.pause());
  const b = bigList(j, f); mediaBox(b.list, b.i);
}
const bigBtn = (host, j, f) => el("button", {type: "button", class: "bigbtn", title: tt("View large. The arrows take you to the next and previous result."), html: BIG_ICON, onpointerdown: e => e.stopPropagation(), ondblclick: e => e.stopPropagation(), onclick: e => { e.stopPropagation(); bigOpen(host, j, f); }});
/* Image viewer: mouse wheel or two fingers zoom, dragging pans. With a source image there is also a before/after slider:
   the original left of the line, the result on the right. The line stays at its place on screen while zooming. */
function viewer(frame, zoomer, beforeUrl, onbig) {
  let s = 1, tx = 0, ty = 0, cut = 0.5, drag = null, pinch = 0, downAt = null, bigT = 0;
  const pts = new Map(), clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const old = beforeUrl ? el("img", {class: "before", src: beforeUrl, alt: tt("Before")}) : null;
  const line = old ? el("div", {class: "cutline"}, el("span", {}, tt("Before")), el("span", {}, tt("After")), el("i", {})) : null;
  const pct = el("button", {type: "button", class: "zpct", title: tt("Reset zoom (also by double-click)")}, "100 %");
  const step = k => { zoomAt(s * k, frame.clientWidth / 2, frame.clientHeight / 2); };
  const tools = el("div", {class: "zoomtools"}, el("button", {type: "button", title: tt("Zoom out##view"), onclick: () => step(1 / 1.5)}, "−"), pct, el("button", {type: "button", title: tt("Zoom in##view"), onclick: () => step(1.5)}, "+"));
  pct.onclick = () => { s = 1; tx = ty = 0; apply(); };
  zoomer.querySelectorAll("img").forEach(i => { i.draggable = false; });
  if (old) { old.draggable = false; old.onerror = () => { old.remove(); line.remove(); frame.classList.remove("compare"); }; zoomer.append(old); frame.append(line); frame.classList.add("compare"); }
  frame.append(tools); frame.classList.add("zoomable");
  function apply() {
    const W = frame.clientWidth, H = frame.clientHeight;
    tx = clamp(tx, W - W * s, 0); ty = clamp(ty, H - H * s, 0);
    zoomer.style.transform = "translate(" + tx + "px," + ty + "px) scale(" + s + ")";
    if (old && old.isConnected) { old.style.clipPath = "inset(0 " + Math.max(0, W - (cut * W - tx) / s) + "px 0 0)"; line.style.left = cut * 100 + "%"; }
    pct.textContent = Math.round(s * 100) + " %"; frame.classList.toggle("zoomed", s > 1.001); frame.classList.toggle("slim", W < 250);
  }
  function zoomAt(ns, x, y) { ns = clamp(ns, 1, 10); const k = ns / s; tx = x - (x - tx) * k; ty = y - (y - ty) * k; s = ns; apply(); }
  const pos = e => { const r = frame.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top, r.width]; };
  const near = (x, w) => old && old.isConnected && Math.abs(x - cut * w) < 22;
  frame.addEventListener("wheel", e => { e.preventDefault(); const [x, y] = pos(e); zoomAt(s * Math.exp(-e.deltaY * (e.ctrlKey ? 0.012 : 0.0022)), x, y); }, {passive: false});
  frame.addEventListener("dblclick", e => { if (e.target.closest(".zoomtools")) return; clearTimeout(bigT); const [x, y] = pos(e); zoomAt(s > 1.001 ? 1 : 3, x, y); });
  frame.addEventListener("pointerdown", e => {
    if (e.target.closest(".zoomtools") || e.button > 0) return;
    downAt = [e.clientX, e.clientY]; clearTimeout(bigT);
    frame.setPointerCapture(e.pointerId); const [x, y, w] = pos(e); pts.set(e.pointerId, [x, y]);
    if (pts.size === 2) { const [a, b] = [...pts.values()]; pinch = Math.hypot(a[0] - b[0], a[1] - b[1]); drag = null; return; }
    drag = near(x, w) || (old && old.isConnected && s <= 1.001) ? "cut" : "pan";
    if (drag === "cut") { cut = clamp(x / w, 0, 1); apply(); }
    frame.classList.toggle("panning", drag === "pan");
  });
  frame.addEventListener("pointermove", e => {
    const [x, y, w] = pos(e);
    if (!pts.has(e.pointerId)) { frame.classList.toggle("oncut", !!near(x, w)); return; }
    const prev = pts.get(e.pointerId); pts.set(e.pointerId, [x, y]);
    if (pts.size === 2) { const [a, b] = [...pts.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]); if (pinch) zoomAt(s * d / pinch, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2); pinch = d; return; }
    if (drag === "cut") { cut = clamp(x / w, 0, 1); apply(); } else if (drag === "pan") { tx += x - prev[0]; ty += y - prev[1]; apply(); }
  });
  const up = e => {
    // a single click on the unzoomed image opens it large; it waits briefly because a double-click zooms in. With the slider, the click belongs to it.
    if (onbig && downAt && e.type === "pointerup" && pts.size === 1 && s <= 1.001 && !(old && old.isConnected) && Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) < 4) bigT = setTimeout(onbig, 240);
    downAt = null;
    pts.delete(e.pointerId); if (pts.size < 2) pinch = 0; if (!pts.size) { drag = null; frame.classList.remove("panning"); } };
  frame.addEventListener("pointerup", up); frame.addEventListener("pointercancel", up);
  new ResizeObserver(apply).observe(frame); apply();
}
/* ---------------------------------------------------------------- image editor (mark an area and regenerate it)
   The marking is its own canvas over the image (green, semi-transparent). It is kept in ED as long as the same image is being
   edited, even if the stage shows a result in between. On start it is uploaded as a black and white image. */
const ED = {key: null, canvas: null, undo: [], has: false, tool: "brush", size: 70, busy: false, pending: null, space: false, base: null, grow: 0, growEl: null};
const INK = [200, 255, 61];
addEventListener("keydown", e => { if (e.code === "Space" && !/^(TEXTAREA|INPUT|BUTTON)$/.test(e.target.tagName)) { ED.space = true; if ((mode() === "inpaint" || mode() === "vedit") && st.editing) e.preventDefault(); } });
addEventListener("keyup", e => { if (e.code === "Space") ED.space = false; });
function edCheck() {
  const c = ED.canvas; if (!c) { ED.has = false; return; }
  const t = document.createElement("canvas"); t.width = 96; t.height = Math.max(1, Math.round(96 * c.height / c.width));
  const x = t.getContext("2d"); x.drawImage(c, 0, 0, t.width, t.height);
  const d = x.getImageData(0, 0, t.width, t.height).data; let has = false;
  for (let i = 3; i < d.length; i += 4) if (d[i] > 10) { has = true; break; }
  ED.has = has; renderGo();
}
function edSnap(keep) { const c = ED.canvas; ED.undo.push(c.getContext("2d").getImageData(0, 0, c.width, c.height)); if (ED.undo.length > 12) ED.undo.shift(); if (!keep) edGrowReset(); }
function edUndo() { const c = ED.canvas, d = ED.undo.pop(); if (c && d) { c.getContext("2d").putImageData(d, 0, 0); edGrowReset(); edCheck(); } }
/* Grow or shrink the selection: the slider always works from the state the marking had before the first drag (ED.base).
   Grow = draw the marking again all around with offsets, shrink = the same on the inverse and subtract.
   Any other change (painting, selection, undo) sets the slider to zero and makes the current state the new base. */
function edGrowReset() { ED.base = null; ED.grow = 0; if (ED.growEl) { ED.growEl.value = 0; ED.growEl.dispatchEvent(new Event("sync")); } }
function edGrow(px) {
  const c = ED.canvas; if (!c) return;
  const x = c.getContext("2d");
  if (!ED.base) { edSnap(true); ED.base = x.getImageData(0, 0, c.width, c.height); }
  ED.grow = px; x.globalCompositeOperation = "source-over"; x.putImageData(ED.base, 0, 0);
  const r = Math.abs(px);
  if (r >= 0.5) {
    const src = document.createElement("canvas"); src.width = c.width; src.height = c.height;
    const sx = src.getContext("2d"); sx.putImageData(ED.base, 0, 0);
    if (px < 0) { sx.globalCompositeOperation = "source-out"; sx.fillStyle = "#fff"; sx.fillRect(0, 0, c.width, c.height); }
    x.globalCompositeOperation = px > 0 ? "source-over" : "destination-out";
    for (const [k, n] of [[1, 28], [0.66, 16], [0.33, 8]]) for (let i = 0; i < n; i++) { const a = i / n * 2 * Math.PI; x.drawImage(src, Math.cos(a) * r * k, Math.sin(a) * r * k); }
    x.globalCompositeOperation = "source-over";
  }
  edCheck();
}
function edClear() { const c = ED.canvas; if (!c) return; edSnap(); c.getContext("2d").clearRect(0, 0, c.width, c.height); edCheck(); }
function edInvert() {
  const c = ED.canvas; if (!c) return; edSnap();
  const x = c.getContext("2d"), im = x.getImageData(0, 0, c.width, c.height), d = im.data;
  for (let i = 0; i < d.length; i += 4) { d[i] = INK[0]; d[i + 1] = INK[1]; d[i + 2] = INK[2]; d[i + 3] = 255 - d[i + 3]; }
  x.putImageData(im, 0, 0); edCheck();
}
function edAddMask(url) {
  /* Load a black and white mask from the server (white = selected) into the marking. Returns false if nothing is selected in it,
     and null if another image was opened while it was loading: then it belongs to nothing on the screen anymore. */
  const c = ED.canvas;
  return new Promise((ok, fail) => {
    const im = new Image();
    im.onload = () => {
      if (!c || ED.canvas !== c) return ok(null);
      const t = document.createElement("canvas"); t.width = c.width; t.height = c.height;
      const x = t.getContext("2d"); x.drawImage(im, 0, 0, c.width, c.height);
      const data = x.getImageData(0, 0, c.width, c.height), d = data.data; let n = 0;
      for (let i = 0; i < d.length; i += 4) { const a = d[i]; if (a > 127) n++; d[i] = INK[0]; d[i + 1] = INK[1]; d[i + 2] = INK[2]; d[i + 3] = a; }
      if (!n) return ok(false);
      x.putImageData(data, 0, 0); edSnap(); c.getContext("2d").globalCompositeOperation = "source-over"; c.getContext("2d").drawImage(t, 0, 0); edCheck(); ok(true);
    };
    im.onerror = () => fail(new Error(tt("Couldn't load the selection."))); im.src = url;
  });
}
function maskBlob() {
  const c = ED.canvas, t = document.createElement("canvas"); t.width = c.width; t.height = c.height;
  const x = t.getContext("2d"); x.drawImage(c, 0, 0);
  x.globalCompositeOperation = "source-in"; x.fillStyle = "#fff"; x.fillRect(0, 0, t.width, t.height);
  x.globalCompositeOperation = "destination-over"; x.fillStyle = "#000"; x.fillRect(0, 0, t.width, t.height);
  return new Promise(ok => t.toBlob(ok, "image/png"));
}
function renderEditor(box) {
  edUse("image");
  const c = ctx(), img = (c.v.image || [])[0], sel = (st.meta && st.meta.select) || {}, key = "ed:" + (img ? img.token : "-") + ":" + !!sel.sam + !!sel.bg;
  if (key === stageKey) return;
  stageKey = key; ro.disconnect();
  const view = el("div", {class: "view"});
  if (!img) {
    view.append(el("div", {class: "idle"}, el("h1", {html: tt("What should <em>change</em>?")}), el("p", {}, tt("Drag an image in on the left or click “Edit” on a finished image. Then mark the area here that should be created anew. The rest of the image stays unchanged."))));
    box.replaceChildren(view); ro.observe(view); return;
  }
  if (ED.key !== img.token) { ED.key = img.token; ED.canvas = null; ED.undo = []; ED.has = false; ED.base = null; ED.grow = 0; }
  let s = 1, tx = 0, ty = 0, drag = null, last = null;
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const pic = el("img", {src: img.url, alt: ""}); pic.draggable = false;
  const zoomer = el("div", {class: "zoomer"}, pic), cur = el("div", {class: "brushcur", hidden: true}), wait = el("div", {class: "edwait", hidden: true}, el("i", {}), tt("Computing selection"));
  const pct = el("button", {type: "button", class: "zpct", title: tt("Reset zoom")}, "100 %");
  const ztools = el("div", {class: "zoomtools"}, el("button", {type: "button", title: tt("Zoom out##view"), onclick: () => zoomAt(s / 1.5, frame.clientWidth / 2, frame.clientHeight / 2)}, "−"), pct, el("button", {type: "button", title: tt("Zoom in##view"), onclick: () => zoomAt(s * 1.5, frame.clientWidth / 2, frame.clientHeight / 2)}, "+"));
  const frame = el("div", {class: "frame media editor zoomable"}, zoomer, cur, wait, ztools);
  pct.onclick = () => { s = 1; tx = ty = 0; apply(); };
  function apply() {
    const W = frame.clientWidth, H = frame.clientHeight;
    tx = clamp(tx, W - W * s, 0); ty = clamp(ty, H - H * s, 0);
    zoomer.style.transform = "translate(" + tx + "px," + ty + "px) scale(" + s + ")"; pct.textContent = Math.round(s * 100) + " %";
  }
  function zoomAt(ns, x, y) { ns = clamp(ns, 1, 10); const k = ns / s; tx = x - (x - tx) * k; ty = y - (y - ty) * k; s = ns; apply(); }
  const fpos = e => { const r = frame.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const cpos = e => { const cv = ED.canvas, r = cv.getBoundingClientRect(); return [(e.clientX - r.left) / r.width * cv.width, (e.clientY - r.top) / r.height * cv.height, r.width / cv.width]; };
  const setTool = t => { ED.tool = t; frame.querySelectorAll(".edrail [data-tool]").forEach(b => b.classList.toggle("on", b.dataset.tool === t)); frame.dataset.tool = t; cur.hidden = true; sizeBox.hidden = t === "pick"; };
  async function auto(what, pt) {
    if (ED.busy || !ED.canvas) return;
    ED.busy = true; wait.hidden = false;
    try { const body = {image: img.token, what}; if (pt) body.points = [pt]; const r = await api("/api/select", body);
      if ((await edAddMask(r.url)) === false) toast(what === "object" ? tt("No object was detected at this spot.") : tt("No clear subject was detected."), true); }
    catch (e) { toast(e.message, true); }
    ED.busy = false; wait.hidden = true;
  }
  function stroke(a, b) {
    const x = ED.canvas.getContext("2d"); x.globalCompositeOperation = ED.tool === "erase" ? "destination-out" : "source-over";
    x.strokeStyle = x.fillStyle = "rgb(" + INK.join(",") + ")"; x.lineCap = x.lineJoin = "round"; x.lineWidth = ED.size;
    x.beginPath(); x.arc(b[0], b[1], ED.size / 2, 0, 7); x.fill();
    if (a) { x.beginPath(); x.moveTo(a[0], a[1]); x.lineTo(b[0], b[1]); x.stroke(); }
  }
  frame.addEventListener("wheel", e => { e.preventDefault(); const [x, y] = fpos(e); zoomAt(s * Math.exp(-e.deltaY * (e.ctrlKey ? 0.012 : 0.0022)), x, y); }, {passive: false});
  frame.addEventListener("contextmenu", e => e.preventDefault());
  frame.addEventListener("pointerdown", e => {
    if (e.target.closest(".zoomtools, .edrail") || !ED.canvas || ED.busy) return;
    frame.setPointerCapture(e.pointerId);
    if (e.button > 0 || ED.space) { drag = "pan"; last = fpos(e); frame.classList.add("panning"); return; }
    const p = cpos(e);
    if (ED.tool === "pick") { const k = pic.naturalWidth / ED.canvas.width; auto("object", [Math.round(p[0] * k), Math.round(p[1] * k)]); return; }
    drag = "paint"; frame.classList.add("painting"); edSnap(); last = p; stroke(null, p);
  });
  frame.addEventListener("pointermove", e => {
    if (!ED.canvas) return;
    if (drag === "pan") { const p = fpos(e); tx += p[0] - last[0]; ty += p[1] - last[1]; last = p; apply(); return; }
    const p = cpos(e);
    if (!drag && e.target.closest(".edrail, .zoomtools")) { cur.hidden = true; return; }
    if (ED.tool !== "pick" && e.pointerType !== "touch") { const [fx, fy] = fpos(e), d = ED.size * p[2]; cur.hidden = false; cur.style.width = cur.style.height = d + "px"; cur.style.left = fx - d / 2 + "px"; cur.style.top = fy - d / 2 + "px"; }
    if (drag === "paint") { stroke(last, p); last = p; }
  });
  const up = () => { if (drag === "paint") edCheck(); drag = null; frame.classList.remove("panning", "painting"); };
  frame.addEventListener("pointerup", up); frame.addEventListener("pointercancel", up); frame.addEventListener("pointerleave", () => { cur.hidden = true; });
  const sizeIn = el("input", {type: "range", min: 8, max: 400, step: 2, title: tt("Brush size"), oninput: e => { ED.size = Number(e.target.value); }}); sizeIn.value = ED.size; fillRange(sizeIn);
  const sizeBox = el("label", {class: "edsize"}, tt("Brush"), sizeIn); sizeBox.hidden = ED.tool === "pick";
  /* Slider in per mille of the longer image side, so it reaches equally far at any image size */
  const growVal = el("span", {class: "val"}, "±0"), growIn = el("input", {type: "range", min: -40, max: 40, step: 1, title: tt("To the right the marking grows all around, to the left it shrinks. Handy when the automatic selection doesn't quite catch the edge.")});
  const growPx = () => ED.canvas ? Number(growIn.value) / 1000 * Math.max(ED.canvas.width, ED.canvas.height) : 0;
  const growShow = () => { const v = Math.round(growPx() * (ED.canvas ? pic.naturalWidth / ED.canvas.width : 1)); growVal.textContent = v ? (v > 0 ? "+" : "−") + Math.abs(v) + " px" : "±0"; };
  growIn.value = ED.base && ED.canvas ? Math.round(ED.grow * 1000 / Math.max(ED.canvas.width, ED.canvas.height)) : 0; ED.growEl = growIn;
  fillRange(growIn);
  growIn.addEventListener("input", () => { if (!ED.canvas || !ED.has && !ED.base) { growIn.value = 0; return; } edGrow(growPx()); growShow(); });
  growIn.addEventListener("sync", growShow);
  /* The tools sit as a bar at the image edge, their settings in the box below (as in the video editor) */
  frame.append(edRail([
    {tool: "brush", icon: "brush", label: tt("Brush"), title: tt("Paint the area that should be created anew"), on: ED.tool === "brush", fn: () => setTool("brush")},
    {tool: "erase", icon: "erase", label: tt("Eraser"), title: tt("Remove marking again"), on: ED.tool === "erase", fn: () => setTool("erase")},
    sel.sam && {tool: "pick", icon: "pick", label: tt("Click object"), title: tt("Click a person or an object: the selection snaps exactly onto it. More clicks add more objects."), on: ED.tool === "pick", fn: () => setTool("pick")},
    "-",
    {icon: "undo", label: tt("Undo"), title: tt("Takes back the last step"), fn: edUndo},
    {icon: "invert", label: tt("Invert"), title: tt("Swaps marked and unmarked"), fn: edInvert},
    {icon: "trash", label: tt("Clear"), danger: true, title: tt("Removes the whole marking"), fn: edClear}]));
  const autoBtn = (what, icon, label, title) => el("button", {type: "button", class: "act", title, onclick: () => auto(what)}, ico(icon, 15), label);
  const panel = el("div", {class: "edpanel"},
    edRow(tt("By hand"), sizeBox, el("label", {class: "edsize grow"}, tt("Edge"), growIn, growVal)),
    sel.bg && edRow(tt("Automatic"), autoBtn("subject", "person", tt("Subject"), tt("Marks the main subject of the image by itself")), autoBtn("background", "scene", tt("Background"), tt("Marks everything except the main subject"))));
  const hint = el("div", {class: "edhint"}, tt("{0}, everything else stays the same. The mouse wheel zooms, hold the space bar or right mouse button to pan the image.", vals().how === "refine" ? tt("The green area gets refined") : tt("The green area gets regenerated")));
  view.append(frame); box.replaceChildren(view, panel, hint); frame.dataset.tool = ED.tool;
  const ready = () => {
    const w = pic.naturalWidth, h = pic.naturalHeight, k = Math.min(1, 2048 / Math.max(w, h));
    if (!ED.canvas) { ED.canvas = document.createElement("canvas"); ED.canvas.width = Math.round(w * k); ED.canvas.height = Math.round(h * k); }
    ED.canvas.className = "maskcv"; zoomer.append(ED.canvas);
    view._ar = w / h; fit(view, w / h); ro.observe(view); apply(); edCheck(); growShow();
    if (ED.pending && ED.pending.token === img.token) { const u = ED.pending.url; ED.pending = null; edAddMask(u).catch(() => {}); }
  };
  if (pic.complete && pic.naturalWidth) ready(); else { pic.addEventListener("load", ready); pic.addEventListener("error", () => toast(tt("Couldn't load the image."), true)); }
  new ResizeObserver(apply).observe(frame);
}
/* Running edit job: the image stays, the generating animation lies only on the marked area.
   For that the black and white mask is converted into a transparency mask for the animation layer. */
function livePatch(view, j) {
  const src = editSource(j), murl = j.mask ? j.mask.url : "/files/" + j.params.mask.replace(":", "/");
  const pic = el("img", {src: src.url, alt: ""}), cv = el("canvas", {class: "patch"});
  view.append(el("div", {class: "frame media live"}, pic, el("div", {class: "patchwrap"}, cv),
    el("div", {class: "hud"}, el("div", {class: "pct", id: "pct"}), el("div", {class: "phase", id: "phase"}), el("div", {class: "times", id: "times"})),
    el("div", {class: "bar"}, el("i", {id: "barfill", style: "width:0%"}))));
  view._ar = jobAr(j); R.p = 0; R.target = 0;
  const start = () => { const ar = pic.naturalWidth / pic.naturalHeight || 16 / 9; view._ar = ar; fit(view, ar); animStart(cv, ar, 120); };
  if (pic.complete && pic.naturalWidth) requestAnimationFrame(start); else { requestAnimationFrame(() => fit(view, view._ar)); pic.addEventListener("load", start); }
  const m = new Image();
  m.onload = () => {
    const k = Math.min(1, 1024 / Math.max(m.naturalWidth, m.naturalHeight)), t = document.createElement("canvas");
    t.width = Math.max(1, Math.round(m.naturalWidth * k)); t.height = Math.max(1, Math.round(m.naturalHeight * k));
    const x = t.getContext("2d"); x.drawImage(m, 0, 0, t.width, t.height);
    const im = x.getImageData(0, 0, t.width, t.height), d = im.data;
    for (let i = 0; i < d.length; i += 4) { d[i + 3] = d[i]; d[i] = d[i + 1] = d[i + 2] = 255; }
    x.putImageData(im, 0, 0);
    const css = "url(" + t.toDataURL() + ")";
    cv.style.webkitMaskImage = css; cv.style.maskImage = css; cv.classList.add("on");
  };
  m.onerror = () => { cv.classList.add("on", "whole"); };
  m.src = murl;
}
function toEdit(f) {
  st.tab = "image"; st.imode = "inpaint"; st.editing = true; st.forms.inpaint.image = [f];
  save(); renderAll(); toast(tt("Image opened in the editor. Mark the area that should be created anew."));
}
/* Source image of an edit job: from the settings (web UI) or from the stored before image (script jobs) */
function editSource(j) {
  const t = j.params && typeof j.params.image === "string" ? j.params.image : null;
  return t ? {token: t, url: "/files/" + t.replace(":", "/"), name: t.split("/").pop(), type: "image"} : j.before || null;
}
function redoEdit(j) {
  const f = editSource(j); if (!f) return;
  st.tab = "image"; st.imode = "inpaint"; st.editing = true; st.forms.inpaint.image = [f];
  if (j.params && j.params.mask && ED.key !== f.token) ED.pending = {token: f.token, url: "/files/" + j.params.mask.replace(":", "/")};
  if (j.prompt) st.forms.inpaint.prompt = j.prompt;
  save(); renderAll();
}
async function discardEdit(j) {
  if (!editSource(j)) return;
  redoEdit(j);
  try { await delJob(j); if (st.focus === j.id) st.focus = null; toast(tt("Result discarded and deleted, you're back at the previous image.")); }
  catch (e) { toast(e.message, true); }
}
/* ---- split stems: the audio of a song or video becomes speech, music and sound effects (its own job, the source stays) */
async function splitStems(f, j) {
  const video = f.type === "video";
  if (video && !confirm(tt("Split this video's audio into speech, music and sound effects?\n\nThis creates the three tracks, plus audio and video without music. The video itself stays unchanged."))) return;
  try {
    const title = (j && songTitle(j)) || f.name.replace(/\.[^.]+$/, "").replace(/_+$/, "");
    const r = await api("/api/jobs", Object.assign({mode: "stems", file: f.token, title}, video ? {mix: ["speech", "effects"]} : {}));
    st.focus = r.id; st.pick = 0; st.side = "queue"; save(); renderSideTabs(); renderStage(true); toast(tt("Splitting stems."));
  } catch (e) { toast(e.message, true); }
}
const STEMS_TIP = tt("Stem splitting: splits the audio into speech, music and sound effects (Bandit v2, local). The result is its own entry, this file stays as it is.");

/* ---- extend video: the last frame becomes the start image of a new segment, the server appends it. The previous take stays. */
function toExtend(f, j, prompt) {
  const ok = ["ltx", "ltx-uncensored", "h3"], cur = st.forms.video || {}, want = j && j.model === "h3-ref" ? "h3" : j && j.model;
  const list = (st.meta && st.meta.video) || [], inst = k => ok.includes(k) && list.some(m => m.key === k && m.installed);
  const p = (j && j.params) || {};
  st.tab = "video"; st.vmode = "video"; st.editing = false;
  st.forms.video = {model: [want, cur.model, "ltx", "h3"].find(inst) || "ltx", extend: [f], prompt: prompt || "", seconds: Number((j && j.args && j.args.seconds) || cur.seconds) || 5};
  for (const k of ["negative", "enhance", "turbo"]) if (p.extend && p[k] !== undefined) st.forms.video[k] = p[k];
  defaults(); save(); renderAll();
  if (!prompt) toast(tt("Extending the video. Describe what happens next."));
  const ta = document.querySelector("#form .f.prompt textarea"); if (ta) ta.focus();
}
const extSource = j => j.cmd === "extend" && j.parent ? j.before || (j.params && typeof j.params.extend === "string" ? {token: j.params.extend, url: "/files/" + j.params.extend.replace(":", "/"), name: j.params.extend.split("/").pop(), type: "video"} : null) : null;
/* back to the previous take; if it is further down the history than what's loaded, the server fetches it individually */
async function parentJob(j) {
  if (!j.parent) throw new Error(tt("The previous take no longer exists."));
  return jobOf(j.parent);
}
async function backToParent(j) {
  try { const p = await parentJob(j); st.focus = p.id; st.pick = 0; st.editing = false; renderStage(true); renderSide(); toast(tt("This is the previous take. The extension stays in the history.")); }
  catch (e) { toast(e.message, true); }
}
async function discardExtend(j) {
  try {
    const p = await parentJob(j), src = extSource(j);
    await delJob(j);
    st.focus = p.id; st.pick = 0;
    if (src) toExtend(src, j, j.prompt || ""); else { renderStage(true); renderSide(); }
    renderStage(true); renderSide();
    toast(tt("Extension discarded and deleted, you're back at the previous take."));
  } catch (e) { toast(e.message, true); }
}
function toUpscale(f, j) {
  st.tab = "image"; st.imode = "upscale"; const u = st.forms.upscale; u.image = [f];
  if (j.cmd !== "upscale" && j.prompt) u.prompt = j.prompt;
  save(); renderAll(); toast(tt("Image added for upscaling."));
}
/* Form values of a job. Jobs from the web UI bring them along (params). Jobs from outside (AI agent, command line) carry only the
   values of suprfox.py (args) and the references from the ComfyUI graph (inputs): the same thing is built from them here, so that such
   results can also be created again with "Load settings", for example with a different model. */
const OUTER_MODE = {t2v: "video", i2v: "video", flf2v: "video", image: "image", edit: "image"};     // like outer_params in server.py, for jobs from before that
function jobParams(j) {
  if (j.params) return j.params;
  const md = OUTER_MODE[j.cmd]; if (!md || !SCHEMA[md] || j.status !== "done") return null;
  const a = j.args || {}, p = {mode: md, prompt: j.prompt || ""};
  p.model = ((st.meta || {})[LIST[md]] || []).some(m => m.key === j.model) ? j.model : (st.forms[md] || {}).model;      // unknown model: the one selected in the form stays
  for (const fd of SCHEMA[md]) if (!["files", "keyframes", "voices", "loras", "prompt", "model"].includes(fd.type) && a[fd.key] !== undefined) p[fd.key] = a[fd.key];
  if (typeof a.canny === "string" && a.canny.includes(",")) [p.canny_low, p.canny_high] = a.canny.split(",").map(Number);
  const one = {"Start image": "first", "End image": "last", "Control video": "control"}, many = [[/^Reference image/, "refs"], [/^Reference video/, "ref_videos"], [/^Reference audio/, "ref_audios"]];
  const has = k => SCHEMA[md].some(fd => fd.key === k && fd.type === "files");
  for (const f of j.inputs || []) {
    if (!f.token) continue;
    if (md === "image") { if (f.type === "image" && f.label !== "Mask") (p.refs = p.refs || []).push(f.token); continue; }
    const k = one[f.label], m = many.find(x => x[0].test(f.label || ""));
    if (k && has(k)) p[k] = f.token; else if (m && has(m[1])) (p[m[1]] = p[m[1]] || []).push(f.token);
  }
  return p;
}
function loadParams(j) {
  const p = jobParams(j); if (!p) return;
  const md = p.mode; if (md === "image" || md === "upscale" || md === "inpaint") { st.tab = "image"; st.imode = md; if (md === "inpaint") { st.editing = true; if (p.mask && ED.key !== p.image) ED.pending = {token: p.image, url: "/files/" + p.mask.replace(":", "/")}; } } else if (md === "music") st.tab = "music"; else if (md === "speech") st.tab = "speech"; else { st.tab = "video"; st.vmode = md; }
  const f = st.forms[md], toFile = t => ({token: t, url: "/files/" + t.replace(":", "/"), name: t.split("/").pop(), type: /\.(mp4|webm|mov|mkv)$/i.test(t) ? "video" : /\.(wav|mp3|flac|m4a|ogg|aac)$/i.test(t) ? "audio" : "image"});
  for (const fd of SCHEMA[md]) {
    const v = p[fd.key];
    if (fd.type === "files") f[fd.key] = v ? [].concat(v).map(toFile) : [];
    else if (fd.type === "keyframes") f[fd.key] = (v || []).map(r => ({pos: r.pos, file: toFile(r.file)}));
    else if (fd.type === "voices") f[fd.key] = Array.isArray(v) && v.length ? v.map(x => x && typeof x === "object" ? (x.voice ? String(x.voice) : x.file ? x : "") : String(x || "")) : [""];
    else if (fd.key === "custom") f.custom = !!(p.width && p.height);       // for video too: start and end image with fixed pixel dimensions
    else if (fd.key === "how") f.how = p.denoise && p.denoise < 1 ? "refine" : "new";
    else if (fd.key === "aspect" && !v && md === "video" && p.first && !p.width) f.aspect = "auto";          // from outside without a shape: the start image decided
    else if (fd.type === "toggle") f[fd.key] = v === undefined ? !!fd.def : !!v;       // not sent means it did not apply to that job
    else if (fd.type === "model") { const list = st.meta && st.meta[LIST[md]]; if (v && (!list || list.some(m => m.key === v))) f.model = v; }      // a model that doesn't exist here: the selected one stays
    else f[fd.key] = v !== undefined ? v : (fd.def !== undefined ? fd.def : "");
  }
  if (j.seed != null && p.seed === undefined) f.seed = "";
  if (md === "vedit") veLoaded(p);
  st.expert = true; save(); renderAll(); toast(tt("Settings applied."));
}
let stageKey = "";
function renderStage(force) {
  if (st.tab === "studio") return;
  const box = $("#stage"), t = st.tick;
  if (st.tab === "lora") return loraStage();
  if (lStageKey) { lStageKey = ""; stageKey = ""; }
  if (mode() === "inpaint" && st.editing) return renderEditor(box);
  if (mode() === "vedit" && st.editing && !FORM) return veRender(box, force);
  let j = st.byId[st.focus];
  if (!j && st.jobs.length && st.focus === null) { j = st.jobs.find(x => x.kind !== "lora"); if (j) st.focus = j.id; }
  const active = j && ["starting", "queued", "running"].includes(j.status);
  const key = j ? j.id + ":" + j.status + ":" + st.pick + ":" + (j.files || []).length + ":" + (j.inputs || []).length : "idle";
  if (key !== stageKey || force) {
    stageKey = key; ro.disconnect();
    const view = el("div", {class: "view"}), kids = [view];
    if (!j) {
      view.append(el("div", {class: "idle"}, el("h1", {html: tt("What should we <em>create</em>?")}), el("p", {}, tt("Write the prompt on the left, pick a model and start. Everything runs locally on your GPU, nothing leaves your network."))));
    } else if (active && j.cmd === "inpaint" && editSource(j) && (j.mask || j.params && j.params.mask)) {
      livePatch(view, j); view.classList.add("keep");
      kids.push(metaBlock(j, el("button", {class: "act danger", onclick: () => cancel(j)}, tt("Cancel"))), jobDetail(j));
    } else if (active) {
      const ar = jobAr(j), cv = el("canvas");
      // small progress display on the left, status and header next to it, details below: the space belongs to what is being rendered
      view.classList.add("mini"); view.style.setProperty("--ar", String(Math.round(ar * 1000) / 1000));
      view.append(el("div", {class: "frame"}, cv, el("div", {class: "hud"}, el("div", {class: "pct", id: "pct"})), el("div", {class: "bar"}, el("i", {id: "barfill", style: "width:0%"}))));
      view._ar = ar; R.p = 0; R.target = 0; requestAnimationFrame(() => { fit(view, ar); animStart(cv, ar, 36); });
      kids.length = 0;
      kids.push(el("div", {class: "livehead"}, view, el("div", {class: "meta liveinfo"}, el("div", {class: "who"},
        el("div", {class: "title"}, say(j.model_name), el("span", {class: "tag acc"}, cmdLabel(j)), el("span", {class: "tag src"}, srcOf(j))),
        el("div", {class: "livestat"}, el("div", {class: "phase", id: "phase"}), el("div", {class: "times", id: "times"})),
        el("div", {class: "tags"}, tags(j).map(x => el("span", {class: "tag"}, x)))),
        el("div", {class: "acts"}, el("button", {class: "act danger", onclick: () => cancel(j)}, tt("Cancel"))))), jobDetail(j));
    } else if (j.status === "done" && j.files.length && j.files[0].type === "audio") {
      const f = j.cmd === "stems" && j.files[st.pick] && j.files[st.pick].type === "audio" ? j.files[st.pick] : j.files[0];
      const player = audioPlayer(f, j); view.append(player); view._ar = 2.4; requestAnimationFrame(() => fit(view, 2.4));
      if (j.cmd === "stems") {        // split tracks: listen to and download each file separately
        const lab = x => (x.type === "video" ? "Video " : "") + stemName(j, x);
        kids.push(metaBlock(j, [
          ...j.files.map((x, i) => x.type === "audio"
            ? el("button", {class: "act" + (x === f ? " pri" : ""), title: tt("Listen to this track"), onclick: () => { st.pick = i; renderStage(true); }}, lab(x))
            : el("a", {class: "act", href: x.url, target: "_blank", title: tt("Open the video with this audio mix in a new tab")}, lab(x))),
          el("a", {class: "act", href: f.url, download: f.name, title: tt("Downloads the selected track")}, tt("Download track")),
          el("button", {class: "act danger", title: tt("Removes the entry from the history and deletes the files from the GPU machine. This can't be undone."), onclick: () => hide(j)}, tt("Delete"))]));
      } else if (j.cmd === "speech") kids.push(metaBlock(j, [
        el("a", {class: "act pri", href: f.url, download: songFile(j, f)}, tt("Download")),
        jobParams(j) && el("button", {class: "act", title: tt("Loads text, voices and all settings of this job into the form"), onclick: () => loadParams(j)}, tt("Load settings")),
        j.seed != null && el("button", {class: "act", title: tt("Puts the seed into the form: the same text with the same voices then gives the same recording"), onclick: () => { st.tab = "speech"; st.expert = true; st.forms.speech.seed = j.seed; save(); renderAll(); toast(tt("Seed {0} entered.", j.seed)); }}, tt("Use seed")),
        ((j.args && typeof j.args.speakers === "number" ? j.args.speakers : j.ext && j.ext.speakers) || 1) < 2 && el("button", {class: "act", title: tt("Turns this recording into a voice for “My voices”. That way you keep a random voice you like: it then sounds the same in every new recording."),
          onclick: () => { const n = (window.prompt(tt("What should the voice be called?"), "") || "").trim(); if (n) voiceAdd({token: f.token, name: n}); }}, tt("Save as voice")),
        el("button", {class: "act danger", title: tt("Removes the entry from the history and deletes the file from the GPU machine. This can't be undone."), onclick: () => hide(j)}, tt("Delete"))]), speechSpeed(f, j, player.au));
      else kids.push(metaBlock(j, [
        el("a", {class: "act pri", href: f.url, download: songFile(j, f)}, tt("Download")),
        el("button", {class: "act", title: tt("Sets this song as a reference: the next song takes over its melody, you choose new style and lyrics."), onclick: () => { st.tab = "music"; st.forms.music.cover = [f]; st.forms.music.abc = ""; save(); renderAll(); toast(tt("Added as melody reference.")); }}, tt("Use as cover reference")),
        el("button", {class: "act", title: STEMS_TIP, onclick: () => splitStems(f, j)}, tt("Split stems")),
        j.abc && el("button", {class: "act", title: tt("Copies this song's score into the form (advanced settings). There you can change it and have the song performed again."), onclick: () => { st.tab = "music"; st.expert = true; st.forms.music.abc = j.abc; st.forms.music.cover = []; save(); renderAll(); toast(tt("Score copied, you'll find it under “Own score”.")); }}, tt("Use score")),
        j.abc && el("a", {class: "act", href: "/api/jobs/" + j.id + "/midi", download: songFile(j, f).replace(/\.[^.]+$/, "") + ".mid", title: tt("Downloads this song's score as a MIDI file: vocal melody, instrumental melody and chords on three tracks, with tempo, time signature and key. This is the plan YuE2 performed the song from, not a transcription of the finished sound: drums, bass and the exact arrangement are not in it.")}, "MIDI"),
        jobParams(j) && el("button", {class: "act", title: tt("Loads style, lyrics and all settings of this job into the form"), onclick: () => loadParams(j)}, tt("Load settings")),
        j.seed != null && el("button", {class: "act", title: tt("Puts the seed into the form"), onclick: () => { st.tab = "music"; st.expert = true; st.forms.music.seed = j.seed; save(); renderAll(); toast(tt("Seed {0} entered.", j.seed)); }}, tt("Use seed")),
        el("button", {class: "act danger", title: tt("Removes the entry from the history and deletes the file from the GPU machine. This can't be undone."), onclick: () => hide(j)}, tt("Delete"))]));
    } else if (j.status === "done" && j.files.length) {
      const f = j.files[Math.min(st.pick, j.files.length - 1)];
      const media = f.type === "video" ? el("video", {src: f.url, controls: true, autoplay: true, loop: true, playsinline: true}) : el("img", {src: f.url, alt: j.prompt});
      const isImg = f.type === "image", zoomer = isImg ? el("div", {class: "zoomer"}, media) : media;
      const frame = el("div", {class: "frame media"}, zoomer); view.append(frame);
      const big = () => bigOpen(frame, j, f);
      if (isImg) viewer(frame, zoomer, j.cmd !== "upscale" && j.cmd !== "inpaint" ? null : j.before ? j.before.url : j.params && typeof j.params.image === "string" ? "/files/" + j.params.image.replace(":", "/") : null, big);
      frame.append(bigBtn(frame, j, f));
      const setAr = ar => { view._ar = ar; fit(view, ar); };
      setAr(jobAr(j));
      media.addEventListener(f.type === "video" ? "loadedmetadata" : "load", () => setAr(f.type === "video" ? media.videoWidth / media.videoHeight : media.naturalWidth / media.naturalHeight));
      if (j.files.length > 1) kids.push(el("div", {class: "strip"}, j.files.map((x, i) => el("button", {class: i === st.pick ? "on" : "", title: tt("Click: show this result. Drag: into a field on the left."), ...dragFile(x), onclick: () => { st.pick = i; renderStage(); }}, x.type === "video" ? el("video", {src: x.url + "#t=0.1", muted: true, preload: "metadata"}) : el("img", {src: x.url, draggable: "false"})))));
      kids.push(metaBlock(j, [
        el("a", {class: "act pri", href: f.url, download: f.name}, tt("Download")),
        f.type === "image" && el("button", {class: "act", title: tt("Opens the image in the editor: mark an area and regenerate only that"), onclick: () => toEdit(f)}, j.cmd === "inpaint" ? tt("Keep editing") : tt("Edit")),
        j.cmd === "inpaint" && j.params && j.params.mask && el("button", {class: "act", title: tt("Back to the source image with the same marking, e.g. for another try with a different prompt. The result stays in the history."), onclick: () => redoEdit(j)}, tt("Again with this marking")),
        j.cmd === "inpaint" && editSource(j) && el("button", {class: "act danger", title: tt("Deletes this result and its file and reopens the previous image in the editor, with marking and prompt."), onclick: () => discardEdit(j)}, tt("Discard, back to previous")),
        f.type === "video" && el("button", {class: "act", title: tt("Opens the video in the editor: replace or remove things, swap the background, change by instruction, style, character, camera angle, cut out, sound effects, lip sync or frame. This video is kept."), onclick: () => toVedit(f)}, j.cmd === "vedit" ? tt("Keep editing") : tt("Edit")),
        f.type === "video" && j.cmd === "vedit" && j.before && j.before.type === "video" && el("button", {class: "act", title: tt("Switches the player between the previous video and the result, at the same position"), onclick: e => veCompare(media, j, f, e.currentTarget)}, tt("View previous")),
        f.type === "video" && j.cmd !== "vedit" && el("button", {class: "act", title: tt("Makes the video larger and sharper (SeedVR2). This takes a while for long videos."), onclick: () => toVedit(f, "upscale")}, tt("Upscale")),
        f.type === "video" && f.audio !== false && el("button", {class: "act", title: STEMS_TIP, onclick: () => splitStems(f, j)}, tt("Split stems")),
        f.type === "video" && el("button", {class: "act", title: tt("Appends a new segment to this video: it starts with the last frame, you only describe what happens next. This video is kept."), onclick: () => toExtend(f, j)}, j.cmd === "extend" ? tt("Extend further") : tt("Extend")),
        extSource(j) && el("button", {class: "act", title: tt("Shows the video as it was before this extension again. The extension stays in the history."), onclick: () => backToParent(j)}, tt("Back to previous take")),
        extSource(j) && el("button", {class: "act danger", title: tt("Deletes this extension and its file and shows the previous take again. The prompt stays in the form for another try."), onclick: () => discardExtend(j)}, tt("Discard, back to previous take")),
        f.type === "image" && el("button", {class: "act", title: tt("Makes the image larger and sharper (SeedVR2 or Z-Image-Turbo)"), onclick: () => toUpscale(f, j)}, tt("Upscale")),
        f.type === "image" && el("button", {class: "act", title: tt("Puts the image into the Image tab as a reference image"), onclick: () => useAs(f, "image", "refs", true)}, tt("Use as reference image")),
        f.type === "image" && el("button", {class: "act", title: tt("Turns the image into a faceless mannequin in the same pose. As a reference image it only dictates the pose, without the person's face and body."), onclick: () => toPose(f)}, tt("Pose reference")),
        f.type === "image" && el("button", {class: "act", title: tt("Puts the image into the Video tab as the start image"), onclick: () => useAs(f, "video", "first", false)}, tt("Use as video start image")),
        f.type === "image" && (st.meta && st.meta.video || []).some(m => m.ref && m.installed) && el("button", {class: "act", title: tt("Puts the image into the Video tab as a reference image: person, location, object or look for the video, without a fixed point in time"), onclick: () => useAs(f, "video", "refs", true)}, tt("Use as video reference")),
        jobParams(j) && el("button", {class: "act", title: tt("Loads the prompt and all settings of this job into the form"), onclick: () => loadParams(j)}, tt("Load settings")),
        j.seed != null && el("button", {class: "act", title: tt("Puts the seed into the form so the next result is composed the same way"), onclick: () => { st.expert = true; vals().seed = j.seed; save(); renderAll(); toast(tt("Seed {0} entered.", j.seed)); }}, tt("Use seed")),
        el("button", {class: "act danger", title: tt("Removes the entry from the history and deletes the file from the GPU machine. This can't be undone."), onclick: () => hide(j)}, tt("Delete"))]));
    } else if (j.status === "done" && j.kind === "lora") {
      view.append(el("div", {class: "idle"}, el("h1", {html: j.cmd === "caption" ? tt("Images <em>captioned</em>") : tt("LoRA <em>done</em>")}), el("p", {}, j.cmd === "caption" ? tt("The captions are in the LoRA tab next to the training images.") : tt("The LoRA is ready. In the Image tab it appears under “LoRA” as soon as a model of the matching family is selected."))));
      kids.push(metaBlock(j, [el("button", {class: "act danger", onclick: () => hide(j)}, tt("Remove from history"))]));
    } else {
      view.append(el("div", {class: "fail"}, el("h2", {}, j.status === "canceled" ? tt("Canceled") : tt("That didn't work")), el("p", {}, j.status === "canceled" ? tt("The job was stopped, the GPU is free again.") : say(j.error) || tt("Unknown error.")), j.status !== "canceled" && j.log && j.log.length ? el("pre", {}, j.log.join("\n")) : null));
      view.classList.add("short");
      kids.push(metaBlock(j, [jobParams(j) && el("button", {class: "act", onclick: () => loadParams(j)}, tt("Load settings")), el("button", {class: "act danger", onclick: () => hide(j)}, tt("Remove from history"))]), jobDetail(j));
    }
    // finished results (history) also show below what they were made from: references, full prompt, settings
    if (j && j.status === "done" && j.files.length && j.kind !== "lora") { kids.push(jobDetail(j)); if (j.files[0].type !== "audio") view.classList.add("res"); }
    box.replaceChildren(...kids); ro.observe(view);
  }
  if (active) {
    const cur = t && t.current && t.current.job === j.id ? t.current : null, q = t ? t.queue.find(x => x.job === j.id) : null;
    const pct = $("#pct"), phase = $("#phase"), times = $("#times"), bar = $("#barfill"); if (!pct) return;
    if (cur) {
      R.target = cur.pct / 100; pct.className = "pct"; pct.replaceChildren(String(Math.floor(cur.pct)), el("i", {}, "%"));
      phase.textContent = say(cur.phase) + (cur.step ? tt("  ·  step {0} of {1}", cur.step[0], cur.step[1]) : "");
      times.textContent = tt("running {0}{1}", fmt(cur.elapsed), cur.eta != null ? tt("  ·  about {0} left", fmt(cur.eta)) : "");
      bar.style.width = cur.pct + "%";
    } else {
      R.target = 0; const pos = t ? t.queue.findIndex(x => x.job === j.id) : -1;
      pct.className = "pct small"; pct.textContent = j.status === "starting" ? tt("Preparing") : pos > 0 ? tt("Position {0}", pos + 1) : tt("Up next");
      phase.textContent = j.status === "starting" ? tt("Uploading and checking references") : pos > 0 ? tt("In the queue") : tt("Waiting for the GPU");
      times.textContent = q && q.wait > 3 ? tt("starts in {0}", rough(q.wait)) : ""; bar.style.width = "0%";
    }
  }
}
async function cancel(j) {
  if ((j.by || j.source) !== "studio" && !confirm(tt("This job didn't come from the web UI ({0}). Really cancel it?", srcOf(j)))) return;
  try { await api("/api/jobs/" + j.id + "/cancel", {}); } catch (e) { toast(e.message, true); }
}
async function hide(j) {
  // entries with a result also lose their files on the GPU machine, so ask first
  const n = (j.files || []).length;
  if (n && !confirm(tt("Permanently delete {0}? {1} from the history and the GPU machine.", n > 1 ? tt("these {0} files", n) : j.kind === "video" ? tt("this video") : j.kind === "audio" ? tt("this song") : tt("this image"), n > 1 ? tt("They will be removed") : tt("It will be removed")))) return;
  try { const r = await delJob(j); if (r.files) toast(tt("Deleted: {0} and entry.", j.kind === "video" ? "Video" : j.kind === "audio" ? tt("Song") : n > 1 ? tt("{0} images", n) : tt("Image"))); if (st.focus === j.id) st.focus = null; renderStage(); renderSide(); } catch (e) { toast(e.message, true); } }
/* The live list (st.jobs) carries only the newest jobs, HIST searches all of them. H knows what is in neither list or no longer there. */
const HIST = finder({changed: () => { if (st.tab !== "studio") renderSide(); else if (G.bin === "history") gsBin(); }});
const H = {gone: new Set(), extra: {}};
function setJobs(list) {
  const ids = new Set(list.map(j => j.id)), open = st.byId[st.focus];
  if (open && !ids.has(open.id) && !H.gone.has(open.id)) H.extra[open.id] = open;       // the job on screen drops off the bottom of the live list
  st.jobs = list; st.byId = Object.fromEntries([...Object.values(H.extra), ...list].map(j => [j.id, j])); HIST.check();
}
/* A deleted job disappears at once. If that did not work, it is back. */
async function delJob(j) {
  H.gone.add(j.id); delete H.extra[j.id]; HIST.drop(j.id);
  try { return await api("/api/jobs/" + j.id + "/delete", {}); } catch (e) { H.gone.delete(j.id); HIST.load("again"); throw e; }
}
/* A job that may be further down the history than the live list goes */
async function jobOf(id) { return st.byId[id] || (H.extra[id] = st.byId[id] = await api("/api/jobs/" + id)); }

/* ---------------------------------------------------------------- sidebar */
function openJob(j) {
  if (j.lora && j.lora.project && st.lora.projects.some(p => p.id === j.lora.project)) { st.tab = "lora"; st.lora.cur = j.lora.project; save(); renderAll(); loraRefresh(); return; }
  if (!st.byId[j.id]) H.extra[j.id] = st.byId[j.id] = j;
  st.focus = j.id; st.pick = 0; st.editing = false;
  if (st.tab === "lora") { st.tab = j.kind === "video" ? "video" : j.kind === "audio" ? "music" : "image"; save(); renderAll(); return; }
  renderStage(); renderSide();
}
function renderSideTabs() {
  const n = st.tick ? st.tick.queue.length : 0;
  $("#sidetabs").replaceChildren(...[["queue", tt("Queue")], ["history", tt("History")], ["log", "Log"]].map(([k, l]) => el("button", {class: st.side === k ? "on" : "", onclick: () => { st.side = k; save(); sideKey = ""; renderSideTabs(); renderSide(); }}, l, k === "queue" && n ? el("span", {}, n) : null)));
}
let sideKey = "";
function renderSide() {
  if (st.tab === "studio") return;
  const body = $("#sidebody"), t = st.tick;
  if (st.side === "queue") {
    const q = t ? t.queue : [], recent = st.jobs.filter(j => !["starting", "queued", "running"].includes(j.status)).slice(0, 6);
    const key = "q:" + q.map(x => x.job + x.running + !!st.byId[x.job]).join() + "|" + recent.map(j => j.id + j.status).join() + "|" + st.focus;
    if (key !== sideKey) {
      sideKey = key;
      const kids = [];
      if (!q.length) kids.push(el("div", {class: "empty"}, tt("Nothing is rendering right now."), el("br"), tt("New jobs start right away.")));
      q.forEach((x, i) => { const j = st.byId[x.job]; if (!j) return;
        kids.push(el("div", {class: "qcard" + (st.focus === j.id ? " focus" : ""), "data-job": j.id, onclick: () => openJob(j)},
          el("div", {class: "h"}, el("i", {class: "dot " + (x.running ? "busy" : "")}), qName(j), el("span", {class: "st"})),
          el("div", {class: "p"}, jobText(j)),
          el("div", {class: "tags"}, el("span", {class: "tag acc"}, cmdLabel(j)), el("span", {class: "tag src"}, srcOf(j)), tags(j).slice(0, 4).map(s => el("span", {class: "tag"}, s))),
          el("div", {class: "pb"}, el("i", {style: "width:0%"})),
          el("div", {class: "ft"}, el("span", {class: "info"}), el("button", {onclick: e => { e.stopPropagation(); cancel(j); }}, tt("Cancel"))))); });
      if (recent.length) kids.push(el("div", {class: "sub"}, tt("Recently finished")), ...recent.map(j => el("div", {class: "qcard" + (st.focus === j.id ? " focus" : ""), onclick: () => openJob(j)},
        el("div", {class: "h"}, el("i", {class: "dot " + (j.status === "done" ? "ok" : "bad")}), qName(j), el("span", {class: "st"}, j.status === "done" ? (j.finished && j.started ? fmt(j.finished - j.started) : tt("done")) : j.status === "canceled" ? tt("canceled") : tt("Error"))),
        el("div", {class: "p"}, jobText(j)))));
      body.replaceChildren(...kids);
    }
    q.forEach((x, i) => { const card = body.querySelector('[data-job="' + x.job + '"]'); if (!card) return;
      const cur = t.current && t.current.job === x.job ? t.current : null;
      card.querySelector(".st").textContent = cur ? Math.floor(cur.pct) + " %" : x.running ? tt("starting") : tt("Position {0}", i + 1);
      card.querySelector(".pb i").style.width = (cur ? cur.pct : 0) + "%";
      card.querySelector(".info").textContent = cur ? say(cur.phase) + (cur.eta != null ? tt(", {0} left", fmt(cur.eta)) : "") : x.running ? tt("preparing") : tt("starts in {0}, takes {1}", rough(x.wait), rough(x.est)); });
  } else if (st.side === "history") {
    if (!body.contains(HIST.head)) { body.replaceChildren(HIST.head, el("div", {class: "hits"})); body.scrollTop = 0; sideKey = ""; HIST.show(body); }
    if (sideKey !== "h" + HIST.rev) {
      const keep = body.scrollTop, lines = HIST.lines(), words = HIST.words(); sideKey = "h" + HIST.rev;
      gSet(body.lastElementChild, HIST.empty(), el("div", {class: lines ? "hitlist" : "grid"}, HIST.nodes(j => lines ? hitRow(j, j.files[0], {words, click: () => openJob(j)}) : sideTile(j))), HIST.tail());
      body.scrollTop = keep;
    }
    for (const x of body.querySelectorAll(".hits [data-job]")) x.classList.toggle("focus", x.dataset.job === st.focus);
  } else { sideKey = "log"; logShow(body); }
}
function sideTile(j) {
  const f = j.files[0], name = songTitle(j);
  return el("button", {class: "cell ty-" + j.type, "data-job": j.id, title: hitTip(j) + "\n" + tt("Drag: into an image, video or audio field on the left."), ...dragFile(f), onclick: e => { const v = e.currentTarget.querySelector("video"); if (v) v.pause(); openJob(j); }},       // when opened, the video plays large in the preview, so the tile doesn't play along
    f.type === "audio" ? el("div", {class: "tune"}, el("i", {}), el("i", {}), el("i", {}), el("i", {}), el("i", {}), el("div", {}, el("em", {}, typeName(j.type)), el("span", {class: name ? "named" : ""}, (name || jobText(j)).slice(0, 60)))) :
    f.type === "video" ? el("video", {src: f.url + "#t=0.1", muted: true, preload: "metadata", onmouseenter: e => { if (st.focus !== j.id) e.target.play().catch(() => {}); }, onmouseleave: e => { e.target.pause(); }}) : el("img", {src: f.url, loading: "lazy", draggable: "false"}),
    el("span", {class: "b"}, shortModel(j)), f.type === "audio" ? null : f.type === "video" ? el("span", {class: "k"}, "▶") : j.files.length > 1 ? el("span", {class: "k"}, j.files.length) : null);
}

/* ---------------------------------------------------------------- LoRA workshop */
const L = st.lora;
const LKIND = [["person", "Person"], ["object", tt("Object or character")], ["style", tt("Style")]];
let lFormKey = "", lGoKey = "", lStageKey = "", lSig = "";
const loraList = c => c.m ? L.loras.filter(l => l.family === c.m.family) : [];
const lFam = k => L.families.find(f => f.key === k) || {key: k, name: k, secs: 2, installed: false, note: ""};
const lSecs = (p, m) => 70 + p.settings.steps * lFam(m).secs * Math.max(0.4, p.settings.mp) * p.settings.batch;
const lLong = s => s >= 5400 ? tt("about {0} hours", dec((s / 3600).toFixed(1))) : rough(s);
const lActive = r => !!r && (r.status === "queued" || r.status === "running");
const ago = t => { const s = Date.now() / 1000 - t; return s < 90 ? tt("just now") : s < 3600 ? tt("{0} min ago", Math.round(s / 60)) : s < 86400 ? tt("{0} h ago", Math.round(s / 3600)) : tt("on {0}", new Date(t * 1000).toLocaleDateString(LOCALE)); };
const lAll = () => { renderForm(); renderGo(); renderStage(); };

async function loraRefresh() {
  try {
    const d = await api("/api/loras"); L.projects = d.projects; L.loras = d.loras; L.families = d.families;
    if (L.cur && !L.projects.some(p => p.id === L.cur)) L.cur = null;
    if (!L.cur && L.projects.length) L.cur = L.projects[0].id;
    L.proj = L.cur ? await api("/api/loras/" + L.cur) : null; L.loaded = true;
  } catch (e) { return; }
  const sig = L.loras.map(l => l.name + l.family + l.trigger + l.label).join();
  if (st.tab === "lora") lAll(); else if (sig !== lSig) { renderForm(); stageKey = ""; renderStage(); }     // the preview shows LoRA names as badges
  lSig = sig;
}
async function loraPatch(body, quiet) {
  if (!L.proj) return;
  try { const p = await api("/api/loras/" + L.proj.id, body); if (!quiet) { L.proj = p; lAll(); } } catch (e) { toast(e.message, true); }
}
function loraOpen(id) { L.cur = id; L.proj = null; save(); lAll(); loraRefresh(); }
async function loraNew() {
  try { const p = await api("/api/loras", {name: tt("New LoRA")}); L.cur = p.id; save(); await loraRefresh(); const n = $("#lname"); if (n) { n.focus(); n.select(); } }
  catch (e) { toast(e.message, true); }
}
async function loraDelete() {
  const p = L.proj; if (!p) return;
  if (!confirm(tt("Remove “{0}” with all training images and finished LoRAs? The files are moved to a trash folder on the GPU machine, not deleted.", p.name))) return;
  try { await api("/api/loras/" + p.id + "/delete", {}); L.cur = null; save(); await loraRefresh(); toast(tt("Removed. The files are in the trash folder.")); } catch (e) { toast(e.message, true); }
}
async function loraCaption(ids, onlyEmpty) {
  const p = L.proj; if (!p) return;
  if (!ids && !onlyEmpty && p.images.some(i => i.caption) && !confirm(tt("Rewrite all captions? Your own changes will be lost."))) return;
  try { L.proj = await api("/api/loras/" + p.id + "/caption", ids ? {images: ids} : {only_empty: !!onlyEmpty}); lAll(); } catch (e) { toast(e.message, true); }
}
async function loraRemove(im) {
  try { L.proj = await api("/api/loras/" + L.proj.id + "/images/" + im.id + "/delete", {}); lAll(); } catch (e) { toast(e.message, true); }
}
async function loraTrain(resume) {
  const p = L.proj; if (!p) return;
  try { L.proj = await api("/api/loras/" + p.id + "/train", resume ? {resume} : {}); st.side = "queue"; save(); renderSideTabs(); sideKey = ""; renderSide(); lAll();
    toast(resume ? tt("Continued training is in the queue.") : p.models.length > 1 ? tt("{0} training runs are in the queue.", p.models.length) : tt("Training is in the queue.")); }
  catch (e) { toast(e.message, true); }
}
function loraSend(url, file) {
  return new Promise((ok, fail) => {
    const x = new XMLHttpRequest(), fd = new FormData(); fd.append("file", file); x.open("POST", url);
    x.onload = () => { let d = {}; try { d = JSON.parse(x.responseText); } catch (e) {} x.status < 300 ? ok(d) : fail(new Error(say(d.error) || tt("Upload failed"))); };
    x.onerror = () => fail(new Error(tt("Upload failed"))); x.send(fd);
  });
}
async function loraUpload(files) {
  const p = L.proj; if (!p || L.uploading) return;
  const ok = files.filter(f => /^image\/(png|jpeg|webp)$/.test(f.type));
  if (ok.length < files.length) toast(tt("{0} file(s) skipped: only PNG, JPG and WebP work as training images.", files.length - ok.length), true);
  if (!ok.length) return;
  L.uploading = ok.length; lAll();
  const ids = [];
  for (const f of ok) {
    try { ids.push((await loraSend("/api/loras/" + p.id + "/images", f)).id); } catch (e) { toast(f.name + ": " + e.message, true); }
    L.uploading = Math.max(1, L.uploading - 1); const c = $("#lupcount"); if (c) c.textContent = L.uploading;
  }
  L.uploading = 0;
  if (ids.length) try { await api("/api/loras/" + p.id + "/caption", {images: ids}); } catch (e) { toast(tt("Uploaded, but not captioned yet: {0}", e.message), true); }
  await loraRefresh(); lAll();
}
function useLora(l) {
  const f = st.forms.image, list = (st.meta && st.meta.image || []).filter(m => m.family === l.family && m.installed);
  if (!list.length) return toast(tt("No model of this family is installed."), true);
  if (!list.some(m => m.key === f.model)) f.model = (list.find(m => m.key === l.family) || list[0]).key;
  f.loras = [{name: l.name, strength: 1}];
  if (l.trigger && !(f.prompt || "").toLowerCase().includes(l.trigger.toLowerCase())) f.prompt = l.trigger + ((f.prompt || "").trim() ? ", " + f.prompt.trim() : " ");
  st.tab = "image"; st.imode = "image"; st.focus = ""; save(); renderAll(); renderStage(true);
  const ta = $("#form textarea"); if (ta) { ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length); }
  toast(tt("LoRA selected. Now describe the image, the trigger word is already in the prompt."));
}

function loraForm() {
  const form = $("#form"), p = L.proj;
  const key = JSON.stringify([L.loaded, L.cur, L.projects.map(x => [x.id, x.name, x.count, x.cover, Object.values(x.results).map(r => r.status)]), p && [p.name, p.trigger, p.kind, p.models, p.settings, p.count, Object.entries(p.results).map(([k, r]) => k + r.status)], L.families, st.expert]);
  if (key === lFormKey) return; lFormKey = key;
  const top = form.scrollTop, kids = [], F = (cls, ...k) => el("div", {class: "f" + (cls ? " " + cls : "")}, ...k);
  const pstat = x => { const rs = Object.values(x.results); return rs.some(lActive) ? tt("training") : rs.some(r => r.status === "done") ? rs.filter(r => r.status === "done").length === 1 ? tt("1 LoRA done") : tt("{0} LoRAs done", rs.filter(r => r.status === "done").length) : x.count + (x.count === 1 ? tt(" image") : tt(" images")); };
  kids.push(F("", lab({label: tt("Your LoRAs"), help: tt("A LoRA is a small add-on that teaches an image model something of its own: a person, a character, an object or a style. Each entry here is a project with its training images. You can reopen it at any time, swap images, change captions and retrain.")}, {}),
    el("div", {class: "lprojs"}, L.projects.map(x => el("button", {type: "button", class: "lproj" + (x.id === L.cur ? " on" : ""), onclick: () => x.id !== L.cur && loraOpen(x.id)},
      x.cover ? el("img", {src: x.cover, loading: "lazy", alt: ""}) : el("i"), el("span", {class: "n"}, x.name), el("span", {class: "c"}, pstat(x)))),
      el("button", {type: "button", class: "lproj add", onclick: loraNew}, el("i", {}, "+"), el("span", {class: "n"}, tt("Create new LoRA"))))));
  if (p) {
    const name = el("input", {type: "text", id: "lname", maxlength: 60, placeholder: tt("What should it be called?"), onchange: e => loraPatch({name: e.target.value})}); name.value = p.name;
    const trig = el("input", {type: "text", maxlength: 40, placeholder: tt("e.g. fuxi plush"), spellcheck: "false", onchange: e => loraPatch({trigger: e.target.value})}); trig.value = p.trigger;
    kids.push(F("", lab({label: "Name", help: tt("Just for you, so you can find the LoRA in the list again.")}, {}), name));
    kids.push(F("", lab({label: tt("Trigger word"), help: tt("The word you use later in the prompt to call up what was learned. Best is a made-up word that means nothing else, plus the category: “fuxi plush”, “ohwx woman”, “zrk style”. A real word like “cat” would override all of the model's cats. If you change the word, it is also replaced in all captions.")}, {}), trig,
      !p.trigger && el("div", {class: "note"}, tt("Set the trigger word before you upload images. Then the captions are right from the start."))));
    kids.push(F("", lab({label: tt("What should it learn?"), help: tt("Determines how the AI captions the images. For person and object it only describes what changes from image to image (clothes, pose, surroundings, light), the fixed appearance then goes into the trigger word. For style it only describes the content, the look goes into the trigger word.")}, {}),
      el("div", {class: "seg", style: "display:inline-flex"}, LKIND.map(([k, l]) => el("button", {type: "button", class: p.kind === k ? "on" : "", onclick: () => p.kind !== k && loraPatch({kind: k})}, l)))));
    kids.push(F("", lab({label: tt("For which models"), help: tt("A LoRA only ever fits one model family. Pick one or more here, a separate LoRA is trained for each, one after the other. Training runs on the base version, the result then also works with the fast and uncensored versions of the same family.")}, {}),
      el("div", {class: "models multi"}, L.families.map(f => { const on = p.models.includes(f.key), r = p.results[f.key];
        if (f.blocked) return el("button", {type: "button", class: "model off", title: f.blocked, onclick: () => toast(f.blocked, true)}, el("span", {class: "n"}, f.name), el("span", {class: "t"}, tt("not trainable")));
        return el("button", {type: "button", class: "model" + (on ? " on" : "") + (f.installed ? "" : " off"), title: f.installed ? f.note : tt("Not installed"), onclick: () => f.installed && loraPatch({models: on ? p.models.filter(m => m !== f.key) : L.families.map(x => x.key).filter(k => k === f.key || p.models.includes(k))})},
          el("span", {class: "n"}, f.name), el("span", {class: "t"}, !f.installed ? tt("not installed") : lActive(r) ? tt("training") : r && r.status === "done" ? tt("done, {0}", ago(r.trained)) : lLong(lSecs(p, f.key))), on && f.note && el("span", {class: "d"}, f.note)); })),
      el("div", {class: "pxhint"}, tt("Gray: can't be trained on this machine, a click shows why."))));
    kids.push(el("div", {class: "divider"}, "Training"));
    const st_ = p.settings, per = p.count ? Math.round(st_.steps * st_.batch / p.count) : 0;
    const sv = el("span", {class: "val"}, st_.steps), sr = el("input", {type: "range", min: 200, max: 4000, step: 50, style: "--fill:" + ((st_.steps - 200) / 3800 * 100) + "%",
      oninput: e => { sv.textContent = e.target.value; e.target.style.setProperty("--fill", ((e.target.value - 200) / 3800 * 100) + "%"); }, onchange: e => loraPatch({settings: {steps: Number(e.target.value)}})}); sr.value = st_.steps;
    kids.push(F("", lab({label: tt("Steps"), help: tt("How long to train. Rule of thumb: 60 to 120 steps per image, so around 1000 for 12 images. Too few: the subject isn't captured properly. Too many: the model clings to the training images and follows the prompt less well. If the result is too weak, first raise the strength when using it, then try more steps.")}, {}, sv), sr,
      per > 0 && el("div", {class: "pxhint"}, tt("Each image is shown about {0} times.{1}", per, per < 40 ? tt(" That's on the low side.") : per > 200 ? tt(" That's a lot, the model could memorize the images.") : ""))));
    const chips = (k, opts) => el("div", {class: "chips"}, opts.map(([v, l, sm]) => el("button", {type: "button", class: st_[k] === v ? "on" : "", onclick: () => st_[k] !== v && loraPatch({settings: {[k]: v}})}, l, sm && el("small", {}, sm))));
    kids.push(F("", lab({label: tt("Resolution"), help: tt("The size at which the images go into training. The default is 1 megapixel, which is also what the models render at later. Smaller trains much faster and is often enough for faces and characters, fine details (lettering, patterns) suffer. Each image keeps its aspect ratio.")}, {}),
      chips("mp", [[0.5, tt("Fast"), dec("0.5 MP")], [0.75, tt("Medium"), dec("0.75 MP")], [1, "Standard", "1 MP"]])));
    if (st.expert) {
      kids.push(el("div", {class: "divider"}, tt("Advanced settings")));
      kids.push(F("", lab({label: tt("Rank"), help: tt("How much the LoRA can store. 16 is enough for a person or character. 32 to 64 for very detailed subjects or styles, the file gets correspondingly larger and training somewhat more prone to memorizing.")}, {}), chips("rank", [[8, "8"], [16, "16"], [32, "32"], [64, "64"]])));
      kids.push(F("", lab({label: tt("Learning rate"), help: tt("How strongly each step changes the LoRA. The default is 0.002. Gentle learns more slowly and cleanly (give it more steps then), Strong learns faster but can burn in artifacts.")}, {}), chips("lr", [[0.001, tt("Gentle")], [0.002, "Standard"], [0.003, tt("Strong")]])));
      kids.push(F("half", lab({label: tt("Images per step"), help: tt("How many images go into one step at once. 1 is the default. 2 smooths training, needs more VRAM and takes twice as long per step.")}, {}), chips("batch", [[1, "1"], [2, "2"]])));
      kids.push(F("half", el("div", {class: "lab"}, el("span", {}, "\u00a0")), el("button", {type: "button", class: "toggle" + (st_.flip ? " on" : ""), onclick: () => loraPatch({settings: {flip: !st_.flip}})}, el("i"), tt("Mirror"),
        qbtn(tt("Also mirrored"), tt("Each image also goes into training mirrored. This doubles the variety when you have few images. Don't use it with lettering, logos or features that sit on one side only (hair parting, birthmark, tattoo).")))));
    }
  }
  form.replaceChildren(...kids); form.scrollTop = top; closePop();
}
function loraGo() {
  const p = L.proj, t = st.tick, n = t ? t.queue.length : 0;
  let why = "";
  if (!L.loaded) why = tt("Loading ...");
  else if (!p) why = tt("Create a LoRA first");
  else if (L.uploading) why = tt("Uploading images ...");
  else if (t && !t.comfy_up) why = tt("ComfyUI not reachable");
  else if (p.models.some(m => lActive(p.results[m]))) why = tt("Training is already running");
  else if (p.count < 3) why = tt("At least 3 training images required");
  else if (!p.trigger) why = tt("The trigger word is missing");
  else if (!p.models.length) why = tt("Pick at least one model");
  else if (p.images.some(i => i.busy)) why = tt("The images are still being captioned");
  const again = !!p && p.models.some(m => p.results[m] && (p.results[m].status === "done" || p.results[m].had));
  const label = again ? tt("Retrain") : tt("Train LoRA");
  const sub = why || (tt("{0}Takes {1}{2}", again ? tt("Overwrites the existing LoRA. ") : "", lLong(p.models.reduce((s, m) => s + lSecs(p, m), 0)), n ? tt(", {0} ahead", n === 1 ? tt("1 job") : tt("{0} jobs", n)) : ""));
  const key = "L|" + label + "|" + sub;
  if (key === lGoKey) return; lGoKey = key;
  $("#go").replaceChildren(
    el("div", {class: "gorow"}, el("button", {class: "gobtn", disabled: !!why, onclick: () => loraTrain()}, label),
      el("button", {class: "newbtn", title: tt("Creates another, empty LoRA project. This one stays in the list."), onclick: loraNew}, tt("New"))),
    el("div", {class: "gosub"}, !why && el("i", {class: "dot " + (n ? "busy" : "ok")}), sub));
}
function lSpark(loss) {
  const k = Math.max(1, Math.round(loss.length / 10)), sm = loss.map((_, i) => { const a = loss.slice(Math.max(0, i - k), i + k + 1); return a.reduce((s, x) => s + x, 0) / a.length; });
  const lo = Math.min(...sm), hi = Math.max(...sm), pts = sm.map((y, i) => (i / (sm.length - 1) * 100).toFixed(1) + "," + (27 - (y - lo) / ((hi - lo) || 1) * 24).toFixed(1)).join(" ");
  return el("div", {class: "spark", title: tt("Loss over the course of training, smoothed. It naturally fluctuates a lot and says little about quality. All that matters is that it doesn't run away."),
    html: '<svg viewBox="0 0 100 30" preserveAspectRatio="none"><polyline points="' + pts + '"/></svg>'});
}
function lResCard(p, fam) {
  const f = lFam(fam), r = p.results[fam] || {}, s = r.status || "none", lr = L.loras.find(l => l.name === r.file);
  const card = el("div", {class: "lres " + s, "data-fam": fam},
    el("div", {class: "h"}, el("i", {class: "dot " + (s === "done" ? "ok" : s === "error" ? "bad" : lActive(r) ? "busy" : "")}), el("b", {}, f.name),
      el("span", {class: "st"}, s === "done" ? tt("done") : s === "error" ? tt("Error") : s === "canceled" ? tt("canceled") : s === "none" ? "" : tt("waiting"))));
  if (s === "done") {
    const stale = r.images != null && (r.images !== p.count || (r.trigger || "") !== p.trigger);
    card.append(el("div", {class: "facts"}, [r.steps && tt("{0} steps", r.steps), r.images && tt("{0} images", r.images), r.settings && tt("Rank {0}", r.settings.rank), r.mb && r.mb + " MB", r.seconds && "in " + fmt(r.seconds), ago(r.trained)].filter(Boolean).join("  ·  ")));
    const sj = st.byId[r.sample_job];
    if (r.sample) card.append(el("button", {class: "sample", title: tt("Sample image with the new LoRA. Click to open it large in the Image tab."), onclick: () => sj && openJob(sj)}, el("img", {src: r.sample, loading: "lazy", alt: ""}), el("span", {}, tt("Sample image"))));
    else if (sj && ["starting", "queued", "running"].includes(sj.status)) card.append(el("div", {class: "facts acc"}, tt("Creating sample image ...")));
    if ((r.loss || []).length > 5) card.append(lSpark(r.loss));
    card.append(el("div", {class: "acts"}, el("button", {class: "act pri", disabled: !lr, title: tt("Switches to the Image tab, selects the matching model and this LoRA and puts the trigger word into the prompt."), onclick: () => lr && useLora(lr)}, tt("Use for images")),
      el("button", {class: "act", title: tt("Continues training this LoRA instead of starting over: the steps set on the left are added. Good if the sample image doesn't quite capture the subject yet."), onclick: () => loraTrain(fam)}, tt("Continue training"))));
    if (stale) card.append(el("div", {class: "pxhint"}, tt("Images or trigger word have changed since training. “Retrain” overwrites this LoRA with the current state.")));
    if (r.last_error) card.append(el("div", {class: r.last_error === "Canceled." ? "pxhint" : "note"}, r.last_error === "Canceled." ? tt("The last attempt was canceled, the previous LoRA still applies.") : tt("The last attempt failed, the previous LoRA still applies: {0}", r.last_error)));
  } else if (lActive(r)) {
    card.append(el("div", {class: "pb"}, el("i", {style: "width:0%"})), el("div", {class: "ft"}, el("span", {class: "info"}, tt("In the queue")),
      el("button", {onclick: async () => { if (!confirm(tt("Cancel training? Progress so far will be lost.{0}", r.had ? tt(" The existing LoRA is kept.") : ""))) return; try { await api("/api/jobs/" + r.job + "/cancel", {}); } catch (e) { toast(e.message, true); } }}, tt("Cancel"))));
  } else if (s === "error" || s === "canceled") card.append(el("div", {class: s === "error" ? "note" : "facts"}, s === "error" ? say(r.error) || tt("Training failed.") : tt("Training was canceled.")));
  else card.append(el("div", {class: "facts"}, tt("Not trained yet.")));
  return card;
}
function lImgCard(im) {
  const ta = el("textarea", {rows: 4, placeholder: im.busy ? tt("The AI is captioning the image ...") : tt("What can be seen in the image? In English, with the trigger word."), spellcheck: "false", "data-cap": im.id});
  ta.value = im.caption || "";
  const flush = () => { clearTimeout(ta._t); if (ta._dirty) { ta._dirty = false; loraPatch({captions: {[im.id]: ta.value}}, true); } };
  ta.addEventListener("input", () => { im.caption = ta.value; ta._dirty = true; clearTimeout(ta._t); ta._t = setTimeout(flush, 800); });
  ta.addEventListener("blur", flush);
  return el("div", {class: "limg" + (im.busy ? " busy" : ""), "data-img": im.id},
    el("div", {class: "pic"}, el("a", {href: im.url, target: "_blank", title: tt("Open at full size")}, el("img", {src: im.url, loading: "lazy", alt: ""})),
      el("button", {class: "x", title: tt("Remove image from project"), onclick: () => loraRemove(im)}, "×"),
      !im.busy && el("button", {class: "ai", title: tt("Have the AI caption this image again"), onclick: () => loraCaption([im.id])}, tt("AI")),
      im.busy && el("div", {class: "posing"}, el("i"))), ta);
}
function loraStage() {
  const box = $("#stage"), p = L.proj, t = st.tick;
  const key = "L" + (!L.loaded ? "load" : !p ? "none" + L.projects.length : JSON.stringify([p.id, p.name, p.trigger, p.kind, p.models, p.images.map(i => [i.id, i.busy]), Object.entries(p.results).map(([k, r]) => [k, r.status, r.trained, r.error, r.last_error, r.sample, r.sample_job && (st.byId[r.sample_job] || {}).status]), L.uploading > 0, L.loras.length]));
  if (key !== lStageKey) {
    lStageKey = key; stageKey = ""; ro.disconnect();
    const a = document.activeElement, keep = a && a.dataset && a.dataset.cap ? [a.dataset.cap, a.selectionStart, a.selectionEnd] : null, top = box.scrollTop;
    if (!L.loaded) box.replaceChildren(el("div", {class: "view"}, el("div", {class: "idle"}, el("p", {}, tt("Loading ...")))));
    else if (!p) box.replaceChildren(el("div", {class: "view"}, el("div", {class: "idle"}, el("h1", {html: tt("Teach the model something <em>of your own</em>")}),
      el("p", {}, tt("A LoRA learns a person, a character, an object or a style from 10 to 30 images. Then you call it up in the Image tab with a trigger word. Training runs locally on your GPU.")),
      el("button", {class: "act pri lstart", onclick: loraNew}, tt("Create your first LoRA")))));
    else {
      const fams = L.families.filter(f => !f.blocked).map(f => f.key).filter(k => p.models.includes(k) || p.results[k]);
      const input = el("input", {type: "file", accept: "image/png,image/jpeg,image/webp", multiple: true, hidden: true, onchange: e => loraUpload([...e.target.files])});
      const drop = el("div", {class: "drop ldrop", onclick: () => !L.uploading && input.click(), ondragover: e => { e.preventDefault(); drop.classList.add("over"); }, ondragleave: () => drop.classList.remove("over"),
        ondrop: e => { e.preventDefault(); drop.classList.remove("over"); loraUpload([...e.dataTransfer.files]); }},
        L.uploading ? el("span", {class: "hint"}, el("b", {}, tt("Uploading, remaining: "), el("span", {id: "lupcount"}, L.uploading), " ...")) :
          el("span", {class: "hint", html: tt("<b>Drag training images here</b> or click. The AI then captions them automatically.<br>10 to 30 sharp images with different angles, poses, backgrounds and light work well. Just the one subject, no watermarks.")}), input);
      const busy = p.images.filter(i => i.busy).length, empty = p.images.filter(i => !i.busy && !i.caption).length;
      box.replaceChildren(el("div", {class: "lwork"},
        el("div", {class: "lhead"}, el("div", {}, el("h1", {}, p.name),
            el("div", {class: "lsub"}, p.trigger ? el("code", {}, p.trigger) : el("span", {class: "warn"}, tt("Trigger word missing")), el("span", {}, LKIND.find(k => k[0] === p.kind)[1]), el("span", {}, p.count + (p.count === 1 ? tt(" image") : tt(" images"))), busy > 0 && el("span", {class: "acc"}, tt("{0} in progress", busy)))),
          el("div", {class: "acts"},
            empty > 0 && el("button", {class: "act", title: tt("Has the AI caption only the images without text"), onclick: () => loraCaption(null, true)}, tt("Caption {0} without text", empty)),
            p.count > 0 && el("button", {class: "act", title: tt("Has the AI caption all images again, e.g. after you changed the type (person, object, style)"), onclick: () => loraCaption(null)}, tt("Recaption all")),
            el("button", {class: "act danger", title: tt("Moves the project with its images and finished LoRAs to a trash folder on the GPU machine"), onclick: loraDelete}, tt("Remove project")))),
        fams.length > 0 && el("div", {class: "lresults"}, fams.map(k => lResCard(p, k))),
        drop,
        el("div", {class: "lgrid"}, p.images.map(lImgCard))));
      box.scrollTop = top;
      if (keep) { const ta = box.querySelector('textarea[data-cap="' + keep[0] + '"]'); if (ta) { ta.focus(); try { ta.setSelectionRange(keep[1], keep[2]); } catch (e) {} } }
    }
  }
  if (!p) return;
  for (const im of p.images) {            // fill in captions from the server without getting in the way of the user's typing
    const ta = box.querySelector('textarea[data-cap="' + im.id + '"]');
    if (ta && ta !== document.activeElement && !ta._dirty && ta.value !== (im.caption || "")) ta.value = im.caption || "";
  }
  for (const [fam, r] of Object.entries(p.results)) {
    if (!lActive(r)) continue;
    const card = box.querySelector('.lres[data-fam="' + fam + '"]'); if (!card) continue;
    const cur = t && t.current && t.current.job === r.job ? t.current : null, q = t ? t.queue.find(x => x.job === r.job) : null, pos = t ? t.queue.findIndex(x => x.job === r.job) : -1;
    card.querySelector(".st").textContent = cur ? Math.floor(cur.pct) + " %" : pos > 0 ? tt("Position {0}", pos + 1) : tt("starting");
    card.querySelector(".pb i").style.width = (cur ? cur.pct : 0) + "%";
    card.querySelector(".info").textContent = cur ? say(cur.phase) + (cur.step ? tt(", step {0} of {1}", cur.step[0], cur.step[1]) : "") + (cur.eta != null ? tt(", {0} left", fmt(cur.eta)) : "") : q && q.wait > 3 ? tt("starts in {0}", rough(q.wait)) : tt("preparing");
  }
}

/* ---------------------------------------------------------------- startup and live data */
function renderAll() { renderTabs(); renderSys(); renderForm(); renderGo(); renderStage(); renderSideTabs(); renderSide(); }
function connect() {
  const es = new EventSource("/api/events");
  es.addEventListener("hello", () => { st.lost = false; LG.own = null; if (LG.box && LG.box.isConnected) logLoad(); });        // connected again: fetch what was missed
  es.addEventListener("jobs", e => { setJobs(JSON.parse(e.data)); poseCheck(); renderStage(); renderSide(); gsJobs(); });
  es.addEventListener("studio", e => gsEvent(JSON.parse(e.data)));
  es.addEventListener("tick", e => { const was = st.tick; st.tick = JSON.parse(e.data); st.lost = false; if (was && !was.comfy_up && st.tick.comfy_up) setTimeout(() => refreshMeta(true).catch(() => {}), 4000); renderSys(); renderGo(); renderStage(); gsTick(); if (!was || was.queue.length !== st.tick.queue.length) renderSideTabs(); if (st.side === "queue") renderSide(); });
  es.addEventListener("log", e => logLive(JSON.parse(e.data)));
  es.addEventListener("loras", () => loraRefresh());
  es.onerror = () => { st.lost = true; renderSys(); };
}
const partial = m => m.image.concat(m.video, m.upscale || []).some(x => x.missing.includes("ComfyUI not reachable"));
function localMeta(m) {
  for (const k of ["image", "video", "upscale", "inpaint", "music"]) m[k] = localized(m[k]).map((x, i) => ({...x, free: /free to use/.test(m[k][i].license || "")}));
  if (m.vedit) m.vedit = {...m.vedit, ops: localized(m.vedit.ops), engines: localized(m.vedit.engines)};
  if (m.speech) m.speech = localized([m.speech])[0];
  return m;
}
async function refreshMeta(fresh) {
  const m = localMeta(await api("/api/meta" + (fresh ? "?fresh=1" : ""))), ch = JSON.stringify(m) !== JSON.stringify(st.meta);
  st.meta = m; if (ch) { defaults(); renderForm(); renderGo(); }
  if (partial(m)) setTimeout(() => refreshMeta(true).catch(() => {}), 6000);   // ComfyUI is still starting: ask again soon
}
async function loadMeta() {
  try { st.meta = localMeta(await api("/api/meta")); defaults(); renderAll(); if (partial(st.meta)) setTimeout(() => refreshMeta(true).catch(() => {}), 6000); }
  catch (e) { toast(tt("Couldn't load the model list: {0}", e.message), true); setTimeout(loadMeta, 5000); }
}
defaults(); renderAll(); connect(); loadMeta(); loraRefresh(); voicesRefresh();
/* the voice list changed while someone was typing in a field: catch up as soon as the field is left */
$("#form").addEventListener("focusout", () => { if (V.stale) { V.stale = false; setTimeout(() => { if (st.tab === "speech" && !FORM && !(document.activeElement && document.activeElement.closest("#form textarea, #form input"))) renderForm(); }, 50); } }); setInterval(() => refreshMeta().catch(() => {}), 90000);
