import {
  $,
  icon,
  esc,
  money,
  query,
  state,
  api,
  btn,
  search,
  table,
  title,
  pager,
  empty,
  bind,
  modal,
  confirmAction,
  notify,
  fail,
} from './core.js';

const cart = state.cart;
const isWalkIn = (c) => /^khách lẻ( tại quầy)?$/i.test(c.ho_ten.trim()) && !c.sdt && !c.email;
export function pos(view) {
  view.innerHTML =
    title('Bán tại quầy', '', 'Tìm sản phẩm, chọn khách hàng và tạo đơn.') +
    '<div class="sale"><section class="box stack">' +
    search('sku', 'Tìm theo tên hoặc mã sản phẩm', 'F3') +
    '<div id="categories" class="row wrap"></div><div id="stock">Đang tải sản phẩm…</div></section>' +
    '<section class="box ticket"><div class="between"><h2>' +
    icon('ShoppingBag') +
    ' Đơn hàng</h2>' +
    btn('clear', 'Làm mới', 'RefreshCw', 'ghost') +
    '</div>' +
    '<div id="buyer"></div><div class="picker">' +
    search('customer', 'Tìm tên, mã, số điện thoại', 'F4') +
    '<div id="matches" class="results" hidden></div></div>' +
    '<div class="grow" id="lines"></div><div id="sum"></div></section></div>';
  const stock = $('#stock', view),
    input = $('#sku', view),
    customer = $('#customer', view),
    matches = $('#matches', view);
  let products = [],
    categories = [],
    selected = '',
    offset = 0,
    revision = 0,
    lookup = 0,
    customers = [],
    pt,
    ct;
  const page = 10;
  function buyer() {
    const c = state.customer;
    $('#buyer', view).innerHTML =
      '<div class="row chosen">' +
      icon('UserRound') +
      '<div class="grow"><b>' +
      esc(c?.ho_ten || 'Khách lẻ') +
      '</b>' +
      (c ? '<small class="block">' + esc([c.ma_kh, c.sdt].filter(Boolean).join(' · ')) + '</small>' : '') +
      '</div>' +
      (c ? btn('guest', 'Bỏ chọn', '', 'link') : '') +
      '</div>';
    customer.value = '';
    hide();
  }
  function hide() {
    if (!state.customer)
      $('#buyer', view).innerHTML = '<div class="row chosen">' + icon('UserRound') + '<b>Khách lẻ</b></div>';
    matches.hidden = true;
    lookup++;
    clearTimeout(ct);
  }
  function findCustomer() {
    const key = customer.value.trim(),
      id = ++lookup;
    // Giữ ô tìm kiếm cố định và tránh hiện Khách lẻ hai lần.
    const current = $('#buyer', view);
    if (!state.customer)
      current.innerHTML = '<div class="row chosen">' + icon('Search') + '<b>Chọn khách hàng</b></div>';
    matches.hidden = false;
    customers = [];
    const guest = key ? '' : btn('guest', 'Khách lẻ', 'UserRound');
    matches.innerHTML = guest + '<div class="sub" style="padding:10px">Đang tìm…</div>';
    clearTimeout(ct);
    ct = setTimeout(
      async () => {
        try {
          const data = await api('customers' + query({ tu_khoa: key, gioi_han: 30 }));
          if (id !== lookup) return;
          customers = data.filter((c) => !isWalkIn(c));
          matches.innerHTML =
            guest +
            customers
              .map(
                (c, i) =>
                  '<button type="button" data-act="pick:' +
                  i +
                  '">' +
                  icon('UserRound') +
                  '<span>' +
                  esc(c.ho_ten) +
                  '<small>' +
                  esc([c.ma_kh, c.sdt].filter(Boolean).join(' · ')) +
                  '</small></span></button>',
              )
              .join('') +
            (key && !customers.length
              ? '<div class="empty">Không tìm thấy khách hàng.<br>' +
                btn('resetSearch', 'Xóa tìm kiếm', '', 'link') +
                '</div>'
              : '');
        } catch (e) {
          if (id === lookup) matches.innerHTML = guest + empty(e.message);
        }
      },
      key ? 180 : 0,
    );
  }
  customer.onfocus = customer.oninput = findCustomer;
  customer.onclick = () => {
    if (matches.hidden) findCustomer();
  };
  // Safari không tự chuyển focus sang button khi chọn một kết quả.
  matches.onmousedown = (e) => {
    if (e.target.closest('button')) e.preventDefault();
  };
  customer.onkeydown = (e) => {
    if (e.key === 'Escape') {
      hide();
      customer.blur();
    }
    if (e.key === 'ArrowDown') $('button', matches)?.focus();
    if (e.key === 'Enter' && customers.length && !matches.hidden) {
      state.customer = customers[0];
      buyer();
      customer.blur();
    }
  };
  view.onfocusout = (e) => {
    if (e.target.closest('.picker') && !e.relatedTarget?.closest('.picker')) hide();
  };
  view.onpointerdown = (e) => {
    if (!e.target.closest('.picker')) hide();
  };
  function filters() {
    $('#categories', view).innerHTML = [{ ma_loai_sp: '', ten_loai_sp: 'Tất cả' }, ...categories]
      .map((c, i) =>
        btn('cat:' + i, c.ten_loai_sp, '', 'pill ' + (c.ma_loai_sp === selected ? 'active' : '')),
      )
      .join('');
  }
  async function load() {
    const id = ++revision;
    try {
      const data = await api(
        'products' +
          query({
            tu_khoa: input.value.trim(),
            ma_loai_sp: selected,
            dang_kinh_doanh: true,
            bo_qua: offset,
            gioi_han: page + 1,
          }),
      );
      if (id !== revision) return;
      products = data.slice(0, page);
      stock.innerHTML =
        table(
          ['Sản phẩm', 'Tồn', 'Đơn giá', ''],
          products.map((p, i) => [
            '<b>' + esc(p.ten_sp) + '</b><small>' + esc(p.ma_sp) + '</small>',
            p.ton_kho,
            '<span class="money">' + money(p.don_gia) + '</span>',
            p.ton_kho ? btn('add:' + i, 'Thêm', 'Plus', 'link') : 'Hết hàng',
          ]),
          'Không có sản phẩm phù hợp',
        ) + pager(offset, data.length > page, page);
    } catch (e) {
      if (id === revision) stock.innerHTML = empty(e.message);
    }
  }
  input.oninput = () => {
    revision++;
    clearTimeout(pt);
    offset = 0;
    pt = setTimeout(load, 180);
  };
  function change(p, n) {
    if (!Number.isSafeInteger(n) || n < 0 || n > p.ton_kho)
      notify('Số lượng hợp lệ từ 0 đến ' + p.ton_kho, true);
    else if (n === 0) cart.delete(p.ma_sp);
    else cart.set(p.ma_sp, { ...p, n });
    render();
  }
  function render() {
    let total = 0,
      count = 0;
    $('#lines', view).innerHTML =
      [...cart.values()]
        .map((p, i) => {
          total += p.don_gia * p.n;
          count += p.n;
          return (
            '<div class="item"><div class="between"><b>' +
            esc(p.ten_sp) +
            '</b>' +
            btn('remove:' + i, 'Xóa', '', 'ghost danger') +
            '</div><small>' +
            money(p.don_gia) +
            ' / sản phẩm</small><div class="between"><div class="quantity">' +
            btn('minus:' + i, '−') +
            '<input type="number" aria-label="Số lượng" data-line="' +
            i +
            '" value="' +
            p.n +
            '" min="0" max="' +
            p.ton_kho +
            '">' +
            btn('plus:' + i, '+') +
            '</div><b>' +
            money(p.don_gia * p.n) +
            '</b></div></div>'
          );
        })
        .join('') || empty('Chọn sản phẩm để thêm vào đơn');
    $('#sum', view).innerHTML =
      '<div class="total between"><span>Tổng tiền (' +
      count +
      ')</span><strong>' +
      money(total) +
      '</strong></div>' +
      btn('checkout', 'Tạo đơn hàng', 'ArrowRight', 'primary wide');
    $('[data-act=checkout]', view).disabled = !cart.size || state.pending;
  }
  $('#lines', view).onchange = (e) => {
    if (e.target.value === '') return render();
    change([...cart.values()][e.target.dataset.line], Number(e.target.value));
  };
  function clear() {
    cart.clear();
    state.customer = null;
    buyer();
    render();
  }
  async function checkout() {
    if (state.pending || !cart.size) return;
    const data = {
      ma_kh: state.customer?.ma_kh ?? null,
      chi_tiet: [...cart.values()].map((p) => ({ ma_sp: p.ma_sp, so_luong: p.n })),
    };
    state.pending = true;
    render();
    try {
      const order = await api('orders', 'POST', data);
      clear();
      load();
      modal(
        'Đã tạo đơn hàng',
        '<div class="receipt"><span class="badge">' +
          icon('CircleCheck') +
          ' Hoàn thành</span><h1>' +
          money(order.thanh_tien) +
          '</h1><p>' +
          esc(order.ma_dh) +
          '</p><p>' +
          esc(order.ma_kh || 'Khách lẻ') +
          '</p></div>',
      );
    } finally {
      state.pending = false;
      render();
    }
  }
  bind(view, async (action) => {
    if (state.pending) return;
    const [a, i] = action.split(':'),
      p = products[i],
      line = [...cart.values()][i];
    if (a === 'pick' || a === 'guest') {
      state.customer = a === 'guest' ? null : customers[i];
      buyer();
    }
    if (a === 'resetSearch') {
      customer.value = '';
      customer.focus();
      findCustomer();
    }
    if (a === 'cat') {
      selected = categories[i - 1]?.ma_loai_sp || '';
      offset = 0;
      filters();
      load();
    }
    if (a === 'next' || a === 'prev') {
      offset += a === 'next' ? page : -page;
      load();
    }
    if (a === 'add') change(p, (cart.get(p.ma_sp)?.n || 0) + 1);
    if (line && ['plus', 'minus', 'remove'].includes(a))
      change(line, a === 'remove' ? 0 : line.n + (a === 'plus' ? 1 : -1));
    if (a === 'clear')
      cart.size
        ? confirmAction('Làm mới đơn hàng', 'Bỏ toàn bộ sản phẩm và khách hàng đã chọn?', 'Làm mới', clear)
        : clear();
    if (a === 'checkout') {
      if (customer.value.trim()) {
        customer.focus();
        findCustomer();
        notify('Chọn kết quả hoặc xóa từ khóa trước khi tạo đơn.', true);
        return;
      }
      await checkout();
    }
  });
  buyer();
  render();
  filters();
  load();
  async function loadCategories() {
    for (let start = 0; view.isConnected; start += 100) {
      const list = await api('categories' + query({ gioi_han: 100, bo_qua: start }));
      categories.push(...list);
      filters();
      if (list.length < 100) return;
    }
  }
  loadCategories().catch(fail);
}
