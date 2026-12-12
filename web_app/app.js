// 法定最低工資時薪（勞動部：115 年 196 元、116 年 205 元）
const MIN_WAGE = new Date().getFullYear() >= 2027 ? 205 : 196;
/* 創途 Startup Compass — 前端應用核心 (對應流程圖 A / B / C 商業級完整互動體驗) */

let appEngine = null;
let currentUser = null;
let chatImageBase64 = null;
let chatImageMime = null;
let chatImageName = '';

const INDUSTRY_PRESETS = {
  dessert: {
    brand: '微光半熟手作甜點',
    industry: '餐飲烘焙（手作甜點網售）',
    city: '新北市',
    channel: 'IG 社群接單＋冷藏宅配',
    stage: '籌備中（預計 1 個月內開賣）',
    budget: 50000,
    fixed: 8500,
    price: 480,
    varCost: 175,
    revenue: 65000,
    hours: 28,
  },
  drink: {
    brand: '山霧茶研行動吧',
    industry: '餐飲飲品（特色手搖攤車）',
    city: '臺北市',
    channel: '週末市集展攤＋外送平台',
    stage: '籌備中（預計 1 個月內開賣）',
    budget: 180000,
    fixed: 22000,
    price: 75,
    varCost: 24,
    revenue: 115000,
    hours: 42,
  },
  apparel: {
    brand: '日常選物 DailySelect',
    industry: '服飾選物電商（網拍零售）',
    city: '臺中市',
    channel: '蝦皮賣場＋IG 直播匯款',
    stage: '已小量試賣（尚未辦理登記）',
    budget: 120000,
    fixed: 14000,
    price: 890,
    varCost: 460,
    revenue: 135000,
    hours: 32,
  },
  studio: {
    brand: '澄境品牌視覺設計室',
    industry: '個人設計接案工作室（專業勞務）',
    city: '高雄市',
    channel: '作品集網站＋企業專案合約',
    stage: '籌備中（預計 1 個月內開賣）',
    budget: 60000,
    fixed: 6500,
    price: 18000,
    varCost: 1500,
    revenue: 72000,
    hours: 35,
  },
};

function esc(str) {
  if (str === null || str === undefined) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function formatRichText(text) {
  if (!text) return '';
  let safe = esc(text);
  // Bold **text**
  safe = safe.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  // 站內連結 [文字](/static/xxx.html)
  safe = safe.replace(/\[([^\]]+)\]\(\/static\/([\w-]+\.html)\)/g, '<a href="static/$2" target="_blank" rel="noopener">$1</a>');
  safe = safe.replace(/\n+---\n+/g, '<hr style="border:0;border-top:1px solid #ddd;margin:14px 0"/>');
  // Preserve paragraphs & line breaks cleanly
  return safe.replace(/\n/g, '<br/>');
}

function citationsBox(list) {
  if (!(list || []).length) return '';
  return `
    <div class="citation-head">參考來源</div>
    <div class="citation-grid">
      ${list.map(c => `
        <div class="citation-pill">
          <div>
            <div style="font-weight:700;color:var(--text-primary);">${esc(c.title)}</div>
            <div style="color:var(--text-muted);font-size:11.5px;">${esc(c.agency)} ・ ${esc(c.law_article)}</div>
            ${c.verify_text ? `<button type="button" class="kb-tag" data-v="${esc(c.verify)}" onclick="openKbModal()">${esc(c.verify_text)}</button>` : ''}
          </div>
          ${/^https:\/\//.test(c.official_url || '') ? `<a href="${esc(c.official_url)}" target="_blank" rel="noopener">${c.verify === 'ok' ? '看原始資料' : '去這裡查'} ↗</a>` : ''}
        </div>
      `).join('')}
    </div>
  `;
}

function showToast(message) {
  const stack = document.getElementById('toastStack');
  const el = document.createElement('div');
  el.className = 'toast';
  el.innerHTML = `
    <svg class="icon icon-sm" style="color:#34D399;" viewBox="0 0 24 24"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>
    <span>${esc(message)}</span>
  `;
  stack.appendChild(el);
  setTimeout(() => {
    el.style.opacity = '0';
    setTimeout(() => el.remove(), 220);
  }, 3400);
}

function showRootView(viewId) {
  document.querySelectorAll('.view-root').forEach(v => v.classList.remove('active'));
  document.getElementById(viewId).classList.add('active');
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

// 打注音、拼音時按 Enter 是在選字，不是要送出（Safari 只能靠 229 判斷）
function isImeEnter(e) { return e.isComposing || e.keyCode === 229; }

// 每次跟後端說話都報上目前是誰；登入過期就回登入頁，別的分頁換了帳號就重新整理
const rawFetch = window.fetch.bind(window);
window.fetch = async (url, init = {}) => {
  const isApi = String(url).startsWith('api/');
  if (isApi && currentUser) {
    const headers = new Headers(init.headers || {});
    headers.set('X-SC-User', encodeURIComponent(currentUser.email));
    init = { ...init, headers };
  }
  const res = await rawFetch(url, init);
  if (isApi && res.headers.get('X-SC-Switched')) location.reload();
  if (isApi && res.status === 401 && currentUser && !String(url).includes('/auth/')) {
    clearSession();
    showRootView('viewAuth');
    showToast('登入狀態過期了，請重新登入');
  }
  return res;
};

// 登出或換人時，把上一個人留在畫面上的東西清乾淨
function clearSession() {
  chatOwner = null;
  currentUser = null;
  obMessages = []; obProfile = {}; obConsiderations = []; obSlots = [];
  ['loginPassword', 'regPassword', 'rstPwdInput'].forEach(id => { document.getElementById(id).value = ''; });
  ['authAlertError', 'authAlertSuccess'].forEach(id => { document.getElementById(id).style.display = 'none'; });
}

// ==================== 系統初始化 ====================
async function bootApp() {
  updateLiveObPreview();
  try {
    const res = await fetch('api/v1/status');
    const data = await res.json();
    appEngine = data.engine;
    syncEngineDots(appEngine);
    if (data.current_user) {
      routeUserAfterAuth(data.current_user);
    } else {
      showRootView('viewAuth');
    }
  } catch (e) {
    showRootView('viewAuth');
  }
}

function syncEngineDots(eng) {
  if (!eng) return;
  ['authEngineDot', 'obEngineDot', 'sbEngineDot'].forEach(id => {
    const dot = document.getElementById(id);
    if (dot) {
      eng.ready ? dot.classList.add('ready') : dot.classList.remove('ready');
    }
  });
  const lbl = document.getElementById('sbEngineLabel');
  if (lbl) lbl.textContent = eng.display_name;
}

// ==================== VIEW 1: 登入／註冊／密碼重設 ====================
function showEmailAuth(tab) {
  document.getElementById('emailAuth').style.display = 'block';
  document.getElementById('btnShowEmail').style.display = 'none';
  switchAuthTab(tab || 'login');
}

function switchAuthTab(tab) {
  document.getElementById('authAlertError').style.display = 'none';
  document.getElementById('authAlertSuccess').style.display = 'none';
  const isLogin = tab === 'login';
  document.getElementById('formLogin').style.display = isLogin ? 'block' : 'none';
  document.getElementById('formRegister').style.display = isLogin ? 'none' : 'block';
  const first = document.getElementById(isLogin ? 'loginEmail' : 'regEmail');
  if (first) setTimeout(() => first.focus(), 0);
}

function toggleDemoCorner(force) {
  const menu = document.getElementById('demoCornerMenu');
  menu.hidden = typeof force === 'boolean' ? !force : !menu.hidden;
}

async function handleLoginSubmit(e) {
  e.preventDefault();
  document.getElementById('authAlertError').style.display = 'none';
  document.getElementById('authAlertSuccess').style.display = 'none';
  const email = document.getElementById('loginEmail').value.trim();
  const password = document.getElementById('loginPassword').value;

  const btn = document.getElementById('btnLoginSubmit');
  btn.disabled = true;
  try {
    const res = await fetch('api/v1/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });
    const data = await res.json();
    if (!res.ok) {
      document.getElementById('authAlertErrorText').textContent = data.detail || '登入驗證失敗';
      document.getElementById('authAlertError').style.display = 'block';
      return;
    }
    showToast(`歡迎回來，${data.user.name}`);
    routeUserAfterAuth(data.user);
  } finally {
    btn.disabled = false;
  }
}

async function handleRegisterSubmit(e) {
  e.preventDefault();
  document.getElementById('authAlertError').style.display = 'none';
  const email = document.getElementById('regEmail').value.trim();
  const password = document.getElementById('regPassword').value;
  const btn = document.getElementById('btnRegisterSubmit');
  btn.disabled = true;
  try {
    const res = await fetch('api/v1/auth/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password, name: '' }),
    });
    const data = await res.json();
    if (!res.ok) {
      document.getElementById('authAlertErrorText').textContent = data.detail || '註冊失敗';
      document.getElementById('authAlertError').style.display = 'block';
      return;
    }
    // 註冊完直接登入，進引導問卷，不用再按一次登入
    const loginRes = await fetch('api/v1/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });
    const loginData = await loginRes.json();
    if (!loginRes.ok) {
      showEmailAuth('login');
      document.getElementById('loginEmail').value = email;
      return;
    }
    showToast('帳號建立完成！先花 1 分鐘認識你');
    routeUserAfterAuth(loginData.user);
  } finally {
    btn.disabled = false;
  }
}

async function handleGoogleAuth(asNewUser) {
  const res = await fetch('api/v1/auth/google', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ as_new_user: asNewUser }),
  });
  const data = await res.json();
  showToast('已用 Google 示範帳號登入');
  routeUserAfterAuth(data.user);
}

async function enterNewbieDemo() {
  toggleDemoCorner(false);
  const res = await fetch('api/v1/auth/demo-newbie', { method: 'POST' });
  const data = await res.json();
  // 重設體驗帳號時，一併清掉這個帳號存在瀏覽器裡的貸款問卷和競爭雷達路名（safari 分支新增）
  try { ['fundCheck_', 'crRoad_'].forEach(k => localStorage.removeItem(k + ((data.user && data.user.email) || ''))); } catch (e) { /* 存取不到就算了 */ }
  compLast = null; fundOpen.clear();
  showToast('已切換至初次創業者體驗帳號（進入創業健檢）');
  routeUserAfterAuth(data.user);
}

async function enterReturningDemo() {
  toggleDemoCorner(false);
  const res = await fetch('api/v1/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email: 'owner@demo.tw', password: '123456' }),
  });
  const data = await res.json();
  showToast('已載入「微光半熟手作甜點」管理工作區');
  routeUserAfterAuth(data.user);
}

function openResetModal() {
  document.getElementById('rstEmailInput').value = document.getElementById('loginEmail').value;
  document.getElementById('modalReset').classList.add('open');
}

async function submitPasswordReset() {
  const email = document.getElementById('rstEmailInput').value.trim();
  const new_password = document.getElementById('rstPwdInput').value;
  const res = await fetch('api/v1/auth/reset-password', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, new_password }),
  });
  const data = await res.json();
  if (!res.ok) {
    showToast(data.detail || '重設密碼失敗');
    return;
  }
  closeModal('modalReset');
  showEmailAuth('login');
  document.getElementById('authAlertError').style.display = 'none';
  document.getElementById('loginEmail').value = email;
  document.getElementById('loginPassword').value = new_password;
  const okEl = document.getElementById('authAlertSuccess');
  okEl.textContent = data.message;
  okEl.style.display = 'block';
  showToast('密碼已重設成功');
}

function routeUserAfterAuth(user) {
  clearSession();
  currentUser = user;
  if (user.is_first_time) {
    startWelcome();
  } else {
    enterWorkspace('dashboard');
  }
}

async function handleLogout() {
  await fetch('api/v1/auth/logout', { method: 'POST' });
  clearSession();
  showRootView('viewAuth');
  showToast('已安全登出系統');
}

// ==================== VIEW 2: 首次創業健檢精靈 ====================
// ==================== VIEW 2: 對話式創業健檢（圖 A） ====================
const OB_OPEN_DAYS = 25;
let obMessages = [];
let obProfile = {};
let obConsiderations = [];
let obSlots = [];
let obBusy = false;

const OB_SLOT_LABELS = [
  ['idea', '想賣什麼'],
  ['store_type', '店面或攤車'],
  ['city', '營業縣市'],
  ['startup_budget', '啟動預算'],
  ['unit_price', '客單價'],
  ['unit_variable_cost', '每份食材＋包材成本'],
  ['monthly_fixed_cost', '每月固定支出'],
  ['weekly_work_hours', '每週投入工時'],
  ['daily_units', '每天預計賣幾份'],
];

function obGreeting(isReopen) {
  if (isReopen) {
    return '歡迎回來！你之前聊過的資料我都整理在右邊了。想調整哪裡，直接跟我說就好，例如「預算改成 20 萬」。';
  }
  return '嗨！我是你的**創業總顧問**。\n\n先別急著算數字，**說說你的點子吧**：想賣什麼？打算開店面，還是用攤車擺夜市、市集？\n\n我會幫你看看這個點子怎麼樣、還有哪些事要先想到，邊聊邊幫你整理創業地圖。';
}

const OB_FIRST_QUESTION = {
  idea: '先說說你的點子吧：想賣什麼？',
  store_type: '你打算**開店面**，還是**用攤車**（夜市、市集、路邊）？',
  city: '預計在**哪個縣市**營業？',
  startup_budget: '手上準備的**啟動預算**大概多少？',
  unit_price: '一份賣多少錢？**每份的食材＋包材成本**大概多少？（例如：賣 80 元、成本 30 元）',
  unit_variable_cost: '**每份的食材＋包材成本**大概多少？',
  monthly_fixed_cost: '**每個月固定要付的錢**大概多少？包含租金或攤位費、水電瓦斯。',
  weekly_work_hours: '你**每週**大概會投入幾小時？',
  daily_units: '你覺得**一天大概能賣幾份**？',
};

function resetObChat(isReopen) {
  let greeting = obGreeting(isReopen);
  const fromWelcome = isReopen && currentUser && currentUser.roadmap && currentUser.roadmap.is_draft;
  if (fromWelcome) {
    const missing = OB_SLOT_LABELS.map(([k]) => k).find(k => obProfile[k] === undefined || obProfile[k] === null || obProfile[k] === '');
    greeting = '剛剛問卷的回答我都整理在右邊了，還差幾個數字就能算出你自己的損益。' + (missing ? `\n\n我們從這題開始：${OB_FIRST_QUESTION[missing]}` : '');
  }
  obMessages = [{ role: 'assistant', content: greeting }];
  obConsiderations = [];  // 總顧問會依這次的店型重新提醒
  if (!isReopen) obProfile = {};
  obSlots = OB_SLOT_LABELS.map(([key, label]) => ({
    key, label, value: obProfile[key], done: obProfile[key] !== undefined && obProfile[key] !== null && obProfile[key] !== '',
  }));
  document.getElementById('obStarters').style.display = isReopen ? 'none' : 'flex';
  document.getElementById('obDraftPanel').style.display = 'flex';
  document.getElementById('obReportPanel').style.display = 'none';
  renderObChat();
  renderObDraft(obSlots.every(s => s.done));
  updateLiveObPreview();
}

function fmtSlotValue(key, v) {
  if (v === undefined || v === null || v === '') return '';
  if (['unit_price', 'unit_variable_cost'].includes(key) && (obProfile.products || []).length > 1) {
    return `平均 NT$${(Math.round(Number(v) * 10) / 10).toLocaleString()}`;
  }
  const n = Number(v);
  if (['startup_budget', 'monthly_fixed_cost'].includes(key)) {
    return n >= 10000 ? `NT$${(n / 10000).toLocaleString(undefined, { maximumFractionDigits: 1 })} 萬` : `NT$${n.toLocaleString()}`;
  }
  if (['unit_price', 'unit_variable_cost'].includes(key)) return `NT$${n.toLocaleString()}`;
  if (key === 'weekly_work_hours') return `${n} 小時／週`;
  if (key === 'daily_units') return `${n} 份／天`;
  return String(v);
}

function renderObChat(pending) {
  const stream = document.getElementById('obChatStream');
  const rows = obMessages.map(m => m.role === 'user'
    ? `<div class="msg-row user"><div class="msg-bubble">${esc(m.content)}</div></div>`
    : `<div class="msg-row assistant"><span class="avatar avatar-mascot"><img src="static/assets/mascot/mascot-idle.webp" alt="總顧問" /></span><div class="msg-bubble">${formatRichText(m.content)}${citationsBox(m.sources)}</div></div>`
  );
  if (pending) {
    rows.push(`<div class="msg-row assistant"><span class="avatar avatar-mascot"><img src="static/assets/mascot/mascot-idle.webp" alt="總顧問" /></span><div class="msg-bubble" style="color:var(--text-muted);">總顧問思考中…</div></div>`);
  }
  stream.innerHTML = rows.join('');
  setTimeout(() => { stream.scrollTop = stream.scrollHeight; }, 30);
}

const OB_SLOT_ICONS = {
  idea: '<path d="M4 11h16a8 8 0 0 1-16 0Z"/><path d="M8 7c0-1.5 1-2 1-3M12 7c0-1.5 1-2 1-3M16 7c0-1.5 1-2 1-3"/>',
  store_type: '<path d="M3 9l1.5-5h15L21 9"/><path d="M3 9h18v2a3 3 0 0 1-6 0 3 3 0 0 1-6 0 3 3 0 0 1-6 0Z"/><path d="M5 13v7h14v-7"/>',
  city: '<path d="M12 21s-7-6.2-7-11.5A7 7 0 0 1 19 9.5C19 14.8 12 21 12 21Z"/><circle cx="12" cy="9.5" r="2.5"/>',
  startup_budget: '<rect x="3" y="6" width="18" height="13" rx="2"/><path d="M16 12.5h2M3 10h18"/>',
  unit_price: '<path d="M20.6 13.4 13.4 20.6a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8Z"/><circle cx="7.5" cy="7.5" r="1.5"/>',
  unit_variable_cost: '<path d="M21 8 12 3 3 8v8l9 5 9-5Z"/><path d="m3 8 9 5 9-5M12 13v8"/>',
  monthly_fixed_cost: '<rect x="3" y="4" width="18" height="17" rx="2"/><path d="M3 9h18M8 2v4M16 2v4"/>',
  weekly_work_hours: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  daily_units: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
};

function renderObDraft(ready) {
  const doneCount = obSlots.filter(s => s.done).length;
  document.getElementById('obProgressBadge').textContent = `${doneCount} / ${obSlots.length}`;
  const arc = document.getElementById('obRingArc');
  if (arc) arc.style.strokeDashoffset = String(169.6 * (1 - doneCount / Math.max(obSlots.length, 1)));
  document.getElementById('obSlotList').innerHTML = obSlots.map(s => `
    <div class="ob-tile ${s.done ? 'done' : ''}" title="${esc(s.label)}">
      <svg class="icon ob-tile-icon" viewBox="0 0 24 24">${OB_SLOT_ICONS[s.key] || ''}</svg>
      <div class="ob-tile-text">
        <span class="ob-tile-label">${esc(s.label)}</span>
        <span class="ob-tile-value">${s.done ? esc(fmtSlotValue(s.key, s.value)) : '未解鎖'}</span>
      </div>
    </div>
  `).join('');
  renderObProducts();
  document.getElementById('obConsiderList').innerHTML = obConsiderations.length
    ? obConsiderations.map(c => `<div class="ob-consider">${esc(c)}</div>`).join('')
    : `<div class="ob-consider-empty">聊開之後，總顧問會把要留意的事列在這裡。</div>`;
  const btnEl = document.getElementById('btnObFinalize');
  if (btnEl) btnEl.classList.toggle('is-ready', !!ready);

  const btn = document.getElementById('btnObFinalize');
  const txt = document.getElementById('btnObFinalizeText');
  const userTurns = obMessages.filter(m => m.role === 'user').length;
  const canFinalize = ready || (userTurns >= 4 && obProfile.idea && obProfile.store_type);
  btn.disabled = !canFinalize;
  txt.textContent = ready
    ? '產出我的創業地圖'
    : (canFinalize ? '先用目前資料產出創業地圖（缺的數字會先暫估）' : '再聊幾句，就能產出創業地圖');
}

// ---------- 多商品：商品表與 Excel 上傳 ----------
// 平均的算法跟後端 agent_service/products.py 一樣：賣越多的占越重，沒填份數的先當作平均
function productStats(items) {
  const known = items.filter(i => i.units !== null).map(i => i.units);
  const avg = known.length ? known.reduce((a, b) => a + b, 0) / known.length : 1;
  let w = items.map(i => (i.units !== null ? i.units : avg));
  let estimated = known.length < items.length;
  if (w.reduce((a, b) => a + b, 0) <= 0) { w = items.map(() => 1); estimated = true; }
  const tot = w.reduce((a, b) => a + b, 0);
  const r = (n, d) => Math.round(n * 10 ** d) / 10 ** d;
  return {
    price: r(items.reduce((s, i, k) => s + i.price * w[k], 0) / tot, 2),
    cost: r(items.reduce((s, i, k) => s + i.cost * w[k], 0) / tot, 2),
    units: known.length ? r(tot, 1) : null,
    weights: w, estimated,
  };
}

const prodMargin = (price, cost) => (price > 0 && cost !== null ? Math.round((price - cost) / price * 100) : null);

function renderObProducts() {
  const el = document.getElementById('obProducts');
  if (!el) return;
  const items = obProfile.products || [];
  el.hidden = items.length < 2;
  if (el.hidden) { el.innerHTML = ''; return; }
  el.innerHTML = `<div class="obp-head"><b>商品表 ${items.length} 樣${obProfile.products_estimated ? ' <span class="badge badge-amber">平均為暫估</span>' : ''}</b><button type="button" class="btn btn-ghost btn-sm" onclick="openProductTable(false)">編輯商品</button></div>
    <div class="obp-list">${items.map(i => {
      const m = prodMargin(i.price, i.cost);
      return `<div class="obp-row"><span>${esc(i.name)}</span><em>${i.price} − ${i.cost} 元</em><em>${i.units !== null && i.units !== undefined ? `${i.units} 份` : '份數未填'}</em><strong class="${m <= 0 ? 'bad' : ''}">${m <= 0 ? '賠錢' : `${m}%`}</strong></div>`;
    }).join('')}</div>`;
}

function prodMessage(text, kind) {
  const el = document.getElementById('prodMsg');
  el.hidden = !text;
  el.className = `prod-msg ${kind || ''}`;
  el.textContent = text || '';
}

function openProductTable(pickFile) {
  if (obBusy) { showToast('等總顧問回完這句再打開商品表'); return; }
  const body = document.getElementById('prodRows');
  body.innerHTML = '';
  prodMessage('');
  const items = obProfile.products || [];
  if (items.length) items.forEach(addProductRow);
  else if (obProfile.unit_price) {
    addProductRow({ name: obProfile.idea || '', price: obProfile.unit_price, cost: obProfile.unit_variable_cost, units: obProfile.daily_units });
  }
  while (body.children.length < 3) addProductRow();
  document.getElementById('modalProducts').classList.add('open');
  if (pickFile) document.getElementById('prodFile').click();
  else body.querySelector('input').focus();
}

function addProductRow(item) {
  const it = item || {};
  const tr = document.createElement('tr');
  [['name', '商品名稱'], ['price', '售價'], ['cost', '每份成本'], ['units', '一天賣幾份']].forEach(([k, label]) => {
    const td = document.createElement('td');
    const inp = document.createElement('input');
    inp.dataset.k = k;
    inp.setAttribute('aria-label', label);
    if (k === 'name') { inp.type = 'text'; inp.maxLength = 30; inp.placeholder = '例如：珍奶'; }
    else { inp.type = 'number'; inp.min = '0'; inp.step = 'any'; inp.inputMode = 'decimal'; }
    const v = it[k];
    inp.value = v === undefined || v === null ? '' : v;
    inp.oninput = () => { inp.classList.remove('bad'); refreshProductMargin(tr); };
    td.appendChild(inp);
    tr.appendChild(td);
  });
  const m = document.createElement('td'); m.className = 'prod-m num';
  const d = document.createElement('td');
  const b = document.createElement('button');
  b.type = 'button'; b.className = 'prod-del'; b.textContent = '✕'; b.setAttribute('aria-label', '刪除這樣商品');
  b.onclick = () => tr.remove();
  d.appendChild(b);
  tr.append(m, d);
  document.getElementById('prodRows').appendChild(tr);
  refreshProductMargin(tr);
  return tr;
}

function readProductRow(tr) {
  const o = {};
  tr.querySelectorAll('input').forEach(i => {
    const v = i.value.trim();
    o[i.dataset.k] = i.dataset.k === 'name' ? v : (v === '' || !Number.isFinite(Number(v)) ? null : Number(v));
  });
  return o;
}

function refreshProductMargin(tr) {
  const o = readProductRow(tr);
  const m = o.price === null ? null : prodMargin(o.price, o.cost);
  const td = tr.querySelector('.prod-m');
  td.textContent = m === null ? '—' : (m <= 0 ? '賠錢' : `${m}%`);
  td.classList.toggle('bad', m !== null && m <= 0);
}

async function uploadProductFile(input) {
  const file = input.files[0];
  input.value = '';
  if (!file) return;
  if (file.size > 2 * 1024 * 1024) { prodMessage('檔案太大了，請控制在 2 MB 以內。', 'bad'); return; }
  prodMessage('讀取中…');
  const btn = document.getElementById('btnProdSave');
  btn.disabled = true;
  try {
    const fd = new FormData();
    fd.append('file', file);
    const res = await fetch('api/v1/products/parse', { method: 'POST', body: fd });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    if (!data.ok) { prodMessage(data.message, 'bad'); return; }
    const body = document.getElementById('prodRows');
    body.innerHTML = '';
    data.rows.forEach(r => {
      const tr = addProductRow(r);
      if (r.problem) markProductRow(tr);
    });
    const cols = Object.entries(data.columns).filter(([, v]) => v).map(([k, v]) => (k === v ? k : `${k}＝「${v}」`)).join('、');
    const bad = data.rows.filter(r => r.problem);
    prodMessage(`讀到 ${data.rows.length} 樣商品，對應的欄位：${cols}。`
      + (bad.length ? `有 ${bad.length} 列要你看一下（Excel 第 ${bad.slice(0, 5).map(r => r.row).join('、')} 列：${[...new Set(bad.map(r => r.problem))].slice(0, 3).join('；')}），紅框補好再確認。` : '看過沒問題就按確認。')
      + (data.truncated ? `一次最多 ${data.max} 樣，後面的沒有讀進來。` : ''), bad.length ? 'warn' : 'ok');
  } catch (err) {
    prodMessage('上傳失敗，請再試一次。', 'bad');
  } finally {
    btn.disabled = false;
  }
}

// 標出還沒填好的格子，回傳這一列有沒有問題
function markProductRow(tr) {
  const o = readProductRow(tr);
  const wrong = { name: !o.name, price: !(o.price > 0), cost: o.cost === null || o.cost < 0, units: o.units !== null && o.units < 0 };
  let bad = false;
  tr.querySelectorAll('input').forEach(i => {
    const w = wrong[i.dataset.k] || (i.validity && i.validity.badInput);
    i.classList.toggle('bad', !!w);
    bad = bad || w;
  });
  return bad;
}

function saveProductTable() {
  if (obBusy) return;
  const rows = [...document.querySelectorAll('#prodRows tr')].filter(tr => [...tr.querySelectorAll('input')].some(i => i.value.trim() || (i.validity && i.validity.badInput)));
  const bad = rows.filter(markProductRow);
  if (bad.length) {
    prodMessage(`還有 ${bad.length} 樣沒填完整，紅框補上品名、售價和成本，或按 ✕ 刪掉那一列。`, 'bad');
    bad[0].querySelector('input.bad').focus();
    return;
  }
  const items = rows.map(readProductRow);
  if (!items.length) { prodMessage('至少填一樣商品。', 'bad'); return; }
  if (items.length > 50) { prodMessage('一次最多 50 樣商品。', 'bad'); return; }

  const st = productStats(items);
  const hadUnits = (obProfile.products || []).some(i => i.units !== null);
  obProfile.unit_price = st.price;
  obProfile.unit_variable_cost = st.cost;
  if (st.units !== null) obProfile.daily_units = st.units;
  else if (hadUnits) delete obProfile.daily_units;
  if (items.length > 1) { obProfile.products = items; obProfile.products_estimated = st.estimated; }
  else { delete obProfile.products; delete obProfile.products_estimated; }
  if (!obProfile.idea) obProfile.idea = items.map(i => i.name).join('、').slice(0, 40);
  if (obProfile.daily_units) obProfile.expected_monthly_revenue = Math.round(obProfile.daily_units * st.price * OB_OPEN_DAYS);
  else delete obProfile.expected_monthly_revenue;
  if (st.price > st.cost) obConsiderations = obConsiderations.filter(c => c !== '售價低於成本，先調整定價');

  const filled = k => obProfile[k] !== undefined && obProfile[k] !== null && obProfile[k] !== '';
  obSlots = OB_SLOT_LABELS.map(([key, label]) => ({ key, label, value: obProfile[key], done: filled(key) }));

  const f1 = n => (Math.round(n * 10) / 10).toLocaleString();
  let msg;
  if (items.length > 1) {
    msg = `記下 **${items.length} 樣商品**了。平均一份賣 **${f1(st.price)} 元**、成本 **${f1(st.cost)} 元**。`;
    const losing = items.filter(i => i.price <= i.cost).map(i => i.name);
    if (losing.length) msg += `\n\n注意！**${losing.slice(0, 3).join('、')}** 的成本高於或等於售價，賣越多虧越多，先調整定價。`;
    else if (!st.estimated) {
      const best = items.reduce((a, i, k) => { const v = (i.price - i.cost) * st.weights[k]; return v > a.v ? { v, i } : a; }, { v: -Infinity, i: items[0] });
      msg += `\n\n目前賺最多的是 **${best.i.name}**。`;
    }
    if (st.estimated) msg += '\n\n有些商品還沒填一天賣幾份，我先當作賣得差不多，平均數字是**暫估**的。';
  } else {
    msg = `記下了：**${items[0].name}** 一份賣 **${f1(st.price)} 元**、成本 **${f1(st.cost)} 元**。`;
  }
  const missing = OB_SLOT_LABELS.map(([k]) => k).find(k => !filled(k));
  const next = missing === 'daily_units' && items.length > 1 ? '這些商品加起來，**一天總共大概能賣幾份**？' : OB_FIRST_QUESTION[missing];
  msg += missing ? `\n\n${next}` : '\n\n資料夠了！按右邊的「**產出我的創業地圖**」就可以了。';
  obMessages.push({ role: 'assistant', content: msg });

  closeModal('modalProducts');
  document.getElementById('obStarters').style.display = 'none';
  renderObChat(false);
  renderObDraft(!missing);
  updateLiveObPreview();
}

function sendObStarter(text) {
  document.getElementById('obChatInput').value = text;
  handleObChatSubmit();
}

function handleObChatKeydown(e) {
  if (e.key === 'Enter' && !e.shiftKey && !isImeEnter(e)) {
    e.preventDefault();
    handleObChatSubmit();
  }
}

async function handleObChatSubmit(e) {
  if (e) e.preventDefault();
  if (obBusy) return;
  const input = document.getElementById('obChatInput');
  const text = input.value.trim();
  if (!text) return;
  input.value = '';
  document.getElementById('obStarters').style.display = 'none';
  obMessages.push({ role: 'user', content: text });
  obBusy = true;
  document.getElementById('btnObSend').disabled = true;
  renderObChat(true);

  try {
    const res = await fetch('api/v1/onboarding/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ messages: obMessages.map(m => ({ role: m.role, content: m.content })), profile: obProfile, considerations: obConsiderations }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    obProfile = data.profile || obProfile;
    obConsiderations = data.considerations || obConsiderations;
    obSlots = data.slots || obSlots;
    obMessages.push({ role: 'assistant', content: data.reply, sources: data.sources });
    renderObDraft(data.ready);
    updateLiveObPreview();
  } catch (err) {
    obMessages.push({ role: 'assistant', content: '抱歉，我這邊連線出了點問題，可以再傳一次嗎？' });
  } finally {
    obBusy = false;
    document.getElementById('btnObSend').disabled = false;
    renderObChat(false);
    input.focus();
  }
}

function updateLiveObPreview() {
  _updateLiveObPreview();
  ['liveMargin', 'liveBep', 'liveWage'].forEach(id => {
    const el = document.getElementById(id);
    if (el && el.parentElement) el.parentElement.classList.toggle('locked', el.textContent.trim() === '—');
  });
}

function _updateLiveObPreview() {
  const p = obProfile || {};
  const marginEl = document.getElementById('liveMargin');
  const bepEl = document.getElementById('liveBep');
  const wageEl = document.getElementById('liveWage');
  const badge = document.getElementById('liveWageBadge');
  if (!marginEl) return;

  const has = k => p[k] !== undefined && p[k] !== null && p[k] !== '';
  marginEl.textContent = '—'; bepEl.textContent = '—'; wageEl.textContent = '—';
  wageEl.style.color = '';
  badge.className = 'badge badge-brand';
  badge.textContent = '聊到數字後自動試算';
  if (!has('unit_price') || !has('unit_variable_cost')) return;

  const price = Number(p.unit_price) || 1;
  const varCost = Number(p.unit_variable_cost) || 0;
  const unitMargin = price - varCost;
  marginEl.textContent = `${((unitMargin / price) * 100).toFixed(1)}%`;

  if (unitMargin <= 0) {
    bepEl.textContent = '無法回本';
    wageEl.textContent = '虧損';
    wageEl.style.color = '#F87171';
    badge.className = 'badge badge-crimson';
    badge.textContent = '售價低於成本';
    return;
  }
  if (!has('monthly_fixed_cost')) return;
  const fixed = Number(p.monthly_fixed_cost) || 0;
  bepEl.textContent = `${Math.ceil(fixed / unitMargin / OB_OPEN_DAYS).toLocaleString()} 份`;

  if (!has('weekly_work_hours') || !has('daily_units')) return;
  const hours = Math.max(Number(p.weekly_work_hours) || 1, 1);
  const monthlyUnits = Number(p.daily_units) * OB_OPEN_DAYS;
  const estProfit = Math.round(monthlyUnits * unitMargin - fixed);
  const hourly = Math.round(estProfit / (hours * 4.33));
  wageEl.textContent = `NT$${hourly.toLocaleString()}`;
  if (hourly < 196) {
    wageEl.style.color = '#FBBF24';
    badge.className = 'badge badge-amber';
    badge.textContent = hourly <= 0 ? '預估尚未獲利' : '低於基本時薪警示';
  } else {
    wageEl.style.color = '#34D399';
    badge.className = 'badge badge-emerald';
    badge.textContent = '獲利與時薪健康';
  }
}

async function finalizeObRoadmap() {
  const btn = document.getElementById('btnObFinalize');
  const txt = document.getElementById('btnObFinalizeText');
  btn.disabled = true;
  const origText = txt.textContent;
  txt.textContent = '總顧問正在協同成本、財稅、法規、行銷專家產出創業地圖…';

  // 沒聊到的數字先用保守暫估值（攤車／店面不同）
  const isStall = obProfile.store_type === '攤車';
  const p = obProfile;
  const num = (k, d) => (p[k] !== undefined && p[k] !== null && p[k] !== '' ? Number(p[k]) : d);
  const unitPrice = num('unit_price', isStall ? 80 : 180);
  const obHas = v => v !== undefined && v !== null && v !== '';
  const payload = {
    brand_name: p.brand_name || '我的餐飲小店',
    industry: p.industry || `實體餐飲（${p.store_type || '店面'}）`,
    channel: p.channel || '實體現場銷售',
    city: p.city || '',
    stage: p.stage || '構想評估期（尚未投入資金）',
    startup_budget: num('startup_budget', isStall ? 150000 : 800000),
    monthly_fixed_cost: num('monthly_fixed_cost', isStall ? 15000 : 60000),
    unit_price: unitPrice,
    unit_variable_cost: num('unit_variable_cost', Math.round(unitPrice * 0.35)),
    expected_monthly_revenue: num('expected_monthly_revenue', Math.round(num('daily_units', isStall ? 80 : 60) * unitPrice * OB_OPEN_DAYS)),
    weekly_work_hours: num('weekly_work_hours', isStall ? 45 : 60),
    deadline_scale: num('deadline_scale', 1),
    venue_type: p.venue_type || '',
    products: p.products || [],
    products_estimated: !!p.products_estimated,
    // 沒聊到的欄位記下來，畫面上才能標「暫估」
    estimated_fields: ['unit_price', 'unit_variable_cost', 'monthly_fixed_cost', 'daily_units', 'weekly_work_hours', 'startup_budget']
      .filter(k => !obHas(p[k]) && !(k === 'daily_units' && obHas(p.expected_monthly_revenue))),
  };

  try {
    const res = await fetch('api/v1/onboarding', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    currentUser = data.user;
    document.getElementById('obDraftPanel').style.display = 'none';
    document.getElementById('obReportPanel').style.display = 'block';
    renderOnboardingReport(data.roadmap);
    showToast('個人創業地圖與合規時程已建立完成！');
  } catch (err) {
    showToast('產出創業地圖時發生錯誤，請再試一次');
    btn.disabled = false;
    txt.textContent = origText;
  }
}

function renderOnboardingReport(roadmap) {
  const todos = roadmap.todos || [];
  const tax = roadmap.tax_metrics || {};
  const listHtml = todos.map(t => `
    <div style="padding:11px 13px;border:1px solid var(--border);border-radius:10px;margin-bottom:8px;background:var(--bg-canvas);">
      <div style="display:flex;justify-content:space-between;gap:8px;align-items:flex-start;">
        <strong style="font-size:13.5px;">${esc(t.title)}</strong>
        <span class="badge badge-brand">${esc(t.category)}</span>
      </div>
      <div style="font-size:12px;color:var(--text-muted);margin-top:4px;">
        主管機關：${esc(t.agency)} ・ 建議期限：<span class="num">${esc(t.due_date)}</span> ・
        <a href="${esc(t.source_url)}" target="_blank" rel="noopener" style="color:var(--brand);font-weight:600;text-decoration:none;">${esc(t.source_label)} ↗</a>
      </div>
    </div>
  `).join('');

  document.getElementById('obReportPanel').innerHTML = `
    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px;">
      <span class="badge badge-emerald">創業健檢完成</span>
      <span style="font-size:12px;color:var(--text-muted);">共產出 ${todos.length} 項必辦行動</span>
    </div>
    <h3 style="margin:0 0 8px;font-size:17px;">總顧問第一年避雷導航摘要</h3>
    <div style="font-size:14px;color:var(--text-secondary);margin-bottom:14px;line-height:1.65;">${formatRichText(roadmap.advisor_overview)}</div>

    <div style="padding:10px 12px;background:var(--emerald-soft);border:1px solid var(--emerald-border);border-radius:9px;font-size:13px;color:var(--emerald);margin-bottom:14px;">
      <strong>財稅登記評估：${esc(tax.status)}</strong>（適用稅率：${esc(tax.tax_rate)}）
    </div>

    <div style="font-weight:700;font-size:13.5px;margin-bottom:8px;">已自動排入時程之必辦清單：</div>
    <div style="max-height:280px;overflow-y:auto;padding-right:2px;">${listHtml}</div>

    <button type="button" class="btn btn-emerald btn-block" style="margin-top:16px;min-height:46px;font-size:15px;" onclick="enterWorkspace('dashboard')">
      <span>進入創業管理工作區</span>
      <svg class="icon icon-sm" viewBox="0 0 24 24"><path d="M5 12h14"/><path d="m12 5 7 7-7 7"/></svg>
    </button>
  `;
}

function reopenHealthCheck() {
  if (typeof closeStagePanel === "function" && smOpenStage) closeStagePanel();
  const p = (currentUser && currentUser.profile) || {};
  // 產品聚焦實體餐飲：舊資料不是實體餐飲（例如原本的甜點網售示範帳號）就重新開始聊
  const hasProfile = Object.keys(p).length > 0 && String(p.industry || '').includes('實體餐飲');
  if (hasProfile) {
    obProfile = { ...p };
    const est = p.estimated_fields || [];
    est.forEach(k => { delete obProfile[k]; });
    if (est.includes('unit_price')) delete obProfile.expected_monthly_revenue;
    if (!est.includes('daily_units') && obProfile.daily_units === undefined && p.expected_monthly_revenue && p.unit_price) {
      obProfile.daily_units = Math.round(p.expected_monthly_revenue / p.unit_price / OB_OPEN_DAYS);
    }
    if (!obProfile.idea) obProfile.idea = p.industry || '';
    if (!('store_type' in p)) obProfile.store_type = /攤|車|市集|夜市/.test(`${p.industry}${p.channel}`) ? '攤車' : '店面';
  }
  resetObChat(hasProfile);
  showRootView('viewOnboarding');
}

// ==================== VIEW 3: SAAS 創業工作區 ====================
function enterWorkspace(pageName) {
  showRootView('viewWorkspace');
  refreshWorkspaceUI();
  switchWorkspacePage(pageName || 'dashboard');
}

// ==================== Logo 回首頁 ====================
function goHome() {
  closeAdvisorDrawer();
  if (!currentUser) {
    showRootView('viewAuth');
    return;
  }
  if (currentUser.is_first_time) {
    showToast('先完成創業健檢，才會產生你的首頁儀表板');
    return;
  }
  enterWorkspace('dashboard');
}

// ==================== 右側 AI 總顧問抽屜 ====================
function openAdvisorDrawer() {
  if (chatCur.id || chatCur.pending) { chatPrev = chatCur; chatNew(); }   // 開新的一串，不打斷原本在聊的
  const frame = document.getElementById('advisorChatFrame');
  document.getElementById('advisorDrawerBody').appendChild(frame);
  document.getElementById('advisorDrawer').classList.add('open');
  document.getElementById('advisorDrawer').setAttribute('aria-hidden', 'false');
  document.getElementById('advisorDrawerOverlay').classList.add('open');
  renderChatStream();
  scrollChatToBottom();
  setTimeout(() => document.getElementById('chatInput').focus(), 250);
}

function closeAdvisorDrawer() {
  const drawer = document.getElementById('advisorDrawer');
  if (!drawer || !drawer.classList.contains('open')) return;
  const frame = document.getElementById('advisorChatFrame');
  const home = document.getElementById('advisorChatHome');
  home.parentNode.insertBefore(frame, home.nextSibling);
  drawer.classList.remove('open');
  drawer.setAttribute('aria-hidden', 'true');
  if (chatPrev && !chatCur.id && !chatCur.pending && !document.getElementById('chatInput').value) chatSwap(chatPrev);   // 什麼都沒問就關掉：回到原本那串
  chatPrev = null;
  document.getElementById('advisorDrawerOverlay').classList.remove('open');
}

function expandAdvisorDrawer() {
  closeAdvisorDrawer();
  switchWorkspacePage('advisor');
}

document.addEventListener('keydown', e => {
  if (e.key === 'Escape') closeAdvisorDrawer();
});

function switchWorkspacePage(pageName) {
  closeAdvisorDrawer();
  const map = {
    dashboard: { page: 'pageDashboard', nav: 'navBtnDashboard' },
    advisor: { page: 'pageAdvisor', nav: 'navBtnAdvisor' },
    todos: { page: 'pageTodos', nav: 'navBtnTodos' },
  };
  const target = map[pageName] || map.dashboard;
  document.querySelectorAll('.ws-page').forEach(p => p.classList.remove('active'));
  document.getElementById(target.page).classList.add('active');

  ['navBtnDashboard', 'navBtnAdvisor', 'navBtnTodos'].forEach(id => {
    document.getElementById(id).classList.toggle('active', id === target.nav);
  });

  if (pageName === 'advisor') {
    scrollChatToBottom();
  }
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function refreshWorkspaceUI() {
  if (!currentUser) return;
  const p = currentUser.profile || {};
  const prog = currentUser.progress || { total: 0, completed: 0, remaining: 0, pct: 0, all_completed: false };
  const roadmap = currentUser.roadmap || {};
  const cost = roadmap.cost_metrics || {};
  const tax = roadmap.tax_metrics || {};
  const urgent = currentUser.urgent_7day_reminders || [];

  // Sidebar
  document.getElementById('sbBrandName').textContent = p.brand_name || currentUser.name;
  document.getElementById('sbBrandMeta').textContent = `${p.city || '台灣'}・${p.industry || '新創事業'}`;
  document.getElementById('sbProgPct').textContent = `${prog.pct}%`;
  document.getElementById('sbProgFill').style.width = `${prog.pct}%`;
  document.getElementById('sbUrgentCount').textContent = urgent.length;
  document.getElementById('sbUrgentCount').style.display = urgent.length > 0 ? 'inline-block' : 'none';
  document.getElementById('sbAvatar').textContent = (currentUser.name || '創').slice(0, 1);
  document.getElementById('sbUserName').textContent = currentUser.name;
  document.getElementById('sbUserEmail').textContent = currentUser.email;

  // Dashboard Header & Progress
  renderDashboardWelcomeCards();
  document.getElementById('dashWelcomeTitle').textContent = `${p.brand_name || currentUser.name} — 營運與合規總覽`;
  document.getElementById('dashWelcomeSub').textContent = `${p.city ? p.city + '｜' : ''}${p.channel || ''}｜目前階段：${p.stage || '籌備期'}`;
  document.getElementById('dashTaxBadge').textContent = tax.status || '稅籍觀察中';
  document.getElementById('dashAdvisorTip').textContent = currentUser.latest_advisor_tip || roadmap.advisor_overview || '';
  document.getElementById('dashProgLabel').textContent = `已完成 ${prog.completed} / ${prog.total} 項 (${prog.pct}%)`;
  document.getElementById('dashProgBar').style.width = `${prog.pct}%`;

  // KPIs
  document.getElementById('kpiBep').textContent = cost.break_even_units_monthly ? `${cost.break_even_units_monthly} 件` : '--';
  document.getElementById('kpiBepSub').textContent = cost.break_even_units_daily ? `約每天要賣 ${Math.ceil(cost.break_even_units_daily)} 份` : '依固定成本推算';

  const wageVal = cost.real_hourly_wage ?? 0;
  const kpiWageEl = document.getElementById('kpiWage');
  kpiWageEl.textContent = `NT$${wageVal}`;
  kpiWageEl.style.color = wageVal < MIN_WAGE ? 'var(--crimson)' : 'var(--emerald)';
  document.getElementById('kpiWageSub').textContent = `產品毛利率 ${cost.gross_margin_pct ?? '--'}%（每週 ${p.weekly_work_hours || 28} 小時）`;

  document.getElementById('kpiPayback').textContent = cost.payback_months ? `${cost.payback_months} 個月` : '待提升營收';
  document.getElementById('kpiPaybackSub').textContent = `預估月淨利 NT$${(cost.expected_monthly_profit || 0).toLocaleString()}`;
  document.getElementById('kpiUrgent').textContent = `${urgent.length} 項`;

  // Simulator Sliders Init
  if (p.unit_price) {
    const prSlider = document.getElementById('simPriceRange');
    prSlider.max = Math.max(2500, Math.round(p.unit_price * 2.5));
    prSlider.value = p.unit_price;
    document.getElementById('simHoursRange').value = p.weekly_work_hours || 28;
    runWhatIfSim();
  }

  // Dashboard Urgent List
  const urgentContainer = document.getElementById('dashUrgentList');
  const activePending = (currentUser.todos || []).filter(t => !t.completed).slice(0, 3);
  if (!activePending.length) {
    urgentContainer.innerHTML = `
      <div style="padding:16px;background:var(--emerald-soft);border-radius:10px;color:var(--emerald);font-weight:600;font-size:14px;">
        所有首年合規與開賣準備事項都完成了！
      </div>
    `;
  } else {
    urgentContainer.innerHTML = activePending.map(t => `
      <div style="padding:13px 15px;border:1px solid var(--border);border-left:4px solid ${t.needs_7day_push ? 'var(--amber)' : 'var(--brand)'};border-radius:10px;margin-bottom:10px;display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
        <div style="flex:1;min-width:220px;">
          <div style="font-weight:700;font-size:14px;">${esc(t.title)}</div>
          <div style="font-size:12px;color:var(--text-muted);margin-top:3px;">
            ${esc(t.agency)} ・ 期限 <span class="num">${esc(t.due_date)}</span>（剩 ${t.days_left} 天）
          </div>
        </div>
        <button class="btn btn-secondary btn-sm" onclick="switchWorkspacePage('todos')">去辦</button>
      </div>
    `).join('');
  }

  // Dashboard Subsidies
  const subList = roadmap.subsidies || [];
  document.getElementById('dashSubsidyList').innerHTML = subList.map(s => `
    <div style="padding:14px;background:var(--bg-canvas);border:1px solid var(--border);border-radius:10px;">
      <div style="font-weight:700;font-size:14px;color:var(--text-primary);">${esc(s.name)}</div>
      <div style="font-size:12px;color:var(--brand);font-weight:600;margin:2px 0 6px;">${esc(s.agency)}</div>
      <div style="font-size:13px;color:var(--text-secondary);margin-bottom:8px;">${esc(s.benefit)}</div>
      <a href="${esc(s.url)}" target="_blank" rel="noopener" style="font-size:12.5px;font-weight:700;color:var(--brand);text-decoration:none;">前往官方申辦網站 ↗</a>
    </div>
  `).join('');

  renderStarMap();
  renderChatStream();
  renderTodosPage();
}

function runWhatIfSim() {
  if (!currentUser || !currentUser.profile) return;
  const p = currentUser.profile;
  const simPrice = Number(document.getElementById('simPriceRange').value);
  const simHours = Number(document.getElementById('simHoursRange').value);
  document.getElementById('simPriceVal').textContent = `NT$${simPrice.toLocaleString()}`;
  document.getElementById('simHoursVal').textContent = `${simHours} 小時/週`;

  const varCost = Number(p.unit_variable_cost) || 0;
  const fixed = Number(p.monthly_fixed_cost) || 0;
  const baseUnits = (Number(p.expected_monthly_revenue) || 50000) / Math.max(Number(p.unit_price) || 1, 1);

  const margin = simPrice - varCost;
  if (margin <= 0) {
    document.getElementById('simOutMargin').textContent = '虧損';
    document.getElementById('simOutBep').textContent = '無法回本';
    document.getElementById('simOutWage').textContent = 'NT$0/時';
    return;
  }
  const marginPct = ((margin / simPrice) * 100).toFixed(1);
  const bep = Math.ceil(fixed / margin);
  const profit = Math.round(baseUnits * margin - fixed);
  const wage = Math.round(profit / Math.max(simHours * 4.33, 1));

  document.getElementById('simOutMargin').textContent = `${marginPct}%`;
  document.getElementById('simOutBep').textContent = `${bep} 件/月`;
  const wageEl = document.getElementById('simOutWage');
  wageEl.textContent = `NT$${wage}/時`;
  wageEl.style.color = wage < MIN_WAGE ? 'var(--crimson)' : 'var(--emerald)';
}


// ==================== 五位顧問：角色、代表色與專屬工具 ====================
const ADVISORS = {
  supervisor: {
    name: '總顧問', title: '總顧問', tag: '不知道問誰就找我', desc: '先問我，我會找對的人一起回答你。',
    thinking: '總顧問正在想這題該找誰一起回答…', ph: '問總顧問任何開店的事…',
    asks: () => {
      const st = smComputeStages().find(x => x.current);
      return [st && ['我下一步該做什麼？', st.ask], ['這週要先做哪幾件事？', '依照我的待辦清單，這週最該先做哪幾件事？為什麼？'], ['想跟朋友合夥', '朋友想出資跟我合夥開店，合夥契約、股權分紅與退場條款該怎麼簽才安全？']].filter(Boolean);
    },
  },
  cost: {
    name: '成本試算', title: '成本試算顧問', tag: '定價、成本、回本', desc: '一份賺多少、一天要賣幾份，我陪你算清楚。',
    thinking: '成本試算顧問正在按計算機…', ph: '問定價、成本、多久回本…',
    asks: () => [['我的定價會太低嗎？', '以我目前的定價與成本，定價會不會太低？該怎麼調？'], ['多久能回本？', '以我目前的定價與成本結構，每天要賣幾份才損益兩平？多久能夠回本？'], ['租金多少才合理？', '以我的預估營收，店租或攤位租金抓多少預算才合理？']],
  },
  tax: {
    name: '財稅登記', title: '財稅登記顧問', tag: '登記、發票、補助', desc: '要不要登記、開不開發票、有什麼補助，我幫你看。',
    thinking: '財稅登記顧問正在翻文件…', ph: '問登記、發票、補助，也可以上傳收據…',
    asks: () => [['要辦稅籍登記嗎？', '以我的店型和預估營收，需要辦稅籍登記嗎？要開統一發票嗎？'], ['有什麼補助可以拿？', '以我的縣市和預算，有哪些青創補助或貸款可以申請？'], ['行號和公司怎麼選？', '我該登記行號還是公司？稅和責任差在哪裡？']],
  },
  legal: {
    name: '法規合規', title: '法規合規顧問', tag: '許可、證件、稽查', desc: '缺什麼證件、稽查看什麼，我先幫你擋下來。',
    thinking: '法規合規顧問正在查法條…', ph: '問許可、證件、稽查，也可以上傳證件…',
    asks: () => [['要先辦哪些許可？', '以我的店型和縣市，要辦哪些登記和許可？順序是什麼？'], ['衛生稽查會看什麼？', '衛生局來稽查會看什麼？我和員工需要做健康檢查嗎？油煙和廢水要怎麼處理？'], ['瓦斯、消防要注意什麼？', '瓦斯和消防安全要注意什麼？要準備哪些設備？']],
  },
  marketing: {
    name: '品牌行銷', title: '品牌行銷顧問', tag: '店名、社群、開幕', desc: '開幕前要發什麼、怎麼吸引第一批客人，我陪你寫。',
    thinking: '品牌行銷顧問正在想梗…', ph: '問店名、貼文、開幕活動…',
    asks: () => [['寫一篇開幕貼文', '幫我寫一篇 IG 開幕預告文案，要有店名和主打商品。'], ['排開幕前的社群行程', '幫我排開幕前 14 天的社群預熱行程，每天發什麼？'], ['開幕優惠怎麼設計？', '開幕的行銷優惠怎麼設計才吸引人又不會賠錢？']],
  },
};
let curAdvisor = 'supervisor';

function advAvatar(id) {
  return `<span class="avatar adv-avatar" data-c="${id}"><img src="static/assets/advisors/${id}.webp" alt="${esc(ADVISORS[id].title)}" /></span>`;
}

function selectAdvisor(id, focusInput, auto) {
  if (!ADVISORS[id]) return;
  const changed = curAdvisor !== id;
  curAdvisor = id;
  if (!auto) advPinned = null;
  if (changed && chatIsEmpty()) renderChatStream();
  else renderAdvisorUI();
  if (focusInput) document.getElementById('chatInput').focus();
}

// 判斷這題該由誰回答：一位專家→換他；牽涉好幾位→總顧問統整；看不出來→維持現在這位
let advPinned = null, advTypeTimer = null, advTypeSeq = 0;
async function advResolve(q) {
  if (advPinned && advPinned.q === q) return advPinned.id;
  if (chatCur.lock) return chatCur.lock;   // 這串固定由某位顧問回答
  if (document.getElementById('advisorDrawer').classList.contains('open')) return 'supervisor';
  if (!q) return curAdvisor;
  try {
    const r = await fetch('api/v1/advisor/route', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question: q }) });
    if (!r.ok) return curAdvisor;
    const m = (await r.json()).matched || [];
    return m.length > 1 ? 'supervisor' : (m[0] || curAdvisor);
  } catch (e) { return curAdvisor; }
}

function advShowWho(id) {
  const el = document.getElementById('advWho');
  if (!el) return;
  el.dataset.c = id;
  el.innerHTML = `<img src="static/assets/advisors/${id}.webp" alt="" />${chatCur.lock === id ? '固定由' : id === curAdvisor ? '由' : '換'}${esc(ADVISORS[id].title)}${id === curAdvisor ? '回答' : '來回答'}`;
}

function advOnType() {
  const input = document.getElementById('chatInput');
  input.style.height = 'auto';
  input.style.height = Math.min(input.scrollHeight, 140) + 'px';
  clearTimeout(advTypeTimer);
  const seq = ++advTypeSeq;
  const q = input.value.trim();
  if (!q) { advShowWho(curAdvisor); return; }
  advTypeTimer = setTimeout(async () => {
    const id = await advResolve(q);
    if (seq === advTypeSeq) advShowWho(id);
  }, 250);
}

function renderAdvisorUI() {
  const page = document.getElementById('pageAdvisor');
  if (!page || !currentUser) return;
  const a = ADVISORS[curAdvisor];
  page.dataset.advisor = curAdvisor;
  document.getElementById('advisorChatFrame').dataset.c = curAdvisor;
  document.getElementById('chatInput').placeholder = a.ph;
  advOnType();
  const st = document.getElementById('advStarters');
  st.innerHTML = '';
  if (chatIsEmpty()) a.asks().forEach(([label, q]) => {
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'starter-chip'; b.textContent = label;
    b.onclick = () => usePromptStarter(q);
    st.appendChild(b);
  });
  renderTaskAskChips(st); // 從某件待辦點進來時，換成針對那件的建議問題（safari 分支新增）
  chatRenderTop();
  renderAdvisorRail();
}

function renderAdvisorRail() {
  const rail = document.getElementById('advRail');
  if (rail.hidden) return;
  rail.innerHTML = '<button type="button" class="chat-icon adv-rail-x" onclick="chatToggleTool(false)" aria-label="關閉小工具">✕</button><div class="adv-tool" id="advTool"></div>';
  ({ cost: advToolCost, tax: advToolTax, legal: advToolLegal, marketing: advToolMarketing })[curAdvisor](document.getElementById('advTool'));
}

const advRow = (k, v) => `<div class="adv-row"><span>${k}</span><b>${v}</b></div>`;
const advDaysTo = d => Math.round((new Date(d + 'T00:00:00') - new Date(new Date().toDateString())) / 864e5);

// 財政部 114 年度同業利潤標準：[行業, 毛利率, 淨利率]
const PEER_URL = 'https://service.mof.gov.tw/public/Data/statistic/class/114.pdf';
function costPeer(p) {
  const t = `${p.idea || ''}${p.industry || ''}${p.channel || ''}`;
  const stall = p.store_type === '攤車' || (p.store_type !== '店面' && /攤車|餐車|擺攤|夜市|市集/.test(t));
  const drink = /手搖|飲料|茶飲|果汁|奶茶/.test(t);
  if (stall) return drink || /咖啡/.test(t) ? ['飲料攤販', 24, 8] : ['餐食攤販', 24, 8];
  if (/咖啡/.test(t)) return ['咖啡館', 58, 28];
  if (drink) return ['手搖飲店', 37, 16];
  if (/甜點|烘焙|蛋糕|麵包|西點|餅乾/.test(t)) return ['西點麵包零售', 24, 10];
  if (/早餐|早午餐/.test(t)) return ['早餐店', 25, 9];
  if (/便當|自助餐/.test(t)) return ['便當、自助餐店', 25, 9];
  if (/火鍋|燒肉|餐廳|餐酒|牛排|熱炒/.test(t)) return ['餐廳', 45, 13];
  if (/麵|小吃|滷味|鹹酥雞|水餃|滷肉飯|飯/.test(t)) return ['麵店、小吃店', 25, 9];
  return null;
}
function costEstMark(key) {
  return ((currentUser.profile || {}).estimated_fields || []).includes(key) ? '（暫估）' : '';
}
function costBasisHtml() {
  const p = currentUser.profile || {}, peer = costPeer(p);
  const est = (p.estimated_fields || []).length > 0;
  return `<details class="cost-basis"><summary>這些數字怎麼算的？</summary>
    <ul>
      <li><b>打平要賣幾份</b>每月固定支出 ÷（售價 − 每份成本）</li>
      <li><b>多久回本</b>開店預算 ÷ 每月淨利</li>
      <li><b>真實時薪</b>每月淨利 ÷ 每月工時，跟<a href="https://www.mol.gov.tw/1607/28162/28166/28180/99861/28184/29016/" target="_blank" rel="noopener">勞動部最低工資</a> ${MIN_WAGE} 元比</li>
      ${peer ? `<li><b>同業參考</b>${peer[0]}毛利率 ${peer[1]}%、淨利率 ${peer[2]}%（<a href="${PEER_URL}" target="_blank" rel="noopener">財政部 114 年度</a>）。這是報稅用的，算法跟你的毛利不同，只能看大方向。</li>` : ''}
      <li>${est ? '標「暫估」的是預設值，補上你的數字會更準。' : '售價、成本和固定支出都是用你填的數字。'}</li>
    </ul></details>`;
}

function advToolCost(el) {
  const p = currentUser.profile || {};
  const price = +p.unit_price || 0, cost = +p.unit_variable_cost || 0, fixed = +p.monthly_fixed_cost || 0;
  if (!price) { el.innerHTML = '<div class="adv-tool-title">售價試算</div><div class="adv-note">先完成創業健檢，我才有數字可以算。</div>'; return; }
  const min = Math.max(1, Math.floor(cost * 0.8)), max = Math.max(Math.ceil(price * 2), min + 10);
  el.innerHTML = `<div class="adv-tool-title">售價試算</div>
    <label class="adv-row" for="advPrice"><span>一份賣</span><b><span id="advPriceVal">${price}</span> 元</b></label>
    <input id="advPrice" type="range" min="${min}" max="${max}" step="1" value="${price}" />
    ${(p.products || []).length > 1 ? `<div class="adv-note">你有 ${p.products.length} 樣商品，這裡用平均一份的售價和成本來算${p.products_estimated ? '（份數沒填齊，平均是暫估）' : ''}。</div>` : ''}
    ${advRow('一份成本' + costEstMark('unit_variable_cost'), `${Math.round(cost).toLocaleString()} 元`)}
    ${advRow('每月固定支出' + costEstMark('monthly_fixed_cost'), `${Math.round(fixed).toLocaleString()} 元`)}
    <div class="adv-big"><small>每天要賣</small><strong id="advUnits"></strong><small id="advUnitsSub"></small></div>
    <div class="adv-note">以一個月開 25 天算。這裡只是試算，不會改到你的資料。</div>
    ${costBasisHtml()}`;
  const calc = () => {
    const v = +document.getElementById('advPrice').value;
    document.getElementById('advPriceVal').textContent = v;
    const m = v - cost;
    document.getElementById('advUnits').textContent = m > 0 ? `${Math.ceil(Math.ceil(fixed / m) / 25).toLocaleString()} 份` : '賣越多虧越多';
    document.getElementById('advUnitsSub').textContent = m > 0 ? `才打平，每份賺 ${Math.round(m)} 元` : '售價要高於成本';
  };
  document.getElementById('advPrice').oninput = calc;
  calc();
}

function advToolTax(el) {
  const p = currentUser.profile || {}, tax = (currentUser.roadmap || {}).tax_metrics || {};
  const rev = +p.expected_monthly_revenue || 0;
  const w = Math.min(100, rev / 300000 * 100);
  const fixed = /店面|固定攤位|百貨|快閃/.test((p.store_type || '') + (p.venue_type || ''));
  const msg = rev >= 200000 ? '已經到要開發票的標準了' : rev >= 100000 ? `再 ${(200000 - rev).toLocaleString()} 元就要開發票` : `再 ${(100000 - rev).toLocaleString()} 元就到營業稅起徵點`;
  const subs = ((currentUser.roadmap || {}).subsidies || []).slice(0, 2);
  el.innerHTML = `<div class="adv-tool-title">離門檻還有多遠</div>
    ${advRow('預估月營收', rev ? `${rev.toLocaleString()} 元` : '還沒填')}
    <div class="adv-bar"><i style="width:${w}%"></i><s style="left:33.33%"></s><s style="left:66.66%"></s></div>
    <div class="adv-bar-lab"><span style="left:33.33%">10 萬<br>起徵點</span><span style="left:66.66%">20 萬<br>要開發票</span></div>
    ${rev ? `<div class="adv-hint">${msg}</div>` : ''}
    ${fixed ? '<div class="adv-note">你有固定的店面或攤位，不管營收多少，開張前都要先辦稅籍登記。</div>' : ''}
    ${tax.status ? `<div class="adv-note">目前判斷：${esc(tax.status)}</div>` : ''}
    ${subs.length ? `<div class="adv-tool-sub">可以看看的補助</div>${subs.map(x => `<div class="adv-todo"><span>${esc(x.name || x.title || '')}</span></div>`).join('')}` : ''}`;
}

function advVenue(p) {
  if (p.venue_type) return p.venue_type;
  const t = `${p.store_type || ''}${p.industry || ''}${p.channel || ''}`;
  if (/餐車/.test(t)) return '移動餐車／路邊流動攤';
  if (/攤|夜市|市集/.test(t)) return '市集／商圈固定攤位';
  if (/店面|門市/.test(t)) return '有門市的實體店面（一樓／街邊店）';
  return '居家工作室／無內用備料';
}

async function advToolLegal(el) {
  const p = currentUser.profile || {};
  el.innerHTML = '<div class="adv-tool-title">文件檢查</div><div class="adv-note">檢查中…</div>';
  let d;
  try {
    const r = await fetch('api/v1/compliance/check', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ venue_type: advVenue(p), industry: p.industry || '', held_docs: p.held_docs || [], expected_monthly_revenue: +p.expected_monthly_revenue || 0 }) });
    if (!r.ok) throw new Error();
    d = await r.json();
  } catch (e) { el.innerHTML = '<div class="adv-tool-title">文件檢查</div><div class="adv-note">暫時讀不到，等一下再試。</div>'; return; }
  el.innerHTML = `<div class="adv-tool-title">文件檢查 <em>${d.held_count} / ${d.total}</em></div>
    <div class="adv-bar"><i style="width:${d.readiness_pct}%"></i></div>
    ${d.items.map(i => `<label class="adv-doc ${i.held ? 'ok' : ''}" title="${esc(i.held ? '' : i.penalty)}"><input type="checkbox" value="${esc(i.id)}" ${i.held ? 'checked' : ''} /><span>${esc(i.label.replace(/（.*?）/g, ''))}${i.held ? '' : `<small>${esc(i.penalty)}</small>`}</span></label>`).join('')}
    <div class="adv-note">已經有的打勾就好，我回答時會一起考慮。</div>`;
  el.querySelectorAll('input').forEach(c => c.onchange = async () => {
    const held = [...el.querySelectorAll('input:checked')].map(x => x.value);
    const r = await fetch('api/v1/profile/held-docs', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ held_docs: held }) });
    if (r.ok) currentUser = (await r.json()).user; else showToast('沒有存成功，請再試一次');
    if (curAdvisor === 'legal') renderAdvisorRail();
  });
}

function advToolMarketing(el) {
  const key = 'sc_open_' + (currentUser.email || '');
  let day = '';
  try { day = localStorage.getItem(key) || ''; } catch (e) {}
  if (!day) day = ((currentUser.todos) || []).map(t => t.due_date).filter(Boolean).sort().pop() || '';
  const iso = n => { const d = new Date(day + 'T00:00:00'); d.setDate(d.getDate() - n); return `${d.getMonth() + 1}/${d.getDate()}`; };
  const left = day ? advDaysTo(day) : null;
  const steps = [[14, '公開店名和招牌', '幫我寫開幕前 14 天的社群貼文：第一次公開店名和招牌。'], [7, '試做、試吃影片', '幫我寫開幕前 7 天的社群貼文：試做或試吃影片的文案。'], [3, '公布開幕優惠', '幫我寫開幕前 3 天的社群貼文：公布開幕優惠。'], [0, '開幕打卡活動', '幫我寫開幕當天的社群貼文：打卡活動。']];
  el.innerHTML = `<div class="adv-tool-title">開幕倒數</div>
    <label class="adv-row" for="advOpenDay"><span>預計開幕日</span><input id="advOpenDay" type="date" value="${esc(day)}" /></label>
    ${left !== null ? `<div class="adv-big"><small>距離開幕</small><strong>${left > 0 ? `${left} 天` : left === 0 ? '就是今天' : '已開幕'}</strong></div>` : ''}
    ${steps.map(([n, t], i) => `<button type="button" class="adv-step" data-i="${i}"><em class="${left !== null && left < n ? 'past' : ''}">${day ? iso(n) : n ? `前 ${n} 天` : '當天'}</em><span>${t}</span><b>幫我寫</b></button>`).join('')}`;
  document.getElementById('advOpenDay').onchange = e => { try { localStorage.setItem(key, e.target.value); } catch (x) {} advToolMarketing(el); };
  el.querySelectorAll('.adv-step').forEach(b => b.onclick = () => usePromptStarter(steps[+b.dataset.i][2]));
}

// ==================== PAGE 2: AI 總顧問諮詢室 ====================
function usePromptStarter(text) {
  const input = document.getElementById('chatInput');
  input.value = text;
  input.focus();
  // 這是目前這位顧問自己的建議問題，指定由他回答
  advPinned = { q: text, id: curAdvisor };
  advOnType();
}

function handleChatKeydown(e) {
  if (e.key === 'Enter' && !e.shiftKey && !isImeEnter(e)) {
    e.preventDefault();
    handleChatSubmit(e);
  }
}

function handleChatPhotoSelect(input) {
  const file = input.files && input.files[0];
  if (!file) return;
  chatImageName = file.name;
  chatImageMime = file.type || 'image/jpeg';
  const reader = new FileReader();
  reader.onload = ev => {
    const dataUrl = ev.target.result;
    document.getElementById('chatPhotoImg').src = dataUrl;
    document.getElementById('chatPhotoName').textContent = file.name;
    document.getElementById('chatPhotoPreviewBar').style.display = 'flex';
    chatImageBase64 = dataUrl.split(',')[1];
  };
  reader.readAsDataURL(file);
}

function clearChatPhoto() {
  chatImageBase64 = null;
  chatImageMime = null;
  chatImageName = '';
  document.getElementById('chatFileInput').value = '';
  document.getElementById('chatPhotoPreviewBar').style.display = 'none';
}

async function handleChatSubmit(e) {
  if (e) e.preventDefault();
  const input = document.getElementById('chatInput');
  const q = input.value.trim();
  if (!q && !chatImageBase64) return;

  // 這串對話的資料先記住：等回答時就算切去別串，答案也會回到這裡
  const v = chatCur, email = currentUser.email;
  if (v.pending || v.loading) return;
  const payload = { question: q, image_base64: chatImageBase64, image_mime: chatImageMime, image_filename: chatImageName };
  v.pending = { q, advisor: curAdvisor };
  v.draft = '';
  input.value = '';
  clearChatPhoto();
  renderChatStream();
  scrollChatToBottom();
  let ok = false;

  try {
    const target = await advResolve(q);
    v.pending.advisor = target;
    payload.advisor = target === 'supervisor' ? '' : target;
    if (v === chatCur) { curAdvisor = target; renderChatStream(); scrollChatToBottom(); }
    if (!v.id) {
      const d = await chatApi('', 'POST', { title: q || '照片', advisor: v.lock });
      v.id = d.chat.id;
      chatViews[v.id] = v;
      if (!currentUser || currentUser.email !== email) return;
      currentUser.chats = d.chats;
      chatRemember();
      chatRenderSide();
    }
    payload.chat_id = v.id;
    const res = await fetch('api/v1/advisor/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error('ask failed');
    const data = await res.json();
    if (!currentUser || currentUser.email !== email) return;
    v.msgs = data.chat.messages;
    currentUser = data.user;
    ok = true;
    if (data.auto_added_referral_todo) {
      showToast('已偵測個案需求，已幫你把「預約真人專家諮詢」加到待辦清單');
    }
  } catch (err) {
    if (v === chatCur && !input.value) { input.value = q; advPinned = null; } else v.draft = q;
    showToast('訊息沒有送出去，請再試一次');
  } finally {
    v.pending = null;
    if (ok && v !== chatCur) { v.unread = true; showToast('剛剛那串對話有回答了'); }
    if (currentUser && currentUser.email === email) refreshWorkspaceUI();
    if (v === chatCur) scrollChatToBottom();
  }
}

// ==================== 對話側欄：每個主題一串，各自記住前文 ====================
// 一串對話 = { id, lock(固定哪位顧問), msgs, draft(打到一半的字), pending(正在等回答), unread }
const chatBlank = () => ({ id: null, lock: '', msgs: [], draft: '', pending: null, unread: false, loading: false });
let chatCur = chatBlank(), chatPrev = null, chatFresh = null, chatViews = {}, chatOwner = null, chatHits = null, chatSearchTimer = null;
const chatNarrow = window.matchMedia('(max-width: 960px)');
const chatIsEmpty = () => !chatCur.msgs.length && !chatCur.pending && !chatCur.loading;
const chatInfo = id => ((currentUser && currentUser.chats) || []).find(c => c.id === id);

async function chatApi(path, method, body) {
  const r = await fetch('api/v1/chats' + path, { method: method || 'GET', headers: { 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined });
  if (!r.ok) throw new Error('chat api ' + r.status);
  return r.json();
}

function chatRemember() {
  try { if (chatCur.id) localStorage.setItem('sc_chat_' + currentUser.email, chatCur.id); } catch (e) {}
}

// 換帳號時重新載入；平常不做事
function chatSync() {
  if (!currentUser || chatOwner === currentUser.email) return;
  chatOwner = currentUser.email;
  chatViews = {}; chatCur = chatBlank(); chatPrev = null; chatHits = null; curAdvisor = 'supervisor';
  let last = null;
  try { last = localStorage.getItem('sc_chat_' + currentUser.email); } catch (e) {}
  const c = chatInfo(last) || (currentUser.chats || [])[0];
  if (c) chatOpen(c.id, true);
}

function chatSwap(v) {
  const input = document.getElementById('chatInput');
  if (v !== chatCur) { chatCur.draft = input.value; input.value = v.draft; clearChatPhoto(); }
  chatCur = v;
  v.unread = false;
  advPinned = null;
  curAdvisor = v.lock || 'supervisor';
  if (chatNarrow.matches) chatToggleSide(false);
  renderChatStream();
  scrollChatToBottom();
}

function chatNew(focus) {
  // 還沒送出的新對話只留一串，打到一半的字才不會不見
  if (!chatFresh || chatFresh.id || chatFresh.pending || chatFresh.owner !== currentUser.email) chatFresh = Object.assign(chatBlank(), { owner: currentUser.email });
  chatSwap(chatFresh);
  if (focus) document.getElementById('chatInput').focus();
}

async function chatOpen(id, quiet) {
  const known = chatViews[id];
  const v = known || (chatViews[id] = Object.assign(chatBlank(), { id, lock: (chatInfo(id) || {}).advisor || '', loading: true }));
  chatSwap(v);
  chatRemember();
  if (known && !v.failed) return;
  v.loading = true; v.failed = false;
  try { v.msgs = (await chatApi('/' + id)).chat.messages; }
  catch (e) { v.failed = true; if (!quiet) showToast('這串對話讀不到，請再試一次'); }
  v.loading = false;
  if (v === chatCur) { renderChatStream(); scrollChatToBottom(); }
}

async function chatEdit(id, changes) {
  try { currentUser.chats = (await chatApi('/' + id, 'PATCH', changes)).chats; }
  catch (e) { showToast('沒有存成功，請再試一次'); }
  chatRenderSide();
  chatRenderTop();
}

async function chatDelete(id) {
  try { currentUser.chats = (await chatApi('/' + id, 'DELETE')).chats; }
  catch (e) { showToast('沒有刪除成功，請再試一次'); return; }
  delete chatViews[id];
  if (chatCur.id === id) chatSwap(chatBlank());
  else chatRenderSide();
  showToast('已刪除這串對話');
}

// 固定由某位顧問回答這一串；空字串＝交給總顧問自動分派
function chatSetLock(id) {
  chatCur.lock = id;
  advPinned = null;
  curAdvisor = id || 'supervisor';
  document.getElementById('chatWho').open = false;
  if (chatCur.id) chatEdit(chatCur.id, { advisor: id });
  renderChatStream();
  document.getElementById('chatInput').focus();
}

function chatToggleSide(open) {
  const shell = document.getElementById('chatShell');
  const cls = chatNarrow.matches ? 'side-open' : 'side-closed';
  const next = open === undefined ? (chatNarrow.matches ? !shell.classList.contains(cls) : shell.classList.contains(cls)) : open;
  shell.classList.toggle(cls, chatNarrow.matches ? next : !next);
}

const CHAT_TOOLS = { cost: '售價試算', tax: '門檻試算', legal: '文件檢查', marketing: '開幕倒數' };
function chatToggleTool(open) {
  const rail = document.getElementById('advRail');
  rail.hidden = open === undefined ? !rail.hidden : !open;
  renderAdvisorRail();
  document.getElementById('chatToolBtn').setAttribute('aria-expanded', String(!rail.hidden));
}

function chatRenderTop() {
  const info = chatInfo(chatCur.id);
  document.getElementById('chatTitle').textContent = info ? info.title : '新對話';
  const tool = document.getElementById('chatToolBtn');
  tool.hidden = !CHAT_TOOLS[curAdvisor];
  tool.textContent = CHAT_TOOLS[curAdvisor] || '';
  if (tool.hidden && !document.getElementById('advRail').hidden) chatToggleTool(false);
  const lock = chatCur.lock;
  const who = document.getElementById('chatWho');
  const sum = who.querySelector('summary');
  sum.dataset.c = lock || 'supervisor';
  sum.innerHTML = `<img src="static/assets/advisors/${lock || 'supervisor'}.webp" alt="" /><span>${lock ? `固定：${esc(ADVISORS[lock].name)}` : '總顧問：自動'}</span><i aria-hidden="true">▾</i>`;
  who.querySelector('.chat-who-menu').innerHTML = Object.keys(ADVISORS).map(id => {
    const val = id === 'supervisor' ? '' : id;
    return `<button type="button" data-c="${id}" aria-pressed="${val === lock}" onclick="chatSetLock('${val}')"><img src="static/assets/advisors/${id}.webp" alt="" /><span><b>${val ? esc(ADVISORS[id].name) : '總顧問（自動）'}</b><small>${val ? `這串都由他回答：${esc(ADVISORS[id].tag)}` : '看問題，自動找最懂的顧問'}</small></span></button>`;
  }).join('');
}

function chatGroup(c) {
  if (c.pinned) return '置頂';
  const days = Math.round((new Date(new Date().toDateString()) - new Date(c.updated_at.slice(0, 10) + 'T00:00:00')) / 864e5);
  return days <= 0 ? '今天' : days <= 7 ? '最近 7 天' : '更早';
}

function chatRenderSide() {
  const list = document.getElementById('chatList');
  if (!list || !currentUser || list.querySelector('.chat-rename')) return;
  const all = currentUser.chats || [];
  const rows = chatHits ? all.filter(c => chatHits.includes(c.id)) : all;
  list.innerHTML = ['置頂', '今天', '最近 7 天', '更早'].map(g => {
    const items = rows.filter(c => chatGroup(c) === g);
    return items.length ? `<div class="chat-group">${g}</div>` + items.map(c => {
      const v = chatViews[c.id] || {};
      const dots = v.pending ? '<em>回答中…</em>' : v.unread ? '<em class="new">新回答</em>'
        : (c.advisors || []).map(a => `<i data-c="${esc(a)}" title="${esc((ADVISORS[a] || {}).name || '')}回答過"></i>`).join('');
      return `<div class="chat-item${c.id === chatCur.id ? ' on' : ''}" data-id="${esc(c.id)}">
        <button type="button" class="chat-item-go" onclick="chatOpen('${esc(c.id)}')" title="${esc(c.title)}"${c.id === chatCur.id ? ' aria-current="true"' : ''}><span>${esc(c.title)}</span>${dots}</button>
        <button type="button" class="chat-icon chat-more" onclick="chatMenu('${esc(c.id)}', this)" aria-label="「${esc(c.title)}」的更多選項">⋯</button>
      </div>`;
    }).join('') : '';
  }).join('') || `<div class="chat-none">${chatHits ? '找不到相關的對話' : '還沒有對話，問第一個問題就會出現在這裡'}</div>`;
}

function chatSearchType() {
  clearTimeout(chatSearchTimer);
  const el = document.getElementById('chatSearch');
  if (!el.value.trim()) { chatHits = null; chatRenderSide(); return; }
  chatSearchTimer = setTimeout(async () => {
    const q = el.value.trim();
    try {
      const ids = (await chatApi('?q=' + encodeURIComponent(q))).ids;
      if (el.value.trim() === q) { chatHits = ids; chatRenderSide(); }
    } catch (e) { showToast('搜尋失敗，請再試一次'); }
  }, 200);
}

function chatMenuClose() {
  const m = document.getElementById('chatMenu');
  if (m) m.remove();
}
function chatMenu(id, btn) {
  const was = (document.getElementById('chatMenu') || {}).dataset;
  chatMenuClose();
  if (was && was.id === id) return;
  const m = document.createElement('div');
  m.id = 'chatMenu'; m.className = 'chat-menu'; m.dataset.id = id;
  m.innerHTML = `<button type="button">${chatInfo(id).pinned ? '取消置頂' : '置頂'}</button><button type="button">改名字</button><button type="button" class="del">刪除</button>`;
  document.body.appendChild(m);
  const r = btn.getBoundingClientRect();
  m.style.left = Math.min(r.left, innerWidth - m.offsetWidth - 8) + 'px';
  m.style.top = (r.bottom + m.offsetHeight + 8 > innerHeight ? r.top - m.offsetHeight - 4 : r.bottom + 4) + 'px';
  const [pin, name, del] = m.children;
  pin.onclick = () => { chatMenuClose(); chatEdit(id, { pinned: !chatInfo(id).pinned }); };
  name.onclick = () => { chatMenuClose(); chatRename(id); };
  del.onclick = e => {
    e.stopPropagation();
    if (!del.dataset.sure) { del.dataset.sure = '1'; del.textContent = '確定刪除？救不回來'; return; }
    chatMenuClose(); chatDelete(id);
  };
  pin.focus();
}

function chatRename(id) {
  const row = document.querySelector(`#chatList .chat-item[data-id="${id}"]`);
  if (!row) return;
  const old = chatInfo(id).title;
  row.innerHTML = '<input class="chat-rename" maxlength="40" aria-label="對話名稱" />';
  const el = row.firstChild;
  el.value = old; el.focus(); el.select();
  let done = false;
  const finish = keep => {
    if (done) return;
    done = true;
    const t = el.value.trim();
    el.remove();
    if (keep && t && t !== old) chatEdit(id, { title: t }); else chatRenderSide();
  };
  el.onkeydown = e => { if (e.key === 'Enter' && !e.isComposing) finish(true); if (e.key === 'Escape') finish(false); };
  el.onblur = () => finish(true);
}

document.addEventListener('click', e => {
  if (!e.target.closest('#chatMenu, .chat-more')) chatMenuClose();
  const who = document.getElementById('chatWho');
  if (who && who.open && !e.target.closest('#chatWho')) who.open = false;
});
document.addEventListener('keydown', e => {
  if (e.key !== 'Escape') return;
  chatMenuClose();
  document.getElementById('chatWho').open = false;
  chatToggleTool(false);
  if (chatNarrow.matches) chatToggleSide(false);
});

function renderChatStream() {
  const stream = document.getElementById('chatStream');
  chatSync();
  chatRenderSide();
  const history = chatCur.msgs, wait = chatCur.pending;
  document.getElementById('btnSendChat').disabled = !!(wait || chatCur.loading);
  if (chatCur.loading) {
    stream.innerHTML = '<div class="adv-empty"><div class="adv-empty-sub">讀取對話中…</div></div>';
    renderAdvisorUI();
    return;
  }
  if (!history.length && !wait) {
    const a = ADVISORS[curAdvisor];
    stream.innerHTML = `
      <div class="adv-empty">
        <img src="static/assets/advisors/${curAdvisor}.webp" alt="" />
        <div class="adv-empty-title">嗨，我是${esc(a.title)}</div>
        <div class="adv-empty-sub">${esc(a.desc)}</div>
      </div>
    `;
    renderAdvisorUI();
    return;
  }

  renderAdvisorUI();
  const agentNameMap = { cost: '成本試算', tax: '財稅登記', legal: '法規合規', marketing: '品牌行銷' };

  stream.innerHTML = history.map((msg, idx) => {
    if (msg.role === 'user') {
      const imgHtml = msg.image_preview
        ? `<div style="margin-bottom:8px;"><img class="zoomable" src="${esc(msg.image_preview)}" alt="${esc(msg.image_filename || '上傳的照片')}" style="max-height:140px;border-radius:8px;border:1px solid rgba(255,255,255,0.25);" /></div>`
        : (msg.image_filename ? `<div style="font-size:12px;opacity:0.85;margin-bottom:4px;">附件單據：${esc(msg.image_filename)}</div>` : '');
      return `
        <div class="msg-row user">
          <div class="msg-bubble">
            ${imgHtml}
            <div>${esc(msg.content)}</div>
          </div>
        </div>
      `;
    }

    const who = ADVISORS[msg.advisor] ? msg.advisor : 'supervisor';
    const tagsHtml = `<span class="adv-who">${esc(ADVISORS[who].title)}</span>` + (who === 'supervisor' && (msg.routed_agents || []).length
      ? `<span class="adv-from">問過 ${msg.routed_agents.map(id => `<button type="button" class="adv-mini" data-c="${esc(id)}" onclick="chatSetLock('${esc(id)}')" title="接下來都由${esc(agentNameMap[id] || id)}顧問回答">${esc(agentNameMap[id] || id)}</button>`).join('')}</span>` : '');
    const handoffHtml = (msg.suggested_advisors || []).filter(id => ADVISORS[id]).map(id =>
      `<button type="button" class="adv-handoff" data-c="${id}" data-q="${esc((history[idx - 1] || {}).content || '')}" onclick="selectAdvisor('${id}');usePromptStarter(this.dataset.q)"><img src="static/assets/advisors/${id}.webp" alt="" />這題${esc(agentNameMap[id])}顧問更熟，換他來</button>`
    ).join('');

    const citationsHtml = citationsBox(msg.citations);

    let actionFooterHtml = '';
    const ref = msg.referral || {};
    if (ref.needs_referral) {
      const qListText = (ref.prepared_questions || []).map((q, i) => `${i + 1}. ${q}`).join('\n');
      actionFooterHtml = `
        <div class="referral-card">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;flex-wrap:wrap;">
            <strong style="font-size:14px;">專業邊界提醒：建議轉介真人專家一對一把關</strong>
            <span class="badge badge-amber">已自動排入待辦</span>
          </div>
          <p style="margin:0 0 8px;">${esc(ref.reason)}</p>
          <div style="font-weight:700;margin-bottom:8px;">
            推薦窗口：<a href="${esc(ref.expert_url)}" target="_blank" rel="noopener" style="color:var(--amber);">${esc(ref.expert_name)} ↗</a>
          </div>
          <div style="background:var(--bg-surface);padding:10px 12px;border-radius:8px;border:1px solid var(--amber-border);">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
              <strong style="font-size:12.5px;">AI 已為您擬妥的諮詢提問清單：</strong>
              <button type="button" class="btn btn-secondary btn-sm" style="min-height:28px;padding:2px 10px;font-size:11.5px;" data-q="${esc(qListText)}" onclick="navigator.clipboard.writeText(this.dataset.q);showToast('已複製專家提問清單')">複製清單</button>
            </div>
            <ol style="margin:0;padding-left:18px;font-size:12.5px;">
              ${(ref.prepared_questions || []).map(q => `<li>${esc(q)}</li>`).join('')}
            </ol>
          </div>
          <div style="margin-top:10px;display:flex;justify-content:flex-end;">
            <button type="button" class="btn btn-primary btn-sm" onclick="switchWorkspacePage('todos')">前往待辦清單查看 →</button>
          </div>
        </div>
      `;
    } else if (msg.suggested_todo && !(msg.suggested_advisors || []).length) {
      const encodedTodo = encodeURIComponent(JSON.stringify(msg.suggested_todo));
      actionFooterHtml = `
        <div style="margin-top:14px;padding-top:12px;border-top:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
          <span style="font-size:12.5px;color:var(--text-secondary);">建議後續行動：<strong>${esc(msg.suggested_todo.title)}</strong></span>
          <div style="display:flex;gap:8px;">
            <button type="button" class="btn btn-emerald btn-sm" onclick="addSuggestedTodoFromChat('${encodedTodo}', this)">加到待辦清單</button>
          </div>
        </div>
      `;
    }

    return `
      <div class="msg-row assistant">
        ${advAvatar(who)}
        <div class="msg-bubble">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;flex-wrap:wrap;">
            <div style="display:flex;gap:5px;flex-wrap:wrap;">${tagsHtml}</div>
            <span style="font-size:11.5px;color:var(--text-muted);">${esc(msg.timestamp || '')}</span>
          </div>
          <div>${formatRichText(msg.content)}</div>
          ${handoffHtml}
          ${citationsHtml}
          ${actionFooterHtml}
        </div>
      </div>
    `;
  }).join('') + (wait ? '' : tdBackBar()) + (wait ? `
    <div class="msg-row user"><div class="msg-bubble">${esc(wait.q || '（照片）')}</div></div>
    <div class="msg-row assistant">
      ${advAvatar(wait.advisor)}
      <div class="msg-bubble" style="color:var(--text-muted);">${esc(ADVISORS[wait.advisor].thinking)}</div>
    </div>` : '');
}

function scrollChatToBottom() {
  const stream = document.getElementById('chatStream');
  if (stream) {
    setTimeout(() => { stream.scrollTop = stream.scrollHeight; }, 40);
  }
}

async function addSuggestedTodoFromChat(encodedJson, btnEl) {
  const payload = JSON.parse(decodeURIComponent(encodedJson));
  btnEl.disabled = true;
  const res = await fetch('api/v1/todos', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  currentUser = data.user;
  tdSel = ((data.user.todos || [])[0] || {}).id || null;
  refreshWorkspaceUI();
  showToast('已加到待辦清單');
  switchWorkspacePage('todos');
}

// ==================== PAGE 3: 待辦清單（左邊挑一件，右邊照三步驟做） ====================
let tdSel = null;          // 目前選到的待辦
const tdProof = {};        // 選好但還沒送出的檔案：{ name, type, dataUrl, reviewing, note }
const tdNarrow = window.matchMedia('(max-width: 960px)');
tdNarrow.addEventListener('change', () => { if (currentUser) renderTodosPage(); });

// 把原本很長的待辦，翻成白話的短標題和三個步驟。doc=false 代表不需要上傳證明
const TD_GUIDES = [
  [/非登不可|食品業者登錄/, { t: '辦食品業者登錄', s1: '到食藥署網站申請', link: '前往申請', s2: '上傳登錄完成的畫面' }],
  [/商標/, { t: '查店名有沒有被註冊', s1: '到智慧財產局網站查店名', link: '前往查詢', s2: '上傳查詢結果的截圖' }],
  [/標示|過敏原/, { t: '做好食品標示貼紙', s1: '看清楚標示要寫什麼', s2: '上傳貼紙的照片' }],
  [/使用執照|使用類組/, { t: '查店面能不能做餐飲', s1: '查這間店面的使用執照', s2: '上傳查到的資料' }],
  [/瓦斯|鋼瓶/, { t: '檢查瓦斯和滅火器', s1: '檢查鋼瓶日期、管線和滅火器', s2: '拍一張現場照片' }],
  [/攤販|攤位/, { t: '申請攤位許可', s1: '問市政府或夜市主辦單位怎麼申請', s2: '上傳許可或租約' }],
  [/健康檢查/, { t: '去做健康檢查', s1: '到醫院做餐飲人員健檢', s2: '上傳健檢報告' }],
  [/油煙|廢水|廚餘/, { t: '處理好油煙和廢水', s1: '決定油煙、廢水、廚餘怎麼處理', s2: '上傳設備照片或估價單' }],
  [/消防/, { t: '準備消防設備', s1: '向消防局確認要裝哪些設備', s2: '上傳設備照片或申報書' }],
  [/責任險|保險|保單/, { t: '買產品責任險', s1: '找保險公司投保', s2: '上傳保單' }],
  [/新創圓夢網.*(顧問|專家)|真人(顧問|專家)/, { t: '預約免費真人顧問', s1: '到新創圓夢網預約', link: '前往預約', doc: false, s2: '跟真人顧問談過' }],
  [/須辦理.*稅籍|稅籍登記申請|商業登記|營業登記/, { t: '辦稅籍登記', s1: '向國稅局申請登記', s2: '上傳核准的文件' }],
  [/帳冊|帳務|記帳|憑證/, { t: '準備每月記帳表', s1: '把進貨單據收在同一個地方', doc: false, s2: '記下這個月的營業額' }],
  [/合約|契約|租約/, { t: '看懂合約再簽', s1: '把合約從頭看一遍', s2: '上傳合約，AI 幫你檢查' }],
];
const TD_CAT_ADV = { '法規合規': 'legal', '財稅登記': 'tax', '成本試算': 'cost', '品牌行銷': 'marketing' };

function tdGuide(td) {
  const full = String(td.title || '').replace(/^跟進辦理：/, '');
  const adv = TD_CAT_ADV[td.category] || 'supervisor';
  // 參考網址：首頁類的通用連結沒有幫助，就不放
  let url = /^https?:\/\//.test(td.source_url || '') ? td.source_url : '';
  if (/^https?:\/\/(startup|smelearning)\.sme\.gov\.tw\/?$/.test(url) && td.category !== '轉介真人專家') url = '';
  let g;
  if (adv === 'marketing') {
    g = { t: /貼文/.test(full) ? '寫開幕前的貼文' : /預熱|冷啟動/.test(full) ? '開幕前先累積客人' : full, s1: '請行銷顧問幫你寫', ask: true, doc: false, s2: '發到你的社群' };
  } else if (adv === 'cost') {
    g = { t: /損益/.test(full) ? '確認每天要賣幾份' : full, s1: '請成本顧問幫你算', ask: true, doc: false, s2: '照算出來的數字調整' };
  } else {
    const hit = TD_GUIDES.find(([re]) => re.test(full));
    g = hit ? { ...hit[1] } : { t: full, s1: url ? '看清楚怎麼辦' : '先把這件事辦好', s2: '有收據或文件就上傳' };
  }
  if (td.source_label === '官方參考出處') g.t = full; // 自己新增的待辦，標題照使用者打的
  if (td.custom_title) g.t = full; // 使用者編輯過名稱，就照使用者改的（safari 分支新增）
  if (g.doc === undefined) g.doc = true;
  if (url && !g.ask) g.link = g.link || (/law\.|LawContent/i.test(url) ? '看規定' : '看說明');
  else g.link = '';
  const why = /諮詢室轉入|毛利率/.test(td.note || '') ? '' : (td.note || '');
  return { ...g, full, adv, url, why };
}

function tdDays(td) {
  const d = td.days_left;
  if (typeof d !== 'number') return '';
  const cls = d <= 4 ? 'hot' : d <= 7 ? 'warm' : 'cool';
  return `<span class="td-days ${cls}">${d < 0 ? '已過期' : d === 0 ? '今天' : `剩 ${d} 天`}</span>`;
}

function tdGroups() {
  const all = (currentUser && currentUser.todos) || [];
  const byDay = (a, b) => (a.days_left ?? 999) - (b.days_left ?? 999);
  return {
    doing: all.filter(t => !t.completed && t.step > 0).sort(byDay),
    todo: all.filter(t => !t.completed && !(t.step > 0)).sort(byDay),
    done: all.filter(t => t.completed).sort((a, b) => String(b.completed_at || '').localeCompare(String(a.completed_at || ''))),
  };
}

function renderTodosPage() {
  const list = document.getElementById('tdList');
  const detail = document.getElementById('tdDetail');
  if (!currentUser || !list) return;
  const g = tdGroups();
  const all = [...g.doing, ...g.todo, ...g.done];
  if (!all.some(t => t.id === tdSel)) tdSel = null;
  if (!tdSel && !tdNarrow.matches) tdSel = (g.doing[0] || g.todo[0] || {}).id || null;

  document.getElementById('tdProgText').innerHTML = `完成 <b>${g.done.length} / ${all.length}</b>`;
  document.getElementById('tdProgFill').style.width = `${all.length ? Math.round(g.done.length / all.length * 100) : 0}%`;

  // 手機版時步驟卡會被放進清單裡，重畫前先搬出來
  document.querySelector('#pageTodos .td-layout').appendChild(detail);
  const top = list.scrollTop;
  const group = (key, name, items) => items.length ? `
    <div class="td-group ${key}"><i></i>${name}</div>
    ${items.map(t => {
      const gd = tdGuide(t);
      return `<button type="button" class="td-item ${key}${t.id === tdSel ? ' on' : ''}" data-id="${esc(t.id)}" aria-pressed="${t.id === tdSel}" onclick="tdSelect(this.dataset.id)">
        ${key === 'done' ? '<span class="td-tick">✓</span>' : `<img class="td-av" data-c="${gd.adv}" src="static/assets/advisors/${gd.adv}.webp" alt="${esc(ADVISORS[gd.adv].title)}" />`}
        <span class="td-name">${esc(gd.t)}</span>${key === 'done' ? '' : tdDays(t)}
      </button>`;
    }).join('')}` : '';
  list.innerHTML = group('doing', '辦理中', g.doing) + group('todo', '還沒開始', g.todo) + group('done', '完成了', g.done)
    || '<div class="td-none">目前沒有待辦。</div>';
  list.scrollTop = top;

  renderTodoDetail();
  if (tdNarrow.matches && tdSel) {
    const el = list.querySelector('.td-item.on');
    if (el) el.after(detail);
  }
}

function renderTodoDetail() {
  const box = document.getElementById('tdDetail');
  const td = ((currentUser && currentUser.todos) || []).find(t => t.id === tdSel);
  box.hidden = !td && tdNarrow.matches && ((currentUser.todos || []).some(t => !t.completed));
  if (!td) {
    const any = (currentUser.todos || []).length;
    box.dataset.c = 'supervisor';
    box.innerHTML = `<div class="td-empty"><img src="static/assets/advisors/supervisor.webp" alt="" />
      <h2>${any ? '全部做完了！' : '還沒有待辦'}</h2>
      <p>${any ? '該辦的都辦好了，可以安心準備開店。' : '問問總顧問，他會告訴你第一步要做什麼。'}</p>
      ${any ? '<button type="button" class="td-link" onclick="window.print()">列印這份清單</button>' : `<button type="button" class="td-done" onclick="switchWorkspacePage('advisor');selectAdvisor('supervisor',true)">問總顧問</button>`}</div>`;
    return;
  }
  const g = tdGuide(td);
  const id = esc(td.id);
  const adv = ADVISORS[g.adv];
  const pf = tdProof[td.id];
  const step = td.step || 0;
  box.dataset.c = g.adv;

  const head = `
    <img class="td-hero" src="static/assets/advisors/${g.adv}.webp" alt="" />
    <h2 class="td-title">${esc(g.t)}</h2>
    ${g.why && !td.completed ? `<p class="td-why">${esc(g.why)}</p>` : ''}`;
  const more = `
    <details class="td-more"><summary>詳細說明</summary>
      <p>${esc(g.full)}</p>
      <p>${td.agency ? `主管單位：${esc(td.agency)}<br>` : ''}${td.due_date ? `期限：${esc(td.due_date)}` : ''}${td.postponed_count ? `（延後過 ${td.postponed_count} 次）` : ''}</p>
      ${g.url ? `<a href="${esc(g.url)}" target="_blank" rel="noopener">${esc(td.source_label || '官方網站')} ↗</a>` : ''}
    </details>`;

  if (td.completed) {
    box.innerHTML = `${head}
      <div class="td-finished"><span>✓</span><div><b>這件完成了</b>${td.completed_at ? `<small>${esc(td.completed_at)}</small>` : ''}</div></div>
      ${td.proof_image_preview ? `<img class="td-proof-img zoomable" src="${esc(td.proof_image_preview)}" alt="上傳的證明" />` : ''}
      ${td.proof_filename || td.proof_note ? `<p class="td-proof">${esc([td.proof_filename, td.proof_note].filter(Boolean).join('　'))}</p>` : ''}
      ${more}
      <div class="td-foot"><button type="button" onclick="undoCompleteTodo('${id}')">改回未完成</button></div>`;
    return;
  }

  const s1Done = step >= 2 || !!pf;
  const s2Done = !!pf && !pf.reviewing;
  const cls = [s1Done ? 'ok' : 'now', s2Done ? 'ok' : s1Done ? 'now' : '', s1Done && (s2Done || !g.doc) ? 'now' : ''];
  const num = i => `<span class="td-num">${cls[i] === 'ok' ? '✓' : i + 1}</span>`;

  const act1 = g.ask
    ? `<button type="button" class="td-link" onclick="tdAsk('${id}')">找${esc(adv.name)}顧問</button>`
    : g.link ? `<a class="td-link" href="${esc(g.url)}" target="_blank" rel="noopener" onclick="tdSetStep('${id}', Math.max(1, ${step}))">${esc(g.link)} ↗</a>` : '';
  const next1 = s1Done ? (pf ? '' : `<button type="button" class="td-text" onclick="tdSetStep('${id}', 1)">還沒做完</button>`)
    : `<button type="button" class="td-text" onclick="tdSetStep('${id}', 2)">這步好了 ✓</button>`;

  let act2 = '';
  if (g.doc) {
    act2 = `
      <label class="td-drop${pf ? ' has' : ''}">
        ${pf && pf.dataUrl && pf.type.startsWith('image/') ? `<img src="${pf.dataUrl}" alt="" />` : '<svg class="icon" viewBox="0 0 24 24"><path d="M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1Z"/><circle cx="12" cy="13.5" r="3.5"/></svg>'}
        <span>${pf ? esc(pf.name) : '點一下上傳照片'}${pf ? '<small>點一下可以換一張</small>' : ''}</span>
        <input type="file" accept="image/*,.pdf" onchange="tdPickFile('${id}', this)" />
      </label>
      ${pf ? `<div class="td-review">${pf.reviewing ? '<div class="td-rev-line">AI 正在幫你檢查…</div>' : tdReviewHtml(td.id)}</div>
        <input class="td-note" id="tdNote" value="${esc(pf.note || '')}" placeholder="${esc(getTodoNotePlaceholder(td.title))}" oninput="tdProof['${id}'].note=this.value" aria-label="字號或備註" />` : ''}`;
  }

  box.innerHTML = `${head}
    <ol class="td-steps">
      <li class="${cls[0]}">${num(0)}<div><b>${esc(g.s1)}</b><div class="td-acts">${act1}${next1}</div></div></li>
      <li class="${cls[1]}">${num(1)}<div><b>${esc(g.s2)}</b>${act2}</div></li>
      <li class="${cls[2]}">${num(2)}<div><button type="button" class="td-done" onclick="verifyCompleteTodo('${id}', this)">我完成了</button></div></li>
    </ol>
    ${more}
    <div class="td-foot">
      <button type="button" onclick="openRescheduleModal('${id}')">調整日期</button>
      <button type="button" onclick="openEditTodoModal('${id}')">編輯</button>
      <button type="button" onclick="tdAsk('${id}')">問${esc(adv.title.replace('試算顧問', '顧問').replace('登記顧問', '顧問').replace('合規顧問', '顧問').replace('品牌行銷', '行銷'))}</button>
    </div>`;
}

function tdSelect(id) {
  tdSel = tdNarrow.matches && tdSel === id ? null : id;
  renderTodosPage();
  const d = document.getElementById('tdDetail');
  d.scrollTop = 0;
  if (tdNarrow.matches && tdSel) document.querySelector('.td-item.on')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

async function tdSetStep(id, step) {
  const td = currentUser.todos.find(t => t.id === id);
  if (!td) return;
  td.step = step;
  renderTodosPage();
  try {
    const res = await fetch(`api/v1/todos/${encodeURIComponent(id)}/step`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ step }),
    });
    if (!res.ok) throw new Error();
  } catch (e) { showToast('進度沒有存到，請稍後再試'); }
}

// 帶著這件事去問負責的顧問
function tdAsk(id) {
  const td = currentUser.todos.find(t => t.id === id);
  const g = tdGuide(td);
  if (!(td.step > 0)) tdSetStep(id, 1);
  if (fundShowForTodo(td)) return;  // 貸款、補助的待辦：顯示有出處的步驟（safari 分支新增）
  switchWorkspacePage('advisor');
  if (!g.ask) { openTaskAsk(id, g.adv); return; } // 一般待辦：先給建議問題讓使用者點（safari 分支新增）
  selectAdvisor(g.adv);
  usePromptStarter(g.full);
  chatCur.fromTodo = id;   // 答案下面會出現「回待辦做下一步」
  handleChatSubmit();
}

// 顧問回答完，帶使用者回到原本那張待辦，停在第 2 步
function tdBackBar() {
  const id = chatCur.fromTodo;
  const last = chatCur.msgs[chatCur.msgs.length - 1];
  const td = id && ((currentUser && currentUser.todos) || []).find(t => t.id === id);
  if (!td || td.completed || !last || last.role === 'user') return '';
  return `<div class="td-back"><span>這是待辦「${esc(tdGuide(td).t)}」的第 1 步</span>
    <button type="button" class="td-back-btn" onclick="tdBackFromChat()">這步好了，回待辦做下一步 →</button></div>`;
}

function tdBackFromChat() {
  const id = chatCur.fromTodo;
  chatCur.fromTodo = null;
  const td = currentUser.todos.find(t => t.id === id);
  if (!td) return;
  switchWorkspacePage('todos');
  tdSel = id;
  if ((td.step || 0) < 2) tdSetStep(id, 2); else renderTodosPage();
  document.querySelector('#pageTodos .td-item.on')?.scrollIntoView({ block: 'nearest' });
}

async function tdPickFile(id, input) {
  const file = input.files && input.files[0];
  if (!file) return;
  if (!/^image\//.test(file.type) && !/pdf$/i.test(file.type || file.name)) { showToast('只能上傳照片或 PDF'); return; }
  if (file.size > 6 * 1024 * 1024) { showToast('檔案太大了，請選 6MB 以下的'); return; }
  let dataUrl;
  try {
    dataUrl = await new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = no; r.readAsDataURL(file); });
  } catch (e) { showToast('檔案讀不到，請再選一次'); return; }
  const type = file.type || 'application/pdf';
  const pf = tdProof[id] = { name: file.name, type, dataUrl, reviewing: true, note: (tdProof[id] || {}).note || '' };
  delete todoAiReviews[id];
  await Promise.all([tdSetStep(id, 2), tdReview(id, pf)]);
}

async function tdReview(id, pf) {
  try {
    const res = await fetch(`api/v1/todos/${encodeURIComponent(id)}/review`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ file_base64: String(pf.dataUrl).split(',')[1] || '', file_mime: pf.type, filename: pf.name, proof_note: pf.note }),
    });
    if (!res.ok) throw new Error();
    const rev = (await res.json()).review;
    if (tdProof[id] !== pf) return;
    todoAiReviews[id] = rev;
    if (rev && rev.extracted_note && !pf.note) pf.note = rev.extracted_note;
  } catch (e) {
    if (tdProof[id] !== pf) return;
    todoAiReviews[id] = null;
  }
  pf.reviewing = false;
  if (tdSel === id) renderTodosPage();
}

function tdReviewHtml(id) {
  const rev = todoAiReviews[id];
  if (!rev) return '<div class="td-rev-line">AI 這次沒有檢查到，還是可以直接按「我完成了」。</div>';
  if (rev.reviewed === false) return '<div class="td-rev-line">檔案收到了。AI 檢查還沒啟用，請自己再看一眼就好。</div>';
  const c = rev.passed ? 'ok' : rev.verdict === '憑證不符' ? 'bad' : 'warn';
  const t = rev.passed ? '✓ AI 看過了，沒問題' : c === 'bad' ? 'AI 覺得這份可能不對' : 'AI 看過了，有地方要再確認';
  return `<details class="td-rev ${c}"><summary>${t}</summary>${buildAiReviewHtml(rev)}</details>`;
}

// 組員版：AI 審閱核銷憑證（依待辦主題給不同的輸入提示）
const todoAiReviews = {};
function getTodoNotePlaceholder(title) {
  const t = title || '';
  if (/合約|租約|報價單|著作權|契約/.test(t)) return '選填：輸入合約版本或備註（上傳圖片／PDF 可先請 AI 審閱條款）';
  if (/食品業者登錄|非登不可/.test(t)) return '輸入食品業者登錄字號（如 F-123456789-00000-0）';
  if (/攤販|營業許可/.test(t)) return '輸入攤販許可證字號或攤位編號';
  if (/責任險|保險|保單/.test(t)) return '輸入保單編號或保險有效期間';
  if (/健康檢查/.test(t)) return '輸入體檢日期或醫院名稱';
  if (/消防|瓦斯|滅火/.test(t)) return '輸入鋼瓶檢驗期限或消防檢修申報日期';
  if (/標示|過敏原|價目/.test(t)) return '選填：上傳價目牌或標示樣張供 AI 檢核';
  if (/稅籍|營業登記|商業登記|統編/.test(t)) return '輸入統一編號或國稅局核准文號';
  if (/踩點|試做|損益/.test(t)) return '選填：寫下觀察或試算重點';
  return '輸入核准字號、收據編號或備註（選填）';
}
function buildAiReviewHtml(rev) {
  if (!rev) return '';
  const stateCls = rev.passed ? 'ok' : (rev.verdict === '憑證不符' ? 'danger' : 'warn');
  const badgeCls = rev.passed ? 'badge-emerald' : (rev.verdict === '憑證不符' ? 'badge-crimson' : 'badge-amber');
  const checksHtml = (rev.checks || []).map(c => `
    <div class="ai-rev-row">
      <span class="ai-rev-mark ${c.ok ? 'ok' : 'no'}">${c.ok ? '✓' : '✗'}</span>
      <div>
        <strong>${esc(c.item)}</strong>
        ${c.detail ? `<div class="ai-rev-detail">${esc(c.detail)}</div>` : ''}
      </div>
    </div>
  `).join('');
  const suggHtml = (rev.missing_suggestions || []).length ? `
    <div class="ai-rev-sugg">
      <strong>建議補充項目：</strong>
      <ul>${rev.missing_suggestions.map(s => `<li>${esc(s)}</li>`).join('')}</ul>
    </div>
  ` : '';
  return `
    <div class="ai-rev-card ${stateCls}">
      <div class="ai-rev-head">
        <span>AI 憑證審閱結果（${esc(rev.doc_kind || '憑證檢核')}）</span>
        <span class="badge ${badgeCls}">${esc(rev.verdict || '')}</span>
      </div>
      ${rev.summary ? `<div class="ai-rev-sum">${esc(rev.summary)}</div>` : ''}
      <div class="ai-rev-list">${checksHtml}</div>
      ${suggHtml}
      <div class="ai-rev-disc">${esc(rev.disclaimer || '')}</div>
    </div>
  `;
}
async function verifyCompleteTodo(todoId, btn) {
  if (btn) btn.disabled = true;
  const pf = tdProof[todoId] || {};
  try {
    const res = await fetch(`api/v1/todos/${encodeURIComponent(todoId)}/complete`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        completed: true,
        proof_filename: pf.name || '',
        proof_note: (pf.note || '').trim(),
        proof_image_preview: pf.type && pf.type.startsWith('image/') ? pf.dataUrl : '',
      }),
    });
    if (!res.ok) throw new Error();
    currentUser = (await res.json()).user;
    delete tdProof[todoId];
    tdSel = null; // 自動跳到下一件
    refreshWorkspaceUI();
    const g = tdGroups();
    const next = g.doing[0] || g.todo[0];
    showToast(next ? `完成了！下一件：${tdGuide(next).t}` : '太棒了，全部做完了！');
  } catch (e) {
    if (btn) btn.disabled = false;
    showToast('沒有存到，請再按一次');
  }
}

async function undoCompleteTodo(todoId) {
  const res = await fetch(`api/v1/todos/${todoId}/complete`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ completed: false }),
  });
  const data = await res.json();
  currentUser = data.user;
  refreshWorkspaceUI();
}

async function snoozeTodo3Days(todoId) {
  const res = await fetch(`api/v1/todos/${todoId}/postpone`, { method: 'POST' });
  const data = await res.json();
  currentUser = data.user;
  refreshWorkspaceUI();
  showToast('已延後 3 天');
}

// ==================== 創業貸款與補助（safari 分支新增）====================
// 依教授建議：明確行動之後，給「能拿到錢的資源」，並讓使用者能評估：適用條件、額度、門檻、通過率。
// 資料是 2026/12/12 從官方法規與公開報導整理；每張卡片都附出處，申請前請以主管機關最新公告為準。
const FUND_CHECKED = '2026/12/12';
const FUND_PROGRAMS = [
  {
    id: 'tpe-grant', kind: 'grant', name: '臺北市產業發展創業補助', agency: '臺北市政府產業發展局', scope: '臺北市',
    amount: '每案最高 100 萬元；計畫總經費未滿 200 萬元時，最多補助總經費的 50%',
    perk: '是補助，不用還。核准後先撥 50%，結案審查通過後再撥剩下的',
    focus: { t: '計畫要以技術、服務、產品或內容的「創新」為核心，並寫出市場營運目標。一般小吃店如果沒有創新的地方，很難拿到。', src: 2 },
    when: { t: '官網目前沒有公告固定的收件梯次，是分批審查（最近一次審議是 115/11/20）。不管什麼時候送件，都要在登記後 1 年內。送件前請先看官網最新消息。', src: 1 },
    needRegistered: true, age: null, course: '', yearsMax: null, grantDeadline: true,
    extra: ['這個創業計畫沒拿過其他政府單位的補助', '計畫期程 8 個月到 1 年 6 個月', '要出席簡報審查；申請日起 1 年內最多申請 2 次'],
    steps: [
      { t: '在臺北市完成公司或商業登記。從登記的隔天起算，1 年內要提出申請。', src: 0 },
      { t: '準備文件：申請書、創業補助計畫書及電子檔、登記證明、最近一期員工勞保證明。可以線上申請，就不用送紙本。', src: 0 },
      { t: '計畫開始執行的日期，不能早於申請日的 3 個月前。', src: 0 },
      { t: '產業局 30 天內提出初審意見（文件不齊從補正完成起算），再送審議委員會；要出席簡報審查。', src: 0 },
      { t: '核准後 30 天內請領第一期款（補助款的 50%）；結案時要附會計師查核報告，審查通過後撥第二期。', src: 0 },
    ],
    rate: { t: '官方沒有公布申請件數，算不出通過率' },
    peer: '近 5 年餐飲業得獎 5 件，詳見下方「同業搶補助的情況」。',
    phone: '',
    sources: [{ label: '臺北市產業發展創業補助申請須知', url: 'https://laws.gov.taipei/law/LawSearch/LawExport/FL077635?type=0' },
      { label: '臺北市產業發展獎勵補助計畫官網（最新消息）', url: 'https://www.industry-incentive.taipei' },
      { label: '官網：創業補助說明', url: 'https://www.industry-incentive.taipei/about/3' }],
  },
  {
    id: 'moea-youth', name: '青年創業貸款', agency: '經濟部中小及新創企業署', scope: '全國',
    amount: '依用途不同，最高可到 1,200 萬元（買設備、裝修等資本性支出）',
    perk: '利率是郵局 2 年期定存機動利率加 0.575%；150 萬元以下可以用申請表申請，不必寫計畫書',
    needRegistered: true, age: [18, 45], course: '3 年內上過政府認可的創業課程 20 小時（或 2 學分）', yearsMax: 8,
    extra: ['負責人等自然人出資要占實收資本 20% 以上', '審核通常 7 天到 1 個月；常見沒過的原因：信用不好、計畫書不完整'],
    steps: [
      { t: '先完成公司或商業登記。籌備階段還不能申請。', src: 1 },
      { t: '上完政府認可的創業課程 20 小時（或 2 學分），保留證明。', src: 0 },
      { t: '向承貸銀行提出申請；150 萬元以下可以用申請表申請，不必寫計畫書。', src: 0 },
      { t: '等銀行審核，通常 7 天到 1 個月。常見沒過的原因：信用不好、計畫書不完整、繳稅紀錄不足。', src: 1 },
    ],
    phone: '0800-589-168',
    peer: '官方只公布工業、農業、服務業的總數，看不出有幾家餐飲店借過。',
    sources: [
      { label: '新創圓夢網：青年創業貸款', url: 'https://startup.sme.gov.tw/home/modules/funding/detail/?sId=15' },
      { label: '新創圓夢網：籌備中能不能申請', url: 'https://startup.sme.gov.tw/home/modules/infopack/detail/?sId=105' },
    ],
  },
  {
    id: 'mol-phoenix', name: '微型創業鳳凰貸款', agency: '勞動部勞動力發展署', scope: '全國',
    amount: '最高 200 萬元，最長 7 年',
    perk: '前 2 年利息由勞動部補貼；免保證人、免擔保品',
    needRegistered: true, who: 'phoenix', course: '3 年內上過創業研習課程（約 18 小時），並接受創業諮詢輔導', yearsMax: 5,
    extra: ['員工（不含負責人）未滿 5 人', '適合：女性（成年至 65 歲）、45 到 65 歲的男性、或設籍離島的人'],
    steps: [
      { t: '完成公司、商業或稅籍登記（未超過 5 年）。', src: 1 },
      { t: '上完創業研習課程，並接受創業諮詢輔導。', src: 1 },
      { t: '準備文件：創業計畫及貸款申請書、切結書、身分證影本、稅籍登記證明、課程證明、3 個月內的聯徵信用報告。', src: 1 },
      { t: '送件給勞動部審查；通過後，3 個月內到申請時選定的銀行辦理貸款。', src: 1 },
    ],
    phone: '0800-092-957',
    sources: [{ label: '微型創業鳳凰網', url: 'https://beboss.wda.gov.tw/' },
      { label: '股感知識庫：鳳凰貸款申辦文件與流程（整理自官網）', url: 'https://www.stockfeel.com.tw/創業-貸款-微型創業鳳凰/' }],
  },
  {
    id: 'tpe-youth', name: '臺北市青年創業融資貸款', agency: '臺北市政府青年局', scope: '臺北市',
    amount: '一般最高 200 萬元；成立未滿 1 年另有創業準備金最高 100 萬元',
    perk: '貸款期間的利息由臺北市政府全額補貼',
    needRegistered: true, age: [18, 45], course: '3 年內上過政府辦的創業或經營管理課程 20 小時', yearsMax: 5,
    extra: ['代表人要設籍臺北市 1 年以上', '公司或商號要登記在臺北市'],
    steps: [
      { t: '完成公司、商業或有限合夥登記（登記在臺北市、未滿 5 年）。', src: 0 },
      { t: '3 年內上過政府辦的創業或經營管理課程 20 小時。', src: 0 },
      { t: '向臺北市政府青年局送件；文件不齊會被通知限期補正。', src: 0 },
      { t: '申請 120 萬元以下可以不用開審查小組會議，由青年局依銀行意見審查；核定後 3 個月內要到銀行辦理。', src: 0 },
    ],
    phone: '',
    rate: { t: '累計到 115 年 7 月：申請 3,258 件、核准 2,720 件，約 83%（所有行業合計，不是單一年度）', src: 1 },
    peer: '官方只公布總件數，看不出有幾家餐飲店借過。',
    sources: [{ label: '臺北市青年創業融資貸款實施要點（115/1/1 起）', url: 'https://laws.gov.taipei/law/LawSearch/LawExport/FL058658?type=0' },
      { label: '政府資料開放平臺：臺北市青年創業融資貸款', url: 'https://data.gov.tw/dataset/121537' }],
  },
  {
    id: 'ntpc-youth', name: '新北市創新創業信用保證融資貸款', agency: '新北市政府青年局', scope: '新北市',
    amount: '最高 200 萬元',
    perk: '依 114 年報導，前 5 年利息全額補貼（申請前請向青年局確認最新規定）',
    needRegistered: true, age: null, course: '', yearsMax: null,
    extra: ['詳細資格以新北市青年局公告為準'],
    phone: '',
    sources: [{ label: '新聞：新北青創貸款 5 年利息全額補貼（114/1）', url: 'https://today.line.me/tw/v3/article/oqQ9VQq' }],
  },
  {
    id: 'hsc-youth', name: '新竹市「竹挺利」青創貸款利息補貼', agency: '新竹市政府青年發展中心', scope: '新竹市',
    amount: '貸款最高 200 萬元的利息補貼（搭配經濟部青年創業貸款）',
    perk: '最高 2.5% 的利息由市府補貼，最長 2 年',
    needRegistered: true, age: [18, 45], course: '', yearsMax: null,
    extra: ['要設籍新竹市，並先申請到經濟部青年創業貸款'],
    phone: '',
    sources: [{ label: '工商時報：竹挺利 2026 年續辦', url: 'https://www.ctee.com.tw/news/20260115701615-430301' }],
  },
];

// 問卷答案依帳號分開存，同一台電腦切換帳號時不會看到別人的答案
function fundKey() { return 'fundCheck_' + ((currentUser && currentUser.email) || ''); }
function fundLoad() {
  try { return JSON.parse(localStorage.getItem(fundKey()) || '{}'); } catch (e) { return {}; }
}
function fundSave(v) {
  try { localStorage.setItem(fundKey(), JSON.stringify(v)); } catch (e) { /* 存不了就算了 */ }
}

function fundDefaultRegistered() {
  const st = String((currentUser && currentUser.profile && currentUser.profile.stage) || '');
  if (/營運|已開|開業|已經開/.test(st)) return 'yes';
  if (/想法|籌備|還沒|準備/.test(st)) return 'no';
  return '';
}

// 臺北市創業補助：「新投資創立登記之次日起一年內」提出申請
function fundGrantDeadline(regDate) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(regDate || '');
  if (!m) return null;
  const d = new Date(+m[1] + 1, +m[2] - 1, +m[3]);
  const today = new Date(); today.setHours(0, 0, 0, 0);
  return { date: d, label: `${d.getFullYear()}/${d.getMonth() + 1}/${d.getDate()}`, days: Math.round((d - today) / 86400000) };
}

function fundYearsSince(regDate) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(regDate || '');
  if (!m) return null;
  return (Date.now() - new Date(+m[1], +m[2] - 1, +m[3])) / (365.25 * 86400000);
}

// 回傳每個條件：ok / no / ask（還不知道）
function fundEvaluate(p, me) {
  const city = String((currentUser && currentUser.profile && currentUser.profile.city) || '').replace('台', '臺');
  const age = Number(me.age) || 0;
  const rows = [];
  if (p.scope !== '全國') rows.push({ s: city ? (city === p.scope ? 'ok' : 'no') : 'ask', t: `要在${p.scope}創業` });
  if (p.age) rows.push({ s: age ? (age >= p.age[0] && age <= p.age[1] ? 'ok' : 'no') : 'ask', t: `負責人 ${p.age[0]}～${p.age[1]} 歲` });
  if (p.who === 'phoenix') {
    let s = 'ask';
    if (age && me.gender) s = (me.gender === 'f' && age >= 18 && age <= 65) || (age >= 45 && age <= 65) ? 'ok' : 'no';
    else if (age >= 45 && age <= 65) s = 'ok';
    rows.push({ s, t: '女性（成年至 65 歲）或 45～65 歲（離島居民另有規定）' });
  }
  if (p.needRegistered) {
    let s = me.registered === 'yes' ? 'ok' : me.registered === 'no' ? 'wait' : 'ask';
    const yrs = me.registered === 'yes' ? fundYearsSince(me.regDate) : null;
    if (p.yearsMax && yrs != null && yrs >= p.yearsMax) s = 'no';
    rows.push({ s, t: '要先完成公司或商業登記' + (p.yearsMax ? `，而且成立未滿 ${p.yearsMax} 年` : '') });
  }
  if (p.grantDeadline) {
    const dl = me.registered === 'yes' ? fundGrantDeadline(me.regDate) : null;
    if (me.registered === 'no') rows.push({ s: 'wait', t: '登記的隔天起 1 年內要申請，登記完別拖' });
    else if (!dl) rows.push({ s: 'ask', t: '登記的隔天起 1 年內要申請（填上登記日期，幫你算期限）' });
    else if (dl.days < 0) rows.push({ s: 'no', t: `已經超過申請期限（${dl.label}）` });
    else rows.push({ s: dl.days <= 60 ? 'hot' : 'ok', t: `申請期限 ${dl.label}，還剩 ${dl.days} 天` });
  }
  if (p.course) rows.push({ s: 'todo', t: p.course });
  return rows;
}

function fundStatus(rows) {
  if (rows.some(r => r.s === 'no')) return { cls: 'no', tag: '目前不符合' };
  if (rows.some(r => r.s === 'ask')) return { cls: 'ask', tag: '填完上面就知道' };
  if (rows.some(r => r.s === 'wait')) return { cls: 'wait', tag: '登記完就能申請' };
  return { cls: 'ok', tag: '可能符合' };
}

function renderFundBox() {
  const box = document.getElementById('fundBox');
  if (!box) return;
  const me = Object.assign({ registered: fundDefaultRegistered() }, fundLoad());
  const city = String((currentUser && currentUser.profile && currentUser.profile.city) || '').replace('台', '臺');
  const list = FUND_PROGRAMS.filter(p => p.scope === '全國' || !city || p.scope === city);
  const others = FUND_PROGRAMS.filter(p => !list.includes(p)).map(p => p.scope);
  const icon = { ok: '✓', no: '✕', ask: '？', wait: '…', todo: '□', hot: '!' };
  const cards = list.map(p => {
    const rows = fundEvaluate(p, me);
    const st = fundStatus(rows);
    const links = p.sources.map(x => `<a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.label)} ↗</a>`).join('　');
    return `
      <div class="fd-card st-${st.cls}" id="fd-${esc(p.id)}">
        <div class="fd-top"><span class="fd-tag">${st.tag}</span>${p.kind === 'grant' ? '<span class="fd-kind">補助・不用還</span>' : '<span class="fd-kind loan">貸款・要還</span>'}<span class="fd-scope">${esc(p.scope)}</span></div>
        <div class="fd-name">${esc(p.name)}</div>
        <div class="fd-agency">${esc(p.agency)}${p.phone ? `・諮詢專線 ${esc(p.phone)}` : ''}</div>
        <div class="fd-amount"><b>額度</b>${esc(p.amount)}</div>
        <div class="fd-perk"><b>優惠</b>${esc(p.perk)}</div>
        ${['focus', 'when'].filter(k => p[k]).map(k => `<div class="fd-rate fd-${k}"><b>${k === 'focus' ? '重點' : '時間'}</b>${esc(p[k].t)} <a class="fd-cite" href="${esc(p.sources[p[k].src].url)}" target="_blank" rel="noopener">［出處］</a></div>`).join('')}
        <ul class="fd-rows">${rows.map(r => `<li class="r-${r.s}"><span>${icon[r.s]}</span>${esc(r.t)}</li>`).join('')}
          ${p.extra.map(t => `<li class="r-info"><span>・</span>${esc(t)}</li>`).join('')}</ul>
        <div class="fd-rate"><b>通過率</b>${p.rate ? `${esc(p.rate.t)}${p.rate.src != null ? ` <a class="fd-cite" href="${esc(p.sources[p.rate.src].url)}" target="_blank" rel="noopener">［出處］</a>` : ''}` : '官方未公布'}</div>
        ${p.peer ? `<div class="fd-rate"><b>同業</b>${esc(p.peer)}</div>` : ''}
        <div class="fd-actions">
          <button type="button" class="smp-btn" onclick="fundAddTodo('${esc(p.id)}')">加到待辦：準備申請</button>
          <button type="button" class="smp-btn" onclick="fundToggleSteps('${esc(p.id)}')">${fundOpen.has(p.id) ? '收起申請步驟' : '怎麼申請'}</button>
        </div>
        ${fundOpen.has(p.id) ? fundStepsHtml(p) : ''}
        <div class="fd-src">出處：${links}</div>
      </div>`;
  }).join('');
  box.innerHTML = `
    <div class="fd-intro">回答幾個問題，我幫你看哪些補助和貸款可能符合。答案只存在這台電腦的瀏覽器。</div>
    <div class="fd-form">
      <label>負責人年齡<input type="number" min="15" max="99" value="${esc(me.age || '')}" onchange="fundSet('age', this.value)" placeholder="例如 28" /></label>
      <label>性別<select onchange="fundSet('gender', this.value)">
        <option value="" ${!me.gender ? 'selected' : ''}>不想說</option>
        <option value="f" ${me.gender === 'f' ? 'selected' : ''}>女性</option>
        <option value="m" ${me.gender === 'm' ? 'selected' : ''}>男性</option></select></label>
      <label>已經完成公司或商業登記了嗎？<select onchange="fundSet('registered', this.value)">
        <option value="" ${!me.registered ? 'selected' : ''}>不確定</option>
        <option value="yes" ${me.registered === 'yes' ? 'selected' : ''}>已經登記</option>
        <option value="no" ${me.registered === 'no' ? 'selected' : ''}>還沒</option></select></label>
      ${me.registered === 'yes' ? `<label>登記日期（核准設立那天）<input type="date" value="${esc(me.regDate || '')}" onchange="fundSet('regDate', this.value)" /></label>` : ''}
    </div>
    ${me.registered === 'no' ? `<div class="fd-warn">這些補助和貸款都要<b>先完成公司或商業登記</b>才能申請，籌備中還不行。可以先把創業課程上完、把計畫書寫好，登記後就能馬上送件。${list.some(p => p.grantDeadline) ? '臺北市創業補助要在<b>登記後 1 年內</b>申請，登記完別拖。' : ''}</div>` : ''}
    ${fundCourseHtml(list)}
    <div class="fd-grid">${cards}</div>
    <div class="fd-loan-note">貸款主要看你自己的信用和還款能力，不是跟同業搶名額，所以前面有多少同業借過，不太影響你借不借得到。<b>要跟同業搶的是「補助」</b>（有預算、要評審），請看下面。</div>
    ${fundPeerHtml(city)}
    <div class="fd-foot">資料整理日期：${FUND_CHECKED}。額度和資格常常調整，申請前請以主管機關最新公告為準。${others.length ? `其他縣市（${esc(others.join('、'))}）也有自己的方案，可以問總顧問。` : ''}不確定自己適合哪一個，可以打<b>新創圓夢網免費諮詢 0800-589-168</b>。</div>`;
}

// 共同的第一步：多數創業貸款都要求先上過創業課程，籌備中、還不能申請的人現在就能做
function fundCourseHtml(list) {
  const need = list.filter(p => p.course);
  if (!need.length) return '';
  const names = need.map(p => `<li><b>${esc(p.name)}</b>：${esc(p.course)}</li>`).join('');
  return `
    <div class="fd-course" id="fdCourse">
      <div class="fd-course-title">不管申請哪一個貸款，都可以先上創業課程</div>
      <div class="fd-course-sub">下面的貸款都要求上過課，還在籌備、還不能申請的人，現在就能先做這件事：</div>
      <ul>${names}</ul>
      <div class="fd-course-sub">各方案要求的時數和認可的單位不完全一樣，報名前請先確認這堂課有沒有被你要申請的方案認可。課程可以在
        <a href="https://startup.sme.gov.tw/" target="_blank" rel="noopener">新創圓夢網 ↗</a>、
        <a href="https://beboss.wda.gov.tw/" target="_blank" rel="noopener">微型創業鳳凰網 ↗</a>找。</div>
      <div class="fd-actions"><button type="button" class="smp-btn" onclick="fundAddCourseTodo()">加到待辦：先上創業課程</button></div>
    </div>`;
}

async function fundAddCourseTodo() {
  const title = '上創業課程：確認要申請的貸款認可哪些課程，報名並保留上課證明';
  if (((currentUser && currentUser.todos) || []).some(t => t.title === title)) { showToast('這件已經在待辦清單裡了'); return; }
  const res = await fetch('api/v1/todos', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title, category: '總顧問建議', agency: '經濟部中小及新創企業署／勞動部勞動力發展署', due_days: 30,
      source_url: 'https://startup.sme.gov.tw/', source_label: '新創圓夢網',
      note: '青年創業貸款、微型創業鳳凰貸款、臺北市青年創業融資貸款都要求申請前上過創業課程，各方案時數和認可單位不同。' }),
  });
  const data = await res.json().catch(() => ({}));
  if (data.user) { currentUser = data.user; refreshWorkspaceUI(); showToast('已加到待辦清單，期限先抓 30 天，可以再調整'); }
  else showToast('沒有加成功，請再試一次');
}

let fundTimer = null;
function fundSet(key, val) {
  const me = fundLoad();
  me[key] = val;
  fundSave(me);
  clearTimeout(fundTimer);
  fundTimer = setTimeout(renderFundBox, 0);  // 年齡在輸入完、離開欄位時才更新，打字時游標不會跑掉
}

async function fundAddTodo(id) {
  const p = FUND_PROGRAMS.find(x => x.id === id);
  if (!p) return;
  let title = `準備申請「${p.name}」：確認資格、上完創業課程、備齊文件`;
  let dueDays = 30;
  let note = `${p.amount}。${p.perk}。申請前請以主管機關最新公告為準。`;
  if (p.grantDeadline) {
    const dl = fundLoad().registered === 'yes' ? fundGrantDeadline(fundLoad().regDate) : null;
    if (dl && dl.days < 0) { showToast(`已經超過申請期限（${dl.label}），沒辦法申請了`); return; }
    title = `送出「${p.name}」申請：寫好計畫書、備齊文件`;
    if (dl) { title += `（期限 ${dl.label}）`; dueDays = Math.max(0, dl.days - 14); }  // 提早 2 週，留時間補文件
    note = `申請須知規定：登記的隔天起 1 年內要提出申請，過了就不能申請。${dl ? '待辦期限抓在截止日前 2 週。' : '填上登記日期，可以算出確切期限。'}${p.amount}。`;
  }
  if (((currentUser && currentUser.todos) || []).some(t => t.title === title)) { showToast('這件已經在待辦清單裡了'); return; }
  const res = await fetch('api/v1/todos', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title, category: '總顧問建議', agency: p.agency, due_days: dueDays,
      source_url: p.sources[0].url, source_label: p.sources[0].label, note }),
  });
  const data = await res.json().catch(() => ({}));
  if (data.user) { currentUser = data.user; refreshWorkspaceUI(); showToast(p.grantDeadline ? '已加到待辦清單，這件有申請期限，不能往後延' : '已加到待辦清單，期限先抓 30 天，可以再調整'); }
  else showToast('沒有加成功，請再試一次');
}

// 從貸款、補助卡片加進來的待辦：問問題時不交給 AI（示範模式會答非所問，真的 AI 也可能講錯數字），
// 直接打開第 1 關，展開那張卡片整理好、每一步都有出處的申請步驟
function fundTodoTarget(t) {
  const title = (t && t.title) || '';
  if (/^上創業課程/.test(title)) return { el: 'fdCourse' };
  const p = FUND_PROGRAMS.find(x => title.includes(`「${x.name}」`));
  return p ? { el: 'fd-' + p.id, id: p.id } : null;
}

function fundShowForTodo(t) {
  const target = fundTodoTarget(t);
  if (!target) return false;
  if (target.id) fundOpen.add(target.id);
  switchWorkspacePage('dashboard');
  openStagePanel(1);
  setTimeout(() => {
    const el = document.getElementById(target.el);
    if (!el) return;
    el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    el.classList.add('fd-flash');
    setTimeout(() => el.classList.remove('fd-flash'), 2400);
  }, 80);
  showToast('這件依官方資料整理，直接顯示申請步驟和出處');
  return true;
}

// 申請步驟：只顯示從官方要點或出處整理的固定內容，不交給 AI 回答，避免講錯數字或流程
const fundOpen = new Set();

function fundToggleSteps(id) {
  if (fundOpen.has(id)) fundOpen.delete(id); else fundOpen.add(id);
  renderFundBox();
}

function fundStepsHtml(p) {
  if (!p.steps || !p.steps.length) {
    const src = p.sources[0];
    return `<div class="fd-steps"><div class="fd-steps-title">申請步驟</div>
      <div class="fd-none">我們還沒有這個方案完整、可靠的申請流程資料，所以不提供步驟，以免講錯。請直接看
      <a href="${esc(src.url)}" target="_blank" rel="noopener">${esc(src.label)} ↗</a>，或打新創圓夢網免費諮詢 0800-589-168。</div></div>`;
  }
  return `<div class="fd-steps"><div class="fd-steps-title">申請步驟</div><ol>${p.steps.map(st => {
    const src = p.sources[st.src] || p.sources[0];
    return `<li>${esc(st.t)} <a class="fd-cite" href="${esc(src.url)}" target="_blank" rel="noopener" title="${esc(src.label)}">［出處］</a></li>`;
  }).join('')}</ol><div class="fd-none">以上整理自出處，實際流程以主辦單位最新公告為準。</div></div>`;
}

// ==================== 同業搶補助（safari 分支新增）====================
// 教授建議：看看同產業的人是不是已經很多人拿到補助了。
// 資料：臺北市產業發展局「臺北市產業發展獎勵補助計畫獲獎勵補助廠商基本資料」（政府資料開放平臺 121519），
// 2026/12/12 下載，只取「領域＝創業補助」且「產業類別-大類＝住宿及餐飲業」的得獎案；名單只有得獎的，沒有申請沒過的。
// 這裡不做任何推測：只列官方名單上的數字和計畫名稱，不判斷哪一家跟使用者是同一類。
const PEER_FETCHED = '2026/12/12';
// 每年：[創業補助得獎總件數, 其中住宿及餐飲業件數]
const PEER_BY_YEAR = { 104: [50, 2], 105: [78, 3], 106: [87, 2], 107: [100, 5], 108: [106, 6], 109: [94, 2],
  110: [67, 1], 111: [56, 2], 112: [40, 0], 113: [50, 2], 114: [38, 0] };
const PEER_FOOD = [
  [114, null], [113, '健康餐聚企業社', '樂齡健康餐盒品牌建置與適老化服務創業計畫', '北投區', 1000000],
  [113, '二拾五小時國際有限公司', '「Creaminal」餐飲品牌企劃暨通路服務創業計畫', '大同區', 1000000],
  [111, '九日風股份有限公司', '可可產業創新體驗及在地商圈創生— Bean to Bar精品巧克力品牌概念店及巧克力多元教育體驗創業計畫', '大安區', 800000],
  [111, '一口覓食股份有限公司', '循環餐盒環保外送｜打造永續健康新日常創業計畫', '大安區', 800000],
  [110, '腹飛雲廚股份有限公司', 'foodfab－雲端廚房餐飲品牌代工服務創業計畫', '大安區', 1000000],
  [109, '微迷野林角有限公司', '微迷野林生態咖啡館與多樣性生物共享空間創業計畫', '大安區', 750000],
  [109, '愛米菜餐飲股份有限公司', '愛米菜新蔬食實驗所創業計畫', '信義區', 1000000],
  [108, '巴柏雅斯國際有限公司', 'BABOARMS－珍珠手作自動化茶飲服務創業計畫', '信義區', 700000],
  [108, '人生好難有限公司', '陪伴憂鬱者回到社會之咖啡餐酒書屋創業計畫', '中正區', 900000],
  [108, '李記甜品國際有限公司', '李記甜品CLEAN LABEL潔淨標章食安工程創業計畫', '內湖區', 800000],
  [108, '純淨餐飲有限公司', '純淨食代低溫烹調健康飲食推廣創業計畫', '松山區', 1000000],
  [108, '千綾餐飲管理顧問有限公司', '無礙就業小額創業－「千千的虎掌燒」創業計畫', '中山區', 993000],
  [108, '一日三餐健康飲食股份有限公司', '酮版生酮飲食創業計畫', '信義區', 1000000],
  [107, '熙堂有限公司', '熙堂-新飲品理念文化推廣創業計畫', '南港區', 550000],
  [107, '合食餐飲顧問股份有限公司', '不要對我尖叫，日常茶間，文化品牌創業計畫', '中山區', 800000],
  [107, '晨星樂廚股份有限公司', 'CookInn文化體驗廚房服務創業計畫', '大安區', 1000000],
  [107, '好苑股份有限公司', '天母社區營造導向生活美學知識服務創業計畫', '士林區', 850000],
  [107, '伊凡股份有限公司', 'Loheat樂活健康飲食創業計畫', '中山區', 650000],
  [106, '皮嘎和龐達有限公司', '皮嘎和龐達故事咖啡館創業計畫', '大同區', 800000],
  [106, '優雪食尚樂活股份有限公司', '優雪食尚樂活Uchef- Meal Kit to Lifestyle創業計畫', '大安區', 900000],
  [105, '森禾邑食品有限公司', '龐大麵包市場新商機—無麩質全穀窯烤麵包創業計畫', '大安區', 500000],
  [105, '蕾可有限公司', '德滿芬專門店滿分創業計畫', '中山區', 800000],
  [105, '?升有限公司', 'Fun Caf?親子餐廳創業計畫', '中正區', 800000],  // 「?」是官方 CSV 原本就無法顯示的字，照原樣保留
  [104, '三白簞食實業社', '三白簞食之日本傳統美食推廣創業計畫', '松山區', 400000],
  [104, '樂樂易素工作坊', '台灣農產品與特色義式蔬食料理推廣創業計畫', '中山區', 500000],
].filter(r => r[1]);
const PEER_SOURCES = [
  { label: '政府資料開放平臺：臺北市產業發展獎勵補助計畫獲獎勵補助廠商基本資料', url: 'https://data.gov.tw/dataset/121519' },
  { label: '臺北市產業發展創業補助申請須知', url: 'https://laws.gov.taipei/law/LawSearch/LawExport/FL077635?type=0' },
  { label: '臺北市產業發展獎勵補助計畫官網', url: 'https://www.industry-incentive.taipei' },
];
let peerShowAll = false;

function peerToggle() { peerShowAll = !peerShowAll; renderFundBox(); }

function fundPeerHtml(city) {
  const recent = [110, 111, 112, 113, 114];
  const tot = recent.reduce((a, y) => a + PEER_BY_YEAR[y][0], 0);
  const food = recent.reduce((a, y) => a + PEER_BY_YEAR[y][1], 0);
  const max = Math.max(...Object.values(PEER_BY_YEAR).map(v => v[0]));
  const bars = Object.keys(PEER_BY_YEAR).map(y => {
    const [all, f] = PEER_BY_YEAR[y];
    return `<div class="pr-bar" title="${y} 年：創業補助 ${all} 件，餐飲 ${f} 件">
      <div class="pr-col"><i style="height:${Math.round(all / max * 100)}%"></i><b style="height:${Math.round(f / max * 100)}%"></b></div>
      <span class="pr-n">${f}/${all}</span><span class="pr-y">${y}</span></div>`;
  }).join('');
  const rows = PEER_FOOD.filter(r => peerShowAll || r[0] >= 110);
  const list = rows.map(r => `<li><span class="pr-yr">${r[0]} 年</span><span class="pr-plan">${esc(r[2])}</span>
    <span class="pr-meta">${esc(r[1])}・${esc(r[3])}・核定 ${(r[4] / 10000).toLocaleString()} 萬元</span></li>`).join('');
  const older = PEER_FOOD.length - PEER_FOOD.filter(r => r[0] >= 110).length;
  const links = PEER_SOURCES.map(x => `<a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.label)} ↗</a>`).join('　');
  const notTpe = city && city !== '臺北市';
  return `
    <div class="pr-box">
      <div class="pr-title">同業搶補助的情況：臺北市創業補助（最高 100 萬元）</div>
      ${notTpe ? `<div class="fd-warn">你的縣市（${esc(city)}）我們沒有找到公開的得獎名單。臺北市的名單可以當參考，但臺北市的補助只限登記在臺北市的店。</div>` : ''}
      <div class="pr-sum">近 5 年（110～114 年）臺北市創業補助共 <b>${tot}</b> 件，其中產業類別是「住宿及餐飲業」的只有 <b>${food}</b> 件。</div>
      <div class="pr-chart">${bars}</div>
      <div class="pr-legend"><span><i></i>全部得獎</span><span><b></b>住宿及餐飲業</span>（數字＝餐飲／全部）</div>
      <div class="pr-read"><b>怎麼看</b>
        <ul>
          <li>餐飲同業拿到的件數很少，所以跟同業搶的不多；但也表示得獎的大多不是一般餐飲店。官網寫明創業計畫要以技術、服務、產品或內容的創新為核心。</li>
          <li>這份名單<b>只有得獎的</b>，沒有「申請了但沒過」的件數，所以算不出餐飲業的通過率。</li>
          <li>下面是餐飲業得獎的計畫名稱，可以看看別人怎麼寫，想想你的店有什麼不一樣。</li>
        </ul></div>
      <ul class="pr-list">${list}</ul>
      ${older ? `<button type="button" class="smp-btn" onclick="peerToggle()">${peerShowAll ? '只看近 5 年' : `看更早的（104～109 年，${older} 件）`}</button>` : ''}
      <div class="pr-cond">申請條件（摘自申請須知）：要在臺北市完成公司或商業登記、新創立登記的隔天起 1 年內申請，而且這個計畫沒拿過其他政府補助。</div>
      <div class="fd-src">資料下載日期：${PEER_FETCHED}，名單最新到 114 年；產業類別由臺北市產業發展局分類，「住宿及餐飲業」也包含旅館；名稱裡的「?」是官方資料原本就無法顯示的字。出處：${links}</div>
    </div>`;
}

// ==================== 競爭雷達（safari 分支新增）====================
// 在「找地點」這一關輸入路名，用營業登記資料算出同類店有幾家、跟同區比算多還是少，
// 並依競爭程度建議：換地點（同區熱鬧但同類少的街）、做出差異、換客群。
let compLast = null;   // 最近一次的結果，關卡面板重畫時不用重查
let compBusy = false;

const COMP_LEVEL = {
  high:    { cls: 'high', tag: '競爭激烈', say: '這條街的同類店，比同一區大部分的街都多。' },
  busy:    { cls: 'busy', tag: '熱鬧但擁擠', say: '同類店很多，但這條街本身就很熱鬧，同類的比例其實不算高。人多、對手也多。' },
  mid:     { cls: 'mid',  tag: '競爭中等', say: '同類店的數量跟同區平均差不多。' },
  low:     { cls: 'low',  tag: '競爭較少', say: '同類店比同區平均少。' },
  none:    { cls: 'none', tag: '還沒有同類店', say: '這條街還沒有登記的同類店。' },
  unknown: { cls: 'none', tag: '只看得到總數', say: '還不確定你要賣什麼，先列出這條街的餐飲店總數。補上你的品項，就能比較同類店。' },
};

function compSavedRoad() {
  try { return localStorage.getItem('crRoad_' + ((currentUser && currentUser.email) || '')) || ''; } catch (e) { return ''; }
}

function renderCompRadar() {
  const box = document.getElementById('compRadar');
  if (!box) return;
  const road = compLast && compLast.road ? compLast.road : compSavedRoad();
  box.innerHTML = `
    <div class="cr-box">
      <form class="cr-form" onsubmit="compSubmit(event)">
        <input id="crRoad" value="${esc(road)}" placeholder="輸入路名或地標，例如：師大路、政治大學" aria-label="路名或地標" />
        <button type="submit" class="smp-btn primary" ${compBusy ? 'disabled' : ''}>${compBusy ? '查詢中…' : '查競爭'}</button>
      </form>
      <div class="cr-hint">${compBusy ? '查詢中…輸入地標的話，要找出附近的路，大約需要 10～20 秒，請稍等。' : '用政府營業登記資料，算這條街（或地標附近 500 公尺內的路）有幾家跟你同類的店，再跟同一區其他街比較。'}</div>
      <div id="crResult">${compLast ? compResultHtml(compLast) : ''}</div>
    </div>`;
}

async function compSubmit(e) {
  if (e) e.preventDefault();
  const road = document.getElementById('crRoad').value.trim();
  if (!road || compBusy) return;
  try { localStorage.setItem('crRoad_' + ((currentUser && currentUser.email) || ''), road); } catch (err) { /* 瀏覽器不給存就算了 */ }
  compBusy = true; renderCompRadar();
  try {
    const res = await fetch('api/v1/competition', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ road }),
    });
    compLast = await res.json().catch(() => null);
    if (!res.ok || !compLast) compLast = { ok: false, message: '查詢時出了點問題，請稍後再試，或直接輸入路名。' };
    if (!compLast.ok) compLast.road = road;
  } catch (err) {
    compLast = { ok: false, road, message: '連不到網站後端，請確認跑網站的視窗還開著。' };
  }
  compBusy = false; renderCompRadar();
}

function compResultHtml(r) {
  if (!r.ok) {
    const picks = r.reason === 'pick_district' && r.options ? `<div class="cr-roads">${r.options.map(o =>
      `<button type="button" class="cr-alt" onclick="compTry('${esc(o.district + r.road)}')">${esc(o.district)}（餐飲 ${o.all} 家）</button>`).join('')}</div>` : '';
    return `<div class="cr-msg">${esc(r.message || '查不到這條街。')}</div>${picks}`;
  }
  const L = COMP_LEVEL[r.level] || COMP_LEVEL.unknown;
  const isPlace = r.mode === 'place';
  const where = isPlace ? `${r.place}附近 ${r.radius} 公尺` : `${r.city}${r.districts.length === 1 ? r.districts[0] : ''}${r.road}`;
  const tname = r.type ? r.type.name : '';
  const lines = [];
  if (r.type) {
    lines.push(isPlace
      ? `附近平均每條路 <b>${r.per_road}</b> 家同類店，同一區每條街平均 <b>${r.district_avg_same}</b> 家。`
      : `同一區每條街平均 <b>${r.district_avg_same}</b> 家同類店${r.rank_pct != null ? `，這條街比同區 <b>${r.rank_pct}%</b> 的街多` : ''}。`);
    if (r.share != null && r.district_share != null)
      lines.push(`每 100 家餐飲店裡有 <b>${r.share}</b> 家是同類（同區平均 ${r.district_share} 家）。`);
  }
  const tips = [];
  if (['high', 'busy'].includes(r.level) && r.alternatives.length) {
    tips.push(`<b>換個地點看看</b>：同一區裡餐飲店不少、但同類比較少的街：` +
      r.alternatives.map(a => `<button type="button" class="cr-alt" onclick="compTry('${esc(a.district + a.road)}')">${esc(a.road)}（${a.all} 家餐飲、同類 ${a.same} 家）</button>`).join(''));
  }
  if (['high', 'busy', 'mid'].includes(r.level)) {
    if (r.brand_tips.length) tips.push(`<b>做出跟別人不一樣的地方</b>：${r.brand_tips.map(esc).join('；')}`);
    tips.push('<b>換個客群或時段</b>：例如主打外送、早上的上班族、附近學校的學生，避開跟大店在同一個時段正面搶客人。');
  }
  if (['low', 'none'].includes(r.level)) {
    tips.push('<b>先去現場確認</b>：同類少可能是機會，也可能是這裡沒有這種客人。挑平日和假日各去一次，看看人潮和客群。<a href="/static/site_check.html" target="_blank" rel="noopener">打開踩點紀錄表 ↗</a>');
  }
  return `
    <div class="cr-card lv-${L.cls}">
      <div class="cr-top"><span class="cr-tag">${L.tag}</span><span class="cr-where">${esc(where)}</span></div>
      <div class="cr-big">${isPlace ? `附近 ${r.roads.length} 條路共` : ''}登記了 <b>${r.all_food}</b> 家餐飲店${r.type ? `，其中「${esc(tname)}」<b>${r.same}</b> 家` : ''}</div>
      ${isPlace ? `<div class="cr-roads">${r.roads.slice(0, 8).map(x => `<button type="button" class="cr-alt" onclick="compTry('${esc(x.road)}')" title="查這條路">${esc(x.road)}（餐飲 ${x.all}${r.type ? `・同類 ${x.same}` : ''}）</button>`).join('')}${r.roads.length > 8 ? `<span class="cr-more">…還有 ${r.roads.length - 8} 條</span>` : ''}</div>
        <div class="cr-caution">路只要有一段在 ${r.radius} 公尺內，就會整條算進去，所以數字可能偏多；點上面的路名可以單獨查那條路。${r.approx ? '<br>附近的路是用地標本身的地址，加上中心和八個方向各找一次最近的路，可能還是會漏掉幾條；沒寫第幾段的長路不會算進去。' : ''}</div>` : ''}
      <div class="cr-say">${isPlace ? L.say.replace(/這條街/g, '這附近') : L.say}</div>
      ${lines.length ? `<div class="cr-lines">${lines.join('<br>')}</div>` : ''}
      ${r.risk && r.type ? `<div class="cr-risk">${esc(r.risk)}</div>` : ''}
      ${tips.length ? `<ul class="cr-tips">${tips.map(x => `<li>${x}</li>`).join('')}</ul>` : ''}
      ${!r.type && r.top_kinds.length ? `<div class="cr-lines">這條街最多的是：${r.top_kinds.map(k => `${esc(k.kind)} ${k.count} 家`).join('、')}</div>` : ''}
      <div class="cr-actions"><button type="button" class="smp-btn" onclick="compAsk()">問總顧問這條街適不適合</button></div>
      <div class="cr-foot">${compSourceHtml(r)}沒登記的小攤算不到；只登記地址、沒在營業的也會算進來。最準的還是自己去現場數。</div>
    </div>`;
}

function compSourceHtml(r) {
  const src = r.source || {};
  const name = [src.agency, src.title].filter(Boolean).join('・') || '政府營業登記資料';
  const link = /^https:\/\//.test(src.url || '') ? `<a href="${esc(src.url)}" target="_blank" rel="noopener">${esc(name)} ↗</a>` : esc(name);
  return `資料來源：${link}（資料日期：${esc(r.as_of)}）${r.map_source ? `；地標位置與附近道路：${esc(r.map_source)}` : ''}。`;
}

function compTry(road) {
  const input = document.getElementById('crRoad');
  if (input) { input.value = road; compSubmit(); }
}

function compAsk() {
  const r = compLast;
  if (!r || !r.ok) return;
  closeStagePanel();
  openAdvisorDrawer();
  const tname = r.type ? r.type.name : '餐飲店';
  // 問題裡要有路名、不要出現「登記、稅、罰」等字，總顧問才會用店家資料回答地點問題（沒接 AI 時也一樣）
  const mainRoads = r.mode === 'place' ? r.roads.slice(0, 2).map(x => x.road).join('、') : '';
  usePromptStarter(r.mode === 'place'
    ? `${r.city}${mainRoads}一帶（${r.place}附近）適合開${tname}嗎？附近 ${r.roads.length} 條路共有 ${r.all_food} 家餐飲店${r.type ? `，同類 ${r.same} 家` : ''}，競爭多不多、我該注意什麼？`
    : `${r.city}${r.road}適合開${tname}嗎？這條街有 ${r.all_food} 家餐飲店${r.type ? `，同類 ${r.same} 家` : ''}，競爭多不多、我該注意什麼？`);
  handleChatSubmit();
}

// ==================== 針對待辦的建議問題（safari 分支新增）====================
// 從儀表板卡片或待辦清單點「問顧問」時，不直接送出固定問題，
// 而是在輸入框上方列出幾個針對這件待辦的問題，點一下就送出；也可以自己打字。
// 每問完一題，剩下還沒問過的選項會繼續出現，方便接著問。
// 建議問題記在「這一串對話」上，切到別串就不會出現，切回來會再出現。

function taskAskChips(t) {
  const name = (typeof tdGuide === 'function' ? tdGuide(t).t : '') || t.title;
  const hard = nextActionIsHard(t);
  const overdue = typeof t.days_left === 'number' && t.days_left < 0;
  const chips = [];
  if (hard && overdue) chips.push(['來不及了怎麼辦？', `「${name}」已經過期了，我還沒辦好。現在要怎麼補救？會馬上被罰嗎？`]);
  else if (hard) chips.push(['沒辦會怎樣？', `如果沒辦「${name}」會怎樣？會被罰多少？`]);
  else chips.push(['第一步做什麼？', `「${name}」第一步今天就能做什麼？`]);
  if (hard) {
    chips.push(['要準備哪些文件？', `辦「${name}」要準備哪些文件和資料？`]);
    chips.push(['去哪裡辦？能線上辦嗎？', `「${name}」要去哪裡辦？可以線上申請嗎？`]);
  }
  chips.push(['要花多少錢、多久？', `「${name}」大概要花多少錢、多久時間？`]);
  chips.push(['拆成小步驟', `請把「${name}」拆成 3～5 個小步驟，每步半小時內做得完`]);
  return { name, chips, used: [] };
}

// adv：指定由哪位顧問回答（待辦清單用）；不給就用總顧問的抽屜（儀表板卡片用）
function openTaskAsk(id, adv) {
  const t = ((currentUser && currentUser.todos) || []).find(x => x.id === id);
  if (!t) return;
  if (fundShowForTodo(t)) return;
  if (adv) {
    chatNew();
    selectAdvisor(adv);
    chatCur.fromTodo = id;   // 從待辦清單來的：答案下面會出現「回待辦做下一步」
  } else {
    openAdvisorDrawer();
  }
  chatCur.askCtx = taskAskChips(t);
  renderAdvisorUI();
  document.getElementById('chatInput').focus();
}

function renderTaskAskChips(st) {
  const ctx = chatCur && chatCur.askCtx;
  if (!ctx || chatCur.pending || chatCur.loading) return;
  const left = ctx.chips.filter(([label]) => !ctx.used.includes(label));
  if (!left.length) return;
  const first = !ctx.used.length && chatIsEmpty();
  st.innerHTML = `<div class="ask-head">${first ? `關於「${esc(ctx.name)}」，你可能想問：` : `關於「${esc(ctx.name)}」，還可以接著問：`}
    <button type="button" class="ask-hide" onclick="hideTaskAsk()">不用了</button></div>`;
  left.forEach(([label, q]) => {
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'starter-chip'; b.textContent = label; b.title = q;
    b.onclick = () => { ctx.used.push(label); usePromptStarter(q); handleChatSubmit(); };
    st.appendChild(b);
  });
}

function hideTaskAsk() {
  if (chatCur) chatCur.askCtx = null;
  renderAdvisorUI();
}

// ==================== 調整待辦日期（safari 分支新增）====================
// 軟期限：可以提前或延後；硬期限（法規、稅務、有罰則）：只能提前，不能晚於原本的法定期限
let rsTodoId = null;

function rsFmt(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}
function rsParse(str) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(str || '');
  return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null;
}
function rsToday() { const d = new Date(); d.setHours(0, 0, 0, 0); return d; }

function rsCurrent() {
  return ((currentUser && currentUser.todos) || []).find(t => t.id === rsTodoId);
}

function openRescheduleModal(id) {
  rsTodoId = id;
  const t = rsCurrent();
  if (!t) return;
  const hard = nextActionIsHard(t);
  const today = rsFmt(rsToday());
  const limit = hard ? (t.original_due_date || t.due_date) : '';
  const input = document.getElementById('rsDate');
  input.min = today;
  input.max = limit || '';
  input.value = t.due_date && t.due_date >= today ? t.due_date : today;
  document.getElementById('rsTodo').textContent = t.title;
  document.getElementById('rsKind').innerHTML = hard
    ? `<span class="rs-tag hard">法定期限</span>只能提前，不能晚於 ${esc(limit)}。往後的按鈕會變灰色。`
    : '<span class="rs-tag soft">自己排的進度</span>可以提前，也可以延後。';
  document.querySelectorAll('#modalReschedule .rs-chip').forEach(b => {
    b.disabled = hard && Number(b.dataset.shift) > 0;
  });
  document.getElementById('rsError').hidden = true;
  rsPreview();
  document.getElementById('modalReschedule').classList.add('open');
}

function rsShift(days) {
  const input = document.getElementById('rsDate');
  const base = rsParse(input.value) || rsToday();
  base.setDate(base.getDate() + days);
  let next = rsFmt(base);
  if (input.min && next < input.min) next = input.min;
  if (input.max && next > input.max) next = input.max;
  input.value = next;
  rsPreview();
}

function rsPreview() {
  const t = rsCurrent();
  const input = document.getElementById('rsDate');
  const out = document.getElementById('rsPreview');
  const err = document.getElementById('rsError');
  const save = document.getElementById('rsSave');
  const d = rsParse(input.value);
  err.hidden = true;
  if (!d) { out.textContent = '請選一個日期'; save.disabled = true; return; }
  let msg = '';
  if (input.min && input.value < input.min) msg = '不能選今天以前的日期。';
  else if (input.max && input.value > input.max) msg = `這是法定期限，不能晚於 ${input.max}。`;
  if (msg) { err.textContent = msg; err.hidden = false; save.disabled = true; out.textContent = ''; return; }
  const days = Math.round((d - rsToday()) / 86400000);
  const changed = !t || input.value !== t.due_date;
  out.innerHTML = `新期限：<b>${esc(input.value)}</b>（${days === 0 ? '今天到期' : `剩 ${days} 天`}）${changed ? '' : '・跟原本一樣'}`;
  save.disabled = !changed;
}

async function submitReschedule() {
  const input = document.getElementById('rsDate');
  const err = document.getElementById('rsError');
  const save = document.getElementById('rsSave');
  save.disabled = true;
  try {
    const res = await fetch(`api/v1/todos/${encodeURIComponent(rsTodoId)}/reschedule`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ due_date: input.value }),
    });
    const data = await res.json();
    if (!res.ok) {
      err.textContent = (data && data.detail) || '日期沒有改成功，請再試一次。';
      err.hidden = false;
      save.disabled = false;
      return;
    }
    currentUser = data.user;
    refreshWorkspaceUI();
    closeModal('modalReschedule');
    showToast(`期限已改成 ${input.value}`);
  } catch (e) {
    err.textContent = '連不到網站後端，請確認跑網站的視窗還開著。';
    err.hidden = false;
    save.disabled = false;
  }
}

// ==================== 編輯與刪除待辦（safari 分支新增）====================
const ET_CATEGORIES = [['法規合規', '法規合規顧問'], ['財稅登記', '財稅登記顧問'], ['成本試算', '成本試算顧問'], ['品牌行銷', '品牌行銷顧問']];
let etTodoId = null;

function openEditTodoModal(id) {
  const t = ((currentUser && currentUser.todos) || []).find(x => x.id === id);
  if (!t) return;
  etTodoId = id;
  document.getElementById('etName').value = t.title || '';
  document.getElementById('etNote').value = t.note || '';
  const opts = ET_CATEGORIES.slice();
  if (t.category && !opts.some(([v]) => v === t.category)) opts.unshift([t.category, `${t.category}（目前）`]);
  document.getElementById('etCat').innerHTML = opts.map(([v, label]) =>
    `<option value="${esc(v)}"${v === t.category ? ' selected' : ''}>${esc(label)}</option>`).join('');
  document.getElementById('etError').hidden = true;
  document.getElementById('etSave').disabled = false;
  document.getElementById('modalEditTodo').classList.add('open');
  setTimeout(() => document.getElementById('etName').focus(), 50);
}

function etShowError(msg) {
  const err = document.getElementById('etError');
  err.textContent = msg;
  err.hidden = false;
}

async function submitEditTodo() {
  const t = ((currentUser && currentUser.todos) || []).find(x => x.id === etTodoId);
  if (!t) return;
  const title = document.getElementById('etName').value.trim();
  if (!title) { etShowError('待辦名稱不能空白。'); return; }
  const body = { title, note: document.getElementById('etNote').value };
  const cat = document.getElementById('etCat').value;
  if (cat !== t.category) body.category = cat;
  const save = document.getElementById('etSave');
  save.disabled = true;
  try {
    const res = await fetch(`api/v1/todos/${encodeURIComponent(etTodoId)}/edit`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) { etShowError((data && data.detail) || '沒有存成功，請再試一次。'); save.disabled = false; return; }
    currentUser = data.user;
    refreshWorkspaceUI();
    closeModal('modalEditTodo');
    showToast('已儲存修改');
  } catch (e) {
    etShowError('連不到網站後端，請確認跑網站的視窗還開著。');
    save.disabled = false;
  }
}

// 真正刪除一筆待辦；回傳是否刪除成功
async function deleteTodoById(id) {
  const res = await fetch(`api/v1/todos/${encodeURIComponent(id)}/delete`, { method: 'POST' });
  const data = await res.json().catch(() => ({}));
  if (!res.ok || !data.user) return false;
  currentUser = data.user;
  if (typeof tdSel !== 'undefined' && tdSel === id) tdSel = null;
  refreshWorkspaceUI();
  return true;
}

async function deleteTodoFromEdit() {
  const t = ((currentUser && currentUser.todos) || []).find(x => x.id === etTodoId);
  if (!t || !confirm(`確定要刪除「${t.title}」嗎？刪除後就救不回來了。`)) return;
  if (await deleteTodoById(etTodoId)) {
    closeModal('modalEditTodo');
    showToast('已刪除這件待辦');
  } else {
    etShowError('沒有刪除成功，請再試一次。');
  }
}

// ==================== 新增自訂待辦 & AI 引擎設定 Modals ====================
function openAddTodoModal() {
  document.getElementById('modalAddTodo').classList.add('open');
}

function closeModal(id) {
  document.getElementById(id).classList.remove('open');
}

async function submitCustomTodo() {
  const title = document.getElementById('customTodoTitle').value.trim();
  if (!title) return showToast('請輸入待辦事項名稱');
  const category = document.getElementById('customTodoCategory').value;
  const due_days = Number(document.getElementById('customTodoDays').value) || 7;
  const agency = document.getElementById('customTodoAgency').value.trim() || '自己安排';

  const res = await fetch('api/v1/todos', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title, category, agency, due_days }),
  });
  const data = await res.json();
  currentUser = data.user;
  document.getElementById('customTodoTitle').value = '';
  document.getElementById('customTodoAgency').value = '';
  closeModal('modalAddTodo');
  tdSel = ((data.user.todos || [])[0] || {}).id || null;
  refreshWorkspaceUI();
  showToast('已加到待辦清單');
}

function openEngineModal() {
  if (appEngine) {
    document.getElementById('engProviderSelect').value = appEngine.provider || 'gemini';
    toggleEngineInputs();
  }
  document.getElementById('modalEngine').classList.add('open');
}

// ==================== 法規資料庫：每週自動更新的狀態 ====================
let kbTimer = null;
function closeKbModal() { clearTimeout(kbTimer); closeModal('modalKb'); }

async function openKbModal() {
  closeModal('modalEngine');
  document.getElementById('modalKb').classList.add('open');
  await renderKb();
}

async function renderKb() {
  clearTimeout(kbTimer);
  const box = document.getElementById('kbBody');
  let s;
  try {
    const res = await fetch('api/v1/kb/status');
    if (!res.ok) throw new Error();
    s = await res.json();
  } catch { box.innerHTML = '<p class="kb-note">讀不到資料庫狀態，請重新整理頁面再試。</p>'; return; }
  const when = t => t ? t.slice(5, 16).replace('-', '/').replace('T', ' ') : '還沒檢查過';
  const bad = s.docs.filter(d => d.verify === 'changing' || d.verify === 'stale' || (d.reason && d.stage));
  const ok = s.docs.filter(d => d.verify === 'ok' && !bad.includes(d));
  const exp = s.docs.filter(d => d.verify === 'experience');
  const row = d => `<li><div><b>${esc(d.title)}</b><span class="kb-tag" data-v="${esc(d.verify)}">${esc(d.verify_text)}</span>
    ${d.reason ? `<small>${esc(d.reason)}</small>` : ''}${d.locked ? '<small>已改回舊版，這一筆不會再自動更新</small>' : ''}</div>
    <div class="kb-acts"><a href="${esc(d.url)}" target="_blank" rel="noopener">看原文</a>
    ${d.can_restore ? `<button type="button" onclick="kbRestore('${esc(d.id)}')">改回舊版</button>` : ''}</div></li>`;
  const sec = (name, list, open) => list.length ? `<details ${open ? 'open' : ''}><summary>${name} ${list.length} 筆</summary><ul>${list.map(row).join('')}</ul></details>` : '';
  box.innerHTML = `
    <div class="kb-top"><div><b>上次檢查</b>${esc(when(s.last_sweep))}</div><div><b>下次檢查</b>${esc(when(s.next_sweep))}</div></div>
    ${s.ai_ready ? '' : '<p class="kb-note">AI 還沒啟用：現在能發現官方有改，但不會自動改內容。</p>'}
    ${s.held ? `<p class="kb-note">有 ${s.held} 筆同時變動，可能是官網改版，先暫停了。<button type="button" onclick="kbPost('resume')">確認過了，繼續查</button></p>` : ''}
    ${sec('需要注意', bad, true)}${sec('查證過', ok, !bad.length)}${sec('經驗建議', exp, false)}
    ${s.log.length ? `<details><summary>最近紀錄</summary><ul class="kb-log">${s.log.map(l => `<li><time>${esc(when(l.at))}</time>${l.title ? `<b>${esc(l.title)}</b>` : ''}${esc(l.msg)}</li>`).join('')}</ul></details>` : ''}`;
  const btn = document.getElementById('kbCheckBtn');
  btn.disabled = s.running;
  btn.textContent = s.running ? '檢查中…' : '現在檢查';
  if (s.running) kbTimer = setTimeout(renderKb, 3000);
}

async function kbPost(path) {
  const res = await fetch('api/v1/kb/' + path, { method: 'POST' });
  if (!res.ok) { showToast(((await res.json().catch(() => ({}))).detail) || '沒有成功，請再試一次'); return; }
  if (path === 'check') showToast('開始檢查，大約一分鐘');
  setTimeout(renderKb, 600);
}

function kbRestore(id) {
  if (confirm('要改回舊版嗎？這一筆之後不會再自動更新。')) kbPost(id + '/restore');
}

function toggleEngineInputs() {
  const p = document.getElementById('engProviderSelect').value;
  document.getElementById('engGeminiGroup').style.display = p === 'gemini' ? 'flex' : 'none';
  document.getElementById('engAupGroup').style.display = p !== 'gemini' ? 'block' : 'none';
  if (p === 'aup_vllm') {
    document.getElementById('engAupUrl').value = 'http://localhost:8001/v1';
    document.getElementById('engAupModel').value = 'Qwen/Qwen2.5-7B-Instruct';
  } else if (p === 'aup_tuned') {
    document.getElementById('engAupUrl').value = 'http://localhost:8001/v1';
    document.getElementById('engAupModel').value = 'startup-compass-8b';
  } else if (p === 'aup_ollama') {
    document.getElementById('engAupUrl').value = 'http://localhost:11434/v1';
    document.getElementById('engAupModel').value = 'qwen2.5:7b';
  }
}

async function saveEngineConfig() {
  const provider = document.getElementById('engProviderSelect').value;
  const res = await fetch('api/v1/config', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      provider,
      gemini_api_key: document.getElementById('engGeminiKey').value,
      aup_base_url: document.getElementById('engAupUrl').value,
      aup_model: document.getElementById('engAupModel').value,
    }),
  });
  const data = await res.json();
  appEngine = data.engine;
  syncEngineDots(appEngine);
  closeModal('modalEngine');
  showToast(`已套用推論引擎：${appEngine.display_name}`);
}

bootApp();

// ==================== VIEW 1.5: 新用戶引導問卷（3 段、每段一頁） ====================
const WELCOME_PAGES = [
  {
    intro: '嗨！我是你的創業總顧問。先花 1 分鐘認識你，我才能幫你排出最適合的創業地圖。',
    questions: [
      { key: 'stage', title: '你現在在哪個階段？', type: 'single',
        options: ['只有想法', '正在籌備（找地點、試做中）', '已經在賣，想做得更穩', '已經在賣，想擴點或轉型'] },
      { key: 'experience', title: '有餐飲相關經驗嗎？', type: 'single',
        options: ['完全沒有', '打過工', '當過廚師或店長', '家裡就是做餐飲的'] },
      { key: 'partner', title: '自己做還是跟人一起？', type: 'single',
        options: ['自己一個人', '跟家人一起', '跟朋友合夥'] },
    ],
  },
  {
    intro: '接下來聊聊你的點子。不確定的就選「還不知道」，之後都能改。',
    questions: [
      { key: 'sell_mode', title: '想用哪種方式賣？', type: 'single',
        options: ['開店面', '攤車、夜市、市集', '餐車跑活動', '還沒決定', '其他'],
        other: { key: 'sell_mode_other', placeholder: '例如：快閃店、外送專門店、在家接單' } },
      { key: 'food_type', title: '想賣什麼？', type: 'single', required: true,
        options: ['早午餐', '小吃', '飲料手搖', '咖啡甜點', '便當熱食', '炸物燒烤', '其他'],
        other: { key: 'idea_text', placeholder: '用一句話說說你的點子，例如「想在夜市賣客家粄條」' } },
      { key: 'city', title: '在哪個縣市？', type: 'select', placeholder: '請選擇縣市',
        options: ['臺北市', '新北市', '基隆市', '桃園市', '新竹市', '新竹縣', '苗栗縣', '臺中市',
          '彰化縣', '南投縣', '雲林縣', '嘉義市', '嘉義縣', '臺南市', '高雄市', '屏東縣',
          '宜蘭縣', '花蓮縣', '臺東縣', '澎湖縣', '金門縣', '連江縣'] },
      { key: 'launch_time', title: '預計什麼時候開賣？', type: 'single',
        options: ['3 個月內', '半年內', '一年內', '還不確定'] },
      { key: 'budget', title: '大概準備多少錢？', type: 'single',
        options: ['10 萬以下', '10～30 萬', '30～100 萬', '100 萬以上', '還不知道'] },
      { key: 'time_commit', title: '能投入多少時間？', type: 'single',
        options: ['全職', '下班或週末兼職', '還不確定'] },
    ],
  },
  {
    intro: '最後一段！告訴我你最需要什麼幫忙，我會把它們排在儀表板最前面。',
    questions: [
      { key: 'worries', title: '你最擔心什麼？', type: 'multi',
        options: ['錢不夠', '不知道要辦哪些證照', '怕被罰', '找不到好地點', '沒客人', '算不清楚會不會賺', '一個人忙不過來', '其他'],
        other: { key: 'worries_other', placeholder: '還有什麼擔心？直接寫下來' } },
      { key: 'priorities', title: '最想先搞定什麼？', type: 'multi', max: 3,
        options: ['點子可不可行', '成本和定價', '證照登記', '稅和發票', '地點和租店面', '品牌行銷', '補助貸款', '找真人顧問', '其他'],
        other: { key: 'priorities_other', placeholder: '最想先搞定的事，例如：找供應商' } },
      { key: 'reminder', title: '要怎麼提醒你待辦？', type: 'single',
        options: ['LINE', 'Email', '先不用'] },
      { key: 'source', title: '怎麼知道我們的？', type: 'select', optional: true, placeholder: '請選擇（可跳過）',
        options: ['朋友介紹', 'Facebook 或 Instagram', 'Threads', 'Google 搜尋', '學校或活動', '其他'],
        other: { key: 'source_other', placeholder: '從哪裡知道的？' } },
      { key: 'nickname', title: '最後，我要怎麼稱呼你？', type: 'text',
        placeholder: '例如：小美' },
    ],
  },
];

let wzPage = 0;
let wzAnswers = {};
let wzBusy = false;

function startWelcome() {
  wzPage = 0;
  wzAnswers = {};
  showRootView('viewWelcome');
  renderWelcomePage('enter');
}

function wzHint(q) {
  if (q.type === 'multi') return q.max ? `可複選，最多 ${q.max} 個` : '可複選';
  if (q.type === 'text') return '';
  if (q.optional) return '可跳過';
  if (q.required) return '必填';
  return '單選';
}

function renderWelcomePage(mode) {
  const page = WELCOME_PAGES[wzPage];
  const stage = document.getElementById('wzStage');
  const blocks = [];

  blocks.push(`
    <div class="wq-block wq-intro">
      <span class="avatar avatar-mascot"><img src="static/assets/mascot/mascot-idle.webp" alt="總顧問" /></span>
      <div class="msg-bubble">${esc(page.intro)}</div>
    </div>`);

  page.questions.forEach(q => {
    let body = '';
    if (q.type === 'text') {
      body = `<input class="wq-text" data-key="${q.key}" placeholder="${esc(q.placeholder || '')}" value="${esc(wzAnswers[q.key] || '')}" maxlength="20" />`;
    } else if (q.type === 'select') {
      const cur = wzAnswers[q.key] || '';
      body = `<select class="wq-select" data-key="${q.key}" aria-label="${esc(q.title)}" onchange="wzSelect(this)">
        <option value="">${esc(q.placeholder || '請選擇')}</option>
        ${q.options.map(opt => `<option value="${esc(opt)}" ${cur === opt ? 'selected' : ''}>${esc(opt)}</option>`).join('')}
      </select>`;
    } else {
      const cur = wzAnswers[q.key];
      body = `<div class="wq-chips" role="group" aria-label="${esc(q.title)}">` + q.options.map(opt => {
        const on = q.type === 'multi' ? (cur || []).includes(opt) : cur === opt;
        return `<button type="button" class="wq-chip ${on ? 'on' : ''}" aria-pressed="${on}" data-key="${q.key}" data-val="${esc(opt)}" onclick="wzPick(this)">${esc(opt)}</button>`;
      }).join('') + '</div>';
    }
    if (q.other) {
      const show = wzOtherSelected(q);
      body += `<input class="wq-text wq-other" data-key="${q.other.key}" placeholder="${esc(q.other.placeholder)}" value="${esc(wzAnswers[q.other.key] || '')}" maxlength="40" ${show ? '' : 'hidden'} />`;
    }
    const hint = wzHint(q);
    blocks.push(`
      <div class="wq-block" data-q="${q.key}">
        <div class="wq-title">${esc(q.title)}${hint ? `<span class="wq-hint">${hint}</span>` : ''}</div>
        ${body}
      </div>`);
  });

  stage.innerHTML = `<div class="wz-page">${blocks.join('')}</div>`;
  stage.querySelectorAll('.wq-text').forEach(inp => {
    inp.addEventListener('input', () => { wzAnswers[inp.dataset.key] = inp.value.trim(); });
  });

  // 進場：由上方輕輕落下、依序出現
  stage.querySelectorAll('.wq-block').forEach((b, i) => {
    b.style.setProperty('--d', `${i * 70}ms`);
    b.classList.add(mode === 'back' ? 'wq-fadein' : 'wq-enter');
  });

  document.querySelectorAll('.wz-step').forEach(el => {
    const n = Number(el.dataset.step);
    el.classList.toggle('active', n === wzPage + 1);
    el.classList.toggle('done', n < wzPage + 1);
  });
  document.getElementById('wzBack').style.visibility = wzPage === 0 ? 'hidden' : 'visible';
  document.getElementById('wzNext').textContent = wzPage === WELCOME_PAGES.length - 1 ? '完成，看我的儀表板 →' : '下一頁 →';
  window.scrollTo({ top: 0 });
}

function wzPick(btn) {
  const key = btn.dataset.key;
  const val = btn.dataset.val;
  const q = WELCOME_PAGES[wzPage].questions.find(x => x.key === key);
  if (q.type === 'multi') {
    const list = wzAnswers[key] || [];
    if (list.includes(val)) {
      wzAnswers[key] = list.filter(v => v !== val);
    } else {
      if (q.max && list.length >= q.max) {
        showToast(`最多選 ${q.max} 個，先取消一個再選`);
        return;
      }
      wzAnswers[key] = [...list, val];
    }
  } else {
    wzAnswers[key] = wzAnswers[key] === val ? undefined : val;
    btn.parentElement.querySelectorAll('.wq-chip').forEach(c => {
      if (c !== btn) { c.classList.remove('on'); c.setAttribute('aria-pressed', 'false'); }
    });
  }
  const on = q.type === 'multi' ? wzAnswers[key].includes(val) : wzAnswers[key] === val;
  btn.classList.toggle('on', on);
  btn.setAttribute('aria-pressed', String(on));
  wzSyncOther(q, val === '其他' && on);
}

function wzOtherSelected(q) {
  const cur = wzAnswers[q.key];
  return Array.isArray(cur) ? cur.includes('其他') : cur === '其他';
}

// 選了「其他」才顯示輸入框；剛選到時自動把游標放進去
function wzSyncOther(q, justPicked) {
  if (!q.other) return;
  const box = document.querySelector(`.wq-block[data-q="${q.key}"] .wq-other`);
  if (!box) return;
  box.hidden = !wzOtherSelected(q);
  if (!box.hidden && justPicked) box.focus();
}

function wzSelect(sel) {
  const key = sel.dataset.key;
  const q = WELCOME_PAGES[wzPage].questions.find(x => x.key === key);
  wzAnswers[key] = sel.value || undefined;
  wzSyncOther(q, sel.value === '其他');
}

// 送出前把「其他」換成使用者自己寫的內容
function wzNormalizedAnswers() {
  const answers = { ...wzAnswers };
  WELCOME_PAGES.forEach(page => page.questions.forEach(q => {
    if (!q.other) return;
    const text = (answers[q.other.key] || '').trim();
    const cur = answers[q.key];
    if (Array.isArray(cur)) {
      answers[q.key] = cur.flatMap(v => v !== '其他' ? [v] : (text ? [text] : []));
      delete answers[q.other.key];
    } else if (cur === '其他') {
      if (text) answers[q.key] = text; else delete answers[q.key];
    } else {
      delete answers[q.other.key];
    }
  }));
  return answers;
}

function wzValidate() {
  const page = WELCOME_PAGES[wzPage];
  for (const q of page.questions) {
    const missing = !wzAnswers[q.key];
    const otherEmpty = q.other && wzOtherSelected(q) && !(wzAnswers[q.other.key] || '').trim();
    if (q.required && (missing || otherEmpty)) {
      const block = document.querySelector(`.wq-block[data-q="${q.key}"]`);
      block.classList.remove('wq-shake');
      void block.offsetWidth;
      block.classList.add('wq-shake');
      setTimeout(() => block.classList.remove('wq-shake'), 1600);
      showToast(otherEmpty ? '選了「其他」的話，用一句話說說你的點子' : '這題要先回答喔');
      if (otherEmpty) block.querySelector('.wq-other').focus();
      return false;
    }
  }
  return true;
}

function wzPrefersReducedMotion() {
  return window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

// 離場：下一頁時題目與選項全部往下墜落；上一頁時淡出
function wzLeave(direction) {
  return new Promise(resolve => {
    const blocks = [...document.querySelectorAll('#wzStage .wq-block')];
    if (wzPrefersReducedMotion() || direction < 0) {
      document.querySelector('#wzStage .wz-page').classList.add('wz-fadeout');
      setTimeout(resolve, 260);
      return;
    }
    document.body.classList.add('wz-animating');
    blocks.reverse().forEach((b, i) => {
      b.classList.remove('wq-enter', 'wq-fadein');
      b.style.setProperty('--d', `${i * 55}ms`);
      b.style.setProperty('--r', `${(Math.random() * 10 - 5).toFixed(1)}deg`);
      b.classList.add('wq-drop');
    });
    setTimeout(() => {
      document.body.classList.remove('wz-animating');
      resolve();
    }, 620 + blocks.length * 55);
  });
}

async function wzGo(direction) {
  if (wzBusy) return;
  if (direction > 0 && !wzValidate()) return;
  wzBusy = true;
  try {
    await wzLeave(direction);
    if (direction > 0 && wzPage === WELCOME_PAGES.length - 1) {
      await submitWelcome();
      return;
    }
    wzPage = Math.max(0, Math.min(WELCOME_PAGES.length - 1, wzPage + direction));
    renderWelcomePage(direction < 0 ? 'back' : 'enter');
  } finally {
    wzBusy = false;
  }
}

async function submitWelcome() {
  const stage = document.getElementById('wzStage');
  document.getElementById('wzBack').style.visibility = 'hidden';
  document.getElementById('wzNext').style.visibility = 'hidden';
  stage.innerHTML = `
    <div class="wz-page wz-loading">
      <div class="wq-block wq-intro wq-enter">
        <span class="avatar avatar-mascot"><img src="static/assets/mascot/mascot-idle.webp" alt="總顧問" /></span>
        <div class="msg-bubble">收到！我正在請成本、財稅、法規、行銷四位專家，依你的回答排出雛形儀表板…</div>
      </div>
    </div>`;

  const answers = wzNormalizedAnswers();
  try {
    const res = await fetch('api/v1/welcome', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ answers }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    currentUser = data.user;
    enterWorkspace('dashboard');
    showToast('雛形儀表板已經準備好了！');
  } catch (err) {
    showToast('整理儀表板時出了點問題，請再按一次完成');
    wzPage = WELCOME_PAGES.length - 1;
    renderWelcomePage('back');
  } finally {
    document.getElementById('wzBack').style.visibility = '';
    document.getElementById('wzNext').style.visibility = '';
  }
}

// ==================== 儀表板：雛形提示＋最想先搞定的事 ====================
const PRIORITY_ACTIONS = {
  '點子可不可行': { desc: '請總顧問評估點子的優勢與最大風險', ask: '幫我評估一下我的點子可不可行，最大的風險是什麼？' },
  '成本和定價': { desc: '補上客單價與成本，算出損益兩平', run: () => reopenHealthCheck() },
  '證照登記': { desc: '看開賣前必辦的證照與登記清單', run: () => switchWorkspacePage('todos') },
  '稅和發票': { desc: '什麼時候要辦稅籍、開發票', ask: '我要不要辦稅籍、開發票？門檻是多少？' },
  '地點和租店面': { desc: '選地點、簽約前要確認的事', ask: null },
  '品牌行銷': { desc: '開賣前的社群冷啟動規劃', ask: '開賣前還沒有粉絲，請幫我規劃社群冷啟動排程。' },
  '補助貸款': { desc: '可以申請的青創補助與貸款', ask: '我可以申請哪些青年創業補助或貸款？' },
  '找真人顧問': { desc: '免費真人顧問管道與要準備的問題', ask: '我想找真人顧問諮詢，有哪些免費管道？要先準備什麼？' },
};

function runPriority(label) {
  const act = PRIORITY_ACTIONS[label] || { ask: `我最想先搞定的是「${label}」，以我的情況應該從哪裡開始？` };
  if (act.run) { act.run(); return; }
  let q = act.ask;
  if (label === '地點和租店面') {
    const isStall = currentUser && currentUser.profile && currentUser.profile.store_type === '攤車';
    q = isStall ? '我想在夜市擺攤，要去哪裡申請攤販許可？沒申請直接在路邊擺會怎樣？'
                : '我看中一間店面想開餐廳，簽租約前要確認哪些事？消防和使用執照要注意什麼？';
  }
  openAdvisorDrawer();
  document.getElementById('chatInput').value = q;
  handleChatSubmit();
}

function renderDashboardWelcomeCards() {
  const roadmap = (currentUser && currentUser.roadmap) || {};
  const welcome = (currentUser && currentUser.welcome) || {};
  document.getElementById('dashDraftCard').style.display = roadmap.is_draft ? 'flex' : 'none';
  const pri = welcome.priorities || [];
  const card = document.getElementById('dashPriorityCard');
  if (!pri.length) { card.style.display = 'none'; return; }
  card.style.display = 'block';
  document.getElementById('dashPriorityList').innerHTML = pri.map((label, i) => `
    <button type="button" class="priority-tile" data-label="${esc(label)}" onclick="runPriority(this.dataset.label)">
      <span class="priority-num">${i + 1}</span>
      <span>
        <span class="priority-title">${esc(label)}</span>
        <span class="priority-desc">${esc((PRIORITY_ACTIONS[label] || {}).desc || '直接問總顧問該從哪裡開始')}</span>
      </span>
      <span class="priority-go">→</span>
    </button>
  `).join('');
}

// 點 Demo 捷徑以外的地方就收起來
document.addEventListener('click', e => {
  const menu = document.getElementById('demoCornerMenu');
  if (menu && !menu.hidden && !e.target.closest('.demo-corner')) menu.hidden = true;
});

// ==================== 創業星圖：5 關破關地圖 ====================
const SM_STAGES = [
  { n: 1, key: 'plan',    name: '想清楚', station: '觀測站',   x: 10, y: 74,
    desc: '先把數字算清楚：客單價、成本、每天要賣幾份才不會虧。這關過了，後面的建議才會準。',
    tip: '先把 3 個數字算清楚，後面每一關的建議才會準。',
    ask: '我在「想清楚」這一關，幫我檢查我的定價、成本和每天要賣幾份才會打平，哪裡最該調整？' },
  { n: 2, key: 'place',   name: '找地點', station: '探勘站',   x: 29, y: 40,
    desc: '店面看租約和使用執照，攤車看攤位許可和擺攤地點。',
    tip: '簽約前先查使用執照類組，能不能做餐飲差很多。',
    ask: '我在「找地點」這一關，以我的店型和縣市，找店面或攤位前要先確認哪些事？' },
  { n: 3, key: 'permit',  name: '辦證照', station: '指揮中心', x: 48, y: 74,
    desc: '營業登記、攤販許可、食品業者登錄，這些是開門營業前的基本門票。',
    tip: '辦證照有先後順序，卡關時直接問我。',
    ask: '我在「辦證照」這一關，以我的店型和縣市，要辦哪些登記和許可？順序是什麼？' },
  { n: 4, key: 'inspect', name: '過稽查', station: '防護盾站', x: 67, y: 40,
    desc: '消防、衛生、環保這三個單位最常來檢查，先自己檢查一遍就不怕。',
    tip: '稽查最常被抓的是標示和瓦斯，先從這兩個下手。',
    ask: '我在「過稽查」這一關，消防、衛生、環保稽查最常抽查什麼？我該先準備哪些？' },
  { n: 5, key: 'launch',  name: '開張',   station: '發射港',   x: 88, y: 74,
    desc: '開幕預熱、發票稅籍、商標，讓你開得順、賣得久。',
    tip: '開幕前 2 週開始預熱，稅籍門檻也要記得盯。',
    ask: '我在「開張」這一關，開幕前要做哪些行銷預熱？稅籍和發票要注意什麼？' },
];

const SM_RULES = [
  [5, /稅籍|發票|記帳|帳冊|帳務|行銷|預熱|社群|IG|商標|品牌|開幕|開張|收款|冷啟動/],
  [2, /租約|租賃|店面|攤位|地點|踩點|商圈|使用執照|房東|擺攤地/],
  [4, /消防|衛生|環保|油煙|廢水|健康檢查|標示|過敏原|瓦斯|稽查|抽查|滅火/],
  [1, /成本|損益|定價|試算|預算|毛利|合夥|出資/],
  [3, /許可|登記|登錄|申請|執照/],
];
const SM_CATEGORY_STAGE = { '成本試算': 1, '法規合規': 3, '財稅登記': 5, '品牌行銷': 5 };

let smOpenStage = null;
if (/^#stage-\d$/.test(location.hash)) history.replaceState(null, '', location.pathname + location.search);   // 重新整理時從地圖開始
let smPrevDone = null;
let smBubbleTimer = null;

function smStageOf(todo) {
  const text = `${todo.title || ''} ${todo.category || ''}`;
  for (const [n, re] of SM_RULES) if (re.test(text)) return n;
  return SM_CATEGORY_STAGE[todo.category] || 3;
}

function smComputeStages() {
  const todos = (currentUser && currentUser.todos) || [];
  const roadmap = (currentUser && currentUser.roadmap) || {};
  const p = (currentUser && currentUser.profile) || {};
  const stages = SM_STAGES.map(s => ({ ...s, todos: [], done: false }));
  todos.forEach(t => stages[smStageOf(t) - 1].todos.push(t));
  stages.forEach(s => {
    s.todos.sort((a, b) => String(a.due_date || '9999').localeCompare(String(b.due_date || '9999')));
    s.total = s.todos.length;
    s.completed = s.todos.filter(t => t.completed).length;
    s.pending = s.total - s.completed;
  });
  const s1 = stages[0];
  s1.numbersReady = !!(p.unit_price && p.unit_variable_cost && !roadmap.is_draft);
  s1.done = s1.numbersReady && s1.pending === 0;
  stages.slice(1).forEach(s => { s.done = s.total > 0 && s.pending === 0; });
  let current = 1;
  if (s1.done) {
    const next = stages.slice(1).find(s => s.pending > 0);
    current = next ? next.n : 5;
  }
  stages.forEach(s => { s.current = s.n === current; });
  return stages;
}

function renderStarMap() {
  if (!currentUser || !document.getElementById('starMap')) return;
  const p = currentUser.profile || {};
  const prog = currentUser.progress || { pct: 0 };
  const stages = smComputeStages();

  document.getElementById('smTitle').textContent = `${p.brand_name || currentUser.name} 的創業星圖`;
  const metaBits = [p.city, p.store_type || p.industry, p.food_type].filter(Boolean);
  document.getElementById('smMeta').textContent = metaBits.join('・') || '第 1 關必過，其他關可以自由進入';
  document.getElementById('smProgress').textContent = `整體進度 ${prog.pct || 0}%`;

  document.getElementById('smStations').innerHTML = stages.map(s => {
    const cls = s.current ? 'is-current' : (s.done ? 'is-done' : 'is-dim');
    let progText;
    if (s.n === 1 && !s.numbersReady) progText = '先補 3 個數字';
    else if (s.done) progText = '已過關';
    else if (!s.total) progText = '尚無待辦';
    else progText = `${s.completed} / ${s.total}`;
    if (s.current && !s.done) progText = `目前所在・${progText}`;
    return `
      <button type="button" class="sm-station ${cls}${smOpenStage === s.n ? ' is-open' : ''}" style="left:${s.x}%;top:${s.y}%"
        onclick="openStagePanel(${s.n})" aria-label="第 ${s.n} 關 ${s.name}，${progText}">
        <span class="sm-st-img"><img src="static/assets/stations/station-${s.n}.webp" alt="" />${s.done ? '<span class="sm-check">✓</span>' : ''}</span>
        <span class="sm-st-text">
          <span class="sm-st-num">STAGE 0${s.n}</span>
          <span class="sm-st-name">${s.name}</span>
          <span class="sm-st-prog">${esc(progText)}</span>
        </span>
      </button>`;
  }).join('');

  // 本週任務
  const soon = ((currentUser.todos) || [])
    .filter(t => !t.completed && typeof t.days_left === 'number' && t.days_left <= 7)
    .sort((a, b) => a.days_left - b.days_left).slice(0, 3);
  document.getElementById('smTrackerList').innerHTML = soon.length ? soon.map(t => `
    <button type="button" class="sm-task" onclick="openStagePanel(${smStageOf(t)})" title="${esc(t.title)}">
      <span class="sm-days ${t.days_left <= 3 ? 'hot' : ''}">${t.days_left < 0 ? '已逾期' : `剩 ${t.days_left} 天`}</span>
      <span class="sm-task-title">${esc(t.title)}</span>
    </button>`).join('') : '<div class="sm-tracker-empty">這週沒有快到期的任務 ✓</div>';

  renderNextAction();

  // 過關偵測 → 吉祥物恭喜
  const doneNow = stages.filter(s => s.done).map(s => s.n);
  if (smPrevDone) {
    const newly = doneNow.find(n => !smPrevDone.includes(n));
    if (newly) {
      const next = stages.find(s => s.current && !s.done) || stages.find(s => !s.done && s.total > 0);
      mascotSay('happy', `第 ${newly} 關「${SM_STAGES[newly - 1].name}」過關！${next ? `下一站：${next.name}` : '全部完成，準備開張！'}`, { autoHide: 6000 });
    }
  }
  smPrevDone = doneNow;

  if (smOpenStage) openStagePanel(smOpenStage, true);
  smMaybeGreet(stages);
}

// ==================== 現在先做這件事（行動優先）====================
// 待辦分兩種：
//   硬期限＝法規、稅務、有罰則的事，不能延後，逾期要給補救方法
//   軟期限＝自己排的準備工作，沒完成很正常，可以延後、拆小或標成不適用
// 排序：逾期的硬期限 → 期限越近越前面（同一天到期，罰則重的先）→ 沒有期限的放最後
function nextActionIsHard(t) {
  const text = `${t.title || ''} ${t.note || ''}`;
  return ['法規合規', '財稅登記'].includes(t.category) || /罰|追補|追討|取締|勒令|過了就不能申請/.test(text);
}

function nextActionSeverity(t) {
  const text = `${t.title || ''} ${t.note || ''}`;
  let severity = 1;
  if (['法規合規', '財稅登記'].includes(t.category)) severity += 1;
  if (/罰|處分|追補|追討|取締|勒令/.test(text)) severity += 2;
  if (/罰[^，。]*\d+\s*萬|\d+\s*萬[^，。]*罰/.test(text)) severity += 1;
  return severity;
}

function nextActionSortKey(t) {
  const d = typeof t.days_left === 'number' ? t.days_left : 9999;
  const tier = nextActionIsHard(t) && d < 0 ? 0 : 1;
  return [tier, d, -nextActionSeverity(t)];
}

function pickNextAction() {
  const pending = ((currentUser && currentUser.todos) || []).filter(t => !t.completed);
  if (!pending.length) return null;
  return pending.slice().sort((a, b) => {
    const ka = nextActionSortKey(a), kb = nextActionSortKey(b);
    for (let i = 0; i < ka.length; i++) if (ka[i] !== kb[i]) return ka[i] - kb[i];
    return 0;
  })[0];
}

// 第一件不是重罰事項時，另外提醒一件「期限還遠、但罰則很重」的硬期限
function pickHeavyReminder(first) {
  const pending = ((currentUser && currentUser.todos) || []).filter(t => !t.completed && t.id !== first.id);
  const heavy = pending.filter(t => nextActionIsHard(t) && nextActionSeverity(t) >= 4);
  if (!heavy.length || (nextActionIsHard(first) && nextActionSeverity(first) >= 4)) return null;
  return heavy.sort((a, b) => nextActionSeverity(b) - nextActionSeverity(a) || (a.days_left ?? 9999) - (b.days_left ?? 9999))[0];
}

function renderNextAction() {
  const box = document.getElementById('smNext');
  if (!box) return;
  const t = pickNextAction();
  if (!t) { box.hidden = true; box.innerHTML = ''; layoutNextAction(); return; }
  const id = esc(t.id);
  const d = t.days_left;
  const hasDays = typeof d === 'number';
  const overdue = hasDays && d < 0;
  const hard = nextActionIsHard(t);
  const due = !hasDays ? '' : d < 0 ? `已逾期 ${-d} 天` : d === 0 ? '今天到期' : `剩 ${d} 天`;
  const hot = hasDays && d <= 3;
  const restCount = ((currentUser.todos) || []).filter(x => !x.completed).length - 1;
  const postponed = t.postponed_count || 0;

  let badge = '現在先做這件事';
  if (overdue && hard) badge = '已逾期・請優先處理';
  else if (overdue) badge = '這件卡住了嗎？';

  const notes = [];
  if (t.note) notes.push(`<div class="sn-why"><b>${hard ? '為什麼要先做' : '為什麼要做'}：</b>${esc(t.note)}</div>`);
  if (t.agency) notes.push(`<div class="sn-basis"><b>依據：</b>${esc(t.agency)}${t.source_url ? `・<a href="${esc(t.source_url)}" target="_blank" rel="noopener">${esc(t.source_label || '官方出處')} ↗</a>` : ''}</div>`);
  if (overdue && hard && t.category === '法規合規') {
    notes.push('<div class="sn-alert">還沒辦好之前，建議先不要開賣或營業。很多法規會先要求限期改正，現在補辦通常還來得及。</div>');
  } else if (overdue && !hard) {
    notes.push('<div class="sn-soft">沒做完很正常。可以調整日期、拆成小步驟，或如果計畫變了，標成不適用。</div>');
  }
  if (!hard && postponed >= 2) {
    notes.push(`<div class="sn-alert">這件已經延後 ${postponed} 次了，要不要拆小一點，或預約<a href="https://startup.sme.gov.tw/" target="_blank" rel="noopener">新創圓夢網免費真人顧問 ↗</a>幫你看看？</div>`);
  }

  const btns = [];
  if (hard) {
    if (t.source_url) btns.push(`<a class="sn-btn primary" href="${esc(t.source_url)}" target="_blank" rel="noopener">去辦理 ↗</a>`);
    btns.push(overdue
      ? `<button type="button" class="sn-btn" onclick="nextActionAsk('${id}', 'late')">來不及怎麼辦</button>`
      : `<button type="button" class="sn-btn" onclick="openTaskAsk('${id}')">問總顧問怎麼辦</button>`);
    btns.push(`<button type="button" class="sn-btn ghost" onclick="nextActionDone('${id}')">我已經辦好了</button>`);
  } else if (overdue || postponed >= 2) {
    btns.push(`<button type="button" class="sn-btn primary" onclick="openRescheduleModal('${id}')">調整日期</button>`);
    btns.push(`<button type="button" class="sn-btn" onclick="nextActionAsk('${id}', 'split')">拆小一點</button>`);
    btns.push(`<button type="button" class="sn-btn ghost" onclick="nextActionNotApplicable('${id}')">這件不適用我</button>`);
    btns.push(`<button type="button" class="sn-btn ghost" onclick="nextActionDone('${id}')">我已經做好了</button>`);
  } else {
    btns.push(`<button type="button" class="sn-btn" onclick="openTaskAsk('${id}')">問總顧問怎麼做</button>`);
    btns.push(`<button type="button" class="sn-btn ghost" onclick="nextActionDone('${id}')">我已經做好了</button>`);
  }
  if (restCount > 0) btns.push(`<span class="sn-rest">辦完這件，還有 ${restCount} 件待辦</span>`);

  const heavy = pickHeavyReminder(t);
  const heavyLine = heavy ? `
    <button type="button" class="sn-next2" onclick="openStagePanel(smStageOf(currentUser.todos.find(x => x.id === '${esc(heavy.id)}')))">
      <b>別忘了</b>${esc(heavy.title)}${typeof heavy.days_left === 'number' ? `（剩 ${heavy.days_left} 天）` : ''}
    </button>` : '';

  const grantLine = fundGrantReminderHtml();

  box.classList.toggle('is-late', overdue && hard);
  box.classList.toggle('is-stuck', overdue && !hard);
  box.innerHTML = `
    <div class="sn-label">
      <span class="sn-badge">${badge}</span>
      ${due ? `<span class="sn-due ${hot ? 'hot' : ''}">${esc(due)}</span>` : ''}
      <span class="sn-kind">${hard ? (/過了就不能申請/.test(t.note || '') ? '申請期限・不能延後' : '法定期限・不能延後') : '自己排的進度・可以調整'}</span>
    </div>
    <div class="sn-title">${esc(t.title)}</div>
    ${notes.join('')}
    <div class="sn-actions">${btns.join('')}</div>
    ${heavyLine}${grantLine}`;
  box.hidden = false;
  layoutNextAction();
}

// 有填登記日期、還沒加進待辦時，提醒臺北市創業補助的申請期限（只在 120 天內提醒）
function fundGrantReminderHtml() {
  const me = fundLoad();
  const city = String((currentUser && currentUser.profile && currentUser.profile.city) || '').replace('台', '臺');
  if (me.registered !== 'yes' || (city && city !== '臺北市')) return '';
  const dl = fundGrantDeadline(me.regDate);
  if (!dl || dl.days < 0 || dl.days > 120) return '';
  if (((currentUser && currentUser.todos) || []).some(t => !t.completed && /臺北市產業發展創業補助/.test(t.title || ''))) return '';
  return `<button type="button" class="sn-next2" onclick="openStagePanel(1)"><b>別忘了</b>臺北市創業補助要在 ${dl.label} 前申請（剩 ${dl.days} 天，過了就不能申請）</button>`;
}

const NEXT_ACTION_ASKS = {
  how: t => `我要辦「${t.title}」，請一步一步告訴我怎麼做、要準備哪些資料、大概要花多少時間和錢`,
  late: t => `「${t.title}」已經超過期限了，我還沒辦好。請告訴我現在補辦的步驟、會不會馬上被罰、有沒有限期改正的空間，以及還沒辦好之前能不能先開賣`,
  split: t => `我一直沒辦法完成「${t.title}」。請幫我拆成 3～5 個每個半小時內做得完的小步驟，並告訴我第一步現在就可以做什麼`,
};

function nextActionAsk(id, kind) {
  const t = ((currentUser && currentUser.todos) || []).find(x => x.id === id);
  if (!t) return;
  if (fundShowForTodo(t)) return;
  openAdvisorDrawer();
  document.getElementById('chatInput').value = (NEXT_ACTION_ASKS[kind] || NEXT_ACTION_ASKS.how)(t);
  handleChatSubmit();
}

async function nextActionDone(id) {
  await smToggleTodo(id, true);
  showToast('已標成完成，下一件最該做的事已經換上來了');
}

// 「這件不適用我」：直接刪掉這筆待辦
async function nextActionNotApplicable(id) {
  const t = ((currentUser && currentUser.todos) || []).find(x => x.id === id);
  if (!t || !confirm(`確定「${t.title}」不適用你嗎？這件會從待辦清單刪除。`)) return;
  if (await deleteTodoById(id)) showToast('已刪除，下一件已經換上來了');
  else showToast('沒有刪除成功，請再試一次');
}

// 電腦版：星圖舞台往下讓位，避免卡片擋住站點
function layoutNextAction() {
  const map = document.getElementById('starMap');
  const box = document.getElementById('smNext');
  if (!map) return;
  if (!box || box.hidden || !window.matchMedia('(min-width: 961px)').matches) {
    map.style.removeProperty('--sm-stage-top');
    return;
  }
  const top = box.getBoundingClientRect().bottom - map.getBoundingClientRect().top + 8;
  map.style.setProperty('--sm-stage-top', `${Math.max(60, Math.round(top))}px`);
}
window.addEventListener('resize', layoutNextAction);
// 頁面切換、卡片高度改變時也重新計算
if (window.ResizeObserver) {
  const snObserver = new ResizeObserver(() => layoutNextAction());
  document.addEventListener('DOMContentLoaded', () => {
    ['starMap', 'smNext'].forEach(id => { const el = document.getElementById(id); if (el) snObserver.observe(el); });
  });
}

function nextActionAsk(id) {
  const t = ((currentUser && currentUser.todos) || []).find(x => x.id === id);
  if (!t) return;
  openAdvisorDrawer();
  document.getElementById('chatInput').value = `我要辦「${t.title}」，請一步一步告訴我怎麼做、要準備哪些資料、大概要花多少時間和錢`;
  handleChatSubmit();
}

async function nextActionDone(id) {
  await smToggleTodo(id, true);
  showToast('已標成完成，下一件最該做的事已經換上來了');
}

function openStagePanel(n, isRefresh) {
  const panel = document.getElementById('smPanel');
  const scrollY = isRefresh ? panel.scrollTop : 0;
  const stages = smComputeStages();
  const s = stages[n - 1];
  smOpenStage = n;
  document.querySelectorAll('.sm-station').forEach((el, i) => el.classList.toggle('is-open', i === n - 1));

  const pending = s.todos.filter(t => !t.completed);
  const items = s.todos.slice().sort((a, b) => a.completed - b.completed).map(t => `
    <label class="smp-item ${t.completed ? 'done' : ''}">
      <input type="checkbox" ${t.completed ? 'checked' : ''} onchange="smToggleTodo('${esc(t.id)}', this.checked)" />
      <span>
        <span class="smp-item-title">${esc(t.title)}</span>
        <span class="smp-item-meta">${esc(t.agency || '')}${!t.completed && typeof t.days_left === 'number' ? `・剩 ${t.days_left} 天` : ''}${t.source_url ? `・<a href="${esc(t.source_url)}" target="_blank" rel="noopener">官方出處 ↗</a>` : ''}</span>
      </span>
    </label>`).join('');

  let body = '';
  if (n === 1 && !s.numbersReady) {
    body += `<div class="smp-note">損益數字目前是用預設值暫估的，還不是你的真實狀況。補上客單價、成本、每天賣幾份，才能過這一關。</div>`;
  }
  body += s.total ? `<div class="smp-list">${items}</div>`
    : `<div class="smp-empty">這一關還沒有待辦。想知道「${s.name}」要準備什麼，直接問總顧問，它會幫你列出來。</div>`;

  const actions = [];
  if (n === 1 && !s.numbersReady) actions.push(`<button type="button" class="smp-btn primary" onclick="reopenHealthCheck()">補上我的數字</button>`);
  if (pending.length) actions.push(`<button type="button" class="smp-btn" onclick="smCompleteStage(${n})">這些我已經辦好了</button>`);
  actions.push(`<button type="button" class="smp-btn ${actions.length ? '' : 'primary'}" onclick="smAskStage(${n})">問總顧問</button>`);

  // 重畫面板前，先把數字卡片搬回原位，避免被 innerHTML 一起清掉
  const keepTools = document.getElementById('dashTools');
  if (keepTools) document.getElementById('dashLegacy').appendChild(keepTools);

  const progText = n === 1 && !s.numbersReady ? '先補 3 個數字' : s.done ? '已過關' : s.total ? `完成 ${s.completed} / ${s.total}` : '尚無待辦';
  const tabs = stages.map(x => `
      <button type="button" class="smp-tab ${x.n === n ? 'on' : ''}" ${x.n === n ? 'aria-current="page"' : ''} onclick="openStagePanel(${x.n})">${x.done ? '✓ ' : ''}${x.n}. ${x.name}</button>`).join('');
  panel.innerHTML = `
    <div class="smp-bar">
      <button type="button" class="smp-back" onclick="closeStagePanel()">← 回地圖</button>
      <div class="smp-tabs">${tabs}</div>
    </div>
    <div class="smp-page">
      <aside class="smp-hero">
        <img src="static/assets/stations/station-${n}.webp" alt="" />
        <div>
          <div class="smp-station">第 ${n} 關・${s.station}</div>
          <h2 class="smp-title" id="smPanelTitle">${s.name}</h2>
          <div class="smp-prog">${progText}</div>
          <div class="smp-sub">${esc(s.desc)}</div>
        </div>
      </aside>
      <main class="smp-main">
        ${body}
        <div class="smp-actions">${actions.join('')}</div>
        ${n === 1 ? costBasisHtml() : ''}
        ${n === 1 ? '<div class="smp-tools-title">你的數字與定價模擬</div><div id="smToolsSlot"></div>' : ''}
        ${n === 2 ? '<div class="smp-tools-title">競爭雷達：這條街有多少同類店？</div><div id="compRadar"></div>' : ''}
        ${n === 1 ? '<div class="smp-tools-title">錢從哪裡來：可以申請的創業補助和貸款</div><div id="fundBox"></div>' : ''}
      </main>
    </div>`;

  // 第 1 關：把原本的數字卡片和模擬器搬進來
  if (n === 1 && keepTools) document.getElementById('smToolsSlot').appendChild(keepTools);
  if (n === 2) renderCompRadar(); // 第 2 關：競爭雷達（safari 分支新增）
  if (n === 1) renderFundBox(); // 第 1 關：創業貸款與補助（safari 分支新增）

  const wasHidden = panel.hidden;
  panel.hidden = false;
  document.body.classList.add('stage-open');
  panel.scrollTop = scrollY;
  if (!isRefresh) {
    // 讓瀏覽器的「上一頁」可以回到地圖；在關卡之間切換不會越疊越多頁
    const st = { stage: n };
    if (wasHidden && !(history.state && history.state.stage)) history.pushState(st, '', `#stage-${n}`);
    else history.replaceState(st, '', `#stage-${n}`);
    panel.querySelector('.smp-back').focus({ preventScroll: true });
  }

  if (!isRefresh) {
    const seen = JSON.parse(sessionStorage.getItem('smSeenStages') || '[]');
    if (!seen.includes(n)) {
      seen.push(n); sessionStorage.setItem('smSeenStages', JSON.stringify(seen));
      mascotSay('think', s.tip, { autoHide: 6000 });
    }
  }
}

function closeStagePanel(fromBack) {
  const panel = document.getElementById('smPanel');
  const tools = document.getElementById('dashTools');
  if (tools) document.getElementById('dashLegacy').appendChild(tools);
  const opened = smOpenStage;
  panel.hidden = true;
  document.body.classList.remove('stage-open');
  smOpenStage = null;
  document.querySelectorAll('.sm-station').forEach(el => el.classList.remove('is-open'));
  if (!fromBack && history.state && history.state.stage) history.back();
  const btn = opened && document.querySelectorAll('.sm-station')[opened - 1];
  if (btn) btn.focus({ preventScroll: true });
}

window.addEventListener('popstate', e => {
  const n = e.state && e.state.stage;
  if (n && currentUser) openStagePanel(n, true);
  else if (smOpenStage) closeStagePanel(true);
});

async function smToggleTodo(id, checked) {
  const res = await fetch(`api/v1/todos/${encodeURIComponent(id)}/complete`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ completed: checked }),
  });
  const data = await res.json();
  if (data.user) { currentUser = data.user; refreshWorkspaceUI(); }
}

async function smCompleteStage(n) {
  const s = smComputeStages()[n - 1];
  const pending = s.todos.filter(t => !t.completed);
  for (const t of pending) {
    const res = await fetch(`api/v1/todos/${encodeURIComponent(t.id)}/complete`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ completed: true }),
    });
    const data = await res.json();
    if (data.user) currentUser = data.user;
  }
  refreshWorkspaceUI();
  showToast(`已把第 ${n} 關的 ${pending.length} 項標成完成，之後想改可以再取消勾選`);
}

function smAskStage(n) {
  closeStagePanel();
  openAdvisorDrawer();
  document.getElementById('chatInput').value = SM_STAGES[n - 1].ask;
  handleChatSubmit();
}

// ==================== 吉祥物：只在需要時冒泡 ====================
function mascotSay(pose, text, opts = {}) {
  const bubble = document.getElementById('smBubble');
  const img = document.getElementById('smMascotImg');
  if (!bubble || !img) return;
  clearTimeout(smBubbleTimer);
  img.src = `static/assets/mascot/mascot-${pose}.webp`;
  const acts = opts.actions ? `<div class="sm-bubble-actions">${opts.actions.map((a, i) =>
    `<button type="button" class="${i ? 'ghost' : ''}" onclick="${a.onclick}">${esc(a.label)}</button>`).join('')}</div>` : '';
  bubble.innerHTML = `${esc(text)}${acts}`;
  bubble.hidden = false;
  if (opts.autoHide) smBubbleTimer = setTimeout(mascotQuiet, opts.autoHide);
}

function mascotQuiet() {
  const bubble = document.getElementById('smBubble');
  const img = document.getElementById('smMascotImg');
  if (bubble) bubble.hidden = true;
  if (img) img.src = 'static/assets/mascot/mascot-idle.webp';
}

function mascotClick() {
  mascotQuiet();
  openAdvisorDrawer();
}

function smMaybeGreet(stages) {
  if (sessionStorage.getItem('smGreeted') === (currentUser && currentUser.email)) return;
  const hot = ((currentUser && currentUser.todos) || [])
    .filter(t => !t.completed && typeof t.days_left === 'number' && t.days_left <= 3)
    .sort((a, b) => a.days_left - b.days_left)[0];
  if (!hot) return;
  sessionStorage.setItem('smGreeted', currentUser.email);
  const short = hot.title.replace(/^(完成|申請|辦理|印製|建立)/, '').slice(0, 14);
  window.__smHotTodo = hot;
  setTimeout(() => mascotSay('point', `「${short}…」剩 ${hot.days_left} 天，要我教你怎麼辦嗎？`, {
    actions: [
      { label: '好啊', onclick: 'smAskHot()' },
      { label: '先不用', onclick: 'mascotQuiet()' },
    ],
  }), 900);
}

function smAskHot() {
  const t = window.__smHotTodo;
  mascotQuiet();
  if (!t) return;
  openAdvisorDrawer();
  document.getElementById('chatInput').value = `「${t.title}」剩 ${t.days_left} 天到期，我該怎麼辦？要準備什麼、去哪裡辦？`;
  handleChatSubmit();
}

// ==================== 吉祥物：每 20 秒主動問一次要不要幫忙 ====================
const MASCOT_EVERY = 20000, MASCOT_SHOW = 9000;
let mascotTurn = 0, mascotLast = Date.now(), mascotNow = null;

function mascotTips() {
  const stages = smComputeStages();
  const cur = stages.find(s => s.current);
  const todo = ((currentUser && currentUser.todos) || [])
    .filter(t => !t.completed && typeof t.days_left === 'number')
    .sort((a, b) => a.days_left - b.days_left)[0];
  const tips = [];
  if (todo) tips.push({ pose: 'point', say: `「${tdGuide(todo).t.slice(0, 16)}」${todo.days_left < 0 ? '已經過期了' : `剩 ${todo.days_left} 天`}，要我教你怎麼辦嗎？`,
    ask: `「${todo.title}」我該怎麼辦？要準備什麼、去哪裡辦？` });
  if (cur) tips.push({ pose: 'think', say: `你現在在「${cur.name}」這一關，要我帶你看下一步嗎？`, ask: cur.ask });
  tips.push({ pose: 'happy', say: '開店資金夠嗎？我可以幫你看看能不能申請青創貸款。', ask: '我想申請青年創業貸款，要符合什麼條件、準備什麼？' });
  tips.push({ pose: 'think', say: '稅籍登記搞不清楚嗎？我幫你看你的情況要不要辦。', ask: '以我的店型，需要辦稅籍登記嗎？' });
  tips.push({ pose: 'point', say: '怕衛生局來稽查嗎？我先幫你列出會檢查什麼。', ask: '衛生局來稽查會檢查什麼？' });
  return tips;
}

function mascotBusy() {
  const bubble = document.getElementById('smBubble');
  return !currentUser || !bubble || document.hidden || !bubble.hidden || smOpenStage
    || !document.getElementById('smMascotImg').getClientRects().length
    || document.getElementById('advisorDrawer').classList.contains('open')
    || document.querySelector('.modal-overlay.open, .modal-overlay.active, .modal-overlay.show');
}

function mascotAsk() {
  const t = mascotNow;
  mascotQuiet();
  if (!t) return;
  openAdvisorDrawer();
  document.getElementById('chatInput').value = t.ask;
  handleChatSubmit();
}

setInterval(() => {
  if (mascotBusy()) { mascotLast = Math.max(mascotLast, Date.now() - MASCOT_EVERY + 5000); return; }   // 忙完至少再等 5 秒
  if (Date.now() - mascotLast < MASCOT_EVERY) return;
  mascotLast = Date.now();
  const tips = mascotTips();
  mascotNow = tips[mascotTurn++ % tips.length];
  mascotSay(mascotNow.pose, mascotNow.say, {
    autoHide: MASCOT_SHOW,
    actions: [{ label: '好啊', onclick: 'mascotAsk()' }, { label: '先不用', onclick: 'mascotQuiet()' }],
  });
}, 1000);

// 滑鼠停在泡泡上時先不要收，讓人看完
document.addEventListener('mouseover', e => { if (e.target.closest && e.target.closest('#smBubble')) clearTimeout(smBubbleTimer); });
document.addEventListener('mouseout', e => {
  const b = e.target.closest && e.target.closest('#smBubble');
  if (b && !b.contains(e.relatedTarget)) { clearTimeout(smBubbleTimer); smBubbleTimer = setTimeout(mascotQuiet, 3000); }
});

document.addEventListener('keydown', e => { if (e.key === 'Escape' && smOpenStage && !document.querySelector('.modal-overlay.open, .modal-overlay.active, .modal-overlay.show')) closeStagePanel(); });

// ==================== 圖片點開放大（聊天、待辦證明） ====================
function openLightbox(src, alt) {
  let box = document.getElementById('lightbox');
  if (!box) {
    box = document.createElement('div');
    box.id = 'lightbox';
    box.className = 'lightbox';
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-modal', 'true');
    box.innerHTML = '<button type="button" class="lightbox-x" aria-label="關閉">×</button><img alt="" /><div class="lightbox-cap"></div>';
    box.addEventListener('click', e => { if (e.target.tagName !== 'IMG') closeLightbox(); });
    document.body.appendChild(box);
  }
  box.querySelector('img').src = src;
  box.querySelector('img').alt = alt || '';
  box.querySelector('.lightbox-cap').textContent = alt || '';
  box.classList.add('open');
  box.querySelector('.lightbox-x').focus();
}
function closeLightbox() {
  const box = document.getElementById('lightbox');
  if (box) box.classList.remove('open');
}
document.addEventListener('click', e => {
  const img = e.target.closest && e.target.closest('img.zoomable');
  if (img) { e.preventDefault(); openLightbox(img.src, img.alt); }
});
document.addEventListener('keydown', e => {
  const box = document.getElementById('lightbox');
  if (e.key === 'Escape' && box && box.classList.contains('open')) { e.stopImmediatePropagation(); closeLightbox(); }
}, true);
