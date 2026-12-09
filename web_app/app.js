/* 創途 StartupMap — 前端應用核心 (對應流程圖 A / B / C 商業級完整互動體驗) */

let appEngine = null;
let currentUser = null;
let activeTodoFilter = 'all';
let chatImageBase64 = null;
let chatImageMime = null;
let chatImageName = '';
const todoAiReviews = {};

function getTodoNotePlaceholder(title) {
  const t = title || '';
  if (/合約|報價單|著作權|契約/.test(t)) return '選填：輸入範本版本或備註（上傳圖片／PDF 可先請 AI 審閱條款）';
  if (/食品業者登錄|非登不可/.test(t)) return '輸入食品業者登錄字號（如 F-123456789-00000-0）';
  if (/責任險|保險|保單/.test(t)) return '輸入保單編號或保險有效期間';
  if (/標示|過敏原/.test(t)) return '選填：輸入包材版本或上傳標示樣張供 AI 檢核';
  if (/稅籍|營業登記|統編/.test(t)) return '輸入統一編號或國稅局核准文號';
  return '輸入核准字號、收據編號或備註（選填）';
}

const INDUSTRY_PRESETS = {
  truck: {
    brand: '山霧茶研行動吧',
    industry: '餐飲（實體餐車與街邊餐車）',
    venue: '移動餐車／路邊流動攤',
    city: '臺北市',
    channel: '週末市集展攤＋外送平台',
    stage: '籌備中（預計 1 個月內開賣）',
    budget: 180000, fixed: 22000, price: 75, varCost: 24, revenue: 115000, hours: 42,
  },
  freelance: {
    brand: '澄境品牌視覺設計室',
    industry: '個人接案與技能服務（專業勞務）',
    venue: '居家工作室／無內用備料',
    city: '高雄市',
    channel: '作品集網站＋企業專案合約',
    stage: '籌備中（預計 1 個月內開賣）',
    budget: 60000, fixed: 6500, price: 18000, varCost: 1500, revenue: 72000, hours: 35,
  },
  brand: {
    brand: '日常選物 DailySelect',
    industry: '品牌電商與代購貿易（網拍零售）',
    venue: '居家工作室／無內用備料',
    city: '臺中市',
    channel: '蝦皮賣場＋IG 直播匯款',
    stage: '已小量試賣（尚未辦理登記）',
    budget: 120000, fixed: 14000, price: 890, varCost: 460, revenue: 135000, hours: 32,
  },
  tech: {
    brand: '拾光雲端科技',
    industry: '科技新創（軟體服務・合夥團隊）',
    venue: '居家工作室／無內用備料',
    city: '臺北市',
    channel: '官網訂閱方案＋企業直銷',
    stage: '構想評估期（尚未投入資金）',
    budget: 300000, fixed: 45000, price: 3600, varCost: 400, revenue: 160000, hours: 50,
  },
  ig: {
    brand: '微光半熟手作甜點',
    industry: '餐飲烘焙（IG／網拍小本創業・手作甜點）',
    venue: '居家工作室／無內用備料',
    city: '新北市',
    channel: 'IG 社群接單＋冷藏宅配',
    stage: '籌備中（預計 1 個月內開賣）',
    budget: 50000, fixed: 8500, price: 480, varCost: 175, revenue: 65000, hours: 28,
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
  // Preserve paragraphs & line breaks cleanly
  return safe.replace(/\n/g, '<br/>');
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
  if (viewId === 'viewOnboarding' && typeof wizardStart === 'function') wizardStart();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

// ==================== 系統初始化 ====================
async function bootApp() {
  updateLiveObPreview();
  refreshDocChecklist([]);
  try {
    const res = await fetch('/api/v1/status');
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
function switchAuthTab(tab) {
  document.getElementById('authAlertError').style.display = 'none';
  document.getElementById('authAlertSuccess').style.display = 'none';
  const isLogin = tab === 'login';
  document.getElementById('segLogin').classList.toggle('active', isLogin);
  document.getElementById('segRegister').classList.toggle('active', !isLogin);
  document.getElementById('formLogin').style.display = isLogin ? 'block' : 'none';
  document.getElementById('formRegister').style.display = isLogin ? 'none' : 'block';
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
    const res = await fetch('/api/v1/auth/login', {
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
  const name = document.getElementById('regName').value.trim();
  const email = document.getElementById('regEmail').value.trim();
  const password = document.getElementById('regPassword').value;

  const res = await fetch('/api/v1/auth/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password, name }),
  });
  const data = await res.json();
  if (!res.ok) {
    document.getElementById('authAlertErrorText').textContent = data.detail || '註冊失敗';
    document.getElementById('authAlertError').style.display = 'block';
    return;
  }
  switchAuthTab('login');
  document.getElementById('loginEmail').value = email;
  document.getElementById('loginPassword').value = password;
  const okEl = document.getElementById('authAlertSuccess');
  okEl.textContent = `帳號 ${email} 已建立完成，請點擊下方按鈕登入並開始首次創業健檢。`;
  okEl.style.display = 'block';
}

async function handleGoogleAuth(asNewUser) {
  const res = await fetch('/api/v1/auth/google', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ as_new_user: asNewUser }),
  });
  const data = await res.json();
  showToast('已透過 Google 帳號完成驗證');
  routeUserAfterAuth(data.user);
}

async function enterNewbieDemo() {
  const res = await fetch('/api/v1/auth/demo-newbie', { method: 'POST' });
  const data = await res.json();
  showToast('已切換至初次創業者體驗帳號（進入創業健檢）');
  routeUserAfterAuth(data.user);
}

async function enterReturningDemo() {
  document.getElementById('loginEmail').value = 'owner@demo.tw';
  document.getElementById('loginPassword').value = '123456';
  const res = await fetch('/api/v1/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email: 'owner@demo.tw', password: '123456' }),
  });
  const data = await res.json();
  showToast('已載入「微光半熟手作甜點」管理工作區');
  routeUserAfterAuth(data.user);
}

function openResetModal() {
  document.getElementById('rstEmailInput').value = document.getElementById('loginEmail').value || 'owner@demo.tw';
  document.getElementById('modalReset').classList.add('open');
}

async function submitPasswordReset() {
  const email = document.getElementById('rstEmailInput').value.trim();
  const new_password = document.getElementById('rstPwdInput').value;
  const res = await fetch('/api/v1/auth/reset-password', {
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
  document.getElementById('authAlertError').style.display = 'none';
  document.getElementById('loginEmail').value = email;
  document.getElementById('loginPassword').value = new_password;
  const okEl = document.getElementById('authAlertSuccess');
  okEl.textContent = data.message;
  okEl.style.display = 'block';
  showToast('密碼已重設成功');
}

function routeUserAfterAuth(user) {
  currentUser = user;
  if (user.is_first_time) {
    document.getElementById('btnSkipToApp').style.display = 'none';
    showRootView('viewOnboarding');
    applyIndustryPreset('truck', document.querySelector('.preset-btn'));
  } else {
    enterWorkspace('dashboard');
  }
}

async function handleLogout() {
  await fetch('/api/v1/auth/logout', { method: 'POST' });
  currentUser = null;
  showRootView('viewAuth');
  showToast('已安全登出系統');
}

// ==================== VIEW 2: 首次創業健檢精靈 ====================
function applyIndustryPreset(key, btnEl) {
  const p = INDUSTRY_PRESETS[key];
  if (!p) return;
  wzPreset = key;
  if (wzStep === 0 && !wzDone) wizardRender();
  document.querySelectorAll('.preset-btn').forEach(b => b.classList.remove('selected'));
  if (btnEl) btnEl.classList.add('selected');

  document.getElementById('obBrand').value = p.brand;
  document.getElementById('obIndustry').value = p.industry;
  document.getElementById('obVenue').value = p.venue;
  document.getElementById('obCity').value = p.city;
  document.getElementById('obChannel').value = p.channel;
  document.getElementById('obStage').value = p.stage;
  document.getElementById('obBudget').value = p.budget;
  document.getElementById('obFixed').value = p.fixed;
  document.getElementById('obPrice').value = p.price;
  document.getElementById('obVarCost').value = p.varCost;
  document.getElementById('obRevenue').value = p.revenue;
  document.getElementById('obHours').value = p.hours;
  updateLiveObPreview();
  refreshDocChecklist([]);
}

function updateLiveObPreview() {
  const fixed = Number(document.getElementById('obFixed').value) || 0;
  const price = Number(document.getElementById('obPrice').value) || 1;
  const varCost = Number(document.getElementById('obVarCost').value) || 0;
  const rev = Number(document.getElementById('obRevenue').value) || 0;
  const hours = Math.max(Number(document.getElementById('obHours').value) || 1, 1);

  const unitMargin = price - varCost;
  const marginPct = price > 0 ? ((unitMargin / price) * 100).toFixed(1) : '0.0';
  document.getElementById('liveMargin').textContent = `${marginPct}%`;

  const badge = document.getElementById('liveWageBadge');
  const wageEl = document.getElementById('liveWage');

  if (unitMargin <= 0) {
    document.getElementById('liveBep').textContent = '無法回本';
    wageEl.textContent = '虧損';
    wageEl.style.color = '#F87171';
    badge.className = 'badge badge-crimson';
    badge.textContent = '售價低於變動成本';
    return;
  }

  const bep = Math.ceil(fixed / unitMargin);
  const estProfit = Math.round((rev / price) * unitMargin - fixed);
  const hourly = Math.round(estProfit / (hours * 4.33));

  document.getElementById('liveBep').textContent = `${bep.toLocaleString()} 件`;
  wageEl.textContent = `NT$${hourly.toLocaleString()}`;

  if (hourly < 190) {
    wageEl.style.color = '#FBBF24';
    badge.className = 'badge badge-amber';
    badge.textContent = hourly <= 0 ? '預估尚未獲利' : '低於基本時薪警示';
  } else {
    wageEl.style.color = '#34D399';
    badge.className = 'badge badge-emerald';
    badge.textContent = '獲利與時薪健康';
  }
}

async function handleOnboardingSubmit(e) {
  e.preventDefault();
  const btn = document.getElementById('btnRunOb');
  btn.disabled = true;
  const origHtml = btn.innerHTML;
  btn.textContent = '總顧問正在協同成本、財稅、法規、行銷專家產出創業地圖...';

  try {
    const payload = {
      brand_name: document.getElementById('obBrand').value.trim(),
      industry: document.getElementById('obIndustry').value.trim(),
      city: document.getElementById('obCity').value,
      venue_type: document.getElementById('obVenue').value,
      held_docs: getHeldDocs(),
      unsure_fields: getUnsureFieldLabels(),
      channel: document.getElementById('obChannel').value.trim(),
      stage: document.getElementById('obStage').value,
      startup_budget: Number(document.getElementById('obBudget').value),
      monthly_fixed_cost: Number(document.getElementById('obFixed').value),
      unit_price: Number(document.getElementById('obPrice').value),
      unit_variable_cost: Number(document.getElementById('obVarCost').value),
      expected_monthly_revenue: Number(document.getElementById('obRevenue').value),
      weekly_work_hours: Number(document.getElementById('obHours').value),
    };
    const res = await fetch('/api/v1/onboarding', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    currentUser = data.user;
    renderOnboardingReport(data.roadmap);
    showToast('個人創業地圖與合規時程已建立完成！');
  } finally {
    btn.disabled = false;
    btn.innerHTML = origHtml;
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

    <div style="padding:10px 12px;background:var(--emerald-soft);border:1px solid var(--emerald-border);border-radius:9px;font-size:13px;color:#065F46;margin-bottom:14px;">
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
  if (currentUser && currentUser.profile) {
    const p = currentUser.profile;
    document.getElementById('obBrand').value = p.brand_name || '';
    document.getElementById('obIndustry').value = p.industry || '';
    document.getElementById('obCity').value = p.city || '新北市';
    if (p.venue_type) document.getElementById('obVenue').value = p.venue_type;
    if (p.stage) document.getElementById('obStage').value = p.stage;
    document.querySelectorAll('.preset-btn').forEach(b => b.classList.remove('selected'));
    document.getElementById('obChannel').value = p.channel || '';
    document.getElementById('obBudget').value = p.startup_budget || 50000;
    document.getElementById('obFixed').value = p.monthly_fixed_cost || 8500;
    document.getElementById('obPrice').value = p.unit_price || 480;
    document.getElementById('obVarCost').value = p.unit_variable_cost || 175;
    document.getElementById('obRevenue').value = p.expected_monthly_revenue || 65000;
    document.getElementById('obHours').value = p.weekly_work_hours || 28;
    updateLiveObPreview();
    refreshDocChecklist(p.held_docs || []);
    document.getElementById('btnSkipToApp').style.display = 'inline-flex';
  }
  showRootView('viewOnboarding');
}

// ==================== VIEW 3: SAAS 創業工作區 ====================
function enterWorkspace(pageName) {
  showRootView('viewWorkspace');
  refreshWorkspaceUI();
  switchWorkspacePage(pageName || 'dashboard');
}

function switchWorkspacePage(pageName) {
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
  document.getElementById('dashWelcomeTitle').textContent = `${p.brand_name || currentUser.name} — 營運與合規總覽`;
  document.getElementById('dashWelcomeSub').textContent = `${p.city || ''}｜${p.channel || ''}｜目前階段：${p.stage || '籌備期'}`;
  document.getElementById('dashTaxBadge').textContent = tax.status || '稅籍觀察中';
  document.getElementById('dashAdvisorTip').textContent = currentUser.latest_advisor_tip || roadmap.advisor_overview || '';
  document.getElementById('dashProgLabel').textContent = `已完成 ${prog.completed} / ${prog.total} 項 (${prog.pct}%)`;
  document.getElementById('dashProgBar').style.width = `${prog.pct}%`;

  // KPIs
  document.getElementById('kpiBep').textContent = cost.break_even_units_monthly ? `${cost.break_even_units_monthly} 件` : '--';
  document.getElementById('kpiBepSub').textContent = cost.break_even_units_daily ? `約每日需售出 ${cost.break_even_units_daily} 件` : '依固定成本推算';

  const wageVal = cost.real_hourly_wage ?? 0;
  const kpiWageEl = document.getElementById('kpiWage');
  kpiWageEl.textContent = `NT$${wageVal}`;
  kpiWageEl.style.color = wageVal < 190 ? 'var(--crimson)' : 'var(--emerald)';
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

  renderDocWarning(roadmap.doc_check, document.getElementById('dashDocCard'), true);

  // Dashboard Urgent List
  const urgentContainer = document.getElementById('dashUrgentList');
  const activePending = (currentUser.todos || []).filter(t => !t.completed).slice(0, 3);
  if (!activePending.length) {
    urgentContainer.innerHTML = `
      <div style="padding:16px;background:var(--emerald-soft);border-radius:10px;color:#065F46;font-weight:600;font-size:14px;">
        所有首年合規與開賣準備事項皆已核銷完成！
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
        <button class="btn btn-secondary btn-sm" onclick="switchWorkspacePage('todos')">前往核銷</button>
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
  wageEl.style.color = wage < 190 ? 'var(--crimson)' : 'var(--emerald)';
}

// ==================== PAGE 2: AI 總顧問諮詢室 ====================
function usePromptStarter(text) {
  const input = document.getElementById('chatInput');
  input.value = text;
  input.focus();
}

function handleChatKeydown(e) {
  if (e.key === 'Enter' && !e.shiftKey) {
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

function highlightRoutedExperts(agentIds) {
  ['cost', 'tax', 'legal', 'marketing'].forEach(id => {
    const el = document.getElementById(`expCard_${id}`);
    if (el) {
      el.classList.toggle('active', (agentIds || []).includes(id));
    }
  });
}

async function handleChatSubmit(e) {
  if (e) e.preventDefault();
  const input = document.getElementById('chatInput');
  const q = input.value.trim();
  if (!q && !chatImageBase64) return;

  const btn = document.getElementById('btnSendChat');
  btn.disabled = true;

  // 立即在畫面上顯示思考中氣泡
  const stream = document.getElementById('chatStream');
  const tempDiv = document.createElement('div');
  tempDiv.className = 'msg-row assistant';
  tempDiv.innerHTML = `
    <span class="avatar">顧</span>
    <div class="msg-bubble" style="color:var(--text-muted);">
      總顧問正在判斷問題領域並調度專業子 Agent 檢索台灣法規與財稅資料庫...
    </div>
  `;
  stream.appendChild(tempDiv);
  scrollChatToBottom();

  const payload = {
    question: q,
    image_base64: chatImageBase64,
    image_mime: chatImageMime,
    image_filename: chatImageName,
  };
  input.value = '';
  clearChatPhoto();

  try {
    const res = await fetch('/api/v1/advisor/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    highlightRoutedExperts(data.routed_agents || []);
    if (data.user) {
      currentUser = data.user;
      refreshWorkspaceUI();
    }
    if (data.auto_added_referral_todo) {
      showToast('已偵測個案需求，自動將「預約真人專家諮詢」排入行動清單');
    }
  } finally {
    btn.disabled = false;
    scrollChatToBottom();
  }
}

function renderChatStream() {
  const stream = document.getElementById('chatStream');
  const history = (currentUser && currentUser.chat_history) || [];
  if (!history.length) {
    stream.innerHTML = `
      <div style="text-align:center;padding:48px 20px;color:var(--text-muted);">
        <div style="font-weight:700;font-size:16px;color:var(--text-primary);margin-bottom:6px;">開始你的第一筆創業諮詢</div>
        <div style="font-size:13.5px;">點選下方常見問題標籤，或上傳收據／合約照片，由總顧問分派四大專家為你解答。</div>
      </div>
    `;
    return;
  }

  // 點亮最後一則回覆所使用的專家
  const lastAssistant = [...history].reverse().find(m => m.role === 'assistant');
  if (lastAssistant && lastAssistant.routed_agents) {
    highlightRoutedExperts(lastAssistant.routed_agents);
  }

  const agentNameMap = { cost: '成本試算', tax: '財稅登記', legal: '法規合規', marketing: '品牌行銷' };

  stream.innerHTML = history.map((msg, idx) => {
    if (msg.role === 'user') {
      const imgHtml = msg.image_preview
        ? `<div style="margin-bottom:8px;"><img src="${esc(msg.image_preview)}" alt="上傳單據" style="max-height:140px;border-radius:8px;border:1px solid rgba(255,255,255,0.25);" /></div>`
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

    const tagsHtml = (msg.routed_agents || []).map(id =>
      `<span class="badge badge-brand" style="font-size:11px;">${esc(agentNameMap[id] || id)}</span>`
    ).join(' ');

    const citationsHtml = (msg.citations || []).length ? `
      <div class="citation-grid">
        ${msg.citations.map(c => `
          <div class="citation-pill">
            <div>
              <div style="font-weight:700;color:var(--text-primary);">${esc(c.title)}</div>
              <div style="color:var(--text-muted);font-size:11.5px;">${esc(c.agency)} ・ ${esc(c.law_article)}</div>
            </div>
            <a href="${esc(c.official_url)}" target="_blank" rel="noopener">查驗法源 ↗</a>
          </div>
        `).join('')}
      </div>
    ` : '';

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
            推薦窗口：<a href="${esc(ref.expert_url)}" target="_blank" rel="noopener" style="color:#92400E;">${esc(ref.expert_name)} ↗</a>
          </div>
          <div style="background:#FFFFFF;padding:10px 12px;border-radius:8px;border:1px solid var(--amber-border);">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
              <strong style="font-size:12.5px;">AI 已為您擬妥的諮詢提問清單：</strong>
              <button type="button" class="btn btn-secondary btn-sm" style="min-height:28px;padding:2px 10px;font-size:11.5px;" data-q="${esc(qListText)}" onclick="navigator.clipboard.writeText(this.dataset.q);showToast('已複製專家提問清單')">複製清單</button>
            </div>
            <ol style="margin:0;padding-left:18px;font-size:12.5px;">
              ${(ref.prepared_questions || []).map(q => `<li>${esc(q)}</li>`).join('')}
            </ol>
          </div>
          <div style="margin-top:10px;display:flex;justify-content:flex-end;">
            <button type="button" class="btn btn-primary btn-sm" onclick="switchWorkspacePage('todos')">前往行動清單查看預約時程 →</button>
          </div>
        </div>
      `;
    } else if (msg.suggested_todo) {
      const encodedTodo = encodeURIComponent(JSON.stringify(msg.suggested_todo));
      actionFooterHtml = `
        <div style="margin-top:14px;padding-top:12px;border-top:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
          <span style="font-size:12.5px;color:var(--text-secondary);">建議後續行動：<strong>${esc(msg.suggested_todo.title)}</strong></span>
          <div style="display:flex;gap:8px;">
            <button type="button" class="btn btn-emerald btn-sm" onclick="addSuggestedTodoFromChat('${encodedTodo}', this)">排入行動清單並追蹤</button>
          </div>
        </div>
      `;
    }

    return `
      <div class="msg-row assistant">
        <span class="avatar">顧</span>
        <div class="msg-bubble">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;flex-wrap:wrap;">
            <div style="display:flex;gap:5px;flex-wrap:wrap;">${tagsHtml}</div>
            <span style="font-size:11.5px;color:var(--text-muted);">${esc(msg.timestamp || '')}</span>
          </div>
          <div>${formatRichText(msg.content)}</div>
          ${citationsHtml}
          ${actionFooterHtml}
        </div>
      </div>
    `;
  }).join('');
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
  const res = await fetch('/api/v1/todos', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  currentUser = data.user;
  refreshWorkspaceUI();
  showToast('已加入行動清單，為你跳轉至時程管理');
  switchWorkspacePage('todos');
}

async function clearChatHistory() {
  const res = await fetch('/api/v1/advisor/history', { method: 'DELETE' });
  const data = await res.json();
  currentUser = data.user;
  renderChatStream();
  showToast('對話紀錄已清空');
}

// ==================== PAGE 3: 行動清單、推播中心、延後3天與憑證核銷 ====================
function setTodoFilter(filterKey, btnEl) {
  activeTodoFilter = filterKey;
  document.querySelectorAll('.filter-pill').forEach(b => b.classList.remove('active'));
  if (btnEl) btnEl.classList.add('active');
  renderTodosPage();
}

function renderTodosPage() {
  if (!currentUser) return;
  const prog = currentUser.progress || {};
  document.getElementById('yearOneCertBanner').style.display = prog.all_completed ? 'flex' : 'none';
  document.getElementById('todosAdvisorNextTip').textContent =
    currentUser.latest_advisor_tip || '請依到期日優先順序完成申辦並上傳收據或核准函核銷。';

  const allTodos = currentUser.todos || [];
  const filtered = allTodos.filter(t => {
    if (activeTodoFilter === 'urgent') return !t.completed && t.needs_7day_push;
    if (activeTodoFilter === 'done') return t.completed;
    if (activeTodoFilter === '法規合規') return t.category === '法規合規';
    if (activeTodoFilter === '財稅登記') return t.category === '財稅登記';
    if (activeTodoFilter === 'other') return !['法規合規', '財稅登記'].includes(t.category);
    return true;
  });

  const wrapper = document.getElementById('todosListWrapper');
  if (!filtered.length) {
    wrapper.innerHTML = `
      <div class="card" style="text-align:center;color:var(--text-muted);padding:36px 20px;">
        此篩選分類下目前無待辦項目。
      </div>
    `;
  } else {
    wrapper.innerHTML = filtered.map(td => {
      const catBadge = td.category === '法規合規' ? 'badge-crimson'
        : td.category === '財稅登記' ? 'badge-amber'
        : td.category === '轉介真人專家' ? 'badge-brand' : 'badge-emerald';

      return `
        <div class="task-card ${td.completed ? 'completed' : ''} ${td.needs_7day_push ? 'urgent' : ''}">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;">
            <div class="task-title" style="font-weight:700;font-size:15px;">${esc(td.title)}</div>
            <span class="badge ${catBadge}">${esc(td.category)}</span>
          </div>

          <div style="display:flex;flex-wrap:wrap;gap:12px;font-size:12.5px;color:var(--text-muted);margin-top:8px;">
            <span>主管機關：${esc(td.agency)}</span>
            <span>期限：<strong class="num" style="color:var(--text-primary);">${esc(td.due_date)}</strong>（${td.completed ? '已結案' : `剩 ${td.days_left} 天`}${td.postponed_count ? `・已順延 ${td.postponed_count} 次` : ''}）</span>
            <a href="${esc(td.source_url)}" target="_blank" rel="noopener" style="color:var(--brand);font-weight:700;text-decoration:none;">${esc(td.source_label || '官方申辦連結')} ↗</a>
          </div>

          ${td.note ? `<div style="margin-top:8px;font-size:12.5px;color:var(--crimson);background:var(--crimson-soft);padding:7px 10px;border-radius:7px;">風險提示：${esc(td.note)}</div>` : ''}

          ${!td.completed ? `
            <div style="margin-top:12px;padding-top:12px;border-top:1px solid var(--border);display:flex;flex-direction:column;gap:10px;">
              <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
                <label class="btn btn-secondary btn-sm" style="cursor:pointer;">
                  <svg class="icon icon-sm" viewBox="0 0 24 24"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>
                  <span id="fileLbl_${td.id}">選擇憑證／合約檔案（圖或 PDF）</span>
                  <input type="file" id="proofFile_${td.id}" accept="image/*,.pdf" style="display:none;" onchange="updateProofFileName('${td.id}', this)" />
                </label>
                <input type="text" id="proofNote_${td.id}" placeholder="${esc(getTodoNotePlaceholder(td.title))}" style="flex:1;min-width:190px;font-size:13px;padding:7px 11px;border:1px solid var(--border-strong);border-radius:8px;" />
              </div>

              <div id="aiReviewBox_${td.id}">${todoAiReviews[td.id] ? buildAiReviewHtml(todoAiReviews[td.id]) : ''}</div>

              <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
                <div style="display:flex;gap:8px;flex-wrap:wrap;">
                  <button type="button" id="btnReview_${td.id}" class="btn btn-primary btn-sm" onclick="reviewTodoProofWithAI('${td.id}')">
                    <svg class="icon icon-sm" viewBox="0 0 24 24"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
                    AI 審閱憑證
                  </button>
                  <button type="button" class="btn btn-emerald btn-sm" onclick="verifyCompleteTodo('${td.id}')">
                    <svg class="icon icon-sm" viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"/></svg>
                    上傳核銷並更新地圖
                  </button>
                  <button type="button" class="btn btn-amber btn-sm" onclick="snoozeTodo3Days('${td.id}')">
                    尚未完成・順延 3 天
                  </button>
                </div>
                <div style="display:flex;gap:6px;">
                  <button type="button" class="btn btn-ghost btn-sm" onclick="sendPushReminder('${td.id}', 'LINE')">LINE 提醒</button>
                  <button type="button" class="btn btn-ghost btn-sm" onclick="sendPushReminder('${td.id}', 'Email')">Email 提醒</button>
                </div>
              </div>
            </div>
          ` : `
            <div style="margin-top:10px;padding-top:10px;border-top:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
              <div style="display:flex;align-items:center;gap:10px;font-size:12.5px;color:var(--emerald);font-weight:600;">
                ${td.proof_image_preview ? `<img src="${esc(td.proof_image_preview)}" alt="核銷憑證" style="height:36px;border-radius:5px;border:1px solid var(--emerald-border);" />` : ''}
                <span>已歸檔憑證：${esc(td.proof_filename || '線上簽核')}${td.proof_note ? `（${esc(td.proof_note)}）` : ''}</span>
              </div>
              <button type="button" class="btn btn-ghost btn-sm" onclick="undoCompleteTodo('${td.id}')">撤銷完成</button>
            </div>
          `}
        </div>
      `;
    }).join('');
  }

  renderPushPhoneLogs();
}

function updateProofFileName(todoId, input) {
  const lbl = document.getElementById(`fileLbl_${todoId}`);
  if (lbl && input.files && input.files[0]) {
    lbl.textContent = input.files[0].name;
  }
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

async function reviewTodoProofWithAI(todoId) {
  const fileEl = document.getElementById(`proofFile_${todoId}`);
  const noteEl = document.getElementById(`proofNote_${todoId}`);
  const box = document.getElementById(`aiReviewBox_${todoId}`);
  const btn = document.getElementById(`btnReview_${todoId}`);
  const file = fileEl && fileEl.files && fileEl.files[0];

  if (!file) {
    showToast('請先點「選擇憑證／合約檔案」上傳圖片或 PDF');
    return;
  }
  if (file.size > 6 * 1024 * 1024) {
    showToast('檔案超過 6MB，請壓縮後再交由 AI 審閱');
    return;
  }

  const origHtml = btn ? btn.innerHTML : '';
  if (btn) { btn.disabled = true; btn.textContent = 'AI 讀檔審閱中...'; }
  if (box) {
    box.innerHTML = '<div class="ai-rev-card warn"><div class="ai-rev-sum">AI 正在讀取檔案內容並比對必備欄位與條款，請稍候...</div></div>';
  }

  try {
    const dataUrl = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = ev => resolve(ev.target.result);
      reader.onerror = () => reject(new Error('讀取檔案失敗'));
      reader.readAsDataURL(file);
    });
    const base64 = String(dataUrl).split(',')[1] || '';
    const mime = file.type || (file.name.toLowerCase().endsWith('.pdf') ? 'application/pdf' : 'image/jpeg');

    const res = await fetch(`/api/v1/todos/${todoId}/review`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        file_base64: base64,
        file_mime: mime,
        filename: file.name,
        proof_note: noteEl ? noteEl.value.trim() : '',
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || '審閱失敗');
    const rev = data.review;
    todoAiReviews[todoId] = rev;
    if (box) box.innerHTML = buildAiReviewHtml(rev);
    if (rev.extracted_note && noteEl && !noteEl.value.trim()) {
      noteEl.value = rev.extracted_note;
    }
    showToast(rev.passed ? 'AI 審閱通過！可直接點擊「上傳核銷並更新地圖」' : `AI 審閱完成：${rev.verdict}`);
  } catch (err) {
    if (box) box.innerHTML = `<div class="ai-rev-card danger"><div class="ai-rev-sum">審閱失敗：${esc(err.message || '請稍後再試')}</div></div>`;
  } finally {
    if (btn) { btn.disabled = false; btn.innerHTML = origHtml; }
  }
}

async function verifyCompleteTodo(todoId) {
  const fileEl = document.getElementById(`proofFile_${todoId}`);
  const noteEl = document.getElementById(`proofNote_${todoId}`);
  const note = noteEl ? noteEl.value.trim() : '';
  const file = fileEl && fileEl.files && fileEl.files[0];

  const sendCompletion = async (filename, previewData) => {
    const res = await fetch(`/api/v1/todos/${todoId}/complete`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        completed: true,
        proof_filename: filename,
        proof_note: note,
        proof_image_preview: previewData,
      }),
    });
    const data = await res.json();
    currentUser = data.user;
    refreshWorkspaceUI();
    showToast('憑證核銷完成！總顧問已更新你的下一步導航');
  };

  if (file && file.type.startsWith('image/')) {
    const reader = new FileReader();
    reader.onload = ev => sendCompletion(file.name, ev.target.result);
    reader.readAsDataURL(file);
  } else {
    await sendCompletion(file ? file.name : '', '');
  }
}

async function undoCompleteTodo(todoId) {
  const res = await fetch(`/api/v1/todos/${todoId}/complete`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ completed: false }),
  });
  const data = await res.json();
  currentUser = data.user;
  refreshWorkspaceUI();
}

async function snoozeTodo3Days(todoId) {
  const res = await fetch(`/api/v1/todos/${todoId}/postpone`, { method: 'POST' });
  const data = await res.json();
  currentUser = data.user;
  refreshWorkspaceUI();
  showToast('已將期限順延 3 天，系統將於期限前持續推播追蹤');
}

async function sendPushReminder(todoId, channel) {
  const res = await fetch(`/api/v1/todos/${todoId}/notify`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ channel }),
  });
  const data = await res.json();
  currentUser = data.user;
  renderPushPhoneLogs();
  showToast(`已發送 ${channel} 到期前推播通知`);
}

function renderPushPhoneLogs() {
  const box = document.getElementById('pushPhoneBody');
  const logs = (currentUser && currentUser.push_logs) || [];
  if (!logs.length) {
    box.innerHTML = `
      <div class="line-card">
        <div style="font-weight:700;color:#059669;margin-bottom:4px;">自動推播排程待命中</div>
        <div style="color:var(--text-secondary);">凡距離到期日 7 天內之必辦事項，系統將自動發送申辦入口與罰則提醒通知。</div>
      </div>
    `;
    return;
  }

  box.innerHTML = logs.map(item => `
    <div class="line-card">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
        <span class="badge ${item.channel === 'LINE' ? 'badge-emerald' : 'badge-brand'}">${esc(item.channel)} 推播通知</span>
        <span class="num" style="font-size:11px;color:var(--text-muted);">${esc(item.time)}</span>
      </div>
      <div style="font-weight:700;margin-bottom:4px;">期限前提醒：${esc(item.title)}</div>
      <div style="font-size:12px;color:var(--text-secondary);">
        主管機關：${esc(item.agency)}<br/>
        法定／建議期限：<strong class="num">${esc(item.due_date)}</strong>
      </div>
      <div style="margin-top:8px;padding-top:6px;border-top:1px solid var(--border);font-size:11.5px;color:var(--brand);font-weight:600;">
        完成後請回工作區上傳核准函核銷；若尚在辦理中可點選順延 3 天。
      </div>
    </div>
  `).join('');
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
  const agency = document.getElementById('customTodoAgency').value.trim() || '創業者自主排程';

  const res = await fetch('/api/v1/todos', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title, category, agency, due_days }),
  });
  const data = await res.json();
  currentUser = data.user;
  document.getElementById('customTodoTitle').value = '';
  document.getElementById('customTodoAgency').value = '';
  closeModal('modalAddTodo');
  refreshWorkspaceUI();
  showToast('已新增至行動清單');
}

function openEngineModal() {
  if (appEngine) {
    document.getElementById('engProviderSelect').value = appEngine.provider || 'gemini';
    toggleEngineInputs();
  }
  document.getElementById('modalEngine').classList.add('open');
}

function toggleEngineInputs() {
  const p = document.getElementById('engProviderSelect').value;
  document.getElementById('engGeminiGroup').style.display = p === 'gemini' ? 'flex' : 'none';
  document.getElementById('engAupGroup').style.display = p !== 'gemini' ? 'block' : 'none';
  if (p === 'aup_vllm') {
    document.getElementById('engAupUrl').value = 'http://localhost:8001/v1';
    document.getElementById('engAupModel').value = 'Qwen/Qwen2.5-7B-Instruct';
  } else if (p === 'aup_ollama') {
    document.getElementById('engAupUrl').value = 'http://localhost:11434/v1';
    document.getElementById('engAupModel').value = 'qwen2.5:7b';
  }
}

async function saveEngineConfig() {
  const provider = document.getElementById('engProviderSelect').value;
  const res = await fetch('/api/v1/config', {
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


// ==================== 營業場地與文件檢核 ====================
let docRefreshTimer = null;

function getHeldDocs() {
  return Array.from(wzHeld);
}

async function fetchDocCheck(heldDocs) {
  const res = await fetch('/api/v1/compliance/check', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      venue_type: document.getElementById('obVenue').value,
      industry: document.getElementById('obIndustry').value.trim(),
      held_docs: heldDocs,
      expected_monthly_revenue: Number(document.getElementById('obRevenue').value) || 0,
    }),
  });
  return res.json();
}

// heldOverride: 傳入陣列則以該清單為已勾選；未傳入則保留目前勾選
function refreshDocChecklist(heldOverride) {
  clearTimeout(docRefreshTimer);
  docRefreshTimer = setTimeout(async () => {
    const box = document.getElementById('obDocChecklist');
    if (!box) return;
    const held = Array.isArray(heldOverride) ? heldOverride : getHeldDocs();
    wzHeld = new Set(held);
    try {
      const data = await fetchDocCheck(held);
      box.innerHTML = (data.items || []).map(it => `
        <label class="doc-check-item ${it.held ? 'held' : ''}">
          <input type="checkbox" value="${esc(it.id)}" ${it.held ? 'checked' : ''} onchange="onDocToggle()" />
          <span style="flex:1;">
            ${esc(it.label)}
            <small>${esc(it.agency)}・${esc(it.law)}</small>
            <input type="text" class="doc-proof-input" data-doc-id="${esc(it.id)}" placeholder="選填：輸入登錄字號、保單編號或備註（填寫即自動勾選）" oninput="onDocProofInput(this)" onclick="event.stopPropagation()" />
          </span>
        </label>
      `).join('') || '<div style="font-size:13px;color:var(--text-muted);">此產業與場地組合暫無強制性證明文件需檢核。</div>';
      renderDocWarning(data, document.getElementById('obDocWarning'), false);
    } catch (err) { /* 離線時略過 */ }
  }, 150);
}

function onDocProofInput(inputEl) {
  const label = inputEl.closest('.doc-check-item');
  const cb = label && label.querySelector('input[type=checkbox]');
  if (cb && inputEl.value.trim().length > 0 && !cb.checked) {
    cb.checked = true;
    onDocToggle();
  }
}

async function onDocToggle() {
  const held = getHeldDocs();
  document.querySelectorAll('#obDocChecklist .doc-check-item').forEach(l => {
    l.classList.toggle('held', l.querySelector('input').checked);
  });
  try {
    renderDocWarning(await fetchDocCheck(held), document.getElementById('obDocWarning'), false);
  } catch (err) { /* ignore */ }
}

function renderDocWarning(data, container, compact) {
  if (!container) return;
  if (!data || !data.total) { container.innerHTML = ''; return; }
  const missing = data.missing || [];
  if (!missing.length) {
    container.innerHTML = `<div class="doc-warn-card ok"><div class="doc-warn-head"><span>文件齊備：${data.total} / ${data.total} 項皆已備妥</span><span class="badge badge-emerald">合規準備完成</span></div></div>`;
    return;
  }
  const items = missing.map(m => `
    <div class="doc-warn-item">
      <strong>缺少：${esc(m.label)}</strong>
      <div class="pen">未辦理後果：${esc(m.penalty)}</div>
      <div class="src">${esc(m.agency)}・${esc(m.law)}・<a href="${esc(m.url)}" target="_blank" rel="noopener">官方出處 ↗</a></div>
    </div>
  `).join('');
  container.innerHTML = `
    <div class="doc-warn-card ${data.level === 'danger' ? 'danger' : 'warn'}" ${compact ? 'style="margin-bottom:16px;"' : ''}>
      <div class="doc-warn-head">
        <span>⚠ 文件缺漏警示：尚缺 ${missing.length} 項（已備 ${data.held_count} / ${data.total}，${data.readiness_pct}%）</span>
        <span class="badge ${data.level === 'danger' ? 'badge-crimson' : 'badge-amber'}">${esc(data.venue_type || '')}</span>
      </div>
      <div style="font-size:12.5px;color:var(--text-secondary);">開賣前請優先補齊，以下為未辦理可能面臨的處罰或風險：</div>
      ${items}
    </div>`;
}

// ==================== 逐題問答精靈（取代一次性長表單） ====================
var wzStep = 0;
var wzPreset = null;
var wzDone = false;
var wzHeld = new Set();
var wzUnsure = new Set();
var wzDocItems = [];

const WZ_PRESET_FIELD_MAP = {
  obBudget: 'budget',
  obFixed: 'fixed',
  obPrice: 'price',
  obVarCost: 'varCost',
  obRevenue: 'revenue',
  obHours: 'hours',
};

function getUnsureFieldLabels() {
  return WZ_STEPS.filter(s => wzUnsure.has(s.key) && s.label).map(s => s.label);
}

function getPresetRefValue(stepKey) {
  const preset = INDUSTRY_PRESETS[wzPreset || 'truck'] || INDUSTRY_PRESETS.truck;
  const field = WZ_PRESET_FIELD_MAP[stepKey];
  return field && preset ? preset[field] : Number(wzVal(stepKey) || 0);
}

const WZ_PRESETS = [
  { key: 'truck', name: '實體餐車與街邊餐車', meta: '市集／路邊擺攤・資料最完整', tag: '完整示範' },
  { key: 'freelance', name: '個人接案與技能服務', meta: '設計、顧問、教學等勞務', tag: '通用範本' },
  { key: 'brand', name: '品牌電商與代購貿易', meta: '蝦皮、官網、直播販售', tag: '通用範本' },
  { key: 'tech', name: '科技新創與合夥團隊', meta: '軟體服務、合夥出資', tag: '通用範本' },
  { key: 'ig', name: 'IG／網拍小本創業', meta: '社群接單、宅配出貨', tag: '通用範本' },
];

const WZ_VENUE_HINTS = {
  '移動餐車／路邊流動攤': '開餐車或推攤車到不同地點販售',
  '市集／商圈固定攤位': '在市集、夜市或商圈有固定攤位',
  '百貨／商場快閃櫃': '在百貨或商場短期設櫃',
  '有門市的實體店面（一樓／街邊店）': '有自己租下的店面',
  '居家工作室／無內用備料': '在家製作或工作，網路接單',
};

const WZ_STEPS = [
  { key: 'preset', type: 'preset', q: '先選一個最接近你的經營模式', hint: '選完會自動帶入範例數字，後面每一題都可以改。' },
  { key: 'obBrand', type: 'text', label: '品牌名稱', q: '你的品牌或店名叫什麼？', hint: '還沒想好也沒關係，先填暫定名稱。', placeholder: '例如：山霧茶研行動吧' },
  { key: 'obIndustry', type: 'text', label: '產業', q: '用一句話描述你賣什麼？', hint: '系統會用它判斷適用的食安與稅務規範。', placeholder: '例如：餐飲（實體餐車）',
    suggestions: ['餐飲（實體餐車與街邊餐車）', '餐飲烘焙（手作甜點）', '服飾選物電商', '個人設計接案', '軟體服務'] },
  { key: 'obVenue', type: 'choice', label: '營業場地', q: '你主要在哪裡營業？', hint: '不同場地的稅籍、食安與路權規範差異很大。', hints: WZ_VENUE_HINTS },
  { key: 'obCity', type: 'choice', label: '縣市', q: '在哪個縣市營運？', hint: '全台 22 縣市，由北到南排列，用來配對地方青創補助與資源。', compact: true },
  { key: 'obChannel', type: 'text', label: '販售與收款', q: '主要怎麼賣、怎麼收款？', hint: '可以點下方建議快速填入。', placeholder: '例如：週末市集＋外送平台',
    suggestions: ['週末市集展攤＋外送平台', 'IG 私訊接單＋匯款', '蝦皮賣場', '實體店面現場收款', '企業專案合約'] },
  { key: 'obStage', type: 'choice', label: '創業階段', q: '目前進行到哪個階段？', hint: '' },
  { key: 'obBudget', type: 'number', label: '啟動預算', q: '啟動總預算大約多少？', unit: 'NT$', hint: '設備、裝修、首批備料等一次性支出。', min: 1 },
  { key: 'obFixed', type: 'number', label: '每月固定成本', q: '每個月固定要付的成本大約多少？', unit: 'NT$／月', hint: '租金、攤位費、車貸、水電雜支等，不論賣多少都要付的錢。', min: 0 },
  { key: 'obPrice', type: 'number', label: '客單價', q: '平均一位客人花多少錢？', unit: 'NT$', hint: '也就是客單價。', min: 1 },
  { key: 'obVarCost', type: 'number', label: '每單變動成本', q: '每賣出一單，原料加包材大約多少錢？', unit: 'NT$', hint: '賣越多、花越多的那部分成本。', min: 0 },
  { key: 'obRevenue', type: 'number', label: '預估月營收', q: '開賣初期，你預估每月營收多少？', unit: 'NT$／月', hint: '也會用來判斷是否達到營業稅起徵點。', min: 1 },
  { key: 'obHours', type: 'number', label: '每週工時', q: '每週大約投入多少小時？', unit: '小時／週', hint: '包含備料、移動、擺攤、收攤與客服時間。', min: 1, max: 120 },
  { key: 'docs', type: 'docs', label: '已備文件', q: '以下文件你已經備妥哪些？', hint: '勾選已有的項目，系統會標出還缺什麼與未辦理的罰則。都還沒有就直接按「下一題」。' },
  { key: 'review', type: 'review', q: '最後確認一下你的資料', hint: '點任一列可以回去修改。' },
];

const WZ_DOCS_INDEX = WZ_STEPS.findIndex(s => s.type === 'docs');

function wzVal(id) { const el = document.getElementById(id); return el ? el.value : ''; }
function wzSet(id, v) {
  const el = document.getElementById(id);
  if (!el) return;
  el.value = v;
  updateLiveObPreview();
}

function wizardStart() {
  wzStep = 0;
  wzDone = false;
  wzUnsure = new Set();
  wizardRender();
}

function wizardRender() {
  const box = document.getElementById('obWizard');
  if (!box) return;
  const warn = document.getElementById('obDocWarning');
  if (warn) warn.style.display = (wzDone || wzStep >= WZ_DOCS_INDEX) ? '' : 'none';

  if (wzDone) {
    box.innerHTML = `
      <div class="wz-body" style="text-align:center;padding:30px 10px;">
        <div style="font-size:40px;">🎉</div>
        <h2 class="wz-q" style="margin-top:8px;">你的創業地圖已產出！</h2>
        <p class="wz-hint">總顧問的分析摘要與必辦清單在右側，進入工作區後可追蹤每一項進度。</p>
        <div style="display:flex;gap:10px;justify-content:center;flex-wrap:wrap;margin-top:10px;">
          <button type="button" class="btn btn-secondary" onclick="wzDone=false;wzStep=WZ_STEPS.length-1;wizardRender();">回頭修改</button>
          <button type="button" class="btn btn-primary" onclick="enterWorkspace('dashboard')">進入創業管理工作區 →</button>
        </div>
      </div>`;
    return;
  }

  const step = WZ_STEPS[wzStep];
  const total = WZ_STEPS.length;
  const pct = Math.round((wzStep / (total - 1)) * 100);
  let body = '';

  if (step.type === 'preset') {
    body = `<div class="wz-options">${WZ_PRESETS.map(p => `
      <button type="button" class="wz-option ${wzPreset === p.key ? 'selected' : ''}" onclick="wizardPickPreset('${p.key}')">
        <span class="wz-opt-row"><span>${esc(p.name)}</span><span class="wz-tag ${p.tag === '完整示範' ? 'hot' : ''}">${esc(p.tag)}</span></span>
        <small>${esc(p.meta)}</small>
      </button>`).join('')}</div>`;
  } else if (step.type === 'text') {
    body = `<input id="wzInput" class="wz-input" type="text" value="${esc(wzVal(step.key))}" placeholder="${esc(step.placeholder || '')}" onkeydown="wizardKey(event)" />
      ${step.suggestions ? `<div class="wz-chips">${step.suggestions.map(s =>
        `<button type="button" class="starter-chip" data-v="${esc(s)}" onclick="document.getElementById('wzInput').value=this.dataset.v;document.getElementById('wzInput').focus();">${esc(s)}</button>`).join('')}</div>` : ''}`;
  } else if (step.type === 'number') {
    const refVal = getPresetRefValue(step.key);
    const isUnsure = wzUnsure.has(step.key);
    body = `<div class="wz-num-wrap">
        <input id="wzInput" class="wz-input" type="number" inputmode="numeric" min="${step.min ?? 0}" ${step.max ? `max="${step.max}"` : ''} value="${esc(wzVal(step.key))}" onkeydown="wizardKey(event)" oninput="wzUnsure.delete('${step.key}');wzSet('${step.key}', this.value)" />
        <span class="wz-unit">${esc(step.unit || '')}</span>
      </div>
      <button type="button" class="wz-unsure-btn ${isUnsure ? 'selected' : ''}" onclick="wizardMarkUnsure('${step.key}')">
        <span>還不清楚</span>
        <small>先用同業參考值（${Number(refVal).toLocaleString()} ${esc(step.unit || '')}）估算並跳下一題</small>
      </button>`;
  } else if (step.type === 'choice') {
    const sel = document.getElementById(step.key);
    const cur = wzVal(step.key);
    const opts = Array.from(sel.options).map(o => o.value);
    body = `<div class="wz-options ${step.compact ? 'compact' : ''}">${opts.map(v => `
      <button type="button" class="wz-option ${v === cur ? 'selected' : ''}" data-v="${esc(v)}" onclick="wizardPickChoice('${step.key}', this.dataset.v)">
        <span>${esc(v)}</span>
        ${step.hints && step.hints[v] ? `<small>${esc(step.hints[v])}</small>` : ''}
      </button>`).join('')}</div>`;
  } else if (step.type === 'docs') {
    const isUnsure = wzUnsure.has('docs');
    body = `<div id="wzDocs" class="wz-options"><div class="wz-hint">載入適用文件中...</div></div>
      <button type="button" class="wz-unsure-btn ${isUnsure ? 'selected' : ''}" onclick="wizardMarkUnsure('docs')">
        <span>還不清楚／目前都還沒有</span>
        <small>先保留全部必備項目與罰則提醒，之後再逐項補齊</small>
      </button>`;
    wizardLoadDocs();
  } else if (step.type === 'review') {
    const rows = WZ_STEPS.map((s, i) => {
      if (!s.label) return '';
      let v;
      const unsureTag = wzUnsure.has(s.key) ? '<span class="wz-unsure-badge">還不清楚・參考估算</span>' : '';
      if (s.type === 'docs') v = wzUnsure.has('docs') ? '尚未確認（先列全部必備文件）' : `已備 ${wzHeld.size} 項`;
      else if (s.type === 'number') v = `${Number(wzVal(s.key) || 0).toLocaleString()} ${s.unit || ''}`;
      else v = wzVal(s.key) || '（未填）';
      return `<div class="wz-review-row" onclick="wzStep=${i};wizardRender();">
        <span>${esc(s.label)}</span><strong>${unsureTag}${esc(v)}<span class="wz-edit">修改</span></strong></div>`;
    }).join('');
    body = `<div>${rows}</div>`;
  }

  const isReview = step.type === 'review';
  box.innerHTML = `
    <div class="wz-top"><span>第 ${wzStep + 1} / ${total} 題</span><span>${pct}%</span></div>
    <div class="wz-bar"><div style="width:${pct}%"></div></div>
    <div class="wz-body" key="${wzStep}">
      <h2 class="wz-q">${esc(step.q)}</h2>
      ${step.hint ? `<p class="wz-hint">${esc(step.hint)}</p>` : ''}
      ${body}
      <div id="wzError" class="wz-error"></div>
    </div>
    <div class="wz-nav">
      <button type="button" class="btn btn-ghost" ${wzStep === 0 ? 'style="visibility:hidden;"' : ''} onclick="wizardBack()">← 上一題</button>
      ${isReview
        ? `<button type="button" id="wzSubmit" class="btn btn-primary" style="min-height:46px;" onclick="wizardSubmit(this)">產出我的創業地圖</button>`
        : `<button type="button" class="btn btn-primary" onclick="wizardNext()">下一題 →</button>`}
    </div>`;

  const inp = document.getElementById('wzInput');
  if (inp) { inp.focus(); if (inp.type === 'text') inp.setSelectionRange(inp.value.length, inp.value.length); }
}

function wizardError(msg) {
  const el = document.getElementById('wzError');
  if (el) el.textContent = msg;
}

function wizardKey(e) {
  if (e.key === 'Enter') { e.preventDefault(); wizardNext(); }
}

function wizardPickPreset(key) {
  const idx = WZ_PRESETS.findIndex(p => p.key === key);
  const hiddenBtn = document.querySelectorAll('.preset-btn')[idx];
  applyIndustryPreset(key, hiddenBtn);
  wzHeld = new Set();
  wzUnsure = new Set();
  setTimeout(() => { wzStep = 1; wizardRender(); }, 180);
}

function wizardMarkUnsure(stepKey) {
  wzUnsure.add(stepKey);
  if (stepKey === 'docs') {
    wzHeld = new Set();
    fetchDocCheck([]).then(d => renderDocWarning(d, document.getElementById('obDocWarning'), false)).catch(() => {});
  } else {
    const refVal = getPresetRefValue(stepKey);
    wzSet(stepKey, refVal);
  }
  if (wzStep < WZ_STEPS.length - 1) {
    wzStep += 1;
    wizardRender();
  }
}

function wizardPickChoice(id, v) {
  wzSet(id, v);
  if (id === 'obVenue') wzHeld = new Set();
  document.querySelectorAll('#obWizard .wz-option').forEach(b => b.classList.toggle('selected', b.dataset.v === v));
  setTimeout(() => wizardNext(), 180);
}

function wizardNext() {
  const step = WZ_STEPS[wzStep];
  if (step.type === 'preset' && !wzPreset && !wzVal('obBrand').trim()) {
    wizardError('請先選擇一個經營模式');
    return;
  }
  if (step.type === 'text') {
    const v = document.getElementById('wzInput').value.trim();
    if (!v) { wizardError('這一題需要填寫喔'); return; }
    wzSet(step.key, v);
    if (step.key === 'obIndustry') wzHeld = new Set();
  }
  if (step.type === 'number') {
    const raw = document.getElementById('wzInput').value;
    const n = Number(raw);
    if (raw === '' || Number.isNaN(n)) { wizardError('請輸入數字'); return; }
    if (n < (step.min ?? 0)) { wizardError(step.min > 0 ? '請輸入大於 0 的數字' : '數字不能是負的'); return; }
    if (step.max && n > step.max) { wizardError(`請輸入 ${step.max} 以內的數字`); return; }
    wzSet(step.key, n);
  }
  if (wzStep < WZ_STEPS.length - 1) {
    wzStep += 1;
    wizardRender();
  }
}

function wizardBack() {
  if (wzStep > 0) { wzStep -= 1; wizardRender(); }
}

async function wizardLoadDocs() {
  try {
    const data = await fetchDocCheck(Array.from(wzHeld));
    wzDocItems = data.items || [];
    const validIds = new Set(wzDocItems.map(i => i.id));
    wzHeld = new Set(Array.from(wzHeld).filter(id => validIds.has(id)));
    renderDocWarning(data, document.getElementById('obDocWarning'), false);
    const box = document.getElementById('wzDocs');
    if (!box) return;
    if (!wzDocItems.length) {
      box.innerHTML = '<div class="wz-hint">依你的產業與場地，目前沒有需要檢核的強制文件，直接按「下一題」即可。</div>';
      return;
    }
    box.innerHTML = wzDocItems.map(it => `
      <button type="button" class="wz-option wz-doc ${wzHeld.has(it.id) ? 'selected' : ''}" data-id="${esc(it.id)}" onclick="wizardToggleDoc(this)">
        <span class="wz-opt-row"><span>${esc(it.label)}</span><span class="wz-check">${wzHeld.has(it.id) ? '✓' : ''}</span></span>
        <small>${esc(it.agency)}・${esc(it.law)}</small>
      </button>`).join('');
  } catch (err) {
    const box = document.getElementById('wzDocs');
    if (box) box.innerHTML = '<div class="wz-hint">文件清單暫時無法載入，可直接按「下一題」。</div>';
  }
}

async function wizardToggleDoc(btn) {
  const id = btn.dataset.id;
  wzUnsure.delete('docs');
  if (wzHeld.has(id)) wzHeld.delete(id); else wzHeld.add(id);
  const on = wzHeld.has(id);
  btn.classList.toggle('selected', on);
  btn.querySelector('.wz-check').textContent = on ? '✓' : '';
  try {
    renderDocWarning(await fetchDocCheck(Array.from(wzHeld)), document.getElementById('obDocWarning'), false);
  } catch (err) { /* ignore */ }
}

async function wizardSubmit(btn) {
  btn.disabled = true;
  btn.textContent = '總顧問正在分析，約需 10～20 秒...';
  try {
    await handleOnboardingSubmit({ preventDefault() {} });
    wzDone = true;
    wizardRender();
    const panel = document.getElementById('obReportPanel');
    if (panel && window.innerWidth < 900) panel.scrollIntoView({ behavior: 'smooth' });
  } catch (err) {
    btn.disabled = false;
    btn.textContent = '產出我的創業地圖';
    showToast('分析失敗，請稍後再試');
  }
}

bootApp();
