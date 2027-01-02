// Interfaz web de RP MIDI Studio (sin dependencias, funciona sin internet).
"use strict";

const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));
const el = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "checked" || k === "selected" || k === "disabled") e[k] = !!v;
    else e.setAttribute(k, v);
  }
  for (const kid of kids.flat()) if (kid != null) e.append(kid.nodeType ? kid : document.createTextNode(kid));
  return e;
};

let CFG = null, ACTIONS = {}, ACT_CH = [], SFS = [], CARDS = [];
const instCache = {};
const NOTE_NAMES = ["Do", "Do#", "Re", "Re#", "Mi", "Fa", "Fa#", "Sol", "Sol#", "La", "La#", "Si"];
const noteName = (n) => `${NOTE_NAMES[n % 12]}${Math.floor(n / 12) - 1} (${n})`;

async function api(path, data, method) {
  const opts = { method: method || (data === undefined ? "GET" : "POST"), headers: {} };
  if (data !== undefined) { opts.headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(data); }
  const r = await fetch(path, opts);
  const j = await r.json().catch(() => ({}));
  if (!r.ok || j.ok === false) { toast(j.error || "Error"); throw new Error(j.error || r.status); }
  return j;
}

let toastTimer;
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.add("hidden"), 2500);
}

function debounce(fn, ms = 150) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}

// ---------- pestañas ----------
$$("#tabs button").forEach((b) => b.addEventListener("click", () => {
  $$("#tabs button").forEach((x) => x.classList.toggle("on", x === b));
  $$(".tab").forEach((s) => s.classList.toggle("on", s.id === b.dataset.tab));
  if (b.dataset.tab === "bluetooth") loadBt();
  if (b.dataset.tab === "panel") loadPanel();
  if (b.dataset.tab === "manual") { const f = $("#manual-frame"); if (f && !f.src) f.src = f.dataset.src; }
  forceLandscape(b.dataset.tab === "piano" || b.dataset.tab === "mezcla");
  try { localStorage.setItem("tab", b.dataset.tab); } catch (e) {}
}));

// Piano y Mezcla son solo horizontales (0.26.0). En la app de Android la gira la app (RPApp); en el navegador del
// teléfono se intenta con pantalla completa + screen.orientation.lock, y si el navegador no deja, sale «Gira el teléfono».
let landscapeOwn = false;
function forceLandscape(on) {
  try { if (window.RPApp && RPApp.orientacion) { RPApp.orientacion(on ? "h" : ""); return; } } catch (e) {}
  const phone = matchMedia("(pointer: coarse)").matches && Math.min(screen.width, screen.height) < 820;
  if (!phone || !screen.orientation) return;
  if (on) {
    const lock = () => screen.orientation.lock("landscape").catch(() => {});
    if (!document.fullscreenElement && document.documentElement.requestFullscreen) {
      document.documentElement.requestFullscreen({ navigationUI: "hide" }).then(() => { landscapeOwn = true; lock(); }).catch(() => {});
    } else lock();
  } else {
    try { screen.orientation.unlock(); } catch (e) {}
    if (landscapeOwn && document.fullscreenElement) document.exitFullscreen().catch(() => {});
    landscapeOwn = false;
  }
}

function actionSelect(sel, value) {
  sel.innerHTML = "";
  for (const [k, label] of Object.entries(ACTIONS)) sel.append(el("option", { value: k, selected: k === value }, label));
  return sel;
}

// ---------- carga inicial ----------
async function loadConfig() {
  const j = await api("/api/config");
  CFG = j.config; ACTIONS = j.actions; ACT_CH = j.actions_with_channel; SFS = j.soundfonts; CARDS = j.cards;
  renderSoundfonts();
  renderChannels();
  renderMixer();
  renderPianoChannels();
  renderNet();
  renderZones();
  renderEffects();
  renderPresets();
  renderControls();
  renderSettings();
}

// ---------- estado (cada 1,5 s) ----------
async function poll() {
  try {
    const s = await api("/api/status");
    const mb = $("#mode-badge");
    mb.textContent = s.mode === "live" ? "LIVE" : "CONFIG";
    mb.className = "badge " + (s.mode === "live" ? "live" : "config");
    const ab = $("#audio-badge");
    ab.textContent = s.audio_ok ? (s.card || "Audio OK") : "Sin tarjeta de audio";
    ab.className = "badge " + (s.audio_ok ? "ok" : "bad");
    if (s.audio_ok && poll.audioWas === false && typeof renderChannels === "function") renderChannels();  // vuelven los nombres
    poll.audioWas = !!s.audio_ok;
    $("#transpose-val").textContent = (s.transpose > 0 ? "+" : "") + s.transpose;
    renderMidi(s.midi);
    mixerStatus(s);
    netStatus(s);
    usbAppStatus(s);
    const ba = s.bt_adapter, bx = $("#bt-adapter");
    if (ba && bx) {
      bx.textContent = ba.using === "usb" ? `Adaptador: dongle USB «${ba.name}». Con el dongle el Wi-Fi y el Bluetooth funcionan a la vez; no hace falta el modo LIVE.`
        : ba.using === "internal" ? "Adaptador: el Bluetooth interno de la RP, que comparte antena con el Wi-Fi. Con un dongle Bluetooth USB se usa el dongle y se evita ese problema."
        : "No hay ningún adaptador Bluetooth.";
    }
    $("#hid-names").textContent = s.hid.length ? s.hid.join(", ") : "ninguno";
    const sys = s.system;
    $("#sys-info").innerHTML = "";
    const kv = [["Temperatura", sys.temp != null ? sys.temp + " °C" : "—"], ["Carga CPU", sys.load ?? "—"],
      ["RAM libre", (sys.mem_free_mb ?? "—") + " MB"], ["Espacio libre", (sys.disk_free_mb ?? "—") + " MB"]];
    if (sys.throttled) kv.push(["Alimentación", "⚠ Voltaje bajo o calor: usa una fuente de 5 V 2.5 A"]);
    kv.forEach(([k, v]) => $("#sys-info").append(el("div", {}, el("b", {}, k), " ", String(v))));
    $("#events").innerHTML = "";
    s.events.forEach((e) => $("#events").append(el("div", {},
      el("span", { class: "time" }, new Date(e.t * 1000).toLocaleTimeString()), " ", e.msg)));
    const pk = $("#passkey");
    if (s.passkey) { pk.textContent = `Escribe ${s.passkey} en el teclado Bluetooth y pulsa Enter`; pk.classList.remove("hidden"); }
    else pk.classList.add("hidden");
    $("#bt-scan").textContent = s.scanning ? "Buscando…" : "Buscar dispositivos";
  } catch (e) { /* sin conexión: se reintenta */ }
}

function renderMidi(list) {
  const box = $("#midi-list");
  box.innerHTML = "";
  if (!list.length) { box.append(el("p", { class: "hint" }, "No hay dispositivos MIDI conectados.")); return; }
  const seen = new Set();
  for (const d of list) {
    if (seen.has(d.name)) continue;
    seen.add(d.name);
    const kind = { usb: "USB", ble: "BLE-MIDI", app: "Software" }[d.kind] || d.kind;
    box.append(el("div", { class: "item" },
      el("span", { class: "dot" + (d.active ? " on" : "") }),
      el("div", { class: "grow" }, el("b", {}, d.name), el("small", {}, ` ${kind}`)),
      el("label", { class: "chk" }, el("input", { type: "checkbox", checked: d.controller_only,
        onchange: (e) => api("/api/midi/device", { name: d.name, controllers_only: e.target.checked }) }), "Solo control"),
      el("label", { class: "chk" }, el("input", { type: "checkbox", checked: d.ignored,
        onchange: (e) => api("/api/midi/device", { name: d.name, ignored: e.target.checked }) }), "Ignorar")));
  }
}

// ---------- SoundFonts ----------
function renderSoundfonts() {
  const box = $("#sf-list");
  box.innerHTML = "";
  for (const sf of SFS) {
    box.append(el("div", { class: "item" },
      el("div", { class: "grow" }, el("b", {}, sf.name), el("small", {}, ` ${sf.mb} MB`)),
      sf.default ? el("small", {}, "de fábrica") : el("button", { class: "danger small", onclick: async () => {
        if (!confirm(`¿Borrar ${sf.name}?`)) return;
        await api(`/api/soundfonts/${encodeURIComponent(sf.name)}`, undefined, "DELETE");
        await loadConfig();
      } }, "Borrar")));
  }
}

$("#sf-file").addEventListener("change", (e) => {
  // 0.29.0: el archivo se manda tal cual (sin formulario) y la RP lo escribe directo en la microSD
  const file = e.target.files[0];
  if (!file) return;
  const xhr = new XMLHttpRequest();
  const bar = $("#upload-progress");
  const txt = $("#upload-text");
  const mb = (n) => (n / 1048576).toFixed(1);
  let last = Date.now();
  bar.classList.remove("hidden");
  bar.firstElementChild.style.width = "0%";
  if (txt) txt.textContent = `Subiendo ${file.name}: 0 de ${mb(file.size)} MB`;
  const stall = setInterval(() => {            // 90 s sin avanzar = conexión perdida: se avisa en lugar de quedarse
    if (Date.now() - last > 90000) { clearInterval(stall); xhr.abort(); }
  }, 5000);
  const done = (msg) => {
    clearInterval(stall);
    bar.classList.add("hidden");
    if (txt) txt.textContent = "";
    e.target.value = "";
    toast(msg);
  };
  xhr.upload.onprogress = (ev) => {
    last = Date.now();
    const total = ev.lengthComputable ? ev.total : file.size;
    bar.firstElementChild.style.width = (100 * ev.loaded / total) + "%";
    if (txt) txt.textContent = `Subiendo ${file.name}: ${mb(ev.loaded)} de ${mb(total)} MB (${Math.floor(100 * ev.loaded / total)} %)`
      + (ev.loaded >= total ? " · guardando en la microSD…" : "");
  };
  xhr.onload = async () => {
    let r = {};
    try { r = JSON.parse(xhr.responseText); } catch (_) {}
    if (xhr.status === 200) { done("SoundFont subido"); await loadConfig(); }
    else done(r.error || `No se pudo subir el archivo (error ${xhr.status})`);
  };
  xhr.onerror = () => done("Se perdió la conexión con la RP al subir");
  xhr.onabort = () => done("La subida no avanzaba desde hace 90 s: se canceló. Revisa el Wi-Fi y prueba otra vez.");
  xhr.open("PUT", "/api/soundfonts/subir?name=" + encodeURIComponent(file.name));
  xhr.setRequestHeader("Content-Type", "application/octet-stream");
  xhr.send(file);
});

// ---------- canales ----------
const instPending = {};
async function instruments(sf) {
  if (instCache[sf] && instCache[sf].length) return instCache[sf];
  // 0.32.0: los 16 canales piden la misma lista al abrir la web: una sola petición a la RP y todos la comparten
  // (antes salían 16-18 a la vez y la RP, que es lenta, tardaba en mostrar el Inicio)
  if (!instPending[sf]) {
    instPending[sf] = api(`/api/soundfonts/${encodeURIComponent(sf)}/instruments`)
      .finally(() => { delete instPending[sf]; });
  }
  const list = await instPending[sf];
  if (list && list.length) instCache[sf] = list;       // una lista vacía (sintetizador apagado) no se guarda
  return list || [];
}

function renderChannels() {
  const box = $("#channel-list");
  box.innerHTML = "";
  CFG.channels.forEach((ch, i) => {
    const sfSel = el("select", {}, SFS.map((s) => el("option", { value: s.name, selected: s.name === ch.sf }, s.name)));
    const instSel = el("select", { class: "grow" }, el("option", {}, "Cargando…"));
    const fill = async () => {
      const list = await instruments(sfSel.value).catch(() => []);
      instSel.innerHTML = "";
      if (!list.length) instSel.append(el("option", { value: `${ch.bank}:${ch.prog}` }, `Banco ${ch.bank} · Programa ${ch.prog}`));
      for (const it of list) {
        instSel.append(el("option", { value: `${it.bank}:${it.prog}`, selected: it.bank === ch.bank && it.prog === ch.prog },
          `${String(it.bank).padStart(3, "0")}-${String(it.prog).padStart(3, "0")} ${it.name}`));
      }
    };
    const send = (data) => { Object.assign(ch, data); return api(`/api/channel/${i}`, data); };
    sfSel.addEventListener("change", async () => {
      await fill();
      const [bank, prog] = (instSel.value || "0:0").split(":").map(Number);
      send({ sf: sfSel.value, bank, prog });
    });
    instSel.addEventListener("change", () => {
      const [bank, prog] = instSel.value.split(":").map(Number);
      send({ sf: sfSel.value, bank, prog });
    });
    const knob = (key, label, max = 127) => {
      const span = el("span", {}, ch[key]);
      const inp = el("input", { type: "range", min: 0, max, value: ch[key] });
      const d = debounce((v) => send({ [key]: v }));
      inp.addEventListener("input", () => { span.textContent = inp.value; d(+inp.value); });
      return el("div", { class: "slider mini" }, el("label", {}, label), inp, span);
    };
    const details = el("details", { class: "channel" + (i === 9 ? " drums" : "") },
      el("summary", {}, el("b", {}, `Canal ${i + 1}`), i === 9 ? " (batería)" : "", el("span", { class: "inst-name" })),
      el("div", { class: "row" }, sfSel, instSel),
      knob("vol", "Volumen"), knob("pan", "Paneo"), knob("rev", "Envío reverb"), knob("cho", "Envío chorus"),
      el("label", { class: "chk" }, el("input", { type: "checkbox", checked: ch.lock_prog,
        onchange: (e) => send({ lock_prog: e.target.checked }) }), "Ignorar cambios de programa del teclado"),
      el("div", { class: "row" }, el("button", { class: "small", onclick: () => api("/api/action", { action: "test_note", arg: i + 1 }) }, "Probar")));
    details.addEventListener("toggle", () => { if (details.open && instSel.options.length <= 1) fill(); });
    box.append(details);
    if (i === 0) { details.open = true; fill(); }
  });
}

// ---------- zonas ----------
let ZONES = [];
function renderZones() {
  ZONES = CFG.zones.map((z) => ({ ...z }));
  drawZones();
}
function drawZones() {
  const box = $("#zone-list");
  box.innerHTML = "";
  const chOpts = (v, zeroLabel) => [el("option", { value: 0, selected: v === 0 }, zeroLabel),
    ...Array.from({ length: 16 }, (_, k) => el("option", { value: k + 1, selected: v === k + 1 }, `Canal ${k + 1}`))];
  ZONES.forEach((z, idx) => {
    const numIn = (key, min, max) => el("input", { type: "number", min, max, value: z[key], onchange: (e) => { z[key] = +e.target.value; } });
    box.append(el("div", { class: "zone" },
      el("label", { class: "chk" }, el("input", { type: "checkbox", checked: z.on, onchange: (e) => { z.on = e.target.checked; } }), `Zona ${idx + 1}`),
      el("label", {}, "Entrada ", el("select", { onchange: (e) => { z.in = +e.target.value; } }, chOpts(z.in, "Todos"))),
      el("label", {}, "Salida ", el("select", { onchange: (e) => { z.out = +e.target.value; } }, chOpts(z.out, "El mismo"))),
      el("label", {}, "Nota baja ", numIn("lo", 0, 127)),
      el("label", {}, "Nota alta ", numIn("hi", 0, 127)),
      el("label", {}, "Transponer ", numIn("tr", -36, 36)),
      el("button", { class: "small danger", onclick: () => { ZONES.splice(idx, 1); drawZones(); } }, "Quitar")));
  });
}
$("#zone-add").addEventListener("click", () => { ZONES.push({ in: 1, out: 2, lo: 0, hi: 59, tr: 0, on: true }); drawZones(); });
$("#zone-save").addEventListener("click", async () => { await api("/api/zones", { zones: ZONES }); CFG.zones = ZONES; toast("Zonas guardadas"); });

$$("[data-act]").forEach((b) => b.addEventListener("click", () => api("/api/action", { action: b.dataset.act })));

// ---------- efectos ----------
function bindSlider(id, value, fmt, onChange) {
  const inp = $(id);
  const span = inp.parentElement.querySelector("span");
  inp.value = value;
  span.textContent = fmt(value);
  const d = debounce(onChange);
  inp.oninput = () => { span.textContent = fmt(+inp.value); d(+inp.value); };
}
function renderEffects() {
  const pct = (v) => Math.round(v * 100) + "%";
  bindSlider("#gain", CFG.gain, pct, (v) => api("/api/gain", { value: v }));
  bindSlider("#card-volume", CFG.audio.card_volume, (v) => v + "%", (v) => api("/api/settings", { audio: { card_volume: v } }));
  const r = CFG.reverb, c = CFG.chorus;
  $("#rev-on").checked = r.on;
  $("#rev-on").onchange = (e) => api("/api/reverb", { on: e.target.checked });
  for (const k of ["room", "damp", "width", "level"]) bindSlider(`#rev-${k}`, r[k], pct, (v) => api("/api/reverb", { [k]: v }));
  $("#cho-on").checked = c.on;
  $("#cho-on").onchange = (e) => api("/api/chorus", { on: e.target.checked });
  bindSlider("#cho-nr", c.nr, String, (v) => api("/api/chorus", { nr: v }));
  bindSlider("#cho-level", c.level, (v) => v.toFixed(1), (v) => api("/api/chorus", { level: v }));
  bindSlider("#cho-speed", c.speed, (v) => v.toFixed(2), (v) => api("/api/chorus", { speed: v }));
  bindSlider("#cho-depth", c.depth, (v) => v.toFixed(1), (v) => api("/api/chorus", { depth: v }));
  const a = CFG.auto_sustain;
  $("#as-on").checked = a.on;
  $("#as-on").onchange = (e) => api("/api/autosustain", { on: e.target.checked });
  bindSlider("#as-time", a.time, (v) => v.toFixed(1) + " s", (v) => api("/api/autosustain", { time: v }));
}

// ---------- presets ----------
function renderPresets() {
  const box = $("#preset-list");
  box.innerHTML = "";
  CFG.presets.forEach((p, i) => {
    box.append(el("div", { class: "preset" + (p ? "" : " empty") },
      el("b", {}, `${i + 1}. ${p ? p.name : "(vacío)"}`),
      el("div", { class: "row" },
        p ? el("button", { class: "small primary", onclick: () => api(`/api/presets/${i}/load`, {}).then(loadConfig) }, "Cargar") : null,
        el("button", { class: "small", onclick: async () => {
          const name = prompt("Nombre del preset", p ? p.name : `Preset ${i + 1}`);
          if (name === null) return;
          await api(`/api/presets/${i}/save`, { name });
          await loadConfig();
        } }, "Guardar aquí"),
        p ? el("button", { class: "small danger", onclick: () => api(`/api/presets/${i}/delete`, {}).then(loadConfig) }, "Borrar") : null),
      el("div", { class: "row" },
        p ? el("button", { class: "small", onclick: async () => {
          await api(`/api/presets/${i}/tofile`, {});
          toast("Guardado en la microSD");
          loadPresetFiles();
        } }, "A la microSD") : null,
        p ? el("a", { class: "small btnlink", href: `/api/presets/${i}/download`, download: "" }, "Bajar") : null,
        el("button", { class: "small", onclick: () => pickPresetFile(i) }, "Subir archivo"))));
  });
  loadPresetFiles();
}
function pickPresetFile(slot) {
  const inp = el("input", { type: "file", accept: ".json,application/json" });
  inp.onchange = async () => {
    const fd = new FormData();
    fd.append("file", inp.files[0]);
    const r = await fetch(`/api/presets/${slot}/upload`, { method: "POST", body: fd });
    const j = await r.json().catch(() => ({}));
    if (!r.ok || j.ok === false) return toast(j.error || "Error");
    toast("Preset importado");
    loadConfig();
  };
  inp.click();
}
async function loadPresetFiles() {
  const box = $("#preset-files");
  if (!box) return;
  const j = await api("/api/presetfiles").catch(() => ({ files: [] }));
  box.innerHTML = "";
  if (!j.files.length) { box.append(el("p", { class: "hint" }, "No hay presets guardados en la microSD.")); return; }
  for (const name of j.files) {
    const slot = el("select", {}, Array.from({ length: 16 }, (_, k) => el("option", { value: k }, `al preset ${k + 1}`)));
    box.append(el("div", { class: "item" }, el("b", {}, name),
      slot,
      el("button", { class: "small primary", onclick: async () => {
        await api(`/api/presets/${slot.value}/fromfile`, { name });
        toast("Preset importado");
        loadConfig();
      } }, "Importar"),
      el("button", { class: "small danger", onclick: async () => {
        await api(`/api/presets/0/deletefile`, { name });
        loadPresetFiles();
      } }, "Borrar archivo")));
  }
}

// ---------- Bluetooth ----------
async function loadBt() {
  const list = await api("/api/bluetooth").catch(() => []);
  const box = $("#bt-list");
  box.innerHTML = "";
  if (!list.length) box.append(el("p", { class: "hint" }, "No hay dispositivos. Pulsa Buscar."));
  const kinds = { midi: "BLE-MIDI", teclado: "Teclado", control: "Control", otro: "Otro" };
  for (const d of list) {
    const mac = encodeURIComponent(d.mac);
    box.append(el("div", { class: "item" + (d.kind === "midi" ? " midi" : "") },
      el("span", { class: "dot" + (d.connected ? " on" : "") }),
      el("div", { class: "grow" }, el("b", {}, d.name), el("small", {}, ` ${kinds[d.kind] || d.kind} · ${d.mac}`),
        d.status ? el("div", { class: "hint" }, d.status) : null),
      d.connected
        ? el("button", { class: "small", onclick: () => api(`/api/bluetooth/${mac}/disconnect`, {}).then(loadBt) }, "Desconectar")
        : el("button", { class: "small primary", onclick: () => { api(`/api/bluetooth/${mac}/connect`, { name: d.name, kind: d.kind }); toast("Conectando…"); setTimeout(loadBt, 4000); } }, "Conectar"),
      d.saved ? el("label", { class: "chk" }, el("input", { type: "checkbox", checked: d.autoconnect,
        onchange: (e) => api(`/api/bluetooth/${mac}/settings`, { autoconnect: e.target.checked }) }), "Auto") : null,
      el("button", { class: "small danger", onclick: () => api(`/api/bluetooth/${mac}/forget`, {}).then(loadBt) }, "Olvidar")));
  }
}
$("#bt-scan").addEventListener("click", async () => {
  await api("/api/bluetooth/scan", { seconds: 12 });
  toast("Buscando por 12 segundos…");
  for (let k = 1; k <= 4; k++) setTimeout(loadBt, k * 3500);
});

// ---------- controles ----------
function mappingLabel(m) {
  const what = m.type === "note" ? `Nota ${noteName(m.num)}` : m.type === "cc" ? `CC ${m.num}` : `Programa ${m.num}`;
  const ch = m.ch ? ` canal ${m.ch}` : " cualquier canal";
  const dev = m.device ? ` · ${m.device}` : "";
  return `${what}${ch}${dev}`;
}
const ARG_RANGE = { loop_mute: [1, 8], loop_solo: [1, 8], loop_clear: [1, 8], loop_pause: [1, 8], loop_undo: [1, 8], loop_redo: [1, 8],
  loop_double: [1, 8], loop_save: [1, 16], loop_load: [1, 16], loop_export: [1, 8], style_mute: [8, 15], style_solo: [8, 15], rec_track_mute: [1, 16] };
function argInput(action, value) {
  if (ARG_RANGE[action]) return el("input", { type: "number", min: ARG_RANGE[action][0], max: ARG_RANGE[action][1], value: value || ARG_RANGE[action][0], class: "arg", title: "Número (vacío = el seleccionado)" });
  if (action === "preset") return el("input", { type: "number", min: 1, max: 16, value: value || 1, class: "arg", title: "Número de preset" });
  if (ACT_CH.includes(action)) return el("input", { type: "number", min: 1, max: 16, value: value || 1, class: "arg", title: "Canal" });
  return null;
}
function actionText(action, arg) {
  let t = ACTIONS[action] || action;
  if (action === "preset") t += ` ${arg}`;
  if (ACT_CH.includes(action)) t += ` (canal ${arg || 1})`;
  if (ARG_RANGE[action] && arg) t += ` ${arg}`;
  return t;
}
function newMappingForm(box, title, onSave) {
  box.innerHTML = "";
  box.classList.remove("hidden");
  const sel = actionSelect(el("select"), "reverb_toggle");
  const argBox = el("span");
  const upd = () => { argBox.innerHTML = ""; const a = argInput(sel.value, 1); if (a) argBox.append(a); };
  sel.addEventListener("change", upd);
  upd();
  box.append(el("p", {}, el("b", {}, title)), el("div", { class: "row" }, sel, argBox,
    el("button", { class: "primary", onclick: async () => {
      const a = argBox.querySelector("input");
      await onSave(sel.value, a ? +a.value : 0);
      box.classList.add("hidden");
      await loadConfig();
    } }, "Guardar"),
    el("button", { onclick: () => box.classList.add("hidden") }, "Cancelar")));
}
async function learn(kind, button) {
  const label = button.textContent;
  button.textContent = kind === "key" ? "Pulsa una tecla… (15 s)" : "Pulsa el botón o nota… (15 s)";
  button.disabled = true;
  try {
    const j = await api("/api/learn", { kind });
    return j.result;
  } finally { button.textContent = label; button.disabled = false; }
}
function renderControls() {
  const ml = $("#map-list");
  ml.innerHTML = "";
  if (!CFG.mappings.length) ml.append(el("p", { class: "hint" }, "Todavía no hay botones asignados."));
  for (const m of CFG.mappings) {
    ml.append(el("div", { class: "item" }, el("div", { class: "grow" }, el("b", {}, mappingLabel(m)), el("small", {}, " → " + actionText(m.action, m.arg))),
      el("button", { class: "small danger", onclick: () => api(`/api/mappings/${m.id}`, undefined, "DELETE").then(loadConfig) }, "Quitar")));
  }
  const kl = $("#key-list");
  kl.innerHTML = "";
  for (const [key, m] of Object.entries(CFG.hid.keys)) {
    kl.append(el("div", { class: "item" }, el("div", { class: "grow" }, el("b", {}, key.replace("KEY_", "")), el("small", {}, " → " + actionText(m.action, m.arg))),
      el("button", { class: "small danger", onclick: () => api("/api/hid/key", { key, action: "none" }).then(loadConfig) }, "Quitar")));
  }
  renderDirect();
  $("#hid-on").checked = CFG.hid.enabled;
  const c = CFG.combo;
  $("#combo-on").checked = c.enabled;
  $("#combo-notes").value = c.notes.join(", ");
  $("#combo-hold").value = c.hold_ms;
  actionSelect($("#combo-action"), c.action);
  const g = CFG.gpio;
  $("#gpio-on").checked = g.enabled;
  $("#gpio-pin").value = g.pin;
  $("#gpio-long").value = g.long_ms;
  actionSelect($("#gpio-short"), g.short_action);
  actionSelect($("#gpio-longact"), g.long_action);
}
$("#map-learn").addEventListener("click", async (e) => {
  const r = await learn("midi", e.target);
  if (!r) { toast("No llegó ningún evento MIDI"); return; }
  newMappingForm($("#map-new"), `Detectado: ${mappingLabel(r)}`,
    (action, arg) => api("/api/mappings", { ...r, action, arg }));
});
$("#key-learn").addEventListener("click", async (e) => {
  const r = await learn("key", e.target);
  if (!r) { toast("No se pulsó ninguna tecla"); return; }
  newMappingForm($("#key-new"), `Tecla: ${r.key.replace("KEY_", "")} (${r.device})`,
    (action, arg) => api("/api/hid/key", { key: r.key, action, arg }));
});
$("#hid-on").addEventListener("change", (e) => api("/api/controls", { hid_enabled: e.target.checked }));
$("#combo-learn").addEventListener("click", async (e) => {
  const notes = new Set();
  toast("Pulsa las notas una por una (hasta 4). Se detiene al esperar 15 s.");
  for (let k = 0; k < 4; k++) {
    const r = await learn("midi", e.target);
    if (!r || r.type !== "note") break;
    notes.add(r.num);
    $("#combo-notes").value = [...notes].join(", ");
    if (k < 3 && !confirm(`Nota ${noteName(r.num)} agregada. ¿Agregar otra?`)) break;
  }
});
$("#combo-save").addEventListener("click", async () => {
  const notes = $("#combo-notes").value.split(/[ ,;]+/).filter(Boolean).map(Number).filter((n) => n >= 0 && n <= 127);
  await api("/api/controls", { combo: { enabled: $("#combo-on").checked, notes, hold_ms: +$("#combo-hold").value, action: $("#combo-action").value } });
  toast("Combinación guardada");
  loadConfig();
});
$("#gpio-save").addEventListener("click", async () => {
  await api("/api/controls", { gpio: { enabled: $("#gpio-on").checked, pin: +$("#gpio-pin").value, long_ms: +$("#gpio-long").value,
    short_action: $("#gpio-short").value, long_action: $("#gpio-longact").value } });
  toast("Botón GPIO guardado");
});

// ---------- ajustes ----------
function renderSettings() {
  $("#boot-mode").value = CFG.boot_mode;
  const dev = $("#audio-device");
  dev.innerHTML = "";
  dev.append(el("option", { value: "auto", selected: CFG.audio.device === "auto" }, "Automática (primera USB)"));
  for (const c of CARDS) dev.append(el("option", { value: c.id, selected: CFG.audio.device === c.id }, `${c.name}${c.usb ? " (USB)" : ""}`));
  $("#audio-rate").value = String(CFG.audio.rate);
  const buf = `${CFG.audio.period}x${CFG.audio.periods}`;
  if (![...$("#audio-buffer").options].some((o) => o.value === buf)) $("#audio-buffer").append(el("option", { value: buf }, buf));
  $("#audio-buffer").value = buf;
  // 0.33.1: el buffer y la frecuencia que de verdad usa el sinte (la RP los sube sola si la tarjeta no abre o se traba)
  const r = CFG.audio_real;
  const real = $("#audio-real");
  if (real) {
    // 0.38.0: la RP ya no cambia sola tu buffer ni tu frecuencia. Aquí se ve lo que la TARJETA abrió de verdad
    // (leído de la propia tarjeta, no lo que se le pidió), o por qué no abre.
    const A = CFG.audio;
    real.classList.remove("warn");
    if (r && r.hw) {
      const h = r.hw, ms = (h.buffer_size / h.rate * 1000).toFixed(1);
      let t = `La tarjeta abrió: bloques de ${h.period_size} muestras, buffer de ${h.buffer_size} a ${h.rate} Hz (${ms} ms).`;
      if (h.rate !== A.rate) t += ` La tarjeta trabaja a ${h.rate} Hz: tus ${A.rate} Hz se convierten (no cambia tu ajuste).`;
      if (h.period_size !== A.period || h.buffer_size !== A.period * A.periods) t += ` La tarjeta redondeó tu ${A.period} × ${A.periods} a lo más cercano que acepta.`;
      real.textContent = t;
      real.hidden = false;
    } else if (r && r.running === false && r.error) {
      real.classList.add("warn");
      real.textContent = `La tarjeta no abre con tu audio (${A.period} × ${A.periods} a ${A.rate} Hz). La RP reintenta con lo mismo, sin cambiarlo. FluidSynth dice: ${r.error.trim().split("\n").pop()}`;
      real.hidden = false;
    } else real.hidden = true;
  }
  $("#audio-poly").value = CFG.audio.polyphony;
  $("#audio-cores").value = String(CFG.audio.cpu_cores);
  $("#wifi-ssid").value = CFG.wifi.ssid;
  $("#wifi-country").value = CFG.wifi.country;
}
$("#settings-save").addEventListener("click", async () => {
  const [period, periods] = $("#audio-buffer").value.split("x").map(Number);
  await api("/api/settings", {
    boot_mode: $("#boot-mode").value,
    audio: { device: $("#audio-device").value, rate: +$("#audio-rate").value, period, periods,
      polyphony: +$("#audio-poly").value, cpu_cores: +$("#audio-cores").value },
    wifi: { ssid: $("#wifi-ssid").value.trim(), password: $("#wifi-pass").value, country: $("#wifi-country").value.trim().toUpperCase() },
  });
  $("#wifi-pass").value = "";
  toast("Ajustes guardados");
  loadConfig();
});
$("#restart-synth").addEventListener("click", () => api("/api/system/restart-synth", {}).then(() => toast("Reiniciando sintetizador…")));
$("#reboot").addEventListener("click", () => confirm("¿Reiniciar la Raspberry Pi?") && api("/api/system/reboot", {}));
$("#poweroff").addEventListener("click", () => confirm("¿Apagar la Raspberry Pi?") && api("/api/system/poweroff", {}));
$("#go-live").addEventListener("click", async () => {
  if (!confirm("Se apagará el Wi-Fi y esta página dejará de funcionar. ¿Pasar a modo LIVE?")) return;
  await api("/api/mode", { mode: "live" });
  toast("Modo LIVE activado. ¡A tocar!");
});
$("#test-note").addEventListener("click", () => api("/api/system/test", {}));
$("#panic").addEventListener("click", () => api("/api/action", { action: "panic" }));

// ---------- panel ----------
let PANEL = null;
async function loadPanel() {
  PANEL = await api("/api/panel");
  const mb = $("#panel-modes");
  mb.innerHTML = "";
  PANEL.modes.forEach(([k, t], i) => mb.append(el("button", { class: k === PANEL.mode ? "primary" : "", onclick: async () => { await api("/api/action", { action: "panel_mode", arg: i + 1 }); loadPanel(); } }, t)));
  $("#pm-quant").value = PANEL.quantize;
  $("#hw-display").checked = !!PANEL.display_enabled;
  $("#hw-metro4").checked = !!PANEL.metro4;
  $("#hw-rpbuzzer").checked = !!PANEL.rp_buzzer;
  $("#hw-dac").checked = !!PANEL.dac;
  $("#hw-state").textContent = PANEL.reboot_needed ? "Reinicia la RP (apágala y enciéndela) para que el cambio del DAC se aplique." : "";
  loadRecs();
}
$("#pm-opts-save").addEventListener("click", async () => {
  await api("/api/panel", { quantize: $("#pm-quant").value });
  toast("Opciones guardadas");
});
async function saveHardware() {
  return await api("/api/panel", { display_enabled: $("#hw-display").checked, metro4: $("#hw-metro4").checked,
    rp_buzzer: $("#hw-rpbuzzer").checked, dac: $("#hw-dac").checked });
}
$("#hw-save").addEventListener("click", async () => {
  const r = await saveHardware();
  toast(r && r.reboot_needed ? "Guardado. Reinicia la RP (apágala y enciéndela) para el DAC." : "Guardado. Se aplica al reiniciar el programa.");
  loadPanel();
});
$("#hw-restart").addEventListener("click", async () => {
  await saveHardware();
  toast("Reiniciando el programa… vuelve a abrir la página en 20 segundos");
  api("/api/system/restart-app", {}).catch(() => {});
});

$("#hw-test").addEventListener("click", async () => {
  try {
    const r = await api("/api/metro4/probar", {});
    if (!r.started) toast("Primero marca los LEDs y toca «Guardar y reiniciar el programa»");
    else if (!r.listos) toast("Los LEDs no arrancaron: " + (r.error || "error desconocido"));
    else toast("Mira los LEDs: prenden uno por uno y luego los 4. Botón de brillo apretado " + r.presses + " veces.");
  } catch (e) { toast("No se pudo probar"); }
});

async function loadRecs() {
  const box = $("#rec-list");
  const list = await api("/api/recordings");
  box.innerHTML = "";
  if (!list.length) box.append(el("p", { class: "hint" }, "Todavía no hay proyectos. Graba en la pestaña Multipistas o en la pantallita."));
  for (const f of list) box.append(el("div", { class: "item" }, el("div", { class: "grow" }, el("b", {}, f.name), el("small", {}, f.open ? " · abierto" : "")),
    el("button", { class: "small primary", onclick: async () => {
      await api("/api/multipistas/abrir", { name: f.name });
      $('#tabs button[data-tab="multipistas"]').click();
    } }, "Abrir en Multipistas")));
}
setInterval(() => {
  if (document.hidden || !$("#panel").classList.contains("on")) return;
  $("#screen-img").src = "/api/screen.png?t=" + Date.now();
}, 1000);

// ---------- inicio ----------
try {
  const t = localStorage.getItem("tab");
  if (t) { const b = $(`#tabs button[data-tab="${t}"]`); if (b) b.click(); }
} catch (e) {}
loadConfig().catch(() => toast("No se pudo cargar la configuración"));
poll();
setInterval(() => { if (!document.hidden) poll(); }, 1500);

// ---------- asignaciones directas por modo ----------
const MODE_NAMES = { "*": "Todos los modos", synth: "Sintetizador", styles: "Estilos", looper: "Looper", sampler: "Sampler", recorder: "Multipistas" };
function renderDirect() {
  const box = $("#dir-list");
  if (!box) return;
  box.innerHTML = "";
  if (!(CFG.direct || []).length) box.append(el("p", { class: "hint" }, "Todavía no hay asignaciones directas."));
  for (const m of CFG.direct || []) {
    const src = m.kind === "key" ? `Tecla ${m.key.replace("KEY_", "")}` : mappingLabel(m);
    box.append(el("div", { class: "item" }, el("div", { class: "grow" }, el("b", {}, src), el("small", {}, ` · ${MODE_NAMES[m.mode] || m.mode} → ${actionText(m.action, m.arg)}`)),
      el("button", { class: "small danger", onclick: () => api(`/api/direct/${m.id}`, undefined, "DELETE").then(loadConfig) }, "Quitar")));
  }
}
function directForm(src, title) {
  const box = $("#dir-new");
  box.innerHTML = "";
  box.classList.remove("hidden");
  const mode = el("select", {}, ...Object.entries(MODE_NAMES).map(([k, t]) => el("option", { value: k }, t)));
  const sel = actionSelect(el("select"), "none");
  const argBox = el("span");
  const upd = () => { argBox.innerHTML = ""; const a = argInput(sel.value, 1); if (a) argBox.append(a); };
  sel.addEventListener("change", upd);
  upd();
  box.append(el("p", {}, el("b", {}, title)), el("div", { class: "row" }, mode, sel, argBox,
    el("button", { class: "primary", onclick: async () => {
      const a = argBox.querySelector("input");
      await api("/api/direct", { ...src, mode: mode.value, action: sel.value, arg: a ? +a.value : 0 });
      box.classList.add("hidden");
      await loadConfig();
    } }, "Guardar"), el("button", { onclick: () => box.classList.add("hidden") }, "Cancelar")));
}
$("#dir-key").addEventListener("click", async (e) => {
  const r = await learn("key", e.target);
  if (!r) return toast("No se pulsó ninguna tecla");
  directForm({ kind: "key", key: r.key, device: r.device }, `Tecla ${r.key.replace("KEY_", "")} (${r.device})`);
});
$("#dir-midi").addEventListener("click", async (e) => {
  const r = await learn("midi", e.target);
  if (!r) return toast("No llegó ningún evento MIDI");
  directForm({ kind: "midi", ...r }, `Detectado: ${mappingLabel(r)}`);
});

// ---------- Ir a una parte de la web (enlaces del manual) ----------
function goTo(tab, n) {
  const b = document.querySelector('#tabs button[data-tab="' + tab + '"]');
  if (!b) return;
  b.click();
  setTimeout(() => {
    const card = document.querySelectorAll("#" + tab + " .card")[(n || 1) - 1];
    if (!card) return;
    card.scrollIntoView({ behavior: "smooth", block: "start" });
    card.classList.add("flash");
    setTimeout(() => card.classList.remove("flash"), 2500);
  }, 250);
}
window.addEventListener("message", (e) => {
  if (e.origin === location.origin && e.data && e.data.rpGo) goTo(e.data.rpGo.tab, e.data.rpGo.card);
});
function goHash() {
  const m = /^#ir=(\w+):(\d+)$/.exec(location.hash);
  if (m) goTo(m[1], +m[2]);
}
window.addEventListener("hashchange", goHash);
if (location.hash) setTimeout(goHash, 600);

// ---------- Red Wi-Fi y puerto ----------
// Redes Wi-Fi cercanas: se buscan solas al elegir «Conectar a mi red»; tocar una rellena el nombre
let NET_SCANNED = false;
async function scanNets(rescan) {
  NET_SCANNED = true;
  const st = $("#net-scan-st"), box = $("#net-found");
  st.textContent = "Buscando redes…";
  try {
    const j = await api("/api/net/scan" + (rescan ? "?rescan=1" : ""));
    box.innerHTML = "";
    for (const n of j.networks) {
      box.append(el("button", { class: "item", onclick: () => { $("#net-ssid").value = n.ssid; $("#net-pass").focus(); } },
        el("b", { class: "grow" }, (n.secure ? "🔒 " : "") + n.ssid), el("small", {}, `${n.signal}%`)));
    }
    st.textContent = j.networks.length ? "Toca la tuya." : (rescan ? "No veo redes." : "Pulsa «Buscar redes».");
    if (!j.networks.length && !rescan) scanNets(true);
  } catch (e) { st.textContent = "No se pudo buscar."; }
}
$("#net-scan").addEventListener("click", () => scanNets(true));
// 0.38.1: casilla «Ver clave» junto a las claves Wi-Fi
document.querySelectorAll(".ver-clave").forEach((c) => c.addEventListener("change", () => {
  const i = document.getElementById(c.dataset.for);
  if (i) i.type = c.checked ? "text" : "password";
}));
// 0.38.1: redes guardadas (la RP prueba las otras si no encuentra la elegida)
function renderKnown() {
  const box = $("#net-known"), w = CFG.wifi;
  if (!box) return;
  box.innerHTML = "";
  const known = (w.known || []).filter((s) => s !== w.client_ssid);
  if (!known.length) return;
  box.append(el("small", { class: "hint" }, "Otras redes guardadas (si no encuentra la elegida, prueba estas):"));
  for (const ssid of known) {
    box.append(el("div", { class: "item" },
      el("button", { class: "grow", onclick: () => { $("#net-ssid").value = ssid; $("#net-pass").value = ""; } }, ssid),
      el("button", { onclick: async () => {
        if (!confirm(`¿Olvidar la red «${ssid}» y su clave?`)) return;
        await api("/api/net/known/" + encodeURIComponent(ssid), null, "DELETE");
        loadConfig();
      } }, "Olvidar")));
  }
}
function renderNet() {
  const w = CFG.wifi, mode = $("#net-mode");
  if (!mode) return;
  mode.value = w.mode || "ap";
  $("#net-ssid").value = w.client_ssid || "";
  $("#net-pass").value = "";
  renderKnown();
  $("#net-port").value = (CFG.web && CFG.web.port) || 80;
  const show = () => {
    $("#net-client").style.display = mode.value === "client" ? "" : "none";
    if (mode.value === "client" && !NET_SCANNED) scanNets(false);
  };
  mode.onchange = show;
  show();
}
$("#net-save").addEventListener("click", async () => {
  const mode = $("#net-mode").value, port = +$("#net-port").value;
  if (mode === "client" && !confirm("La RP dejará su red propia. Conecta el teléfono a tu red y abre la dirección que aparece abajo. Si no logra conectarse, vuelve sola a RP-MIDI-STUDIO. ¿Aplicar?")) return;
  const r = await api("/api/net", { mode, ssid: $("#net-ssid").value, password: $("#net-pass").value, port });
  toast(r.restart ? "Reiniciando con el puerto nuevo…" : "Aplicando la red…");
  setTimeout(loadConfig, 4000);
});
function usbAppStatus(s) {
  const u = s.usb_app, box = $("#usb-app"), st = $("#usb-app-state");
  if (!u || !box) return;
  if (document.activeElement !== box) box.checked = u.on;
  st.textContent = u.reboot ? "Reinicia la RP para que el puerto USB cambie de papel."
    : u.on && u.active ? `Activa: conecta el cable y abre la app (o http://${u.ip}).`
    : u.on ? "Encendida, pero el puerto todavía no está listo: reinicia la RP." : "";
}
$("#usb-app").addEventListener("change", async (e) => {
  const on = e.target.checked;
  if (on && !confirm("El puerto USB de la RP dejará de servir para la organeta, teclados o tarjetas de sonido USB y pasará a conectarse con la PC o el teléfono. ¿Seguir?")) { e.target.checked = false; return; }
  const r = await api("/api/usb_app", { on });
  if (r.reboot && confirm("Hay que reiniciar la RP para aplicarlo. ¿Reiniciar ahora?")) api("/api/system/reboot", {});
});
function netStatus(s) {
  const n = s.net, box = $("#net-info");
  if (!n || !box) return;
  const pp = n.port === 80 ? "" : ":" + n.port;
  if (n.mode === "client" && n.fallback) {
    box.textContent = `No se pudo conectar a «${n.ssid}»: ${n.error || "sin motivo"}. La RP está en su red propia (http://192.168.4.1${pp}) y vuelve a buscar tu red sola.`;
    return;
  }
  box.textContent = n.ips.length
    ? "Direcciones de la RP: " + n.ips.map((ip) => `http://${ip}${pp}`).join("  ·  ") + (n.mode === "client" ? `  (conectada a «${n.ssid}»)` : "")
    : "La RP todavía no tiene dirección de red.";
}


// ---------- Diagnóstico USB y audio (para mandar una captura, sin SSH) ----------
(() => {
  const b = document.getElementById("diag-btn"), box = document.getElementById("diag");
  if (!b || !box) return;
  b.addEventListener("click", async () => {
    b.disabled = true; b.textContent = "Revisando…";
    try {
      const d = await (await fetch("/api/diagnostico", { cache: "no-store" })).json();
      box.innerHTML = "";
      d.resumen.forEach((t) => box.append(el("p", {}, t)));
      const det = el("details", {}, el("summary", {}, "Detalle técnico"),
        el("pre", { style: "white-space:pre-wrap;font-size:12px" },
          ["Tarjetas:", ...d.detalle.tarjetas, "", "USB:", ...d.detalle.usb, "", "Registro:", ...d.detalle.registro,
           "", "throttled " + d.detalle.throttled].join("\n")));
      box.append(det);
      box.classList.remove("hidden");
      copy.classList.remove("hidden");
    } catch (e) { toast("No se pudo hacer el diagnóstico"); }
    b.disabled = false; b.textContent = "Diagnóstico completo";
  });
  // Probar sonido: toca un acorde y revisa si la salida de audio corre
  const t = document.getElementById("sound-test-btn");
  if (t) t.addEventListener("click", async () => {
    t.disabled = true; t.textContent = "Sonando…";
    try {
      const d = await (await fetch("/api/probar_sonido", { method: "POST" })).json();
      box.innerHTML = "";
      d.lineas.forEach((x) => box.append(el("p", {}, x)));
      box.classList.remove("hidden");
      copy.classList.remove("hidden");
    } catch (e) { toast("No se pudo probar el sonido"); }
    t.disabled = false; t.textContent = "Probar sonido";
  });
  // Probar tarjeta: 3 pitidos directo a la tarjeta, sin FluidSynth
  const ct = document.getElementById("card-test-btn");
  if (ct) ct.addEventListener("click", async () => {
    ct.disabled = true; ct.textContent = "Pitando… (unos 10 s)";
    try {
      const d = await (await fetch("/api/probar_tarjeta", { method: "POST" })).json();
      box.innerHTML = "";
      d.lineas.forEach((x) => box.append(el("p", {}, x)));
      box.classList.remove("hidden");
      copy.classList.remove("hidden");
    } catch (e) { toast("No se pudo probar la tarjeta"); }
    ct.disabled = false; ct.textContent = "Probar tarjeta (3 pitidos)";
  });
  // Probar FluidSynth: acorde grabado a archivo y FluidSynth sencillo, con el sintetizador de la RP parado
  const ft = document.getElementById("fs-test-btn");
  if (ft) ft.addEventListener("click", async () => {
    ft.disabled = true; ft.textContent = "Probando… (hasta 30 s)";
    try {
      const d = await (await fetch("/api/probar_fluidsynth", { method: "POST" })).json();
      box.innerHTML = "";
      d.lineas.forEach((x) => box.append(el("p", {}, x)));
      box.classList.remove("hidden");
      copy.classList.remove("hidden");
    } catch (e) { toast("No se pudo probar FluidSynth"); }
    ft.disabled = false; ft.textContent = "Probar FluidSynth (2 acordes)";
  });
  // Probar arranque de la RP: 3 acordes con y sin las opciones y los ajustes con que la RP arranca FluidSynth
  const rt = document.getElementById("rp-test-btn");
  if (rt) rt.addEventListener("click", async () => {
    rt.disabled = true; rt.textContent = "Probando… (hasta 1 min)";
    try {
      const d = await (await fetch("/api/probar_arranque", { method: "POST" })).json();
      box.innerHTML = "";
      d.lineas.forEach((x) => box.append(el("p", {}, x)));
      box.classList.remove("hidden");
      copy.classList.remove("hidden");
    } catch (e) { toast("No se pudo probar el arranque"); }
    rt.disabled = false; rt.textContent = "Probar arranque de la RP (3 acordes)";
  });
  // Buscar el ajuste que calla: lo encuentra solo grabando a archivo (no hace falta oír)
  const mf = document.getElementById("mute-find-btn");
  if (mf) mf.addEventListener("click", async () => {
    mf.disabled = true; mf.textContent = "Buscando… (hasta 2 min)";
    try {
      const d = await (await fetch("/api/buscar_silencio", { method: "POST" })).json();
      box.innerHTML = "";
      d.lineas.forEach((x) => box.append(el("p", {}, x)));
      box.classList.remove("hidden");
      copy.classList.remove("hidden");
    } catch (e) { toast("No se pudo buscar"); }
    mf.disabled = false; mf.textContent = "Buscar el ajuste que calla el sonido";
  });
  // Copiar todo el texto (con el detalle abierto) para pegarlo en un mensaje: sirve también sin HTTPS
  const copy = document.getElementById("diag-copy");
  if (copy) copy.addEventListener("click", () => {
    box.querySelectorAll("details").forEach((d) => { d.open = true; });
    const ta = el("textarea", { style: "position:fixed;left:-9999px" });
    ta.value = box.innerText;
    document.body.append(ta); ta.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    ta.remove();
    toast(ok ? "Copiado: pégalo en el mensaje con Ctrl+V" : "No se pudo copiar");
  });
})();
