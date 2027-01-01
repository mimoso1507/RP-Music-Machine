// Pestaña Multipistas (0.29.0): arriba lo mismo que la pantallita, en grande y táctil; abajo el plato elegido,
// el proyecto, exportar y los atajos.
"use strict";

(function () {
  let MP = null;
  let holdTimer = null, held = false, pressing = null;
  // al soltar (aunque la casilla se haya redibujado mientras tanto): toque corto = tocar el plato
  document.addEventListener("pointerup", () => {
    if (pressing === null) return;
    const i = pressing;
    pressing = null;
    clearTimeout(holdTimer);
    if (!held) post(`plato/${i}/tocar`);
  });
  document.addEventListener("pointercancel", () => { pressing = null; clearTimeout(holdTimer); });
  const NAMES = ["Piano", "Bajo", "Batería", "Guitarra", "Cuerdas", "Voz", "Coros", "Melodía", "Acordes", "Teclado", "Pads"];
  const mmss = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
  const on = () => $("#multipistas") && $("#multipistas").classList.contains("on");
  const post = (path, data) => api("/api/multipistas/" + path, data || {}).then((j) => { if (j.state) { MP = j.state; render(); } return j; });

  async function refresh() {
    MP = await api("/api/multipistas");
    render();
  }

  function render() {
    if (!MP) return;
    const v = MP;
    // línea de arriba
    const head = $("#mp-head");
    head.innerHTML = "";
    const st = v.state === "rec" ? "● GRABANDO" : v.state === "armed" ? "esperando la primera nota…" : v.state === "count" ? "cuenta previa…" : v.playing ? "▶ sonando" : "";
    head.append(el("b", {}, v.project || "—"), el("span", { class: "mp-time" }, `${mmss(v.pos)} / ${mmss(v.length)}`),
      el("span", { class: "mp-bpm" }, `${Math.round(v.bpm)} BPM`), el("span", { class: "mp-st " + v.state }, st));
    if (v.warning) head.append(el("div", { class: "mp-warn" }, "⚠ " + v.warning));
    // los 18 platos (no se redibujan mientras un dedo está encima)
    const grid = $("#mp-grid");
    if (pressing === null) grid.innerHTML = "";
    v.platos.forEach((p, i) => {
      const rec = v.rec_i === i;
      const cls = ["mp-cell"];
      if (p.empty) cls.push("empty");
      if (!p.audible && !p.empty) cls.push("dim");
      if (i === v.sel) cls.push("sel");
      if (rec) cls.push(v.state);
      const kind = (p.kind || p.want).toUpperCase();
      let sub = p.empty ? "vacío · " + kind : `${p.loop ? "↻ " : ""}${kind} ${mmss(p.length)}`;
      if (rec && v.state === "rec") sub = "● REC " + mmss(v.pos);
      else if (rec && v.state === "armed") sub = kind === "MIDI" ? "toca la 1.ª nota (o toca otra vez)" : "toca otra vez para grabar";
      else if (rec && v.state === "count") sub = "cuenta previa…";
      const c = el("button", { class: cls.join(" ") }, el("b", {}, `${i + 1} ${p.label}`), el("small", {}, sub),
        el("span", { class: "mp-ms" }, (p.solo ? "S " : "") + (p.mute ? "M" : "")));
      c.addEventListener("pointerdown", () => {
        held = false;
        pressing = i;
        clearTimeout(holdTimer);
        holdTimer = setTimeout(() => {                     // mantener 2 s = opciones del plato
          held = true;
          post(`plato/${i}/elegir`).then(() => $("#mp-plato-card").scrollIntoView({ behavior: "smooth" }));
        }, 2000);
      });
      c.addEventListener("contextmenu", (e) => e.preventDefault());
      if (pressing === null) grid.append(c);
    });
    // controles de abajo
    const sel = v.platos[v.sel];
    const ctl = $("#mp-ctl");
    ctl.innerHTML = "";
    ctl.append(
      el("button", { class: v.playing ? "on" : "", onclick: () => post("play") }, v.playing ? "❚❚ Pausa" : "▶ Reproducir"),
      el("button", { onclick: () => post("stop") }, "■ Stop"),
      el("button", { class: sel.solo ? "on" : "", onclick: () => post(`plato/${v.sel}/solo`) }, "SOLO"),
      el("button", { class: sel.mute ? "on" : "", onclick: () => post(`plato/${v.sel}/mute`) }, "MUTE"),
      el("button", { onclick: () => $("#mp-proj-card").scrollIntoView({ behavior: "smooth" }) }, "Más ▾"));
    $("#mp-level").style.width = Math.min(100, v.level * 100) + "%";
    renderPlato();
    renderProject();
    renderExport();
  }

  // --- plato elegido -------------------------------------------------------------------------------
  let platoKey = "";
  async function renderPlato() {
    const v = MP;
    const i = v.sel;
    const p = v.platos[i];
    $("#mp-sel").textContent = `${i + 1} · ${p.label}`;
    const key = JSON.stringify([i, p, v.state, v.rec_i]);
    if (key === platoKey) return;
    const ae = document.activeElement;
    if (ae && $("#mp-plato").contains(ae) && ["INPUT", "SELECT"].includes(ae.tagName)) return;
    platoKey = key;
    const box = $("#mp-plato");
    box.innerHTML = "";
    const set = (data) => post(`plato/${i}/ajustes`, data);
    const name = el("input", { type: "text", maxlength: 20, value: p.name || "", list: "mp-names", placeholder: "Nombre corto (Piano, Voz…)" });
    name.addEventListener("change", () => set({ name: name.value }));
    const kind = sel([["midi", "MIDI (lo que tocas)"], ["voz", "Voz (micrófono USB)"]], p.kind || p.want, (k) => set({ kind: k }));
    kind.disabled = !p.empty;
    box.append(el("datalist", { id: "mp-names" }, ...NAMES.map((n) => el("option", { value: n }))),
      field("Nombre", name), field("Tipo" + (p.empty ? "" : " (fijo: vacía el plato para cambiarlo)"), kind));
    if ((p.kind || p.want) === "midi") {
      const sfName = p.sf || (CFG && CFG.channels[0].sf) || "";
      const sfSel = sel(SFS.map((s) => [s.name, s.name]), sfName, (s) => set({ sf: s, bank: 0, prog: 0 }));
      const instSel = el("select", {}, el("option", {}, "Cargando…"));
      const drums = chk("Batería (banco 128)", p.bank === 128, (d) => set({ sf: sfName, bank: d ? 128 : 0, prog: 0 }));
      box.append(field("SoundFont", sfSel), field("Instrumento", instSel), drums);
      instruments(sfName).then((list) => {
        instSel.innerHTML = "";
        const mine = list.filter((x) => (x.bank === 128) === (p.bank === 128));
        for (const x of (mine.length ? mine : list)) {
          instSel.append(el("option", { value: `${x.bank}:${x.prog}`, selected: x.bank === p.bank && x.prog === p.prog },
            `${String(x.prog + 1).padStart(3, "0")} ${x.name}`));
        }
        if (!list.length) instSel.append(el("option", {}, "Sin lista (¿sonido apagado?)"));
      });
      instSel.addEventListener("change", () => { const [b, pr] = instSel.value.split(":").map(Number); set({ sf: sfName, bank: b, prog: pr }); });
    } else {
      box.append(field("Efecto de la voz (después de grabar)", sel(Object.entries(v.fx_names), p.fx, (f) => set({ fx: f }))),
        el("p", { class: "hint" }, "El efecto se aplica a la toma guardada; la original no se toca. Cambiarlo no borra nada."));
    }
    const vol = el("input", { type: "range", min: 0, max: 127, value: p.vol });
    vol.addEventListener("change", () => set({ vol: +vol.value }));
    const pan = el("input", { type: "range", min: 0, max: 127, value: p.pan });
    pan.addEventListener("change", () => set({ pan: +pan.value }));
    if (!p.empty && p.kind === "midi")
      box.append(chk("Loop: se repite hasta que termina la canción", !!p.loop, (l) => set({ loop: l })));
    if (!p.empty) {
      const libres = v.platos.filter((q) => q.empty);
      if (libres.length) box.append(field("Copiar a un plato vacío", sel([["", "—"], ...libres.map((q) => [q.i, `Plato ${q.i + 1}`])], "", (k) => k !== "" && post(`plato/${i}/copiar`, { a: +k }))));
    }
    box.append(field("Volumen", vol), field("Paneo (izquierda · derecha)", pan),
      el("div", { class: "row" },
        el("button", { class: "primary", onclick: () => post(`plato/${i}/tocar`) }, v.rec_i === i && v.state === "rec" ? "■ Parar y guardar" : "● Grabar"),
        el("button", { disabled: !p.has_undo, onclick: () => post(`plato/${i}/deshacer`) }, "Deshacer toma"),
        el("button", { class: "danger", disabled: p.empty, onclick: () => confirm(`¿Vaciar el plato ${i + 1}? (Deshacer lo recupera)`) && post(`plato/${i}/vaciar`) }, "Vaciar plato")),
      el("div", { class: "row" }, ...v.platos.map((q, k) => el("button", { class: "small" + (k === i ? " primary" : ""), onclick: () => post(`plato/${k}/elegir`) }, String(k + 1)))));
  }

  // --- proyecto ----------------------------------------------------------------------------------------
  let projKey = "";
  function renderProject() {
    const v = MP;
    const key = JSON.stringify([v.project, v.projects, v.bpm, v.count_in, v.click, v.monitor]);
    if (key === projKey) return;
    const ae = document.activeElement;
    if (ae && $("#mp-proj").contains(ae) && ["INPUT", "SELECT"].includes(ae.tagName)) return;
    projKey = key;
    const box = $("#mp-proj");
    box.innerHTML = "";
    const bpm = num(Math.round(v.bpm), 30, 300, 1, (b) => post("bpm", { bpm: b }));
    box.append(field("Proyecto abierto", sel(v.projects.map((n) => [n, n]), v.project, (n) => post("abrir", { name: n }))),
      el("div", { class: "row" },
        el("button", { onclick: () => { const n = prompt("Nombre del proyecto nuevo (vacío = automático)", ""); n !== null && post("nuevo", { name: n }); } }, "Proyecto nuevo"),
        el("button", { onclick: () => { const n = prompt("Nombre nuevo", v.project); n && post("renombrar", { name: n }); } }, "Renombrar"),
        el("button", { class: "danger", onclick: () => { const n = prompt(`Para BORRAR «${v.project}» con todas sus pistas escribe su nombre:`); n && post("borrar", { name: v.project, confirmar: n }); } }, "Borrar proyecto")),
      field("BPM de esta grabación (metrónomo y LEDs)", bpm),
      field("Cuenta previa al grabar sin esperar nota", sel([[0, "Sin cuenta"], [1, "1 compás"], [2, "2 compases"]], v.count_in, (c) => post("opciones", { count_in: +c }))),
      chk("Clic mientras graba", v.click, (c) => post("opciones", { click: c })),
      chk("Escuchar la voz en vivo (audífonos o bocinas de la tarjeta del micrófono)", v.monitor, (m) => post("opciones", { monitor: m })),
      el("p", { class: "hint" }, "Todo se guarda en la microSD apenas termina cada toma. Nada se borra solo: solo con «Vaciar plato» o «Borrar proyecto»."));
  }

  // --- exportar ---------------------------------------------------------------------------------------
  let expKey = "";
  function renderExport() {
    const v = MP;
    const key = JSON.stringify([v.export, v.exported, v.project]);
    if (key === expKey) return;
    expKey = key;
    const box = $("#mp-exp");
    box.innerHTML = "";
    const busy = (v.export || "").startsWith("Exportando");
    box.append(el("div", { class: "row" },
      el("button", { class: "primary", disabled: busy, onclick: () => post("exportar", { que: "todo" }) }, "Exportar todo"),
      el("button", { disabled: busy, onclick: () => post("exportar", { que: "midi" }) }, "Solo MIDI")),
    el("p", { class: "hint" }, v.export || "«Exportar todo» hace: MIDI con todas las pistas, un WAV por plato, la mezcla masterizada en WAV y MP3, y un ZIP con todo. Tarda un poco en la RP."));
    const list = el("div", { class: "list" });
    for (const f of v.exported) list.append(el("div", { class: "item" }, el("div", { class: "grow" }, el("b", {}, f)),
      el("a", { href: "/api/multipistas/archivo/" + encodeURIComponent(f), class: "small", download: f }, "Bajar")));
    box.append(list);
  }

  // --- teclas del panel de 30 (0.36.0) -------------------------------------------------------------------
  // Las 30 teclas como se ven de frente: arriba la fila 25-30, abajo la 1-6. Cada una con su acción.
  let TK = null;
  async function renderTeclas() {
    const box = $("#mp-teclas");
    if (!box) return;
    if (!TK) TK = await api("/api/multipistas/teclas");
    box.innerHTML = "";
    const grid = el("div", { class: "mp-tk-grid" });
    for (let fila = 4; fila >= 0; fila--) {
      for (let c = 0; c < 6; c++) {
        const k = fila * 6 + c;
        const s = sel(Object.entries(TK.acciones), TK.teclas[k], async (a) => {
          const lst = TK.teclas.slice();
          lst[k] = a;
          const j = await api("/api/multipistas/teclas", { teclas: lst });
          if (j.teclas) TK.teclas = j.teclas;
          renderTeclas();
        });
        grid.append(el("label", { class: "mp-tk" + (TK.teclas[k] === TK.fabrica[k] ? "" : " cambiada") }, el("b", {}, String(k + 1)), s));
      }
    }
    box.append(grid,
      el("p", { class: "hint" }, "Primero la orden y después el plato: por ejemplo Mute y luego el plato 3. Tocar la misma orden otra vez la cancela. Grabar → plato: las 18 de abajo pasan a ser el instrumento y graba con tu primera nota; Grabar otra vez termina y guarda. Copiar → plato grabado → plato vacío. Sonido → plato → una de las 18 de abajo: " + TK.sonidos.map((n, i) => `${i + 1} ${n}`).join(", ") + ". Vaciar se mantiene 2 s y luego el plato. En Multipistas el botón METRÓNOMO es el Clic."),
      el("div", { class: "row" }, el("button", { onclick: async () => { const j = await api("/api/multipistas/teclas", { fabrica: true }); if (j.teclas) TK.teclas = j.teclas; renderTeclas(); } }, "Volver a las de fábrica")));
  }

  document.querySelectorAll('#tabs button[data-tab="multipistas"]').forEach((b) => b.addEventListener("click", () => { setTimeout(refresh, 30); TK = null; setTimeout(renderTeclas, 60); }));
  setInterval(() => { if (!document.hidden && on()) refresh().catch(() => {}); }, 700);
  window.mpRefresh = refresh;
})();
