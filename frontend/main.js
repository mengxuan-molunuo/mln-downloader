const { app, BrowserWindow, ipcMain, Tray, Menu, shell, dialog, session } = require('electron');
const path = require('path');
const net = require('net');
const crypto = require('crypto');
const { spawn } = require('child_process');
const fs = require('fs');

// ---------------------------------------------------------------------------
// 基础路径 / 日志
// ---------------------------------------------------------------------------
const USER_DIR = app.getPath('userData');
const LOG_DIR = path.join(USER_DIR, 'logs');
const COOKIE_DIR = path.join(USER_DIR, 'cookies');
for (const d of [LOG_DIR, COOKIE_DIR]) {
  try { fs.mkdirSync(d, { recursive: true }); } catch (_) {}
}
const BACKEND_LOG = path.join(LOG_DIR, 'backend.log');
const API_TOKEN = crypto.randomBytes(16).toString('hex');

function log(...args) {
  const line = `[${new Date().toISOString()}] ${args.join(' ')}`;
  console.log(line);
  try { fs.appendFileSync(path.join(LOG_DIR, 'app.log'), line + '\n'); } catch (_) {}
}

// ---------------------------------------------------------------------------
// Python 后端进程管理
// ---------------------------------------------------------------------------
let pythonProc = null;
let backendPort = 8765;

function backendDir() {
  const dev = path.join(__dirname, '..', 'backend');
  if (fs.existsSync(dev)) return dev;
  return path.join(process.resourcesPath, 'backend');
}

function resolvePythonCommand(backendRoot) {
  // 优先随包的 3.13 环境（yt-dlp 只有新版才能解析抖音/小红书等），
  // 其次旧 3.8 环境，最后退回系统 Python。
  const candidates = process.platform === 'win32'
    ? [path.join(backendRoot, 'venv313', 'Scripts', 'python.exe'),
       path.join(backendRoot, 'venv', 'Scripts', 'python.exe')]
    : [path.join(backendRoot, 'venv313', 'bin', 'python'),
       path.join(backendRoot, 'venv', 'bin', 'python')];
  for (const p of candidates) {
    if (fs.existsSync(p)) return { cmd: p, args: [] };
  }
  return process.platform === 'win32' ? { cmd: 'py', args: ['-3.8'] } : { cmd: 'python3', args: [] };
}

function findFreePort(start = 8765, tries = 20) {
  return new Promise((resolve) => {
    const attempt = (p, left) => {
      const srv = net.createServer();
      srv.once('error', () => {
        if (left > 0) attempt(p + 1, left - 1);
        else resolve(8765);
      });
      srv.once('listening', () => srv.close(() => resolve(p)));
      srv.listen(p, '127.0.0.1');
    };
    attempt(start, tries);
  });
}

async function startBackend() {
  const root = backendDir();
  const backendEntry = path.join(root, 'server.py');
  const { cmd, args: baseArgs } = resolvePythonCommand(root);
  backendPort = await findFreePort();

  try {
    const fd = fs.openSync(BACKEND_LOG, 'a');
    pythonProc = spawn(cmd, [...baseArgs, backendEntry, '--port', String(backendPort)], {
      cwd: root,
      stdio: ['ignore', 'pipe', 'pipe'],
      env: {
        ...process.env,
        MLN_BACKEND_PORT: String(backendPort),
        MLN_TOKEN: API_TOKEN,
        MLN_LOG_PATH: BACKEND_LOG,
        PYTHONIOENCODING: 'utf-8',
        PYTHONUTF8: '1'
      }
    });
    pythonProc.stdout.on('data', (d) => { try { fs.writeSync(fd, d.toString()); } catch (_) {} });
    pythonProc.stderr.on('data', (d) => { try { fs.writeSync(fd, d.toString()); } catch (_) {} });
    pythonProc.on('exit', (code) => log(`backend exited: ${code}`));
    pythonProc.on('error', (err) => log(`backend spawn error: ${err.message}`));
    log(`backend started: ${cmd} port=${backendPort}`);
  } catch (err) {
    log(`backend start failed: ${err.message}`);
  }
}

function stopBackend() {
  if (!pythonProc) return;
  try {
    // Windows 下结束整棵进程树，避免留下孤儿 python
    if (process.platform === 'win32') {
      spawn('taskkill', ['/pid', String(pythonProc.pid), '/t', '/f'], { stdio: 'ignore' });
    } else {
      pythonProc.kill();
    }
  } catch (_) {}
  pythonProc = null;
}

// ---------------------------------------------------------------------------
// 窗口与托盘
// ---------------------------------------------------------------------------
let mainWindow = null;
let tray = null;
let isQuiting = false;

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1280,
    height: 820,
    minWidth: 1024,
    minHeight: 640,
    backgroundColor: '#15161a',
    title: 'MLN Downloader',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      webviewTag: true,
      autoplayPolicy: 'no-user-gesture-required',
      webSecurity: false,
      allowRunningInsecureContent: true
    }
  });

  mainWindow.loadFile(path.join(__dirname, 'src', 'index.html'));

  // 内嵌 webview 的新窗口请求：改为当前 webview 内跳转，避免视频页弹窗丢解析
  mainWindow.webContents.on('did-attach-webview', (_e, webContents) => {
    webContents.setWindowOpenHandler(({ url }) => {
      if (url && /^https?:/.test(url)) webContents.loadURL(url);
      return { action: 'deny' };
    });
    // 视频页里申请摄像头/麦克风一律拒绝（本工具不需要）
    webContents.session.setPermissionRequestHandler((_wc, _perm, cb) => cb(false));
  });

  mainWindow.on('close', (e) => {
    if (!isQuiting) {
      e.preventDefault();
      mainWindow.hide();
      if (tray) {
        tray.setToolTip('MLN Downloader 仍在后台运行，右键菜单可退出');
      }
    }
  });
}

function buildTray() {
  tray = new Tray(path.join(__dirname, 'src', 'assets', 'tray.png'));
  tray.setToolTip('MLN Downloader');
  const menu = Menu.buildFromTemplate([
    { label: '显示主窗口', click: () => mainWindow && mainWindow.show() },
    { label: '打开日志目录', click: () => shell.openPath(LOG_DIR) },
    {
      label: '退出',
      click: () => { isQuiting = true; app.quit(); }
    }
  ]);
  tray.setContextMenu(menu);
  tray.on('click', () => mainWindow && mainWindow.show());
}

// ---------------------------------------------------------------------------
// IPC
// ---------------------------------------------------------------------------
ipcMain.handle('pick-directory', async () => {
  const result = await dialog.showOpenDialog(mainWindow, {
    properties: ['openDirectory', 'createDirectory']
  });
  return result.canceled ? null : result.filePaths[0];
});

ipcMain.handle('open-external', (_evt, url) => {
  if (typeof url === 'string') shell.openExternal(url);
});

ipcMain.handle('open-log-dir', () => shell.openPath(LOG_DIR));

ipcMain.handle('backend-port', () => backendPort);

ipcMain.handle('api-token', () => API_TOKEN);

const COOKIE_DOMAINS = {
  bilibili: '.bilibili.com',
  douyin: '.douyin.com',
  kuaishou: '.kuaishou.com',
  xiaohongshu: '.xiaohongshu.com',
  twitch: '.twitch.tv',
  reddit: '.reddit.com',
  tiktok: '.tiktok.com'
};

// 把内置浏览器里的登录态导出成 Netscape 格式 cookie 文件，供后端 yt-dlp 使用
ipcMain.handle('export-cookies', async (_evt, platform) => {
  const domain = COOKIE_DOMAINS[platform];
  if (!domain) return '';
  try {
    const ses = session.fromPartition('persist:mln');
    const cookies = await ses.cookies.get({ domain });
    if (!cookies.length) return '';
    const file = path.join(COOKIE_DIR, `${platform}.txt`);
    const lines = ['# Netscape HTTP Cookie File', ''];
    for (const c of cookies) {
      const d = c.domain || domain;
      const flag = d.startsWith('.') ? 'TRUE' : 'FALSE';
      const exp = Math.floor(c.expirationDate || 9999999999);
      const pathV = c.path || '/';
      const secure = c.secure ? 'TRUE' : 'FALSE';
      lines.push([d, flag, pathV, secure, exp, c.name, c.value].join('\t'));
    }
    fs.writeFileSync(file, lines.join('\n') + '\n', 'utf8');
    log(`cookies exported: ${platform} (${cookies.length})`);
    return file;
  } catch (err) {
    log(`export cookies failed: ${err.message}`);
    return '';
  }
});

// ---------------------------------------------------------------------------
// 生命周期
// ---------------------------------------------------------------------------
const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (mainWindow) {
      mainWindow.show();
      mainWindow.focus();
    }
  });

  app.whenReady().then(async () => {
    // 内置浏览器会话统一拒绝摄像头/麦克风等权限申请
    try {
      session.fromPartition('persist:mln')
        .setPermissionRequestHandler((_wc, _perm, cb) => cb(false));
    } catch (_) {}
    await startBackend();
    createWindow();
    buildTray();

    app.on('activate', () => {
      if (BrowserWindow.getAllWindows().length === 0) createWindow();
    });
  });
}

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});

app.on('before-quit', () => {
  isQuiting = true;
  stopBackend();
});
