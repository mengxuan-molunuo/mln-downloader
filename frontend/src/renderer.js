// 平台配置：国内版 + 国外版，品牌色用于左侧标识
const PLATFORMS = [
  { id: 'bilibili', name: 'bilibili', color: '#FB7299', url: 'https://www.bilibili.com', region: 'cn' },
  { id: 'douyin',   name: '抖音',     color: '#25F4EE', url: 'https://www.douyin.com', region: 'cn' },
  { id: 'kuaishou', name: '快手',     color: '#FF6600', url: 'https://www.kuaishou.com', region: 'cn' },
  { id: 'xiaohongshu', name: '小红书', color: '#FF2442', url: 'https://www.xiaohongshu.com', region: 'cn' },
  { id: 'twitch',   name: 'Twitch',   color: '#9146FF', url: 'https://www.twitch.tv', region: 'global' },
  { id: 'reddit',   name: 'Reddit',   color: '#FF4500', url: 'https://www.reddit.com', region: 'global' },
  { id: 'tiktok',   name: 'TikTok',    color: '#25F4EE', url: 'https://www.tiktok.com', region: 'global' }
];

// 各平台登录后从页面读取昵称 / 头像的选择器（按平台适配，取不到则保持未登录态）
const PROFILE_SELECTORS = {
  bilibili:  { name: '.header-login-state, .user-name, [class*="username"]', avatar: '.h-avatar img, .bili-avatar img, img[class*="avatar"]' },
  douyin:    { name: '[class*="username"], [data-e2e="username"]', avatar: '[class*="avatar"] img, img[class*="avatar"]' },
  kuaishou:  { name: '.username, [class*="user-name"]', avatar: '[class*="avatar"] img' },
  xiaohongshu: { name: '.username, [class*="nickname"]', avatar: '[class*="avatar"] img' },
  twitch:    { name: '.channel-header__display-name, [data-a-target="username"]', avatar: '[class*="avatar"] img' },
  reddit:    { name: '[aria-label="User menu"] h2, .username, [data-testid="username"]', avatar: '[class*="avatar"] img, img[alt*="avatar"]' },
  tiktok:    { name: '[class*="username"], [data-e2e="user-name"]', avatar: '[class*="avatar"] img' }
};

const state = {
  activePlatform: null,
  saveDir: null,
  parsed: null,
  profile: { name: '', avatar: '' },
  backend: { ok: false, version: '', ytdlp: '', ffmpeg: false, proxy: '' }
};

const $ = (id) => document.getElementById(id);
const webview = $('webview');

const escapeHtml = (s) => String(s == null ? '' : s)
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  .replace(/"/g, '&quot;').replace(/'/g, '&#39;');

// ---------- 后端调用 ----------
async function api(path, body) {
  const port = await window.mln.backendPort();
  const token = await window.mln.apiToken();
  const res = await fetch(`http://127.0.0.1:${port}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-MLN-Token': token },
    body: JSON.stringify(body || {})
  });
  return res.json();
}

// ---------- 渲染左侧平台列表 ----------
function renderPlatforms() {
  const list = $('platformList');
  list.innerHTML = '';
  PLATFORMS.forEach((p) => {
    const btn = document.createElement('button');
    btn.className = 'platform-item';
    btn.dataset.id = p.id;
    const dot = document.createElement('span');
    dot.className = 'platform-dot';
    dot.style.background = p.color;
    const label = document.createElement('span');
    label.textContent = p.name;
    btn.appendChild(dot);
    btn.appendChild(label);
    btn.addEventListener('click', () => selectPlatform(p));
    list.appendChild(btn);
  });
}

// ---------- 账号区：读取登录态头像与昵称 ----------
function refreshAccountProfile() {
  if (!state.activePlatform) return;
  const sel = PROFILE_SELECTORS[state.activePlatform.id];
  if (!sel) return;
  const nameSel = sel.name.replace(/'/g, "\\'");
  const avatarSel = sel.avatar.replace(/'/g, "\\'");

  webview.executeJavaScript(`(() => {
    const pick = (sels) => {
      for (const s of sels.split(',')) {
        const el = document.querySelector(s.trim());
        if (el) {
          const t = (el.innerText || el.textContent || el.getAttribute('alt') || '').trim();
          if (t) return t;
        }
      }
      return '';
    };
    const avatar = (() => {
      for (const s of '${avatarSel}'.split(',')) {
        const el = document.querySelector(s.trim());
        if (el) return el.src || el.getAttribute('src') || '';
      }
      return '';
    })();
    return JSON.stringify({ name: pick('${nameSel}'), avatar });
  })();`).then((raw) => {
    let profile = { name: '', avatar: '' };
    try { profile = JSON.parse(raw); } catch (_) {}
    state.profile = profile;
    renderAccount();
  }).catch(() => renderAccount());
}

function renderAccount() {
  const avatarBox = $('accountAvatar');
  const nameEl = $('accountName');
  const subEl = $('accountSub');
  const p = state.activePlatform;

  if (state.profile.name) {
    nameEl.textContent = state.profile.name;
    subEl.textContent = p ? `${p.name} · 已登录` : '已登录';
    if (state.profile.avatar) {
      avatarBox.innerHTML = '';
      const img = document.createElement('img');
      img.src = state.profile.avatar;
      img.alt = '';
      avatarBox.appendChild(img);
    } else {
      avatarBox.textContent = state.profile.name.slice(0, 1).toUpperCase();
    }
  } else {
    nameEl.textContent = '未登录';
    subEl.textContent = p ? `点击进入 ${p.name} 登录` : '选择平台查看状态';
    avatarBox.innerHTML = '';
    avatarBox.textContent = '?';
  }
}

function selectPlatform(p) {
  state.activePlatform = p;
  state.profile = { name: '', avatar: '' };
  document.querySelectorAll('.platform-item').forEach((el) => {
    el.classList.toggle('active', el.dataset.id === p.id);
  });
  renderAccount();
  $('browserEmpty').style.display = 'none';
  webview.src = p.url;
  setStatus(`已打开 ${p.name}`);
}

// ---------- 后端健康检查 ----------
async function checkBackend() {
  try {
    const port = await window.mln.backendPort();
    const res = await fetch(`http://127.0.0.1:${port}/health`);
    const data = await res.json();
    state.backend = data;
    const bits = [`后端 v${data.version}`];
    bits.push(data.ytdlpReady ? `yt-dlp ${data.ytdlp || '√'}` : 'yt-dlp 缺失');
    bits.push(data.ffmpeg ? 'ffmpeg √' : 'ffmpeg 缺失');
    bits.push(data.proxy ? '代理 √' : '直连');
    $('backendStatus').textContent = bits.join(' · ');
  } catch (_) {
    $('backendStatus').textContent = '后端：未连接';
  }
}

// ---------- 在 webview 页面内抓取真实资源信息 ----------
function scrapePage() {
  const script = `(() => {
    const meta = (name) => {
      const el = document.querySelector(\`meta[property="\${name}"], meta[name="\${name}"]\`);
      return el ? (el.content || '').trim() : '';
    };
    const text = (sels) => {
      for (const s of sels) {
        const el = document.querySelector(s);
        if (el && (el.innerText || el.textContent || '').trim()) return el.innerText.trim();
      }
      return '';
    };

    let ld = {};
    document.querySelectorAll('script[type="application/ld+json"]').forEach((t) => {
      try { const j = JSON.parse(t.textContent); if (j && typeof j === 'object') ld = j; } catch (_) {}
    });

    const ogTitle = meta('og:title') || document.title || '';
    const ogDesc = meta('og:description') || meta('description') || '';
    const ogImage = meta('og:image') || meta('twitter:image') || '';

    let author = ld.author && (ld.author.name || ld.author) || '';
    if (!author) {
      author = text(['.up-name', '.username', '[class*="author-name"]', '[class*="up-name"]',
        'a[href*="space.bilibili.com"]', '[data-e2e="username"]', '.nickname',
        '.name-con', '#username']);
    }

    let video = '';
    const v = document.querySelector('video');
    if (v) {
      video = v.src || (v.querySelector('source') && v.querySelector('source').src) || '';
    }

    let cover = ogImage || (v && v.poster) || '';
    if (!cover) {
      const img = document.querySelector('meta[itemprop="image"], .cover-img, img[class*="cover"]');
      if (img) cover = img.src || img.content || '';
    }

    return JSON.stringify({
      title: ogTitle,
      author,
      description: ogDesc,
      cover,
      video,
      category: document.title || '',
      source_url: location.href
    });
  })();`;

  return webview.executeJavaScript(script).then((raw) => {
    try { return JSON.parse(raw); } catch (_) { return {}; }
  });
}

// ---------- 解析当前页面 ----------
async function parseCurrentPage() {
  if (!state.activePlatform) { setStatus('请先选择平台'); return; }
  const url = webview.getURL ? webview.getURL() : webview.src;
  if (!url || url === 'about:blank') return;

  setStatus('解析中…');
  try {
    const resources = await scrapePage();
    const cookiesFile = await window.mln.exportCookies(state.activePlatform.id);
    const data = await api('/parse', {
      platform: state.activePlatform.id, url, resources, cookiesFile
    });
    state.parsed = data;
    renderPreview(data);
    const r = (data.resources) || {};
    if (r.error) {
      setStatus(`未解析到视频：${r.error}`);
    } else if (resources.title || r.video) {
      setStatus('解析完成');
    } else {
      setStatus('未识别到可下载资源');
    }
  } catch (err) {
    setStatus(`解析失败：${err.message}`);
  }
}

function renderPreview(data) {
  const body = $('previewBody');
  if (!data || !data.ok || !data.resources) {
    body.innerHTML = '<p class="muted">当前页面未识别到可下载资源。</p>';
    return;
  }
  const r = data.resources;
  const rows = [
    ['作者', r.author],
    ['视频标题', r.title],
    ['简介', r.description],
    ['封面', r.cover],
    ['视频文件', r.video],
    ['分类', r.category],
    ['提示', r.error]
  ];
  body.innerHTML = rows.map(([label, value]) =>
    `<div class="preview-item"><div class="label">${escapeHtml(label)}</div><div class="value">${escapeHtml(value || '—')}</div></div>`
  ).join('');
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
  try {
    const cookiesFile = state.activePlatform
      ? await window.mln.exportCookies(state.activePlatform.id)
      : '';
    const data = await api('/download', {
      resources: state.parsed.resources,
      saveDir: state.saveDir,
      cookiesFile
    });
    if (!data.ok) {
      setStatus(`下载失败：${data.message || ''}`);
      return;
    }
    const saved = (data.saved || []).join('；');
    if (data.videoOk) {
      setStatus(`下载完成：${saved}`);
    } else {
      setStatus(`已保存 ${saved || '（无文件）'}｜${data.message || '未生成 MP4'}`);
    }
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
$('btnSettings').addEventListener('click', () => {
  const b = state.backend;
  setStatus(`环境：yt-dlp ${b.ytdlp || '缺失'}｜ffmpeg ${b.ffmpeg ? '√' : '缺失'}｜${b.proxy ? '代理 ' + b.proxy : '直连'}`);
});
$('btnAbout').addEventListener('click', () => {
  window.mln.openLogDir();
});

webview.addEventListener('did-navigate', () => {
  setTimeout(() => { refreshAccountProfile(); parseCurrentPage(); }, 1000);
  setTimeout(() => { refreshAccountProfile(); parseCurrentPage(); }, 3000);
});

webview.addEventListener('new-window', (e) => {
  e.preventDefault();
  if (e.url && /^https?:/.test(e.url)) webview.src = e.url;
});

webview.addEventListener('dom-ready', () => {
  // 只解锁自动播放；不再申请摄像头/麦克风
  webview.executeJavaScript(`
    document.querySelectorAll('video, audio').forEach((m) => {
      m.autoplay = true;
      m.muted = false;
      const p = m.play && m.play();
      if (p && p.catch) p.catch(() => {});
    });
  `).catch(() => {});
  setTimeout(refreshAccountProfile, 600);
});

// ---------- 初始化 ----------
renderPlatforms();
renderAccount();
checkBackend();
setInterval(checkBackend, 10000);
setInterval(refreshAccountProfile, 15000);
