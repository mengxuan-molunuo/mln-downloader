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

const state = { activePlatform: null, items: [], selected: new Set(), profile: { name: '', avatar: '' } };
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
  renderAccount();
  refreshLogin();
}

function renderAccount() {
  const avatarBox = $('accountAvatar');
  const nameEl = $('accountName');
  const subEl = $('accountSub');
  const p = state.activePlatform;
  if (state.profile.name) {
    nameEl.textContent = state.profile.name;
    subEl.textContent = p ? `${p.name} · 已登录` : '已登录';
    avatarBox.innerHTML = state.profile.avatar
      ? `<img src="${state.profile.avatar}" alt="" />` : state.profile.name.slice(0, 1).toUpperCase();
  } else {
    nameEl.textContent = '未登录';
    subEl.textContent = p ? `点击 ${p.name} 需在网页内登录` : '选择平台查看状态';
    avatarBox.textContent = '?';
  }
}

// ---------- 后端 API 封装 ----------
async function api(name, payload) {
  if (!window.pywebview || !window.pywebview.api) return null;
  try {
    const fn = window.pywebview.api[name];
    return payload === undefined ? await fn() : await fn(payload);
  } catch (e) { setStatus(`调用失败：${e.message}`); return null; }
}

async function refreshLogin() {
  const res = await api('login_status');
  if (res) {
    state.profile = res.ok ? { name: res.uname, avatar: '' } : { name: '', avatar: '' };
    $('backendStatus').textContent = `后端：在线 · ffmpeg ${res.ffmpeg ? '√' : '×'} · yt-dlp ${res.ytdlp ? '√' : '×'}`;
    renderAccount();
  }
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
    <div class="preview-item"><div class="label">链接</div><div class="value">${m.raw_url || '—'}</div></div>`;
}

function setStatus(text) { $('statusText').textContent = text; }

// ---------- 事件绑定 ----------
$('btnResolve').addEventListener('click', resolve);
$('btnDownload').addEventListener('click', download);
$('btnSettings').addEventListener('click', () => setStatus('设置：语言、后台运行、版本线（待实现）'));
$('btnAbout').addEventListener('click', () => setStatus('MLN Downloader · 开源工具，仅下载有权保存的公开内容'));

// ---------- 初始化 ----------
renderPlatforms();
renderAccount();
refreshLogin();
setInterval(refreshLogin, 10000);
