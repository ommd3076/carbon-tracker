var API = window.location.origin;

// ── TOAST ──────────────────────────────────────────────
function toast(msg, type) {
  type = type || 'success';
  var container = document.getElementById('toastContainer');
  if (!container) return;
  var el = document.createElement('div');
  el.className = 'toast toast-' + type;
  el.textContent = msg;
  container.appendChild(el);
  setTimeout(function() {
    el.classList.add('toast-removing');
    setTimeout(function() { el.remove(); }, 300);
  }, 3500);
}

// ── LOADING ────────────────────────────────────────────
var loadingCount = 0;
function showLoading() {
  loadingCount++;
  var el = document.getElementById('loadingOverlay');
  if (el) el.classList.add('active');
}
function hideLoading() {
  loadingCount = Math.max(0, loadingCount - 1);
  if (loadingCount === 0) {
    var el = document.getElementById('loadingOverlay');
    if (el) el.classList.remove('active');
  }
}

// ── SIDEBAR ────────────────────────────────────────────
function toggleSidebar() {
  var sidebar = document.querySelector('.sidebar');
  var backdrop = document.querySelector('.sidebar-backdrop');
  if (sidebar) sidebar.classList.toggle('open');
  if (backdrop) backdrop.classList.toggle('open');
}
function closeSidebar() {
  var sidebar = document.querySelector('.sidebar');
  var backdrop = document.querySelector('.sidebar-backdrop');
  if (sidebar) sidebar.classList.remove('open');
  if (backdrop) backdrop.classList.remove('open');
}

// ── API HELPER ─────────────────────────────────────────
async function api(url, method, body) {
  method = method || 'GET';
  try {
    var opts = { method: method, headers: { 'Content-Type': 'application/json' }, credentials: 'include' };
    if (body) opts.body = JSON.stringify(body);
    var res = await fetch(API + url, opts);
    return await res.json();
  } catch (e) { return { error: e.message }; }
}
