/* Languages of the web interface.
   The source code is written in English, and the English text itself is the key: tt("Image {0} of {1}", 2, 5). Every other language is one file in
   i18n/ that maps the English text to its translation. A missing entry simply shows the English text. If one English word needs two different
   translations, the key carries a context after "##", which is never displayed: tt("All##media").
   The language follows the browser until someone picks one in the header. tests/test_i18n.py checks that the dictionaries are complete. */
"use strict";
const LANGS = {en: "English", de: "Deutsch"};
const LANG_KEY = "suprfox-lang";
const LANG_WISH = navigator.languages && navigator.languages.length ? navigator.languages : [navigator.language || "en"];
const LANG = LANGS[localStorage.getItem(LANG_KEY)] ? localStorage.getItem(LANG_KEY) : LANG_WISH.map(l => l.slice(0, 2).toLowerCase()).find(l => LANGS[l]) || "en";
const LOCALE = LANG_WISH.find(l => l.slice(0, 2).toLowerCase() === LANG) || {en: "en-US", de: "de-DE"}[LANG];      // for dates and numbers
const DICT = (window.I18N || {})[LANG] || {};
document.documentElement.lang = LANG;

function tt(key, ...args) {
  const s = DICT[key] !== undefined ? DICT[key] : key.split("##")[0];
  return args.length ? s.replace(/\{(\d)\}/g, (m, i) => i < args.length ? args[i] : m) : s;
}

/* A number with the decimal separator of the language. */
const DECIMAL = LANG === "en" ? "." : (1.5).toLocaleString(LOCALE).replace(/\d/g, "") || ".";       // "en-DE" would write 0,9 in the middle of English text
const dec = x => String(x).replace(".", DECIMAL);

/* Texts from the server (errors, progress, model descriptions, log lines) arrive in English, with the values already filled in. Their dictionary
   entries are the Python templates ("Section %d of %d"), so say() looks for an exact match first and then for the template that fits.
   An entry that ends with ": " or "/" is only the beginning of a message, a name or a path follows ("Video not found: " + path). */
const SAY = new Map();
let SAY_RULES = null;
function sayRules() {
  const spec = /%[-+ 0#]*[\d.*]*([sdfgr])|%%/g, plain = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const open = k => /(: |\/| in )$/.test(k) ? "%s" : "";
  return Object.keys(DICT).map(k => [k + open(k), DICT[k] + open(k)]).filter(([k]) => /%[-+ 0#]*[\d.*]*[sdfgr]/.test(k)).sort((a, b) => b[0].length - a[0].length).map(([key, to]) => {
    let re = "^", at = 0;
    const kinds = [];
    for (const m of key.matchAll(spec)) {
      re += plain(key.slice(at, m.index)) + (m[0] === "%%" ? "%" : "sr".includes(m[1]) ? "([\\s\\S]*?)" : "\\s*([-+]?[\\d.]+)");
      if (m[0] !== "%%") kinds.push(m[1]);
      at = m.index + m[0].length;
    }
    return [new RegExp(re + plain(key.slice(at)) + "$"), to, kinds];
  });
}
function say(text) {
  if (!text || LANG === "en" || typeof text !== "string") return text;
  if (DICT[text] !== undefined) return DICT[text];
  if (SAY.has(text)) return SAY.get(text);
  let out = text;
  if (text.includes("\n")) out = text.split("\n").map(say).join("\n");
  else {
    if (!SAY_RULES) SAY_RULES = sayRules();
    for (const [re, to, kinds] of SAY_RULES) {
      const m = re.exec(text); if (!m) continue;
      let i = 0;
      out = to.replace(/%[-+ 0#]*[\d.*]*[sdfgr]|%%/g, x => { if (x === "%%") return "%"; const v = m[i + 1], kind = kinds[i++]; return kind === "s" ? say(v) : "fg".includes(kind) ? dec(v) : v; });
      break;
    }
  }
  if (SAY.size > 3000) SAY.clear();
  SAY.set(text, out);
  return out;
}

/* Lists from the server (models, edit types, looks) with their descriptive texts in the chosen language. */
const localized = list => (list || []).map(x => { const y = {...x}; for (const k of ["name", "desc", "tag", "license", "help"]) if (y[k]) y[k] = say(y[k]); return y; });

/* A noun in the middle of a sentence: small in English, unchanged in languages like German. */
const lower = word => LANG === "en" ? word.toLowerCase() : word;

function setLang(l) { localStorage.setItem(LANG_KEY, l); location.reload(); }
