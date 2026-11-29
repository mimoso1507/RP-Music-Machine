// Pestañas de los modos: Estilos, Looper, Sampler, Grabador y Extras.
"use strict";

let MS = null;            // estado de /api/modes
const act = (action, arg) => api("/api/action", { action, arg: arg || 0 });
const fmtS = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const btn = (label, onclick, cls = "") => el("button", { class: cls, onclick }, label);

function field(label, input) { return el("label", {}, label, input); }
function sel(opts, value, onchange) {
  const s = el("select", {}, ...opts.map(([v, t]) => el("option", { value: v, selected: String(v) === String(value) }, t)));
  s.addEventListener("change", () => onchange(s.value));
  return s;
}
function num(value, min, max, step, onchange) {
  const i = el("input", { type: "number", min, max, step: step || 1, value });
  i.addEventListener("change", () => onchange(+i.value));
  return i;
}
function chk(label, value, onchange) {
  const i = el("input", { type: "checkbox", checked: value });
  i.addEventListener("change", () => onchange(i.checked));
  return el("label", { class: "chk" }, i, " " + label);
}
function saveSet(section, key, value) {
  return api("/api/modes/settings", { [section]: { [key]: value } }).then(() => refreshModes());
}

async function refreshModes() {
  MS = await api("/api/modes");
  const tab = document.querySelector(".tab.on")?.id;
  if (tab === "estilos") renderStyles();
  if (tab === "looper") renderLooper();
  if (tab === "sampler") renderSampler();
  if (tab === "grabador") renderRecorder();
  if (tab === "extras") renderExtras();
}
document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => {
  if (["estilos", "looper", "sampler", "grabador", "extras"].includes(b.dataset.tab)) setTimeout(refreshModes, 30);
}));
setInterval(() => { const ae = document.activeElement; if (ae && ["INPUT", "SELECT", "TEXTAREA"].includes(ae.tagName)) return; if (!document.hidden && ["looper", "sampler", "grabador", "estilos"].includes(document.querySelector(".tab.on")?.id)) refreshModes().catch(() => {}); }, 1200);

// ---------------- Estilos ----------------
const PARTS = [["style_main_a", "Main A"], ["style_main_b", "Main B"], ["style_main_c", "Main C"], ["style_main_d", "Main D"],
  ["style_intro_a", "Intro A"], ["style_intro_b", "Intro B"], ["style_intro_c", "Intro C"], ["style_break", "Break"],
  ["style_end_a", "Ending A"], ["style_end_b", "Ending B"], ["style_end_c", "Ending C"]];
async function renderStyles() {
  const v = MS.style;
  $("#st-now").innerHTML = "";
  $("#st-now").append(el("div", { class: "big-now" }, v.name), el("div", { class: "chips" },
    el("span", { class: "chip" }, `${v.tempo} BPM`), el("span", { class: "chip" }, `Tono ${v.key >= 0 ? "+" : ""}${v.key}`),
    el("span", { class: "chip" }, `Acorde ${v.chord || "—"}`), el("span", { class: "chip " + (v.playing ? "on" : "") }, v.playing ? `▶ ${v.section}` : "detenido"),
    el("span", { class: "chip" }, v.loaded ? "con archivo" : "sin archivo")));
  const b = $("#st-btns");
  b.innerHTML = "";
  b.append(btn(v.playing ? "Stop" : "Play", () => act("style_play").then(refreshModes), "primary"), btn("Sync Start", () => act("style_sync")));
  for (const [a, t] of PARTS) {
    const key = a.slice(6);
    const ok = v.parts.includes(key);
    const x = btn(t, () => { if (MS.panel_mode !== "styles") act("panel_mode", 2).then(() => act(a)); else act(a); });
    x.disabled = !ok && v.loaded;
    b.append(x);
  }
  b.append(btn("Tempo −", () => act("style_tempo_down")), btn("Tempo +", () => act("style_tempo_up")),
    btn("Tono −", () => act("style_key_down")), btn("Tono +", () => act("style_key_up")), btn("Tap tempo", () => act("tap_tempo")));
  const list = await api("/api/styles");
  const box = $("#st-list");
  box.innerHTML = "";
  if (!list.files.length) box.append(el("p", { class: "hint" }, "Sin estilos. Sube un archivo .sty."));
  for (const f of list.files) {
    box.append(el("div", { class: "item" }, el("div", { class: "grow" }, el("b", {}, (f.fav ? "★ " : "") + f.name.replace(/\.[^.]+$/, "")),
      f.name === list.current ? el("small", {}, " (cargado)") : null),
      btn("Cargar", () => api("/api/styles/load", { name: f.name }).then(() => { toast("Estilo cargado"); refreshModes(); }), "small primary"),
      btn(f.fav ? "★" : "☆", () => api("/api/styles/fav", { name: f.name }).then(refreshModes), "small"),
      btn("Borrar", () => confirm("¿Borrar " + f.name + "?") && api("/api/styles?name=" + encodeURIComponent(f.name), undefined, "DELETE").then(refreshModes), "small danger")));
  }
  const mix = await api("/api/style/mixer");
  const mb = $("#st-mix");
  mb.innerHTML = "";
  for (const c of mix.channels) {
    const r = el("input", { type: "range", min: 0, max: 127, value: Math.round(c.volume * 100), disabled: !c.used });
    r.addEventListener("input", debounce(() => api("/api/style/mixer", { ch: c.ch, volume: r.value / 100 }), 120));
    mb.append(el("div", { class: "mixrow" }, el("b", {}, c.name + (c.used ? "" : " (vacío)")), r,
      btn(c.muted ? "Silenciado" : "Activo", () => api("/api/style/mixer", { ch: c.ch, muted: !c.muted }).then(renderStyles), c.muted ? "small danger" : "small")));
  }
  const st = MS.style_cfg;
  const set = $("#st-set");
  set.innerHTML = "";
  set.append(
    field("Acordes", sel([["fingered", "Completos (fingered)"], ["single", "Un dedo"]], st.chord_mode, (x) => api("/api/modes/settings", { styles: { chord_mode: x } }))),
    field("Punto de división (nota MIDI)", num(st.split, 0, 127, 1, (x) => api("/api/modes/settings", { styles: { split: x } }))),
    field("Cambios de parte", sel([["instant", "Instantáneo"], ["beat", "Siguiente beat"], ["bar", "Siguiente compás"]], st.quantize, (x) => api("/api/modes/settings", { styles: { quantize: x } }))),
    field("Volumen del estilo", num(st.volume, 0, 1.5, 0.1, (x) => api("/api/modes/settings", { styles: { volume: x } }))));
}
$("#st-file").addEventListener("change", async (e) => {
  for (const f of e.target.files) {
    const fd = new FormData();
    fd.append("file", f);
    const r = await fetch("/api/styles", { method: "POST", body: fd });
    const j = await r.json().catch(() => ({}));
    toast(j.ok ? "Subido: " + f.name : (j.error || "Error"));
  }
  e.target.value = "";
  refreshModes();
});

// ---------------- Looper ----------------
const LSTATE = { empty: "vacía", armed: "lista", rec: "GRABANDO", play: "suena", over: "SOBREGRABANDO", paused: "en pausa" };
function drawWave(canvas, wave, pos) {
  const c = canvas.getContext("2d");
  c.clearRect(0, 0, canvas.width, canvas.height);
  c.fillStyle = "#5aa8ff";
  const mid = canvas.height / 2;
  wave.forEach(([lo, hi], i) => {
    const x = (i / wave.length) * canvas.width;
    c.fillRect(x, mid - hi * mid, Math.max(1, canvas.width / wave.length), Math.max(1, (hi - lo) * mid));
  });
  if (pos != null) { c.fillStyle = "#f0a020"; c.fillRect(pos * canvas.width, 0, 2, canvas.height); }
}
async function renderLooper() {
  const lp = MS.looper;
  $("#lp-info").textContent = `Memoria ${lp.mem_mb}/${lp.mem_max_mb} MB · largo ${lp.loop_beats ? lp.loop_beats + " pulsos" : "libre"}${lp.warning ? " · " + lp.warning : ""}`;
  const box = $("#lp-tracks");
  box.innerHTML = "";
  for (const t of lp.tracks) {
    const cv = el("canvas", { width: 600, height: 50, class: "wave" });
    const kind = t.kind ? t.kind.toUpperCase() : (lp.kind || "audio").toUpperCase();
    const vol = el("input", { type: "range", min: 0, max: 100, value: Math.round(t.vol * 100) });
    vol.addEventListener("input", debounce(() => api(`/api/looper/${t.i}`, { volume: vol.value / 100 }), 120));
    box.append(el("div", { class: "track " + t.state },
      el("div", { class: "row" }, el("b", {}, `Pista ${t.i + 1}`), el("span", { class: "chip" }, kind), el("span", { class: "chip " + (t.state === "play" ? "on" : "") }, LSTATE[t.state]),
        el("small", {}, t.audio_s ? `${t.audio_s} s` : t.events ? `${t.events} eventos` : "")),
      cv,
      el("div", { class: "row" },
        btn(t.state === "empty" ? "Grabar" : t.state === "play" ? "Sobregrabar" : "Parar / seguir", () => api(`/api/looper/${t.i}`, { op: "press" }).then(refreshModes), "primary small"),
        btn("Deshacer", () => api(`/api/looper/${t.i}`, { op: "undo" }).then(refreshModes), "small"),
        btn("Rehacer", () => api(`/api/looper/${t.i}`, { op: "redo" }).then(refreshModes), "small"),
        btn(t.muted ? "Activar" : "Silenciar", () => api(`/api/looper/${t.i}`, { muted: !t.muted }).then(refreshModes), "small"),
        btn("Solo", () => api(`/api/looper/${t.i}`, { op: "solo" }).then(refreshModes), "small"),
        btn("Pausa", () => api(`/api/looper/${t.i}`, { op: "pause" }).then(refreshModes), "small"),
        btn("Duplicar largo", () => api(`/api/looper/${t.i}`, { op: "double" }).then(refreshModes), "small"),
        t.kind === "midi" ? btn("Transp. +1", () => api(`/api/looper/${t.i}`, { op: "transpose_up" }), "small") : null,
        t.kind === "midi" ? btn("Transp. −1", () => api(`/api/looper/${t.i}`, { op: "transpose_down" }), "small") : null,
        t.kind === "midi" ? btn("Cuantizar", () => api(`/api/looper/${t.i}`, { op: "quantize" }), "small") : null,
        btn("Exportar", () => { window.location = `/api/looper/export/${t.i}`; }, "small"),
        btn("Borrar", () => api(`/api/looper/${t.i}`, { op: "clear" }).then(refreshModes), "small danger")),
      el("div", { class: "slider mini" }, el("label", {}, "Volumen"), vol, el("span", {}, Math.round(t.vol * 100))),
      t.state === "empty" ? el("div", { class: "row" }, sel([["audio", "Audio"], ["midi", "MIDI"]], t.kind || lp.kind, (k) => api(`/api/looper/${t.i}`, { kind: k }))) : null));
    if (t.audio_s) api(`/api/looper/wave/${t.i}?w=300`).then((w) => drawWave(cv, w.wave, null));
  }
  const set = $("#lp-set");
  set.innerHTML = "";
  const S = MS.settings.looper;
  set.append(
    field("Pistas nuevas", sel([["audio", "Audio"], ["midi", "MIDI"]], S.kind, (v) => saveSet("looper", "kind", v))),
    field("Largo del primer loop", sel([[0, "Libre (segundo toque)"], [1, "1 compás"], [2, "2 compases"], [4, "4 compases"], [8, "8 compases"]], S.bars, (v) => saveSet("looper", "bars", +v))),
    field("Cuenta previa (compases)", num(S.count_in, 0, 2, 1, (v) => saveSet("looper", "count_in", v))),
    field("Entrada a las pistas", sel([["bar", "Siguiente compás"], ["beat", "Siguiente pulso"]], S.quant, (v) => saveSet("looper", "quant", v))),
    field("Latencia de entrada (ms)", num(S.latency_ms, 0, 200, 1, (v) => saveSet("looper", "latency_ms", v))),
    field("Memoria máxima (MB)", num(S.mem_mb, 10, 250, 10, (v) => saveSet("looper", "mem_mb", v))));
  const sl = $("#lp-slots");
  sl.innerHTML = "";
  for (let n = 1; n <= 4; n++) sl.append(el("span", { class: "chip" }, `Espacio ${n}`), btn("Guardar", () => api(`/api/looper/slot/save/${n}`, {}).then(() => toast("Guardado")), "small"),
    btn("Cargar", () => api(`/api/looper/slot/load/${n}`, {}).then((j) => toast(j.done ? "Cargado" : "Vacío")), "small"));
}
$("#lp-bounce").addEventListener("click", async () => { const j = await api("/api/looper/bounce", {}); toast(j.done ? "Mezclado" : "Hacen falta 2 pistas de audio"); refreshModes(); });
document.querySelectorAll("[data-act]").forEach((b) => b.addEventListener("click", () => act(b.dataset.act).then(refreshModes)));

// ---------------- Sampler ----------------
let padSel = 0;
async function renderSampler() {
  const sp = MS.sampler;
  $("#sp-kit").textContent = sp.kit + (sp.busy ? " · preparando…" : "");
  const kits = $("#sp-kits");
  kits.innerHTML = "";
  kits.append(sel([["", "— elegir kit —"], ...sp.kits.map((k) => [k, k])], "", (k) => k && api("/api/sampler/kit/load", { name: k }).then(refreshModes)),
    btn("Nuevo", () => { const n = prompt("Nombre del kit nuevo"); n && api("/api/sampler/kit/new", { name: n }).then(refreshModes); }, "small"),
    btn("Guardar", () => { const n = prompt("Guardar como", sp.kit); n && api("/api/sampler/kit/save", { name: n }).then(() => { toast("Kit guardado"); refreshModes(); }); }, "small primary"),
    btn("Borrar", () => confirm("¿Borrar el kit " + sp.kit + "?") && api("/api/sampler/kit/delete", { name: sp.kit }).then(refreshModes), "small danger"),
    btn("Exportar .sf2", () => { window.location = "/api/sampler/export"; }, "small"));
  const g = $("#sp-pads");
  g.innerHTML = "";
  for (const p of sp.pads) {
    const b = el("button", { class: `pad ${p.has ? "has" : ""} ${sp.playing.includes(p.i) ? "on" : ""} ${p.i === padSel ? "sel" : ""}` },
      el("b", {}, `${p.i + 1}  ${p.name}`), el("small", {}, p.has ? `${p.secs}s · ${p.mode}` : "vacío"));
    const down = (e) => { e.preventDefault(); padSel = p.i; api(`/api/sampler/pad/${p.i}`, { trigger: true }); renderSamplerEdit(); };
    const up = () => api(`/api/sampler/pad/${p.i}`, { release: true });
    b.addEventListener("pointerdown", down);
    b.addEventListener("pointerup", up);
    b.addEventListener("pointerleave", () => { if (p.mode === "hold" || p.mode === "loop") up(); });
    g.append(b);
  }
  renderSamplerEdit();
}
async function renderSamplerEdit() {
  const sp = MS.sampler;
  const p = sp.pads[padSel];
  $("#sp-sel").textContent = `${padSel + 1}${sp.cap !== "idle" ? " · " + (sp.cap === "armed" ? "esperando sonido" : "GRABANDO") : ""}`;
  const post = (data) => api(`/api/sampler/pad/${padSel}`, data).then(refreshModes);
  const e = $("#sp-edit");
  e.innerHTML = "";
  e.append(
    el("div", { class: "row" },
      btn(sp.cap === "rec" ? "Parar grabación" : "Grabar", () => api("/api/sampler/capture", sp.cap === "rec" ? { op: "stop" } : { pad: padSel }).then((j) => { if (j.warning) toast(j.warning); refreshModes(); }), "primary small"),
      btn("Grabar al sonar", () => api("/api/sampler/capture", { pad: padSel, level: true }).then((j) => { if (j.warning) toast(j.warning); refreshModes(); }), "small"),
      el("label", { class: "upload" }, el("span", {}, "Importar WAV"), el("input", { type: "file", accept: ".wav", onchange: async (ev) => {
        const fd = new FormData(); fd.append("file", ev.target.files[0]);
        const r = await fetch(`/api/sampler/pad/${padSel}/wav`, { method: "POST", body: fd });
        const j = await r.json().catch(() => ({})); toast(j.ok ? "Importado" : j.error || "Error"); refreshModes(); } })),
      sel([["", "Desde looper…"], ...[0, 1, 2, 3, 4, 5, 6, 7].map((i) => [i, `Pista ${i + 1}`])], "", (v) => v !== "" && api(`/api/sampler/pad/${padSel}/from`, { source: "looper", track: +v }).then(refreshModes))),
    el("div", { class: "row" },
      btn("Recortar silencio", () => post({ edit: "silence_trim" }), "small"), btn("Normalizar", () => post({ edit: "normalize" }), "small"),
      btn("Invertir", () => post({ edit: "reverse" }), "small"), btn("Fundido", () => post({ edit: "fade", fade_in: 0.01, fade_out: 0.1 }), "small"),
      btn("Bucle suave", () => post({ edit: "loop_xfade", xfade: 0.03 }), "small"), btn("Deshacer", () => post({ undo: true }), "small"),
      btn(sp.chromatic === padSel ? "Teclado = pads" : "Tocar en el teclado", () => post({ chromatic: true }), "small"),
      btn("Borrar pad", () => post({ edit: "clear" }), "small danger")),
    field("Nombre", (() => { const i = el("input", { type: "text", value: p.name, maxlength: 20 }); i.addEventListener("change", () => post({ name: i.value })); return i; })()),
    field("Modo", sel([["once", "Una vez"], ["hold", "Mientras se pulsa"], ["loop", "Bucle mientras se pulsa"], ["toggle", "Alternar (bucle)"]], p.mode, (v) => post({ mode: v }))),
    field("Grupo de corte (0 = ninguno)", num(p.group, 0, 127, 1, (v) => post({ group: v }))),
    field("Nota base (60 = Do central)", num(p.root, 0, 127, 1, (v) => post({ root: v }))),
    field("Afinación (centésimas)", num(p.tune, -1200, 1200, 5, (v) => post({ tune: v }))),
    field("Ataque (s)", num(p.attack, 0, 5, 0.01, (v) => post({ attack: v }))),
    field("Release (s)", num(p.release, 0, 10, 0.01, (v) => post({ release: v }))),
    field("Filtro (Hz, 0 = abierto)", num(p.filter, 0, 20000, 100, (v) => post({ filter: v }))),
    field("Ganancia (dB)", num(p.gain_db, -60, 12, 1, (v) => post({ gain_db: v }))));
  const cv = $("#sp-wave");
  const w = await api(`/api/sampler/wave/${padSel}?w=300`);
  drawWave(cv, w.wave, null);
  const set = $("#sp-set");
  set.innerHTML = "";
  const S = MS.settings.sampler;
  set.append(
    field("Disparo de los pads", sel([["instant", "Instantáneo"], ["beat", "Siguiente pulso"], ["bar", "Siguiente compás"]], S.quant, (v) => saveSet("sampler", "quant", v))),
    field("Umbral de 'grabar al sonar'", num(S.threshold, 0.005, 0.9, 0.01, (v) => saveSet("sampler", "threshold", v))),
    chk("Recortar el silencio al grabar", S.auto_trim, (v) => saveSet("sampler", "auto_trim", v)),
    chk("Normalizar al grabar", S.auto_norm, (v) => saveSet("sampler", "auto_norm", v)));
}

// ---------------- Grabador ----------------
async function renderRecorder() {
  const r = await api("/api/recorder");
  $("#rc-info").textContent = r.active ? (r.state === "count" ? "cuenta previa…" : "grabando " + fmtS(r.elapsed)) : r.playing ? "reproduciendo" : (r.project || "listo");
  const b = $("#rc-btns");
  b.innerHTML = "";
  b.append(btn(r.active ? "Parar grabación" : "Grabar", () => act("rec_toggle").then(renderRecorder), "primary"),
    btn(r.playing ? "Parar" : "Reproducir", () => api("/api/recorder/" + (r.playing ? "stop" : "play"), {}).then(renderRecorder)),
    btn("Sobregrabar", () => act("rec_overdub").then(renderRecorder)), btn("Marcador", () => api("/api/recorder/marker", {}).then(renderRecorder)),
    btn("Cuantizar 1/16", () => api("/api/recorder/quantize", { grid: "1/16" }).then(renderRecorder)),
    btn("Cuantizar 1/8", () => api("/api/recorder/quantize", { grid: "1/8" }).then(renderRecorder)));
  const lv = $("#rc-level");
  lv.classList.toggle("hidden", !r.audio_in);
  lv.firstElementChild.style.width = Math.min(100, r.level * 100) + "%";
  lv.firstElementChild.style.background = r.clip ? "#e5484d" : "#2fbf71";
  const tb = $("#rc-tracks");
  tb.innerHTML = "";
  if (r.warning) tb.append(el("p", { class: "hint" }, "⚠ " + r.warning));
  r.tracks.forEach((t, i) => {
    tb.append(el("div", { class: "item" }, el("div", { class: "grow" }, el("b", {}, t.name), el("small", {}, ` ${t.notes} notas${t.muted ? " · silenciada" : ""}`)),
      sel([[-1, "Canal original"], ...Array.from({ length: 16 }, (_, c) => [c, "Canal " + (c + 1)])], t.out == null ? -1 : t.out, (v) => api(`/api/recorder/track/${i}`, { out: +v })),
      btn(t.muted ? "Activar" : "Silenciar", () => api(`/api/recorder/track/${i}`, { muted: !t.muted }).then(renderRecorder), "small"),
      btn("Renombrar", () => { const n = prompt("Nombre de la pista", t.name); n && api(`/api/recorder/track/${i}`, { name: n }).then(renderRecorder); }, "small"),
      btn("Borrar", () => api(`/api/recorder/track/${i}`, undefined, "DELETE").then(renderRecorder), "small danger")));
  });
  if (r.markers.length) tb.append(el("div", { class: "chips" }, ...r.markers.map(([b2, n], i) => el("button", { class: "chip", onclick: () => api("/api/recorder/jump", { i }) }, `${n} · ${b2.toFixed(1)}`))));
  const fb = $("#rc-files");
  fb.innerHTML = "";
  if (!r.files.length) fb.append(el("p", { class: "hint" }, "Todavía no hay tomas."));
  for (const f of r.files) {
    const base = f.name.replace(/\.mid$/, "");
    fb.append(el("div", { class: "item" }, el("div", { class: "grow" }, el("b", {}, base), el("small", {}, ` ${f.kb} KB${f.wav ? " · WAV" : ""}${f.in ? " · audio entrada" : ""}`)),
      btn("Abrir", () => api("/api/recorder/load", { name: base }).then(renderRecorder), "small primary"),
      el("a", { href: `/api/recordings/${f.name}`, class: "small", download: f.name }, "MIDI"),
      f.wav ? el("a", { href: `/api/recordings/${base}.wav`, class: "small", download: base + ".wav" }, "WAV") : btn("Crear WAV", () => api("/api/recorder/render", { name: base }).then(() => toast("Convirtiendo… puede tardar")), "small"),
      f.in ? el("a", { href: `/api/recordings/${base}.in.wav`, class: "small", download: base + ".in.wav" }, "Audio") : null,
      btn("Renombrar", () => { const n = prompt("Nombre nuevo", base); n && api("/api/recorder/rename", { old: base, new: n }).then(renderRecorder); }, "small"),
      btn("Borrar", () => confirm("¿Borrar " + base + "?") && api(`/api/recordings/${f.name}`, undefined, "DELETE").then(renderRecorder), "small danger")));
  }
  const S = MS ? MS.settings.recorder : null;
  const set = $("#rc-set");
  if (S && !set.dataset.ready) {
    set.dataset.ready = 1;
    set.append(
      field("Cuenta previa (compases)", num(S.count_in, 0, 2, 1, (v) => saveSet("recorder", "count_in", v))),
      chk("Clic durante la cuenta", S.click, (v) => saveSet("recorder", "click", v)),
      field("Empezar a grabar", sel([["instant", "Al instante"], ["beat", "En el siguiente pulso"], ["bar", "En el siguiente compás"]], S.quant, (v) => saveSet("recorder", "quant", v))),
      field("Pre-grabación (s, solo al instante)", num(S.preroll_s, 0, 4, 0.5, (v) => saveSet("recorder", "preroll_s", v))),
      chk("Grabar también el audio de la tarjeta USB", S.audio_in, (v) => saveSet("recorder", "audio_in", v)),
      chk("Convertir a WAV al terminar (tarda en la Pi)", S.auto_render, (v) => saveSet("recorder", "auto_render", v)),
      chk("Grabar la salida del estilo en su pista", S.style_track, (v) => saveSet("recorder", "style_track", v)));
  }
}

// ---------------- Extras ----------------
function renderExtras() {
  const A = MS.settings.arp;
  const a = $("#ex-arp");
  a.innerHTML = "";
  a.append(chk("Arpegiador encendido", MS.arp.on, async (v) => { await act("arp_toggle"); refreshModes(); }),
    field("Patrón", sel(Object.entries(MS.patterns), A.pattern, (v) => saveSet("arp", "pattern", v))),
    field("Velocidad", sel(MS.rates.map((r) => [r, r]), A.rate, (v) => saveSet("arp", "rate", v))),
    field("Octavas", num(A.octaves, 1, 4, 1, (v) => saveSet("arp", "octaves", v))),
    field("Duración de la nota", num(A.gate, 0.1, 1, 0.1, (v) => saveSet("arp", "gate", v))),
    chk("Mantener (aunque sueltes las teclas)", A.hold, (v) => saveSet("arp", "hold", v)),
    field("Canal de salida (0-15)", num(A.ch, 0, 15, 1, (v) => saveSet("arp", "ch", v))));
  const m = $("#ex-metro");
  m.innerHTML = "";
  m.append(chk("Metrónomo", MS.metro.on, () => act("metro_toggle").then(refreshModes)),
    field("Volumen del clic", num(MS.metro.volume, 1, 127, 1, (v) => saveSet("metronome", "volume", v))),
    chk("Acento en el primer pulso", MS.metro.accent, (v) => saveSet("metronome", "accent", v)),
    field("Tempo (BPM)", num(Math.round(MS.bpm), 30, 300, 1, async (v) => { await act("tap_tempo"); })),
    btn("Tap tempo (toca 3 veces)", () => act("tap_tempo").then(refreshModes), "small"));
  const f = $("#ex-favs");
  f.innerHTML = "";
  if (!MS.favorites.length) f.append(el("p", { class: "hint" }, "Sin favoritos. Botón 11 en Sintetizador marca el instrumento actual."));
  MS.favorites.forEach((x, i) => f.append(el("div", { class: "item" }, el("div", { class: "grow" }, el("b", {}, "★ " + (x.name || x.prog)), el("small", {}, ` ${x.sf} ${x.bank}:${x.prog}`)),
    btn("Quitar", () => api(`/api/favorites/${i}`, undefined, "DELETE").then(refreshModes), "small danger"))));
  const au = $("#ex-audio");
  au.innerHTML = "";
  const I = MS.settings.audio_in;
  au.append(field("Dispositivo (vacío = la misma tarjeta USB)", (() => { const i = el("input", { type: "text", value: I.device, placeholder: "plughw:CARD=...,DEV=0" }); i.addEventListener("change", () => saveSet("audio_in", "device", i.value)); return i; })()),
    field("Canales", sel([[1, "Mono"], [2, "Estéreo"]], I.channels, (v) => saveSet("audio_in", "channels", +v))),
    field("Latencia de entrada (ms)", num(I.latency_ms, 0, 200, 1, (v) => saveSet("audio_in", "latency_ms", v))),
    el("p", { class: "hint" }, "El audio de la tarjeta se graba y se reproduce, pero no se escucha en vivo por FluidSynth: usa el monitoreo directo de tu tarjeta."));
}
