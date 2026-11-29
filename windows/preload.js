const { contextBridge, ipcRenderer } = require("electron");

if (location.protocol === "file:") {
  // Pantalla de inicio
  contextBridge.exposeInMainWorld("rp", {
    get: () => ipcRenderer.invoke("get"),
    orient: (o) => ipcRenderer.invoke("orient", o),
    start: (o) => ipcRenderer.invoke("start", o),
  });
} else if (location.protocol === "http:") {
  // Interfaz de la RP: lo que toquen los controladores MIDI de la PC (USB o Bluetooth ya emparejados en Windows)
  // viaja a la RP, que los trata como un dispositivo más.
  window.addEventListener("DOMContentLoaded", async () => {
    if (!navigator.requestMIDIAccess) return;
    let acc;
    try { acc = await navigator.requestMIDIAccess(); } catch { return; }
    const seen = new WeakSet();
    const send = (device, type, ch, num, val) => {
      fetch(location.origin + "/api/inject", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ device, type, ch, num, val }), keepalive: true,
      }).catch(() => {});
    };
    const hook = () => {
      for (const inp of acc.inputs.values()) {
        if (seen.has(inp)) continue;
        seen.add(inp);
        const name = inp.name || "PC";
        inp.onmidimessage = (m) => {
          const [s, d1 = 0, d2 = 0] = m.data;
          const ch = s & 15;
          switch (s & 0xf0) {
            case 0x90: d2 > 0 ? send(name, "note_on", ch, d1, d2) : send(name, "note_off", ch, d1, 0); break;
            case 0x80: send(name, "note_off", ch, d1, 0); break;
            case 0xb0: send(name, "cc", ch, d1, d2); break;
            case 0xc0: send(name, "pc", ch, d1, 0); break;
            case 0xe0: send(name, "bend", ch, 0, ((d2 << 7) | d1) - 8192); break;
          }
        };
      }
    };
    acc.onstatechange = hook;
    hook();
  });
}
