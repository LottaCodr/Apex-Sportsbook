/* Apex Sportsbook SPA — vanilla JS, no build step, talks to /api */
const API = '/api';

const state = {
  user: null,
  token: localStorage.getItem('apex_token') || null,
  events: [],
  betSlip: new Map(), // selectionId -> {selection, market, event}
  stake: '',
  sportFilter: 'all',
  tab: 'sportsbook',
  myBets: [],
  wallet: null,
  transactions: [],
  stats: null,
  authMode: 'login',
  pendingBetIdempotencyKey: null,
  pendingPaymentIdempotencyKey: null,
};

const fmt = minorUnits => new Intl.NumberFormat('en-NG', {
  style: 'currency', currency: 'NGN', minimumFractionDigits: 2,
}).format(minorUnits / 100);
const fmtOdds = o => Number(o).toFixed(2);
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

/* ------------------------------------------------------------------ api */
async function api(path, opts = {}) {
  const res = await fetch(API + path, {
    method: opts.method || 'GET',
    headers: {
      'Content-Type': 'application/json',
      ...(state.token ? { Authorization: `Bearer ${state.token}` } : {}),
      ...(opts.headers || {}),
    },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || 'Request failed');
  return data;
}

function toast(msg, type = 'info') {
  const el = document.createElement('div');
  el.className = 'toast' + (type === 'error' ? ' error' : '');
  el.textContent = msg;
  document.getElementById('toast-container').appendChild(el);
  setTimeout(() => el.remove(), 4000);
}

/* ------------------------------------------------------------------ auth */
function openAuth() { document.getElementById('auth-modal').classList.remove('hidden'); }
function closeAuth() { document.getElementById('auth-modal').classList.add('hidden'); }

function setAuthMode(mode) {
  state.authMode = mode;
  document.getElementById('tab-login').classList.toggle('active', mode === 'login');
  document.getElementById('tab-register').classList.toggle('active', mode === 'register');
  document.getElementById('auth-title').textContent = mode === 'login' ? 'Welcome back' : 'Create account';
  document.getElementById('auth-submit').textContent = mode === 'login' ? 'Login' : 'Register';
}

async function submitAuth(e) {
  e.preventDefault();
  const email = document.getElementById('auth-email').value;
  const password = document.getElementById('auth-password').value;
  try {
    if (state.authMode === 'register') {
      await api('/auth/register', { method: 'POST', body: { email, password } });
      toast('Account created — welcome bonus credited!');
    }
    const data = await api('/auth/login', { method: 'POST', body: { email, password } });
    state.token = data.access_token;
    localStorage.setItem('apex_token', state.token);
    state.user = await api('/auth/me');
    closeAuth();
    toast('Logged in');
    await refreshAll();
    connectLive();
  } catch (err) {
    toast(err.message, 'error');
  }
}

function logout() {
  state.token = null;
  state.user = null;
  state.betSlip.clear();
  localStorage.removeItem('apex_token');
  if (eventSource) eventSource.close();
  render();
}

/* ------------------------------------------------------------------ data */
async function loadEvents() {
  state.events = await api('/events');
}
async function loadMyBets() {
  state.myBets = await api('/bets');
}
async function loadWallet() {
  state.wallet = await api('/wallet');
  state.transactions = await api('/wallet/transactions');
}
async function loadStats() {
  state.stats = await api('/admin/stats');
}
async function refreshAll() {
  await loadEvents();
  if (state.user) {
    await loadWallet();
    await loadMyBets();
    if (state.user.role === 'admin') await loadStats();
  }
  render();
}

/* ------------------------------------------------------------------ live SSE */
let eventSource = null;
function connectLive() {
  if (!state.token) return;
  if (eventSource) eventSource.close();
  eventSource = new EventSource(`${API}/live/stream?token=${state.token}`);
  eventSource.onmessage = e => {
    let msg;
    try { msg = JSON.parse(e.data); } catch { return; }
    if (msg.type === 'odds') updateOddsButton(msg.selection_id, msg.odds);
    if (msg.type === 'score') updateScore(msg);
    if (msg.type === 'schedule') loadEvents().then(render);
    if (msg.type === 'settled') {
      toast('A live event has been settled');
      loadEvents().then(() => {
        if (state.tab === 'mybets' && state.user) loadMyBets().then(render);
        else render();
      });
      if (state.user) loadWallet().then(render);
    }
  };
}

function updateOddsButton(selectionId, odds) {
  const btn = document.querySelector(`[data-selection-id="${selectionId}"]`);
  if (btn) {
    const old = parseFloat(btn.dataset.odds);
    btn.dataset.odds = odds;
    btn.querySelector('.odds-val').textContent = fmtOdds(odds);
    btn.classList.remove('flash-up', 'flash-down');
    void btn.offsetWidth;
    btn.classList.add(odds > old ? 'flash-up' : 'flash-down');
  }
  const slip = state.betSlip.get(selectionId);
  if (slip) {
    slip.selection.odds = odds;
    renderBetSlip();
  }
}

function updateScore(msg) {
  const el = document.getElementById(`score-${msg.event_id}`);
  if (el) el.textContent = `${msg.home_score} - ${msg.away_score}`;
}

/* ------------------------------------------------------------------ render */
function render() {
  renderNav();
  renderHeaderActions();
  const view = document.getElementById('view');
  const slip = document.getElementById('betslip');
  if (state.tab === 'sportsbook') {
    view.innerHTML = sportsbookView();
    slip.classList.remove('hidden');
    renderBetSlip();
  } else {
    slip.classList.add('hidden');
    if (state.tab === 'mybets') view.innerHTML = myBetsView();
    if (state.tab === 'wallet') view.innerHTML = walletView();
    if (state.tab === 'admin') view.innerHTML = adminView();
  }
}

function renderNav() {
  const tabs = [
    ['sportsbook', 'Sportsbook'],
    ['mybets', 'My Bets'],
    ['wallet', 'Wallet'],
  ];
  if (state.user && state.user.role === 'admin') tabs.push(['admin', 'Admin']);
  document.getElementById('nav').innerHTML = tabs
    .map(([id, label]) => `<button class="${state.tab === id ? 'active' : ''}" onclick="switchTab('${id}')">${label}</button>`)
    .join('');
}

function renderHeaderActions() {
  const el = document.getElementById('header-actions');
  if (!state.user) {
    el.innerHTML = `<button class="btn-ghost" onclick="openAuth()">Login / Register</button>`;
    return;
  }
  const balance = state.wallet ? fmt(state.wallet.balance_cents) : '…';
  el.innerHTML = `
    <span class="balance-chip">${balance}</span>
    <span class="user-email">${esc(state.user.email)}${state.user.role === 'admin' ? ' 👑' : ''}</span>
    <button class="btn-ghost btn-small" onclick="logout()">Logout</button>`;
}

function switchTab(tab) {
  state.tab = tab;
  render();
}

/* ------------------------------------------------------------------ sportsbook */
function sportsbookView() {
  const sports = ['all', ...new Set(state.events.map(e => e.sport))];
  const filtered = state.events.filter(e => state.sportFilter === 'all' || e.sport === state.sportFilter);
  let html = `<div class="sport-chips">` + sports.map(s =>
    `<button class="${state.sportFilter === s ? 'active' : ''}" onclick="setSportFilter('${s}')">${s === 'all' ? 'All sports' : s}</button>`
  ).join('') + `</div>`;

  if (!filtered.length) return html + `<div class="empty-state">No events available.</div>`;

  for (const ev of filtered) {
    const start = new Date(ev.start_time);
    const score = ev.status === 'live' || ev.status === 'finished'
      ? `<div class="score" id="score-${ev.id}">${ev.home_score} - ${ev.away_score}</div>` : '';
    html += `<div class="event-card">
      <div class="event-head">
        <div>
          <div class="event-title">${esc(ev.home_team)} vs ${esc(ev.away_team)}</div>
          <div class="event-meta">${esc(ev.league)} · ${start.toLocaleString()}</div>
        </div>
        <div style="display:flex;align-items:center;gap:10px">
          ${score}
          <span class="badge ${ev.status}">${ev.status === 'live' ? '● Live' : ev.status}</span>
        </div>
      </div>`;
    for (const market of ev.markets) {
      html += `<div class="market-name">${esc(market.name)}</div><div class="odds-grid">`;
      for (const sel of market.selections) {
        const selected = state.betSlip.has(sel.id);
        html += `<button class="odds-btn ${selected ? 'selected' : ''}" data-selection-id="${sel.id}" data-odds="${sel.odds}"
          ${ev.status === 'finished' ? 'disabled' : ''} onclick="toggleSelection(${sel.id}, ${market.id}, ${ev.id})">
          <span>${esc(sel.name)}</span><span class="odds-val">${fmtOdds(sel.odds)}</span>
        </button>`;
      }
      html += `</div>`;
    }
    html += `</div>`;
  }
  return html;
}

function setSportFilter(sport) {
  state.sportFilter = sport;
  render();
}

function findSelection(selectionId) {
  for (const ev of state.events) {
    for (const market of ev.markets) {
      const sel = market.selections.find(s => s.id === selectionId);
      if (sel) return { selection: sel, market, event: ev };
    }
  }
  return null;
}

function toggleSelection(selectionId) {
  if (state.betSlip.has(selectionId)) {
    state.betSlip.delete(selectionId);
  } else {
    const found = findSelection(selectionId);
    if (found) state.betSlip.set(selectionId, found);
  }
  render();
}

/* ------------------------------------------------------------------ bet slip */
function renderBetSlip() {
  const slip = document.getElementById('betslip');
  const items = [...state.betSlip.values()];
  let html = `<h3>🧾 Bet Slip</h3>`;
  if (!items.length) {
    html += `<div class="slip-empty">Click odds to add selections.<br>Multiple selections = accumulator.</div>`;
  } else {
    for (const { selection, market, event } of items) {
      html += `<div class="slip-item">
        <div>
          <div class="sl-name">${esc(selection.name)}</div>
          <div class="sl-meta">${esc(market.name)} · ${esc(event.home_team)} vs ${esc(event.away_team)}</div>
        </div>
        <div style="display:flex;align-items:center;gap:8px">
          <span class="sl-odds">${fmtOdds(selection.odds)}</span>
          <button class="slip-remove" onclick="toggleSelection(${selection.id})">✕</button>
        </div>
      </div>`;
    }
    const totalOdds = items.reduce((acc, i) => acc * i.selection.odds, 1);
    const stakeCents = Math.round(parseFloat(state.stake || '0') * 100);
    const payout = Math.round(stakeCents * totalOdds);
    const type = items.length === 1 ? 'Single' : `Accumulator (${items.length} legs)`;
    html += `
      <div class="slip-row"><span>Type</span><b>${type}</b></div>
      <div class="slip-row"><span>Total odds</span><b>${fmtOdds(totalOdds)}</b></div>
      <input type="number" min="0" step="0.01" placeholder="Stake (₦)" value="${esc(state.stake)}"
        oninput="state.stake = this.value; renderBetSlipTotals()">
      <div class="slip-row total"><span>Potential payout</span><b id="slip-payout">${stakeCents > 0 ? fmt(payout) : '—'}</b></div>
      <button class="btn-primary" onclick="placeBet()">Place Bet</button>`;
  }
  slip.innerHTML = html;
}

function renderBetSlipTotals() {
  const items = [...state.betSlip.values()];
  const totalOdds = items.reduce((acc, i) => acc * i.selection.odds, 1);
  const stakeCents = Math.round(parseFloat(state.stake || '0') * 100);
  const el = document.getElementById('slip-payout');
  if (el) el.textContent = stakeCents > 0 ? fmt(Math.round(stakeCents * totalOdds)) : '—';
}

async function placeBet() {
  if (!state.user) { openAuth(); return; }
  const stakeCents = Math.round(parseFloat(state.stake || '0') * 100);
  if (!stakeCents || stakeCents <= 0) { toast('Enter a stake amount', 'error'); return; }
  try {
    state.pendingBetIdempotencyKey ||= crypto.randomUUID();
    await api('/bets', {
      method: 'POST',
      headers: { 'Idempotency-Key': state.pendingBetIdempotencyKey },
      body: { selection_ids: [...state.betSlip.keys()], stake_cents: stakeCents },
    });
    state.pendingBetIdempotencyKey = null;
    state.betSlip.clear();
    state.stake = '';
    toast('Bet placed successfully!');
    await loadWallet();
    await loadMyBets();
    render();
  } catch (err) {
    toast(err.message, 'error');
  }
}

/* ------------------------------------------------------------------ my bets */
function myBetsView() {
  if (!state.user) return `<div class="empty-state">Please <a href="#" onclick="openAuth();return false">login</a> to see your bets.</div>`;
  if (!state.myBets.length) return `<h2 class="section-title">My Bets</h2><div class="empty-state">No bets yet. Head to the Sportsbook!</div>`;
  let html = `<h2 class="section-title">My Bets</h2>`;
  for (const bet of state.myBets) {
    html += `<div class="bet-card">
      <div class="bet-head">
        <span class="id">Bet #${bet.id} · ${bet.bet_type === 'single' ? 'Single' : 'Accumulator'}</span>
        <span class="badge ${bet.status}">${bet.status.replace('_', ' ')}</span>
      </div>`;
    for (const leg of bet.legs) {
      html += `<div class="leg-row">
        <span>${esc(leg.home_team)} vs ${esc(leg.away_team)} — <b>${esc(leg.selection_name)}</b> (${esc(leg.market_name)}) @ ${fmtOdds(leg.odds_snapshot)}</span>
        <span class="leg-status ${leg.status}">${leg.status}</span>
      </div>`;
    }
    html += `<div class="bet-foot">
      <span>Stake <b>${fmt(bet.stake_cents)}</b> · Potential <b>${fmt(bet.potential_payout_cents)}</b>
      ${bet.cashout_amount_cents ? `· Cashed out <b>${fmt(bet.cashout_amount_cents)}</b>` : ''}</span>
      ${bet.status === 'open' && bet.cashout_value_cents > 0
        ? `<button class="btn-ghost btn-small" onclick="cashOut(${bet.id})">Cash out ${fmt(bet.cashout_value_cents)}</button>` : ''}
    </div></div>`;
  }
  return html;
}

async function cashOut(betId) {
  try {
    await api(`/bets/${betId}/cashout`, { method: 'POST' });
    toast('Cashed out!');
    await loadWallet();
    await loadMyBets();
    render();
  } catch (err) {
    toast(err.message, 'error');
  }
}

/* ------------------------------------------------------------------ wallet */
function walletView() {
  if (!state.user) return `<div class="empty-state">Please login to view your wallet.</div>`;
  const balance = state.wallet ? state.wallet.balance_cents : 0;
  const excluded = state.user.self_excluded_until && new Date(state.user.self_excluded_until) > new Date();
  let html = `<h2 class="section-title">Wallet</h2>
    <div class="stats-grid">
      <div class="stat-card"><div class="stat-label">Balance</div><div class="stat-value">${fmt(balance)}</div></div>
      <div class="stat-card"><div class="stat-label">Daily deposit limit</div><div class="stat-value">${fmt(state.user.daily_deposit_limit_cents)}</div></div>
      <div class="stat-card"><div class="stat-label">Self-exclusion</div><div class="stat-value" style="font-size:16px">${excluded ? 'Until ' + new Date(state.user.self_excluded_until).toLocaleDateString() : 'None'}</div></div>
    </div>
    <div class="panel-card">
      <h3 class="sub-title">Deposit / Withdraw</h3>
      <div class="form-row">
        <form onsubmit="walletAction(event, 'deposit')">
          <label>Deposit (₦)<input id="dep-amount" type="number" min="0.01" step="0.01" required></label>
          <button class="btn-primary" type="submit">Deposit</button>
        </form>
        <p class="muted">Withdrawals are unavailable until a compliant payout provider is configured.</p>
      </div>
    </div>
    <div class="panel-card">
      <h3 class="sub-title">Responsible gambling</h3>
      <div class="form-row">
        <form onsubmit="setLimit(event)">
          <label>Daily deposit limit (₦)<input id="limit-amount" type="number" min="1" step="1" required></label>
          <button class="btn-ghost" type="submit">Update limit</button>
        </form>
        <form onsubmit="selfExclude(event)">
          <label>Self-exclude for (days)<input id="exclude-days" type="number" min="1" max="365" required></label>
          <button class="btn-ghost btn-danger" type="submit">Self-exclude</button>
        </form>
      </div>
    </div>
    <div class="panel-card">
      <h3 class="sub-title">Transaction history</h3>
      <table><thead><tr><th>Date</th><th>Type</th><th>Description</th><th>Amount</th></tr></thead><tbody>`;
  for (const tx of state.transactions) {
    const cls = tx.amount_cents >= 0 ? 'pos' : 'neg';
    const sign = tx.amount_cents >= 0 ? '+' : '';
    html += `<tr>
      <td>${tx.created_at ? new Date(tx.created_at).toLocaleString() : ''}</td>
      <td>${esc(tx.entry_type)}</td>
      <td>${esc(tx.description)}</td>
      <td class="${cls}">${sign}${fmt(tx.amount_cents)}</td>
    </tr>`;
  }
  html += `</tbody></table></div>`;
  return html;
}

async function walletAction(e, action) {
  e.preventDefault();
  const input = document.getElementById(action === 'deposit' ? 'dep-amount' : 'wd-amount');
  const amount = Math.round(parseFloat(input.value) * 100);
  try {
    if (action === 'deposit') {
      state.pendingPaymentIdempotencyKey ||= crypto.randomUUID();
      const checkout = await api('/wallet/deposit/checkout', {
        method: 'POST',
        headers: { 'Idempotency-Key': state.pendingPaymentIdempotencyKey },
        body: { amount_cents: amount },
      });
      window.location.assign(checkout.checkout_url);
      return;
    }
    await api(`/wallet/${action}`, { method: 'POST', body: { amount_cents: amount } });
    toast('Withdrawal request completed (demo wallet)');
    await loadWallet();
    render();
  } catch (err) {
    toast(err.message, 'error');
  }
}

async function setLimit(e) {
  e.preventDefault();
  const amount = Math.round(parseFloat(document.getElementById('limit-amount').value) * 100);
  try {
    state.user = await api('/auth/deposit-limit', { method: 'POST', body: { daily_deposit_limit_cents: amount } });
    toast('Deposit limit updated');
    render();
  } catch (err) {
    toast(err.message, 'error');
  }
}

async function selfExclude(e) {
  e.preventDefault();
  const days = parseInt(document.getElementById('exclude-days').value, 10);
  try {
    state.user = await api('/auth/self-exclude', { method: 'POST', body: { days } });
    toast('Self-exclusion activated');
    render();
  } catch (err) {
    toast(err.message, 'error');
  }
}

/* ------------------------------------------------------------------ admin */
function adminView() {
  if (!state.user || state.user.role !== 'admin') return `<div class="empty-state">Admin access required.</div>`;
  const s = state.stats || { total_bets: 0, total_staked_cents: 0, total_paid_out_cents: 0, open_liability_cents: 0, ggr_cents: 0 };
  let html = `<h2 class="section-title">Admin Console</h2>
    <div class="stats-grid">
      <div class="stat-card"><div class="stat-label">Total bets</div><div class="stat-value">${s.total_bets}</div></div>
      <div class="stat-card"><div class="stat-label">Total staked</div><div class="stat-value">${fmt(s.total_staked_cents)}</div></div>
      <div class="stat-card"><div class="stat-label">Paid out</div><div class="stat-value">${fmt(s.total_paid_out_cents)}</div></div>
      <div class="stat-card"><div class="stat-label">Open liability</div><div class="stat-value">${fmt(s.open_liability_cents)}</div></div>
      <div class="stat-card"><div class="stat-label">GGR</div><div class="stat-value">${fmt(s.ggr_cents)}</div></div>
    </div>
    <div class="panel-card">
      <h3 class="sub-title">Create event</h3>
      <form onsubmit="createEvent(event)">
        <div class="form-row">
          <label>Sport<input id="ev-sport" required placeholder="Football"></label>
          <label>League<input id="ev-league" required placeholder="La Liga"></label>
        </div>
        <div class="form-row">
          <label>Home team<input id="ev-home" required placeholder="Real Madrid"></label>
          <label>Away team<input id="ev-away" required placeholder="Barcelona"></label>
        </div>
        <label>Start time<input id="ev-start" type="datetime-local" required></label>
        <label>Markets (JSON)
          <textarea id="ev-markets" rows="7" required>${esc(JSON.stringify([
            { name: 'Match Winner', selections: [{ name: 'Home', odds: 2.0 }, { name: 'Draw', odds: 3.2 }, { name: 'Away', odds: 3.0 }] },
            { name: 'Over/Under 2.5', selections: [{ name: 'Over 2.5', odds: 1.9 }, { name: 'Under 2.5', odds: 1.9 }] },
          ], null, 2))}</textarea>
        </label>
        <button class="btn-primary" type="submit">Create event</button>
      </form>
    </div>
    <div class="panel-card">
      <h3 class="sub-title">Manage events</h3>`;
  for (const ev of state.events) {
    html += `<div class="admin-event">
      <b>${esc(ev.home_team)} vs ${esc(ev.away_team)}</b> <span class="badge ${ev.status}">${ev.status}</span>
      <span style="color:var(--muted);font-size:12px">${esc(ev.sport)} · ${esc(ev.league)}</span>`;
    for (const market of ev.markets) {
      html += `<div class="market-name">${esc(market.name)}</div>`;
      for (const sel of market.selections) {
        html += `<div class="odds-edit">
          <span>${esc(sel.name)}</span>
          <input type="number" step="0.01" min="1.01" id="odds-${sel.id}" value="${fmtOdds(sel.odds)}">
          <button class="btn-ghost btn-small" onclick="updateOdds(${sel.id})">Update odds</button>
        </div>`;
      }
    }
    if (ev.status !== 'finished') {
      html += `<form onsubmit="settleEvent(event, ${ev.id})" style="display:flex;gap:8px;align-items:end;margin-top:8px">
        <label style="margin:0">Home score<input id="hs-${ev.id}" type="number" min="0" value="0" style="width:80px"></label>
        <label style="margin:0">Away score<input id="as-${ev.id}" type="number" min="0" value="0" style="width:80px"></label>
        <button class="btn-primary btn-small" type="submit">Settle event</button>
      </form>`;
    }
    html += `</div>`;
  }
  html += `</div>`;
  return html;
}

async function createEvent(e) {
  e.preventDefault();
  let markets;
  try {
    markets = JSON.parse(document.getElementById('ev-markets').value);
  } catch {
    toast('Markets JSON is invalid', 'error');
    return;
  }
  const payload = {
    sport: document.getElementById('ev-sport').value,
    league: document.getElementById('ev-league').value,
    home_team: document.getElementById('ev-home').value,
    away_team: document.getElementById('ev-away').value,
    start_time: new Date(document.getElementById('ev-start').value).toISOString(),
    markets,
  };
  try {
    await api('/admin/events', { method: 'POST', body: payload });
    toast('Event created');
    await loadEvents();
    render();
  } catch (err) {
    toast(err.message, 'error');
  }
}

async function updateOdds(selectionId) {
  const odds = parseFloat(document.getElementById(`odds-${selectionId}`).value);
  try {
    await api(`/admin/selections/${selectionId}/odds`, { method: 'PATCH', body: { odds } });
    toast('Odds updated');
    await loadEvents();
    render();
  } catch (err) {
    toast(err.message, 'error');
  }
}

async function settleEvent(e, eventId) {
  e.preventDefault();
  const payload = {
    home_score: parseInt(document.getElementById(`hs-${eventId}`).value, 10),
    away_score: parseInt(document.getElementById(`as-${eventId}`).value, 10),
  };
  try {
    await api(`/admin/events/${eventId}/settle`, { method: 'POST', body: payload });
    toast('Event settled — bets paid out');
    await loadEvents();
    await loadStats();
    render();
  } catch (err) {
    toast(err.message, 'error');
  }
}

/* ------------------------------------------------------------------ init */
(async function init() {
  if (state.token) {
    try {
      state.user = await api('/auth/me');
    } catch {
      logout();
    }
  }
  await refreshAll();
  const paymentParams = new URLSearchParams(window.location.search);
  const paymentResult = paymentParams.get('payment');
  if (paymentResult === 'cancelled') state.pendingPaymentIdempotencyKey = paymentParams.get('payment_key');
  if (paymentResult === 'success') toast('Payment submitted; wallet credit appears after Stripe confirms it.');
  else if (paymentResult === 'cancelled') toast('Deposit cancelled. No funds were added.');
  connectLive();
})();
