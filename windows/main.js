// RP MIDI Studio para Windows: pantalla de inicio (vertical u horizontal, Wi-Fi o Bluetooth) y la interfaz completa de la RP.
const { app, BrowserWindow, Menu, ipcMain, session } = require("electron");
const { execFile } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const SSID = "RP-MIDI-STUDIO";
const PASS = "midistudio";
const DEFAULTS = { orient: "h", conn: "wifi", skip: false, host: "192.168.4.1" };
const SIZES = { v: { width: 480, height: 900 }, h: { width: 1280, height: 780 } };

let win = null;
let retry = null;
const file = () => path.join(app.getPath("userData"), "ajustes.json");
function load() {
  try { return { ...DEFAULTS, ...JSON.parse(fs.readFileSync(file(), "utf8")) }; } catch { return { ...DEFAULTS }; }
}
function save(v) {
  try { fs.mkdirSync(path.dirname(file()), { recursive: true }); fs.writeFileSync(file(), JSON.stringify(v)); } catch {}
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

function openRP() {
  clearTimeout(retry);
  if (cfg.conn !== "bt") wifiConnect();
  const url = `http://${cfg.host}`;
  const go = () => win && win.loadURL(url).catch(() => {});
  setTimeout(go, cfg.conn !== "bt" ? 2500 : 0);
}

function errorPage() {
  const html = `<body style="background:#00007a;color:#f2f3ff;font-family:Segoe UI,sans-serif;padding:32px">` +
    `<h2 style="color:#3ddcff">No se encuentra la RP</h2><p>Conéctate a la red <b>${SSID}</b> (clave <b>${PASS}</b>) y espera: ` +
    `se reintenta solo cada 4 segundos.</p><p>Dirección: ${cfg.host}</p></body>`;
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
    retry = setTimeout(() => win && win.loadURL(`http://${cfg.host}`).catch(() => {}), 4000);
  });
  if (cfg.skip) openRP(); else showStart();
});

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
