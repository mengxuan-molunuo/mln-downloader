// MLN Downloader · Win7 版前端逻辑（pywebview JS API）
const PLATFORMS = [
  { id: 'bilibili', name: 'bilibili', color: '#FB7299' },
  { id: 'douyin', name: '抖音', color: '#25F4EE' },
  { id: 'kuaishou', name: '快手', color: '#FF6600' },
  { id: 'xiaohongshu', name: '小红书', color: '#FF2442' },
  { id: 'twitch', name: 'Twitch', color: '#9146FF' },
  { id: 'reddit', name: 'Reddit', color: '#FF4500' },
  { id: 'tiktok', name: 'TikTok', color: '#25F4EE' }
];

const state = { activePlatform: null, items: [], selected: new Set(), profile: { name: '', avatar: '' }, diag: null };
const $ = (id) => document.getElementById(id);

// ---------- 平台列表 ----------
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
  state.profile = { name: '', avatar: '' };
  document.querySelectorAll('.platform-item').forEach((el) => {
    el.classList.toggle('active', el.dataset.id === p.id);
  });
  const sel = $('cookiePlatform');
  if (sel) { delete sel.dataset.touched; sel.value = p.id; }
  renderAccount();
  refreshLogin();
}

function renderAccount() {
  const avatarBox = $('accountAvatar');
  const nameEl = $('accountName');
  const subEl = $('accountSub');
  const btn = $('btnAccount');
  const p = state.activePlatform;
  if (state.profile.name) {
    nameEl.textContent = state.profile.name;
    subEl.textContent = p ? `${p.name} · 已登录` : '已登录';
    avatarBox.innerHTML = state.profile.avatar
      ? `<img src="${state.profile.avatar}" alt="" />` : state.profile.name.slice(0, 1).toUpperCase();
    btn.textContent = '退出';
    btn.classList.add('logged');
    const logoutBtn = $('btnLogout');
    if (logoutBtn) logoutBtn.style.display = 'block';
  } else {
    nameEl.textContent = '未登录';
    subEl.textContent = p ? `点击 ${p.name} 需在网页内登录` : '选择平台查看状态';
    avatarBox.textContent = '?';
    btn.textContent = '登录';
    btn.classList.remove('logged');
    const logoutBtn = $('btnLogout');
    if (logoutBtn) logoutBtn.style.display = 'none';
  }
}

// ---------- 后端 API 封装 ----------
async function api(name, ...args) {
  if (!window.pywebview || !window.pywebview.api) return null;
  try {
    const fn = window.pywebview.api[name];
    return await fn(...args);
  } catch (e) { setStatus(`调用失败：${e.message}`); return null; }
}

async function refreshLogin() {
  const res = await api('login_status');
  if (res) {
    state.profile = res.ok ? { name: res.uname, avatar: '' } : { name: '', avatar: '' };
    renderAccount();
  }
  await loadDiagnostics();
}

async function loadDiagnostics() {
  const d = await api('diagnostics');
  if (!d) return;
  state.diag = d;
  const wv = d.webview2 ? 'WebView2 √' : 'WebView2 ×';
  const proxy = d.proxy ? '代理 √' : '直连';
  $('backendStatus').textContent =
    `后端：在线 · ffmpeg ${d.ffmpeg ? '√' : '×'} · yt-dlp ${d.ytdlp ? '√' : '×'} · ${wv} · ${proxy}`;
}

function showDiagnostics() {
  const d = state.diag;
  const body = $('previewBody');
  if (!d) { body.innerHTML = '<p class="muted">诊断信息尚未加载。</p>'; return; }
  const rows = [
    ['程序', 'MLN Downloader · Win7 版'],
    ['ffmpeg', d.ffmpeg ? '可用' : '未检测到（将保存无音轨流）'],
    ['yt-dlp', (d.ytdlp ? '可用' : '未安装（仅支持 B 站官方接口）') + (d.ytdlp_version ? ` · ${d.ytdlp_version}` : '')],
    ['平台 Cookie', Object.keys(d.cookies || {}).filter(k => d.cookies[k]).join('、') || '未配置（需登录的平台可能解析失败）'],
    ['二维码库', d.qrcode ? '可用' : '缺失'],
    ['WebView2 运行时', `${d.webview2 ? '可用' : '缺失'}（${d.webview2_desc}）`],
    ['.NET Framework', d.dotnet ? '满足' : '过低'] + (d.dotnet_rel ? `（Release ${d.dotnet_rel}）` : ''),
    ['系统代理', d.proxy ? JSON.stringify(d.proxy) : '无（直连）'],
    ['日志目录', d.app_data],
    ['日志文件', d.log_path],
  ];
  body.innerHTML = rows.map(([k, v]) =>
    `<div class="preview-item"><div class="label">${k}</div><div class="value">${v}</div></div>`).join('') +
    (d.tail_log ? `<div class="preview-item"><div class="label">最近日志</div><div class="value" style="white-space:pre-wrap;font-family:Consolas,monospace;font-size:12px">${escapeHtml(d.tail_log)}</div></div>` : '');
}

function escapeHtml(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

// ---------- 登录弹窗 ----------
let qrKey = null, qrPoll = null;

function openLogin() {
  $('loginModal').classList.add('show');
  const p = state.activePlatform;
  if (p && p.id !== 'bilibili') {
    // 非 B 站平台直接进「平台 Cookie」面板，避免只给 B 站扫码入口
    initCookiePlatformSelect();
    $('cookiePlatform').value = p.id;
    switchTab('platform');
  } else {
    switchTab('scan');
  }
}

function closeLogin() {
  $('loginModal').classList.remove('show');
  if (qrPoll) { clearInterval(qrPoll); qrPoll = null; }
}

function switchTab(mode) {
  document.querySelectorAll('.mtab').forEach(t => t.classList.toggle('active', t.dataset.mode === mode));
  $('scanPane').style.display = mode === 'scan' ? '' : 'none';
  $('cookiePane').style.display = mode === 'cookie' ? '' : 'none';
  $('platformPane').style.display = mode === 'platform' ? '' : 'none';
  if (mode === 'scan') refreshQr();
  if (mode === 'platform') refreshPlatformCookies();
}

// ---------- 平台 Cookie ----------
const COOKIE_PLATFORMS = [
  { id: 'douyin', name: '抖音' },
  { id: 'kuaishou', name: '快手' },
  { id: 'xiaohongshu', name: '小红书' },
  { id: 'tiktok', name: 'TikTok' },
  { id: 'twitch', name: 'Twitch' },
  { id: 'reddit', name: 'Reddit' },
  { id: 'twitter', name: 'Twitter / X' },
  { id: 'youtube', name: 'YouTube' },
  { id: 'bilibili', name: 'B 站（可代替扫码）' }
];

function initCookiePlatformSelect() {
  const sel = $('cookiePlatform');
  if (!sel || sel.dataset.init) return;
  sel.innerHTML = COOKIE_PLATFORMS.map(p => `<option value="${p.id}">${p.name}</option>`).join('');
  sel.dataset.init = '1';
  sel.addEventListener('change', refreshPlatformCookies);
}

async function refreshPlatformCookies() {
  initCookiePlatformSelect();
  const sel = $('cookiePlatform');
  if (!sel) return;
  // 若当前侧栏选中的是具体平台，默认定位到它
  if (state.activePlatform && !sel.dataset.touched) {
    const hit = COOKIE_PLATFORMS.find(p => p.id === state.activePlatform.id);
    if (hit) sel.value = hit.id;
  }
  const r = await api('platform_cookie_status');
  const box = $('platformCookieStatus');
  if (!r || !r.ok) { if (box) box.textContent = '状态读取失败'; return; }
  const current = sel.value;
  const has = r.status && r.status[current];
  const configured = Object.keys(r.status || {}).filter(k => r.status[k]);
  if (box) {
    box.textContent = (has ? `✓ ${current} 已保存 Cookie` : `✗ ${current} 尚未保存 Cookie`) +
      (configured.length ? `｜已配置：${configured.join('、')}` : '');
  }
}

async function savePlatformCookie() {
  initCookiePlatformSelect();
  const platform = $('cookiePlatform').value;
  const text = $('platformCookieText').value.trim();
  if (!text) { setStatus('请先粘贴 Cookie'); return; }
  const r = await api('save_platform_cookies', platform, text);
  if (r && r.ok) {
    setStatus(`已保存 ${platform} Cookie：${r.msg}`);
    $('platformCookieText').value = '';
  } else {
    setStatus(`保存失败：${(r && r.msg) || '未知错误'}`);
  }
  await refreshPlatformCookies();
}

async function clearPlatformCookie() {
  initCookiePlatformSelect();
  const platform = $('cookiePlatform').value;
  await api('clear_platform_cookies', platform);
  setStatus(`已清除 ${platform} Cookie`);
  await refreshPlatformCookies();
}

async function refreshQr() {
  $('qrStatus').textContent = '生成二维码中…';
  const r = await api('qrcode_login');
  if (!r) { $('qrStatus').textContent = '调用失败，稍后重试'; return; }
  if (!r.ok) { $('qrStatus').textContent = '生成失败：' + (r.err || '?'); return; }
  qrKey = r.key;
  $('qrImg').src = r.img;
  $('qrStatus').textContent = '等待扫码：请用手机 B 站 App 扫码';
  if (qrPoll) clearInterval(qrPoll);
  qrPoll = setInterval(pollQr, 3000);
}

async function pollQr() {
  if (!qrKey) return;
  const r = await api('qrcode_poll', qrKey);
  if (!r) return;
  // 后端返回元组 [status, msg]，兼容对象写法
  const status = Array.isArray(r) ? r[0] : r.status;
  const msg = Array.isArray(r) ? r[1] : r.msg;
  if (status === 'ok') {
    clearInterval(qrPoll); qrPoll = null;
    $('qrStatus').textContent = '登录成功';
    await refreshLogin();
    closeLogin();
  } else if (status === 'expired') {
    clearInterval(qrPoll); qrPoll = null;
    $('qrStatus').textContent = '二维码已过期，点击刷新';
  } else if (status === 'scan') {
    $('qrStatus').textContent = '已扫码，请在手机上确认';
  } else if (status === 'fail') {
    clearInterval(qrPoll); qrPoll = null;
    $('qrStatus').textContent = '轮询失败：' + (msg || '?');
  } else {
    $('qrStatus').textContent = msg || '等待扫码…';
  }
}

async function cookieLogin() {
  const c = $('cookieText').value.trim();
  if (!c) { setStatus('请粘贴 Cookie'); return; }
  const r = await api('login_by_cookies', c);
  if (r && r.ok) {
    setStatus('登录成功：' + r.uname);
    await refreshLogin();
    closeLogin();
  } else {
    setStatus('登录失败：' + ((r && r.err) || '未知错误'));
  }
}

async function doLogout() {
  await api('logout');
  state.profile = { name: '', avatar: '' };
  renderAccount();
  closeLogin();
  setStatus('已退出登录');
  refreshLogin();
}

// ---------- 解析 ----------
async function resolve() {
  const text = $('linkInput').value.trim();
  if (!text) { setStatus('请先粘贴视频链接'); return; }
  setStatus('解析中…');
  await api('resolve_texts', text);
}

function renderItems(items) {
  state.items = items || [];
  const list = $('itemList');
  list.innerHTML = '';
  if (!state.items.length) {
    list.innerHTML = '<p class="muted">未识别到可下载资源。</p>';
    return;
  }
  state.items.forEach((it) => {
    const row = document.createElement('div');
    row.className = 'item';
    row.dataset.id = it.id;
    row.innerHTML = `
      <input type="checkbox" ${it.checked ? 'checked' : ''} data-id="${it.id}" />
      ${it.thumb ? `<img class="thumb" src="${it.thumb}" alt="" />` : ''}
      <div class="meta">
        <div class="title"><span class="badge ${it.badge_cls}">${it.badge}</span> ${it.title}</div>
        <div class="info">${it.info || ''}</div>
      </div>`;
    row.querySelector('input').addEventListener('change', (e) => {
      const id = Number(e.target.dataset.id);
      e.target.checked ? state.selected.add(id) : state.selected.delete(id);
    });
    list.appendChild(row);
  });
}

// ---------- 下载 ----------
async function download() {
  const ids = [...state.selected];
  if (!ids.length) {
    // 未单独勾选时默认下载全部
    state.items.forEach((it) => state.selected.add(it.id));
  }
  const options = {
    quality: $('quality').value,
    thumb: $('optThumb').checked,
    subs: $('optSubs').checked,
    audio: $('optAudio').checked
  };
  setStatus('下载中…');
  await api('download', { ids: [...state.selected], options });
}

// ---------- 进度 / 日志回推 ----------
window.onPy = function (fn, payload) {
  if (fn === 'log') {
    setStatus(payload.text);
  } else if (fn === 'resolveDone') {
    renderItems(payload.items);
    setStatus(`解析完成，共 ${payload.count} 项`);
    renderPreview(payload.items && payload.items[0]);
  } else if (fn === 'progress') {
    $('progressBox').style.display = 'block';
    $('progressFill').style.width = `${payload.pct}%`;
    $('progressText').textContent = payload.status || '';
  } else if (fn === 'downloadDone') {
    setStatus(`下载结束，共 ${payload.total} 项`);
  }
};

function renderPreview(it) {
  const body = $('previewBody');
  if (!it || !it.meta) {
    body.innerHTML = '<p class="muted">当前页面未识别到可下载资源。</p>';
    return;
  }
  const m = it.meta;
  body.innerHTML = `
    <div class="preview-item"><div class="label">作者</div><div class="value">${m.owner || m.uploader || '—'}</div></div>
    <div class="preview-item"><div class="label">视频标题</div><div class="value">${m.title || '—'}</div></div>
    <div class="preview-item"><div class="label">简介</div><div class="value">${m.desc || '—'}</div></div>
    <div class="preview-item"><div class="label">封面</div><div class="value">${m.pic || m.thumbnail || '—'}</div></div>
    <div class="preview-item"><div class="label">链接</div><div class="value">${m.raw_url || '—'}</div></div>
    <div class="preview-item"><div class="label">Cookie</div><div class="value">${m.cookie_used ? '已自动带上该平台 Cookie' : '未使用 Cookie（需登录的平台可能失败）'}</div></div>`;
}

function setStatus(text) { $('statusText').textContent = text; }

// ---------- 事件绑定 ----------
$('btnResolve').addEventListener('click', resolve);
$('btnDownload').addEventListener('click', download);
$('btnSettings').addEventListener('click', () => setStatus('设置：语言、后台运行、版本线（待实现）'));
$('btnAbout').addEventListener('click', showDiagnostics);
$('btnLog').addEventListener('click', async () => {
  const r = await api('open_log_dir');
  if (r && r.ok) setStatus('已打开日志目录：' + r.dir);
  else setStatus('打开日志目录失败，可手动查看：' + (state.diag ? state.diag.log_path : ''));
});

// ---------- 登录事件 ----------
$('btnAccount').addEventListener('click', openLogin);
$('btnCloseLogin').addEventListener('click', closeLogin);
$('btnRefreshQr').addEventListener('click', refreshQr);
$('btnCookieLogin').addEventListener('click', cookieLogin);
$('btnLogout').addEventListener('click', doLogout);
$('btnSavePlatformCookie').addEventListener('click', savePlatformCookie);
$('btnClearPlatformCookie').addEventListener('click', clearPlatformCookie);
document.querySelectorAll('.mtab').forEach(t =>
  t.addEventListener('click', () => switchTab(t.dataset.mode))
);
if ($('cookiePlatform')) {
  $('cookiePlatform').addEventListener('change', () => { $('cookiePlatform').dataset.touched = '1'; });
}

// ---------- 初始化 ----------
renderPlatforms();
renderAccount();
initCookiePlatformSelect();
refreshLogin();
setInterval(refreshLogin, 10000);
