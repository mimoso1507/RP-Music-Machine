// Mezcla en vivo, piano en pantalla y temas de color de RP MIDI Studio.
// Usa $, $$, el, api, debounce, instruments, CFG, SFS de app.js.
"use strict";

// ---------- Temas de color ----------
const THEMES = [
  ["azul", "Azul marino", ["#00007a", "#050528", "#3ddcff"]],
  ["noche", "Noche verde", ["#050607", "#0d1210", "#39ff88"]],
  ["atardecer", "Atardecer", ["#2a0f3d", "#1a0a28", "#ff9a3c"]],
  ["bosque", "Bosque", ["#0e2a1f", "#08160f", "#8be36b"]],
  ["escenario", "Escenario rojo", ["#2a0707", "#150404", "#ff4d4d"]],
  ["claro", "Claro", ["#eef1fb", "#ffffff", "#1f5fe0"]],
];
function setTheme(id) {
  const root = document.documentElement;
  if (id === "azul") root.removeAttribute("data-theme"); else root.dataset.theme = id;
  try { localStorage.setItem("theme", id === "azul" ? "" : id); } catch (e) { /* sin almacenamiento */ }
  $$("#theme-list button").forEach((b) => b.classList.toggle("on", b.dataset.t === id));
}
function renderThemes() {
  const box = $("#theme-list");
  box.innerHTML = "";
  let cur = "azul";
  try { cur = localStorage.getItem("theme") || "azul"; } catch (e) { /* sin almacenamiento */ }
  for (const [id, name, cols] of THEMES) {
    box.append(el("button", { "data-t": id, onclick: () => setTheme(id) },
      el("span", { class: "sw" }, cols.map((c) => el("i", { style: "background:" + c }))), name));
  }
  setTheme(cur);
}
renderThemes();

// ---------- Mezcla en vivo ----------
let MX_KNOB = "pan", MX_SEL = 0, MX_BASE = 60, MX_MUTED = [], MX_SOLO = [];
const store = {
  get: (k, d) => { try { const v = +localStorage.getItem(k); return v >= 1 ? v : d; } catch (e) { return d; } },
  set: (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* sin almacenamiento */ } },
};
let MX_VIS = Math.max(4, Math.min(16, store.get("mx-vis", 12)));
function showVis() {
  $("#mezcla").style.setProperty("--mx-vis", MX_VIS);
  $("#mx-vis").textContent = MX_VIS;
}
$("#mx-vis-up").addEventListener("click", () => { MX_VIS = Math.min(16, MX_VIS + 1); store.set("mx-vis", MX_VIS); showVis(); });
$("#mx-vis-dn").addEventListener("click", () => { MX_VIS = Math.max(4, MX_VIS - 1); store.set("mx-vis", MX_VIS); showVis(); });
showVis();
const MX_LAB = { pan: "Panpot", rev: "Reverb", cho: "Chorus" };
const FX_DEF = { expr: 127, bright: 64, reso: 0, atk: 64, dec: 64, rel: 64, mod: 0, pbr: 2, fine: 0, coarse: 0 };
const instName = {};

async function chInstName(i) {
  const ch = CFG.channels[i], key = `${ch.sf}|${ch.bank}|${ch.prog}`;
  if (instName[key]) return instName[key];
  const list = await instruments(ch.sf).catch(() => []);
  const it = list.find((x) => x.bank === ch.bank && x.prog === ch.prog);
  return (instName[key] = it ? it.name : `${ch.bank}:${ch.prog}`);
}
const knobAngle = (v) => -135 + (v / 127) * 270;

function renderMixer() {
  const box = $("#mx-strips");
  if (!box || !CFG) return;
  box.innerHTML = "";
  CFG.channels.forEach((ch, i) => {
    const send = (data) => { Object.assign(ch, data); return api(`/api/channel/${i}`, data); };
    const sendD = debounce((d) => send(d), 120);
    const knob = el("div", { class: "knob", tabindex: "0", "data-adjust": "1", role: "slider", "aria-label": `Canal ${i + 1}` });
    const klab = el("div", { class: "klab" });
    const paint = () => {
      knob.style.setProperty("--a", knobAngle(ch[MX_KNOB]) + "deg");
      klab.textContent = `${MX_LAB[MX_KNOB]} ${ch[MX_KNOB]}`;
    };
    knob.addEventListener("pointerdown", (e) => {
      knob.setPointerCapture(e.pointerId);
      const y0 = e.clientY, v0 = ch[MX_KNOB];
      const mv = (ev) => {
        const v = Math.max(0, Math.min(127, Math.round(v0 + (y0 - ev.clientY) * 0.8)));
        if (v !== ch[MX_KNOB]) { ch[MX_KNOB] = v; paint(); sendD({ [MX_KNOB]: v }); }
      };
      const up = () => {
        knob.removeEventListener("pointermove", mv);
        knob.removeEventListener("pointerup", up);
        knob.removeEventListener("pointercancel", up);
      };
      knob.addEventListener("pointermove", mv);
      knob.addEventListener("pointerup", up);
      knob.addEventListener("pointercancel", up);
    });
    knob.addEventListener("keydown", (e) => {                      // control remoto o teclado: arriba y abajo mueven la perilla
      const step = e.key === "ArrowUp" ? 4 : e.key === "ArrowDown" ? -4 : 0;
      if (step) {
        e.preventDefault();
        const v = Math.max(0, Math.min(127, ch[MX_KNOB] + step));
        ch[MX_KNOB] = v; paint(); sendD({ [MX_KNOB]: v });
      } else if (e.key === "Enter") {
        const d = MX_KNOB === "pan" ? 64 : 0;
        ch[MX_KNOB] = d; paint(); send({ [MX_KNOB]: d });
      }
    });
    knob.addEventListener("dblclick", () => {
      const d = MX_KNOB === "pan" ? 64 : 0;
      ch[MX_KNOB] = d; paint(); send({ [MX_KNOB]: d });
    });
    const inst = el("button", { class: "inst", onclick: () => openMore(i) }, "…");
    chInstName(i).then((n) => { inst.textContent = n; });
    const mute = el("button", { "data-mute": i, onclick: () => api("/api/action", { action: "channel_mute", arg: i + 1 }) }, "M");
    const solo = el("button", { "data-solo": i, title: "Solo: suena solo este canal", onclick: () => api("/api/action", { action: "channel_solo", arg: i + 1 }) }, "S");
    // Con «Todo junto» encendido la S se cambia por esta casilla: marcado = suena junto con los demás
    const junto = el("label", { class: "junto", "data-junto": i, title: "Suena junto con los demás canales marcados" },
      el("input", { type: "checkbox", onchange: (e) => setJunto(i, e.target.checked) }));
    const fader = el("input", { type: "range", class: "fader", min: 0, max: 127, value: ch.vol, orient: "vertical" });
    fader.addEventListener("input", () => { ch.vol = +fader.value; sendD({ vol: ch.vol }); });
    const strip = el("div", { class: "strip" + (i === 9 ? " drums" : ""), "data-ch": i },
      knob, klab, inst,
      el("div", { class: "btns" }, mute, solo, junto, el("button", { onclick: () => openMore(i) }, "…")),
      fader, el("div", { class: "led", "data-led": i }),
      el("div", { class: "num", onclick: () => openMore(i) }, i + 1));
    strip._paint = paint;
    paint();
    box.append(strip);
  });
  selStrip();
  $("#mx-master").value = CFG.gain;
  mixerStatus({ muted: MX_MUTED });
  renderLayerAll();
}

function selStrip() {
  $$("#mx-strips .strip").forEach((s) => s.classList.toggle("sel", +s.dataset.ch === MX_SEL));
}

function mixerStatus(s) {
  if (!$("#mx-strips") || !CFG) return;
  MX_MUTED = s.muted || [];
  if (s.solo) MX_SOLO = s.solo;
  $$("#mx-strips .strip").forEach((st) => {
    const i = +st.dataset.ch, m = MX_MUTED.includes(i), so = MX_SOLO.includes(i);
    st.querySelector("[data-mute]").classList.toggle("act", m);
    st.querySelector("[data-solo]").classList.toggle("solo", so);
    st.querySelector("[data-led]").classList.toggle("on", !m && (!MX_SOLO.length || so));
  });
  if (s.active) liveLeds(s.active);
}

// La luz verde de cada canal se enciende fuerte mientras suena; la pestaña Mezcla la consulta 4 veces por segundo.
function liveLeds(active) {
  $$("#mx-strips .strip").forEach((st) => {
    const on = active.includes(+st.dataset.ch);
    st.querySelector("[data-led]").classList.toggle("live", on);
    st.classList.toggle("playing", on);
  });
}
setInterval(async () => {
  if (document.hidden || !$("#mezcla").classList.contains("on")) return;
  try {
    const j = await (await fetch("/api/activity")).json();
    mixerStatus({ muted: j.muted, solo: j.solo, active: j.active });
  } catch (e) { /* sin conexión */ }
}, 250);

async function openMore(i) {
  MX_SEL = i;
  selStrip();
  const ch = CFG.channels[i], box = $("#mx-more");
  const send = (d) => { Object.assign(ch, d); return api(`/api/channel/${i}`, d); };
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
  const apply = async () => {
    const [bank, prog] = (instSel.value || "0:0").split(":").map(Number);
    await send({ sf: sfSel.value, bank, prog });
    renderMixer();
  };
  sfSel.addEventListener("change", async () => { await fill(); apply(); });
  instSel.addEventListener("change", apply);
  const sl = (key, label, min = 0, max = 127, show = (v) => v) => {
    const val = ch[key] !== undefined ? ch[key] : FX_DEF[key];
    const span = el("span", {}, show(val));
    const inp = el("input", { type: "range", min, max, value: val });
    const d = debounce((v) => send({ [key]: v }));
    inp.addEventListener("input", () => { span.textContent = show(+inp.value); d(+inp.value); });
    if (key in FX_DEF) {
      inp.addEventListener("dblclick", () => { inp.value = FX_DEF[key]; span.textContent = show(FX_DEF[key]); send({ [key]: FX_DEF[key] }); });
    }
    return el("div", { class: "slider mini" }, el("label", {}, label), inp, span);
  };
  const rel = (v) => (v === 64 ? "normal" : (v > 64 ? "+" : "") + (v - 64));
  const sign = (u) => (v) => (v > 0 ? "+" : "") + v + u;
  box.innerHTML = "";
  box.append(
    el("div", { class: "row" }, el("b", {}, `Canal ${i + 1}`), sfSel, instSel,
      el("button", { class: "small", onclick: () => box.classList.add("hidden") }, "Cerrar")),
    sl("vol", "Volumen"), sl("pan", "Paneo"), sl("expr", "Expresión"), sl("rev", "Envío reverb"), sl("cho", "Envío chorus"),
    el("h3", { class: "fx-h" }, "Efectos de este canal"),
    el("p", { class: "hint" }, "Doble toque en una barra la regresa a lo normal. Los efectos generales siguen en la pestaña Efectos."),
    sl("bright", "Brillo (filtro)", 0, 127, rel), sl("reso", "Resonancia"),
    sl("atk", "Ataque", 0, 127, rel), sl("dec", "Decaimiento", 0, 127, rel), sl("rel", "Liberación", 0, 127, rel),
    sl("mod", "Vibrato"), sl("pbr", "Rango del pitch bend", 0, 24, (v) => v + " st"),
    sl("fine", "Afinación fina", -100, 100, sign(" ¢")), sl("coarse", "Transposición", -24, 24, sign(" st")),
    el("div", { class: "row" }, el("button", { class: "small", onclick: async () => { await send({ ...FX_DEF }); openMore(i); } },
      "Efectos a lo normal")),
    el("label", { class: "chk" }, el("input", { type: "checkbox", checked: ch.lock_prog,
      onchange: (e) => send({ lock_prog: e.target.checked }) }), "Ignorar cambios de programa del teclado"));
  box.classList.remove("hidden");
  // Directo a los parámetros del canal elegido, sin tener que bajar la pantalla
  requestAnimationFrame(() => box.scrollIntoView({ behavior: "smooth", block: "start" }));
  fill();
}

$$("[data-knob]").forEach((b) => b.addEventListener("click", () => {
  MX_KNOB = b.dataset.knob;
  $$("[data-knob]").forEach((x) => x.classList.toggle("on", x === b));
  $$("#mx-strips .strip").forEach((s) => s._paint());
}));
$("#mx-master").addEventListener("input", debounce((e) => { CFG.gain = +e.target.value; api("/api/gain", { value: CFG.gain }); }, 80));

// ---------- Piano virtual (pestaña Piano, en horizontal) ----------
let PV_CH = 0, PV_BASE = 48, PV_SUS = false, PV_N = Math.max(8, Math.min(36, store.get("pv-n", 21)));
function renderPianoChannels() {
  const sel = $("#pv-ch");
  if (!sel || !CFG) return;
  sel.innerHTML = "";
  CFG.channels.forEach((c, i) => sel.append(el("option", { value: i, selected: i === PV_CH }, i === 9 ? "10 (batería)" : String(i + 1))));
}
$("#pv-ch").addEventListener("change", (e) => { PV_CH = +e.target.value; });
function buildVirtualPiano() {
  const keys = $("#pv-keys");
  keys.innerHTML = "";
  const white = [0, 2, 4, 5, 7, 9, 11], blackAt = { 0: 1, 1: 3, 3: 6, 4: 8, 5: 10 };
  const N = PV_N, w = 100 / N;                             // teclas blancas a la vista
  const down = new Map();
  const note = (n, on) => api("/api/note", { ch: PV_CH, note: n, on }).catch(() => {});
  const mk = (semi, left, width, cls) => {
    const n = PV_BASE + semi;
    const k = el("div", { class: "k " + cls, style: `left:${left}%;width:${width}%`, tabindex: "0" });
    k.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      if (down.has(e.pointerId)) return;
      k.setPointerCapture(e.pointerId);
      down.set(e.pointerId, n);
      k.classList.add("down");
      note(n, true);
    });
    const up = (e) => {
      if (!down.has(e.pointerId)) return;
      down.delete(e.pointerId);
      k.classList.remove("down");
      note(n, false);
    };
    k.addEventListener("pointerup", up);
    k.addEventListener("pointercancel", up);
    k.addEventListener("keydown", (e) => {                       // OK del control remoto o Enter: suena mientras se mantiene
      if ((e.key === "Enter" || e.key === " ") && !e.repeat) { e.preventDefault(); k.classList.add("down"); note(n, true); }
    });
    k.addEventListener("keyup", (e) => {
      if (e.key === "Enter" || e.key === " ") { k.classList.remove("down"); note(n, false); }
    });
    return k;
  };
  for (let i = 0; i < N; i++) keys.append(mk(Math.floor(i / 7) * 12 + white[i % 7], i * w, w, "w"));
  for (let i = 0; i < N - 1; i++) {
    if (blackAt[i % 7] !== undefined) keys.append(mk(Math.floor(i / 7) * 12 + blackAt[i % 7], (i + 1) * w - w * 0.3, w * 0.6, "b"));
  }
}
const showPvOct = () => { $("#pv-oct").textContent = `Do${Math.floor(PV_BASE / 12) - 1}`; };
$("#pv-oct-up").addEventListener("click", () => { PV_BASE = Math.min(84, PV_BASE + 12); showPvOct(); buildVirtualPiano(); });
$("#pv-oct-dn").addEventListener("click", () => { PV_BASE = Math.max(12, PV_BASE - 12); showPvOct(); buildVirtualPiano(); });
$("#pv-sus").addEventListener("click", () => {
  PV_SUS = !PV_SUS;
  $("#pv-sus").classList.toggle("on", PV_SUS);
  api("/api/cc", { ch: PV_CH, num: 64, val: PV_SUS ? 127 : 0 }).catch(() => {});
});
$("#pv-panic").addEventListener("click", () => { PV_SUS = false; $("#pv-sus").classList.remove("on"); api("/api/action", { action: "panic" }); });
const setPvN = (n) => { PV_N = Math.max(8, Math.min(36, n)); store.set("pv-n", PV_N); $("#pv-n").textContent = PV_N; buildVirtualPiano(); };
$("#pv-keys-up").addEventListener("click", () => setPvN(PV_N + 1));
$("#pv-keys-dn").addEventListener("click", () => setPvN(PV_N - 1));
$("#pv-n").textContent = PV_N;
buildVirtualPiano();
showPvOct();

// ---------- «Todo junto»: lo que tocas suena en todos los canales activos, cada uno con su volumen ----------
function renderLayerAll() {
  const b = $("#mx-all"), sel = $("#mx-all-in");
  if (!b || !CFG || !CFG.layer_all) return;
  const la = CFG.layer_all;
  if (!Array.isArray(la.chans)) la.chans = [...Array(16).keys()];
  b.classList.toggle("on", la.on);
  $("#mx-lock").classList.toggle("on", !!CFG.layer_lock_vol);
  if (!sel.options.length) for (let i = 1; i <= 16; i++) sel.append(el("option", { value: i }, `Entrada ${i}`));
  sel.value = la.in;
  sel.hidden = !la.on;
  $("#mx-lp").hidden = !la.on;
  $$("#mx-strips [data-junto]").forEach((j) => {
    const i = +j.dataset.junto;
    j.hidden = !la.on;
    j.querySelector("input").checked = la.chans.includes(i);
    j.closest(".strip").querySelector("[data-solo]").hidden = la.on;
  });
  if (la.on) loadLayerPresets();
}

async function setJunto(i, on) {
  const s = new Set(CFG.layer_all.chans);
  if (on) s.add(i); else s.delete(i);
  CFG.layer_all.chans = [...s].sort((a, b) => a - b);
  await api("/api/layer_all", { chans: CFG.layer_all.chans });
}

// Presets de «Todo junto»: canales marcados, instrumentos, volumen, efectos, reverb, chorus y SoundFonts
async function loadLayerPresets(selected) {
  const sel = $("#mx-lp-sel");
  const j = await api("/api/layer_presets").catch(() => ({ presets: [] }));
  const cur = selected !== undefined ? selected : sel.value;
  sel.innerHTML = "";
  sel.append(el("option", { value: "" }, j.presets.length ? "Presets…" : "Sin presets"));
  for (const n of j.presets) sel.append(el("option", { value: n, selected: n === cur }, n));
}
$("#mx-lp-sel").addEventListener("change", async (e) => {
  const name = e.target.value;
  if (!name) return;
  await api("/api/layer_presets/load", { name });
  toast(`Preset «${name}» cargado`);
  await loadConfig();
});
$("#mx-lp-save").addEventListener("click", async () => {
  const name = (prompt("Nombre del preset de «Todo junto»:", $("#mx-lp-sel").value || "") || "").trim();
  if (!name) return;
  await api("/api/layer_presets", { name });
  toast(`Guardado «${name}»`);
  loadLayerPresets(name);
});
$("#mx-lp-del").addEventListener("click", async () => {
  const name = $("#mx-lp-sel").value;
  if (!name || !confirm(`¿Borrar el preset «${name}»?`)) return;
  await api("/api/layer_presets/delete", { name });
  loadLayerPresets("");
});
$("#mx-all").addEventListener("click", async () => {
  CFG.layer_all.on = !CFG.layer_all.on;
  renderLayerAll();
  await api("/api/layer_all", { on: CFG.layer_all.on });
  toast(CFG.layer_all.on ? `Todo junto: lo que tocas por el canal ${CFG.layer_all.in} suena en los canales activos` : "Todo junto apagado");
});
$("#mx-all-in").addEventListener("change", async (e) => {
  CFG.layer_all.in = +e.target.value;
  await api("/api/layer_all", { in: CFG.layer_all.in });
});
$("#mx-lock").addEventListener("click", async () => {
  CFG.layer_lock_vol = !CFG.layer_lock_vol;
  renderLayerAll();
  await api("/api/layer_all", { lock_vol: CFG.layer_lock_vol });
  toast(CFG.layer_lock_vol ? "Los estilos ya no cambian los volúmenes: mandan tus faders" : "Los estilos vuelven a poder cambiar los volúmenes");
});
