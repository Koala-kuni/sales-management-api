import {
  $,
  esc,
  money,
  time,
  url,
  query,
  admin,
  api,
  btn,
  badge,
  search,
  table,
  title,
  pager,
  empty,
  bind,
  modal,
  confirmAction,
  notify,
  once,
} from './core.js';

const labels = {
  ma_sp: 'Mã sản phẩm',
  ten_sp: 'Tên sản phẩm',
  ma_ncc: 'Mã nhà cung cấp',
  ma_loai_sp: 'Mã loại',
  ten_loai_sp: 'Tên loại',
  ten_ncc: 'Tên nhà cung cấp',
  ma_nv: 'Mã nhân viên',
  ma_kh: 'Mã khách',
  ma_tk: 'Mã tài khoản',
  ho_ten: 'Họ tên',
  sdt: 'Điện thoại',
  email: 'Email',
  dia_chi: 'Địa chỉ',
  chuc_vu: 'Chức vụ',
  luong_cb: 'Lương cơ bản',
  mo_ta: 'Mô tả',
  ten_dang_nhap: 'Tên đăng nhập',
  mat_khau: 'Mật khẩu',
  mat_khau_moi: 'Mật khẩu mới',
  vai_tro: 'Quyền',
  dang_hoat_dong: 'Hoạt động',
  dang_lam_viec: 'Đang làm việc',
  dang_hop_tac: 'Hợp tác',
  dang_kinh_doanh: 'Đang bán',
  don_gia: 'Đơn giá',
  ton_kho: 'Tồn kho',
  ton_thuc_te: 'Tồn thực tế',
  ly_do: 'Lý do',
  so_luong: 'Số lượng',
  ghi_chu: 'Ghi chú',
  ma_dh: 'Mã đơn',
  ngay_dh: 'Ngày tạo',
  thanh_tien: 'Thành tiền',
  trang_thai: 'Trạng thái',
  thoi_gian: 'Thời gian',
  loai_giao_dich: 'Giao dịch',
  so_luong_thay_doi: 'Thay đổi',
  ton_truoc: 'Tồn trước',
  ton_sau: 'Tồn sau',
  ma_lo: 'Mã lô',
  ten_nv: 'Nhân viên',
  ma_lich_su: 'Mã giao dịch',
};
const fields = {
  products: 'ma_sp ten_sp don_gia ton_kho ma_loai_sp ma_ncc dang_kinh_doanh',
  customers: 'ma_kh ho_ten sdt email dia_chi',
  suppliers: 'ma_ncc ten_ncc sdt email dia_chi dang_hop_tac',
  employees: 'ma_nv ho_ten sdt email chuc_vu luong_cb dang_lam_viec',
  accounts: 'ma_tk ten_dang_nhap ma_nv ho_ten vai_tro dang_hoat_dong',
  categories: 'ma_loai_sp ten_loai_sp mo_ta',
  inventory: 'ma_sp ten_sp ton_kho don_gia',
  history: 'thoi_gian ma_sp loai_giao_dich so_luong_thay_doi ton_truoc ton_sau ma_nv',
  orders: 'ma_dh ngay_dh ma_kh ma_nv thanh_tien trang_thai',
};
const transaction = {
  TON_DAU: 'Tồn đầu',
  BAN_HANG: 'Bán hàng',
  NHAP_EXCEL: 'Nhập Excel',
  NHAP_THU_CONG: 'Nhập thủ công',
  HOAN_HUY_DON: 'Hoàn hủy đơn',
  DIEU_CHINH: 'Điều chỉnh',
};
function value(k, v) {
  if (v == null) return k === 'ma_kh' ? 'Khách lẻ' : '—';
  if (typeof v === 'boolean') return v ? badge('Có') : badge('Không', true);
  if (k === 'trang_thai') return v === 'COMPLETED' ? badge('Hoàn thành') : badge('Đã hủy', true);
  if (k === 'loai_giao_dich') return esc(transaction[v] || v);
  if (['ngay_dh', 'thoi_gian'].includes(k)) return time(v);
  if (['don_gia', 'luong_cb', 'thanh_tien'].includes(k)) return '<span class="money">' + money(v) + '</span>';
  return esc(v);
}
const numbers = ['don_gia', 'ton_kho', 'so_luong', 'ton_thuc_te', 'luong_cb'];
const optional = ['sdt', 'email', 'dia_chi', 'mo_ta', 'ghi_chu'];
function field(k, v, choices) {
  const required = optional.includes(k) ? '' : 'required';
  const type = numbers.includes(k)
    ? 'number'
    : k.startsWith('mat_khau')
      ? 'password'
      : k === 'email'
        ? 'email'
        : 'text';
  if (k.startsWith('dang_'))
    choices = [
      ['true', 'Có'],
      ['false', 'Không'],
    ];
  if (k === 'vai_tro')
    choices = [
      ['STAFF', 'Nhân viên'],
      ['ADMIN', 'Quản trị viên'],
    ];
  const control = choices
    ? '<select name="' +
      k +
      '" ' +
      required +
      '>' +
      choices
        .map(
          ([id, name]) =>
            '<option value="' +
            esc(id) +
            '" ' +
            (String(v) === id ? 'selected' : '') +
            '>' +
            esc(name) +
            '</option>',
        )
        .join('') +
      '</select>'
    : '<input name="' +
      k +
      '" type="' +
      type +
      '" value="' +
      esc(v) +
      '" ' +
      required +
      (type === 'number' ? ' min="' + (['don_gia', 'so_luong'].includes(k) ? 1 : 0) + '"' : '') +
      (type === 'password' ? ' autocomplete="new-password"' : '') +
      '>';
  return '<label>' + labels[k] + (required ? ' *' : '') + control + '</label>';
}
function editor(name, keys, initial, save, choices = {}) {
  const m = modal(
    name,
    '<form class="stack"><div class="fields">' +
      keys.map((k) => field(k, initial[k], choices[k])).join('') +
      '</div><button class="primary" type="submit">Lưu thay đổi</button></form>',
  );
  $('form', m).onsubmit = once(async function () {
    const body = {};
    for (const [k, v] of new FormData(this)) {
      body[k] = numbers.includes(k) ? Number(v) : k.startsWith('dang_') ? v === 'true' : v || null;
    }
    await save(body);
    m.close();
  });
}
export async function orderDetails(id, reload) {
  const o = await api('orders/' + url(id));
  const m = modal(
    'Đơn hàng ' + id,
    '<div class="stack"><div class="between">' +
      time(o.ngay_dh) +
      value('trang_thai', o.trang_thai) +
      '</div><p>Khách hàng: ' +
      value('ma_kh', o.ma_kh) +
      ' · Nhân viên: ' +
      esc(o.ma_nv) +
      '</p>' +
      table(
        ['Mã sản phẩm', 'Số lượng', 'Đơn giá', 'Thành tiền'],
        o.chi_tiet.map((d) => [esc(d.ma_sp), d.so_luong, money(d.don_gia), money(d.so_luong * d.don_gia)]),
      ) +
      '<div class="between"><h2>Tổng tiền</h2><h2>' +
      money(o.thanh_tien) +
      '</h2></div>' +
      (admin() && o.trang_thai === 'COMPLETED' ? btn('cancel', 'Hủy đơn và hoàn kho', '', 'danger') : '') +
      '</div>',
  );
  const cancel = $('[data-act=cancel]', m);
  if (cancel)
    cancel.onclick = () =>
      confirmAction(
        'Hủy đơn hàng',
        'Xác nhận hủy đơn ' + id + ' và hoàn số lượng đã bán vào kho?',
        'Hủy đơn',
        async () => {
          await api('orders/' + url(id) + '/cancel', 'PUT');
          notify('Đã hủy đơn và hoàn kho');
          reload();
        },
      );
}
const rowsTable = (keys, rows) =>
  table(
    keys.map((k) => labels[k]),
    rows.map((r) => keys.map((k) => value(k, r[k]))),
  );
async function options(path, key, name) {
  const list = [];
  for (let offset = 0; ; offset += 100) {
    const part = await api(path + query({ bo_qua: offset, gioi_han: 100 }));
    list.push(...part.map((r) => [r[key], r[name] + ' · ' + r[key]]));
    if (part.length < 100) break;
  }
  return list;
}
export function listing(view, id, name) {
  const cols = fields[id].split(' '),
    key = cols[0],
    inv = id === 'inventory',
    hist = id === 'history',
    orders = id === 'orders';
  const edit = admin() || id === 'customers',
    resource = inv ? 'products' : hist ? 'inventory/history' : id;
  const add = edit && !inv && !hist && !orders;
  let offset = 0,
    rows = [],
    rev = 0,
    delay,
    low = false;
  const tools = add
    ? btn('new', 'Thêm mới', 'Plus', 'primary')
    : inv
      ? btn('opening', 'Khởi tạo tồn đầu') + '<a class="btn primary" href="#imports">Nhập Excel</a>'
      : orders
        ? '<a class="btn primary" href="#pos">＋ Bán hàng</a>'
        : '';
  view.innerHTML =
    title(name, tools, orders && !admin() ? 'Các đơn hàng do bạn tạo' : '') +
    '<section class="box stack"><div class="row wrap">' +
    search('filter', hist ? 'Mã sản phẩm chính xác' : orders ? 'Mã đơn hàng chính xác' : 'Tìm kiếm…') +
    (inv ? btn('low', 'Tồn ≤ 5', 'ListFilter') : '') +
    btn('refresh', 'Làm mới', 'RefreshCw') +
    '</div><div id="rows"></div></section>';
  const input = $('#filter', view),
    out = $('#rows', view);
  function actions(r, i) {
    const b = (a, t, c = 'link') => btn(a + ':' + i, t, '', c);
    if (inv) return b('restock', 'Nhập') + b('adjust', 'Kiểm kê') + b('card', 'Thẻ kho');
    if (hist || orders) return b('detail', 'Chi tiết');
    if (id === 'accounts')
      return (
        b('role', 'Quyền') + b('status', r.dang_hoat_dong ? 'Khóa' : 'Mở khóa') + b('password', 'Mật khẩu')
      );
    return (
      b('detail', 'Xem') +
      (edit ? b('edit', 'Sửa') : '') +
      (admin() && id !== 'products' && r.dang_lam_viec !== false
        ? b('delete', id === 'employees' ? 'Cho nghỉ' : 'Xóa', 'ghost danger')
        : '')
    );
  }
  async function load() {
    const version = ++rev,
      q = input.value.trim();
    out.innerHTML = 'Đang tải…';
    try {
      const list =
        orders && q
          ? [await api('orders/' + url(q))]
          : await api(
              (low ? 'reports/low-stock' : resource) +
                query({
                  gioi_han: 16,
                  bo_qua: offset,
                  tu_khoa: !orders && !hist && !low ? q : '',
                  ma_sp: hist ? q : '',
                  nguong: low ? 5 : '',
                }),
            );
      if (version !== rev) return;
      rows = list.slice(0, 15);
      const shown = cols.filter(
        (k) => !['ma_ncc', 'ma_loai_sp', 'luong_cb', 'dia_chi', 'email'].includes(k) || k === key,
      );
      out.innerHTML =
        table(
          [...shown.map((k) => labels[k]), 'Thao tác'],
          rows.map((r, i) => [
            ...shown.map((k) => value(k, r[k])),
            '<div class="row">' + actions(r, i) + '</div>',
          ]),
        ) + pager(offset, list.length > 15);
    } catch (e) {
      if (version === rev) out.innerHTML = empty(e.message);
    }
  }
  input.oninput = () => {
    offset = 0;
    rev++;
    clearTimeout(delay);
    delay = setTimeout(load, 240);
  };
  function save(path, method = 'POST') {
    return async (data) => {
      const result = await api(path, method, data);
      notify(
        result?.canh_bao ||
          result?.thong_bao ||
          (result?.so_san_pham_da_khoi_tao != null
            ? 'Đã khởi tạo ' + result.so_san_pham_da_khoi_tao + ' sản phẩm'
            : 'Đã lưu thay đổi'),
      );
      load();
    };
  }
  bind(view, async (action) => {
    const [a, i] = action.split(':'),
      r = rows[i] || {},
      code = r[key],
      path = resource + '/' + url(code);
    if (a === 'refresh') return load();
    if (a === 'prev' || a === 'next') {
      offset += a === 'next' ? 15 : -15;
      return load();
    }
    if (a === 'low') {
      low = !low;
      input.disabled = low;
      input.value = '';
      offset = 0;
      $('[data-act=low]', view).classList.toggle('active', low);
      return load();
    }
    if (a === 'detail') {
      if (orders) return orderDetails(code, load);
      const data = await api(hist ? resource + '/' + r.ma_lich_su : path);
      return modal(
        name,
        table(
          ['Thông tin', 'Giá trị'],
          Object.keys(data)
            .filter((k) => labels[k])
            .map((k) => [labels[k], value(k, data[k])]),
        ),
      );
    }
    if (a === 'delete')
      return confirmAction(
        'Xác nhận',
        id === 'employees'
          ? 'Chuyển nhân viên ' + code + ' sang trạng thái nghỉ việc?'
          : 'Xóa bản ghi ' + code + '?',
        'Xác nhận',
        save(path, 'DELETE'),
      );
    if (a === 'role') return editor('Phân quyền · ' + code, ['vai_tro'], r, save(path + '/role', 'PATCH'));
    if (a === 'status')
      return confirmAction(
        'Trạng thái tài khoản',
        'Xác nhận ' + (r.dang_hoat_dong ? 'khóa ' : 'mở khóa ') + r.ten_dang_nhap + '?',
        'Xác nhận',
        () => save(path + '/status', 'PATCH')({ dang_hoat_dong: !r.dang_hoat_dong }),
      );
    if (a === 'password')
      return editor(
        'Đặt lại mật khẩu · ' + code,
        ['mat_khau_moi'],
        {},
        save(path + '/reset-password', 'PATCH'),
      );
    if (a === 'opening')
      return confirmAction(
        'Khởi tạo tồn đầu',
        'Ghi nhận tồn đầu cho các sản phẩm chưa có lịch sử kho?',
        'Khởi tạo',
        () => save('inventory/init-opening-stock')({}),
      );
    if (a === 'restock')
      return editor('Nhập hàng · ' + r.ten_sp, ['so_luong', 'ghi_chu'], {}, save(path + '/restock'));
    if (a === 'adjust')
      return editor(
        'Kiểm kê · ' + r.ten_sp + ' (đang có ' + r.ton_kho + ')',
        ['ton_thuc_te', 'ly_do'],
        {},
        (body) => save('inventory/adjustments')({ ...body, ma_sp: code }),
      );
    if (a === 'card') {
      const c = await api('inventory/products/' + url(code) + '/card?gioi_han=100');
      return modal(
        'Thẻ kho · ' + r.ten_sp,
        '<p>Tồn hiện tại: ' +
          c.ton_hien_tai +
          ' · Hiển thị ' +
          c.lich_su.length +
          '/' +
          c.tong_so_giao_dich +
          ' giao dịch</p>' +
          rowsTable(fields.history.split(' '), c.lich_su),
      );
    }
    if (a === 'new' || a === 'edit') {
      if (id === 'accounts')
        return editor(
          'Tạo tài khoản',
          ['ma_tk', 'ten_dang_nhap', 'mat_khau', 'ma_nv', 'vai_tro'],
          {},
          save('auth/register'),
          { ma_nv: await options('employees', 'ma_nv', 'ho_ten') },
        );
      const choices = {};
      if (id === 'products') {
        choices.ma_loai_sp = await options('categories', 'ma_loai_sp', 'ten_loai_sp');
        choices.ma_ncc = await options('suppliers', 'ma_ncc', 'ten_ncc');
      }
      const creating = a === 'new';
      const keys = cols.filter((k) => (creating ? k !== 'dang_lam_viec' : k !== key && k !== 'ton_kho'));
      editor(
        (creating ? 'Thêm mới · ' : 'Chỉnh sửa · ') + name,
        keys,
        { ton_kho: 0, luong_cb: 0, chuc_vu: 'Nhân viên bán hàng', ...r },
        creating ? save(resource) : save(path, 'PUT'),
        choices,
      );
    }
  });
  load();
}
