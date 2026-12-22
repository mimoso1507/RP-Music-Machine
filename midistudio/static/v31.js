// RP MIDI Studio 0.31.0: Batocera en la misma microSD (versión cajón) con monitor de la instalación en tiempo real.
"use strict";

const BAT_FASES = {
  nada: "Batocera no está instalada", buscando: "Buscando la imagen de Batocera", descargando: "Descargando",
  particiones: "Preparando las particiones", copiando: "Copiando Batocera a la microSD",
  terminando: "Terminando", lista: "Batocera instalada", error: "La instalación falló",
};
let batUsbKey = "";

function batPintar(st) {
  const fase = st.fase || "nada";
  const corriendo = !!st.corriendo;
  const pct = fase === "lista" ? 100 : Math.max(0, Math.min(100, st.pct || 0));
  $("#bat-barra").style.width = `${corriendo || fase === "lista" || fase === "error" ? pct : 0}%`;
  $("#bat-barra").style.background = fase === "error" ? "#e5484d" : fase === "lista" ? "#30a46c" : "";
  const kv = [["Estado", BAT_FASES[fase] || fase]];
  if (corriendo) kv.push(["Avance", `${pct}%`]);
  if (st.instalada) kv.push(["Partición", `p${st.particion}`]);
  kv.push(["Modo mando Bluetooth", st.mando_bt ? "encendido (Wi-Fi apagado)" : "apagado"]);
  $("#bat-estado").replaceChildren(...kv.map(([k, v]) => el("div", {}, el("b", {}, k), " ", String(v))));
  $("#bat-paso").textContent = corriendo ? (st.msg || "") : fase === "error" ? (st.error || st.msg || "") : "";
  const aviso = $("#bat-aviso");
  if (corriendo && st.trabada) {
    aviso.textContent = `Parece trabada: ${Math.round(st.sin_avance_s / 60)} min sin avanzar. Revisa el internet o ` +
      "cancela y prueba desde una memoria USB.";
    aviso.classList.remove("hidden");
  } else aviso.classList.add("hidden");
  $("#bat-log").textContent = (st.log || []).join("\n");
  $("#bat-instalar").classList.toggle("hidden", corriendo);
  $("#bat-instalar").textContent = st.instalada ? "Reinstalar Batocera (internet)" : "Instalar Batocera (internet)";
  $("#bat-cancelar").classList.toggle("hidden", !corriendo);
  $("#bat-arrancar").classList.toggle("hidden", corriendo || !st.instalada);
  const usb = st.usb || [];
  const key = usb.join("|");
  if (key !== batUsbKey) {
    batUsbKey = key;
    $("#bat-usb").replaceChildren(...usb.map((f) => el("option", { value: f }, f.split("/").pop())));
  }
  $("#bat-usb").classList.toggle("hidden", corriendo || !usb.length);
  $("#bat-instalar-usb").classList.toggle("hidden", corriendo || !usb.length);
  return corriendo;
}

let batTimer = null;
async function batCargar() {
  clearTimeout(batTimer);
  let corriendo = false;
  try { corriendo = batPintar(await (await fetch("/api/batocera")).json()); } catch (e) { /* sin conexión */ }
  // Mientras instala se actualiza cada segundo; si no, cada 10 s (y solo con la página a la vista)
  batTimer = setTimeout(batCargar, document.hidden ? 15000 : corriendo ? 1000 : 10000);
}

if ($("#bat-card")) {
  $("#bat-instalar").addEventListener("click", async () => {
    const msg = "Se descarga Batocera (unos 2 GB) y se instala en el espacio libre de la microSD. RP MIDI Studio " +
      "sigue funcionando mientras tanto. Puede tardar 30-60 min. ¿Seguir?";
    if (!confirm(msg)) return;
    await api("/api/batocera/instalar", {});
    batCargar();
  });
  $("#bat-instalar-usb").addEventListener("click", async () => {
    await api("/api/batocera/instalar", { origen: $("#bat-usb").value });
    batCargar();
  });
  $("#bat-cancelar").addEventListener("click", async () => { await api("/api/batocera/cancelar", {}); batCargar(); });
  $("#bat-arrancar").addEventListener("click", async () => {
    if (!confirm("La RP se reinicia en Batocera. Para volver, toca BATOCERA en el panel. ¿Seguir?")) return;
    await api("/api/batocera/arrancar", {});
    toast("Reiniciando en Batocera…");
  });
  batCargar();
}
