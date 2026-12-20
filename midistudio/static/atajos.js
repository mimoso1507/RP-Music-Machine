// Atajos por modo (0.29.0): al final de cada pestaña (Sonidos = Sintetizador, Estilos, Looper, Sampler, Multipistas)
// una sección para asignar teclas (teclado USB o Bluetooth) o teclas/botones MIDI (la Yamaha u otro aparato) a las
// funciones de ese modo. Una función puede tener varios atajos. La página general de Controles sigue igual.
// Con una tecla MIDI asignada, en su modo esa tecla hace la función y deja de sonar.
"use strict";

(function () {
  const PREFIX = { styles: ["style_"], looper: ["loop_"], sampler: ["pad_", "kit_"], recorder: ["mp_", "rec_toggle"] };
  const MODE_TITLE = { synth: "Sintetizador", styles: "Estilos", looper: "Looper", sampler: "Sampler", recorder: "Multipistas" };
  const ALL_PREFIXES = [].concat(...Object.values(PREFIX));
  const isModeAction = (k) => ALL_PREFIXES.some((p) => k.startsWith(p));

  function actionsFor(mode) {
    const own = [], general = [];
    for (const [k, label] of Object.entries(ACTIONS)) {
      if (k === "none") continue;
      if (mode !== "synth" && (PREFIX[mode] || []).some((p) => k.startsWith(p))) own.push([k, label]);
      else if (!isModeAction(k)) (mode === "synth" ? own : general).push([k, label]);
    }
    return { own, general };
  }

  function source(m) {
    return m.kind === "key" ? `Tecla ${m.key.replace("KEY_", "")}${m.device ? " (" + m.device + ")" : ""}` : mappingLabel(m);
  }

  function render(box) {
    const mode = box.dataset.mode;
    const card = box.closest(".card");
    if (card && card.parentNode && card.parentNode.lastElementChild !== card) card.parentNode.append(card);   // siempre al final
    box.innerHTML = "";
    const mine = (CFG.direct || []).filter((m) => m.mode === mode);
    box.append(el("p", { class: "hint" }, `Atajos que solo valen en ${MODE_TITLE[mode]}. «Aprender» y luego toca la tecla del teclado ` +
      "(USB o Bluetooth) o la tecla/botón del aparato MIDI (la Yamaha, el panel u otro). Puedes poner varios atajos a la misma función."));
    const list = el("div", { class: "list" });
    if (!mine.length) list.append(el("p", { class: "hint" }, "Todavía no hay atajos en este modo."));
    for (const m of mine) {
      list.append(el("div", { class: "item" }, el("div", { class: "grow" }, el("b", {}, source(m)), el("small", {}, " → " + actionText(m.action, m.arg))),
        el("button", { class: "small danger", onclick: () => api(`/api/direct/${m.id}`, undefined, "DELETE").then(loadConfig).then(renderAll) }, "Quitar")));
    }
    const form = el("div", { class: "form hidden" });
    const ask = async (kind, b) => {
      const r = await learn(kind, b);
      if (!r) return toast(kind === "key" ? "No se pulsó ninguna tecla" : "No llegó ningún evento MIDI");
      const src = kind === "key" ? { kind: "key", key: r.key, device: r.device } : { kind: "midi", ...r };
      const { own, general } = actionsFor(mode);
      const s = el("select", {}, el("optgroup", { label: MODE_TITLE[mode] }, ...own.map(([k, t]) => el("option", { value: k }, t))),
        general.length ? el("optgroup", { label: "Generales" }, ...general.map(([k, t]) => el("option", { value: k }, t))) : null);
      const argBox = el("span");
      const upd = () => { argBox.innerHTML = ""; const a = argInput(s.value, 1); if (a) argBox.append(a); };
      s.addEventListener("change", upd);
      upd();
      form.innerHTML = "";
      form.classList.remove("hidden");
      form.append(el("p", {}, el("b", {}, kind === "key" ? source(src) : "Detectado: " + mappingLabel(src))),
        el("div", { class: "row" }, s, argBox,
          el("button", { class: "primary", onclick: async () => {
            const a = argBox.querySelector("input");
            await api("/api/direct", { ...src, mode, action: s.value, arg: a ? +a.value : 0 });
            await loadConfig();
            renderAll();
            toast("Atajo guardado");
          } }, "Guardar"), el("button", { onclick: () => form.classList.add("hidden") }, "Cancelar")));
    };
    const bKey = el("button", { class: "primary", onclick: (e) => ask("key", e.target) }, "Aprender tecla (teclado)");
    const bMidi = el("button", { onclick: (e) => ask("midi", e.target) }, "Aprender MIDI (Yamaha u otro)");
    box.append(list, el("div", { class: "row" }, bKey, bMidi), form);
  }

  function renderAll() {
    if (!CFG) return;
    document.querySelectorAll(".atajos[data-mode]").forEach(render);
  }
  // se dibujan al cargar la configuración y al cambiar de pestaña
  const t = setInterval(() => { if (CFG && Object.keys(ACTIONS).length) { clearInterval(t); renderAll(); } }, 300);
  document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => setTimeout(renderAll, 50)));
  window.renderAtajos = renderAll;
})();
