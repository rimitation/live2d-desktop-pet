// Live2D-style desktop pet: transparent always-on-top window + local control server.
// Control API identical to the python viewer server (POST /state on 127.0.0.1:8765).
const { app, BrowserWindow, Tray, Menu, globalShortcut, screen, ipcMain, nativeImage } = require('electron');
const fs = require('fs');
const http = require('http');
const path = require('path');

let VIEWER_DIR = path.join(__dirname, '..');
if (!fs.existsSync(path.join(VIEWER_DIR, 'index.html'))) {
  VIEWER_DIR = path.join(__dirname, '..', 'viewer');
}
const VOICEVOX = 'http://127.0.0.1:50021';
const STATE = { mouthOpen: 0, tilt: 0, bounce: 0, caption: '', captionUntil: 0, speakId: 0, speaker: 4 };

let win = null, tray = null, clickThrough = false;
const LOG = path.join(__dirname, 'pet.log');
function log(...a) { try { fs.appendFileSync(LOG, new Date().toISOString() + ' ' + a.join(' ') + '\n'); } catch (e) {} }
process.on('uncaughtException', e => log('uncaught', e.stack || e.message));

async function speak(text, speaker, speed) {
  const q = new URLSearchParams({ text, speaker: String(speaker) });
  const qr = await fetch(`${VOICEVOX}/audio_query?${q}`, { method: 'POST' });
  if (!qr.ok) throw new Error('audio_query ' + qr.status);
  const query = await qr.json();
  query.speedScale = speed || 1.0;
  const sr = await fetch(`${VOICEVOX}/synthesis?speaker=${speaker}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(query),
  });
  if (!sr.ok) throw new Error('synthesis ' + sr.status);
  const wav = Buffer.from(await sr.arrayBuffer());
  fs.writeFileSync(path.join(VIEWER_DIR, 'voice.wav'), wav);
}

const MIME = { '.html': 'text/html', '.png': 'image/png', '.wav': 'audio/wav',
               '.json': 'application/json', '.js': 'text/javascript' };
const server = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://127.0.0.1');
  if (url.pathname === '/state' && req.method === 'GET') {
    res.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
    res.end(JSON.stringify(STATE));
    return;
  }
  if (url.pathname === '/state' && req.method === 'POST') {
    let body = '';
    req.on('data', c => body += c);
    req.on('end', async () => {
      let data = {};
      try { data = JSON.parse(body || '{}'); } catch (e) { res.writeHead(400); res.end(); return; }
      if ('mouthOpen' in data) STATE.mouthOpen = Math.max(0, Math.min(1, +data.mouthOpen));
      if ('tilt' in data) STATE.tilt = +data.tilt;
      if ('bounce' in data) STATE.bounce = data.bounce | 0;
      if ('caption' in data) {
        STATE.caption = String(data.caption);
        STATE.captionUntil = Date.now() + (+data.captionSec || 4) * 1000;
      }
      if ('speaker' in data) STATE.speaker = data.speaker | 0;
      if ('resizeBy' in data && win) {
        const [w] = win.getSize();
        setSize(Math.max(200, Math.min(640, w + (+data.resizeBy))));
      }
      if (data.toggleClickThrough) toggleClickThrough();
      if (data.toggleShow) toggleShow();
      if (data.reload && win) win.webContents.reload();
      if ('speak' in data) {
        try {
          await speak(String(data.speak), data.speaker ?? STATE.speaker, data.speed);
          STATE.caption = String(data.speak);
          STATE.captionUntil = Date.now() + 30000;
          STATE.speakId += 1;
          if (win && !win.isVisible()) win.show();
        } catch (e) {
          STATE.caption = `(音声合成エラー: ${e.message})`;
          STATE.captionUntil = Date.now() + 6000;
        }
      }
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify(STATE));
    });
    return;
  }
  // static files from viewer dir
  const rel = url.pathname === '/' ? 'index.html' : url.pathname.slice(1);
  const file = path.join(VIEWER_DIR, rel);
  if (!file.startsWith(VIEWER_DIR) || !fs.existsSync(file)) { res.writeHead(404); res.end(); return; }
  res.writeHead(200, { 'Content-Type': MIME[path.extname(file)] || 'application/octet-stream',
                       'Cache-Control': 'no-store' });
  fs.createReadStream(file).pipe(res);
});

function createWindow() {
  const { workArea } = screen.getPrimaryDisplay();
  const W = 260, H = 306;
  win = new BrowserWindow({
    width: W, height: H,
    x: workArea.x + workArea.width - W - 16,
    y: workArea.y + workArea.height - H - 8,
    transparent: true, frame: false, resizable: false,
    alwaysOnTop: true, skipTaskbar: true, hasShadow: false,
    webPreferences: { autoplayPolicy: 'no-user-gesture-required', nodeIntegration: false },
  });
  win.setAlwaysOnTop(true, 'screen-saver');
  win.show();
  log('bounds', JSON.stringify(win.getBounds()), 'visible', win.isVisible(),
      'displays', JSON.stringify(screen.getAllDisplays().map(d => d.bounds)));
  win.loadURL('http://127.0.0.1:8765/index.html?pet=1');
  win.on('closed', () => { win = null; });
}

function toggleShow() { if (!win) return; win.isVisible() ? win.hide() : win.show(); }
function toggleClickThrough() {
  clickThrough = !clickThrough;
  if (win) win.setIgnoreMouseEvents(clickThrough, { forward: true });
  buildTrayMenu();
}
function setSize(w) {
  if (!win) return;
  const h = Math.round(w * 400 / 340);
  const [x, y] = win.getPosition();
  const [, oldH] = win.getSize();
  win.setBounds({ x: x + (win.getSize()[0] - w), y: y + (oldH - h), width: w, height: h });
}
function buildTrayMenu() {
  if (!tray) return;
  tray.setContextMenu(Menu.buildFromTemplate([
    { label: '表示 / 非表示 (Ctrl+Alt+S)', click: toggleShow },
    { label: 'クリック透過 (Ctrl+Alt+T)', type: 'checkbox', checked: clickThrough, click: toggleClickThrough },
    { type: 'separator' },
    { label: 'サイズ: 小', click: () => setSize(260) },
    { label: 'サイズ: 中', click: () => setSize(340) },
    { label: 'サイズ: 大', click: () => setSize(460) },
    { type: 'separator' },
    { label: '終了', click: () => app.quit() },
  ]));
}

ipcMain.on('resize-by', (_e, delta) => {
  if (!win) return;
  const [w] = win.getSize();
  setSize(Math.max(200, Math.min(640, w + delta)));
});

app.whenReady().then(() => { log('ready');
  server.listen(8765, '127.0.0.1', () => { log('listening'); try { createWindow(); log('window created'); } catch (e) { log('createWindow error', e.stack); } });
  const iconPath = path.join(__dirname, 'tray.png');
  tray = new Tray(fs.existsSync(iconPath) ? iconPath : nativeImage.createEmpty());
  tray.setToolTip('Desktop Pet');
  tray.on('click', toggleShow);
  buildTrayMenu(); log('tray done');
  globalShortcut.register('Control+Alt+S', toggleShow);
  globalShortcut.register('Control+Alt+T', toggleClickThrough);
});
app.on('window-all-closed', () => app.quit());
app.on('will-quit', () => globalShortcut.unregisterAll());
