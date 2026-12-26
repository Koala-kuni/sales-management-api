import {
  $,
  icon,
  esc,
  money,
  num,
  fmtDate,
  time,
  query,
  state,
  admin,
  isSuperstore,
  loadEnv,
  api,
  btn,
  badge,
  empty,
  table,
  title,
  bind,
  once,
  logout,
} from './core.js';
import { pos } from './pos.js';
import { listing, orderDetails } from './manage.js';
import { reports, imports } from './reports.js';

const brand = '<div class="brand"><div class="mark">' + icon('Store') + '</div>Mây<span>POS</span></div>';
const pages = [
  ['home', 'Tổng quan', 'LayoutDashboard', true],
  ['pos', 'Bán hàng', 'ShoppingCart'],
  ['orders', 'Đơn hàng', 'ReceiptText'],
  ['customers', 'Khách hàng', 'Users'],
  ['products', 'Sản phẩm', 'Package'],
  ['categories', 'Loại sản phẩm', 'Tags'],
  ['suppliers', 'Nhà cung cấp', 'Truck'],
  ['inventory', 'Quản lý kho', 'Warehouse', true],
  ['history', 'Nhật ký kho', 'History', true],
  ['imports', 'Nhập Excel', 'Sheet', true],
  ['reports', 'Báo cáo', 'ChartColumnBig', true],
  ['employees', 'Nhân viên', 'UserRoundCog', true],
  ['accounts', 'Tài khoản', 'LockKeyhole', true],
];
const groups = { pos: 'Bán hàng', products: 'Hàng hóa', reports: 'Quản trị' };
const app = $('#app');

function envBadgeHtml() {
  return isSuperstore()
    ? '<span class="env-badge env-superstore">SUPERSTORE</span>'
    : '<span class="env-badge env-demo">DEMO</span>';
}

function peerLinkHtml() {
  const peerUrl = isSuperstore()
    ? state.env?.peer_urls?.demo || 'http://127.0.0.1:8000/'
    : state.env?.peer_urls?.superstore || 'http://127.0.0.1:8001/';
  const label = isSuperstore() ? 'Mở Demo (8000) ↗' : 'Mở Superstore (8001) ↗';
  return (
    '<a href="' +
    esc(peerUrl) +
    '" class="env-link hide-small" target="_blank" rel="noopener">' +
    esc(label) +
    '</a>'
  );
}

function todayISO() {
  return new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Ho_Chi_Minh' });
}

function shiftDaysISO(daysAgo) {
  return new Date(Date.now() - daysAgo * 86400000).toLocaleDateString('sv-SE', {
    timeZone: 'Asia/Ho_Chi_Minh',
  });
}

function defaultDashboardFilter() {
  if (isSuperstore()) {
    return { preset: 'all', tu_ngay: '', den_ngay: '', nhom_theo: 'year' };
  }
  return { preset: '7d', tu_ngay: shiftDaysISO(6), den_ngay: todayISO(), nhom_theo: 'day' };
}

function login() {
  app.innerHTML =
    '<div class="login"><div class="welcome">' +
    brand +
    '<div><h1>Quản lý cửa hàng<br>từ một nơi.</h1><p>Bán hàng, theo dõi tồn kho và xem doanh thu.</p></div><img src="/ui/store.svg" alt=""></div>' +
    '<form class="stack">' +
    brand +
    '<div><div class="between wrap"><h1>Đăng nhập</h1><span id="login-env"></span></div><p class="sub">Sử dụng tài khoản được cấp cho cửa hàng.</p></div>' +
    '<label>Tên đăng nhập<input name="ten" placeholder="Tên đăng nhập" autocomplete="username" required autofocus></label>' +
    '<label>Mật khẩu<input type="password" name="pass" placeholder="Nhập mật khẩu" autocomplete="current-password" required></label>' +
    '<p class="error" role="alert"></p><button type="submit" class="primary">Đăng nhập ' +
    icon('ArrowRight') +
    '</button><small id="status"></small></form></div>';
  const status = $('#status');
  const loginEnv = $('#login-env');
  loadEnv().then((res) => {
    if (res.ok) {
      loginEnv.innerHTML = envBadgeHtml();
      status.innerHTML =
        badge('Hệ thống sẵn sàng') +
        (isSuperstore()
          ? ' <span class="sub">· Môi trường Superstore độc lập (cổng 8001)</span>'
          : ' <span class="sub">· Môi trường Demo (cổng 8000)</span>');
    } else {
      status.textContent = 'Chưa kết nối được cơ sở dữ liệu.';
    }
  });
  $('form').onsubmit = once(async function () {
    try {
      const result = await api('auth/login', 'POST', {
        ten_dang_nhap: this.ten.value.trim(),
        mat_khau: this.pass.value,
      });
      sessionStorage.setItem('mayToken', result.access_token);
      state.user = result.tai_khoan;
      state.dashboardFilter = defaultDashboardFilter();
      shell();
    } catch (e) {
      $('.error', this).textContent = e.message;
    }
  });
}

function shell() {
  const u = state.user;
  app.innerHTML =
    '<aside>' +
    brand +
    '<nav>' +
    pages
      .filter((p) => !p[3] || admin())
      .map(
        ([id, name, i]) =>
          (groups[id] ? '<label>' + groups[id].toUpperCase() + '</label>' : '') +
          '<a href="#' +
          id +
          '">' +
          icon(i) +
          name +
          '</a>',
      )
      .join('') +
    '</nav><a href="/docs" class="row" target="_blank" rel="noopener">' +
    icon('BookOpen') +
    ' Tài liệu API</a></aside>' +
    '<main><div class="bar between"><div class="row"><button class="ghost mobile" id="menu" aria-label="Menu">' +
    icon('PanelLeft') +
    '</button><b class="row hide-small">' +
    icon('Store') +
    ' Cửa hàng IE221</b>' +
    envBadgeHtml() +
    peerLinkHtml() +
    '</div>' +
    '<div class="row"><a href="#pos" class="btn primary" id="bar-pos-btn">' +
    icon('Plus') +
    ' Bán hàng</a><div class="person"><div class="avatar">' +
    esc(
      u.ho_ten
        .split(' ')
        .slice(-2)
        .map((x) => x[0])
        .join(''),
    ) +
    '</div><div><b>' +
    esc(u.ho_ten) +
    '</b><small>' +
    (admin() ? 'Quản trị viên' : 'Nhân viên') +
    '</small></div></div>' +
    '<button id="logout" title="Đăng xuất" class="ghost">' +
    icon('LogOut') +
    '</button></div></div><div id="view"></div></main>';
  $('#logout').onclick = () => {
    if (!state.pending && (!state.cart.size || confirm('Đăng xuất và bỏ giỏ hàng hiện tại?'))) logout();
  };
  $('#menu').onclick = () => document.body.classList.toggle('open');
  document.addEventListener('click', (e) => {
    if (!e.target.closest('#menu')) document.body.classList.remove('open');
  });
  window.onhashchange = route;
  route();
}

function route() {
  if (!state.user) return;
  if (state.pending) {
    history.replaceState(null, '', '#pos');
    return;
  }
  $('#modal').close();
  const page =
    pages.find((p) => p[0] === location.hash.slice(1) && (!p[3] || admin())) || pages[admin() ? 0 : 1];
  const [id, name] = page;
  document.title = name + ' · Mây POS' + (isSuperstore() ? ' (Superstore)' : '');
  const barPosBtn = $('#bar-pos-btn');
  if (barPosBtn) barPosBtn.hidden = id === 'pos';
  document.querySelectorAll('nav a').forEach((a) => a.classList.toggle('current', a.hash === '#' + id));
  const view = document.createElement('div');
  $('#view').replaceChildren(view);
  window.scrollTo(0, 0);
  view.innerHTML = 'Đang tải…';
  const render = { home: dashboard, pos, imports, reports }[id] || listing;
  Promise.resolve(render(view, id, name)).catch((e) => (view.innerHTML = empty(e.message)));
}

document.addEventListener('keydown', (e) => {
  if ($('#modal').open) return;
  const input = $({ F3: '#sku', F4: '#customer' }[e.key] || '#no-shortcut');
  if (input) {
    e.preventDefault();
    input.focus();
    input.select();
  }
});

function formatChartLabel(ky, nhomTheo) {
  if (nhomTheo === 'year') return ky;
  if (nhomTheo === 'month') {
    const [y, m] = ky.split('-');
    return m && y ? m + '/' + y.slice(2) : ky;
  }
  const parts = ky.split('-');
  return parts.length === 3 ? parts[2] + '/' + parts[1] : ky;
}

function buildChartSeries(r, filter) {
  if (filter.preset === '7d' && filter.nhom_theo === 'day') {
    const dates = Array.from({ length: 7 }, (_, i) => shiftDaysISO(6 - i));
    return dates.map((d) => ({
      label: formatChartLabel(d, 'day'),
      fullLabel: fmtDate(d),
      value: Number(r.chi_tiet_theo_ky.find((x) => x.ky === d)?.doanh_thu || 0),
    }));
  }
  return (r.chi_tiet_theo_ky || []).map((x) => ({
    label: formatChartLabel(x.ky, filter.nhom_theo),
    fullLabel: x.ky,
    value: Number(x.doanh_thu || 0),
  }));
}

async function dashboard(view) {
  if (!state.dashboardFilter) state.dashboardFilter = defaultDashboardFilter();
  const f = state.dashboardFilter;

  const presets = [
    ['today', 'Hôm nay'],
    ['7d', '7 ngày gần nhất'],
    ['30d', '30 ngày gần nhất'],
    ['all', 'Tất cả thời gian'],
    ['custom', 'Tùy chọn'],
  ];

  const revParams = { nhom_theo: f.nhom_theo };
  const topParams = { gioi_han: 5 };
  if (f.tu_ngay) {
    revParams.tu_ngay = f.tu_ngay;
    topParams.tu_ngay = f.tu_ngay;
  }
  if (f.den_ngay) {
    revParams.den_ngay = f.den_ngay;
    topParams.den_ngay = f.den_ngay;
  }

  const [r, orders, low, top] = await Promise.all([
    api('reports/revenue' + query(revParams)),
    api('orders?gioi_han=5'),
    api('reports/low-stock?nguong=5&gioi_han=5'),
    api('reports/top-products' + query(topParams)),
  ]);

  const series = buildChartSeries(r, f);
  const maxVal = Math.max(...series.map((s) => s.value), 0);
  const groupTitle = { day: 'theo ngày', month: 'theo tháng', year: 'theo năm' }[f.nhom_theo] || '';
  const rangeSubtitle =
    f.preset === 'all'
      ? 'Toàn bộ dữ liệu trong cơ sở dữ liệu'
      : f.preset === 'today'
        ? 'Hôm nay · ' + fmtDate(f.tu_ngay)
        : (presets.find((p) => p[0] === f.preset)?.[1] || 'Tùy chọn') +
          (f.tu_ngay || f.den_ngay ? ' · ' + fmtDate(f.tu_ngay) + ' – ' + fmtDate(f.den_ngay) : '');

  const stats = [
    ['Doanh thu', money(r.tong_doanh_thu), 'CircleDollarSign'],
    ['Đơn hoàn thành', num(r.so_don_hoan_thanh), 'ReceiptText'],
    ['Trung bình mỗi đơn', money(r.gia_tri_trung_binh_don), 'Wallet'],
    ['Đơn đã hủy', num(r.so_don_da_huy), 'History'],
  ];

  const emptyChartCta =
    isSuperstore() && !orders.length
      ? '<a class="btn primary" href="#imports">' + icon('Sheet') + ' Import Dataset Superstore →</a>'
      : '<a class="btn link" href="#pos">Tạo đơn hàng →</a>';

  view.innerHTML =
    title('Tổng quan', btn('refresh', 'Làm mới', 'RefreshCw'), rangeSubtitle) +
    '<div class="stack">' +
    '<div class="box row wrap dash-filter">' +
    presets
      .map(([id, label]) =>
        btn('range:' + id, label, '', 'pill' + (f.preset === id ? ' active' : '')),
      )
      .join('') +
    (f.preset === 'custom'
      ? '<div class="row wrap dash-custom"><label class="row">Từ <input id="dash-from" type="date" value="' +
        esc(f.tu_ngay) +
        '"></label><label class="row">Đến <input id="dash-to" type="date" value="' +
        esc(f.den_ngay) +
        '"></label>' +
        btn('apply-custom', 'Áp dụng', 'Check', 'primary') +
        '</div>'
      : '') +
    (f.preset === 'all' || f.preset === 'custom'
      ? '<select id="dash-group" aria-label="Nhóm biểu đồ" class="dash-group">' +
        '<option value="day"' +
        (f.nhom_theo === 'day' ? ' selected' : '') +
        '>Theo ngày</option>' +
        '<option value="month"' +
        (f.nhom_theo === 'month' ? ' selected' : '') +
        '>Theo tháng</option>' +
        '<option value="year"' +
        (f.nhom_theo === 'year' ? ' selected' : '') +
        '>Theo năm</option></select>'
      : '') +
    '</div>' +
    '<div class="stats">' +
    stats
      .map(
        ([k, n, i]) =>
          '<section class="box"><div class="row sub"><span class="square">' +
          icon(i) +
          '</span>' +
          k +
          '</div><div class="metric">' +
          n +
          '</div></section>',
      )
      .join('') +
    '</div>' +
    '<div class="columns"><section class="box"><div class="between"><h2>Doanh thu ' +
    esc(groupTitle) +
    '</h2><a href="#reports">Xem báo cáo →</a></div>' +
    (maxVal > 0
      ? '<div class="sub">Cao nhất ' +
        money(maxVal) +
        ' · ' +
        series.length +
        ' kỳ</div><div class="plot' +
        (series.length > 14 ? ' plot-dense' : '') +
        '">' +
        series
          .map(
            (pt, idx) =>
              '<div title="' +
              esc(pt.fullLabel) +
              ': ' +
              money(pt.value) +
              '" style="height:' +
              Math.max(2, (pt.value / maxVal) * 100) +
              '%"><small>' +
              (series.length > 16 && idx % Math.ceil(series.length / 10) !== 0 && idx !== series.length - 1
                ? ''
                : esc(pt.label)) +
              '</small></div>',
          )
          .join('') +
        '</div>'
      : '<div class="receipt"><img src="/ui/store.svg" width="150" alt=""><h3>Chưa có doanh thu trong khoảng thời gian đã chọn</h3>' +
        emptyChartCta +
        '</div>') +
    '</section>' +
    '<section class="box"><div class="between"><h2>Sản phẩm bán chạy</h2>' +
    icon('ChartColumnBig') +
    '</div>' +
    (top
      .map(
        (p, i) =>
          '<div class="item row"><span class="square">' +
          (i + 1) +
          '</span><b class="grow">' +
          esc(p.ten_sp) +
          '</b>' +
          num(p.tong_so_luong_ban) +
          ' SP</div>',
      )
      .join('') || empty('Chưa có sản phẩm bán ra trong kỳ')) +
    '</section></div>' +
    '<div class="columns"><section class="box"><div class="between"><h2>Đơn hàng gần đây</h2><a href="#orders">Xem tất cả →</a></div>' +
    table(
      ['Mã đơn', 'Thời gian', 'Tổng tiền', 'Trạng thái'],
      orders.map((o, i) => [
        btn('order:' + i, o.ma_dh, '', 'link'),
        time(o.ngay_dh),
        money(o.thanh_tien),
        o.trang_thai === 'COMPLETED' ? badge('Hoàn thành') : badge('Đã hủy', true),
      ]),
    ) +
    '</section><section class="box"><div class="between"><h2>Sắp hết hàng</h2><a href="#inventory">Kho hàng →</a></div><small>Tồn từ 5 trở xuống</small>' +
    (low
      .map((p) => '<div class="item between">' + esc(p.ten_sp) + badge(num(p.ton_kho) + ' SP', true) + '</div>')
      .join('') || empty('Không có hàng dưới ngưỡng')) +
    '</section></div></div>';

  const groupSelect = $('#dash-group', view);
  if (groupSelect) {
    groupSelect.onchange = () => {
      state.dashboardFilter.nhom_theo = groupSelect.value;
      dashboard(view);
    };
  }

  bind(view, (a) => {
    if (a === 'refresh') return route();
    if (a.startsWith('range:')) {
      const preset = a.split(':')[1];
      if (preset === 'today') {
        const d = todayISO();
        state.dashboardFilter = { preset: 'today', tu_ngay: d, den_ngay: d, nhom_theo: 'day' };
      } else if (preset === '7d') {
        state.dashboardFilter = {
          preset: '7d',
          tu_ngay: shiftDaysISO(6),
          den_ngay: todayISO(),
          nhom_theo: 'day',
        };
      } else if (preset === '30d') {
        state.dashboardFilter = {
          preset: '30d',
          tu_ngay: shiftDaysISO(29),
          den_ngay: todayISO(),
          nhom_theo: 'day',
        };
      } else if (preset === 'all') {
        state.dashboardFilter = { preset: 'all', tu_ngay: '', den_ngay: '', nhom_theo: 'year' };
      } else if (preset === 'custom') {
        state.dashboardFilter = {
          preset: 'custom',
          tu_ngay: f.tu_ngay || (isSuperstore() ? '2011-01-01' : shiftDaysISO(29)),
          den_ngay: f.den_ngay || (isSuperstore() ? '2014-12-31' : todayISO()),
          nhom_theo: f.nhom_theo || 'month',
        };
      }
      return dashboard(view);
    }
    if (a === 'apply-custom') {
      const tu = $('#dash-from', view)?.value || '';
      const den = $('#dash-to', view)?.value || '';
      if (tu && den && tu > den) {
        throw Error('Ngày bắt đầu không được lớn hơn ngày kết thúc.');
      }
      state.dashboardFilter.tu_ngay = tu;
      state.dashboardFilter.den_ngay = den;
      return dashboard(view);
    }
    if (a.startsWith('order:')) {
      return orderDetails(orders[a.split(':')[1]].ma_dh, route);
    }
  });
}

(async function boot() {
  await loadEnv();
  if (sessionStorage.getItem('mayToken')) {
    api('auth/me')
      .then((user) => {
        state.user = user;
        state.dashboardFilter = defaultDashboardFilter();
        shell();
      })
      .catch(() => {
        sessionStorage.removeItem('mayToken');
        login();
      });
  } else {
    login();
  }
})();
