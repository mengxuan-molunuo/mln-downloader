const { app, BrowserWindow, ipcMain, Tray, Menu, shell, dialog } = require('electron');
const path = require('path');
const { spawn } = require('child_process');
const fs = require('fs');

// ---------------------------------------------------------------------------
// Python 后端进程管理
// ---------------------------------------------------------------------------
let pythonProc = null;
let backendPort = 8765;

function backendDir() {
  // 开发态：frontend/../backend；打包态：resources/backend
  const dev = path.join(__dirname, '..', 'backend');
  if (fs.existsSync(dev)) return dev;
  return path.join(process.resourcesPath, 'backend');
}

function resolvePythonCommand(backendRoot) {
  // 优先携带的虚拟环境解释器，其次系统 py -3.8 / python
  const venvPy = process.platform === 'win32'
    ? path.join(backendRoot, 'venv', 'Scripts', 'python.exe')
    : path.join(backendRoot, 'venv', 'bin', 'python');
  if (fs.existsSync(venvPy)) return venvPy;
  return process.platform === 'win32' ? 'py' : 'python3';
}

function startBackend() {
  const root = backendDir();
  const backendEntry = path.join(root, 'server.py');
  const cmd = resolvePythonCommand(root);
  const args = process.platform === 'win32' && cmd === 'py'
    ? ['-3.8', backendEntry, '--port', String(backendPort)]
    : [backendEntry, '--port', String(backendPort)];

  pythonProc = spawn(cmd, args, {
    cwd: root,
    stdio: 'pipe',
    env: { ...process.env, MLN_BACKEND_PORT: String(backendPort) }
  });

  pythonProc.stdout.on('data', (d) => console.log('[py]', d.toString().trim()));
  pythonProc.stderr.on('data', (d) => console.error('[py-err]', d.toString().trim()));
  pythonProc.on('exit', (code) => console.log(`[py] exited ${code}`));
}

function stopBackend() {
  if (pythonProc) {
    try { pythonProc.kill(); } catch (_) {}
    pythonProc = null;
  }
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

  // 拦截内嵌 webview 的新窗口请求：改为在当前 webview 内跳转，避免视频页弹窗导致解析丢失
  mainWindow.webContents.on('did-attach-webview', (_e, webContents) => {
    webContents.setWindowOpenHandler(({ url }) => {
      if (url && /^https?:/.test(url)) {
        webContents.loadURL(url);
      }
      return { action: 'deny' };
    });
  });

  // 关闭按钮默认转入后台运行，而不是退出
  mainWindow.on('close', (e) => {
    if (!isQuiting) {
      e.preventDefault();
      mainWindow.hide();
    }
  });
}

function buildTray() {
  tray = new Tray(path.join(__dirname, 'src', 'assets', 'tray.png'));
  const menu = Menu.buildFromTemplate([
    { label: '显示主窗口', click: () => mainWindow && mainWindow.show() },
    {
      label: '退出',
      click: () => {
        isQuiting = true;
        app.quit();
      }
    }
  ]);
  tray.setContextMenu(menu);
  tray.on('click', () => mainWindow && mainWindow.show());
}

// ---------------------------------------------------------------------------
// IPC：目录选择（供渲染进程调用）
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

// ---------------------------------------------------------------------------
// 生命周期
// ---------------------------------------------------------------------------
app.whenReady().then(() => {
  startBackend();
  createWindow();
  buildTray();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});

app.on('before-quit', () => {
  isQuiting = true;
  stopBackend();
});
