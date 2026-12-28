/* All fields of the UI with their help texts. c = {v: values, m: selected model, expert, meta, files(key)} */
const CMD_LABEL = {stems: tt("Stems split"), image: tt("Text to image"), edit: tt("Image from references"), t2v: tt("Text to video"), i2v: tt("Image to video"), flf2v: tt("Start and end image"), layout: "Layout to Render", upscale: tt("Upscale"), inpaint: tt("Area regenerated"), extend: tt("Video extended"), music: tt("Music"), speech: tt("Speech"), voice: tt("Voice"), select: tt("Selection"), vselect: tt("Selection in video"), vedit: tt("Video edited"), "lora-train": "LoRA-Training", caption: tt("Captioning"), export: tt("Film export")};
const ASPECT_SHAPE = {"1:1": [1, 1], "2:3": [2, 3], "3:2": [3, 2], "3:4": [3, 4], "4:3": [4, 3], "9:16": [9, 16], "16:9": [16, 9], "21:9": [21, 9]};
const has = (c, k) => (c.v[k] || []).length > 0;
/* Extend video: only these fields count, the video dictates everything else (start image, shape, resolution, references) */
/* "Rewrite prompt" needs a language model. noWriter says how to get it when it is not installed, otherwise nothing */
const noWriter = c => c.meta.rewrite === false ? howToGet({pack: "rewrite"}) : "";
const writes = c => !noWriter(c) && !!c.v.rewrite;
const EXT_KEYS = new Set(["prompt", "rewrite", "model", "extend", "seconds", "negative", "seed", "enhance", "turbo"]);
const fam = (c, f) => c.m && c.m.family === f;
const upZ = c => c.v.model === "zimage";
const sizeBy = c => (c.expert && c.v.size_by) || (upZ(c) ? "mp" : "scale");

const refHelp = c => {
  if (!c.m) return "";
  if (!c.m.max_refs) return tt("This model doesn't take reference images. Choose Qwen, MOSS, Klein or Krea 2 Turbo, for example.");
  if ((c.m.ref_modes || []).length) return tt("{0} can't read images itself. SUPRfox therefore takes a detour, which you choose under “How images are used”. “Via editing model” comes closest to a true reference: an editing model such as Qwen composes the image from your references, then {1} redraws it in its own look. There are no placeholders here, so describe the images in words (for example: the woman from the first image).", c.m.name, c.m.name);
  if (c.m.key === "h3image-swap") return tt("Exactly 2 images: image 1 is the photo in which the person gets replaced, image 2 shows the person who should go in. The prompt is prefilled (Swap the human in <Picture 1> with human <Picture 2>), you can leave it empty.");
  if (c.m.ref_token === "picture1") return tt("Up to 8 images. Image 1 is the image being edited, the others are references. In the prompt they are called <Picture 1>, <Picture 2>, for example: Replace the car in <Picture 1> with the truck from <Picture 2>. Write an instruction, not an image description.");
  if (c.m.family === "flux2") return tt("Up to 10 images. FLUX.2 has no placeholders, so refer to the images in words: the person from image 1, the jacket from image 2. Describe the finished image or give an instruction. Tip for poses: the small “Pose” button on an image turns a photo into a faceless mannequin in the same pose.");
  if (c.m.family === "glm") return tt("Up to 4 images. GLM-Image has no placeholders, so write an instruction in words: Replace the background with a snowy forest. The first image sets the shape.");
  if (c.m.family === "ming") return tt("Up to 8 images. Ming has no placeholders, so write an instruction in words: Change the headline to \"Summer Party\" and make the background dark blue. The first image sets the shape.");
  if (c.m.ref_token === "style") return tt("With Krea, the images only set the style (colors, brushwork, look), not the content. The subject comes from the prompt. Up to 3 images.");
  if (c.m.ref_token === "image1") return tt("Up to 16 images. In the prompt you refer to them as <image1>, <image2>, for example: The woman from <image1> stands in front of the house from <image2>. Qwen only changes what you ask for. Tip for poses: the small “Pose” button on an image turns a photo into a faceless mannequin in the same pose. That way the model takes only the pose, not the face or body of the person in the photo. You then have to describe the clothing in the prompt.");
  if (c.m.ref_token === "ref_image_0") return tt("Multiple images possible. In the prompt they are called <ref_image_0>, <ref_image_1> and so on. Describe the finished image and say at the end what should stay the same. Tip for poses: the small “Pose” button on an image turns a photo into a faceless mannequin in the same pose. That way the model takes only the pose, not the face or body of the person in the photo. You then have to describe the clothing in the prompt.");
  return tt("Up to 10 images. MOSS doesn't address them individually, just describe the finished image. Note: MOSS noticeably restructures the image when editing. Tip for poses: the small “Pose” button on an image turns a photo into a faceless mannequin in the same pose. That way the model takes only the pose, not the face or body of the person in the photo. You then have to describe the clothing in the prompt.");
};

/* Music: tempo, key and time signature are written into the planned score. That only works if YuE2 plans the score itself. */
/* What the selected music model can do (comes from the server, ltx.MUSIC_CAPS) */
const mcap = (c, k) => !!(c.m && c.m.caps && c.m.caps[k]);
/* Tempo, key and time signature: YuE2 needs a planned score and its own node, ACE Music a planned score, MiniMax Music writes them into the style */
const planned = c => { const pin = c.m && c.m.caps && c.m.caps.pin; if (pin === "text") return true;
  const notes = (c.expert ? c.v.plan : "full") !== "off" && !has(c, "cover") && !(c.expert && (c.v.abc || "").trim());
  return notes && (pin === "plan" || !!(c.m && c.m.nodes)); };
const pinHow = c => { const pin = c.m && c.m.caps && c.m.caps.pin; return pin === "text" ? tt("It is appended to the style, since this model doesn't plan a score.") : pin === "plan" ? tt("It is given to the model as a fixed plan before it writes the score.") : tt("It is written directly into the score that the model plans before playing, so it applies more reliably than a note in the style."); };
/* Video with start and end image: pixel size instead of aspect ratio only exists in expert mode with the "Custom size in pixels" switch */
/* Video with references: only MiniMax H3 Reference processes reference images, reference videos and reference audio. The reference image field is
   always in the video form, dropping a file there switches the model automatically (refModel in app.js). */
const refOn = c => !!(c.m && c.m.ref);
const refReady = c => ((c.meta && c.meta.video) || []).some(m => m.ref && m.installed);
const refIdle = (c, k) => !refOn(c) && has(c, k);
// Start and end image are fixed: two images, or a start image in a loop (where it is also the end image)
const flfBoth = c => has(c, "first") && (has(c, "last") || !!c.v.loop);
const flfPx = c => flfBoth(c) && !refOn(c) && !!c.v.custom && (typeof st === "undefined" || !!st.expert);
/* Extend frame: the new area appears left and right or above and below, depending on the shape of the video. Until that is known, every place is on offer */
const VE_PLACES = [["left", tt("Left")], ["top", tt("Top")], ["center", tt("Center")], ["bottom", tt("Bottom")], ["right", tt("Right")]];
function vePlaces(c) {
  const v = (c.v.video || [])[0], [w, h] = String(c.v.aspect_to || "16:9").split(":");
  if (!v || VE.key !== v.token || !VE.w) return VE_PLACES;
  const out = VE_PLACES.filter(([k]) => k === "center" || (w / h > VE.w / VE.h) === (k === "left" || k === "right"));
  if (!out.some(([k]) => k === c.v.position)) c.v.position = "center";
  return out;
}
const SCHEMA = {
  image: [
    {key: "prompt", type: "prompt", label: "Prompt", ph: "Close-up photograph of a red-haired woman at a rainy fish market, warm string lights, shallow depth of field ...",
      help: tt("Describe the image, ideally in English and in as much detail as you like: subject, setting, light, camera, style. Put text that should appear in the image in quotation marks. With reference images, describe the finished image with the change built in. With “Rewrite prompt”, a short request is enough, in other languages too.")},
    {key: "rewrite", type: "toggle", label: tt("Rewrite prompt"), off: noWriter,
      help: tt("Write your request briefly or in your own language. A language model on the GPU machine converts it into the model's English format before generating, which takes about half a minute. Put text that should appear in the image in quotation marks, it stays word for word. You can see the result in the details of the finished output under “Prompt as sent to the model”. Leave this off if your prompt is already finished in English. “Enhance prompt automatically” is something else: it embellishes an English prompt further, and you can combine both.")},
    {key: "refs", type: "files", accept: "image", multi: true, label: tt("Reference images"), max: c => c.m ? c.m.max_refs : 0, help: refHelp,
      note: c => !c.m || c.m.max_refs ? "" : tt("This model doesn't take reference images.")},
    {key: "ref_mode", type: "chips", label: tt("How images are used"), show: c => has(c, "refs") && c.m && (c.m.ref_modes || []).length > 0,
      options: c => [["via", tt("Via editing model")], ["init", tt("As source image")], ["describe", tt("Auto-describe")], ["control", tt("Structure only")]].filter(o => (c.m.ref_modes || []).includes(o[0])),
      note: c => ({via: tt("An editing model builds the image from your references and the prompt, then {0} redraws it. Takes longer because two models get loaded.", c.m.name),
        init: tt("The first image is the starting point. Composition and colors stay, people and details change depending on the strength. For a different style (drawing, watercolor), set the strength to 0.75 to 0.85."),
        describe: tt("A language model describes your images and the text is added to the prompt. You get a new image with similar content, not a copy."),
        control: tt("The edges of the first image set the structure (outlines, pose, camera angle). Appearance, colors and style come from the prompt.")})[c.v.ref_mode] || "",
      help: tt("This model can't read images itself. There are four detours. “Via editing model” comes closest to a true reference (people, clothing and objects stay recognizable). “As source image” transforms your image directly. “Auto-describe” carries over only the content, as text. “Structure only” is available with Z-Image Turbo and preserves outlines and pose.")},
    {key: "strength", type: "range", label: c => c.v.ref_mode === "control" ? tt("Constraint strength") : tt("How much to redraw"), min: 0.1, max: 1, step: 0.05,
      def: 0.5, show: c => has(c, "refs") && c.m && (c.m.ref_modes || []).length > 0 && c.v.ref_mode !== "describe",
      help: tt("For “Via editing model” and “As source image”: how much of the image the model redraws. 0.3 changes little more than surfaces, 0.5 is a good middle value, from 0.7 on only the rough composition remains. For “Structure only”: how strictly the edges apply. 1 follows them exactly, at 0.8 a pose already drifts.")},
    {key: "via", type: "chips", label: tt("Pre-stage"), expert: true, options: c => [["qwen", "Qwen"], ["qwen-turbo", "Qwen Turbo"], ["klein", "Klein"], ["moss", "MOSS"]].filter(o => c.m.vias.includes(o[0])),
      show: c => has(c, "refs") && c.m && (c.m.ref_modes || []).includes("via") && c.v.ref_mode === "via",
      help: tt("The model that composes the image from the references before the selected model redraws it. Qwen is the most accurate, Qwen Turbo is faster.")},
    {key: "model", type: "model", label: tt("Model"), help: tt("Each model has its own character. When you switch, the GPU machine loads the new model automatically, which takes 20 to 90 seconds on the first image. Grayed-out models are not installed or don't fit your references.")},
    {key: "loras", type: "loras", label: "LoRA", show: c => !!(c.meta && c.meta.lora_tab) && typeof loraList === "function" && loraList(c).length > 0,
      help: tt("Your own LoRAs for this model family (trained in the LoRA tab). Click to enable one, you can combine several. For it to work, the trigger word must be in the prompt. The slider sets the strength: 1.0 is normal, go to 1.2 if the likeness is too weak, or 0.7 to 0.8 if images look stiff or overdone.")},
    {key: "aspect", type: "aspect", label: tt("Aspect ratio"), def: "16:9", auto: c => has(c, "refs") && c.m && c.m.ref_token !== "style", names: [["auto", tt("Match reference")]],
      show: c => !c.v.custom, help: tt("Shape of the image. With reference images you can choose “Match reference”, then the image takes the shape of the first reference image.")},
    {key: "mp", type: "mp", label: tt("Size"), def: 1.0, min: 0.25, max: 4, step: 0.05, show: c => !c.v.custom,
      presets: [[0.5, tt("Draft")], [1.0, "Standard"], [2.0, tt("Large")]],
      help: tt("Size in megapixels. At 16:9, 1 MP is about 1360 x 768 pixels. More megapixels mean more detail but longer render time. Most models are built for around 1 MP, Krea 2 Turbo handles up to 4 MP, MiniMax H3 Image is built for 4 MP (2048 x 2048).")},
    {key: "custom", type: "toggle", label: tt("Custom size in pixels"), expert: true, help: tt("Instead of aspect ratio and megapixels, you enter width and height directly. Handy for start images: 1280 x 736 for MiniMax H3, 1280 x 704 for LTX.")},
    {key: "width", type: "number", label: tt("Width"), def: 1280, min: 256, max: 4096, step: 16, unit: "px", expert: true, show: c => c.v.custom, half: true, help: tt("Width in pixels. Rounded to a multiple of 16, with Qwen to 32.")},
    {key: "height", type: "number", label: tt("Height"), def: 736, min: 256, max: 4096, step: 16, unit: "px", expert: true, show: c => c.v.custom, half: true, help: tt("Height in pixels. Rounded to a multiple of 16, with Qwen to 32.")},
    {key: "count", type: "chips", label: tt("Count"), def: 1, options: [[1, "1"], [2, "2"], [4, "4"], [8, "8"]], help: tt("How many images are created in one run. Each gets its own random seed, so you see variations of the same prompt.")},
    {key: "negative", type: "text", label: tt("Negative prompt"), expert: true, ph: c => c.m && c.m.negative && c.m.negative.trim() ? tt("Default: {0}", c.m.negative) : "blurry, watermark, extra fingers ...",
      note: c => { const cfg = c.v.cfg || (c.m && (has(c, "refs") ? c.m.edit_cfg : c.m.cfg)); return cfg && cfg <= 1 ? tt("Has no effect with this model because it runs at CFG 1. Set CFG above 1 below, or choose Z-Image, MOSS, Krea Raw or Klein Base.") : ""; },
      help: tt("What should not appear in the image. Technically this only works if CFG is above 1. Fast models (Klein, Krea Turbo, Qwen, Qwen Turbo) run at CFG 1 and ignore it.")},
    {key: "seed", type: "seed", label: "Seed", expert: true, half: true, help: tt("The random value. The same seed and settings produce the same image. Leave empty for new images every time. You'll find the seed of a finished image in the preview.")},
    {key: "steps", type: "number", label: tt("Steps"), expert: true, half: true, min: 1, max: 100, step: 1, ph: c => c.m ? tt("Default {0}", has(c, "refs") ? c.m.edit_steps : c.m.steps) : "",
      help: tt("How many times the image is refined. Each model has a tested default that you rarely need to change. More steps take longer and add nothing with Turbo models.")},
    {key: "cfg", type: "number", label: "CFG", expert: true, half: true, min: 1, max: 12, step: 0.1, ph: c => c.m ? tt("Default {0}", has(c, "refs") ? c.m.edit_cfg : c.m.cfg) : "",
      help: tt("How strictly the image follows the prompt. 1 means no negative prompt and twice the speed. Higher values follow the prompt more strictly but quickly look overdone.")},
    {key: "ref_mp", type: "number", label: tt("Reference image size"), expert: true, half: true, def: 1.0, min: 0.25, max: 4, step: 0.25, unit: "MP", show: c => has(c, "refs") && fam(c, "klein"),
      help: tt("The size each reference image is scaled to. More megapixels preserve more detail from the reference but cost time and VRAM.")},
    {key: "style_strength", type: "range", label: tt("Style reference strength"), expert: true, def: 1.0, min: 0, max: 2, step: 0.05, show: c => has(c, "refs") && fam(c, "krea"),
      help: tt("How strongly the style of the reference images comes through. 1 is the default, below that more of the model's own look remains.")},
    {key: "snapback", type: "toggle", label: tt("Keep unchanged areas pixel-perfect"), expert: true, show: c => has(c, "refs") && fam(c, "ideogram46"), eff: c => c.v.snapback ?? true,
      help: tt("After editing, Ideogram 4.6 restores all areas that haven't changed from the original. This keeps the image sharp even after many edits. Turn it off if the whole image should be subtly restyled (different style, different mood), otherwise part of that change is reverted.")},
    {key: "enhance", type: "toggle", label: tt("Enhance prompt automatically"), expert: true, show: c => c.m && c.m.enhance, eff: c => c.v.enhance ?? !!(c.m && c.m.enhance_default),
      note: c => c.m && c.m.enhance_default && c.v.enhance === false ? tt("Ideogram is trained on detailed JSON descriptions, and without enhancement short prompts often produce just a gray or weak image. Only turn this off if you write a JSON description yourself.") : "",
      help: tt("A language model writes your prompt in more detail before the image is created. Good for short prompts, takes 10 to 60 seconds. Available with FLUX.3 Klein, MiniMax H3 Image, Ideogram 4 and 4.6, ERNIE-Image and Ming-Image. Ideogram 4 and Ming are built for such enhanced prompts. That's why enhancement is on by default for Ideogram 4.")},
  ],
  music: [
    {key: "prompt", type: "prompt", fold: true, label: tt("Style"), ph: "English, warm female vocal, contemporary pop, 96 BPM, piano, rounded electric bass, restrained drums, clear diction",
      note: c => c.v.model === "minimax-music3" ? tt("MiniMax Music 3 likes detailed descriptions in three parts: Global Metadata: (genre, tempo, key, mood). Vocal Details: (voice, singing style). Arrangement: (instruments, progression).") : c.v.model === "ace-flash" ? tt("ACE Music likes full sentences: describe the sound, the instruments and how the song develops. Name the language if the vocals aren't in English.") : "",
      help: tt("Describe in English how the song should sound (with “Rewrite prompt” also briefly or in your own language): language of the vocals, genre, voice, tempo, instruments and mood. For example: English, melancholic indie rock, raspy male vocal, 84 BPM, clean electric guitar, bass, brushed drums. Everything musical belongs here, not in the lyrics.")},
    {key: "rewrite", type: "toggle", label: tt("Rewrite prompt"), off: noWriter,
      help: tt("Describe the style briefly or in your own language, for example “sad song with piano and female voice”. A language model on the GPU machine turns it into an English style description in the format of the selected model, which takes about half a minute. The lyrics are left untouched. You can see the result in the details of the finished song under “Prompt as sent to the model”.")},
    {key: "lyrics", type: "text", rows: 9, fold: true, label: tt("Lyrics"), ph: "[Verse]\nMorning light across the window\nCity waking down below\n\n[Chorus]\nRun with me into the sunlight\nLeave the shadows far behind",
      note: c => c.v.instrumental ? tt("“Instrumental” is on: the lyrics stay in place but aren't sung.") : (c.v.lyrics || "").trim() ? "" : tt("Without lyrics you get an instrumental."),
      help: tt("Only the words that are sung, in the language stated in the style. Structure them with [Verse], [Chorus], [Bridge] and [Outro], each section on its own line. Leave empty for a piece without vocals. Getting no voice at all doesn't always work, so listen to the result.")},
    {key: "model", type: "model", label: tt("Model"), help: tt("All of them create complete songs with vocals and accompaniment. YuE2 3B is the original, YuE2 FTW 4.6B a larger community variant (both 48 kHz, non-commercial only). ACE Music V1 Flash is the newest, manages up to 10 minutes and also plans a score. YuE2 and ACE Music can take over the melody of an existing song. MiniMax Music 3 has the clearest pronunciation, sounds a little less brilliant at 32 kHz and plans no score (no MIDI). Options appear and disappear depending on the model. Best to generate the same song with several and compare.")},
    {key: "seconds", type: "range", label: tt("Maximum length"), def: 120, min: 20, max: c => c.m && c.m.max_seconds || 360, step: 10, unit: "s",
      help: tt("The longest the song may get. It ends earlier once the lyrics are over. A longer song needs more text or more sections.")},
    {key: "cover", type: "files", accept: "audio", label: tt("Melody from a song"), slot: true, show: c => c.m && c.m.cover,
      help: tt("Optionally an existing song. The model takes only its melody and chords (read as a score) and performs them anew in the new style with your lyrics. The voice and sound of the reference are not carried over. Works with YuE2 and ACE Music. Lyrics with a similar number of syllables as the original fit best.")},
    {key: "title", type: "text", rows: 1, group: "more", label: tt("Song title"), ph: tt("e.g. Museum Hours"),
      help: tt("A name for the song. It appears in the history and the player and becomes the file name when you download. It has no effect on the music, YuE2 has no concept of a title.")},
    {key: "exclude", type: "text", rows: 1, group: "more", label: tt("Exclude styles"), ph: tt("e.g. drums, electric guitar, autotune"), show: c => c.m && c.m.exclude,
      help: tt("What should not appear in the song, in English and separated by commas: instruments, genres, types of voice. The model is steered away from it while composing. For this, style adherence is raised to at least 1.5, and composing then takes about twice as long. It works as a tendency, not a ban.")},
    {key: "instrumental", type: "toggle", group: "more", label: "Instrumental",
      help: tt("Creates the piece without vocals. The lyrics can stay in the form, they just aren't used, and “instrumental” is added to the style. Getting no voice at all doesn't always work: if it doesn't help, also enter “vocals, singing” under “Exclude styles”.")},
    {key: "vocal", type: "chips", group: "more", label: tt("Voice"), def: "", options: [["", tt("Any")], ["male", tt("Male")], ["female", tt("Female")]], show: c => !c.v.instrumental,
      help: tt("Sets whether a man or a woman sings. Appends “male vocal” or “female vocal” to the style. If the voice is already in the style, leave it on Any.")},
    {key: "weirdness", type: "range", group: "more", label: "Weirdness", def: 50, min: 0, max: 100, step: 5, unit: "%",
      help: tt("How tame or how unconventional the song gets. 50 % is the model's default. Below that it gets more predictable and cleaner, above it more experimental and error-prone. Sets the randomness while writing the score and composing (with MiniMax Music 3, the number of tokens it picks from at each step). Your own value under “Randomness” in the advanced settings takes precedence.")},
    {key: "style_influence", type: "range", group: "more", label: "Style Influence", def: 50, min: 0, max: 100, step: 5, unit: "%", show: c => mcap(c, "influence"),
      help: tt("How closely the song sticks to style and lyrics. 50 % is the model's default. Above that it follows your input more strictly, below it takes more liberties. Away from 50 %, composing with YuE2 3B takes about twice as long because the model computes a comparison pass. Your own value under “Style and lyrics adherence” in the advanced settings takes precedence.")},
    {key: "variety", type: "range", group: "more", label: "Variety", def: 50, min: 0, max: 100, step: 5, unit: "%", show: c => mcap(c, "variety"),
      help: tt("How much variety is in the song. 50 % is the model's default. Above that it repeats itself less and brings more new turns, below it stays closer to its motifs and loops. Sets how strongly repetition is held back while composing.")},
    {key: "bpm", type: "number", group: "more", half: true, label: "Tempo (BPM)", min: 40, max: 220, step: 1, ph: tt("automatic"), show: c => planned(c),
      help: c => tt("Beats per minute, for example 70 for a ballad, 96 for pop, 128 for dance. {0} Leave empty to let the model choose the tempo itself.", pinHow(c))},
    {key: "key", type: "select", group: "more", half: true, label: tt("Key"), def: "", show: c => planned(c),
      options: [["", tt("automatic")], ...["C", "G", "D", "A", "E", "B", "F#", "F", "Bb", "Eb", "Ab", "Db"].map(k => [k, k.replace("b", "♭").replace("#", "♯") + " major"]), ...["Am", "Em", "Bm", "F#m", "C#m", "G#m", "Dm", "Gm", "Cm", "Fm", "Bbm", "Ebm"].map(k => [k, k.slice(0, -1).replace("b", "♭").replace("#", "♯") + " minor"])],
      help: tt("The song's key. Major usually sounds brighter, minor darker. Automatic leaves the choice to the model.")},
    {key: "meter", type: "chips", group: "more", label: tt("Time signature"), def: "", options: [["", "Auto"], ["4/4", "4/4"], ["3/4", "3/4"], ["6/8", "6/8"], ["2/4", "2/4"]], show: c => planned(c),
      help: tt("4/4 is the usual time for pop and rock. 3/4 is waltz time, 6/8 sways and rocks (ballads, folk), 2/4 marches.")},
    {key: "quality", type: "chips", group: "more", half: true, label: tt("Sound quality"), def: "standard", options: [["draft", tt("Draft")], ["standard", "Standard"], ["high", tt("High")]],
      help: tt("How thoroughly the sound is worked out. Draft runs half as many steps and is meant for trying out style and lyrics. High runs one and a half times as many and can make details and highs cleaner. Your own value under “Steps” in the advanced settings takes precedence.")},
    {key: "versions", type: "chips", group: "more", label: tt("Versions"), def: 1, options: [[1, "1"], [2, "2"], [3, "3"], [4, "4"]], show: () => typeof FORM === "undefined" || !FORM,
      help: tt("How many takes of the same song are created. Each gets its own random seed and lands as a separate entry in the history, so you can pick the best one.")},
    {key: "plan", type: "chips", label: tt("Plan score first"), expert: true, def: "full", options: c => [["full", tt("Melody and chords")], ["melody", tt("Melody only")], ["off", tt("No score")]].filter(o => o[0] !== "melody" || mcap(c, "melody")), show: c => mcap(c, "plan") && !(c.v.abc || "").trim(),
      help: tt("The model writes a score first and then performs it. Melody and chords is the default and sounds the most cohesive. Melody only gives the accompaniment more freedom and is common for covers. No score generates directly, which feels freer but less structured.")},
    {key: "abc", type: "text", rows: 6, label: tt("Your own score (ABC)"), expert: true, show: c => mcap(c, "abc") && !has(c, "cover"), ph: tt("Leave empty to let the model write the score itself."),
      help: tt("Score in ABC format with the voices Vocal and Ins. The easiest way is to take over the score of a finished song with the “Use score” button and change it here, for example the tempo (Q:) or single notes. With your own score, planning is skipped.")},
    {key: "format", type: "chips", label: tt("File format"), expert: true, def: "flac", options: [["flac", tt("FLAC, lossless")], ["mp3", "MP3, 320 kbit/s"]], help: tt("FLAC is lossless and ideal for further processing. MP3 is smaller and plays everywhere.")},
    {key: "steps", type: "number", label: tt("Steps"), expert: true, half: true, min: 8, max: 100, step: 1, ph: c => tt("Default {0}", c.m && c.m.steps || 32), help: tt("Compute steps of the audio model. The default depends on the model: 32 for YuE2 3B, 64 for YuE2 FTW 4.6B, 15 for ACE Music V1 Flash, 30 for MiniMax Music 3.")},
    {key: "temperature", type: "number", label: tt("Randomness"), expert: true, half: true, min: 0.1, max: 2, step: 0.05, show: c => !!(c.m && c.m.temperature), ph: c => tt("Default {0}", c.m && c.m.temperature || 1), help: tt("How freely the model composes. Below 1 it gets tamer and more uniform, above it wilder and more error-prone.")},
    {key: "guidance", type: "number", label: tt("Style and lyrics adherence"), expert: true, half: true, min: 1, max: 5, step: 0.01, show: c => mcap(c, "influence"), ph: c => tt("Default {0}", c.m && c.m.guidance || 1), help: tt("How strictly style and lyrics are followed. The default is 1 for YuE2 3B, 1.6 for YuE2 FTW 4.6B and 1.7 for MiniMax Music 3. Higher values stick closer to your input but can degrade the sound.")},
    {key: "seed", type: "seed", label: "Seed", expert: true, half: true, help: tt("The random value. The same seed and settings produce the same song. Leave empty for new results every time.")},
  ],
  speech: [
    {key: "prompt", type: "prompt", rows: 8, fold: true, label: "Text", ph: c => speechCast(c.v).length > 1 ? tt("1: [sighs] I told you this was going to happen.\n2: [laughs] Oh, come on. A little adventure never hurt anyone.\n1: <whisper>Quiet, someone's coming.</whisper>") : tt("[with bright eager excitement] Welcome to SUPRfox! [laughs] Everything here is created on your own computer."),
      help: tt("Write what should be spoken, in the language it should sound in. Stage directions go in square brackets and are not read aloud: [laughs] or [sighs] places a sound exactly at that spot, a direction at the start of a line such as [whispering] or [with bright eager excitement] colors the whole line, and <whisper>like this</whisper> shapes just individual words. The directions are free-form English, so you can write your own too. For dialogues, start each line with the speaker, for example “1:” and “2:” or the name of a voice. Text in parentheses is spoken aloud.")},
    {key: "speed", type: "range", label: tt("Speaking speed"), unit: "×", def: 1, min: 1, max: 2, step: 0.05,
      help: tt("Makes the finished recording faster, the pitch of the voice stays. 1 is the pace the model speaks at. Up to about 1.5 the voice stays clean, beyond that it slowly turns rough. You can also do this later: every finished recording has the same slider, so you can listen first and then decide.")},
    {key: "voices", type: "voices", label: c => speechCast(c.v).length > 1 ? tt("Speakers") : tt("Voice"),
      help: tt("Who is speaking. With “Random voice” the speaker gets no voice sample: the model makes up a voice, a different one for every recording (sometimes a woman, sometimes a man). If you like one, keep it with “Save as voice” on the finished recording. For a consistent voice, add a short clip under “My voices” (10 to 30 seconds of clean speech). The clip is trimmed and its transcript written automatically, after that the voice is available here and can be reused as often as you like. For dialogues, add more speakers, up to 16.")},
    {key: "speakers", type: "chips", label: tt("Dialogue"), def: "line", options: [["line", tt("Line by line")], ["context", tt("With context")], ["speaker", tt("Per speaker")], ["together", tt("In one take")]], show: c => speechCast(c.v).length > 1 || speechSpeakers(c) > 1,
      note: c => (c.v.speakers === "context" || c.v.speakers === "together") && speechCast(c.v).some(id => !voiceById(id)) ? tt("Best with a voice from a clip for every speaker, otherwise the voices can blend into each other.") : "",
      help: tt("How a conversation is recorded. Line by line: each line is created on its own, the voices stay cleanly separated (default). With context: each line hears the one before and reacts to it in its tone. Per speaker: all lines of one speaker in one take, which sounds more even. In one take: the whole conversation in one go, the liveliest, but the voices can grow alike. With “With context” and “In one take”, a guidance keeps the voices apart if every speaker has a clip, which takes about twice as long.")},
    {key: "title", type: "text", rows: 1, group: "more", label: tt("Title"), ph: tt("e.g. Greeting, episode 1"), help: tt("A name for the recording. It appears in the history and becomes the file name when you download.")},
    {key: "language", type: "select", group: "more", label: tt("Language"), def: "", options: () => SPEECH_LANGS,
      help: tt("Normally the model detects the language from the text. If it speaks with an accent or in the wrong language, set it here: each line then gets a silent language hint.")},
    {key: "versions", type: "chips", group: "more", label: tt("Versions"), def: 1, options: [[1, "1"], [2, "2"], [3, "3"], [4, "4"]],
      help: tt("Generates the same text several times with different randomness. Emphasis and pace turn out slightly different each time, so pick the best recording.")},
    {key: "temperature", type: "number", label: tt("Liveliness"), expert: true, half: true, min: 0.3, max: 1.5, step: 0.05, ph: tt("Default 1"), help: tt("How freely the model speaks. The default of 1 sounds lively. Lower values get flatter and slower and fall silent mid-sentence more often, higher ones get more restless.")},
    {key: "top_p", type: "number", label: tt("Sampling range (Top P)"), expert: true, half: true, min: 0.3, max: 1, step: 0.05, ph: tt("Default 0.9"), help: tt("How many possible continuations the model considers. The default of 0.9 is well tested, lower values make the recording more uniform.")},
    {key: "voice_guidance", type: "number", label: tt("Voice separation"), expert: true, half: true, min: 0, max: 3, step: 0.5, ph: tt("Default 1"), show: c => c.v.speakers === "context" || c.v.speakers === "together",
      help: tt("Keeps the voices apart when lines hear each other. 1 is a good value, 0 turns it off and halves the render time. Only works if every speaker has a voice from a clip.")},
    {key: "lines_at_once", type: "number", label: tt("Lines at once"), expert: true, half: true, min: 1, max: 8, step: 1, ph: tt("Default 1"), show: c => (c.v.speakers || "line") === "line",
      help: tt("For long texts, processes several lines side by side, 4 roughly halves the render time. The same seed then produces different recordings.")},
    {key: "keep_pauses", type: "toggle", label: tt("Keep long pauses"), expert: true, help: tt("Normally, pauses over 0.75 seconds are shortened and silence at the start and end is trimmed. With this switch the recording stays the way the model spoke it.")},
    {key: "format", type: "chips", label: tt("File format"), expert: true, def: "flac", options: [["flac", tt("FLAC, lossless")], ["mp3", "MP3, 320 kbit/s"]], help: tt("FLAC is lossless and ideal for further processing. MP3 is smaller and plays everywhere.")},
    {key: "seed", type: "seed", label: "Seed", expert: true, half: true, help: tt("The random value. The same seed, text and voices produce the same recording. Leave empty for new recordings every time.")},
  ],
  video: [
    {key: "prompt", type: "prompt", label: "Prompt", ph: c => has(c, "extend") ? "What happens next: she turns around, smiles and walks toward the camera ..." : tt("A woman walks through a rainy night market, handheld camera follows her, neon reflections, she says: \"Fresh fish, straight from the boat!\" ..."),
      help: tt("Describe what happens, ideally in English: action, camera, light, sounds and dialogue. With “Rewrite prompt”, a short request is enough, in other languages too. Put spoken text in quotation marks, MiniMax H3 speaks other languages than English too. The audio is generated along with it.")},
    {key: "rewrite", type: "toggle", label: tt("Rewrite prompt"), off: noWriter,
      help: tt("Write your request briefly or in your own language. Before generating, a language model on the GPU machine turns it into an English description in the model's format (action, camera, light, audio), which takes about half a minute. With a start or end image, it looks at the images too. Put spoken words in quotation marks, they stay word for word. You can see the result in the details of the finished output under “Prompt as sent to the model”. Leave this off if your prompt is already finished in English.")},
    {key: "model", type: "model", label: tt("Model"), help: tt("LTX-2.5 is fast, MiniMax H3 delivers the best motion and speech. H3 Reference takes references (images, videos, audio) for people, locations, objects and look. If you add reference images below, the model switches to it automatically. When you switch, the GPU machine loads the model automatically.")},
    {key: "extend", type: "files", accept: "video", label: tt("Video to extend"), show: c => has(c, "extend"), slot: true,
      note: c => c.m && c.m.ref ? tt("H3 Reference can't extend a video. Use LTX-2.5 or MiniMax H3.") : "",
      help: tt("This video gets a new section: it starts from the last frame and is appended at the end. In the prompt, describe only what happens next. Size and frame rate follow the video. The video itself stays in the history, and you can go back to it from the extension at any time. The cross on the video turns this back into a normal job.")},
    {key: "first", type: "files", accept: "image", label: tt("Start image"), slot: true,
      note: c => refOn(c) && has(c, "first") ? tt("With H3 Reference, the start image is anchored as the first frame of the video. The video's shape follows the start image.") : "",
      help: tt("The image becomes the first frame of the video (image to video). Ideally in the target size, for example 1280 x 736 for H3 or 1280 x 704 for LTX. Without a start image, the video is created from the text alone. The start image can be combined with reference images.")},
    {key: "loop", type: "toggle", label: tt("As a seamless loop"), show: c => !has(c, "extend") && !has(c, "control"),
      note: c => !c.v.loop ? "" : refOn(c) && !has(c, "first") ? tt("A loop with reference images needs a start image.") : has(c, "ref_videos") ? tt("A loop isn't possible with a reference video.") : has(c, "first") ? tt("The start image is also the end image.") : tt("Without a start image, the GPU machine first renders a short lead-in and takes the image for the beginning and end from it."),
      help: tt("The video ends exactly where it starts and can be played back to back forever: a torch, water, clouds, rain, a breathing figure. Start and end image are the same image, the duplicate final frame is dropped and the audio is crossfaded at the seam. Calm subjects with a fixed camera close most cleanly. Camera moves and actions with a beginning and end are not suited.")},
    {key: "last", type: "files", accept: "image", label: tt("End image"), slot: true, show: c => !c.v.loop, note: c => has(c, "last") && !has(c, "first") && !refOn(c) ? tt("An end image also needs a start image.") : refOn(c) && has(c, "last") ? tt("With H3 Reference, the end image is anchored as the last frame of the video.") : "",
      help: tt("With a start and end image, the model computes the motion in between. You then set the size below in pixels.")},
    {key: "refs", type: "files", accept: "image", multi: true, max: 9, label: tt("Reference images"), show: c => refOn(c) || refReady(c), sendIf: refOn,
      note: c => refIdle(c, "refs") ? tt("Reference images only count with MiniMax H3 Reference. With the selected model they go unused.") : "",
      help: tt("Up to 9 images for people, locations, objects or the look, with no fixed time in the video. Drag them in, click to pick them from the history or upload them. The model switches to MiniMax H3 Reference automatically. In the prompt you refer to the images as <Picture 1>, <Picture 2>, for example: The woman from <Picture 1> walks through the kitchen of <Picture 2>. With “Rewrite prompt”, a short description is enough, and the language model adds the placeholders.")},
    {key: "ref_videos", type: "files", accept: "video", multi: true, max: 3, label: tt("Reference videos"), show: c => c.m && c.m.ref,
      help: tt("Up to 3 videos of 2 to 15 seconds. The model takes camera move, motion and composition from them. Refer to them in the prompt with <Video 1>. Longer videos are cut to 15 seconds, and the UI adjusts the size itself.")},
    {key: "control", type: "files", accept: "video", label: tt("Control video"), show: c => c.m && c.m.h3 && c.meta.control_versions.length > 0, slot: true,
      help: tt("Dictates motion, camera and composition frame by frame, for example with a gray Blender video. Length and shape of the result follow the control video (15 seconds at most). Stricter than a reference video.")},
    {key: "control_type", type: "chips", label: tt("Control video type"), def: "canny", options: [["canny", tt("Compute edges")], ["gray", tt("Grayscale")], ["raw", tt("Ready-made control video")]], show: c => has(c, "control"),
      help: tt("Compute edges: outlines are extracted from your video, which follows it most precisely and suits almost everything. Grayscale: only brightness guides, more loosely. Ready-made control video: you supply a depth, pose or edge video yourself.")},
    {key: "canny_low", type: "number", label: tt("Edges: lower threshold"), expert: true, half: true, def: 0.2, min: 0.01, max: 0.99, step: 0.05, show: c => has(c, "control") && c.v.control_type === "canny",
      help: tt("Lower values find more and finer edges. 0.2 has worked well with low-contrast Blender videos.")},
    {key: "canny_high", type: "number", label: tt("Edges: upper threshold"), expert: true, half: true, def: 0.5, min: 0.01, max: 0.99, step: 0.05, show: c => has(c, "control") && c.v.control_type === "canny",
      help: tt("From this strength on, an edge definitely counts as an edge. Must be above the lower threshold.")},
    {key: "control_strength", type: "range", label: tt("Guidance strength"), expert: true, def: 1.0, min: 0, max: 2, step: 0.05, show: c => has(c, "control"),
      help: tt("How strictly the result follows the control video. Below 1 the model gets more freedom.")},
    {key: "control_end", type: "range", label: tt("Guidance until"), expert: true, def: 1.0, min: 0.1, max: 1, step: 0.05, show: c => has(c, "control"),
      help: tt("Share of the compute steps during which the control video takes effect. 1 means until the end. With 0.6 to 0.8, details become freer and often more natural.")},
    {key: "control_version", type: "chips", label: tt("Control model"), expert: true, def: "", options: c => [["", tt("Automatic")]].concat(c.meta.control_versions.map(v => [v, "Version " + v])), show: c => has(c, "control"),
      help: tt("Version 2 handles more types (including grayscale and layout) and is the default. Version 1 is only for comparison.")},
    {key: "limit_seconds", type: "toggle", label: tt("Limit length manually"), show: c => has(c, "control"),
      help: tt("Normally the video is as long as the control video. When on, the slider below shortens the result.")},
    {key: "seconds", type: "range", label: tt("Length"), def: 5, min: 2, max: c => c.m && c.m.h3 ? 15 : 20, step: 1, unit: "s", show: c => !has(c, "control") || c.v.limit_seconds, note: c => has(c, "extend") ? tt("This many seconds are added at the end.") : "",
      help: tt("Length of the video in seconds. Render time grows roughly with length. MiniMax H3 is trained for up to 15 seconds.")},
    {key: "aspect", type: "aspect", label: tt("Aspect ratio"), def: "16:9", show: c => !flfPx(c) && !has(c, "control"),
      auto: c => has(c, "first") && !refOn(c), autoLabel: tt("Match start image"), names: [["auto", tt("Match start image")]],
      note: c => !has(c, "first") ? "" : c.m && c.m.h3 && (refOn(c) || !flfBoth(c)) ? tt("With a start image, H3 takes the shape of the image.") : c.v.aspect === "auto" ? tt("The video takes the shape of the start image.")
        : has(c, "last") && !c.v.loop ? tt("If the shape doesn't match the two images, they get cropped. “Match start image” uses the shape of the start image.") : tt("If the shape doesn't match the start image, the image gets cropped. “Match start image” uses its shape."),
      help: tt("Shape of the video. 16:9 for landscape, 9:16 for portrait. With a start image there is also “Match start image”, which gives the video the shape of the image. MiniMax H3 always does that when there is no end image.")},
    {key: "mp", type: "mp", label: tt("Resolution"), def: 0.9, min: 0.2, max: 2.1, step: 0.05, show: c => !flfPx(c),
      presets: [[0.4, "Test"], [0.9, "Standard"]],
      help: tt("Size in megapixels. 0.9 MP is 1280 x 704, which is the default. 0.4 MP (832 x 448) renders much faster and is enough for trying out a prompt.")},
    {key: "custom", type: "toggle", label: tt("Custom size in pixels"), expert: true, show: c => flfBoth(c) && !refOn(c), help: tt("Only with a start and end image: set width and height directly instead of aspect ratio and resolution. Both are rounded to a multiple of 32.")},
    {key: "width", type: "number", label: tt("Width"), def: 1280, min: 256, max: 2048, step: 32, unit: "px", half: true, expert: true, show: flfPx, help: tt("Width of the video in pixels. Ideally the same size as the two images.")},
    {key: "height", type: "number", label: tt("Height"), def: 720, min: 256, max: 2048, step: 32, unit: "px", half: true, expert: true, show: flfPx, help: tt("Height of the video in pixels.")},
    {key: "negative", type: "text", label: tt("Negative prompt"), expert: true, show: c => c.m && !c.m.h3, ph: tt("Model default"),
      help: tt("What should not appear in the video. Only available with LTX-2.5, which comes with a decent default. Change it only if something specific bothers you.")},
    {key: "seed", type: "seed", label: "Seed", expert: true, half: true, help: tt("The random value. The same seed and settings produce the same video. Leave empty for new results every time.")},
    {key: "fps", type: "chips", label: tt("Frames per second"), expert: true, def: 24, options: [[24, "24"], [25, "25"], [48, "48"], [50, "50"]], show: c => c.m && !c.m.h3,
      help: tt("24 is the cinema standard. 48 or 50 look smoother but need twice as many frames and correspondingly longer. MiniMax H3 always renders at 24.")},
    {key: "enhance", type: "toggle", label: tt("Enhance prompt automatically"), expert: true, show: c => c.m && !c.m.h3,
      help: tt("A small language model writes your prompt in more detail. Takes 1 to 2 extra minutes and helps with very short prompts. LTX-2.5 only.")},
    {key: "turbo", type: "toggle", label: tt("Turbo (8 instead of 20 steps)"), expert: true, show: c => c.m && c.m.turbo,
      help: tt("Renders much faster with an accelerator LoRA, but the result is visibly weaker. Fine for trying things out, better left off for the final video.")},
    {key: "steps", type: "number", label: tt("Steps"), expert: true, half: true, min: 4, max: 60, step: 1, ph: tt("Default 20"), show: c => c.m && c.m.ref,
      help: tt("Compute steps of H3 Reference. 20 is the default, more rarely helps.")},
    {key: "ref_size", type: "chips", label: tt("Reference size"), expert: true, def: "match", options: [["match", tt("Match output")], ["max", tt("Maximum")]], show: c => c.m && c.m.ref,
      help: tt("Maximum processes the references at a larger size. That captures details more accurately but is much slower.")},
    {key: "ref_video_audio", type: "toggle", label: tt("Include audio of reference videos"), expert: true, show: c => c.m && c.m.ref && has(c, "ref_videos"),
      help: tt("Also gives the model the audio track of the reference videos, for example for rhythm or voice.")},
    {key: "ref_audios", type: "files", accept: "audio", multi: true, max: 3, label: tt("Reference audio"), expert: true, show: c => c.m && c.m.ref,
      help: tt("Up to 3 audio tracks (voice, music, sound). Refer to them in the prompt with <Audio 1>. Not yet tested in practice.")},
    {key: "keyframes", type: "keyframes", label: tt("Images at fixed times"), expert: true, show: c => c.m && c.m.h3, posLabel: tt("Second"), posPh: tt("2.5 or end"),
      help: tt("Anchors an image at a point in the video, for example at second 2.5 or at the end (end). This lets you guide a sequence through several stages.")},
  ],
  layout: [
    {key: "layout_video", type: "files", accept: "video", label: tt("Layout video"), slot: true,
      help: tt("A simple 3D animation without materials, for example a gray viewport render from Blender. It determines camera move, geometry and motion. Long videos are split into sections automatically.")},
    {key: "prompt", type: "prompt", label: "Prompt", ph: "A sunlit modern living room with oak floor and linen sofa, slow camera move, photorealistic.",
      help: tt("One or two English sentences describing the finished image. Don't write “clay” or “3D”, otherwise the gray look stays.")},
    {key: "first", type: "files", accept: "image", label: tt("Look image (first frame)"), slot: true,
      help: tt("The most important image: the first frame of your layout, rendered photorealistically (for example with Qwen in the Image tab). It determines materials, light and look. Without at least one image, the result stays gray.")},
    {key: "last", type: "files", accept: "image", label: tt("Look image (last frame)"), slot: true, help: tt("Optionally a rendered image for the end, so the look holds until the last moment.")},
    {key: "keyframes", type: "keyframes", label: tt("More look images"), expert: true, posLabel: "Frame", posPh: tt("120 or 5s"),
      help: tt("Additional images at a frame number of the output, or with s in seconds (5s). Helps with long camera moves when new rooms come into view.")},
    {key: "mp", type: "mp", label: tt("Resolution"), def: 0.9, min: 0.2, max: 2.1, step: 0.05, presets: [[0.4, "Test"], [0.9, "Standard"]], show: c => !c.v.custom,
      help: tt("Size in megapixels, the shape comes from the layout video. 0.9 MP is the default.")},
    {key: "custom", type: "toggle", label: tt("Custom size in pixels"), expert: true, help: tt("Set width and height directly. Both are rounded to a multiple of 64.")},
    {key: "width", type: "number", label: tt("Width"), def: 1280, min: 256, max: 2048, step: 64, unit: "px", half: true, expert: true, show: c => c.v.custom, help: tt("Output width in pixels.")},
    {key: "height", type: "number", label: tt("Height"), def: 704, min: 256, max: 2048, step: 64, unit: "px", half: true, expert: true, show: c => c.v.custom, help: tt("Output height in pixels.")},
    {key: "start", type: "number", label: tt("Start at"), expert: true, half: true, min: 0, max: 600, step: 0.5, unit: "s", ph: "0", help: tt("Begin at this second of the layout video.")},
    {key: "seconds", type: "number", label: tt("At most"), expert: true, half: true, min: 1, max: 600, step: 0.5, unit: "s", ph: tt("all##seconds"), help: tt("Use only this many seconds of the layout video. Empty means the whole video.")},
    {key: "fps", type: "number", label: tt("Frames per second"), expert: true, half: true, def: 24, min: 8, max: 60, step: 1, help: tt("Frame rate of the output. The layout is converted to it.")},
    {key: "seed", type: "seed", label: "Seed", expert: true, half: true, def: 42, help: tt("The default is 42, as in the vendor's examples. A different value gives a different variation.")},
    {key: "layout_strength", type: "range", label: tt("Layout strictness"), expert: true, def: 1.0, min: 0, max: 1.5, step: 0.05, help: tt("How strictly the camera and geometry of the layout apply.")},
    {key: "ref_strength", type: "range", label: tt("Look image strength"), expert: true, def: 1.0, min: 0, max: 1.5, step: 0.05, help: tt("How strongly the look images dictate materials and light.")},
    {key: "lora_strength", type: "range", label: tt("Layout LoRA strength"), expert: true, def: 1.0, min: 0, max: 1.5, step: 0.05, help: tt("Strength of the add-on model that turns the layout into an image. Usually leave it at 1.")},
    {key: "frames", type: "number", label: tt("Max. frames"), expert: true, half: true, min: 9, max: 5000, step: 8, ph: tt("all"), help: tt("Upper limit for the number of output frames, trimmed to 8k+1.")},
    {key: "chunk_frames", type: "number", label: tt("Chunk length"), expert: true, half: true, min: 49, max: 600, step: 8, ph: tt("automatic"), help: tt("Length of one chunk in frames. Normally the script calculates it from the resolution.")},
    {key: "overlap", type: "number", label: tt("Overlap"), expert: true, half: true, def: 9, min: 1, max: 33, step: 8, help: tt("How many frames two chunks overlap so that the transition does not jump.")},
    {key: "negative", type: "text", label: tt("Negative prompt"), expert: true, ph: tt("empty"), help: tt("What should not appear. The default is empty.")},
  ],
  upscale: [
    {key: "image", type: "files", accept: "image", label: tt("Image"), help: tt("The image you want to make bigger and sharper. You can drag it here or click “Upscale” on a finished image.")},
    {key: "model", type: "model", label: "Upscaler", help: tt("SeedVR2 stays true to the original: same faces, same details, just sharper and bigger. Z-Image-Turbo redraws the whole image and invents fine details (skin pores, fabric, foliage), but it also changes small things. On the first run the GPU machine loads the model, which takes a moment.")},
    {key: "size_by", type: "chips", label: tt("Set size by"), expert: true, def: "", options: [["", tt("Automatic")], ["scale", tt("Factor")], ["mp", tt("Megapixels")]],
      help: tt("Automatic: SeedVR2 enlarges by a factor, Z-Image-Turbo renders to a fixed target size. Here you can change that for both.")},
    {key: "scale", type: "chips", label: tt("Enlargement"), def: 2, show: c => sizeBy(c) === "scale", options: [[1.5, dec("1.5×")], [2, "2×"], [3, "3×"], [4, "4×"]],
      help: tt("Factor for width and height. 2× turns 1344 x 768 pixels into 2688 x 1536, which is four times the pixel count. 4× needs a lot of VRAM and time."),
      note: c => upZ(c) && Number(c.v.scale) > 2 ? tt("Z-Image-Turbo is built for about 4 megapixels. Large factors can cause patterns or duplicated details.") : ""},
    {key: "mp", type: "mp", label: tt("Target size"), def: 4, min: 1, max: 16, step: 0.5, show: c => sizeBy(c) === "mp", presets: [[2, tt("Small")], [4, "2K"], [8, "4K"]],
      help: tt("Size of the finished image in megapixels, no matter how big the source is. At 16:9, 4 MP is about 2688 x 1536 pixels (2K) and 8 MP about 3840 x 2160 (4K)."),
      note: c => upZ(c) && Number(c.v.mp) > 4 ? tt("Z-Image-Turbo is built for about 4 megapixels. Above that, patterns or duplicated details can appear.") : ""},
    {key: "denoise", type: "range", label: tt("Creativity"), def: 0.33, min: 0.05, max: 0.6, step: 0.01, show: upZ,
      help: tt("How freely Z-Image-Turbo redraws. 0.15 to 0.25 stays close to the original. 0.25 to 0.35 invents more detail. Above 0.35 errors can appear, and an accurate image description helps then."),
      note: c => Number(c.v.denoise) > 0.35 ? tt("Above 0.35 you risk image errors. Enter an accurate image description below.") : ""},
    {key: "prompt", type: "prompt", label: tt("Image description (optional)"), show: upZ, ph: "A red lighthouse on a rocky coast at night ...",
      help: tt("Describes what is in the image, ideally the prompt it was created with. This keeps the image stable, especially at higher creativity. You can also leave it empty.")},
    {key: "color", type: "chips", label: tt("Color matching"), expert: true, def: "lab", options: [["lab", "LAB"], ["wavelet", "Wavelet"], ["adain", "AdaIN"], ["none", tt("Off")]],
      help: tt("Both upscalers shift brightness and colors on their own: in testing, dark images came out about 20 percent darker. Color matching restores the brightness and colors of the original. LAB matches the original most closely and is the default. Wavelet and AdaIN are alternatives if LAB shows color fringes on an image. Off shows the raw result.")},
    {key: "steps", type: "number", label: tt("Steps"), expert: true, half: true, min: 1, max: 30, step: 1, show: upZ, ph: tt("Default 5"), help: tt("Sampling steps of Z-Image-Turbo. 5 are enough, more rarely helps.")},
    {key: "seed", type: "seed", label: "Seed", expert: true, half: true, help: tt("Random value. The same seed with the same settings gives the same result. Empty means random.")},
  ],
  inpaint: [
    {key: "image", type: "files", accept: "image", label: tt("Image"), help: tt("The image you want to change. Drag it here or click “Edit” on a finished image. Then mark the area to be recreated in the image on the right.")},
    {key: "how", type: "chips", label: tt("What happens in the area?"), def: "new", options: [["new", tt("Create new")], ["refine", tt("Refine details")]],
      help: tt("Create new: the marked area is repainted following your instruction, for example to insert, replace or remove something. Refine details: the content stays as it is and gets more fine detail, for example skin texture, hair, fabric or a blurry spot. For this, only the crop around the mask is enlarged, reworked and put back. It helps most on an image that is already upscaled, because then there are enough pixels for the details.")},
    {key: "denoise", type: "range", label: tt("Strength"), def: 0.35, min: 0.15, max: 0.7, step: 0.01, show: c => c.v.how === "refine",
      help: tt("How strongly the area is reworked. 0.2 to 0.3 sharpens gently and keeps faces the safest. 0.35 to 0.45 adds noticeably more detail. From 0.5 the content changes visibly, and faces can look different."),
      note: c => Number(c.v.denoise) > 0.5 ? tt("From 0.5, faces and shapes can change visibly.") : ""},
    {key: "prompt", type: "prompt", label: tt("What should appear there?"), ph: c => c.v.how === "refine" ? tt("Optional, for example: detailed skin texture with visible pores, fine hair strands")
        : c.m && c.m.blind ? "A small brown dog sits on a wet cobblestone sidewalk, warm evening light, photo" : "Add a small brown dog sitting on the cobblestones",
      note: c => c.v.how === "refine" ? tt("Optional when refining. Leaving it empty adds general detail (skin, hair, fabric, crisp edges).")
        : c.m && c.m.blind ? tt("This model does not see the image. Describe what the area looks like afterwards: the new thing, what it stands on, the light. Everything you name gets painted in.") + (c.m.context_pack && !c.m.context ? tt(" With the model pack “zimage-control”, the new content also matches what surrounds the area.") : "") : "",
      help: tt("Describe the change as an instruction in English, for example “Add a red umbrella”, “Replace the shirt with a black leather jacket” or “Remove the person and fill in the background”. To remove something, mark its shadow and its reflection too. Only the marked area changes, the rest stays identical pixel for pixel. The model sees the area with its surroundings and matches lighting and perspective.")},
    {key: "rewrite", type: "toggle", label: tt("Rewrite prompt"), off: noWriter, show: c => c.v.how !== "refine",
      help: tt("Write briefly, in any language, what should happen in the marked area. A language model on the GPU machine looks at the image and turns it into the English instruction for the model, which takes about half a minute.")},
    {key: "model", type: "model", label: tt("Model"), help: tt("Qwen-Image 2.1 understands instructions most precisely and is the default. The Turbo variant is faster. FLUX.3 Klein is also fast and often inserts things a bit larger and bolder. MOSS-Image looks more photographic. Z-Image is the smallest: it does not see the image and needs a description of what the area looks like afterwards instead of an instruction. Krea is missing here because an image only sets the style there.")},
    {key: "loras", type: "loras", label: "LoRA", show: c => !!(c.meta && c.meta.lora_tab) && typeof loraList === "function" && loraList(c).length > 0,
      help: tt("Your own LoRAs for this model family (trained in the LoRA tab). Click one to add it, several can be combined. For it to take effect, the trigger word must be in the prompt. The slider sets the strength: 1.0 is normal, go to 1.2 if the likeness is too weak, and to 0.7 to 0.8 if images look stiff or exaggerated.")},
    {key: "refs", type: "files", accept: "image", multi: true, max: c => Math.max(0, (c.m ? c.m.max_refs : 1) - 1), label: tt("Reference image(s)"), show: c => c.v.how !== "refine" && !(c.m && c.m.blind),
      note: c => has(c, "refs") && c.m && !(c.m.ref_token && c.m.ref_token !== "style") ? tt("This model has no placeholders. Describe in words in the prompt what from the reference image should go into the area.") : "",
      help: tt("Images of objects, animals or people that should go into the marked area, for example the dog from another image onto the marked chair. Drag them in, pick them from the history with a click or upload them. Buttons for the placeholders then appear below the prompt, and one click inserts the right one: with Qwen the edited image is <image1> and the first reference image <image2>, with FLUX.3 Klein they are <ref_image_0> and <ref_image_1>. When you switch models, the placeholders adjust automatically. With “Rewrite prompt”, a short request in any language is enough.")},
    {key: "grow", type: "number", label: tt("Grow mask"), expert: true, half: true, def: 12, min: 0, max: 64, step: 1, help: tt("Your mask is enlarged by this many pixels on all sides so that the new content does not stick to the edge. Default 12.")},
    {key: "blur", type: "number", label: tt("Soft edge"), expert: true, half: true, def: 12, min: 0, max: 31, step: 1, help: tt("How wide the new area blends softly into the original. 0 gives a hard edge. Default 12.")},
    {key: "mp", type: "chips", label: tt("Processing size"), expert: true, def: 1, options: [[1, "Normal"], [1.5, tt("Fine")], [2, tt("Very fine")]],
      help: tt("A small area is rendered enlarged, together with its surroundings. For a large one the whole image is scaled down. Only the marked area goes back into the original. Normal is 1 megapixel. “Fine” or “Very fine” gives large areas more detail but takes longer.")},
    {key: "steps", type: "number", label: tt("Steps"), expert: true, half: true, min: 1, max: 80, step: 1, ph: tt("Default"), help: tt("Sampling steps. Empty uses the model's default.")},
    {key: "seed", type: "seed", label: "Seed", expert: true, half: true, help: tt("Random value. The same seed with the same settings gives the same result. Empty means random.")},
  ],
  vedit: [
    {key: "video", type: "files", accept: "video", label: "Video", slot: true,
      help: tt("The video you want to change. Drag it here or click “Edit” on a finished video. On the right you choose the time range and mark what should change. The original is always kept.")},
    {key: "op", type: "ops", label: tt("What should happen?"), def: "replace",
      help: tt("Replace: swap something marked for something else. Remove: make something marked disappear; without a mask, all people are cleared from the scene. Background: the subject stays, the surroundings are new. Instruction: describe a change in one sentence (weather, time of day, clothing, effects). Style: the whole video in a different look. Swap character: the person for another one from an image. Camera angle: the same scene from a different camera angle. Day to night: the same shot at night. Fill green screen: fill a green area in the video, for example a smartphone display, with another video or image. Cut out: separate the subject from the background (onto green, onto your own image or video, or as a mask). Sound effects: generate a matching audio track for the picture. Lip sync: the person speaks a voice recording. Extend frame: for example turn portrait into landscape, the edges are invented. Upscale, Frame interpolation and Deflicker improve the technical quality without changing the content.")},
    {key: "prompt", type: "prompt", label: c => veT(c, "plabel") + (veOp(c).key === "remove" && (veWrites(c) || vePaints(c)) ? " (optional)" : ""), ph: c => veT(c, "ph"), show: c => !!veT(c, "plabel"), note: c => veNote(c),
      help: c => veT(c, "phelp") + (veWrites(c) ? tt(" With “Rewrite prompt”, a short input in any language is enough: a language model looks at the video and turns it into a prompt in the model's format.") : tt(" Write in English, the models understand it most precisely."))},
    {key: "behind", type: "text", rows: 2, label: tt("What is behind it? (optional)"), ph: "Calm open sea with small waves in warm evening light", show: c => vePaints(c),
      help: tt("Describe what is visible once the thing is gone: the wall, the lawn, the sea, with light and color. Leave out the thing itself, or it gets painted again. Write in English. Without a description, the engine continues the surroundings on its own.")},
    {key: "refs", type: "files", accept: "image", label: c => veOp(c).rlabel, show: c => veRefs(c), sendIf: c => veRefOk(c),
      note: c => has(c, "refs") && !veRefOk(c) ? tt("The selected engine does not take a reference image. Set it to “Automatic”.") : "",
      help: c => tt("{0} Drag the image in, pick it from the history with a click or upload it.", veOp(c).rhelp)},
    {key: "sound", type: "files", accept: "audio", label: tt("Voice recording"), show: c => c.v.op === "lipsync",
      help: tt("The recording the person in the video should speak (up to 30 seconds). Best is a clean voice without music, for example from the “Speech” tab. The result will be as long as the recording. The video should show the face well.")},
    {key: "engine", type: "engines", label: tt("Engine"), show: c => veEngines(c).length > 2,
      help: tt("Each operation has an engine that did best in testing (Automatic). If a result does not fit, a second try with another one is worthwhile. Open the field to see what each engine is good at. The times were measured with a few seconds of video on an RTX 5090, smaller cards take longer.")},
    {key: "_orbit", type: "orbit", show: c => c.v.op === "angle" && veEngine(c) === "warp"},
    {key: "azimuth", type: "range", label: c => veEngine(c) === "recam" ? tt("Arc") : tt("Camera sideways"), def: 30, min: -60, max: 60, step: 5, unit: "°", show: c => c.v.op === "angle" && (veEngine(c) === "warp" || (veEngine(c) === "recam" && String(c.v.camera || "").startsWith("orbit"))),
      help: tt("The camera moves this many degrees sideways around the subject. Up to about 45 degrees looks best, beyond that the model has to invent more and more. Very small values (under 10) do little: if the new view is almost the same as the old one, the model often just returns the original.")},
    {key: "elevation", type: "range", label: tt("Camera higher or lower"), def: 0, min: -20, max: 30, step: 5, unit: "°", show: c => c.v.op === "angle" && veEngine(c) === "warp",
      help: tt("Positive values raise the camera (view from above), negative values lower it (view from below). +30 to −20 degrees works well.")},
    {key: "move", type: "toggle", label: tt("Camera move"), def: false, show: c => c.v.op === "angle" && veEngine(c) === "warp",
      help: tt("On: during the video the camera travels from the position set above to a second one. Off: the camera stays fixed at the new position.")},
    {key: "azimuth_end", type: "range", label: tt("Sideways at end"), def: -30, min: -60, max: 60, step: 5, unit: "°", show: c => c.v.op === "angle" && veEngine(c) === "warp" && !!c.v.move,
      help: tt("Where the camera is at the end of the video. The move starts gently and slows down gently.")},
    {key: "elevation_end", type: "range", label: tt("Height at end"), def: 0, min: -20, max: 30, step: 5, unit: "°", show: c => c.v.op === "angle" && veEngine(c) === "warp" && !!c.v.move,
      help: tt("How high the camera is at the end of the video.")},
    {key: "camera", type: "chips", label: tt("Camera motion"), def: "pan_right", show: c => c.v.op === "angle" && veEngine(c) === "recam",
      options: [["pan_right", tt("Pan right")], ["pan_left", tt("Pan left")], ["tilt_up", tt("Tilt up")], ["tilt_down", tt("Tilt down")], ["zoom_in", tt("Zoom in")], ["zoom_out", tt("Zoom out")], ["translate_up", tt("Move up")], ["translate_down", tt("Move down")], ["orbit_right", tt("Arc right")], ["orbit_left", tt("Arc left")]],
      help: tt("ReCamMaster reshoots the same action with a moving camera. It renders small (832×480, 81 frames at 16 frames per second, so a good 5 seconds) and is meant more for drafts.")},
    {key: "backdrop", type: "chips", label: tt("New background"), def: "green", show: c => c.v.op === "matte",
      options: [["green", tt("Green"), "#12b24a"], ["blue", tt("Blue"), "#1747d6"], ["black", tt("Black"), "#000"], ["white", tt("White"), "#fff"], ["image", tt("Image")], ["video", "Video"], ["matte", tt("Mask only")]],
      help: tt("The subject is cut out with soft edges (hair, motion blur) and placed in front of the chosen background. Green and blue are meant for video editing (chroma key). “Image” and “Video” put the subject directly in front of a file. “Mask only” returns the black and white video of the cutout. The mask is always saved next to the result as well.")},
    {key: "backdrop_image", type: "files", accept: "image", label: tt("Background image"), show: c => c.v.op === "matte" && c.v.backdrop === "image",
      help: tt("The image the subject should stand in front of. It is cropped to the size of the video.")},
    {key: "backdrop_video", type: "files", accept: "video", label: tt("Background video"), show: c => c.v.op === "matte" && c.v.backdrop === "video",
      help: tt("The video the subject should stand in front of. It is cropped to the size of the video, a shorter one plays in a loop.")},
    {key: "insert_kind", type: "chips", label: tt("What goes into the area?"), def: "video", options: [["video", "Video"], ["image", tt("Image")]], show: c => c.v.op === "screen",
      help: tt("The green area in the video, for example a smartphone display, a TV or a poster, is found in every frame and filled with your video or image, fitted in perspective. Whatever is in front of the area, such as a finger, stays in front. If the area is not green, mark it in the video on the right and it is tracked instead.")},
    {key: "insert_video", type: "files", accept: "video", label: tt("Video for the area"), show: c => c.v.op === "screen" && c.v.insert_kind !== "image",
      help: tt("This video plays in the green area. Drag it in, pick it from the history with a click or upload it, for example a screen recording of your app.")},
    {key: "insert_image", type: "files", accept: "image", label: tt("Image for the area"), show: c => c.v.op === "screen" && c.v.insert_kind === "image",
      help: tt("This image is shown in the green area. Drag it in, pick it from the history with a click or upload it, for example a screenshot.")},
    {key: "insert_fit", type: "chips", label: tt("Fit"), def: "cover", options: [["cover", tt("Fill")], ["contain", tt("Show whole picture")], ["stretch", tt("Stretch")]], show: c => c.v.op === "screen",
      help: tt("Fill: the area is covered completely, anything that sticks out is cut off. Show all: everything stays visible, the rest of the area turns black. Stretch: the image is distorted to the shape of the area.")},
    {key: "insert_rotate", type: "chips", label: tt("Rotate"), def: "0", options: [["0", "0°"], ["90", "90°"], ["180", "180°"], ["270", "270°"]], show: c => c.v.op === "screen",
      help: tt("Rotates the inserted image clockwise if it lies on its side or upside down in the area, for example with a smartphone held sideways.")},
    {key: "insert_timing", type: "chips", label: tt("If the video is shorter or longer"), def: "loop", options: [["loop", tt("Repeat")], ["hold", tt("Hold last frame")], ["stretch", tt("Stretch to length")]],
      show: c => c.v.op === "screen" && c.v.insert_kind !== "image",
      help: tt("Repeat: a shorter video starts over. Hold last frame: it stops at the end and stays there. Stretch to length: it is played faster or slower until it fits exactly. A longer video is cut off in the first two cases.")},
    {key: "insert_audio", type: "chips", label: tt("Audio of inserted video"), def: "none", options: [["none", tt("Leave out")], ["mix", tt("Mix in")], ["replace", tt("Replace original audio")]],
      show: c => c.v.op === "screen" && c.v.insert_kind !== "image",
      help: tt("Normally only the audio of your video is kept. You can mix in the audio of the inserted video or use it instead.")},
    {key: "key_color", type: "chips", label: tt("Color of the area"), expert: true, def: "auto", options: [["auto", tt("Green"), "#12b24a"], ["blue", tt("Blue"), "#1747d6"]], show: c => c.v.op === "screen",
      help: tt("Which color counts as the area. Green is the default. Blue for a blue screen. Any other kind of area you mark in the video on the right.")},
    {key: "key_tolerance", type: "range", label: tt("Tolerance"), expert: true, def: 0.5, min: 0, max: 1, step: 0.05, show: c => c.v.op === "screen",
      help: tt("How generously green is detected. Higher also picks up pale, dark or yellowish green, for example on a display in shadow. Go lower if other green in the picture gets replaced too.")},
    {key: "gloss", type: "range", label: tt("Keep reflections"), expert: true, def: 0.5, min: 0, max: 1, step: 0.05, show: c => c.v.op === "screen",
      help: tt("Highlights and reflections on the display remain as a brightening over the new picture. 0 turns this off, 1 keeps them fully.")},
    {key: "insert_brightness", type: "range", label: tt("Insert brightness"), expert: true, def: 1, min: 0.5, max: 1.5, step: 0.05, show: c => c.v.op === "screen",
      help: tt("Adjusts the brightness of the inserted picture to the scene. Below 1 is darker, for example for a display in a dark room.")},
    {key: "mix", type: "toggle", label: tt("Mix with original audio"), def: false, show: c => c.v.op === "foley",
      help: tt("Off: the generated sound effects replace the video's audio. On: they are mixed into the existing audio, for example if it already has speech.")},
    {key: "volume", type: "range", label: tt("Sound effects volume"), def: 1, min: 0.2, max: 2, step: 0.1, show: c => c.v.op === "foley",
      help: tt("1 is the volume as the model generates it.")},
    {key: "aspect_to", type: "chips", label: tt("Target aspect ratio"), def: "16:9", options: [["16:9", "16:9"], ["9:16", "9:16"], ["1:1", "1:1"], ["4:3", "4:3"], ["3:4", "3:4"], ["21:9", "21:9"]], show: c => c.v.op === "outpaint",
      help: tt("The video stays as it is. The model invents the missing edges left and right or top and bottom to match.")},
    {key: "position", type: "chips", label: tt("Place of the video"), def: "center", names: VE_PLACES, options: vePlaces, show: c => c.v.op === "outpaint",
      help: tt("Where the video sits in the new picture. With “Left”, all the new room appears on the right, for example so that a person has space to look into.")},
    {key: "scale", type: "chips", label: tt("Enlargement"), def: 2, options: [[1.5, dec("1.5×")], [2, "2×"], [3, "3×"]], show: c => c.v.op === "upscale",
      help: tt("SeedVR2 makes every frame bigger and sharper and looks at the neighboring frames so that nothing flickers. 2× turns 720p into about 1440p. Large factors and long videos take correspondingly longer.")},
    {key: "factor", type: "chips", label: tt("Frame interpolation"), def: 2, options: [[2, "2×"], [3, "3×"], [4, "4×"]], show: c => c.v.op === "interpolate",
      help: tt("This many frames are made from one. Without slow motion the frame rate goes up (24 becomes 48 frames per second, motion looks smoother). With slow motion the frame rate stays and the video becomes slower accordingly.")},
    {key: "slowmo", type: "toggle", label: tt("As slow motion"), def: false, show: c => c.v.op === "interpolate",
      help: tt("On: the frame rate stays, the video plays slower by the chosen factor (without audio). Off: the video keeps its length and becomes smoother.")},
    {key: "deflicker", type: "range", label: tt("Strength"), def: 1, min: 0.2, max: 1, step: 0.05, show: c => c.v.op === "deflicker",
      help: tt("Evens out brightness and color jumps between frames, as they appear in AI videos or after upscaling single frames. 1 is the full effect.")},
    {key: "rewrite", type: "toggle", label: tt("Rewrite prompt"), off: noWriter, def: true, show: c => veCanWrite(c) && !!veT(c, "plabel"),
      help: tt("A language model on the GPU machine looks at three frames of the video and your mask and writes the prompt in exactly the format the engine was trained on. So a short input in any language is enough, for example “red umbrella with white dots”. Takes about 20 seconds. You can then see the finished prompt in the log and in the job details. Turn it off if you write the prompt in the model's format yourself.")},
    {key: "audio", type: "chips", label: tt("Audio"), def: "keep", options: c => [["keep", "Original"], ...(veH3(c) ? [["new", tt("New from model")]] : []), ["none", tt("No audio")]], show: c => !["foley", "lipsync"].includes(c.v.op) && (!["interpolate"].includes(c.v.op) || !c.v.slowmo),
      help: tt("Original: the video's audio stays as it is. New from model: MiniMax H3 generates its own audio to match the new picture. No audio: silent.")},
    {key: "shape", type: "chips", label: tt("Selection shape"), def: "auto", options: [["auto", tt("Automatic")], ["outline", tt("Outline")], ["box", tt("Box")]], show: c => ["replace", "remove"].includes(c.v.op) && veSel(c) !== "none" && !(c.v.op === "remove" && ["ltx-fill", "void"].includes(veEngine(c))),
      help: tt("Outline: the new content takes exactly the shape of what you marked. Right if the new thing has the same shape (umbrella for umbrella, jacket for coat). Box: the new content is created in a box around what you marked and may have any shape (bicycle for barrel), but the close surroundings are repainted too. Automatic: with “Rewrite prompt” the language model decides based on your description, otherwise the outline applies. If it picks the box and no engine and no reference image are chosen, H3 Reference renders. The box also re-renders whatever is right next to it: if something similar leans there (a second bicycle), it can disappear in some frames. In that case, mark both. Removal by inpainting always uses the box, because an outline tells the model what used to be there.")},
    {key: "grow", type: "number", label: tt("Grow selection"), expert: true, half: true, min: -40, max: 80, step: 1, ph: tt("Default"), unit: "px", show: c => veSel(c) !== "none" && !veTool(c),
      help: tt("The tracked selection is enlarged by this many pixels on all sides so that no leftovers of the old content remain at the edge. Empty uses the default of the operation (Replace 10, Remove 18, with box 24, Background 4).")},
    {key: "blur", type: "number", label: tt("Soft edge"), expert: true, half: true, min: 0, max: 40, step: 1, ph: tt("Default"), unit: "px", show: c => (veSel(c) !== "none" && !veTool(c)) || c.v.op === "outpaint",
      help: tt("How wide the new area blends softly into the original. Empty uses the default (8, for Background 4).")},
    {key: "detail", type: "chips", label: tt("Processing size"), expert: true, def: "normal", options: [["fast", tt("Fast")], ["normal", "Normal"], ["fine", tt("Fine")]], show: c => !veUtil(c) && !veTool(c),
      help: tt("The size the model works at (Normal is 0.9 megapixels, 0.6 for VFX Edit and Reference and 0.5 for style transfer, because there the source video runs along as a second clip). With a selection in a large video, only the crop around the selection is rendered and put back into the original, so the video keeps its size. Fine gives more detail but needs more VRAM and time.")},
    {key: "crop", type: "chips", label: tt("Process only the crop"), expert: true, def: "auto", options: [["auto", tt("Automatic")], ["on", tt("Always")], ["off", tt("Never")]], show: c => veSel(c) !== "none" && !veUtil(c) && !veTool(c) && veEngine(c) !== "clean",
      help: tt("Automatic: if the video is larger than the processing size, only the surroundings of the selection are rendered (sharper). With a small selection, H3 Inpainting and Edit Anything always render only its surroundings and enlarge them up to three times for this: in the full picture a small object is too few pixels in size, and the model paints nothing useful there otherwise. Never: the model always sees the whole picture, good for reflections or shadows that are far from the selection.")},
    {key: "lora_strength", type: "range", label: tt("Strength of the change"), expert: true, def: 1, min: 0.5, max: 1.3, step: 0.05, show: c => ["vfx", "style", "swap", "ltx", "ltx-angle", "clean", "night", "ltx-fill"].includes(veEngine(c)),
      help: tt("How strongly the engine intervenes. 1 is normal. If motion changes too much with Style, 0.7 helps. If an instruction does not take, 1.1 to 1.2 helps.")},
    {key: "steps", type: "number", label: tt("Steps"), expert: true, half: true, min: 8, max: 40, step: 1, ph: "20", show: c => veH3(c), help: tt("Sampling steps for MiniMax H3. Empty uses 20.")},
    {key: "turbo", type: "toggle", label: tt("Turbo (8 instead of 20 steps)"), expert: true, show: c => c.v.op === "angle" && veEngine(c) === "warp",
      help: tt("Renders the new camera angle with an 8-step LoRA, almost twice as fast. In testing the result looked just as good.")},
    {key: "passes", type: "chips", label: tt("Passes"), expert: true, def: 2, options: [[1, tt("One (faster)")], [2, tt("Two (steadier)")]], show: c => veEngine(c) === "void",
      help: tt("VOID renders twice: the first pass removes, the second follows the motion of the first and keeps the result steadier. One is often enough and saves half the time.")},
    {key: "seed", type: "seed", label: "Seed", expert: true, half: true, show: c => !veUtil(c) && !["matanyone", "screen"].includes(veEngine(c)), help: tt("Random value. The same seed with the same settings gives the same result. Empty means random.")},
  ],
};
/* ---------------------------------------------------------------- Video editing: what each operation needs
   sel: "need" (does not work without a mask), "auto" (detected automatically, mask possible), "opt" (without a mask it applies to the whole frame), "none" */
const VE_OPS = [
  {key: "replace", cat: "content", name: tt("Replace"), desc: tt("Swap what you mark or insert something there"), sel: "need", plabel: tt("What should be visible there?"), ph: "A red umbrella with white polka dots",
    phelp: tt("Describe what should appear in the marked area, as if you were describing the finished picture: object, color, material."),
    rlabel: tt("Image of the new object"), rhelp: tt("Optional: an image of what should be inserted. The model takes its appearance and colors from it, for example the dog from another image for the marked spot on the chair.")},
  {key: "remove", cat: "content", name: tt("Remove"), desc: tt("Make what you mark disappear or clear the scene"), sel: "opt", plabel: tt("What should disappear?"), ph: "the black bicycle leaning against the stone wall on the left",
    phelp: tt("Name exactly what should go, with color and position in the picture (for example “the black bicycle leaning against the stone wall on the left”). The more precise, the more reliably the model hits the right thing. It fills the gap with what lies behind it.")},
  {key: "background", cat: "content", name: tt("Background"), desc: tt("Subject stays, the surroundings are new"), sel: "auto", plabel: tt("What should the new background look like?"), ph: "A wide sandy beach at golden hour, gentle waves, warm low sun",
    phelp: tt("Describe the place, the light and the mood. The foreground subject stays the original, frame by frame."),
    rlabel: tt("Image of the new background"), rhelp: tt("Optional: an image of the place that should appear as the background.")},
  {key: "edit", cat: "content", name: tt("Instruction"), desc: tt("Describe a change in one sentence"), sel: "opt", plabel: tt("What should change?"), ph: "Make it snow heavily, fresh snow covers the ground and the rooftops",
    phelp: tt("One English sentence: first the change, then, if needed, what should stay the same. Good for weather, time of day, clothing, colors, effects or additional objects. With a mask, only the marked area changes."),
    rlabel: tt("Reference image"), rhelp: tt("Optional: an image of what should go into the video, for example an animal, an object or a piece of clothing. In the prompt you refer to it as <Picture 1>, for instance: Put the dog from <Picture 1> on the chair. With an image, MiniMax H3 renders instead of LTX.")},
  {key: "restyle", cat: "look", name: tt("Style"), desc: tt("The video in a different look"), sel: "opt", plabel: tt("Which style?"), ph: "a hand-painted watercolor illustration with soft ink outlines",
    phelp: tt("Describe the look (for example watercolor, anime, clay figures, black and white film noir) or provide a style image below. Motion and composition stay."),
    rlabel: tt("Style image"), rhelp: tt("Optional: an image whose look the video should take on. The description can then stay empty.")},
  {key: "swap", cat: "content", name: tt("Swap character"), desc: tt("Swap a person for another one from an image"), sel: "none", plabel: tt("Notes (optional)"), ph: "Replace the woman in <Video 1> with the man in <Picture 1>. Keep the motion and the background.",
    phelp: tt("Usually the image of the new character is enough. Here you can say more precisely who gets replaced if several people are visible. In the text the video is called <Video 1> and the image <Picture 1>."),
    rlabel: tt("Image of the new character"), rhelp: tt("An image of the person or character who should appear in the video, ideally head to toe and well lit. Motion, camera and background come from the video.")},
  {key: "angle", cat: "look", name: tt("Camera angle"), desc: tt("The same scene from a different camera angle"), sel: "none",
    plabel: c => veEngine(c) === "ref" ? tt("Which camera?") : veEngine(c) === "recam" ? tt("What does the video show? (optional)") : tt("What is in the new field of view? (optional)"),
    ph: c => veEngine(c) === "ref" ? "a low angle from the left side, close to the ground, looking up" : veEngine(c) === "recam" ? "A woman with a blue umbrella walks through an old alley" : "The alley continues with more old stone houses",
    phelp: c => veEngine(c) === "ref" ? tt("Describe where the second camera is and where it looks (from above, from the side, close-up, wide shot). The model reshoots the scene, people, place and action stay recognizable. The result is a newly generated video, not an exact match.")
      : veEngine(c) === "recam" ? tt("A short description of the scene helps the model. You can also leave it empty.")
      : tt("You set the camera with the sliders. The new view is built from the depth of the video, and the model fills in what the old camera did not see. Here you can say what should be visible there. Leave it empty to let the model decide.")},
  {key: "night", cat: "look", name: tt("Day to night"), desc: tt("A daytime video becomes a night shot"), sel: "none", plabel: tt("What should the night look like? (optional)"), ph: "moonlit night, warm light in the windows, glowing street lamps",
    phelp: tt("Empty gives a moonlit night. With a description you set the light sources (street lamps, windows, neon, moon). Picture and motion stay, only the light changes. If something turns into another thing, such as an old car into a modern one, name it in the description too. “Rewrite prompt” does that by itself. Best up to about 4 seconds, in longer videos the light can drift.")},
  {key: "screen", cat: "content", name: tt("Fill green screen"), desc: tt("Fill a green area with video or image"), sel: "auto"},
  {key: "matte", cat: "tech", name: tt("Cut out"), desc: tt("Cut out the subject, choose any background"), sel: "auto", auto: "subject"},
  {key: "foley", cat: "sound", name: tt("Sound effects"), desc: tt("Generate sound effects that match the picture"), sel: "none", plabel: tt("What should be heard? (optional)"), ph: "rain on an umbrella, footsteps on wet cobblestones",
    phelp: tt("The model watches the video and generates sounds that are timed to the picture (footsteps, doors, rain, engines). If empty, it decides from the picture alone. A few keywords steer it. It generates no speech and no music. MMAudio handles up to 30 seconds in one go, LTX Foley up to 7.")},
  {key: "lipsync", cat: "sound", name: tt("Lip sync"), desc: tt("Person speaks a new audio recording"), sel: "none", plabel: tt("What does the video show? (optional)"), ph: "A woman talks to the camera",
    phelp: tt("Usually the voice recording is enough. A short description of the scene can help. The model regenerates the video (small, 832×480 at 25 frames per second), mouth and facial expressions follow the recording, posture and picture are based on the original.")},
  {key: "outpaint", cat: "look", name: tt("Extend frame"), desc: tt("Invent new edges, for example portrait to landscape"), sel: "none", plabel: tt("What is outside the frame? (optional)"), ph: "The street continues on both sides with old stone houses",
    phelp: tt("Leaving it empty continues the scene on its own. With a description you set what is visible in the new edges.")},
  {key: "upscale", cat: "tech", name: tt("Upscale"), desc: tt("Bigger and sharper with SeedVR2"), sel: "none"},
  {key: "interpolate", cat: "tech", name: tt("Frame interpolation"), desc: tt("Smoother or as slow motion"), sel: "none"},
  {key: "deflicker", cat: "tech", name: tt("Deflicker"), desc: tt("Smooth out flicker between frames"), sel: "none"}];
/* The operations are sorted into four groups in the form */
const VE_CATS = [["content", tt("Content")], ["look", "Look"], ["sound", tt("Audio")], ["tech", tt("Technical")]];
/* Engines: short name, what the engine can do, roughly how long it takes (5 seconds of video in 1280x704 on an RTX 5090, 3 seconds where it says so) */
const VE_ENGINE_INFO = {
  inpaint: ["H3 Inpainting", tt("Repaints only the marked area and keeps the rest most faithfully. Takes a reference image."), tt("2.5 to 5.5 min")],
  ref: [tt("H3 Reference"), tt("Reshoots the scene following the instruction. Inserts new things most convincingly and removes most cleanly."), tt("5 to 12 min")],
  ltx: ["LTX Edit Anything", tt("Fast. Leaves everything uninvolved exactly as it was, frame for frame, and can swap, add and remove."), tt("1 to 3 min")],
  vfx: ["H3 VFX Edit", tt("Changes the whole picture the most: weather, light, effects."), tt("about 6.5 min")],
  clean: ["LTX Clean Plate", tt("Clears people and everything moving from the scene. Needs no mask."), tt("about 1 min")],
  void: ["VOID", tt("Removes what you marked and sometimes its shadow and reflection along with it. Renders small and soft, 8 seconds at most."), tt("about 5 min")],
  "ltx-fill": [tt("LTX fill model"), tt("Fills the mask with matching background. Fast and sharp, but inserts nothing new."), tt("about 2 min")],
  style: [tt("H3 style transfer"), tt("Transfers the look from text or a style image. Motion and composition stay."), tt("about 4.5 min")],
  warp: ["H3 CrossView", tt("Rotates the camera by the set degrees or moves from one position to another."), tt("about 6 min for 3 s")],
  recam: ["ReCamMaster", tt("Fixed camera motion such as pan, zoom or arc. Low resolution, a good 5 seconds."), tt("about 10 min")],
  mmaudio: ["MMAudio", tt("Sound effects based on the picture, up to 30 seconds, even without text."), tt("about 1 min")],
  "ltx-foley": ["LTX Foley", tt("Up to 7 seconds and with a description. Quieter and thinner than MMAudio in testing."), tt("about 2 min")],
  film: ["FILM", tt("Careful, even with large movements."), tt("seconds")],
  rife: ["RIFE 4.26", tt("Very fast, good for calm movements."), tt("seconds")],
};
/* Overrides per operation: 1 is the text, 2 the duration */
const VE_ENGINE_BY_OP = {
  remove: {ref: {1: tt("Removes most cleanly, the background continues naturally."), 2: tt("about 5 min")},
    ltx: {1: tt("Reliably removes large objects. Small ones sometimes stay.")},
    inpaint: {1: tt("Repaints the spot, a bit softer than H3 Reference.")},
    vfx: {1: tt("For things that affect the whole picture, for example rain or fog.")},
    "ltx-fill": {1: tt("Fills the spot with background, even when the camera moves. Mark shadow and reflection too, otherwise they stay or something new appears above them.")}},
  replace: {ref: {1: tt("For new things with a different shape (bicycle for barrel). Places them into the scene most convincingly."), 2: tt("about 6 min")},
    ltx: {1: tt("Quickly swaps large objects of the same shape. Sometimes leaves small ones in place.")}},
  background: {inpaint: {1: tt("Clean edge, follows the description and takes an image of the place."), 2: tt("2.5 min for 3 s")},
    "ltx-fill": {1: tt("A bit faster. In testing a slight color residue remained at the edge.")}},
  outpaint: {inpaint: {1: tt("Adds matching edges, the original stays sharp."), 2: tt("2 min for 3 s")},
    "ltx-fill": {1: tt("Adds edges that match just as well, and a bit faster."), 2: tt("about 1 min")}},
  edit: {ref: {1: tt("Stays closest to the original, but has a weaker effect.")}},
  restyle: {ref: {1: tt("Reshoots the scene in the described style, more freely than style transfer.")}},
  angle: {ref: {1: tt("Reshoots the scene following your description of the camera."), 2: tt("3 min for 3 s")}},
};
/* Automatic picks between several engines. has: these are installed, nm: name of an engine, def: the default engine. Without a text the form names the engine that runs. */
const VE_AUTO_HELP = {
  edit: has => has("ltx", "vfx") && tt("The language model decides based on your text: a single object goes to LTX Edit Anything, the whole picture to H3 VFX Edit. “Rewrite prompt” must be on for this."),
  replace: has => has("inpaint", "ref") && tt("If the new thing fits within the outline of what you marked, H3 Inpainting renders. If it has a different shape, H3 Reference."),
  remove: (has, nm, def) => has("clean", def) && def !== "clean" && tt("With a selection, {0} renders. Without one, {1} clears the scene.", nm(def), nm("clean")),
};
/* Image models: family name, strength in one sentence, tags for the filter of the model overview */
const MODEL_FAMILY = {
  klein: ["FLUX.3 Klein", tt("Fast all-rounder, good for start images"), ["foto"]],
  krea: ["Krea 2", tt("Sharp and clean, references set the style"), ["foto"]],
  moss: ["MOSS-Image", tt("Looks like a real photo"), ["foto"]],
  qwen: ["Qwen-Image 2.1", tt("Edits most precisely"), ["foto"]],
  flux2: ["FLUX.2 dev", tt("Follows long prompts, blends many references"), ["foto"]],
  h3image: ["MiniMax H3 Image", tt("2K, clean lettering, editing"), ["foto", "design"]],
  zimage: ["Z-Image", tt("Photorealistic and very fast"), ["foto"]],
  ideogram4: ["Ideogram 4", tt("Lettering, posters, logos"), ["design"]],
  ideogram46: ["Ideogram 4.6", tt("Lettering and pixel-exact editing"), ["design"]],
  ernie: ["ERNIE-Image", tt("Text in images, posters, comics"), ["design"]],
  glm: ["GLM-Image", tt("Infographics and long text in images"), ["design"]],
  ming: ["Ming-Image", tt("Graphics, layout, user interfaces"), ["design"]],
};
const veOp = c => VE_OPS.find(o => o.key === c.v.op) || VE_OPS[0];
const veMeta = (c, op) => ((c.meta.vedit || {}).ops || []).find(o => o.key === (op || veOp(c).key)) || {engines: [], engine: ""};
const veEngine = c => { const m = veMeta(c); return m.engines.includes(c.v.engine) ? c.v.engine : m.engine; };
const veEngineOk = (c, k) => ((c.meta.vedit || {}).engines || []).some(e => e.key === k && e.installed);
const veEngines = c => { const m = veMeta(c), names = (c.meta.vedit || {}).engines || [];
  return [["", tt("Automatic")], ...m.engines.filter(k => veEngineOk(c, k)).map(k => [k, ((names.find(e => e.key === k) || {}).name || k).replace("MiniMax ", "")])]; };
const veH3 = c => ["inpaint", "vfx", "ref", "style", "swap", "warp"].includes(veEngine(c));
const veTool = c => ["matanyone", "mmaudio", "recam", "infinitetalk", "ltx-foley", "screen"].includes(veEngine(c));
const veT = (c, k) => { const v = veOp(c)[k]; return typeof v === "function" ? v(c) : v; };
const veUtil = c => ["seedvr2", "film", "rife", "raft"].includes(veEngine(c));
/* Which selection does the operation take? With a selection, every engine renders only its surroundings and puts the result into the original via the mask. */
const veSel = c => veOp(c).sel;
/* Only the engines on MiniMax H3 take a reference image. The field is always there for every operation with a reference image; for “Instruction”
   the server picks the matching engine on its own when an image is given. */
const VE_REF_ENGINES = ["inpaint", "vfx", "ref", "style", "swap"];
const veRefs = c => !!veOp(c).rlabel;
const veRefOk = c => veRefs(c) && (!c.v.engine || !veMeta(c).engines.includes(c.v.engine) || VE_REF_ENGINES.includes(c.v.engine));
const veLimit = c => ({mmaudio: 30, "ltx-foley": 7, infinitetalk: 30, matanyone: 60, screen: 60, recam: 5, void: 8, warp: 10})[veEngine(c)] || (veUtil(c) ? 60 : veH3(c) ? 15 : 10.5);       // this many seconds fit into one pass
const veCanWrite = c => !veUtil(c) && c.v.op !== "swap" && !["matanyone", "recam", "infinitetalk", "screen"].includes(veEngine(c));
const veWrites = c => veCanWrite(c) && !noWriter(c) && c.v.rewrite !== false;
/* When removing, these engines paint after a description of the empty spot instead of following an instruction */
const vePaints = c => veOp(c).key === "remove" && ["ltx-fill", "inpaint", "void"].includes(veEngine(c)) && !veWrites(c);
function veNote(c) {
  const e = veEngine(c), o = veOp(c).key;
  if (veWrites(c)) return "";                       // the language model puts the input into the right format itself
  if (e === "ltx" && o !== "remove") return tt("Edit Anything understands four commands: “Replace … with …”, “Add a …”, “Remove …” and “Restyle … into … style”. Name the target exactly, with color and position in the picture.");
  if (vePaints(c)) return tt("Not needed for a marked area: {0} fills it and does not read this text.", VE_ENGINE_INFO[e][0]);
  if (e === "clean") return tt("All people and everything that moves disappear, without any text. Naming something else here does not always help, marking it does.");
  if (o === "remove") return tt("Name it in English and precisely, with color and position in the picture, for example “the black bicycle leaning against the wall on the left”. Short phrases like “the bike” often do not take.");
  return "";
}
