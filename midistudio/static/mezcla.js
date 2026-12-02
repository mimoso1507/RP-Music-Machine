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
let MX_KNOB = "pan", MX_SEL = 0, MX_BASE = 60, MX_MUTED = [];
const MX_LAB = { pan: "Panpot", rev: "Reverb", cho: "Chorus" };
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
    const knob = el("div", { class: "knob" });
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
    knob.addEventListener("dblclick", () => {
      const d = MX_KNOB === "pan" ? 64 : 0;
      ch[MX_KNOB] = d; paint(); send({ [MX_KNOB]: d });
    });
    const inst = el("button", { class: "inst", onclick: () => openMore(i) }, "…");
    chInstName(i).then((n) => { inst.textContent = n; });
    const mute = el("button", { "data-mute": i, onclick: () => api("/api/action", { action: "channel_mute", arg: i + 1 }) }, "M");
    const fader = el("input", { type: "range", class: "fader", min: 0, max: 127, value: ch.vol, orient: "vertical" });
    fader.addEventListener("input", () => { ch.vol = +fader.value; sendD({ vol: ch.vol }); });
    const strip = el("div", { class: "strip" + (i === 9 ? " drums" : ""), "data-ch": i },
      knob, klab, inst,
      el("div", { class: "btns" }, mute, el("button", { onclick: () => openMore(i) }, "…")),
      fader, el("div", { class: "led", "data-led": i }),
      el("div", { class: "num", onclick: () => { MX_SEL = i; selStrip(); } }, i + 1));
    strip._paint = paint;
    paint();
    box.append(strip);
  });
  selStrip();
  $("#mx-master").value = CFG.gain;
  mixerStatus({ muted: MX_MUTED });
}

function selStrip() {
  $$("#mx-strips .strip").forEach((s) => s.classList.toggle("sel", +s.dataset.ch === MX_SEL));
}

function mixerStatus(s) {
  if (!$("#mx-strips") || !CFG) return;
  MX_MUTED = s.muted || [];
  $$("#mx-strips .strip").forEach((st) => {
    const i = +st.dataset.ch, m = MX_MUTED.includes(i);
    st.querySelector("[data-mute]").classList.toggle("act", m);
    st.querySelector("[data-led]").classList.toggle("on", !m);
  });
}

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
  const sl = (key, label) => {
    const span = el("span", {}, ch[key]);
    const inp = el("input", { type: "range", min: 0, max: 127, value: ch[key] });
    const d = debounce((v) => send({ [key]: v }));
    inp.addEventListener("input", () => { span.textContent = inp.value; d(+inp.value); });
    return el("div", { class: "slider mini" }, el("label", {}, label), inp, span);
  };
  box.innerHTML = "";
  box.append(
    el("div", { class: "row" }, el("b", {}, `Canal ${i + 1}`), sfSel, instSel,
      el("button", { class: "small", onclick: () => box.classList.add("hidden") }, "Cerrar")),
    sl("vol", "Volumen"), sl("pan", "Paneo"), sl("rev", "Envío reverb"), sl("cho", "Envío chorus"),
    el("label", { class: "chk" }, el("input", { type: "checkbox", checked: ch.lock_prog,
      onchange: (e) => send({ lock_prog: e.target.checked }) }), "Ignorar cambios de programa del teclado"));
  box.classList.remove("hidden");
  fill();
}

$$("[data-knob]").forEach((b) => b.addEventListener("click", () => {
  MX_KNOB = b.dataset.knob;
  $$("[data-knob]").forEach((x) => x.classList.toggle("on", x === b));
  $$("#mx-strips .strip").forEach((s) => s._paint());
}));
$("#mx-master").addEventListener("input", debounce((e) => { CFG.gain = +e.target.value; api("/api/gain", { value: CFG.gain }); }, 80));
