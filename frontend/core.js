export const $ = (s, root = document) => root.querySelector(s);
export const icon = (name) =>
  '<svg class="i" aria-hidden="true"><use href="/ui/icons.svg#' + name + '"/></svg>';
export const esc = (x) =>
  String(x ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
export const url = encodeURIComponent;
export const money = (n) => Number(n ?? 0).toLocaleString('vi-VN') + ' ₫';
export const num = (n) => Number(n ?? 0).toLocaleString('vi-VN');
export const fmtDate = (iso) => (iso ? String(iso).slice(0, 10).split('-').reverse().join('/') : '—');
export const time = (v) =>
  new Date(v).toLocaleString('vi-VN', {
    timeZone: 'Asia/Ho_Chi_Minh',
    hour: '2-digit',
    minute: '2-digit',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  });
export const query = (obj) =>
  '?' + new URLSearchParams(Object.entries(obj).filter(([, v]) => v !== '' && v != null));
export const state = {
  user: null,
  cart: new Map(),
  customer: null,
  pending: false,
  env: {
    environment: 'demo',
    superstore_import_enabled: false,
    peer_urls: { demo: 'http://127.0.0.1:8000/', superstore: 'http://127.0.0.1:8001/' },
  },
  dashboardFilter: null,
};
export const admin = () => state.user?.vai_tro === 'ADMIN';
export const isSuperstore = () => state.env?.environment === 'superstore';
export async function loadEnv() {
  try {
    const info = await api('health');
    state.env = {
      environment: info?.environment === 'superstore' ? 'superstore' : 'demo',
      superstore_import_enabled: Boolean(info?.superstore_import_enabled),
      peer_urls: info?.peer_urls || state.env.peer_urls,
    };
    return { ok: true, info };
  } catch (err) {
    return { ok: false, error: err };
  }
}
export const empty = (text) =>
  '<div class="empty"><span class="square">' + icon('PackageOpen') + '</span>' + esc(text) + '</div>';
export const badge = (s, off = false) =>
  '<span class="badge ' + (off ? 'off' : '') + '">' + esc(s) + '</span>';
export const btn = (action, label, i = '', cls = '') =>
  '<button type="button" data-act="' +
  esc(action) +
  '" class="' +
  cls +
  '">' +
  (i ? icon(i) : '') +
  esc(label) +
  '</button>';
export const search = (id, placeholder, key = '') =>
  '<label class="search grow">' +
  icon('Search') +
  '<input type="search" autocomplete="off" id="' +
  id +
  '" aria-label="' +
  placeholder +
  '" placeholder="' +
  placeholder +
  '">' +
  (key ? '<kbd>' + key + '</kbd>' : '') +
  '</label>';
export const table = (headers, rows, msg = 'Chưa có dữ liệu') =>
  rows.length
    ? '<div class="scroll"><table><thead><tr>' +
      headers.map((k) => '<th>' + esc(k) + '</th>').join('') +
      '</tr></thead><tbody>' +
      rows.map((row) => '<tr>' + row.map((c) => '<td>' + c + '</td>').join('') + '</tr>').join('') +
      '</tbody></table></div>'
    : empty(msg);
export const title = (name, tools = '', sub = '') =>
  '<div class="title"><div><h1>' +
  esc(name) +
  '</h1>' +
  (sub ? '<p class="sub">' + esc(sub) + '</p>' : '') +
  '</div><div class="row wrap">' +
  tools +
  '</div></div>';
export function pager(offset, more, size = 15) {
  return offset || more
    ? '<div class="row pager">' +
        (offset ? btn('prev', 'Trước', 'ChevronLeft') : '') +
        ' Trang ' +
        (1 + offset / size) +
        (more ? btn('next', 'Tiếp', 'ChevronRight') : '') +
        '</div>'
    : '';
}
let timer;
export function notify(msg, bad = false) {
  const el = $('#notice');
  el.textContent = msg;
  el.hidden = false;
  el.className = bad ? 'bad' : '';
  clearTimeout(timer);
  timer = setTimeout(() => (el.hidden = true), 4200);
}
export function fail(err) {
  const el = $('dialog[open] .error');
  if (el) el.textContent = err.message;
  else notify(err.message, true);
}
export async function api(path, method = 'GET', data, fileName) {
  const headers = {},
    token = sessionStorage.getItem('mayToken');
  if (token) headers.Authorization = 'Bearer ' + token;
  const form = data instanceof FormData;
  if (data && !form) headers['Content-Type'] = 'application/json';
  const r = await fetch('/api/' + path, {
    method,
    headers,
    body: data == null ? undefined : form ? data : JSON.stringify(data),
  });
  if (!r.ok) {
    const e = await r.json().catch(() => ({}));
    if (r.status === 401 && token && token === sessionStorage.getItem('mayToken')) logout();
    const details = Array.isArray(e.detail)
      ? e.detail.map((x) => x.loc.slice(1).join('.') + ' · ' + x.msg).join('\n')
      : e.detail;
    const rows = e.danh_sach_loi || e.loi || [];
    const err = Error(
      (details || 'Không thể thực hiện yêu cầu (' + r.status + ')') +
        (Array.isArray(rows)
          ? rows
              .slice(0, 8)
              .map(
                (x) =>
                  '\n' +
                  (x.sheet ? '[' + x.sheet + '] ' : '') +
                  (x.dong ? 'Dòng ' + x.dong + ': ' : '') +
                  x.nguyen_nhan,
              )
              .join('')
          : ''),
    );
    err.status = r.status;
    err.payload = e;
    throw err;
  }
  if (fileName) {
    const link = document.createElement('a');
    link.href = URL.createObjectURL(await r.blob());
    link.download = fileName + '.xlsx';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    return;
  }
  return r.status === 204 ? null : r.json();
}
export function logout() {
  sessionStorage.removeItem('mayToken');
  location.replace(location.pathname);
}
export function modal(name, html) {
  const m = $('#modal');
  m.onclick = null;
  m.innerHTML =
    '<div class="between"><h2>' +
    esc(name) +
    '</h2><button class="ghost" aria-label="Đóng" id="close">' +
    icon('X') +
    '</button></div>' +
    html +
    '<p role="alert" class="error"></p>';
  $('#close').onclick = () => m.close();
  if (!m.open) m.showModal();
  m.scrollTop = 0;
  return m;
}
export function confirmAction(name, description, label, fn) {
  const m = modal(
    name,
    '<div class="stack"><p>' + esc(description) + '</p>' + btn('yes', label, '', 'primary') + '</div>',
  );
  $('[data-act=yes]', m).onclick = once(async () => {
    await fn();
    m.close();
  });
}
export function once(fn) {
  return async function (e) {
    e.preventDefault();
    const b = this.matches('form') ? $('button[type=submit]', this) : this;
    if (b?.disabled) return;
    if (b) b.disabled = true;
    try {
      await fn.call(this, e);
    } catch (err) {
      fail(err);
    } finally {
      if (b) b.disabled = false;
    }
  };
}
export function bind(root, handler) {
  root.onclick = async (e) => {
    const b = e.target.closest('[data-act]');
    if (!b || b.disabled) return;
    try {
      await handler(b.dataset.act, b);
    } catch (err) {
      fail(err);
    }
  };
}
