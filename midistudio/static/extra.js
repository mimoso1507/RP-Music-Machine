// Pestañas Pads, MIDI y Archivos (traídas de la app Android FluidoMidiSynth).
"use strict";

const ST = (k, d) => { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } };
const SV = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* sin almacenamiento */ } };
const onTab = (tab, fn) => $$("#tabs button").forEach((b) => b.dataset.tab === tab && b.addEventListener("click", () => setTimeout(fn, 30)));
const isOn = (tab) => !document.hidden && $("#" + tab).classList.contains("on");

// ---------------------------------------------------------------- PADS
const PAD_DEFS = [
  ["style_play", "Play"], ["style_stop", "■ Stop"], ["style_sync", "Sync"],
  ["style_tempo_down", "Tempo −"], ["style_tempo_up", "Tempo +"], ["style_key_down", "Tono −"], ["style_key_up", "Tono +"],
  ["style_intro_a", "Intro A", "intro_a"], ["style_intro_b", "Intro B", "intro_b"], ["style_intro_c", "Intro C", "intro_c"],
  ["style_main_a", "Main A", "main_a"], ["style_main_b", "Main B", "main_b"], ["style_main_c", "Main C", "main_c"], ["style_main_d", "Main D", "main_d"],
  ["style_break", "Break", "break"],
  ["style_end_a", "Ending A", "end_a"], ["style_end_b", "Ending B", "end_b"], ["style_end_c", "Ending C", "end_c"],
];
const PAD_COLORS = ["", "#3ddcff", "#5be3a0", "#ffb454", "#ff6b6b", "#ff7adf", "#a78bfa", "#ffe066", "#ffffff"];
const QUANT = ["instant", "beat", "bar"], QUANT_TXT = { instant: "Instante", beat: "Beat", bar: "Compás" };
let PD_STYLES = ST("padStyles", {}), PD_EDIT = false, PD_SEL = null, PD_V = null;

async function refreshPads() {
  try {
    const j = await api("/api/modes");
    PD_V = j.style;
    renderPads();
  } catch (e) { /* sin conexión */ }
}

function renderPads() {
  const v = PD_V;
  if (!v) return;
  $("#pd-title").textContent = `Pads de ritmo · ${v.tempo} BPM · ${v.name || "sin estilo"}`;
  $("#pd-q").textContent = QUANT_TXT[v.quantize] || "Beat";
  const grid = $("#pd-grid");
  grid.innerHTML = "";
  for (const [action, label, part] of PAD_DEFS) {
    const st = PD_STYLES[action] || {};
    const w = st.w || 96, h = st.h || 70, color = st.c || "";
    const playing = part && v.playing && v.section === part;
    const queued = part && v.pending === part;
    const on = playing || queued || (action === "style_play" && v.playing) || (part && part.startsWith("main") && !v.playing && v.main === part);
    const enabled = PD_EDIT || !part || !v.loaded || v.parts.includes(part);
    const b = el("button", { class: "pad" + (on ? " on" : "") + (queued ? " queued" : ""), disabled: !enabled,
      style: `width:${w}px;height:${h}px;font-size:${Math.max(12, Math.min(30, Math.min(w, h) / 3.6))}px` + (color ? `;--pc:${color}` : "") },
      action === "style_play" ? (v.playing ? "⏸ Pausa" : "▶ Play") : label + (queued ? " …" : ""));
    b.addEventListener("click", () => {
      if (PD_EDIT) { PD_SEL = action; renderPadPanel(); return; }
      if (MS && MS.panel_mode !== "styles" && part) act("panel_mode", 2).then(() => act(action).then(refreshPads));
      else act(action).then(refreshPads);
    });
    grid.append(b);
  }
}

function renderPadPanel() {
  const p = $("#pd-panel");
  if (!PD_EDIT || !PD_SEL) { p.classList.add("hidden"); return; }
  const def = PAD_DEFS.find((d) => d[0] === PD_SEL), st = PD_STYLES[PD_SEL] || {};
  p.classList.remove("hidden");
  p.innerHTML = "";
  const save = (patch) => { PD_STYLES[PD_SEL] = { ...(PD_STYLES[PD_SEL] || {}), ...patch }; SV("padStyles", PD_STYLES); renderPads(); };
  const sl = (name, key, lo, hi, def0) => {
    const r = el("input", { type: "range", min: lo, max: hi, value: st[key] || def0 });
    r.addEventListener("input", () => save({ [key]: +r.value }));
    return el("label", {}, name + " ", r);
  };
  p.append(el("b", {}, def[1]), sl("Ancho", "w", 48, 300, 96), sl("Alto", "h", 40, 200, 70),
    el("div", { class: "swatches" }, ...PAD_COLORS.map((c) => el("button", { class: "sw" + ((st.c || "") === c ? " sel" : ""),
      style: c ? `background:${c}` : "", title: c || "Automático", onclick: () => { save({ c }); renderPadPanel(); } }, c ? "" : "A"))),
    el("button", { class: "small", onclick: () => { delete PD_STYLES[PD_SEL]; SV("padStyles", PD_STYLES); renderPads(); renderPadPanel(); } }, "Valores originales"));
}
$("#pd-edit").addEventListener("click", () => {
  PD_EDIT = !PD_EDIT;
  PD_SEL = null;
  $("#pd-edit").textContent = PD_EDIT ? "Listo" : "Editar botones";
  $("#pd-edit").classList.toggle("act", PD_EDIT);
  $("#pd-hint").classList.toggle("hidden", !PD_EDIT);
  $("#pd-reset").classList.toggle("hidden", !PD_EDIT);
  renderPads();
  renderPadPanel();
});
$("#pd-reset").addEventListener("click", () => { PD_STYLES = {}; SV("padStyles", PD_STYLES); renderPads(); renderPadPanel(); });
$("#pd-q").addEventListener("click", () => act("style_quantize").then(refreshPads));
onTab("pads", refreshPads);
setInterval(() => { if (isOn("pads") && !PD_EDIT) refreshPads(); }, 500);

// ---------------------------------------------------------------- MIDI
const MIDI_FNS = [
  ["style_play", "Play / Pausa"], ["style_stop", "Stop"],
  ["style_intro_a", "Intro A"], ["style_intro_b", "Intro B"], ["style_intro_c", "Intro C"],
  ["style_main_a", "Main A"], ["style_main_b", "Main B"], ["style_main_c", "Main C"], ["style_main_d", "Main D"],
  ["style_break", "Break"], ["style_end_a", "Ending A"], ["style_end_b", "Ending B"], ["style_end_c", "Ending C"],
  ["style_tempo_up", "Tempo +"], ["style_tempo_down", "Tempo −"],
];
const ROLES = [["play", "Tocar y controlar"], ["control", "Solo control"], ["off", "Ignorar"]];

async function renderMidiTab() {
  if (!CFG) return;
  const s = await api("/api/status");
  const box = $("#mi-devs");
  box.innerHTML = "";
  const seen = new Set();
  for (const d of s.midi || []) {
    if (seen.has(d.name)) continue;
    seen.add(d.name);
    const role = d.ignored ? "off" : d.controller_only ? "control" : "play";
    const kind = { usb: "USB", ble: "BLE-MIDI", app: "Software" }[d.kind] || d.kind;
    box.append(el("div", { class: "item" },
      el("span", { class: "dot" + (d.active ? " on" : "") }),
      el("div", { class: "grow" }, el("b", {}, d.name), el("small", {}, ` ${kind}`)),
      ...ROLES.map(([r, t]) => el("button", { class: "small" + (role === r ? " primary" : ""), onclick: async () => {
        await api("/api/midi/device", { name: d.name, ignored: r === "off", controllers_only: r === "control" });
        renderMidiTab();
      } }, t))));
  }
  if (!seen.size) box.append(el("p", { class: "hint" }, "Ninguno. Conecta un teclado por USB o búscalo por Bluetooth."));
}

let MI_LEARN = null;
function renderFns() {
  const box = $("#mi-fns");
  box.innerHTML = "";
  for (const [action, label] of MIDI_FNS) {
    const ms = CFG.mappings.filter((m) => m.action === action);
    const ks = Object.entries(CFG.hid.keys).filter(([, m]) => m.action === action);
    box.append(el("div", { class: "item" },
      el("div", { class: "grow" }, el("b", {}, label), el("small", { class: ms.length || ks.length ? "ok" : "" },
        " " + (ms.length || ks.length ? [...ms.map(mappingLabel), ...ks.map(([k]) => "Tecla " + k.replace(/^(KEY|BTN)_/, ""))].join(" · ") : "Sin asignar"))),
      el("button", { class: "small" + (MI_LEARN === action ? " primary" : ""), disabled: !!MI_LEARN, onclick: () => learnFn(action, label) }, "Aprender"),
      el("button", { class: "small", disabled: !!MI_LEARN, title: "Teclado USB o Bluetooth (HID)", onclick: () => learnKey(action, label) }, "Aprender tecla"),
      ms.length || ks.length ? el("button", { class: "small danger", onclick: async () => {
        for (const m of ms) await api(`/api/mappings/${m.id}`, undefined, "DELETE");
        for (const [k] of ks) await api("/api/hid/key", { key: k, action: "none" });
        await loadConfig();
        renderFns();
      } }, "Borrar") : null));
  }
}
async function learnFn(action, label) {
  MI_LEARN = action;
  renderFns();
  const w = $("#mi-wait");
  w.textContent = `Esperando que toques algo para «${label}»… (15 s)`;
  w.classList.remove("hidden");
  try {
    const j = await api("/api/learn", { kind: "midi" });
    const r = j.result;
    if (!r) { toast("No llegó ningún evento MIDI"); return; }
    for (const m of CFG.mappings.filter((m) => m.action === action)) await api(`/api/mappings/${m.id}`, undefined, "DELETE");
    await api("/api/mappings", { ...r, action, arg: 0 });
    await loadConfig();
    toast(`${label}: ${mappingLabel(r)}`);
  } finally {
    MI_LEARN = null;
    w.classList.add("hidden");
    renderFns();
  }
}

async function learnKey(action, label) {
  MI_LEARN = action;
  renderFns();
  const w = $("#mi-wait");
  w.textContent = `Pulsa una tecla de tu teclado para «${label}»… (15 s)`;
  w.classList.remove("hidden");
  try {
    const r = (await api("/api/learn", { kind: "key" })).result;
    if (!r) { toast("No se pulsó ninguna tecla"); return; }
    for (const [k, m] of Object.entries(CFG.hid.keys)) if (m.action === action) await api("/api/hid/key", { key: k, action: "none" });
    await api("/api/hid/key", { key: r.key, action, arg: 0 });
    await loadConfig();
    toast(`${label}: tecla ${r.key.replace(/^(KEY|BTN)_/, "")}`);
  } finally {
    MI_LEARN = null;
    w.classList.add("hidden");
    renderFns();
  }
}

let MI_MON = false;
$("#mi-mon").addEventListener("click", () => {
  MI_MON = !MI_MON;
  $("#mi-mon").textContent = MI_MON ? "Detener monitor" : "Ver mensajes MIDI";
  $("#mi-mon").classList.toggle("act", MI_MON);
  if (!MI_MON) $("#mi-log").textContent = "";
});
setInterval(async () => {
  if (!MI_MON || !isOn("midi")) return;
  try { $("#mi-log").textContent = (await api("/api/monitor")).lines.slice().reverse().slice(0, 15).join("\n"); } catch (e) { /* sin conexión */ }
}, 400);
onTab("midi", () => { renderMidiTab(); renderFns(); });
setInterval(() => { if (isOn("midi") && !MI_LEARN) renderMidiTab().catch(() => {}); }, 3000);
$$("[data-goto]").forEach((b) => b.addEventListener("click", () => goTo(b.dataset.goto)));

// ---------------------------------------------------------------- ARCHIVOS
const FILE_KINDS = {
  estilos: ["Estilos", ".sty,.prs,.sst", "Archivos .sty. Se cargan desde la pestaña Estilos."],
  soundfonts: ["SoundFonts", ".sf2,.sf3", "Archivos .sf2 y .sf3. Se eligen en Sonidos y Canales."],
  midi: ["MIDI", ".mid,.midi", "Archivos .mid para tener a mano o llevar a la PC."],
  audio: ["Audio (mp3, wav)", ".mp3,.wav", "Para el sampler o para tenerlos guardados en la RP."],
};

async function renderFiles() {
  const j = await api("/api/files");
  const sd = $("#fl-sd");
  sd.textContent = j.sd.ok ? `Carpeta en la microSD: ${j.sd.dir}` : "No encuentro la partición de arranque de la microSD (normal fuera de la RP).";
  $("#fl-in").disabled = $("#fl-out").disabled = !j.sd.ok;
  const box = $("#fl-cards");
  box.innerHTML = "";
  for (const [kind, [title, accept, hint]] of Object.entries(FILE_KINDS)) {
    const list = j.kinds[kind];
    const inp = el("input", { type: "file", accept, multiple: true });
    inp.addEventListener("change", async () => {
      for (const f of inp.files) {
        const fd = new FormData();
        fd.append("file", f);
        try {
          const r = await fetch(`/api/files/${kind}`, { method: "POST", body: fd });
          const x = await r.json();
          toast(x.ok ? `Subido: ${x.name}` : (x.error || "No se pudo subir"));
        } catch (e) { toast("No se pudo subir"); }
      }
      renderFiles();
    });
    box.append(el("div", { class: "card" }, el("h2", {}, `${title} (${list.length})`), el("p", { class: "hint" }, hint),
      el("label", { class: "upload" }, el("span", {}, "Subir desde el teléfono o la PC"), inp),
      el("div", { class: "list" }, ...(list.length ? list.map((f) => el("div", { class: "item" },
        el("div", { class: "grow" }, el("b", {}, f.name), el("small", {}, ` ${f.mb} MB`)),
        kind === "audio" && f.name.toLowerCase().endsWith(".wav") ? sampler_btn(f.name) : null,
        kind === "audio" && f.name.toLowerCase().endsWith(".mp3") && !list.some((x) => x.name === f.name.replace(/\.mp3$/i, ".wav"))
          ? el("button", { class: "small", onclick: async () => {
            toast("Convirtiendo… puede tardar");
            try { await api(`/api/files/audio/${encodeURIComponent(f.name)}/convert`, {}); toast("Listo: ya hay un .wav"); } catch (e) { toast("No se pudo convertir"); }
            renderFiles();
          } }, "Convertir a .wav") : null,
        kind === "midi" ? el("button", { class: "small primary", onclick: async () => {
          try { await api(`/api/files/midi/${encodeURIComponent(f.name)}/play`, {}); toast("Abierto en el Multipistas y sonando"); } catch (e) { toast("No se pudo reproducir"); }
        } }, "▶ Reproducir") : null,
        el("a", { class: "btn small", href: `/api/files/${kind}/${encodeURIComponent(f.name)}`, download: f.name }, "Bajar"),
        el("button", { class: "small danger", onclick: async () => {
          if (confirm(`¿Borrar ${f.name}?`)) { await api(`/api/files/${kind}/${encodeURIComponent(f.name)}`, undefined, "DELETE"); renderFiles(); }
        } }, "Borrar"))) : [el("p", { class: "hint" }, "Vacío.")]))));
  }
}
const syncBtn = (id, dir) => $(id).addEventListener("click", async () => {
  try {
    const j = await api("/api/files/sync", { dir });
    toast(j.copied ? `${j.copied} archivo(s) copiados` : "No había nada nuevo que copiar");
  } catch (e) { toast("No se pudo sincronizar"); }
  renderFiles();
});
syncBtn("#fl-in", "in");
syncBtn("#fl-out", "out");
onTab("archivos", () => { renderFiles(); renderBackup(); });

// Un .wav de la carpeta audio se carga en un pad del sampler (pads 1 a 11)
function sampler_btn(name) {
  const sel = el("select", { class: "small" }, ...Array.from({ length: 11 }, (_, i) => el("option", { value: i }, `Pad ${i + 1}`)));
  const go = el("button", { class: "small", onclick: async () => {
    try { await api(`/api/sampler/pad/${sel.value}/from`, { source: "file", name }); toast(`${name} cargado en el pad ${+sel.value + 1}`); }
    catch (e) { toast("No se pudo cargar"); }
  } }, "Al sampler");
  return el("span", { class: "row" }, sel, go);
}

// ---- copia de seguridad: casillas de lo que se guarda, descarga del .zip y restauración
async function renderBackup() {
  const j = await api("/api/backup/groups");
  const box = $("#bk-groups");
  const had = new Set($$("#bk-groups input:checked").map((x) => x.value));
  const first = !box.children.length;
  box.innerHTML = "";
  for (const g of j.groups) {
    box.append(el("label", { class: "chk item" }, el("input", { type: "checkbox", value: g.id,
      checked: first ? g.files > 0 : had.has(g.id) }), el("span", { class: "grow" }, g.label),
      el("small", {}, `${g.files} archivo(s) · ${g.mb} MB`)));
  }
}
$("#bk-make").addEventListener("click", () => {
  const g = $$("#bk-groups input:checked").map((x) => x.value);
  if (!g.length) { toast("Marca al menos una casilla"); return; }
  const a = el("a", { href: "/api/backup?g=" + g.join(","), download: "" });
  document.body.append(a);
  a.click();
  a.remove();
  toast("Creando la copia… el navegador la bajará al terminar");
});
let BK_SRC = null;   // token del .zip subido
async function pickRestore(r) {
  const x = await r.json();
  if (!x.ok) { toast(x.error || "No se pudo leer la copia"); return; }
  BK_SRC = "token=" + x.token;
  const box = $("#bk-pick-list");
  box.innerHTML = "";
  for (const g of x.groups) {
    box.append(el("label", { class: "chk item" }, el("input", { type: "checkbox", value: g.id, checked: true }),
      el("span", { class: "grow" }, g.label), el("small", {}, `${g.files} archivo(s)`)));
  }
  if (!x.groups.length) box.append(el("p", { class: "hint" }, "La copia está vacía."));
  $("#bk-pick").classList.remove("hidden");
}
$("#bk-file").addEventListener("change", async (e) => {
  const f = e.target.files[0];
  if (!f) return;
  const fd = new FormData();
  fd.append("file", f);
  pickRestore(await fetch("/api/backup/inspect", { method: "POST", body: fd }));
  e.target.value = "";
});
$("#bk-cancel").addEventListener("click", () => { BK_SRC = null; $("#bk-pick").classList.add("hidden"); });
$("#bk-go").addEventListener("click", async () => {
  const g = $$("#bk-pick-list input:checked").map((x) => x.value);
  if (!g.length) { toast("Marca al menos una casilla"); return; }
  if (!confirm("¿Restaurar lo marcado? Reemplaza los archivos y ajustes con los mismos nombres.")) return;
  const x = await (await fetch(`/api/backup/restore?${BK_SRC}&g=${g.join(",")}`, { method: "POST" })).json();
  if (!x.ok) { toast(x.error || "No se pudo restaurar"); return; }
  $("#bk-pick").classList.add("hidden");
  toast("Restaurado. La RP se reinicia…");
  setTimeout(() => location.reload(), 15000);
});

// ---------------------------------------------------------------- Ocultar lo que la imagen no usa
// En la imagen de la organeta no hay botones, luces ni pantalla: se esconde Panel y «Botón GPIO».
// La casilla de Ajustes → «Pestañas de hardware» los vuelve a mostrar.
function applyHardwareVisibility() {
  if (!CFG) return;
  const hide = CFG.profile === "organeta" && ST("showHw", false) !== true;
  const tab = document.querySelector('#tabs button[data-tab="panel"]');
  if (tab) tab.hidden = hide;
  if (hide && $("#panel").classList.contains("on")) document.querySelector('#tabs button[data-tab="inicio"]').click();
  // El botón GPIO17 de las primeras versiones ya no existe en el cartucho (0.26.0)
  $$("#controles .card").forEach((c) => { if (/Botón GPIO/.test(c.querySelector("h2")?.textContent || "")) c.hidden = true; });
  // «Pasar a modo LIVE» sobra con el dongle Bluetooth USB: el Wi-Fi y el Bluetooth no comparten antena
  $("#go-live").hidden = hide;
  $("#live-hint").hidden = hide;
  $("#hw-card").hidden = CFG.profile !== "organeta";
  $("#hw-show").checked = !hide;
}
$("#hw-show").addEventListener("change", (e) => { SV("showHw", e.target.checked); applyHardwareVisibility(); });
let HW_SEEN = null;
setInterval(() => { if (CFG && HW_SEEN !== CFG) { HW_SEEN = CFG; applyHardwareVisibility(); } }, 300);

// Bluetooth → Diagnóstico: lo que ve la RP (adaptadores, rfkill, bluetoothctl, dmesg), para mandarlo si algo falla
$("#bt-diag").addEventListener("click", async () => {
  const out = $("#bt-diag-out");
  out.classList.remove("hidden");
  out.textContent = "Mirando…";
  try { out.textContent = (await api("/api/bluetooth/diag")).text; } catch (e) { out.textContent = "No se pudo leer."; }
});
