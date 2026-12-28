"use strict";
/* ---------------------------------------------------------------- Edit video
   On the right is the video with its timeline: pick a section, pick a frame and mark in it what should change. The marking
   applies to exactly this frame (VE.markT); the server tracks it with SAM 3 through the section. "Check selection" previews it as a
   video with a green area. Painting happens on the same canvas as in the image editor (ED), image and video each keep their own state.
   This file loads before app.js and uses its helpers (el, api, ctx, ED ...) only at runtime. */
const VE = {key: null, t: 0, markT: null, dur: 0, a: 0, b: 0, track: null, auto: null, text: "", still: false, busy: "", view: "edit", rev: 0, frames: {}, pending: null, manual: false, cat: null};
const ED_SLOT = {image: null, video: null};
let ED_KIND = "image";
/* Image editor and video editor share ED: when switching, the state of one is put away and that of the other is restored */
function edUse(kind) {
  if (kind === ED_KIND) return;
  ED_SLOT[ED_KIND] = {key: ED.key, canvas: ED.canvas, undo: ED.undo, has: ED.has, base: ED.base, grow: ED.grow, pending: ED.pending};
  Object.assign(ED, ED_SLOT[kind] || {key: null, canvas: null, undo: [], has: false, base: null, grow: 0, pending: null}, {growEl: null, busy: false});
  ED_KIND = kind;
}
const veTime = s => { s = Math.max(0, s); return Math.floor(s / 60) + ":" + String(Math.floor(s % 60)).padStart(2, "0") + DECIMAL + Math.floor(s * 10 % 10); };
const veVid = () => (st.forms.vedit.video || [])[0] || null;
function veCtx() { const v = st.forms.vedit; return {v, expert: st.expert, meta: st.meta || {}}; }
/* Key of the selection: if anything about it changes, the checked selection no longer applies */
function veSig() { const v = veVid(); return [v ? v.token : "", VE.a.toFixed(2), VE.b.toFixed(2), VE.auto || "paint", VE.auto === "text" ? VE.text : "", VE.auto ? "" : VE.markT, VE.auto ? "" : VE.rev, VE.still].join("|"); }
const veTracked = () => !!(VE.track && VE.track.mask && (VE.track.loaded ? VE.track.key === (veVid() || {}).token : VE.track.sig === veSig()));
function veHasSel() { const v = veVid(); return !!v && VE.key === v.token && (veTracked() || !!VE.auto || (ED_KIND === "video" && ED.has)); }
function veChanged(keepAuto) { VE.rev++; if (!keepAuto) VE.auto = null; if (VE.track && !veTracked()) VE.track = null; renderGo(); veState(); }
function veClearSel() { VE.auto = null; VE.text = ""; VE.track = null; VE.markT = null; VE.view = "edit"; VE.rev++; }
function veProblem(c) {
  const v = (c.v.video || [])[0], o = veOp(c), sel = veSel(c), text = (c.v.prompt || "").trim(), refs = veRefs(c) && (c.v.refs || []).length;
  if (!veMeta(c).installed) return howToGet(veMeta(c));
  if (!v) return tt("Drag a video in first");
  if (VE.busy) return VE.busy;
  if (sel === "need" && !veHasSel()) return tt("First mark in the video what should change");
  if (o.key === "remove" && veHasSel() && !text && !(VE.auto === "text" && VE.text) && !veWrites(c) && !vePaints(c)) return tt("Briefly describe what should disappear");
  if (o.key === "remove" && !veHasSel() && !veEngineOk(c, "clean")) return tt("First mark in the video what should disappear");
  if (o.key === "remove" && !veHasSel() && c.v.engine && c.v.engine !== "clean") return tt("First mark in the video what should disappear");
  if (o.key === "lipsync" && !(c.v.sound || []).length) return tt("The speech recording is missing");
  if (o.key === "screen" && !(c.v[c.v.insert_kind === "image" ? "insert_image" : "insert_video"] || []).length) return c.v.insert_kind === "image" ? tt("The image for the area is missing") : tt("The video for the area is missing");
  if (o.key === "matte" && ["image", "video"].includes(c.v.backdrop) && !(c.v["backdrop_" + c.v.backdrop] || []).length) return tt("The background file is missing");
  if (["replace", "background"].includes(o.key) && !text && !refs) return tt("Describe what should be seen there");
  if (o.key === "edit" && !text) return tt("Describe what should change");
  if (o.key === "angle" && veEngine(c) === "ref" && !text) return tt("Describe the new camera");
  if (o.key === "restyle" && !text && !refs) return tt("Describe the style or add a style image");
  if (o.key === "swap" && !refs) return tt("The image of the new character is missing");
  if (o.key === "outpaint") { const ab = String(c.v.aspect_to || "16:9").split(":").map(Number);
    const w = VE.key === v.token && VE.w, h = VE.h, ar = ab[0] / ab[1];
    if (w && Math.max(w, h * ar) < w * 1.02 && Math.max(h, w / ar) < h * 1.02) return tt("The video already has this aspect ratio. Pick a different target ratio"); }
  return "";
}
const veGoLabel = c => ({replace: tt("Replace in video"), remove: tt("Remove from video"), background: tt("Replace background"), edit: tt("Change video"), restyle: tt("Apply style"), swap: tt("Swap character"),
  angle: tt("Create new camera angle"), night: tt("Turn into night"), matte: tt("Cut out subject"), screen: tt("Fill green screen"), foley: tt("Create sound effects"), lipsync: tt("Sync lips"), outpaint: tt("Extend frame"), upscale: tt("Upscale video"), interpolate: c.v.slowmo ? tt("Create slow motion") : tt("Interpolate frames"), deflicker: tt("Deflicker video")})[veOp(c).key];
function veMaskFile() { return maskBlob().then(b => upload(new File([b], "video_mask.png", {type: "image/png"}), () => {})); }
/* The selection as fields for the server: checked mask, automatic selection, description or the painted marking */
async function veSelection(p, useTrack) {
  if (useTrack && veTracked()) { p.mask = VE.track.mask.token; return true; }
  if (VE.auto === "text" && VE.text) { p.select_text = VE.text; return true; }
  if (VE.auto === "subject" || VE.auto === "background") { p.select = VE.auto; return true; }
  if (ED_KIND === "video" && ED.has && VE.markT != null) { p.init = (await veMaskFile()).token; p.frame_t = VE.markT; if (VE.still) p.static = true; return true; }
  return false;
}
async function veSubmit(p) {
  const c = ctx(), v = veVid();
  if (VE.key === v.token && VE.dur) { if (VE.a > 0.02) p.start = Math.round(VE.a * 1000) / 1000; if (VE.b < VE.dur - 0.02 || VE.dur > veLimit(c)) p.seconds = Math.round((VE.b - VE.a) * 1000) / 1000; }
  if (veSel(c) !== "none" && VE.key === v.token) {
    st.uploading++; renderGo();
    try { await veSelection(p, true); } finally { st.uploading--; renderGo(); }
    if (VE.auto === "text" && VE.text && !p.select_text) p.select_text = VE.text;       // tells the model what is meant when removing
  }
  return p;
}
/* Tracks the selection through the section and shows it as a video with a green area */
async function veTrack() {
  const v = veVid(); if (!v || VE.busy) return;
  const body = {video: v.token, start: VE.a, seconds: VE.b - VE.a};
  VE.busy = tt("Tracking selection ..."); renderGo(); veState();
  try {
    if (!(await veSelection(body, false))) throw new Error(tt("First mark something in the image or describe the object."));
    const sig = veSig(), r = await api("/api/vselect", body);
    VE.track = {sig, key: v.token, mask: r.mask, preview: r.preview, info: r.info || {}}; VE.view = "track";
  } catch (e) { toast(e.message, true); if (VE.auto && !VE.track) { VE.auto = null; } }
  VE.busy = ""; renderGo(); renderStage(true);
}
let veState = () => {};
function veOpsField(f, c, wrap) {
  const cur = veOp(c), cat = VE_CATS.some(([k]) => k === VE.cat) ? VE.cat : cur.cat;
  wrap.append(lab(f, c),
    el("div", {class: "seg vecats"}, VE_CATS.map(([k, l]) => el("button", {type: "button", class: (k === cat ? "on" : "") + (k === cur.cat ? " has" : ""), onclick: () => { VE.cat = k; renderForm(); }}, l))),
    el("div", {class: "veops"}, VE_OPS.filter(o => o.cat === cat).map(o => { const ok = veMeta(c, o.key).installed !== false && veMeta(c, o.key).engines.length;
      return el("button", {type: "button", class: "veop" + (o.key === cur.key ? " on" : "") + (ok ? "" : " off"), title: ok ? "" : howToGet(veMeta(c, o.key)), onclick: () => ok && setv("op", o.key)},
        el("span", {class: "vi"}, ico(o.key, 18)), el("span", {class: "vt"}, el("span", {class: "n"}, o.name), el("span", {class: "d"}, ok ? o.desc : tt("not installed")))); })));
}
function toVedit(f, op) {
  st.tab = "video"; st.vmode = "vedit"; st.editing = true;
  st.forms.vedit.video = [f]; if (op) st.forms.vedit.op = op; VE.cat = null;
  save(); renderAll(); toast(tt("Video opened in the editor."));
}
/* Settings of an earlier job are loaded: take over section and selection */
function veLoaded(p) {
  const v = veVid(); if (!v) return;
  VE.pending = {key: v.token, a: Number(p.start) || 0, len: Number(p.seconds) || 0, auto: p.select_text ? "text" : p.select || null, text: p.select_text || "", still: !!p.static,
    mask: p.mask ? {token: p.mask, url: "/files/" + p.mask.replace(":", "/")} : null, init: p.init ? "/files/" + p.init.replace(":", "/") : null, markT: p.frame_t != null ? Number(p.frame_t) : null};
  VE.key = null; VE.cat = null; st.editing = true;
}
/* Before and after in the finished result: same player, the position stays */
function veCompare(media, j, f, btn) {
  const before = media.dataset.side !== "before", t = media.currentTime, off = Number((j.params || {}).start) || 0, slow = j.args && j.args.slowmo ? Number(j.args.factor) || 1 : 1;
  media.dataset.side = before ? "before" : "after"; media.src = before ? j.before.url : f.url;
  media.addEventListener("loadedmetadata", () => { media.currentTime = before ? off + t / slow : Math.max(0, (t - off) * slow); media.play().catch(() => {}); }, {once: true});
  btn.textContent = before ? tt("View after") : tt("View before"); btn.classList.toggle("pri", before);
}

function veRender(box, force) {
  edUse("video");
  const c = ctx(), vid = (c.v.video || [])[0], sel = veSel(c), caps = (st.meta && st.meta.select) || {}, canSel = !!(st.meta && st.meta.vedit && st.meta.vedit.select);
  const key = "ve:" + (vid ? vid.token : "-") + ":" + c.v.op + ":" + veEngine(c) + ":" + (c.v.engine || "") + ":" + !!VE.manual + ":" + VE.view + ":" + (VE.track ? VE.track.sig || "x" : "") + ":" + canSel;
  if (key === stageKey && !force) return;
  stageKey = key; ro.disconnect();
  const view = el("div", {class: "view"});
  if (!vid) {
    view.append(el("div", {class: "idle"}, el("h1", {html: tt("What should be <em>different</em> in the video?")}), el("p", {}, tt("Drag a video in on the left or click “Edit” on a finished video. Then pick the section here and mark what should change. The original is kept."))));
    box.replaceChildren(view); ro.observe(view); veState = () => {}; return;
  }
  if (VE.key !== vid.token) {
    Object.assign(VE, {key: vid.token, t: 0, markT: null, dur: 0, w: 0, h: 0, a: 0, b: 0, track: null, auto: null, text: "", still: false, view: "edit", frames: {}, manual: false});
    ED.key = vid.token; ED.canvas = null; ED.undo = []; ED.has = false; ED.base = null; ED.grow = 0;
  }
  const pend = VE.pending && VE.pending.key === vid.token ? VE.pending : null; VE.pending = null;
  if (pend) { Object.assign(VE, {auto: pend.auto, text: pend.text, still: pend.still, markT: pend.markT}); if (pend.mask) VE.track = {loaded: true, key: vid.token, mask: pend.mask, preview: null, info: {}}; }

  /* ---- view the checked selection */
  if (VE.view === "track" && VE.track && VE.track.preview && sel !== "none") {
    const pv = el("video", {src: VE.track.preview.url, controls: true, autoplay: true, loop: true, muted: true, playsinline: true});
    const frame = el("div", {class: "frame media"}, pv); view.append(frame);
    pv.addEventListener("loadedmetadata", () => { view._ar = pv.videoWidth / pv.videoHeight; fit(view, view._ar); });
    const i = VE.track.info || {}, miss = i.frames && i.hit != null && i.hit < i.frames;
    const bar = el("div", {class: "edpanel"}, el("div", {class: "ep-head"}, el("b", {}, tt("Selection")),
      el("span", {class: "vechip ok"}, tt("Selection tracked"), i.mean != null && el("b", {}, tt("{0} % of the frame", dec(Math.round(i.mean * 1000) / 10)))),
      miss && el("span", {class: "vechip warn"}, tt("found in {0} of {1} frames", i.hit, i.frames)),
      el("span", {class: "sp"}),
      el("button", {type: "button", class: "act", title: tt("Back to the frame with the marking to change it"), onclick: () => { VE.view = "edit"; renderStage(true); }}, tt("Change marking")),
      el("button", {type: "button", class: "act danger", title: tt("Discards the selection entirely"), onclick: () => { veClearSel(); edClear(); renderGo(); renderStage(true); }}, tt("Discard selection"))));
    const hint = el("div", {class: "edhint"}, tt("Green is the selection as it follows the video. If it sits right everywhere, you can start. If it drifts off, mark the object again in another frame or describe it."));
    box.replaceChildren(view, bar, hint); ro.observe(view); veState = () => {}; return;
  }
  VE.view = "edit";

  /* ---- frame with marking */
  let s = 1, tx = 0, ty = 0, drag = null, last = null, tdrag = null;
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const video = el("video", {src: vid.url, muted: true, playsinline: true, preload: "auto"}); video.draggable = false;
  const zoomer = el("div", {class: "zoomer"}, video), cur = el("div", {class: "brushcur", hidden: true}), wait = el("div", {class: "edwait", hidden: true}, el("i", {}), el("span", {}, ""));
  const back = el("button", {type: "button", class: "veback", hidden: true, onclick: () => seek(VE.markT)}, "");
  const pct = el("button", {type: "button", class: "zpct", title: tt("Reset zoom")}, "100 %");
  const frame = el("div", {class: "frame media editor zoomable"}, zoomer, cur, wait, back);
  const ztools = el("div", {class: "zoomtools"}, el("button", {type: "button", title: tt("Zoom out##view"), onclick: () => zoomAt(s / 1.5, frame.clientWidth / 2, frame.clientHeight / 2)}, "−"), pct, el("button", {type: "button", title: tt("Zoom in##view"), onclick: () => zoomAt(s * 1.5, frame.clientWidth / 2, frame.clientHeight / 2)}, "+"));
  frame.append(ztools);
  pct.onclick = () => { s = 1; tx = ty = 0; apply(); };
  function apply() { const W = frame.clientWidth, H = frame.clientHeight; tx = clamp(tx, W - W * s, 0); ty = clamp(ty, H - H * s, 0); zoomer.style.transform = "translate(" + tx + "px," + ty + "px) scale(" + s + ")"; pct.textContent = Math.round(s * 100) + " %"; }
  function zoomAt(ns, x, y) { ns = clamp(ns, 1, 10); const k = ns / s; tx = x - (x - tx) * k; ty = y - (y - ty) * k; s = ns; apply(); }
  const fpos = e => { const r = frame.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const cpos = e => { const cv = ED.canvas, r = cv.getBoundingClientRect(); return [(e.clientX - r.left) / r.width * cv.width, (e.clientY - r.top) / r.height * cv.height, r.width / cv.width]; };
  const onMark = () => VE.markT == null || !ED.has || Math.abs(VE.t - VE.markT) < 0.021;
  /* Operations that work without a marking show the paint tools only on request (VE.manual) or once something is selected */
  const needSel = sel === "need" || (c.v.op === "remove" && !!c.v.engine && veEngine(c) !== "clean");
  const painting = sel !== "none" && (needSel || VE.manual || !!VE.auto || (ED.has && VE.markT != null) || veTracked() || !!(pend && (pend.init || pend.mask)));
  const busy = msg => { wait.hidden = !msg; wait.lastChild.textContent = msg || ""; ED.busy = !!msg; };

  /* ---- timeline */
  const [sk, ...sr] = vid.token.split(":"), stripUrl = "/strip/" + sk + "/" + sr.join(":").split("/").map(encodeURIComponent).join("/");
  const shadeA = el("i", {class: "sh a"}), shadeB = el("i", {class: "sh b"}), hA = el("i", {class: "h a", title: tt("Start of section")}), hB = el("i", {class: "h b", title: tt("End of section")});
  const head = el("i", {class: "head"}), flag = el("i", {class: "flag", hidden: true, title: tt("The marking is on this frame")});
  /* Filmstrip: the server delivers n frames side by side in the video's aspect ratio. Each gets its own cell and is
     cropped there instead of stretched, otherwise the picture would be distorted as soon as the bar is wider than all frames together. */
  const stripBox = el("div", {class: "vstrip"}), stripImg = new Image();
  const tl = el("div", {class: "vtl"}, stripBox, shadeA, shadeB, hA, hB, flag, head);
  const layStrip = () => {
    const W = tl.clientWidth, H = tl.clientHeight;
    if (!view._ar || !W) return;
    const want = clamp(Math.round(W / (H * view._ar)), 1, 40);                     // this many frames fit side by side without distortion
    if (stripImg._n !== want) { stripImg._n = want; stripImg.src = stripUrl + "?n=" + want; return; }
    const iw = stripImg.naturalWidth, ih = stripImg.naturalHeight;
    if (!iw || !stripImg.complete) return;
    const n = Math.max(1, Math.round(iw / ih / view._ar)), cw = W / n, k = Math.max(H / ih, cw / (iw / n)), tw = iw / n * k;
    if (stripBox.children.length !== n || stripBox._src !== stripImg.src) {
      stripBox._src = stripImg.src;
      stripBox.replaceChildren(...Array.from({length: n}, () => el("i", {style: "background-image:url('" + stripImg.src + "')"})));
    }
    [...stripBox.children].forEach((c, i) => { c.style.backgroundSize = tw * n + "px " + ih * k + "px"; c.style.backgroundPosition = (cw / 2 - (i + 0.5) * tw) + "px center"; });
  };
  stripImg.onload = layStrip; new ResizeObserver(layStrip).observe(tl);
  const playBtn = el("button", {type: "button", class: "act veplay", title: tt("Play section"), onclick: () => { if (video.paused) { if (VE.t >= VE.b - 0.05 || VE.t < VE.a) video.currentTime = VE.a; video.play().catch(() => {}); } else video.pause(); }}, "▶");
  const step = d => el("button", {type: "button", class: "act", title: d < 0 ? tt("Back one frame") : tt("Forward one frame"), onclick: () => { video.pause(); seek(VE.t + d / 24); }}, d < 0 ? "‹" : "›");
  const now = el("span", {class: "vetime"}, dec("0:00.0")), range = el("span", {class: "verange"}, "");
  const tbar = el("div", {class: "vtbar"}, playBtn, step(-1), step(1), now, range);
  const px = t => VE.dur ? clamp(t / VE.dur, 0, 1) * 100 + "%" : "0%";
  function paintTl() {
    shadeA.style.width = px(VE.a); shadeB.style.left = px(VE.b); shadeB.style.width = "calc(100% - " + px(VE.b) + ")"; hA.style.left = px(VE.a); hB.style.left = px(VE.b); head.style.left = px(VE.t);
    flag.hidden = VE.markT == null || !ED.has; flag.style.left = px(VE.markT || 0);
    now.textContent = veTime(VE.t) + " / " + veTime(VE.dur);
    const lim = veLimit(ctx()), len = VE.b - VE.a;
    range.replaceChildren(tt("Section "), el("b", {}, tt("{0} to {1}", veTime(VE.a), veTime(VE.b))), " (" + dec(Math.round(len * 10) / 10) + " s)", VE.dur > lim + 0.05 ? el("em", {}, tt(" · at most {0} s in one pass", dec(lim))) : "");
    if (ED.canvas) ED.canvas.style.visibility = painting && onMark() && video.paused ? "visible" : "hidden";
    back.hidden = !painting || onMark() || !video.paused; if (!back.hidden) back.textContent = tt("Go to marking at {0}", veTime(VE.markT));
    playBtn.textContent = video.paused ? "▶" : "❚❚";
  }
  function seek(t) { t = clamp(t, 0, Math.max(0, VE.dur - 0.02)); VE.t = t; video.currentTime = t; paintTl(); }
  function setRange(a, b, moved) {
    const lim = veLimit(ctx()), min = Math.min(0.5, VE.dur);
    a = clamp(a, 0, Math.max(0, VE.dur - min)); b = clamp(b, a + min, VE.dur);
    if (b - a > lim) { if (moved === "a") b = a + lim; else a = b - lim; }
    if (Math.abs(a - VE.a) > 0.001 || Math.abs(b - VE.b) > 0.001) { VE.a = a; VE.b = b; st.forms.vedit.start = a; st.forms.vedit.seconds = b - a; if (VE.track && !veTracked()) VE.track = null; }
    paintTl();
  }
  const tpos = e => { const r = tl.getBoundingClientRect(); return clamp((e.clientX - r.left) / r.width, 0, 1) * VE.dur; };
  tl.addEventListener("pointerdown", e => { if (!VE.dur) return; tl.setPointerCapture(e.pointerId); video.pause();
    tdrag = e.target === hA ? "a" : e.target === hB ? "b" : "seek"; if (tdrag === "seek") seek(tpos(e)); });
  tl.addEventListener("pointermove", e => { if (!tdrag) return; const t = tpos(e); if (tdrag === "seek") seek(t); else { tdrag === "a" ? setRange(t, VE.b, "a") : setRange(VE.a, t, "b"); seek(tdrag === "a" ? VE.a : Math.max(VE.a, VE.b - 0.04)); } });
  const tup = () => { if (tdrag && tdrag !== "seek") { save(); renderGo(); } tdrag = null; };
  tl.addEventListener("pointerup", tup); tl.addEventListener("pointercancel", tup);
  video.addEventListener("timeupdate", () => { if (video.paused) return; VE.t = video.currentTime; if (VE.t >= VE.b) { video.pause(); VE.t = VE.b; } paintTl(); });
  video.addEventListener("pause", paintTl); video.addEventListener("play", paintTl);

  /* ---- painting, clicking, zooming */
  async function frameToken() {
    const k = VE.t.toFixed(3); if (!VE.frames[k]) VE.frames[k] = (await api("/api/studio/frame", {token: vid.token, t: VE.t})).token;
    return VE.frames[k];
  }
  async function pick(pt) {
    if (ED.busy || !ED.canvas) return;
    busy(tt("Looking for the object"));
    try { const r = await api("/api/select", {image: await frameToken(), what: "object", points: [pt]});
      const hit = await edAddMask(r.url); if (hit === false) toast(tt("No object was detected at this spot."), true); else if (hit) { VE.markT = VE.t; veChanged(); } }
    catch (e) { toast(e.message, true); }
    busy("");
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
    if (e.target.closest(".zoomtools, .veback, .edrail") || !ED.canvas || ED.busy) return;
    frame.setPointerCapture(e.pointerId);
    if (e.button > 0 || ED.space || !painting) { drag = "pan"; last = fpos(e); frame.classList.add("panning"); return; }
    video.pause();
    if (!onMark()) { toast(tt("The marking is on the frame at {0}. Jump there or clear it to mark again here.", veTime(VE.markT)), true); return; }
    const p = cpos(e);
    if (ED.tool === "pick") { const k = video.videoWidth / ED.canvas.width; pick([Math.round(p[0] * k), Math.round(p[1] * k)]); return; }
    drag = "paint"; frame.classList.add("painting"); edSnap(); last = p; VE.markT = VE.t; stroke(null, p);
  });
  frame.addEventListener("pointermove", e => {
    if (!ED.canvas) return;
    if (drag === "pan") { const p = fpos(e); tx += p[0] - last[0]; ty += p[1] - last[1]; last = p; apply(); return; }
    const p = cpos(e);
    if (!drag && e.target.closest(".edrail, .zoomtools")) { cur.hidden = true; return; }
    if (painting && ED.tool !== "pick" && e.pointerType !== "touch") { const [fx, fy] = fpos(e), d = ED.size * p[2]; cur.hidden = false; cur.style.width = cur.style.height = d + "px"; cur.style.left = fx - d / 2 + "px"; cur.style.top = fy - d / 2 + "px"; }
    if (drag === "paint") { stroke(last, p); last = p; }
  });
  const up = () => { if (drag === "paint") { edCheck(); veChanged(); } drag = null; frame.classList.remove("panning", "painting"); };
  frame.addEventListener("pointerup", up); frame.addEventListener("pointercancel", up); frame.addEventListener("pointerleave", () => { cur.hidden = true; });

  /* ---- tools: bar at the edge of the frame, below it the "Selection" box */
  const o = veOp(c), verb = {replace: tt("replaced"), remove: tt("removed"), background: tt("regenerated"), edit: tt("changed"), restyle: tt("shown in the new style"), matte: tt("cut out"), screen: tt("filled")}[o.key] || tt("edited");
  const sizeIn = el("input", {type: "range", min: 8, max: 400, step: 2, title: tt("Brush size"), oninput: e => { ED.size = Number(e.target.value); }}); sizeIn.value = ED.size; fillRange(sizeIn);
  const sizeBox = el("label", {class: "edsize"}, tt("Brush"), sizeIn); sizeBox.hidden = ED.tool === "pick";
  const setTool = t => { ED.tool = t; frame.querySelectorAll(".edrail [data-tool]").forEach(b => b.classList.toggle("on", b.dataset.tool === t)); frame.dataset.tool = t; cur.hidden = true; sizeBox.hidden = t === "pick"; };
  const growVal = el("span", {class: "val"}, "±0"), growIn = el("input", {type: "range", min: -40, max: 40, step: 1, title: tt("To the right the marking grows on all sides, to the left it shrinks.")});
  const growPx = () => ED.canvas ? Number(growIn.value) / 1000 * Math.max(ED.canvas.width, ED.canvas.height) : 0;
  const growShow = () => { const v = Math.round(growPx() * (ED.canvas ? video.videoWidth / ED.canvas.width : 1)); growVal.textContent = v ? (v > 0 ? "+" : "−") + Math.abs(v) + " px" : "±0"; };
  growIn.value = ED.base && ED.canvas ? Math.round(ED.grow * 1000 / Math.max(ED.canvas.width, ED.canvas.height)) : 0; ED.growEl = growIn;
  fillRange(growIn);
  growIn.addEventListener("input", () => { if (!ED.canvas || !ED.has && !ED.base || !onMark()) { growIn.value = 0; return; } edGrow(growPx()); growShow(); veChanged(); });
  growIn.addEventListener("sync", growShow);
  const findIn = el("input", {type: "text", class: "vefind", placeholder: o.key === "remove" ? tt("describe: dog, dog shadow") : tt("describe: the blue umbrella"), spellcheck: "false",
    title: tt("Name an object in English. It is searched for and tracked through the whole section, even if it only enters the frame later. Several with commas, shadows too: bicycle, bicycle shadow."),
    onkeydown: e => { if (e.key === "Enter") { e.preventDefault(); find(); } }}); findIn.value = VE.text;
  const autoSel = kind => { if (VE.busy) return; if (kind === "text") { const t = findIn.value.trim(); if (!t) { findIn.focus(); return; } VE.text = t; } VE.auto = kind; VE.track = null; VE.rev++; veTrack(); };
  const find = () => autoSel("text");
  const stillSeg = el("div", {class: "seg", title: tt("Follows the object: the marking moves with what you marked. Stays in place: the area sits at the same spot in every frame, good for a logo, a spot on the lens or a fixed part of the picture.")},
    [[false, tt("Follows the object")], [true, tt("Stays in place")]].map(([k, l]) => el("button", {type: "button", class: VE.still === k ? "on" : "", onclick: e => { VE.still = k; stillSeg.querySelectorAll("button").forEach(b => b.classList.toggle("on", b === e.currentTarget)); veChanged(true); }}, l)));
  const stateChip = el("span", {class: "vechip"}), checkBtn = el("button", {type: "button", class: "act pri", title: tt("Tracks the selection through the whole section and shows it as a video. This lets you see before rendering whether it sits right everywhere. Needs the GPU briefly."), onclick: () => veTrack()}, tt("Check selection"));
  const showBtn = el("button", {type: "button", class: "act", title: tt("Shows the video with the tracked selection again"), onclick: () => { VE.view = "track"; renderStage(true); }}, tt("View tracked selection"));
  if (painting) frame.append(edRail([
    {tool: "brush", icon: "brush", label: tt("Brush"), title: tt("Paint over what should change in the paused frame"), on: ED.tool === "brush", fn: () => setTool("brush")},
    {tool: "erase", icon: "erase", label: tt("Eraser"), title: tt("Remove marking again"), on: ED.tool === "erase", fn: () => setTool("erase")},
    caps.sam && {tool: "pick", icon: "pick", label: tt("Click object"), title: tt("Click a person or an object: the selection snaps exactly onto it. Further clicks add more objects."), on: ED.tool === "pick", fn: () => setTool("pick")},
    "-",
    {icon: "undo", label: tt("Undo"), title: tt("Takes back the last step"), fn: () => { edUndo(); veChanged(); }},
    {icon: "invert", label: tt("Invert"), title: tt("Swaps marked and unmarked"), fn: () => { if (onMark()) { edInvert(); VE.markT = VE.t; veChanged(); } }},
    {icon: "trash", label: tt("Clear"), danger: true, title: tt("Removes the whole selection"), fn: () => { veClearSel(); edClear(); veChanged(); }}]));
  let panel = null;
  if (sel !== "none" && !painting) {
    /* The operation works without a marking: just say what applies then, and offer marking */
    const [title, text] = o.key === "screen" ? [tt("The green area is detected automatically"), tt("If the area is not green, mark it yourself. It is then tracked through the video.")]
      : o.key === "matte" ? [tt("The subject is detected automatically"), tt("You can instead mark yourself what gets cut out.")]
      : sel === "auto" ? [tt("The background is detected automatically"), tt("You can instead mark yourself what should be created anew.")]
      : o.key === "remove" ? [tt("Without a marking, the scene is cleared"), tt("People, vehicles and everything that moves disappear. To remove only one particular thing, mark it.")]
      : [tt("The change applies to the whole frame"), tt("To change only one area, mark it.")];
    panel = el("div", {class: "edpanel slim"}, ico(o.key === "screen" ? "screen" : sel === "auto" ? (o.auto === "subject" ? "person" : "scene") : "whole", 20), el("div", {class: "ep-t"}, el("b", {}, title), el("span", {}, text)),
      sel === "auto" && o.key !== "screen" && checkBtn, el("button", {type: "button", class: "act", title: tt("Shows brush and automatic selection"), onclick: () => { VE.manual = true; if (ED.tool === "erase") ED.tool = "brush"; renderStage(true); }}, o.key === "remove" ? tt("Mark something specific") : tt("Mark it yourself")));
  } else if (painting) {
    const auto = (kind, icon, label, title) => el("button", {type: "button", class: "act", title, onclick: () => autoSel(kind)}, ico(icon, 15), label);
    panel = el("div", {class: "edpanel"},
      el("div", {class: "ep-head"}, el("b", {}, tt("Selection")), stateChip, el("span", {class: "sp"}),
        !needSel && el("button", {type: "button", class: "act", title: tt("Discards the marking, the operation then runs without one again"), onclick: () => { veClearSel(); edClear(); VE.manual = false; veChanged(); renderStage(true); }}, tt("No marking")),
        showBtn, checkBtn),
      edRow(tt("By hand"), sizeBox, el("label", {class: "edsize grow"}, tt("Edge"), growIn, growVal), stillSeg),
      canSel && edRow(tt("Automatic"), auto("subject", "person", tt("Subject"), tt("Detects the main subject in every frame automatically")), auto("background", "scene", tt("Background"), tt("Detects everything except the main subject in every frame")),
        el("div", {class: "vefindbox"}, findIn, el("button", {type: "button", class: "act", title: tt("Searches the whole section for the described object"), onclick: find}, ico("search", 15), tt("Find")))));
  }
  const hint = el("div", {class: "edhint"}, !painting ? tt("Use the two handles on the timeline to pick the section to be edited. The original is kept, the result is a new video.")
    : tt("What you mark in green is {0}, everything else stays the original frame for frame. Pause the video on a frame where the object is clearly visible and mark it there: the selection follows it through the section. The mouse wheel zooms, hold the space bar to pan the picture.", verb));
  veState = () => {
    if (sel === "none") return;
    const tracked = veTracked(), paint = ED.has && VE.markT != null;
    stateChip.className = "vechip" + (tracked ? " ok" : VE.auto || paint ? " on" : "");
    stateChip.textContent = VE.busy ? VE.busy : tracked ? tt("Selection checked") : VE.auto === "text" ? tt("Selection: “{0}”", VE.text) : VE.auto === "subject" ? tt("Selection: subject") : VE.auto === "background" ? tt("Selection: background") : paint ? tt("Marked on the frame at {0}", veTime(VE.markT)) : needSel ? tt("Nothing marked yet") : sel === "auto" ? (o.auto === "subject" ? tt("Subject is detected automatically") : tt("Background is detected automatically")) : sel === "opt" ? (o.key === "remove" ? tt("No marking: scene gets cleared") : tt("No marking: whole frame")) : tt("Nothing marked yet");
    stateChip.title = stateChip.textContent;
    checkBtn.disabled = !!VE.busy || !(VE.auto || paint || sel === "auto"); showBtn.hidden = !(tracked && VE.track.preview);
    stillSeg.hidden = !!VE.auto || !paint; busy(VE.busy);
    paintTl();
  };
  if (sel === "auto") checkBtn.onclick = () => { if (!VE.auto && !(ED.has && VE.markT != null)) { VE.auto = o.auto || "background"; VE.rev++; } veTrack(); };
  view.append(frame); box.replaceChildren(...[view, tl, tbar, panel, hint].filter(Boolean)); frame.dataset.tool = painting ? ED.tool : "pan";
  const ready = () => {
    const w = video.videoWidth, h = video.videoHeight, k = Math.min(1, 1280 / Math.max(w, h));
    if (!w) return;
    if (!ED.canvas) { ED.canvas = document.createElement("canvas"); ED.canvas.width = Math.round(w * k); ED.canvas.height = Math.round(h * k); }
    ED.canvas.className = "maskcv"; zoomer.append(ED.canvas);
    const first = !VE.dur; VE.dur = video.duration || 0; VE.w = w; VE.h = h;
    if (c.v.op === "outpaint") renderForm();          // now it is known on which sides there can be new area
    const lim = veLimit(ctx());
    if (pend) { VE.a = clamp(pend.a, 0, VE.dur); VE.b = clamp(pend.len ? VE.a + pend.len : VE.dur, VE.a, VE.dur); }
    else if (first || VE.b <= VE.a) { VE.a = 0; VE.b = VE.dur; }
    setRange(VE.a, Math.min(VE.b, VE.a + lim), "a");
    view._ar = w / h; fit(view, w / h); ro.observe(view); apply(); layStrip();
    if (pend && pend.init && !pend.mask) edAddMask(pend.init).then(hit => { if (hit === null) return; VE.markT = pend.markT || 0; veChanged(true); seek(VE.markT); }).catch(() => {});
    seek(VE.markT != null && ED.has ? VE.markT : clamp(VE.t, VE.a, VE.b));
    edCheck(); growShow(); veState();
  };
  if (video.readyState >= 1) ready(); else video.addEventListener("loadedmetadata", ready, {once: true});
  video.addEventListener("error", () => toast(tt("The video cannot be played in the browser. Editing still works, just without marking in the frame."), true), {once: true});
}
