// RP MIDI Studio 0.29.0: apagado seguro con atajo, Probar botones y Multipistas.

// ---------- apagado seguro ----------
function apagadoTexto(c) {
  if (c.kind === "key") return `Tecla ${c.key.replace("KEY_", "")}${c.device ? " de " + c.device : ""}`;
  if (c.kind === "midi") {
    const what = c.type === "note" ? `nota ${noteName(c.num)}` : c.type === "cc" ? `CC ${c.num}` : `programa ${c.num}`;
    return `${what}${c.ch ? ", canal " + c.ch : ""}${c.device ? " de " + c.device : ""}`;
  }
  return "ninguno";
}
async function apagadoCargar() {
  const c = await api("/api/apagado");
  $("#apagado-actual").textContent = apagadoTexto(c);
  $("#apagado-hold").value = c.hold_s;
  $("#apagado-hold-v").textContent = `${c.hold_s} s`;
}
async function apagadoAprender(kind) {
  toast(kind === "key" ? "Aprieta la tecla en tu teclado (15 s)…" : "Aprieta el botón o la tecla MIDI (15 s)…");
  const r = await api("/api/learn", { kind });
  if (!r.result) { toast("No llegó nada: prueba otra vez"); return; }
  const b = kind === "key" ? { kind: "key", key: r.result.key, device: r.result.device }
    : { kind: "midi", device: r.result.device, type: r.result.type, ch: r.result.ch, num: r.result.num };
  await api("/api/apagado", b);
  toast("Atajo de apagado guardado");
  apagadoCargar();
}
if ($("#apagado-card")) {
  $("#apagado-aprender-tecla").addEventListener("click", () => apagadoAprender("key"));
  $("#apagado-aprender-midi").addEventListener("click", () => apagadoAprender("midi"));
  $("#apagado-borrar").addEventListener("click", async () => { await api("/api/apagado", { borrar: true }); apagadoCargar(); });
  $("#apagado-hold").addEventListener("input", (e) => { $("#apagado-hold-v").textContent = `${e.target.value} s`; });
  $("#apagado-hold").addEventListener("change", (e) => api("/api/apagado", { hold_s: +e.target.value }));
  apagadoCargar().catch(() => {});
}

// ---------- probar botones (en vivo) ----------
let botonesTimer = null;
async function botonesPintar() {
  const r = await api("/api/botones");
  const box = $("#botones-live");
  box.innerHTML = "";
  for (const b of r.botones) {
    const state = !b.found ? "✘ no disponible" + (b.error ? `: ${b.error}` : "")
      : b.pressed === null ? "sin lectura" : b.pressed ? "● APRETADO" : "○ suelto";
    box.append(el("div", { class: "kv" }, el("div", {}, `${b.name} · ${b.pin}`),
      el("div", { style: b.pressed ? "color:var(--ok,#3c3);font-weight:bold" : "" }, `${state} · contado ${b.count} veces`)));
  }
}
$("#botones-btn")?.addEventListener("click", () => {
  const box = $("#botones-live");
  if (botonesTimer) { clearInterval(botonesTimer); botonesTimer = null; box.classList.add("hidden"); return; }
  box.classList.remove("hidden");
  box.innerHTML = "Aprieta cada botón y mira si cambia a APRETADO…";
  botonesTimer = setInterval(() => botonesPintar().catch(() => {}), 250);
  setTimeout(() => { if (botonesTimer) { clearInterval(botonesTimer); botonesTimer = null; } }, 60000);
});
