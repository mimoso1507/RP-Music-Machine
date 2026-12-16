// 0.21.0: pestañas por módulos, caja de ritmos, reproductor, acordes de Estilos, metrónomo de 4 LEDs,
// orden del audio, pantallita y respaldo del panel de 30 teclas.
"use strict";
(() => {
  let V = null;
  const MOD_TAB = { styles: "estilos", looper: "looper", sampler: "sampler", recorder: "grabador",
                    drums: "ritmos", player: "musica" };
  const ORDER_NAMES = { organeta: "Organeta (USB)", usb: "Tarjeta de sonido USB", dac: "DAC I2S" };

  async function load() {
    try { V = await api("/api/v21"); } catch (e) { return; }
    tabs(); ajustes(); estilos(); panel(); drawDrums(V.drums); sistemasCard(); actualizarCard();
  }

  // ---------- pestañas de los módulos apagados ----------
  function tabs() {
    for (const [m, t] of Object.entries(MOD_TAB)) {
      const b = $(`#tabs button[data-tab="${t}"]`);
      if (b) b.classList.toggle("hidden", !V.modules[m]);
    }
    const on = $("#tabs button.on");
    if (on && on.classList.contains("hidden")) $('#tabs button[data-tab="inicio"]').click();
  }

  // ---------- Ajustes ----------
  function card(id, title, where) {
    let c = $("#" + id);
    if (!c) { c = el("div", { class: "card", id }); (where || $("#ajustes")).append(c); }
    c.innerHTML = ""; c.append(el("h2", {}, title)); return c;
  }

  function ajustes() {
    // perfil de hardware
    let c = card("v21-hw", "Perfil del equipo");
    c.append(el("p", { class: "hint" }, "Completo = caja con panel, pantallita y LEDs. Organeta = solo la Yamaha por USB. Cambiarlo reinicia el programa (unos segundos)."));
    const hs = el("select", {});
    for (const [n, label] of Object.entries(V.hw_profiles)) hs.append(el("option", { value: n, selected: n === (V.hw_profile || "") }, label));
    hs.addEventListener("change", async () => { await api("/api/hw_profile", { name: hs.value }); toast("Reiniciando con el perfil nuevo…"); setTimeout(() => location.reload(), 6000); });
    c.append(el("label", {}, "Perfil ", hs));

    // módulos
    c = card("v21-mods", "Módulos");
    c.append(el("p", { class: "hint" }, "El Sintetizador siempre está encendido. Los módulos apagados desaparecen de la web y de la pantallita."));
    const box = el("div", { class: "form" });
    for (const [k, n] of Object.entries(V.module_names)) {
      const cb = el("input", { type: "checkbox", checked: V.modules[k] });
      cb.addEventListener("change", async () => { V.modules[k] = cb.checked; await api("/api/modules", { modules: V.modules }); tabs(); });
      box.append(el("label", { class: "chk" }, cb, " " + n));
    }
    c.append(box);
    const ps = el("select", {});
    for (const p of V.module_profiles) ps.append(el("option", { value: p.name, selected: p.name === V.module_profile }, p.name));
    c.append(el("div", { class: "row" }, el("label", {}, "Perfil de módulos ", ps),
      el("button", { onclick: async () => { const j = await api("/api/modules", { name: ps.value }); V.modules = j.modules; V.module_profile = ps.value; ajustes(); tabs(); toast("Perfil " + ps.value); } }, "Usar"),
      el("button", { onclick: async () => { const n = prompt("Nombre del perfil", ""); if (!n) return; const j = await api("/api/module_profiles", { name: n, modules: V.modules }); V.module_profiles = j.profiles; ajustes(); } }, "Guardar actual como…"),
      el("button", { class: "danger", onclick: async () => { if (!confirm("¿Borrar el perfil " + ps.value + "?")) return; const j = await api("/api/module_profiles/delete", { name: ps.value }); V.module_profiles = j.profiles; ajustes(); } }, "Borrar")));

    // orden del audio
    c = card("v21-order", "Prioridad del audio");
    c.append(el("p", { class: "hint" }, "La RP usa la primera que esté conectada, y cambia sola si la desconectas o la vuelves a conectar. Con «Tarjeta» en Automático."));
    const order = (V.audio_order || ["organeta", "usb", "dac"]).slice();
    const ol = el("div", { class: "list" });
    const drawOrder = () => {
      ol.innerHTML = "";
      order.forEach((k, i) => ol.append(el("div", { class: "item" }, el("span", {}, `${i + 1}. ${ORDER_NAMES[k] || k}`),
        el("button", { class: "small", disabled: i === 0, onclick: () => { order.splice(i - 1, 0, order.splice(i, 1)[0]); drawOrder(); save(); } }, "▲"),
        el("button", { class: "small", disabled: i === order.length - 1, onclick: () => { order.splice(i + 1, 0, order.splice(i, 1)[0]); drawOrder(); save(); } }, "▼"))));
    };
    const save = debounce(() => api("/api/audio_order", { order }).then(() => toast("Orden guardado")), 400);
    drawOrder(); c.append(ol);

    // metrónomo de 4 LEDs
    c = card("v21-metro4", "Metrónomo de 4 LEDs");
    const m = V.metro4_cfg;
    const en = el("input", { type: "checkbox", checked: m.enabled });
    en.addEventListener("change", () => api("/api/metro4", { enabled: en.checked }).then(() => toast("Se aplica al reiniciar el programa")));
    c.append(el("label", { class: "chk" }, en, " Tengo los 4 LEDs WS2812B (GPIO13)"));
    const lv = el("select", {});
    V.levels.forEach((n, i) => lv.append(el("option", { value: i, selected: i === m.level }, n)));
    lv.addEventListener("change", () => api("/api/metro4", { level: +lv.value }));
    c.append(el("label", {}, "Brillo (también con el botón del GPIO16) ", lv));
    const cols = m.colors.slice();
    const crow = el("div", { class: "row" });
    cols.forEach((col, i) => {
      const inp = el("input", { type: "color", value: col });
      inp.addEventListener("input", debounce(() => { cols[i] = inp.value; api("/api/metro4", { colors: cols }); }, 250));
      crow.append(el("label", {}, `Beat ${i + 1} `, inp));
    });
    c.append(crow);

    // zumbador de la RP
    c = card("v21-buzz", "Zumbador de la RP");
    const bz = el("input", { type: "checkbox", checked: V.rp_buzzer.enabled });
    bz.addEventListener("change", () => api("/api/rp_buzzer", { enabled: bz.checked }).then(() => toast("Se aplica al reiniciar el programa")));
    c.append(el("label", { class: "chk" }, bz, " Zumbador activo en GPIO27 (avisos: encendido, apagado, errores, dispositivos)"));

    // pantallita
    c = card("v21-screen", "Pantallita y HDMI");
    const th = el("select", {});
    for (const [k, n] of Object.entries(V.themes)) th.append(el("option", { value: k, selected: k === V.screen.theme }, n));
    th.addEventListener("change", () => api("/api/screen", { theme: th.value }));
    c.append(el("label", {}, "Tema de colores ", th));
    const sv = el("input", { type: "checkbox", checked: V.screen.split_view });
    sv.addEventListener("change", () => api("/api/screen", { split_view: sv.checked }));
    c.append(el("label", { class: "chk" }, sv, " Vista dividida: con la web abierta, la pantallita muestra la vista de escenario (acorde, tempo, beat)"));
    const hd = el("select", {});
    for (const [k, n] of Object.entries(V.hdmi_modes)) hd.append(el("option", { value: k, selected: k === (V.screen.hdmi || "off") }, n));
    hd.addEventListener("change", () => api("/api/screen", { hdmi: hd.value }));
    c.append(el("label", {}, "Salida HDMI ", hd));
    c.append(el("p", { class: "hint" }, "La salida HDMI muestra lo mismo que la pantallita, en grande. Si no hay pantalla conectada por HDMI, todo queda en la pantallita. " + (V.hdmi_connected ? "Ahora hay una pantalla HDMI conectada." : "Ahora no hay pantalla HDMI.")));
  }

  // ---------- Sistemas (multiarranque) ----------
  const GBf = (b) => (b / 1073741824).toFixed(1).replace(".", ",") + " GB";
  async function sistemasCard() {
    const c = card("v21-sis", "Sistemas en la microSD");
    let S;
    try { S = await api("/api/sistemas"); } catch (e) { c.append(el("p", { class: "hint" }, "No disponible aquí.")); return; }
    if (S.error) { c.append(el("p", { class: "hint" }, S.error)); return; }
    c.append(el("p", { class: "hint" }, "Al encender arranca el último sistema usado. Mantén el botón de encendido apretado al prender para ver el menú en la pantallita. Libre en la microSD: " + GBf(S.libre) + " de " + GBf(S.disco) + "." + (S.huecos ? " Hay espacio de " + S.huecos + " sistema(s) borrado(s) que se reutiliza al instalar." : "")));
    const reg = S.registro.sistemas;
    const list = el("div", { class: "list" });
    for (const [k, def] of Object.entries(S.catalogo)) {
      const inst = reg[k];
      const row = el("div", { class: "item" }, el("span", {}, `${inst ? "✔" : "○"} ${def.name}` + (def.datos ? ` · ${def.datos} GB` : "") + (S.registro.ultimo === k ? " · (último)" : "")));
      if (inst) row.append(el("button", { class: "small", onclick: async () => { if (!confirm("La RP se reinicia en " + def.name + ". ¿Seguro?")) return; await api("/api/sistemas/arrancar", { sistema: k }); toast("Reiniciando…"); } }, k === "midistudio" ? "Reiniciar aquí" : "Arrancar"));
      if (inst && !def.builtin) row.append(el("button", { class: "small danger", disabled: S.instalacion.running, onclick: async () => {
        if (!confirm("Se borra " + def.name + " con todo lo que tenga guardado (juegos, archivos, ajustes). Su espacio queda libre para instalar otro. ¿Seguro?")) return;
        if (!confirm("Última confirmación: ¿borrar " + def.name + "?")) return;
        try { await api("/api/sistemas/borrar", { sistema: k }); toast(def.name + " borrado"); } catch (e) { toast(String(e.message || e)); }
        sistemasCard(); } }, "Borrar"));
      else if (!def.builtin) {
        row.append(el("button", { class: "small primary", disabled: S.instalacion.running, onclick: async () => {
          if (!confirm("Se baja " + def.name + " de internet (la RP necesita estar conectada a tu red Wi-Fi) y se instala en el espacio libre. Tarda bastante. ¿Seguir?")) return;
          await api("/api/sistemas/instalar", { sistema: k }); sistemasCard(); } }, "Instalar de internet"));
        const imgs = S.imagenes || [];
        if (imgs.length) {
          const sel = el("select", {}); imgs.forEach((im) => sel.append(el("option", { value: im.path }, im.name)));
          row.append(sel, el("button", { class: "small", disabled: S.instalacion.running, onclick: async () => { await api("/api/sistemas/instalar", { sistema: k, archivo: sel.value }); sistemasCard(); } }, "Instalar este archivo"));
        }
      }
      list.append(row);
    }
    c.append(list);
    const I = S.instalacion;
    if (I.system) {
      c.append(el("p", {}, `Instalación de ${I.system}: ${I.step}` + (I.running ? ` (${I.pct} %)` : "")));
      if (I.error) c.append(el("p", { class: "hint", style: "color:#ff7a7a" }, I.error));
      if (I.running) setTimeout(sistemasCard, 3000);
    }
    const up = el("input", { type: "file", accept: ".img,.gz,.xz,.zip" });
    const st = el("span", { class: "hint" });
    up.addEventListener("change", () => {
      const f = up.files[0]; if (!f) return;
      const fd = new FormData(); fd.append("file", f);
      const x = new XMLHttpRequest(); x.open("POST", "/api/sistemas/subir");
      x.upload.onprogress = (ev) => { if (ev.lengthComputable) st.textContent = `Subiendo ${Math.round(ev.loaded * 100 / ev.total)} %`; };
      x.onload = () => { st.textContent = "Listo"; sistemasCard(); }; x.send(fd);
    });
    c.append(el("p", { class: "hint" }, "Sin internet: copia la imagen (.img, .img.gz, .img.xz o .zip) a la carpeta RP-MIDI/sistemas de la microSD desde la PC, o súbela aquí."),
      el("label", { class: "upload" }, el("span", {}, "Subir imagen de un sistema"), up), st);
  }

  // ---------- Actualizar RP MIDI Studio ----------
  async function actualizarCard(info) {
    const c = card("v21-act", "Actualizar RP MIDI Studio");
    let A;
    try { A = info || await api("/api/actualizar"); } catch (e) { c.append(el("p", { class: "hint" }, "No disponible aquí.")); return; }
    c.append(el("p", { class: "hint" }, "Cambia solo el programa (unos pocos MB). Los otros sistemas, presets, SoundFonts, grabaciones y ajustes se quedan igual: no hace falta volver a quemar la microSD."));
    c.append(el("p", {}, "Versión instalada: " + A.instalada + (A.anterior ? " · anterior guardada: " + A.anterior : "")));
    const U = A.ultima;
    if (U) c.append(el("p", {}, U.nueva ? `Hay una versión nueva: ${U.version}` : `Ya tienes la última (${U.version}).`));
    const row = el("div", { class: "row" });
    row.append(el("button", { class: "small", disabled: A.running, onclick: async () => {
      try { const r = await api("/api/actualizar/buscar", {}); actualizarCard(r); } catch (e) { /* el aviso ya salió */ } } }, "Buscar actualización"));
    if (U && U.nueva) row.append(el("button", { class: "small primary", disabled: A.running, onclick: async () => {
      if (!confirm(`Se instala la ${U.version} y el programa se reinicia. ¿Seguir?`)) return;
      await api("/api/actualizar/instalar", {}); actualizarCard(); } }, "Instalar " + U.version));
    if (A.anterior) row.append(el("button", { class: "small", disabled: A.running, onclick: async () => {
      if (!confirm(`Volver a la ${A.anterior}? El programa se reinicia.`)) return;
      await api("/api/actualizar/anterior", {}); toast("Reiniciando…"); } }, "Volver a la " + A.anterior));
    c.append(row);
    if (A.step) {
      c.append(el("p", {}, A.step + (A.running ? ` (${A.pct} %)` : "")));
      if (A.error) c.append(el("p", { class: "hint", style: "color:#ff7a7a" }, A.error));
      if (A.running) setTimeout(() => actualizarCard(), 2000);
      if (A.done) setTimeout(() => location.reload(), 12000);
    }
    // Sin «accept»: en Android el selector deja gris el .tar.gz (no conoce ese tipo) y no se podía elegir
    const up = el("input", { type: "file" });
    const st = el("span", { class: "hint" });
    up.addEventListener("change", () => {
      const f = up.files[0]; if (!f) return;
      const fd = new FormData(); fd.append("file", f);
      const x = new XMLHttpRequest(); x.open("POST", "/api/actualizar/subir");
      x.upload.onprogress = (ev) => { if (ev.lengthComputable) st.textContent = `Subiendo ${Math.round(ev.loaded * 100 / ev.total)} %`; };
      x.onload = () => { let r = {}; try { r = JSON.parse(x.responseText); } catch (e) { /* nada */ }
        if (r.error) toast(r.error); else if (x.status !== 200) toast("No se pudo subir (error " + x.status + ")");
        actualizarCard(); };       // el aviso va en un toast: la tarjeta se vuelve a dibujar y borraba el mensaje
      x.onerror = () => toast("No se pudo subir el archivo: revisa la conexión con la RP");
      st.textContent = "Subiendo…";
      x.send(fd);
    });
    c.append(el("p", { class: "hint" }, "Sin internet en la RP: baja rp-midistudio-programa-X.Y.Z.tar.gz del Release en el teléfono o la PC y súbelo aquí."),
      el("label", { class: "upload" }, el("span", {}, "Subir actualización"), up), st);
  }

  // ---------- Estilos: solo acordes ----------
  function chordSel(val, onch) {
    const r = el("select", {}), t = el("select", {});
    r.append(el("option", { value: "" }, "—"));
    V.note_names.forEach((n, i) => r.append(el("option", { value: i, selected: val && val[0] === i }, n)));
    V.chord_types.forEach((n) => t.append(el("option", { value: n, selected: val ? val[1] === n : n === "M" }, n === "M" ? "mayor" : n === "m" ? "menor" : n)));
    const f = () => onch(r.value === "" ? null : [+r.value, t.value]);
    r.addEventListener("change", f); t.addEventListener("change", f);
    return el("span", { class: "chsel" }, r, t);
  }

  function estilos() {
    const sec = $("#estilos");
    let c = $("#v21-chords");
    if (!c) { c = el("div", { class: "card", id: "v21-chords" }); sec.append(c); }
    c.innerHTML = "";
    const st = V.styles;
    c.append(el("h2", {}, "Solo acordes"));
    const co = el("input", { type: "checkbox", checked: st.chord_only });
    co.addEventListener("change", () => api("/api/styles/chords", { chord_only: co.checked }));
    c.append(el("label", { class: "chk" }, co, " Todo el teclado solo manda acordes y solo suena el acompañamiento (el acorde queda retenido)"));
    c.append(el("div", { id: "v21-chord-now", class: "bigchord" }, V.chord || "—"));

    c.append(el("h3", {}, "Panel de 30 teclas"));
    c.append(el("p", { class: "hint" }, "Tecla 1 = abajo a la izquierda, filas de 6. También se graban desde el panel: Config + Grabar acorde."));
    const pc = st.panel_chords.slice();
    const grid = el("div", { class: "pcgrid" });
    const savePc = debounce(() => api("/api/styles/chords", { panel_chords: pc }).then(() => toast("Mapa guardado")), 500);
    for (let row = 4; row >= 0; row--) for (let col = 0; col < 6; col++) {
      const i = row * 6 + col;
      grid.append(el("div", { class: "pccell" }, el("b", {}, String(i + 1)), chordSel(pc[i], (v) => { pc[i] = v; savePc(); })));
    }
    c.append(grid);

    c.append(el("h3", {}, "Teclas del teclado de computadora"));
    c.append(el("p", { class: "hint" }, "Como en One Man Band: cada tecla elegida pone un acorde. Pulsa «Aprender tecla» y toca la tecla en el teclado USB o Bluetooth."));
    const kc = Object.assign({}, st.key_chords);
    const kl = el("div", { class: "list" });
    const saveKc = () => api("/api/styles/chords", { key_chords: kc });
    const drawKc = () => {
      kl.innerHTML = "";
      for (const [k, v] of Object.entries(kc)) kl.append(el("div", { class: "item" }, el("span", {}, k.replace("KEY_", "")),
        chordSel(v, (nv) => { if (nv) { kc[k] = nv; saveKc(); } }),
        el("button", { class: "small danger", onclick: () => { delete kc[k]; drawKc(); saveKc(); } }, "Quitar")));
    };
    drawKc(); c.append(kl);
    c.append(el("button", { onclick: async (e) => {
      const r = await learn("key", e.target); if (!r) return toast("No llegó ninguna tecla");
      kc[r.key] = kc[r.key] || [0, "M"]; drawKc(); saveKc();
    } }, "Aprender tecla"));
  }

  // ---------- Panel: respaldo del panel de 30 teclas ----------
  function panel() {
    const sec = $("#panel");
    let c = $("#v21-p30");
    if (!c) { c = el("div", { class: "card", id: "v21-p30" }); sec.append(c); }
    c.innerHTML = "";
    c.append(el("h2", {}, "Panel de 30 teclas (respaldo)"));
    c.append(el("p", { class: "hint" }, "Guarda en un archivo los acordes, memorias y ajustes que viven en la Pico del panel, y devuélvelos cuando quieras."));
    const up = el("input", { type: "file", accept: ".txt" });
    up.addEventListener("change", async () => {
      const f = up.files[0]; if (!f) return;
      const fd = new FormData(); fd.append("file", f);
      const r = await fetch("/api/panel30/restore", { method: "POST", body: fd }); const j = await r.json().catch(() => ({}));
      toast(j.ok ? "Respaldo enviado al panel" : (j.error || "Error")); up.value = "";
    });
    c.append(el("div", { class: "row" }, el("a", { class: "btnlink small", href: "/api/panel30/backup" }, "Bajar respaldo"),
      el("label", { class: "upload" }, el("span", {}, "Subir respaldo"), up)));
  }

  // ---------- Ritmos ----------
  let DR = null, drPat = "A";
  function drawDrums(d) {
    if (!d) return; DR = d;
    const ctl = $("#dr-ctl"); ctl.innerHTML = "";
    const go = (body) => api("/api/drums", body).then((j) => drawDrums(j.drums));
    ctl.append(el("button", { class: d.playing ? "primary" : "", onclick: () => go({ action: "toggle" }) }, d.playing ? "■ Parar" : "▶ Tocar"));
    for (const p of ["A", "B"]) ctl.append(el("button", { class: (d.pattern === p ? "on " : "") + (d.queued === p ? "queued" : ""), onclick: () => { drPat = p; go({ action: p.toLowerCase() }); } }, "Ritmo " + p));
    ctl.append(el("button", { onclick: () => go({ action: "fill" }) }, "Relleno"));
    ctl.append(el("button", { class: "danger", onclick: () => { if (confirm("¿Borrar el ritmo " + drPat + "?")) go({ action: "clear", pattern: drPat }); } }, "Borrar " + drPat));
    const vol = el("input", { type: "range", min: 0, max: 127, value: d.volume });
    vol.addEventListener("input", debounce(() => api("/api/drums", { volume: +vol.value }), 200));
    const tempo = el("input", { type: "number", min: 30, max: 300, value: Math.round((CFG && CFG.transport && CFG.transport.bpm) || 100), style: "width:5em" });
    tempo.addEventListener("change", () => api("/api/drums", { tempo: +tempo.value }));
    ctl.append(el("label", {}, "Volumen ", vol), el("label", {}, "Tempo ", tempo));
    drPat = d.pattern || drPat;
    const g = $("#dr-grid"); g.innerHTML = "";
    const pat = d.patterns[drPat];
    d.voices.forEach((name, v) => {
      g.append(el("div", { class: "drname" }, name));
      for (let s = 0; s < 16; s++) {
        const val = pat[v][s];
        g.append(el("button", { class: `drc v${val}${s % 4 === 0 ? " beat" : ""}${d.playing && d.step === s ? " now" : ""}`,
          onclick: async (e) => { const j = await api("/api/drums", { action: "cell", pattern: drPat, voice: v, step: s }); pat[v][s] = j.value; e.target.className = `drc v${j.value}${s % 4 === 0 ? " beat" : ""}`; } }));
      }
    });
  }

  // ---------- Música ----------
  async function music() {
    let j; try { j = await api("/api/music"); } catch (e) { return; }
    const p = j.player;
    $("#mu-now").textContent = p.song ? `${p.playing && !p.paused ? "▶" : "❚❚"} ${p.song}  (${p.index + 1}/${p.count})` : "Nada sonando";
    const ctl = $("#mu-ctl"); ctl.innerHTML = "";
    const go = (b) => api("/api/music", b).then(music);
    ctl.append(el("button", { onclick: () => go({ action: "prev" }) }, "⏮"),
      el("button", { class: "primary", onclick: () => go({ action: "toggle" }) }, p.playing && !p.paused ? "❚❚ Pausa" : "▶ Play"),
      el("button", { onclick: () => go({ action: "next" }) }, "⏭"));
    const out = $("#mu-out"); out.value = (V && V.player_cfg.output) || "bt";
    out.onchange = () => api("/api/music", { output: out.value }).then(() => { if (V) V.player_cfg.output = out.value; toast("Salida cambiada"); });
    const list = $("#mu-list"); list.innerHTML = "";
    for (const f of j.folders) list.append(el("div", { class: "item" }, el("span", {}, `▸ ${f.folder || "(principal)"} · ${f.songs.length} canciones`),
      el("button", { class: "small", onclick: () => go({ folder: f.folder || "." }) }, "Tocar")));
    for (const pl of j.playlists) list.append(el("div", { class: "item" }, el("span", {}, `☰ ${pl}`),
      el("button", { class: "small", onclick: () => go({ playlist: pl }) }, "Tocar")));
  }
  $("#mu-file").addEventListener("change", async (e) => {
    const fd = new FormData(); fd.append("folder", $("#mu-folder").value || "Música");
    for (const f of e.target.files) fd.append("files", f);
    $("#mu-up").textContent = "Subiendo…";
    const xhr = new XMLHttpRequest(); xhr.open("POST", "/api/music/upload");
    xhr.upload.onprogress = (ev) => { if (ev.lengthComputable) $("#mu-up").textContent = `Subiendo… ${Math.round(ev.loaded * 100 / ev.total)} %`; };
    xhr.onload = () => { let r = {}; try { r = JSON.parse(xhr.responseText); } catch (x) {}
      $("#mu-up").textContent = r.ok ? `Listo: ${r.saved.length} archivo(s) en ${r.folder}` : (r.error || "Error"); e.target.value = ""; music(); };
    xhr.send(fd);
  });

  // ---------- refresco ----------
  $$("#tabs button").forEach((b) => b.addEventListener("click", () => {
    if (b.dataset.tab === "musica") music();
    if (b.dataset.tab === "ritmos") api("/api/v21").then((j) => { V = j; drawDrums(j.drums); }).catch(() => {});
  }));
  setInterval(async () => {
    const t = $("#tabs button.on"); if (!t || document.hidden) return;
    if (t.dataset.tab === "ritmos" || t.dataset.tab === "estilos") {
      try { const j = await api("/api/v21"); V.chord = j.chord;
        if (t.dataset.tab === "ritmos" && j.drums.playing) drawDrums(j.drums);
        const n = $("#v21-chord-now"); if (n) n.textContent = j.chord || "—";
      } catch (e) {}
    } else if (t.dataset.tab === "musica") music();
  }, 1500);
  load();
})();
