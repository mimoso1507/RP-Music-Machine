// Pantalla completa, ancho completo, acceso directo y control remoto de la tele.
"use strict";

(() => {
  const root = document.documentElement;
  const get = (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } };
  const put = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* sin almacenamiento */ } };

  // ---- ancho completo
  const setWide = (on) => { root.classList.toggle("wide", on); put("wide", on ? "1" : "0"); };
  setWide(get("wide") === "1");
  const toggleWide = () => setWide(!root.classList.contains("wide"));
  $("#wide-btn").addEventListener("click", toggleWide);
  $("#sc-wide").addEventListener("click", toggleWide);

  // ---- pantalla completa (no existe en el iPhone: ahí se oculta)
  const canFs = !!(root.requestFullscreen || root.webkitRequestFullscreen);
  const toggleFs = () => {
    if (document.fullscreenElement || document.webkitFullscreenElement) (document.exitFullscreen || document.webkitExitFullscreen).call(document);
    else (root.requestFullscreen || root.webkitRequestFullscreen).call(root);
  };
  if (canFs) { $("#fs-btn").addEventListener("click", toggleFs); $("#sc-fs").addEventListener("click", toggleFs); }
  else { $("#fs-btn").hidden = true; $("#sc-fs").hidden = true; }

  // ---- acceso directo
  $("#sc-url").textContent = location.origin + "/";
  let installEvent = null;
  window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); installEvent = e; $("#sc-install").classList.remove("hidden"); });
  $("#sc-install").addEventListener("click", async () => { if (installEvent) { installEvent.prompt(); installEvent = null; $("#sc-install").classList.add("hidden"); } });

  // ---- modo TV
  const ua = navigator.userAgent;
  const isTv = /smart-?tv|tizen|web0s|webos|hbbtv|appletv|googletv|crkey|aft[a-z]|bravia|android.*\btv\b/i.test(ua) ||
    /[?&]tv=1/.test(location.search) || get("tv") === "1";
  const setTv = (on) => { root.classList.toggle("tv", on); put("tv", on ? "1" : "0"); };
  setTv(isTv && get("tv") !== "0");
  $("#sc-tv").addEventListener("click", () => setTv(!root.classList.contains("tv")));

  const legend = document.createElement("div");
  legend.className = "tv-legend";
  legend.innerHTML = '<span><i style="background:#e5484d"></i>Mezcla</span><span><i style="background:#2fd88a"></i>Piano</span>' +
    '<span><i style="background:#f0c020"></i>Estilos</span><span><i style="background:#3d8bff"></i>Efectos</span>' +
    "<span>CH+/CH−: pestaña</span><span>⏹: Pánico</span><span>Atrás: pestañas</span>";
  document.body.append(legend);

  const goTab = (t) => { const b = document.querySelector(`#tabs button[data-tab="${t}"]`); if (b) { b.click(); b.focus(); } };
  const cycleTab = (d) => {
    const bs = $$("#tabs button"), i = bs.findIndex((b) => b.classList.contains("on"));
    const b = bs[(i + d + bs.length) % bs.length];
    b.click(); b.focus();
  };

  // Códigos de los controles de las teles: Samsung Tizen, LG webOS, Android TV y genéricos.
  const COLOR = { 403: "mezcla", 404: "piano", 405: "estilos", 406: "efectos" };
  const focusables = () => $$("button, a[href], input, select, summary, [tabindex='0']").filter((e) => !e.disabled && e.offsetParent !== null);
  const spatial = (dir) => {
    const cur = document.activeElement && document.activeElement !== document.body ? document.activeElement : null;
    const list = focusables();
    if (!cur) { (list.find((e) => e.closest(".tab.on")) || list[0])?.focus(); return; }
    const a = cur.getBoundingClientRect(), ax = a.left + a.width / 2, ay = a.top + a.height / 2;
    let best = null, bestScore = Infinity;
    for (const e of list) {
      if (e === cur) continue;
      const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
      const dx = x - ax, dy = y - ay;
      const ok = dir === "ArrowRight" ? dx > 4 : dir === "ArrowLeft" ? dx < -4 : dir === "ArrowDown" ? dy > 4 : dy < -4;
      if (!ok) continue;
      const along = dir === "ArrowLeft" || dir === "ArrowRight" ? Math.abs(dx) : Math.abs(dy);
      const across = dir === "ArrowLeft" || dir === "ArrowRight" ? Math.abs(dy) : Math.abs(dx);
      const score = along + across * 2.5;
      if (score < bestScore) { bestScore = score; best = e; }
    }
    if (best) { best.focus(); best.scrollIntoView({ block: "nearest", inline: "nearest" }); }
  };

  document.addEventListener("keydown", (e) => {
    const k = e.keyCode;
    if (COLOR[k]) { e.preventDefault(); goTab(COLOR[k]); return; }
    if (k === 427 || e.key === "PageUp") { cycleTab(1); return; }        // CH+
    if (k === 428 || e.key === "PageDown") { cycleTab(-1); return; }     // CH−
    if (k === 413 || k === 178 || e.key === "MediaStop") { e.preventDefault(); api("/api/action", { action: "panic" }); return; }
    if (!root.classList.contains("tv")) return;
    if (k === 10009 || k === 461 || e.key === "GoBack" || e.key === "BrowserBack") {   // Atrás: sube a las pestañas
      e.preventDefault();
      const on = document.querySelector("#tabs button.on");
      if (on) on.focus();
      return;
    }
    const t = document.activeElement;
    if (["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].includes(e.key)) {
      if (t && t.matches && t.matches("input[type=range]") && (e.key === "ArrowLeft" || e.key === "ArrowRight")) return;   // mueve el deslizador
      if (t && t.matches && t.matches("input[type=text],input[type=password],input[type=number],select") && (e.key === "ArrowLeft" || e.key === "ArrowRight")) return;
      if (t && t.dataset && t.dataset.adjust && (e.key === "ArrowUp" || e.key === "ArrowDown")) return;                 // perilla: la maneja la Mezcla
      e.preventDefault();
      spatial(e.key);
    }
  });
})();
