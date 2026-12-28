/* "Speech" tab: text to speech with Fish Audio Drama 3. Voice list (clips with transcript), cast of speakers and the stage direction buttons.
   Uses el, api, toast, upload, st, setv, vals, renderForm, renderGo from app.js. */
const V = {list: [], loaded: false, timer: 0, key: "", open: {}, adding: 0, audio: null, playing: ""};

/* Stage directions for Drama 3. The instructions are free-form English, the buttons are only shortcuts for the most common ones.
   kind: point = right at the cursor, line = at the start of the line, wrap = around the selected words */
const SPEECH_CUES = [
  {label: tt("Sound"), kind: "point", items: [[tt("Laugh"), "[laughs]"], [tt("Giggle"), "[chuckles]"], [tt("Sigh"), "[sighs]"], [tt("Gasp"), "[gasps]"], [tt("Clear throat"), "[clears throat]"], ["Pause", "[pause]"]]},
  {label: tt("Tone of the line"), kind: "line", items: [[tt("Whisper"), "[whispering]"], [tt("Excited"), "[with bright eager excitement]"], [tt("Sad"), "[sad, close to tears]"], [tt("Angry"), "[angry, raising the voice]"],
    [tt("Calm"), "[calm and warm]"], [tt("Sarcastic"), "[dry, sarcastic]"], [tt("Scared"), "[frightened, trembling voice]"]]},
  {label: tt("Selected words only"), kind: "wrap", items: [[tt("Whisper"), "whisper"], [tt("Emphasis"), "emphasis"], [tt("Soft"), "soft"], [tt("Fast"), "fast"], [tt("Slow"), "slow"]]},
];
const SPEECH_LANGS = [["", tt("Automatic")], ["de", tt("German")], ["en", tt("English")], ["fr", tt("French")], ["es", tt("Spanish")], ["it", tt("Italian")], ["pt", tt("Portuguese")], ["nl", tt("Dutch")],
  ["pl", tt("Polish")], ["tr", tt("Turkish")], ["ru", tt("Russian")], ["ja", tt("Japanese")], ["ko", tt("Korean")], ["zh", tt("Chinese")]];
const LANG_NAME = Object.fromEntries(SPEECH_LANGS);

/* Via the API, a voice's name may be given instead of its ID */
const voiceById = id => typeof id !== "string" ? undefined : V.list.find(v => v.id === id) || (id && !/^[uoci]:/.test(id) ? V.list.find(v => v.name.toLowerCase() === id.toLowerCase()) : undefined);
/* A clip for this recording only: the slot holds the file token of the uploaded clip ("u:..."), name and URL are in st.forms.speech.clips */
/* Via the API, the slot can also be a clip with transcript ({file: token, text, name}) or the token of a file from the history ("o:...").
   The form shows both as a clip and sends it back unchanged. */
const clipTok = id => id && typeof id === "object" ? String(id.file || "") : typeof id === "string" ? id : "";
const isClip = id => /^[uoci]:/.test(clipTok(id));
const clipInfo = (id, v) => { const t = clipTok(id), own = ((v || vals() || {})._clips || {})[t]; return own || {name: (id && typeof id === "object" && id.name) || t.split("/").pop() || "Clip", url: t ? "/files/" + t.replace(":", "/").split("/").map(encodeURIComponent).join("/") : ""}; };
/* The form is in the "Speech" tab or, while FORM is set, in the properties of a speech clip in the Studio */
const speechShown = () => FORM ? FORM.mode === "speech" : st.tab === "speech";
const speechRedraw = () => { if (FORM) { if (typeof gsInsp === "function") gsInsp(); } else { renderForm(); renderGo(); } };
const speechBox = () => FORM ? "#gs-insp" : "#form";
const speechCast = v => Array.isArray(v.voices) && v.voices.length ? v.voices.map(x => x && typeof x === "object" ? (x.voice ? String(x.voice) : x.file ? x : "") : String(x || "")) : [""];
/* This is what a speaker is called in the text: the name of their voice, otherwise their number */
const speakerName = (cast, i) => { const v = voiceById(cast[i]); return v ? v.name : cast[i] && typeof cast[i] === "object" && cast[i].name ? cast[i].name : String(i + 1); };

/* Reads from the text who speaks: [{from, to, speaker}] for each speaker label at the start of a line, and the number of speakers.
   Same rules as speech_script in suprfox.py: "<|speaker:N|>", "2:", "Sprecher 2:" or a voice's name before the colon. */
function speechParse(text, cast) {
  const names = {}; cast.forEach((id, i) => { const v = voiceById(id), n = v ? v.name : id && typeof id === "object" ? id.name : ""; if (n) names[n.toLowerCase()] = i; });
  const marks = []; let max = 0, pos = 0;
  const raw = /<\|speaker:(\d+)\|>/g.test(text);
  for (const line of text.split("\n")) {
    let m;
    if (raw) { const re = /<\|speaker:(\d+)\|>/g; while ((m = re.exec(line))) { marks.push({from: pos + m.index, to: pos + m.index + m[0].length, speaker: Number(m[1])}); max = Math.max(max, Number(m[1]) + 1); } }
    else if ((m = line.match(/^(\s*)((?:sprecher(?:in)?|speaker)?\s*(\d{1,2})\s*:)\s*\S/i)) && Number(m[3]) >= 1 && Number(m[3]) <= 16) { marks.push({from: pos + m[1].length, to: pos + m[1].length + m[2].length, speaker: Number(m[3]) - 1}); max = Math.max(max, Number(m[3])); }
    else if ((m = line.match(/^(\s*)(([^:\[\]<>]{1,40}?)\s*:)\s*\S/)) && names[m[3].trim().toLowerCase()] !== undefined) { const i = names[m[3].trim().toLowerCase()]; marks.push({from: pos + m[1].length, to: pos + m[1].length + m[2].length, speaker: i}); max = Math.max(max, i + 1); }
    pos += line.length + 1;
  }
  return {marks, speakers: Math.max(1, max)};
}
const speechSpeakers = c => speechParse(c.v.prompt || "", speechCast(c.v)).speakers;

/* Colors speaker labels and stage directions behind the text field */
function paintSpeech(ta, back, hint, c) {
  const text = ta.value, cast = speechCast(c.v), esc = x => x.replace(/[&<>]/g, ch => ({"&": "&amp;", "<": "&lt;", ">": "&gt;"})[ch]);
  const {marks, speakers} = speechParse(text, cast), spans = marks.map(m => ({from: m.from, to: m.to, cls: "spk"}));
  for (const m of text.matchAll(/\[[^\[\]\n]{1,80}\]|<\/?[a-z]{2,12}>/g)) if (!spans.some(s => m.index < s.to && m.index + m[0].length > s.from)) spans.push({from: m.index, to: m.index + m[0].length, cls: "cue"});
  spans.sort((a, b) => a.from - b.from);
  let out = "", last = 0;
  for (const s of spans) { if (s.from < last) continue; out += esc(text.slice(last, s.from)) + '<mark class="' + s.cls + '">' + esc(text.slice(s.from, s.to)) + "</mark>"; last = s.to; }
  back.innerHTML = out + esc(text.slice(last)) + "\n ";
  back.style.right = Math.max(0, ta.offsetWidth - ta.clientWidth - 2) + "px"; back.scrollTop = ta.scrollTop;
  const lines = [], invented = []; for (let i = 0; i < speakers; i++) if (!voiceById(cast[i]) && !isClip(cast[i])) invented.push(i + 1);
  if (speakers > 1 && invented.length) lines.push(el("span", {}, tt("Speaker {0}{1} no voice sample. The model then makes one up, which can change from line to line.", invented.join(", "), invented.length > 1 ? tt(" have") : tt(" has"))));
  const max = c.m && c.m.max_chars || 20000; if (text.length > max) lines.push(el("span", {}, tt("The text is too long ({0} of {1} characters).", text.length, max)));
  hint.hidden = !lines.length; hint.replaceChildren(...lines);
  if (ta._spk !== speakers) { const first = ta._spk === undefined; ta._spk = speakers; if (!first) ta.dispatchEvent(new CustomEvent("speakers")); }
}

/* Buttons below the text field: insert speakers and stage directions */
function speechPalette(ta, c, write) {
  const cast = speechCast(c.v);
  const put = (kind, t) => {
    const s = ta.selectionStart ?? ta.value.length, e = ta.selectionEnd ?? s, val = ta.value;
    if (kind === "wrap") {
      if (s === e) { ta.setRangeText("<" + t + "></" + t + ">", s, e, "end"); ta.selectionStart = ta.selectionEnd = s + t.length + 2; }
      else ta.setRangeText("<" + t + ">" + val.slice(s, e) + "</" + t + ">", s, e, "end");
    } else if (kind === "line" || kind === "speaker") {
      const ls = val.lastIndexOf("\n", s - 1) + 1, le = val.indexOf("\n", s) < 0 ? val.length : val.indexOf("\n", s), line = val.slice(ls, le);
      if (kind === "speaker") {
        const had = speechParse(line, cast).marks[0];
        if (line.trim() && !had && s > ls) { ta.setRangeText("\n" + t + ": ", le, le, "end"); }                    // in the middle of a line without a speaker: new line for the next one
        else if (had) ta.setRangeText(t + ":", ls + had.from, ls + had.to, "end");
        else ta.setRangeText(t + ": ", ls, ls, "end");
      } else {
        const had = speechParse(line, cast).marks[0], at = ls + (had ? had.to + (line[had.to] === " " ? 1 : 0) : 0);
        ta.setRangeText(t + " ", at, at, "end");
      }
    } else ta.setRangeText((s > 0 && !/\s$/.test(val.slice(0, s)) ? " " : "") + t + (/^\s|^$/.test(val.slice(e)) ? "" : " "), s, e, "end");
    write(ta.value); ta.focus();
  };
  const row = (label, title, kids) => el("div", {class: "cuerow"}, el("span", {class: "cuelab", title}, label), el("div", {class: "tokens"}, kids));
  const rows = [];
  if (cast.length > 1 || speechSpeakers(c) > 1) rows.push(row(tt("Speaker"), tt("Puts the speaker at the start of the line"),
    cast.map((_, i) => el("button", {type: "button", class: "spk", title: tt("{0} speaks this line", voiceById(cast[i]) ? voiceById(cast[i]).name : tt("Speaker {0}", i + 1)), onclick: () => put("speaker", speakerName(cast, i))}, speakerName(cast, i) + ":"))));
  for (const g of SPEECH_CUES) rows.push(row(g.label, g.kind === "point" ? tt("Inserted right at the cursor") : g.kind === "line" ? tt("Applies to the whole line and goes at its start") : tt("Select the words first, then click"),
    g.items.map(([l, t]) => el("button", {type: "button", title: g.kind === "wrap" ? "<" + t + ">…</" + t + ">" : t, onclick: () => put(g.kind, t)}, l))));
  return el("div", {class: "cues"}, rows);
}

/* ---------------------------------------------------------------- Voice list */
async function voicesRefresh() {
  clearTimeout(V.timer);
  try {
    const r = await api("/api/voices"), key = JSON.stringify(r.voices);
    V.list = r.voices; V.loaded = true;
    if (key !== V.key) { V.key = key; if (speechShown()) { if (!speechTyping()) { V.stale = false; speechRedraw(); } else { V.stale = true; voicesPatch(); } if (!FORM) renderGo(); } }
  } catch (e) {}
  if (V.list.some(v => v.busy)) V.timer = setTimeout(voicesRefresh, 2000);
}
/* Is someone typing in a speech text field right now? Then voicesRefresh does not redraw (the field would lose focus and cursor),
   but notes it in V.stale. voicesPatch shows the finished voice right away, voicesCatchUp redraws once nobody is typing anymore. */
const speechTyping = () => { const a = document.activeElement; return !!(a && a.closest && (a.tagName === "TEXTAREA" || a.tagName === "INPUT" && /^(text|number|search)$/.test(a.type)) && a.closest(speechBox())); };
function voicesPatch() {
  const box = document.querySelector(speechBox()); if (!box) return;
  for (const v of V.list) {
    const card = box.querySelector('.vcard[data-voice="' + v.id + '"]');
    if (card && card.classList.contains("busy") && !v.busy) {
      card.classList.remove("busy"); card.classList.toggle("bad", !!v.error);
      const meta = card.querySelector(".vmeta"), spin = card.querySelector(".vspin");
      if (meta) meta.textContent = v.error ? tt("Error") : [v.seconds && Math.round(v.seconds) + " s", v.language && LANG_NAME[v.language]].filter(Boolean).join(" · ");
      if (spin && v.url) spin.replaceWith(el("button", {type: "button", class: "vplay", title: tt("Play clip"), onclick: e => voicePlay(v, e.currentTarget)}, "▶"));
    }
    for (const o of box.querySelectorAll('.vcast option[value="' + v.id + '"]')) o.textContent = v.name + (v.busy ? tt(" (preparing)") : "");
  }
}
const voicesCatchUp = () => setTimeout(() => { if (!V.stale || !speechShown() || speechTyping()) return; V.stale = false; speechRedraw(); }, 0);
document.addEventListener("click", voicesCatchUp);
document.addEventListener("keyup", e => { if (e.key === "Tab" || e.key === "Escape" || e.key === "Enter") voicesCatchUp(); });
function voicePlay(v, btn) {
  if (!V.audio) { V.audio = new Audio(); V.audio.addEventListener("ended", () => { V.playing = ""; document.querySelectorAll(".vplay.on").forEach(b => { b.classList.remove("on"); b.textContent = "▶"; }); }); }
  document.querySelectorAll(".vplay.on").forEach(b => { b.classList.remove("on"); b.textContent = "▶"; });
  if (V.playing === v.id) { V.audio.pause(); V.playing = ""; return; }
  V.audio.src = v.url; V.audio.play().catch(() => {}); V.playing = v.id; btn.classList.add("on"); btn.textContent = "❚❚";
}
const voiceFileOk = file => file.type.startsWith("audio/") || file.type.startsWith("video/") || /\.(wav|mp3|flac|m4a|ogg|aac|mp4|mov|webm|mkv)$/i.test(file.name);
/* Uploads a clip for this recording only and puts it in the speaker's slot. It only becomes a voice with "Save". */
async function clipAdd(file, slot) {
  if (!voiceFileOk(file)) return toast(tt("A voice sample needs an audio file or a video with sound."), true);
  const f = vals(), done = FORM && FORM.onchange;
  V.adding++; st.uploading++; speechRedraw();
  try {
    const up = await upload(file, () => {}), cast = speechCast(f).slice();
    f._clips = Object.assign({}, f._clips, {[up.token]: {name: file.name, url: up.url}});
    cast[slot] = up.token; f.voices = cast; done ? done("voices", false) : save();
  } catch (e) { toast(e.message, true); }
  V.adding--; st.uploading--; speechRedraw();
}
/* file: a file or {token, name} of an already uploaded clip */
async function voiceAdd(file, slot) {
  if (!file.token && !voiceFileOk(file)) return toast(tt("A voice sample needs an audio file or a video with sound."), true);
  let name = file.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").replace(/\s+/g, " ").trim().slice(0, 36) || tt("Voice");
  for (let n = 2; V.list.some(v => v.name.toLowerCase() === name.toLowerCase()); n++) name = name.replace(/ \d+$/, "") + " " + n;
  const f = vals(), done = FORM && FORM.onchange;
  V.adding++; st.uploading++; speechRedraw();
  try {
    const up = file.token ? file : await upload(file, () => {}), r = await api("/api/voices", {file: up.token, name});
    V.list = r.voices; V.key = JSON.stringify(r.voices); V.open[r.id] = true;
    if (slot != null) { const cast = speechCast(f).slice(); cast[slot] = r.id; f.voices = cast; done ? done("voices", false) : save(); }
    toast(tt("Preparing voice “{0}”: the clip is being trimmed and its transcript written.", name));
  } catch (e) { toast(e.message, true); }
  V.adding--; st.uploading--; speechRedraw(); voicesRefresh();
}
async function voicePatch(v, body) {
  try { const r = await api("/api/voices/" + v.id, body); V.list = r.voices; V.key = JSON.stringify(r.voices); speechRedraw(); }
  catch (e) { toast(e.message, true); speechRedraw(); }
}
async function voiceDelete(v) {
  if (!confirm(tt("Delete voice “{0}”? The clip is removed from the GPU machine. Finished recordings stay.", v.name))) return;
  try { const r = await api("/api/voices/" + v.id + "/delete", {}); V.list = r.voices; V.key = JSON.stringify(r.voices);
    for (const f of [st.forms.speech, FORM && FORM.mode === "speech" && FORM.values]) if (f && Array.isArray(f.voices)) f.voices = f.voices.map(id => id === v.id ? "" : id);
    save(); speechRedraw(); } catch (e) { toast(e.message, true); }
}
function voicePick(slot, once) {
  const inp = el("input", {type: "file", accept: "audio/*,video/*", hidden: true, onchange: e => { const f = e.target.files[0]; inp.remove(); if (f) (once ? clipAdd : voiceAdd)(f, slot); }});
  document.body.append(inp); inp.click();
}

/* The "Voices" field: the cast on top (who speaks with which voice), your own voice list below */
function voicesField(f, c, wrap, lab) {
  const cast = speechCast(c.v).slice(), max = c.m && c.m.max_speakers || 16, inText = speechSpeakers(c);
  const setCast = list => setv(f.key, list);
  wrap.append(lab, el("div", {class: "vcast"}, cast.map((id, i) => {
    const v = voiceById(id), clip = !v && isClip(id) ? clipInfo(id, c.v) : null, cid = typeof id === "string" ? id : "__keep";
    const sel = el("select", {class: "sel", onchange: e => { const x = e.target.value; if (x === "__keep") return; if (x === "__new" || x === "__once") { e.target.value = v ? v.id : clip ? cid : ""; return voicePick(i, x === "__once"); } const l = cast.slice(); l[i] = x; setCast(l); }},
      el("option", {value: ""}, tt("Random voice (no sample)")), V.list.map(x => el("option", {value: x.id}, x.name + (x.busy ? tt(" (preparing)") : ""))),
      clip && el("option", {value: cid}, "Clip: " + clip.name),
      el("option", {value: "__once"}, tt("↥ Clip for this recording only ...")), el("option", {value: "__new"}, tt("＋ New voice from a clip ...")));
    sel.value = v ? v.id : clip ? cid : "";
    const playable = v && v.url ? v : clip && clip.url ? {id: clipTok(id), url: clip.url} : null;
    return el("div", {class: "vrow" + (i >= inText && cast.length > 1 ? " idle" : "")}, el("span", {class: "vnum", title: tt("In the text: {0}:", speakerName(cast, i))}, i + 1), sel,
      playable ? el("button", {type: "button", class: "vplay", title: tt("Play this voice's clip"), onclick: e => voicePlay(playable, e.currentTarget)}, "▶") : el("span", {class: "vplay ghost"}),
      clip && el("button", {type: "button", class: "vbtn", title: tt("Creates a voice from this clip. It then appears under “My voices” and can be used again and again."), onclick: () => voiceAdd({token: clipTok(id), name: clip.name}, i)}, tt("Save")),
      cast.length > 1 ? el("button", {type: "button", class: "rm", title: tt("Remove speaker"), onclick: () => setCast(cast.filter((_, k) => k !== i))}, "×") : null);
  })),
  cast.length < max ? el("button", {class: "add", type: "button", title: tt("For dialogues: each speaker gets their own voice"), onclick: () => setCast(cast.concat(""))}, tt("+ Add speaker")) : "");
  if (cast.some(isClip)) wrap.append(el("div", {class: "vhint"}, tt("The clip applies to this recording only: it is trimmed to 20 seconds and its transcript is written automatically. “Save” turns it into a voice.")));
  if (cast.length > 1) wrap.append(el("div", {class: "vhint"}, tt("In the text, each line starts with the speaker: "), cast.map((_, i) => el("code", {}, speakerName(cast, i) + ":"))));

  const open = st.open["speech.voices"] !== false;
  const box = el("div", {class: "fbox vlib" + (open ? "" : " shut")});
  const body = el("div", {class: "fboxbody"});
  box.append(el("div", {class: "fboxhead", role: "button", tabindex: "0", title: tt("Click to expand or collapse this section"), onclick: e => { if (e.target.closest("button")) return; const shut = box.classList.toggle("shut"); st.open["speech.voices"] = !shut; save(); }},
    el("i", {class: "chev"}), el("span", {}, tt("My voices")), V.list.length ? el("span", {class: "cnt"}, V.list.length) : null), body);
  for (const v of V.list) {
    const name = el("input", {type: "text", class: "vname", maxlength: 40, title: tt("Name of the voice. Use it to address the voice in the text."), onchange: e => voicePatch(v, {name: e.target.value})}); name.value = v.name;
    const more = V.open[v.id];
    const card = el("div", {class: "vcard" + (v.busy ? " busy" : "") + (v.error ? " bad" : ""), "data-voice": v.id},
      el("div", {class: "vhead"},
        v.busy ? el("span", {class: "vspin"}, el("i", {})) : v.url ? el("button", {type: "button", class: "vplay", title: tt("Play clip"), onclick: e => voicePlay(v, e.currentTarget)}, "▶") : el("span", {class: "vplay ghost"}),
        name,
        el("span", {class: "vmeta"}, v.busy ? tt("preparing") : [v.seconds && Math.round(v.seconds) + " s", v.language && LANG_NAME[v.language]].filter(Boolean).join(" · ")),
        !v.busy && el("button", {type: "button", class: "vbtn" + (more ? " on" : ""), title: tt("Shows what the clip says. The transcript must match word for word, otherwise the voice sounds worse."), onclick: () => { V.open[v.id] = !more; speechRedraw(); }}, tt("Transcript")),
        el("button", {type: "button", class: "rm", title: tt("Delete voice"), onclick: () => voiceDelete(v)}, "×")));
    if (v.error) card.append(el("div", {class: "note"}, say(v.error)));
    if (more && !v.busy) {
      const ta = el("textarea", {rows: 3, spellcheck: "false", placeholder: tt("What the clip says, word for word"), onchange: e => voicePatch(v, {text: e.target.value})}); ta.value = v.text || "";
      card.append(ta, el("div", {class: "vsub"}, tt("Transcribed automatically. Listen to the clip and correct what is wrong.")));
    }
    body.append(card);
  }
  const input = el("input", {type: "file", accept: "audio/*,video/*", hidden: true, multiple: true, onchange: e => { [...e.target.files].forEach(x => voiceAdd(x)); e.target.value = ""; }});
  const drop = el("div", {class: "drop vdrop", onclick: () => input.click(),
    ondragover: e => { e.preventDefault(); drop.classList.add("over"); }, ondragleave: () => drop.classList.remove("over"),
    ondrop: e => { e.preventDefault(); drop.classList.remove("over"); [...e.dataTransfer.files].forEach(x => voiceAdd(x)); }},
    el("span", {class: "hint"}, V.adding ? tt("Uploading clip ...") : el("span", {html: tt("<b>Drop a clip for a new voice here</b> or click")})), input);
  body.append(drop, el("div", {class: "vsub"}, tt("10 to 30 seconds of clean speech without music or background noise, ideally spoken in a lively way: the voice also adopts the clip's manner of speaking. Only use voices whose speakers have agreed.")));
  wrap.append(box);
}
/* Is the cast still missing something? Text for the start button */
function speechProblem(c) {
  if (!(c.m && c.m.installed)) return howToGet(c.m);
  if (!(c.v.prompt || "").trim()) return tt("Write the text first");
  if ((c.v.prompt || "").length > (c.m.max_chars || 20000)) return tt("The text is too long");
  for (const id of speechCast(c.v)) { const v = voiceById(id); if (!v) continue; if (v.busy) return tt("Voice “{0}” is still being prepared", v.name); if (!(v.text || "").trim()) return tt("Voice “{0}” has no transcript", v.name); }
  return "";
}
/* Speaking speed of a finished recording. The player follows the slider at once (the browser keeps the pitch too), the button makes a recording of its own
   out of it, the first one stays. The slider counts from the pace the model spoke at, so a recording that already is faster starts further right. */
function speechSpeed(f, j, au) {
  const now = Number((j.args || {}).speed) || 1, max = 2; if (now >= max) return null;
  let v = now;
  const val = el("span", {class: "val"}), name = tt("Speaking speed");
  const btn = el("button", {type: "button", class: "act pri", onclick: async () => {
    btn.disabled = true;
    try { const r = await api("/api/jobs", {mode: "speech", file: f.token, speed: v / now}); st.focus = r.id; st.side = "queue"; save(); renderSideTabs(); renderStage(true); toast(tt("The faster recording is in the history, the first one stays.")); }
    catch (e) { btn.disabled = false; toast(e.message, true); }
  }}, tt("Save as a new recording"));
  const r = el("input", {type: "range", min: now, max, step: 0.05, "aria-label": name, oninput: () => show(Number(r.value))}); r.value = now;
  const show = x => { v = x; val.textContent = dec(Math.round(v * 100) / 100) + " ×"; r.style.setProperty("--fill", (v - now) / (max - now) * 100 + "%"); btn.disabled = v <= now; au.playbackRate = v / now; };
  show(now);
  return el("div", {class: "pace"}, el("div", {class: "lab"}, el("span", {}, name), qbtn(name, tt("Makes this recording faster, the pitch of the voice stays. Play it and drag the slider: you hear the new speed at once. “Save as a new recording” puts the faster version into the history, nothing is generated again. Up to about 1.5 the voice stays clean, beyond that it slowly turns rough.")), val), r, btn);
}
