// 平台配置：国内版 + 国外版，品牌色用于左侧标识
const PLATFORMS = [
  { id: 'bilibili', name: 'bilibili', color: '#FB7299', url: 'https://www.bilibili.com', region: 'cn' },
  { id: 'douyin',   name: '抖音',     color: '#25F4EE', url: 'https://www.douyin.com', region: 'cn' },
  { id: 'kuaishou', name: '快手',     color: '#FF6600', url: 'https://www.kuaishou.com', region: 'cn' },
  { id: 'xiaohongshu', name: '小红书', color: '#FF2442', url: 'https://www.xiaohongshu.com', region: 'cn' },
  { id: 'twitch',   name: 'Twitch',   color: '#9146FF', url: 'https://www.twitch.tv', region: 'global' },
  { id: 'reel',     name: 'Reel',     color: '#E1306C', url: 'https://www.instagram.com', region: 'global' },
  { id: 'tiktok',   name: 'TikTok',    color: '#000000', url: 'https://www.tiktok.com', region: 'global' }
];

const state = {
  activePlatform: null,
  saveDir: null,
  parsed: null
};

const $ = (id) => document.getElementById(id);
const webview = $('webview');

// ---------- 渲染左侧平台列表 ----------
function renderPlatforms() {
  const list = $('platformList');
  list.innerHTML = '';
  PLATFORMS.forEach((p) => {
    const btn = document.createElement('button');
    btn.className = 'platform-item';
    btn.dataset.id = p.id;
    btn.innerHTML = `<span class="platform-dot" style="background:${p.color}"></span><span>${p.name}</span>`;
    btn.addEventListener('click', () => selectPlatform(p));
    list.appendChild(btn);
  });
}

function selectPlatform(p) {
  state.activePlatform = p;
  document.querySelectorAll('.platform-item').forEach((el) => {
    el.classList.toggle('active', el.dataset.id === p.id);
  });
  $('accountName').textContent = p.name;
  $('accountSub').textContent = p.region === 'cn' ? '国内平台' : '国外平台';
  $('browserEmpty').style.display = 'none';
  webview.src = p.url;
  setStatus(`已打开 ${p.name}`);
}

// ---------- 后端健康检查 ----------
async function checkBackend() {
  try {
    const port = window.mln.backendPort();
    const res = await fetch(`http://127.0.0.1:${port}/health`);
    const data = await res.json();
    $('backendStatus').textContent = `后端：在线（v${data.version}）`;
  } catch (_) {
    $('backendStatus').textContent = '后端：未连接';
  }
}

// ---------- 解析当前页面 ----------
async function parseCurrentPage() {
  if (!state.activePlatform) { setStatus('请先选择平台'); return; }
  setStatus('解析中…');
  const port = window.mln.backendPort();
  const url = webview.getURL ? webview.getURL() : webview.src;

  try {
    const res = await fetch(`http://127.0.0.1:${port}/parse`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ platform: state.activePlatform.id, url })
    });
    const data = await res.json();
    state.parsed = data;
    renderPreview(data);
    setStatus(data.ok ? '解析完成' : '未识别到可下载资源');
  } catch (err) {
    setStatus(`解析失败：${err.message}`);
  }
}

function renderPreview(data) {
  const body = $('previewBody');
  if (!data.ok || !data.resources) {
    body.innerHTML = '<p class="muted">当前页面未识别到可下载资源。</p>';
    return;
  }
  const r = data.resources;
  body.innerHTML = `
    <div class="preview-item"><div class="label">作者</div><div class="value">${r.author || '—'}</div></div>
    <div class="preview-item"><div class="label">视频标题</div><div class="value">${r.title || '—'}</div></div>
    <div class="preview-item"><div class="label">简介</div><div class="value">${r.description || '—'}</div></div>
    <div class="preview-item"><div class="label">封面</div><div class="value">${r.cover || '—'}</div></div>
    <div class="preview-item"><div class="label">视频文件</div><div class="value">${r.video || '—'}</div></div>
    <div class="preview-item"><div class="label">分类</div><div class="value">${r.category || '—'}</div></div>
  `;
}

// ---------- 下载 ----------
async function download() {
  if (!state.parsed || !state.parsed.ok) { setStatus('暂无解析结果，先解析页面'); return; }

  if (!state.saveDir) {
    const dir = await window.mln.pickDirectory();
    if (!dir) { setStatus('已取消选择目录'); return; }
    state.saveDir = dir;
    $('savePath').textContent = dir;
  }

  setStatus('下载中…');
  const port = window.mln.backendPort();
  try {
    const res = await fetch(`http://127.0.0.1:${port}/download`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ resources: state.parsed.resources, saveDir: state.saveDir })
    });
    const data = await res.json();
    setStatus(data.ok ? `下载完成：${data.saved || ''}` : `下载失败：${data.message || ''}`);
  } catch (err) {
    setStatus(`下载失败：${err.message}`);
  }
}

// ---------- 工具 ----------
function setStatus(text) { $('statusText').textContent = text; }

async function chooseSaveDir() {
  const dir = await window.mln.pickDirectory();
  if (dir) {
    state.saveDir = dir;
    $('savePath').textContent = dir;
    setStatus(`保存目录：${dir}`);
  }
}

// ---------- 事件绑定 ----------
$('btnSaveDir').addEventListener('click', chooseSaveDir);
$('btnDownload').addEventListener('click', download);
$('btnSettings').addEventListener('click', () => setStatus('设置：语言、后台运行、版本线（待实现）'));
$('btnAbout').addEventListener('click', () => setStatus('MLN Downloader · 开源工具，仅下载有权保存的公开内容'));

webview.addEventListener('did-navigate', () => {
  // 页面跳转后自动尝试解析
  setTimeout(parseCurrentPage, 800);
});

// ---------- 初始化 ----------
renderPlatforms();
checkBackend();
setInterval(checkBackend, 5000);
