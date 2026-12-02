const { app, BrowserWindow, ipcMain, Tray, Menu, shell, dialog, session } = require('electron');
const path = require('path');
const net = require('net');
const crypto = require('crypto');
const { spawn, spawnSync } = require('child_process');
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

// 按优先级列出所有可能的 Python 运行时。
// 关键原则：只用相对 backendRoot 的路径或系统命令，绝不写死任何绝对路径；
// 随包的便携运行时（runtime/）排在最前，它自带依赖，拷到任何机器都能跑。
function pythonCandidates(backendRoot) {
  const win = process.platform === 'win32';
  const list = [];

  // 1. 用户可强制指定
  if (process.env.MLN_PYTHON) {
    list.push({ cmd: process.env.MLN_PYTHON, args: [] });
  }

  if (win) {
    // 2. 随包便携运行时（构建脚本生成，自包含，无 pyvenv.cfg 依赖）
    list.push({ cmd: path.join(backendRoot, 'runtime', 'python.exe'), args: [] });
    // 3. 历史 venv（若存在且真的能跑才会被选中）
    list.push({ cmd: path.join(backendRoot, 'venv313', 'Scripts', 'python.exe'), args: [] });
    list.push({ cmd: path.join(backendRoot, 'venv', 'Scripts', 'python.exe'), args: [] });
    // 4. 系统安装（py 启动器 / PATH）
    for (const v of ['-3.13', '-3.12', '-3.11', '-3.10', '-3.9', '-3.8']) {
      list.push({ cmd: 'py', args: [v] });
    }
    list.push({ cmd: 'python', args: [] });
  } else {
    list.push({ cmd: path.join(backendRoot, 'runtime', 'bin', 'python3'), args: [] });
    list.push({ cmd: path.join(backendRoot, 'venv313', 'bin', 'python'), args: [] });
    list.push({ cmd: path.join(backendRoot, 'venv', 'bin', 'python'), args: [] });
    list.push({ cmd: 'python3', args: [] });
    list.push({ cmd: 'python', args: [] });
  }

  return list;
}

// 真正启动一次解释器来确认「可用」，这样坏掉的 venv（例如 pyvenv.cfg 指向
// 已不存在的 D:\PY）会被自动跳过，而不是被当成可用后静默退出。
function probePython(cmd, args) {
  try {
    const res = spawnSync(cmd, [...args, '-c', 'import sys;print(sys.version_info[0], sys.executable)'], {
      timeout: 8000,
      windowsHide: true,
      encoding: 'utf8'
    });
    if (res.error || res.status !== 0) return null;
    const out = String(res.stdout || '').trim();
    const m = out.match(/(\d+)\s+([^\r\n]+)/);
    if (!m) return null;
    return { major: Number(m[1]), exe: String(m[2]).trim() };
  } catch (_) {
    return null;
  }
}

function resolvePython(backendRoot) {
  const tried = [];
  for (const c of pythonCandidates(backendRoot)) {
    if (path.isAbsolute(c.cmd) && !fs.existsSync(c.cmd)) {
      tried.push(`${c.cmd}（文件不存在）`);
      continue;
    }
    const info = probePython(c.cmd, c.args);
    if (info && info.major >= 3) {
      log(`python selected: ${c.cmd} ${c.args.join(' ')} -> ${info.exe}`);
      return { cmd: c.cmd, args: c.args, exe: info.exe };
    }
    tried.push(`${c.cmd} ${c.args.join(' ')}（无法运行）`);
  }
  log('python resolve failed, tried:\n  ' + tried.join('\n  '));
  return null;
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

  const py = resolvePython(root);
  if (!py) {
    dialog.showErrorBox(
      'MLN Downloader · 运行环境缺失',
      '没有找到可用的 Python 运行时，解析与下载无法启动。\n\n' +
      '程序已依次尝试：\n' +
      '1) 随包运行时 backend\\runtime\n' +
      '2) backend\\venv313 / venv\n' +
      '3) 系统 Python（py / python）\n\n' +
      '解决办法：\n' +
      '· 安装版请重新安装，或使用官方「运行时修复包」；\n' +
      '· 也可以设置环境变量 MLN_PYTHON 指向本机 python.exe。\n\n' +
      `日志：${BACKEND_LOG}`
    );
    return;
  }

  backendPort = await findFreePort();

  try {
    const fd = fs.openSync(BACKEND_LOG, 'a');
    pythonProc = spawn(py.cmd, [...py.args, backendEntry, '--port', String(backendPort)], {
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
    log(`backend started: ${py.cmd} port=${backendPort}`);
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
