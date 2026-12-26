import {
  $,
  icon,
  esc,
  money,
  num,
  fmtDate,
  time,
  url,
  query,
  state,
  admin,
  api,
  btn,
  badge,
  table,
  title,
  pager,
  empty,
  bind,
  modal,
  notify,
  once,
} from './core.js';

const captions = {
  so_luong_nhap: 'Số lượng nhập',
  ton_du_kien: 'Tồn dự kiến',
  dang_kinh_doanh: 'Đang bán',
  ma_sp: 'Mã hàng',
  ten_sp: 'Sản phẩm',
  ma_loai_sp: 'Mã loại',
  ma_ncc: 'Nhà cung cấp',
  don_gia: 'Đơn giá',
  ton_kho: 'Tồn kho',
  so_luong: 'Số lượng',
  ghi_chu: 'Ghi chú',
  dong: 'Dòng',
  cot: 'Cột',
  nguyen_nhan: 'Nguyên nhân',
  gia_tri: 'Giá trị',
  ton_truoc: 'Tồn trước',
  ton_sau: 'Tồn sau',
};

function excelTable(rows) {
  const keys = Object.keys(rows[0] || {});
  return table(
    keys.map((k) => captions[k] || k.replaceAll('_', ' ')),
    rows.map((r) => keys.map((k) => esc(r[k]))),
  );
}

function fmtSize(bytes) {
  if (!bytes) return '0 B';
  if (bytes < 1024) return bytes + ' B';
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
  return (bytes / (1024 * 1024)).toFixed(2) + ' MB';
}

function renderSuperstoreStatsTable(tk) {
  return table(
    ['Bảng / Đối tượng dữ liệu', 'Số lượng dự kiến'],
    [
      ['Nhân viên (NV001 → NV013)', '<b>' + num(tk.nhan_vien) + '</b>'],
      ['Tài khoản hệ thống (1 Admin, 11 Staff)', '<b>' + num(tk.tai_khoan) + '</b>'],
      ['Khách hàng', '<b>' + num(tk.khach_hang) + '</b>'],
      ['Loại sản phẩm', '<b>' + num(tk.loai_san_pham) + '</b>'],
      ['Nhà cung cấp', '<b>' + num(tk.nha_cung_cap) + '</b>'],
      ['Sản phẩm', '<b>' + num(tk.san_pham) + '</b>'],
      ['Đơn hàng lịch sử', '<b>' + num(tk.don_hang) + '</b>'],
      ['Chi tiết đơn hàng (sau gộp trùng)', '<b>' + num(tk.chi_tiet_don_hang) + '</b>'],
      ['Bản ghi tồn đầu (TON_DAU)', '<b>' + num(tk.ton_dau) + '</b>'],
    ],
  );
}

function renderSuperstoreSummaryCards(tk) {
  return (
    '<div class="stats">' +
    [
      ['Tổng tồn kho', num(tk.tong_ton_kho) + ' SP', 'Warehouse'],
      ['Tổng doanh thu dự kiến', money(tk.tong_doanh_thu), 'CircleDollarSign'],
      [
        'Khoảng thời gian',
        fmtDate(tk.ngay_bat_dau) + ' → ' + fmtDate(tk.ngay_ket_thuc),
        'History',
      ],
      ['Tỷ giá quy đổi', '1 USD = ' + num(tk.ty_gia_vnd) + ' ₫', 'Wallet'],
    ]
      .map(
        ([k, v, i]) =>
          '<div class="box"><div class="row sub"><span class="square">' +
          icon(i) +
          '</span>' +
          k +
          '</div><div class="metric ss-metric">' +
          esc(v) +
          '</div></div>',
      )
      .join('') +
    '</div>'
  );
}

export function imports(view) {
  const allowSuperstore = admin() && Boolean(state.env?.superstore_import_enabled);
  let activeTab = allowSuperstore ? 'superstore' : 'regular';
  let offset = 0,
    rows = [],
    rev = 0;

  // Trạng thái riêng cho chức năng Import Dataset Superstore
  let ssPreview = null;
  let ssResult = null;
  let ssExistingBatch = null;
  let ssErrorMsg = '';
  let ssErrorList = [];
  let ssSampleTab = 'san_pham';
  let ssBusy = '';

  view.innerHTML =
    title(
      'Nhập Excel',
      allowSuperstore
        ? '<div class="row wrap">' +
            btn('tab:superstore', 'Import Dataset Superstore', 'Sheet', 'pill active') +
            btn('tab:regular', 'Nhập hàng & Sản phẩm mới', 'Package', 'pill') +
            '</div>'
        : '',
      allowSuperstore
        ? 'Môi trường Superstore: hỗ trợ nạp trực tiếp Dataset_Superstore.xlsx hoặc nhập lô sản phẩm/tồn kho.'
        : 'Tải mẫu, điền dữ liệu rồi kiểm tra trước khi xác nhận.',
    ) +
    '<div id="ss-panel" class="stack"' +
    (allowSuperstore ? '' : ' hidden') +
    '></div>' +
    '<section id="reg-panel" class="stack"' +
    (allowSuperstore ? ' hidden' : '') +
    '><form id="reg-form" class="box stack"><div class="between wrap"><h2>Nhập theo lô</h2>' +
    btn('template', 'Tải tệp mẫu', 'FileDown', 'link') +
    '</div><div class="row wrap">' +
    '<select aria-label="Loại lô" name="kind"><option value="restock">Nhập thêm hàng</option><option value="products">Tạo sản phẩm mới</option></select><input class="grow" name="file" type="file" accept=".xlsx" required><button type="submit" class="primary">' +
    icon('Sheet') +
    ' Xem trước</button></div><p class="error"></p></form>' +
    '<div class="box"><h2>Lịch sử nhập</h2><div id="lots"></div></div></section>';

  const form = $('#reg-form', view),
    out = $('#lots', view),
    ssPanel = $('#ss-panel', view),
    regPanel = $('#reg-panel', view);

  function syncTabs() {
    if (!allowSuperstore) return;
    ssPanel.hidden = activeTab !== 'superstore';
    regPanel.hidden = activeTab !== 'regular';
    view.querySelectorAll('[data-act^="tab:"]').forEach((el) => {
      el.classList.toggle('active', el.dataset.act === 'tab:' + activeTab);
    });
  }

  function renderSuperstore() {
    if (!allowSuperstore) return;

    // 1. Đã hoàn tất xác nhận ngay trong phiên này
    if (ssResult) {
      const tk = ssResult.thong_ke;
      ssPanel.innerHTML =
        '<div class="box stack ss-success">' +
        '<div class="between wrap"><div><h2>' +
        badge('Đã nhập thành công') +
        ' Import Dataset Superstore hoàn tất</h2><p class="sub">Mã lô <b>' +
        esc(ssResult.ma_lo) +
        '</b> · Tệp <b>' +
        esc(ssResult.ten_file) +
        '</b> · Thời gian xử lý ' +
        esc(ssResult.thoi_gian_xu_ly_giay) +
        ' giây</p></div></div>' +
        '<p>' +
        esc(ssResult.thong_bao) +
        '</p>' +
        renderSuperstoreSummaryCards(tk) +
        renderSuperstoreStatsTable(tk) +
        '<div class="row wrap">' +
        '<a href="#home" class="btn primary">' +
        icon('LayoutDashboard') +
        ' Xem Tổng quan</a>' +
        '<a href="#products" class="btn">' +
        icon('Package') +
        ' Sản phẩm (' +
        num(tk.san_pham) +
        ')</a>' +
        '<a href="#orders" class="btn">' +
        icon('ReceiptText') +
        ' Đơn hàng (' +
        num(tk.don_hang) +
        ')</a>' +
        '<a href="#inventory" class="btn">' +
        icon('Warehouse') +
        ' Quản lý kho</a>' +
        '</div></div>';
      return;
    }

    // 2. Database Superstore đã từng nhập Dataset Superstore trước đó -> khóa không cho nhập trùng
    if (ssExistingBatch) {
      ssPanel.innerHTML =
        '<div class="box stack">' +
        '<div class="between wrap"><h2>' +
        badge('Đã có dữ liệu Superstore') +
        ' Dataset Superstore đã được nhập</h2><span class="sub">Mã lô: <b>' +
        esc(ssExistingBatch.ma_lo) +
        '</b></span></div>' +
        '<p>Cơ sở dữ liệu Superstore đã được nạp đầy đủ dữ liệu từ tệp <b>' +
        esc(ssExistingBatch.ten_file) +
        '</b> lúc ' +
        (ssExistingBatch.ngay_xac_nhan ? time(ssExistingBatch.ngay_xac_nhan) : time(ssExistingBatch.ngay_tao)) +
        '. Hệ thống khóa chức năng tải lên lại để tránh trùng lặp hoặc ghi đè dữ liệu.</p>' +
        '<div class="row wrap">' +
        '<a href="#home" class="btn primary">' +
        icon('LayoutDashboard') +
        ' Xem Tổng quan</a>' +
        '<a href="#products" class="btn">' +
        icon('Package') +
        ' Sản phẩm</a>' +
        '<a href="#orders" class="btn">' +
        icon('ReceiptText') +
        ' Đơn hàng</a>' +
        '<a href="#inventory" class="btn">' +
        icon('Warehouse') +
        ' Quản lý kho</a>' +
        btn('ss-detail-existing', 'Xem chi tiết lô', 'Sheet', 'link') +
        '</div></div>';
      return;
    }

    // 3. Màn hình tải file + xem trước (Preview) & xác nhận (Confirm)
    let html =
      '<form id="ss-form" class="box stack">' +
      '<div class="between wrap"><div><h2>Import Dataset Superstore (.xlsx)</h2>' +
      '<p class="sub">Tải lên tệp chuẩn <code>data/Dataset_Superstore.xlsx</code> gồm 6 sheet bắt buộc: ' +
      '<b>Orders, LoaiSP, NhanVien, SanPham, KhachHang, DonHang</b> (tối đa 25 MB, quy đổi 1 USD = 26.000 ₫).</p></div>' +
      '<span class="env-badge env-superstore">CHỈ MÔI TRƯỜNG SUPERSTORE</span></div>' +
      '<div class="row wrap">' +
      '<input id="ss-file" class="grow" name="file" type="file" accept=".xlsx" required' +
      (ssBusy ? ' disabled' : '') +
      '>' +
      '<button type="submit" class="primary"' +
      (ssBusy ? ' disabled' : '') +
      '>' +
      icon('Sheet') +
      (ssBusy === 'preview' ? ' Đang đọc và kiểm tra file…' : ' Xem trước dữ liệu') +
      '</button></div>' +
      '<small id="ss-file-info" class="sub">Chưa chọn tệp nào.</small>' +
      (ssBusy
        ? '<div class="ss-loading">' +
          esc(
            ssBusy === 'preview'
              ? 'Đang phân tích các sheet Excel và tính toán thống kê dự kiến (chưa ghi vào CSDL)…'
              : 'Đang nhập toàn bộ dữ liệu Superstore và khởi tạo tồn đầu trong một giao dịch PostgreSQL…',
          ) +
          '</div>'
        : '') +
      (ssErrorMsg ? '<p class="error" role="alert">' + esc(ssErrorMsg) + '</p>' : '') +
      (ssErrorList.length
        ? '<div><h3>Chi tiết lỗi phát hiện (' +
          num(ssErrorList.length) +
          ')</h3>' +
          table(
            ['Sheet', 'Dòng', 'Cột', 'Giá trị', 'Nguyên nhân'],
            ssErrorList.slice(0, 50).map((e) => [
              esc(e.sheet || '—'),
              e.dong != null ? num(e.dong) : '—',
              esc(e.cot || '—'),
              esc(e.gia_tri ?? '—'),
              esc(e.nguyen_nhan),
            ]),
          ) +
          '</div>'
        : '') +
      '</form>';

    if (ssPreview) {
      const tk = ssPreview.thong_ke;
      const samples = ssPreview.du_lieu_mau || {};
      const sampleRows = samples[ssSampleTab] || [];
      let sampleHtml = '';
      if (ssSampleTab === 'san_pham') {
        sampleHtml = table(
          ['Mã SP', 'Tên sản phẩm', 'Mã loại', 'NCC', 'Đơn giá', 'Tồn đầu'],
          sampleRows.map((x) => [
            esc(x.ma_sp),
            esc(x.ten_sp),
            esc(x.ma_loai_sp),
            esc(x.ma_ncc),
            money(x.don_gia),
            num(x.ton_kho),
          ]),
        );
      } else if (ssSampleTab === 'khach_hang') {
        sampleHtml = table(
          ['Mã KH', 'Họ tên', 'Địa chỉ'],
          sampleRows.map((x) => [esc(x.ma_kh), esc(x.ho_ten), esc(x.dia_chi || '—')]),
        );
      } else {
        sampleHtml = table(
          ['Mã đơn', 'Ngày đơn', 'Mã KH', 'Mã NV', 'Thành tiền', 'Trạng thái'],
          sampleRows.map((x) => [
            esc(x.ma_dh),
            fmtDate(x.ngay_dh),
            esc(x.ma_kh),
            esc(x.ma_nv),
            money(x.thanh_tien),
            badge('Hoàn thành'),
          ]),
        );
      }

      html +=
        '<div class="box stack">' +
        '<div class="between wrap"><div><h2>Kết quả xem trước · Lô ' +
        esc(ssPreview.ma_lo) +
        '</h2><p class="sub">Tệp <b>' +
        esc(ssPreview.ten_file) +
        '</b> · SHA-256: <code>' +
        esc(ssPreview.ma_bam_file.slice(0, 12)) +
        '…</code> · Dữ liệu nghiệp vụ chưa bị thay đổi.</p></div>' +
        badge(ssPreview.co_the_xac_nhan ? 'Hợp lệ · Sẵn sàng xác nhận' : 'Không thể xác nhận', !ssPreview.co_the_xac_nhan) +
        '</div>' +
        renderSuperstoreSummaryCards(tk) +
        '<div class="row wrap">' +
        badge('Lỗi: ' + num(ssPreview.tong_so_loi), ssPreview.tong_so_loi > 0) +
        '<span class="badge soft">Cảnh báo: ' +
        num(ssPreview.tong_so_canh_bao) +
        '</span></div>' +
        (ssPreview.danh_sach_canh_bao?.length
          ? '<div class="ss-warn">' +
            ssPreview.danh_sach_canh_bao.map((w) => '<div>• ' + esc(w) + '</div>').join('') +
            '</div>'
          : '') +
        renderSuperstoreStatsTable(tk) +
        '<div class="stack"><div class="between wrap"><h3>Dữ liệu mẫu (5 dòng đầu mỗi bảng)</h3><div class="row wrap">' +
        btn('ss-sample:san_pham', 'Sản phẩm', '', 'pill' + (ssSampleTab === 'san_pham' ? ' active' : '')) +
        btn('ss-sample:khach_hang', 'Khách hàng', '', 'pill' + (ssSampleTab === 'khach_hang' ? ' active' : '')) +
        btn('ss-sample:don_hang', 'Đơn hàng', '', 'pill' + (ssSampleTab === 'don_hang' ? ' active' : '')) +
        '</div></div>' +
        sampleHtml +
        '</div>' +
        '<div class="between wrap ss-actions">' +
        btn('ss-cancel', 'Hủy xem trước', 'X', '') +
        '<button type="button" data-act="ss-confirm" class="primary"' +
        (!ssPreview.co_the_xac_nhan || ssBusy ? ' disabled' : '') +
        '>' +
        icon('Check') +
        (ssBusy === 'confirm' ? ' Đang nhập dữ liệu…' : ' Xác nhận nhập dữ liệu') +
        '</button></div></div>';
    }

    ssPanel.innerHTML = html;

    const ssFile = $('#ss-file', ssPanel);
    const ssFileInfo = $('#ss-file-info', ssPanel);
    if (ssFile) {
      ssFile.onchange = () => {
        const f = ssFile.files?.[0];
        ssFileInfo.textContent = f
          ? 'Đã chọn: ' + f.name + ' (' + fmtSize(f.size) + ')'
          : 'Chưa chọn tệp nào.';
      };
    }

    const ssForm = $('#ss-form', ssPanel);
    if (ssForm) {
      ssForm.onsubmit = async (e) => {
        e.preventDefault();
        if (ssBusy) return;
        const f = ssFile?.files?.[0];
        if (!f) {
          ssErrorMsg = 'Vui lòng chọn file .xlsx để kiểm tra.';
          renderSuperstore();
          return;
        }
        if (!f.name.toLowerCase().endsWith('.xlsx')) {
          ssErrorMsg = 'Định dạng file không hợp lệ. Chỉ chấp nhận file Excel có đuôi .xlsx.';
          ssErrorList = [];
          ssPreview = null;
          renderSuperstore();
          return;
        }
        const body = new FormData();
        body.append('file', f);
        ssBusy = 'preview';
        ssErrorMsg = '';
        ssErrorList = [];
        ssPreview = null;
        renderSuperstore();
        try {
          ssPreview = await api('imports/superstore/preview', 'POST', body);
          notify('Kiểm tra file Superstore hợp lệ. Vui lòng xem trước rồi bấm Xác nhận.');
        } catch (err) {
          ssErrorMsg = err.payload?.detail || err.message;
          ssErrorList = Array.isArray(err.payload?.danh_sach_loi) ? err.payload.danh_sach_loi : [];
          if (err.payload?.da_import_superstore) {
            await checkExistingSuperstore();
          }
        } finally {
          ssBusy = '';
          renderSuperstore();
          load();
        }
      };
    }
  }

  async function checkExistingSuperstore() {
    if (!allowSuperstore) return;
    try {
      const confirmed = await api('imports?loai_import=SUPERSTORE&trang_thai=CONFIRMED&gioi_han=1');
      ssExistingBatch = confirmed[0] || null;
    } catch {
      ssExistingBatch = null;
    }
    renderSuperstore();
  }

  async function load() {
    const version = ++rev;
    try {
      const data = await api('imports' + query({ bo_qua: offset, gioi_han: 16 }));
      if (version !== rev) return;
      rows = data.slice(0, 15);
      out.innerHTML =
        table(
          ['Tệp', 'Loại', 'Ngày tạo', 'Số dòng', 'Trạng thái', ''],
          rows.map((r, i) => [
            esc(r.ten_file),
            esc(
              {
                NHAP_THEM_HANG: 'Nhập kho',
                TAO_SAN_PHAM: 'Sản phẩm mới',
                SUPERSTORE: 'Superstore',
              }[r.loai_import] || r.loai_import,
            ),
            time(r.ngay_tao),
            num(r.tong_so_dong),
            badge(
              { PREVIEW: 'Chờ xác nhận', CONFIRMED: 'Đã nhập', INVALID: 'Có lỗi' }[r.trang_thai],
              r.trang_thai === 'INVALID',
            ),
            btn('lot:' + i, 'Chi tiết', '', 'link'),
          ]),
        ) + pager(offset, data.length > 15);
    } catch (e) {
      out.innerHTML = empty(e.message);
    }
  }

  function preview(r) {
    const isSS = r.loai_import === 'SUPERSTORE';
    const pending = r.trang_thai === 'PREVIEW' && !isSS;
    let bodyHtml =
      '<div class="stack"><p>' +
      esc(r.ten_file) +
      ' · ' +
      num(r.so_dong_hop_le) +
      '/' +
      num(r.tong_so_dong) +
      ' dòng hợp lệ</p>' +
      (r.danh_sach_loi?.length ? excelTable(r.danh_sach_loi) : '');

    if (isSS && r.du_lieu_xem_truoc?.[0]?.thong_ke) {
      bodyHtml += renderSuperstoreStatsTable(r.du_lieu_xem_truoc[0].thong_ke);
    } else if (r.du_lieu_xem_truoc?.length) {
      bodyHtml += excelTable(r.du_lieu_xem_truoc);
    }
    if (pending) bodyHtml += btn('confirm', 'Xác nhận nhập kho', 'Check', 'primary');
    bodyHtml += '</div>';

    const m = modal('Lô ' + r.ma_lo, bodyHtml);
    if (pending)
      $('[data-act=confirm]', m).onclick = once(async () => {
        await api('imports/' + url(r.ma_lo) + '/confirm', 'POST', {
          ma_bam_file: r.ma_bam_file,
          ma_phien_preview: r.ma_phien_preview,
        });
        m.close();
        form.reset();
        notify('Đã nhập dữ liệu');
        load();
      });
  }

  form.onsubmit = once(async () => {
    const body = new FormData(form),
      path = 'imports/' + form.kind.value + '/preview';
    body.delete('kind');
    $('.error', form).textContent = '';
    try {
      preview(await api(path, 'POST', body));
    } catch (e) {
      $('.error', form).textContent = e.message;
    } finally {
      offset = 0;
      load();
    }
  });

  bind(view, async (a) => {
    if (a.startsWith('tab:')) {
      activeTab = a.split(':')[1];
      syncTabs();
      return;
    }
    if (a === 'template')
      return api('imports/templates/' + form.kind.value, 'GET', null, 'mau-' + form.kind.value);
    if (a.startsWith('lot:')) return preview(await api('imports/' + url(rows[a.split(':')[1]].ma_lo)));
    if (a === 'ss-detail-existing' && ssExistingBatch) {
      return preview(await api('imports/' + url(ssExistingBatch.ma_lo)));
    }
    if (a.startsWith('ss-sample:')) {
      ssSampleTab = a.split(':')[1];
      renderSuperstore();
      return;
    }
    if (a === 'ss-cancel') {
      ssPreview = null;
      ssErrorMsg = '';
      ssErrorList = [];
      renderSuperstore();
      return;
    }
    if (a === 'ss-confirm' && ssPreview && !ssBusy) {
      ssBusy = 'confirm';
      ssErrorMsg = '';
      renderSuperstore();
      try {
        ssResult = await api('imports/superstore/' + url(ssPreview.ma_lo) + '/confirm', 'POST', {
          ma_bam_file: ssPreview.ma_bam_file,
          ma_phien_preview: ssPreview.ma_phien_preview,
        });
        ssPreview = null;
        notify('Nhập Dataset Superstore thành công!');
        load();
      } catch (err) {
        ssErrorMsg = err.payload?.detail || err.message;
        notify(ssErrorMsg, true);
      } finally {
        ssBusy = '';
        renderSuperstore();
      }
      return;
    }
    offset += a === 'next' ? 15 : -15;
    load();
  });

  syncTabs();
  if (allowSuperstore) checkExistingSuperstore();
  load();
}

function business(r, products, employees, categories) {
  return (
    '<div class="stats">' +
    [
      ['Doanh thu', money(r.tong_doanh_thu)],
      ['Đơn hoàn thành', num(r.so_don_hoan_thanh)],
      ['Đã hủy', num(r.so_don_da_huy)],
      ['Trung bình / đơn', money(r.gia_tri_trung_binh_don)],
    ]
      .map(([k, n]) => '<div class="box">' + k + '<div class="metric">' + n + '</div></div>')
      .join('') +
    '</div>' +
    [
      [
        'Doanh thu',
        ['Kỳ', 'Đơn hoàn thành', 'Doanh thu'],
        r.chi_tiet_theo_ky.map((x) => [esc(x.ky), num(x.so_don_hoan_thanh), money(x.doanh_thu)]),
      ],
      [
        'Sản phẩm bán chạy',
        ['Tên', 'Số lượng', 'Doanh thu'],
        products.map((x) => [esc(x.ten_sp), num(x.tong_so_luong_ban), money(x.tong_doanh_thu)]),
      ],
      [
        'Hiệu suất nhân viên',
        ['Họ tên', 'Số đơn', 'Doanh thu'],
        employees.map((x) => [esc(x.ho_ten), num(x.so_don_hoan_thanh), money(x.tong_doanh_thu)]),
      ],
      [
        'Theo loại sản phẩm',
        ['Loại', 'Số lượng', 'Doanh thu'],
        categories.map((x) => [esc(x.ten_loai_sp), num(x.tong_so_luong_ban), money(x.tong_doanh_thu)]),
      ],
    ]
      .map(([name, cols, rows]) => '<div class="box"><h2>' + name + '</h2>' + table(cols, rows) + '</div>')
      .join('')
  );
}

function renderInventoryPaged(container, r) {
  const PAGE_SIZE = 50;
  let page = 0;
  let keyword = '';

  function draw() {
    const kw = keyword.trim().toLowerCase();
    const filtered = kw
      ? r.xuat_nhap_ton.filter(
          (x) =>
            (x.ten_sp || '').toLowerCase().includes(kw) ||
            (x.ma_sp || '').toLowerCase().includes(kw),
        )
      : r.xuat_nhap_ton;
    const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
    if (page >= totalPages) page = totalPages - 1;
    const slice = filtered.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);
    const displayRows = [...slice, { ...r.tong_hop, ma_sp: '', ten_sp: 'Tổng cộng toàn kỳ' }];

    container.innerHTML =
      '<div class="box stack">' +
      '<div class="between wrap"><div><h2>Xuất nhập tồn</h2><p class="sub">' +
      num(filtered.length) +
      ' sản phẩm · Trang ' +
      (page + 1) +
      '/' +
      totalPages +
      '</p></div>' +
      (r.xuat_nhap_ton.length > PAGE_SIZE
        ? '<input id="inv-q" type="search" placeholder="Lọc theo mã hoặc tên sản phẩm…" value="' +
          esc(keyword) +
          '">'
        : '') +
      '</div>' +
      table(
        ['Sản phẩm', 'Đầu kỳ', 'Nhập', 'Bán', 'Hoàn', 'Điều chỉnh', 'Cuối kỳ'],
        displayRows.map((x) => [
          x.ma_sp ? '<b>' + esc(x.ten_sp) + '</b><small>' + esc(x.ma_sp) + '</small>' : '<b>' + esc(x.ten_sp) + '</b>',
          num(x.ton_dau),
          num(x.nhap),
          num(x.xuat_ban),
          num(x.hoan_huy),
          num(x.dieu_chinh),
          '<b>' + num(x.ton_cuoi) + '</b>',
        ]),
      ) +
      (totalPages > 1
        ? '<div class="row pager">' +
          (page > 0 ? btn('inv-prev', 'Trước', 'ChevronLeft') : '') +
          ' Trang ' +
          (page + 1) +
          ' / ' +
          totalPages +
          (page + 1 < totalPages ? btn('inv-next', 'Tiếp', 'ChevronRight') : '') +
          '</div>'
        : '') +
      '</div>';

    const invQ = $('#inv-q', container);
    if (invQ) {
      invQ.oninput = () => {
        keyword = invQ.value;
        page = 0;
        draw();
        const fresh = $('#inv-q', container);
        if (fresh) {
          fresh.focus();
          fresh.setSelectionRange(keyword.length, keyword.length);
        }
      };
    }
    container.querySelectorAll('[data-act="inv-prev"],[data-act="inv-next"]').forEach((b) => {
      b.onclick = () => {
        page += b.dataset.act === 'inv-next' ? 1 : -1;
        draw();
      };
    });
  }
  draw();
}

export function reports(view) {
  view.innerHTML =
    title('Báo cáo', btn('export', 'Xuất Excel', 'FileDown', 'primary')) +
    '<div class="box row wrap"><select id="type" aria-label="Báo cáo"><option value="business">Kinh doanh</option><option value="inventory">Xuất nhập tồn</option></select><label>Từ <input id="from" type="date"></label><label>Đến <input id="to" type="date"></label><select id="by" aria-label="Nhóm theo"><option value="day">Theo ngày</option><option value="month">Theo tháng</option><option value="year">Theo năm</option></select></div><br><div id="results" class="stack"></div>';
  const out = $('#results', view),
    kind = $('#type', view),
    by = $('#by', view);
  const filters = () => query({ tu_ngay: $('#from', view).value, den_ngay: $('#to', view).value });
  let revision = 0;
  async function load() {
    const id = ++revision,
      params = filters();
    by.hidden = kind.value === 'inventory';
    out.innerHTML = 'Đang tải…';
    try {
      if (by.hidden) {
        const inv = await api('reports/inventory' + params);
        if (id === revision) renderInventoryPaged(out, inv);
      } else {
        const html = business(
          ...(await Promise.all(
            ['revenue', 'top-products', 'employees', 'categories'].map((k) =>
              api('reports/' + k + params + (k === 'revenue' ? '&nhom_theo=' + by.value : '')),
            ),
          )),
        );
        if (id === revision) out.innerHTML = html;
      }
    } catch (e) {
      if (id === revision) out.innerHTML = empty(e.message);
    }
  }
  view.onchange = (e) => {
    if (e.target.id === 'inv-q') return;
    load();
  };
  bind(view, (a) => {
    if (a === 'export')
      return api('reports/export/' + kind.value + filters(), 'GET', null, 'bao-cao-' + kind.value);
  });
  load();
}
