// RP MIDI Studio para Windows: pantalla de inicio (vertical u horizontal, Wi-Fi o Bluetooth) y la interfaz completa de la RP.
// Conexión: primero el cable USB (la RP en 10.55.0.1 con «Conexión USB con la app» encendida); si no responde, Wi-Fi.
const { app, BrowserWindow, Menu, ipcMain, session, net, dialog, shell } = require("electron");
const { spawn } = require("child_process");
const { execFile } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const SSID = "RP-MIDI-STUDIO";
const PASS = "midistudio";
const USB_HOST = "10.55.0.1";
const REPO = "mimoso1507/RP-Music-Machine";
const DEFAULTS = { orient: "h", conn: "wifi", skip: false, host: "192.168.4.1", updCheck: 0, updSkip: "" };
const SIZES = { v: { width: 480, height: 900 }, h: { width: 1280, height: 780 } };

let win = null;
let retry = null;
// Ajustes en Documentos\RP-MIDI-Studio\ajustes.json: se ven desde el Explorador y no se pierden al desinstalar o
// reinstalar la app. Si existe el archivo viejo (carpeta interna de la app), se pasa ahí la primera vez.
const file = () => path.join(app.getPath("documents"), "RP-MIDI-Studio", "ajustes.json");
const oldFile = () => path.join(app.getPath("userData"), "ajustes.json");
function load() {
  for (const f of [file(), oldFile()]) {
    try { const v = { ...DEFAULTS, ...JSON.parse(fs.readFileSync(f, "utf8")) }; if (f !== file()) save(v); return v; } catch {}
  }
  return { ...DEFAULTS };
}
function save(v) {
  try { fs.mkdirSync(path.dirname(file()), { recursive: true }); fs.writeFileSync(file(), JSON.stringify(v, null, 2)); } catch {}
}
let cfg = DEFAULTS;

function setOrient(o) {
  cfg.orient = o === "v" ? "v" : "h";
  save(cfg);
  if (!win) return;
  win.setFullScreen(false);
  win.setSize(SIZES[cfg.orient].width, SIZES[cfg.orient].height);
  win.center();
}

// Conecta el Wi-Fi de la PC a la red de la RP (crea el perfil la primera vez).
function wifiConnect() {
  const xml = `<?xml version="1.0"?><WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1"><name>${SSID}</name>` +
    `<SSIDConfig><SSID><name>${SSID}</name></SSID></SSIDConfig><connectionType>ESS</connectionType><connectionMode>auto</connectionMode>` +
    `<MSM><security><authEncryption><authentication>WPA2PSK</authentication><encryption>AES</encryption><useOneX>false</useOneX></authEncryption>` +
    `<sharedKey><keyType>passPhrase</keyType><protected>false</protected><keyMaterial>${PASS}</keyMaterial></sharedKey></security></MSM></WLANProfile>`;
  const tmp = path.join(os.tmpdir(), "rp-midi-studio-wifi.xml");
  try { fs.writeFileSync(tmp, xml); } catch { return; }
  execFile("netsh", ["wlan", "add", "profile", `filename=${tmp}`], () => {
    execFile("netsh", ["wlan", "connect", `name=${SSID}`], () => { try { fs.unlinkSync(tmp); } catch {} });
  });
}

function showStart() {
  clearTimeout(retry);
  win.loadFile(path.join(__dirname, "inicio.html"));
}

// Puerto de la web: el de la dirección guardada (192.168.4.1:8080), o 80.
const port = () => { const m = /:(\d+)$/.exec(cfg.host); return m ? +m[1] : 80; };
const usbHost = () => USB_HOST + (port() === 80 ? "" : ":" + port());
let via = "";      // "usb" o "wifi": por dónde se abrió la RP

// ¿Es una RP MIDI Studio la que responde en esta dirección? (tiempo corto para no hacer esperar)
// Pregunta /api/ping (instantáneo desde la 0.26.3); una RP más vieja contesta 404 y se usa /api/status.
async function probe(host, ms = 1200) {
  const get = async (p, wait) => {
    const ctl = new AbortController();
    const t = setTimeout(() => ctl.abort(), wait);
    try { return await net.fetch(`http://${host}${p}`, { signal: ctl.signal, cache: "no-store" }); }
    finally { clearTimeout(t); }
  };
  try {
    const r = await get("/api/ping", ms);
    if (r.status === 404) {
      const s = await get("/api/status", ms + 1500);
      if (!s.ok) return false;
      const j = await s.json();
      return j && typeof j === "object" && "audio_ok" in j && "mode" in j;
    }
    if (!r.ok) return false;
    const j = await r.json();
    return !!(j && j.rp_midi_studio);
  } catch { return false; }
}

// Busca la RP en las redes a las que está conectada la PC (la RP conectada a tu Wi-Fi de casa).
async function scanLan() {
  const p = port() === 80 ? "" : ":" + port();
  const own = new Set(), bases = new Set();
  for (const list of Object.values(os.networkInterfaces())) {
    for (const a of list || []) {
      if (a.family !== "IPv4" || a.internal) continue;
      if (!/^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(a.address)) continue;
      own.add(a.address);
      bases.add(a.address.split(".").slice(0, 3).join("."));
    }
  }
  const hosts = [];
  for (const b of bases) for (let i = 1; i < 255; i++) if (!own.has(`${b}.${i}`)) hosts.push(`${b}.${i}${p}`);
  let found = null, k = 0;
  const worker = async () => {
    while (!found && k < hosts.length) {
      const h = hosts[k++];
      if (await probe(h, 900)) found = found || h;
    }
  };
  await Promise.all(Array.from({ length: 48 }, worker));
  return found;
}

function setTitle() {
  if (!win) return;
  win.setTitle("RP MIDI Studio" + (via === "usb" ? " · USB" : via === "wifi" ? " · Wi-Fi" : ""));
}

let opening = false;
async function openRP() {
  clearTimeout(retry);
  if (opening) return;
  opening = true;
  try { await findAndOpen(); } finally { opening = false; }
}

// Orden: cable USB → la última dirección donde estuvo → red propia RP-MIDI-STUDIO → buscar en tu red → conectar el Wi-Fi a RP-MIDI-STUDIO.
async function findAndOpen() {
  const show = (host, how) => { via = how; setTitle(); return win && win.loadURL(`http://${host}`).catch(() => {}); };
  const ap = DEFAULTS.host + (port() === 80 ? "" : ":" + port());
  // Cable, última dirección y red propia, todas a la vez (antes una por una)
  const [u, last, own] = await Promise.all([probe(usbHost()), probe(cfg.host, 2500), ap !== cfg.host ? probe(ap) : false]);
  if (u) return show(usbHost(), "usb");
  if (last) return show(cfg.host, "wifi");
  if (own) return show(ap, "wifi");
  if (win) win.setTitle("RP MIDI Studio · buscando la RP en tu red…");
  const lan = await scanLan();
  if (lan) { cfg.host = lan; save(cfg); return show(lan, "wifi"); }
  // No está en ninguna red: se conecta el Wi-Fi de la PC a la red de la RP
  via = "wifi"; setTitle();
  if (cfg.conn !== "bt") wifiConnect();
  setTimeout(() => win && win.loadURL(`http://${ap}`).catch(() => {}), cfg.conn !== "bt" ? 2500 : 0);
}

// Si se conecta el cable USB mientras se usa el Wi-Fi, se pasa al cable. Si se quita el cable, vuelve al Wi-Fi.
setInterval(async () => {
  if (!win || !win.webContents.getURL().startsWith("http")) return;
  if (via === "wifi" && await probe(usbHost(), 800)) { openRP(); return; }
  if (via === "usb" && !(await probe(usbHost(), 1500))) openRP();
}, 6000);

function errorPage() {
  const html = `<body style="background:#00007a;color:#f2f3ff;font-family:Segoe UI,sans-serif;padding:32px">` +
    `<h2 style="color:#3ddcff">No se encuentra la RP</h2><p>Conecta el cable USB (con «Conexión USB con la app» encendida en la RP) ` +
    `o conéctate a la red <b>${SSID}</b> (clave <b>${PASS}</b>) y espera: ` +
    `se busca sola otra vez cada pocos segundos. Si la RP está conectada a tu Wi-Fi de casa, la PC debe estar en la misma red.</p>` +
    `<p>Última dirección: ${cfg.host}</p></body>`;
  win.loadURL("data:text/html;charset=utf-8," + encodeURIComponent(html));
}

function buildMenu() {
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    { label: "RP MIDI Studio", submenu: [
      { label: "Pantalla de inicio", click: () => showStart() },
      { label: "Recargar la RP", accelerator: "F5", click: () => openRP() },
      { type: "separator" },
      { label: "Vertical", click: () => setOrient("v") },
      { label: "Horizontal", click: () => setOrient("h") },
      { label: "Pantalla completa", accelerator: "F11", click: () => win && win.setFullScreen(!win.isFullScreen()) },
      { label: "Mostrar la pantalla de inicio al abrir", type: "checkbox", checked: !cfg.skip, click: (i) => { cfg.skip = !i.checked; save(cfg); } },
      { type: "separator" },
      { label: "Buscar actualización", click: () => checkUpdate(false) },
      { label: `Versión ${app.getVersion()}`, enabled: false },
      { type: "separator" },
      { label: "Salir", role: "quit" },
    ] },
  ]));
}

app.whenReady().then(() => {
  cfg = load();
  session.defaultSession.setPermissionRequestHandler((wc, perm, cb) => cb(perm === "midi"));
  session.defaultSession.setPermissionCheckHandler((wc, perm) => perm === "midi");
  win = new BrowserWindow({
    ...SIZES[cfg.orient], backgroundColor: "#00007a", title: "RP MIDI Studio", autoHideMenuBar: true,
    webPreferences: { preload: path.join(__dirname, "preload.js"), contextIsolation: true, sandbox: true },
  });
  buildMenu();
  win.webContents.on("did-fail-load", (e, code, desc, url, isMain) => {
    if (!isMain || !url.startsWith("http")) return;
    errorPage();
    retry = setTimeout(() => openRP(), 6000);
  });
  win.on("page-title-updated", (e) => { e.preventDefault(); setTitle(); });
  if (cfg.skip) openRP(); else showStart();
  // Actualizaciones: una vez al día, sin avisar si no hay nada nuevo
  if (Date.now() - (cfg.updCheck || 0) > 12 * 3600e3) setTimeout(() => checkUpdate(true), 3000);
});

// ---------------------------------------------------------------- actualizaciones desde GitHub Releases
const newer = (a, b) => {
  const x = a.split(".").map(Number), y = b.split(".").map(Number);
  for (let i = 0; i < 3; i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) - (y[i] || 0);
  return 0;
};

async function latestRelease() {
  const r = await net.fetch(`https://api.github.com/repos/${REPO}/releases?per_page=60`,
    { headers: { Accept: "application/vnd.github+json", "User-Agent": "RP-MIDI-Studio-Windows" } });
  if (!r.ok) throw new Error("GitHub respondió " + r.status);
  let best = null;
  for (const rel of await r.json()) {
    if (!/^exe-v\d+\.\d+\.\d+$/.test(rel.tag_name) || rel.draft || rel.prerelease) continue;
    const v = rel.tag_name.slice(5);
    const asset = (rel.assets || []).find((a) => /Setup.*\.exe$/i.test(a.name));
    if (asset && (!best || newer(v, best.version) > 0)) best = { version: v, url: asset.browser_download_url, name: asset.name, notes: rel.body || "" };
  }
  return best;
}

async function checkUpdate(silent) {
  let rel;
  try { rel = await latestRelease(); } catch (e) {
    if (!silent) dialog.showMessageBox(win, { type: "warning", message: "No se pudo revisar si hay versión nueva.", detail: "¿Hay internet? " + e.message });
    return;
  }
  cfg.updCheck = Date.now(); save(cfg);
  if (!rel || newer(rel.version, app.getVersion()) <= 0) {
    if (!silent) dialog.showMessageBox(win, { message: `Ya tienes la última versión (${app.getVersion()}).` });
    return;
  }
  if (silent && cfg.updSkip === rel.version) return;
  const { response } = await dialog.showMessageBox(win, {
    type: "info", title: "Actualización", message: `Hay una versión nueva: ${rel.version} (tienes la ${app.getVersion()}).`,
    detail: rel.notes.slice(0, 1200), buttons: ["Descargar e instalar", "Ahora no", "Saltar esta versión"], defaultId: 0, cancelId: 1,
  });
  if (response === 2) { cfg.updSkip = rel.version; save(cfg); return; }
  if (response !== 0) return;
  try {
    const file = path.join(app.getPath("temp"), rel.name);
    const r = await net.fetch(rel.url);
    if (!r.ok) throw new Error("descarga " + r.status);
    const total = +r.headers.get("content-length") || 0;
    const out = fs.createWriteStream(file);
    const reader = r.body.getReader();
    let got = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      got += value.length;
      out.write(Buffer.from(value));
      if (win && total) { win.setProgressBar(got / total); win.setTitle(`RP MIDI Studio · descargando ${Math.round(got * 100 / total)} %`); }
    }
    await new Promise((ok) => out.end(ok));
    if (win) { win.setProgressBar(-1); setTitle(); }
    // El instalador reemplaza la app, conserva los ajustes y la vuelve a abrir al terminar
    spawn(file, [], { detached: true, stdio: "ignore" }).unref();
    app.quit();
  } catch (e) {
    if (win) { win.setProgressBar(-1); setTitle(); }
    dialog.showMessageBox(win, { type: "error", message: "No se pudo descargar la actualización.", detail: e.message,
      buttons: ["Cerrar", "Abrir la página de descargas"] }).then(({ response }) => {
      if (response === 1) shell.openExternal(`https://github.com/${REPO}/releases`);
    });
  }
}

ipcMain.handle("get", () => ({ ...cfg, version: app.getVersion() }));
ipcMain.handle("orient", (e, o) => setOrient(o));
ipcMain.handle("start", (e, o) => {
  cfg = { ...cfg, conn: ["wifi", "bt", "both"].includes(o.conn) ? o.conn : "wifi", skip: !!o.skip,
          host: String(o.host || DEFAULTS.host).replace(/^http:\/\//, "").replace(/\/+$/, "") };
  setOrient(o.orient);
  buildMenu();
  openRP();
});
app.on("window-all-closed", () => app.quit());
