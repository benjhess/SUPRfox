"use strict";
/* ---------------------------------------------------------------- Picker components
   Icons, the picker sheet (overlay), the model picker, the engine list and the toolbar at the image edge of the editors.
   This file loads before vedit.js and app.js and uses their helpers (el, st, setv, lab ...) only at runtime. */
const ICO = {
  /* Tools */
  brush: '<path d="M10.8 2.5 13.5 5.2 7.2 11.5 4.5 8.8z"/><path d="M4.5 8.8c-1.5.3-2.1 1.300-2.200 2.500-.1.9-.3 1.500-.8 2 2.300.4 4.900-.3 5.700-1.800"/>',
  erase: '<path d="m9.5 2.6 3.9 3.9-6.300 6.300H4.300L2.300 10.800a1 1 0 0 1 0-1.400z"/><path d="M5.900 6.200 9.800 10.100M7.100 12.800h6.500"/>',
  pick: '<path d="M3 2.600 12.400 6.400 8.500 8 7 12z"/><path d="m9.200 9.200 3.600 3.600"/>',
  undo: '<path d="M5.400 3.200 2.600 6l2.800 2.800"/><path d="M2.800 6h6.400a3.600 3.600 0 0 1 0 7.200H6.400"/>',
  invert: '<circle cx="8" cy="8" r="5.600"/><path d="M8 2.400v11.200a5.600 5.600 0 0 0 0-11.200z" fill="currentColor"/>',
  trash: '<path d="M2.800 4.400h10.400M6.300 4.400V2.900h3.400v1.500M4.200 4.400l.6 8.100a1 1 0 0 0 1 .9h4.400a1 1 0 0 0 1-.9l.6-8.100M6.700 7v3.800M9.300 7v3.800"/>',
  chev: '<path d="m4 6 4 4 4-4"/>',
  check: '<path d="m3.200 8.400 3.100 3.100 6.500-7"/>',
  person: '<circle cx="8" cy="5.200" r="2.400"/><path d="M3.200 13.600c.4-3 2.300-4.600 4.800-4.600s4.400 1.600 4.800 4.600"/>',
  scene: '<rect x="2" y="3" width="12" height="10" rx="1.800"/><circle cx="5.700" cy="6.400" r="1.100"/><path d="m2.700 11.500 3.100-2.900 2.300 2.100 2.100-2 3.100 2.900"/>',
  search: '<circle cx="7" cy="7" r="4.200"/><path d="m10.200 10.200 3.400 3.400"/>',
  eye: '<path d="M1.800 8c1.700-2.900 3.800-4.300 6.200-4.300s4.500 1.400 6.200 4.300c-1.700 2.900-3.800 4.300-6.200 4.300S3.500 10.900 1.800 8z"/><circle cx="8" cy="8" r="1.900"/>',
  whole: '<rect x="2.200" y="3.200" width="11.600" height="9.600" rx="1.800"/><path d="M5 6.200h6M5 8h6M5 9.800h3.600"/>',
  /* Video editing operations */
  replace: '<path d="M2.500 5.500h9.200M9.200 3l2.500 2.500L9.200 8M13.500 10.500H4.300M6.800 8l-2.500 2.500L6.800 13"/>',
  remove: '<rect x="2.500" y="2.500" width="11" height="11" rx="2.200" stroke-dasharray="2.400 2"/><path d="m6.100 6.100 3.800 3.800M9.900 6.100l-3.800 3.800"/>',
  background: '<rect x="2" y="2.800" width="12" height="10.400" rx="1.800"/><circle cx="8" cy="6.900" r="1.700"/><path d="M4.800 13.200c.3-2 1.600-3.100 3.200-3.100s2.900 1.100 3.200 3.100"/>',
  edit: '<path d="m2.600 13.400 7-7"/><path d="M11.600 2.200v2.400M10.400 3.400h2.400M13.200 7.200v1.800M12.300 8.100h1.800M6.400 2.600v1.600M5.600 3.400h1.600"/>',
  swap: '<circle cx="5.200" cy="5" r="1.900"/><path d="M1.800 12.800c.3-2.200 1.600-3.500 3.400-3.500 1 0 1.800.4 2.400 1"/><circle cx="11" cy="6.600" r="1.700"/><path d="M8.200 13c.3-1.900 1.300-3 2.800-3s2.500 1.100 2.800 3"/>',
  restyle: '<path d="M8 2.200a5.800 5.800 0 1 0 0 11.600c.9 0 1.300-.5 1.300-1.100 0-.9-.9-1-.9-1.900 0-.7.6-1.200 1.400-1.200h1.400a2.600 2.600 0 0 0 2.600-2.600C13.800 4.400 11.200 2.200 8 2.200z"/><circle cx="5.300" cy="7" r=".7" fill="currentColor"/><circle cx="7.400" cy="4.700" r=".7" fill="currentColor"/><circle cx="10.300" cy="5.300" r=".7" fill="currentColor"/>',
  night: '<path d="M12.900 9.600A5.400 5.400 0 0 1 6.400 3.100a5.400 5.400 0 1 0 6.500 6.500z"/><path d="M11.600 2.300v2M10.600 3.300h2"/>',
  angle: '<rect x="2" y="5.600" width="8" height="6.400" rx="1.400"/><path d="m10 8 3.600-1.900v5.400L10 9.600"/><path d="M3.400 3.600c1.600-1.100 3.600-1.100 5.200 0M8.800 2l-.1 1.700L7 3.600"/>',
  outpaint: '<rect x="5.200" y="5.200" width="5.600" height="5.600" rx="1"/><path d="M2.400 5V2.400H5M11 2.400h2.600V5M13.600 11v2.600H11M5 13.600H2.400V11"/>',
  foley: '<path d="M2.400 6.300h2.200l3-2.500v8.400l-3-2.500H2.400z"/><path d="M10 6.100a2.700 2.700 0 0 1 0 3.800M11.800 4.300a5.200 5.200 0 0 1 0 7.400"/>',
  lipsync: '<path d="M2 8c1.300-2.100 2.800-3.200 4.300-3.200.7 0 1.200.3 1.700.7.5-.4 1-.7 1.700-.7 1.500 0 3 1.100 4.300 3.200-1.700 2.300-3.700 3.500-6 3.500S3.700 10.300 2 8z"/><path d="M2 8h12"/>',
  screen: '<rect x="4.600" y="1.800" width="6.800" height="12.400" rx="1.600"/><path d="M6.300 5.200h3.400v5.400H6.300z" fill="currentColor" stroke="none" opacity=".55"/><path d="M7.300 12.300h1.400"/>',
  matte: '<path d="M8 2 13.600 5 8 8 2.400 5z"/><path d="m2.400 8 5.600 3 5.600-3M2.400 11 8 14l5.600-3"/>',
  upscale: '<path d="M9.200 2.400h4.400v4.400M13.600 2.400 8.600 7.400M6.800 13.600H2.400V9.200M2.400 13.600l5-5"/>',
  interpolate: '<rect x="1.800" y="4" width="4.800" height="8" rx="1"/><rect x="9.400" y="4" width="4.800" height="8" rx="1"/><path d="M8 4.600v1.200M8 7.400v1.200M8 10.200v1.200"/>',
  deflicker: '<path d="M1.800 8h2.100l1.300-3.600 2 7.200L8.700 6l1 2h4.500"/>',
};
const ico = (name, size) => el("i", {class: "ico", html: '<svg viewBox="0 0 16 16" width="' + (size || 16) + '" height="' + (size || 16) + '" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + (ICO[name] || "") + "</svg>"});

/* ---------------------------------------------------------------- Picker sheet: an overlay for long lists (models) */
let SHEET = null;
function sheetClose() { if (SHEET) { window.removeEventListener("keydown", SHEET.key, true); SHEET.root.remove(); SHEET = null; } }
function sheet(title, sub, build) {
  sheetClose(); closePop();
  const body = el("div", {class: "sh-body"});
  const root = el("div", {class: "sheet", onpointerdown: e => { if (e.target === root) sheetClose(); }},
    el("div", {class: "sh-card", role: "dialog", "aria-label": title},
      el("div", {class: "sh-head"}, el("div", {class: "sh-title"}, el("b", {}, title), sub && el("small", {}, sub)),
        el("button", {type: "button", class: "sh-x", title: tt("Close (Esc)"), onclick: sheetClose}, "×")),
      body));
  const key = e => { if (e.key === "Escape") { e.stopPropagation(); sheetClose(); } };
  window.addEventListener("keydown", key, true);
  SHEET = {root, key, body}; document.body.append(root); build(body);
}

/* ---------------------------------------------------------------- Model picker
   Long lists (image models) show only the selected model, its variants and the recently used ones in the form.
   A click on the card opens the overview of all models, sorted by family and filterable. */
const MODEL_FILTERS = [["all", tt("All")], ["here", tt("Installed")], ["foto", tt("Photo")], ["design", tt("Lettering and design")], ["refs", tt("Reads references")], ["fast", tt("Fast")], ["unc", tt("Uncensored")], ["free", tt("Free to use")]];
const modelFam = m => m.family || m.key;
function modelTags(m) {
  const t = new Set((MODEL_FAMILY[modelFam(m)] || [])[2] || []);
  if (m.installed) t.add("here");
  if (m.uncensored) t.add("unc");
  if (m.steps && m.steps <= 12) t.add("fast");
  if (m.free) t.add("free");
  if (m.max_refs && !(m.ref_modes || []).length && m.ref_token !== "style") t.add("refs");
  return t;
}
function modelVariant(m) {
  if (m.key === "krea") return "Turbo";
  const fam = modelFam(m), rest = m.key.startsWith(fam) ? m.key.slice(fam.length).replace(/^-/, "") : m.key;
  return ({"": "Standard", base: "Base", turbo: "Turbo", raw: "Raw", uncensored: tt("Uncensored"), "uncensored-turbo": tt("Uncensored Turbo"), "turbo-uncensored": tt("Uncensored Turbo"), swap: tt("Person swap")})[rest] || m.tag || m.name;
}
function modelFacts(m) {
  const out = [];
  if (m.steps) out.push(tt("{0} steps", m.steps));
  if (m.max_refs != null) out.push(m.max_refs ? tt("up to {0} references", m.max_refs) : tt("no references"));
  return out;
}
/* What to do about a model that is not there: the pack that brings it, otherwise the names of the missing files. */
function howToGet(m) {
  if (m && m.pack) return tt("Not installed. Get it on the GPU machine with: manage.py models add {0}", m.pack);
  return m && (m.missing || []).length ? tt("Not installed: {0}", m.missing.map(say).join(", ")) : tt("Model is not installed");
}
function modelField(f, c, wrap, v) {
  const md = mode(), list = c.meta[LIST[md]] || [], cur = list.find(m => m.key === v) || list[0];
  if (list.length <= 6 || !cur) return false;            // short lists (video, music, upscalers) stay as cards in the form
  const sibs = list.filter(m => modelFam(m) === modelFam(cur));
  const recent = ((st.recent || {})[md] || []).map(k => list.find(m => m.key === k)).filter(m => m && m.installed && modelFam(m) !== modelFam(cur)).slice(0, 3);
  const fam = MODEL_FAMILY[modelFam(cur)] || [cur.name];
  wrap.append(lab(f, c), el("button", {type: "button", class: "mpick" + (cur.installed ? "" : " off"), title: tt("View all models and switch"), onclick: () => modelSheet(list, cur)},
    el("span", {class: "mp-top"}, el("b", {}, cur.name), el("span", {class: "mp-tag"}, cur.installed ? cur.tag : tt("not installed")), cur.uncensored && el("span", {class: "u"}, "18+")),
    el("span", {class: "mp-d"}, cur.desc),
    el("span", {class: "mp-f"}, [...modelFacts(cur), cur.license].filter(Boolean).join(" · ")),
    el("span", {class: "mp-go"}, tt("All {0} models", list.length), ico("chev", 12))));
  if (sibs.length > 1) wrap.append(el("div", {class: "mvar"}, el("span", {class: "mlab"}, tt("Variant")), el("div", {class: "chips sm"},
    sibs.map(m => el("button", {type: "button", class: (m.key === cur.key ? "on" : "") + (m.installed ? "" : " off"), title: m.installed ? m.desc : howToGet(m), onclick: () => m.installed && m.key !== cur.key && setv("model", m.key)},
      modelVariant(m), m.uncensored && el("small", {}, "18+"))))));
  if (recent.length) wrap.append(el("div", {class: "mvar"}, el("span", {class: "mlab"}, tt("Recent")), el("div", {class: "chips sm"},
    recent.map(m => el("button", {type: "button", title: m.desc, onclick: () => setv("model", m.key)}, m.name)))));
  wrap.dataset.fam = fam[0];
  return true;
}
function modelSheet(list, cur) {
  let filt = "all", q = "";
  sheet(tt("Choose a model"), tt("{0} models, sorted by family. When you switch, the GPU machine loads the new model automatically.", list.length), body => {
    const grid = el("div", {class: "mfam-grid"}), fbar = el("div", {class: "chips sm"});
    const tags = MODEL_FILTERS.filter(([k]) => k === "all" || (list.some(m => modelTags(m).has(k)) && !list.every(m => modelTags(m).has(k))));
    const search = el("input", {type: "search", class: "sh-search", placeholder: tt("Search ..."), spellcheck: "false", oninput: e => { q = e.target.value.trim().toLowerCase(); paint(); }});
    function paint() {
      fbar.replaceChildren(...tags.map(([k, l]) => el("button", {type: "button", class: filt === k ? "on" : "", onclick: () => { filt = k; paint(); }}, l)));
      const fams = [];
      for (const m of list) { let g = fams.find(x => x.key === modelFam(m)); if (!g) fams.push(g = {key: modelFam(m), items: []}); g.items.push(m); }
      fams.sort((a, b) => b.items.some(m => m.installed) - a.items.some(m => m.installed));       // what can be used right away comes first
      const show = m => (filt === "all" || modelTags(m).has(filt)) && (!q || [m.name, m.tag, m.desc, (MODEL_FAMILY[modelFam(m)] || [""])[0], (MODEL_FAMILY[modelFam(m)] || ["", ""])[1]].join(" ").toLowerCase().includes(q));
      const cards = fams.map(g => {
        const items = g.items.filter(show), info = MODEL_FAMILY[g.key] || [g.items[0].name, ""];
        if (!items.length) return null;
        return el("div", {class: "mfam" + (modelFam(cur) === g.key ? " cur" : "")}, el("div", {class: "mfam-h"}, el("b", {}, info[0]), el("span", {}, info[1])),
          items.map(m => el("button", {type: "button", class: "mrow" + (m.key === cur.key ? " on" : "") + (m.installed ? "" : " off"), title: m.installed ? tt("License: {0}", m.license) : howToGet(m),
            onclick: () => { if (!m.installed) return; sheetClose(); if (m.key !== cur.key) setv("model", m.key); }},
            el("span", {class: "mr-n"}, el("i", {class: "radio"}), el("b", {}, modelVariant(m)), m.uncensored && el("span", {class: "u"}, "18+"), el("em", {}, modelFacts(m).join(" · "))),
            el("span", {class: "mr-d"}, m.desc), !m.installed && el("span", {class: "mr-d get"}, howToGet(m)))));
      }).filter(Boolean);
      grid.replaceChildren(...(cards.length ? cards : [el("div", {class: "sh-empty"}, tt("No model matches this selection."))]));
    }
    body.append(el("div", {class: "sh-tools"}, fbar, search), grid); paint();
  });
}

/* ---------------------------------------------------------------- Engine (video editing)
   Collapsed, only the selected engine is shown. Expanded, each row shows what the engine can do and roughly how long it takes. */
function enginesField(f, c, wrap) {
  const o = veOp(c), m = veMeta(c), names = (c.meta.vedit || {}).engines || [], list = m.engines.filter(k => veEngineOk(c, k));
  const cur = c.v.engine && list.includes(c.v.engine) ? c.v.engine : "", key = "vedit.engine", open = !!st.open[key];
  const info = k => Object.assign([], VE_ENGINE_INFO[k] || [], ((VE_ENGINE_BY_OP[o.key] || {})[k]) || {});
  const nm = k => info(k)[0] || ((names.find(e => e.key === k) || {}).name || k);
  const autoText = VE_AUTO_HELP[o.key] && VE_AUTO_HELP[o.key]((...e) => e.every(k => list.includes(k)), nm, m.engine), autoEm = autoText ? tt("picks for you") : tt("uses {0}", nm(m.engine));
  const head = el("button", {type: "button", class: "ehead" + (open ? " open" : ""), title: tt("Show all engines for this operation"), onclick: () => { st.open[key] = !open; save(); FORM ? gsInsp() : renderForm(); }},
    el("b", {}, cur ? nm(cur) : tt("Automatic")), el("em", {}, cur ? info(cur)[2] || "" : autoEm), el("span", {class: "eh-n"}, tt("{0} to choose from", list.length)), ico("chev", 12));
  wrap.append(lab(f, c), head);
  if (!open) return;
  const row = (k, auto) => { const i = auto ? [] : info(k), on = auto ? !cur : cur === k;
    return el("button", {type: "button", class: "erow" + (on ? " on" : ""), onclick: () => { st.open[key] = false; if (on) { save(); renderForm(); } else setv("engine", auto ? "" : k); }},
      el("span", {class: "er-n"}, el("i", {class: "radio"}), el("b", {}, auto ? tt("Automatic") : nm(k)), !auto && k === m.engine && el("span", {class: "er-rec"}, tt("Default")), el("em", {}, auto ? autoEm : i[2] || "")),
      el("span", {class: "er-d"}, auto ? autoText || tt("The engine that did best in testing.") : i[1] || "")); };
  wrap.append(el("div", {class: "elist"}, row("", true), list.map(k => row(k, false))));
}

/* ---------------------------------------------------------------- Toolbar at the image edge (image editor and video editor) */
function edRail(items) {
  return el("div", {class: "edrail"}, items.filter(Boolean).map(it => it === "-" ? el("i", {class: "sep"})
    : el("button", {type: "button", "data-tool": it.tool || null, class: (it.on ? "on" : "") + (it.danger ? " danger" : ""), title: it.title, "aria-label": it.label, onclick: it.fn}, ico(it.icon, 17), el("span", {}, it.label))));
}
/* A labeled row in the selection box below the image */
const edRow = (label, ...kids) => el("div", {class: "edrow"}, el("span", {class: "edrow-l"}, label), el("div", {class: "edrow-b"}, ...kids));

/* ---------------------------------------------------------------- Camera sketch (video editing, camera angle)
   Top view: the subject at the top, below it the arc the camera moves on. Gray is the original camera, green the new one. */
function orbitField(f, c, wrap) {
  const W = 288, H = 128, cx = W / 2, cy = 26, R = 82;
  const pt = (a, r) => { const t = a * Math.PI / 180; return [cx + (r || R) * Math.sin(t), cy + (r || R) * Math.cos(t)]; };
  const box = el("div", {class: "orbit"});
  const cam = (a, cls) => { const [x, y] = pt(a); return '<g class="' + cls + '" transform="translate(' + x.toFixed(1) + " " + y.toFixed(1) + ") rotate(" + (-a).toFixed(1) + ')"><path d="M0 -14V-' + (R - 12) + '" class="ray"/><rect x="-8" y="-6" width="16" height="12" rx="3"/><path d="M-4 -6l1.500-4h5l1.500 4z"/></g>'; };
  box._paint = () => {
    const v = vals(), n = (k, d) => { const x = Number(v[k]); return Number.isFinite(x) && v[k] !== "" && v[k] != null ? x : d; };
    const a0 = n("azimuth", 30), e0 = n("elevation", 0), mv = !!v.move, a1 = n("azimuth_end", -30), e1 = n("elevation_end", 0);
    const arc = (a, b) => { const [x1, y1] = pt(a), [x2, y2] = pt(b); return "M" + x1.toFixed(1) + " " + y1.toFixed(1) + "A" + R + " " + R + " 0 0 " + (b < a ? 1 : 0) + " " + x2.toFixed(1) + " " + y2.toFixed(1); };
    const side = a => a === 0 ? tt("centered") : tt("{0}° {1}", Math.abs(a), a > 0 ? tt("right") : tt("left")), high = e => e === 0 ? "" : ", " + Math.abs(e) + "° " + (e > 0 ? tt("higher") : tt("lower"));
    box.innerHTML = '<svg viewBox="0 0 ' + W + " " + H + '" aria-hidden="true"><path class="track" d="' + arc(-60, 60) + '"/>'
      + (mv ? '<path class="way" d="' + arc(a0, a1) + '"/>' : "") + cam(0, "c0") + (mv ? cam(a1, "c2") : "") + cam(a0, "c1")
      + '<circle class="subj" cx="' + cx + '" cy="' + cy + '" r="7"/></svg>'
      + '<div class="orbit-t">' + (mv ? tt("<b>Move</b> from {0}{1} to {2}{3}", side(a0), high(e0), side(a1), high(e1)) : tt("<b>New camera</b> {0}{1}", side(a0), high(e0))) + "</div>";
  };
  box._paint(); wrap.append(box);
}
document.addEventListener("input", () => { const o = document.querySelector(".orbit"); if (o && o._paint) o._paint(); });

/* Sliders outside the form fields (brush, edge): the green fill follows the handle */
function fillRange(r) {
  const paint = () => r.style.setProperty("--fill", ((Number(r.value) - Number(r.min)) / (Number(r.max) - Number(r.min)) * 100) + "%");
  r.addEventListener("input", paint); r.addEventListener("sync", paint); paint(); return r;
}
