'use strict';
/* MPLIS giả cho test e2e (tests/e2e). JS thuần, không jQuery, không gọi ra ngoài.
   Chỉ tái tạo những hành vi mà src/tiep_nhan/mplis/pages/*.py chờ: lớp phủ "Đang xử lý...", select2 (dòng "Đang tìm kiếm…"),
   hộp jconfirm, thông báo toast, bảng DataTables (lớp selected), menu .dropdown-menu, wizard Bước 1–4, hộp chồng lên nhau. */

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const sleep = ms => new Promise(r => setTimeout(r, ms));
const chuan = s => (s || '').normalize('NFC').toLowerCase().replace(/\s+/g, ' ').trim();
const idHs = () => new URLSearchParams(location.search).get('id');
const viTri = tr => [...tr.parentElement.children].indexOf(tr);
const GHI = '/dc/__gia__/ghi';
const LAM = {};   // data-lam="ten" -> LAM.ten(phần tử, sự kiện)
const KHOI = {};  // mã tác vụ -> dựng nội dung hộp tác vụ
let Z = 1000;

function tao(html) {
  const t = document.createElement('template');
  t.innerHTML = html.trim();
  return t.content.firstElementChild;
}
function themDong(tbody, o, lop = '') {  // null = ô tích của DataTables
  const tr = document.createElement('tr');
  if (lop) tr.className = lop;
  for (const x of o) {
    const td = document.createElement('td');
    if (x === null) td.className = 'select-checkbox'; else td.textContent = x;
    tr.append(td);
  }
  tbody.append(tr);
}
function veBang(tbody, ds, soCot) {
  tbody.innerHTML = '';
  if (!ds.length) tbody.innerHTML = `<tr><td colspan="${soCot}" class="dataTables_empty">Không có dữ liệu</td></tr>`;
  ds.forEach(o => themDong(tbody, o));
}

// ----- lớp phủ "Đang xử lý..." (~250 ms mỗi lệnh) -----
let soPhu = 1;  // trang mới tải đã có lớp phủ "Đang xử lý dữ liệu..." trong HTML
function phu() { soPhu++; const o = $('#gia-phu'); o.firstElementChild.textContent = 'Đang xử lý...'; o.style.display = 'block'; }
function hetPhu() { soPhu = Math.max(0, soPhu - 1); if (!soPhu) $('#gia-phu').style.display = 'none'; }
async function xuLy(fn = () => {}) {
  phu();
  try { await sleep(100); const kq = await fn(); await sleep(150); return kq; } finally { hetPhu(); }
}
async function goi(url, than = {}) {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest' },
                               body: JSON.stringify({ id: idHs(), ...than }) });
  return r.json();
}
// Lệnh ghi: lớp phủ → lệnh → (thành công) cập nhật giao diện + toast; (MPLIS từ chối) hộp jconfirm ghi nguyên văn lời MPLIS
function ghi(url, than, tb, xong) {
  return xuLy(async () => {
    const kq = await goi(url, than);
    if (!kq.success) { hop('Thông báo', kq.message || kq.Error || 'Có lỗi xảy ra'); return null; }
    if (xong) xong(kq);
    if (tb) toast(tb);
    if (kq.hop_trong) hop('THÔNG BÁO', '');  // MPLIS thật hiện hộp trống khi thao tác lúc trang chưa tải xong
    return kq;
  });
}

// ----- hộp jconfirm, toast, hộp (modal) -----
function hop(tieuDe, noiDung, nut = [['Đồng ý']]) {
  const d = tao('<div class="jconfirm"><div class="jconfirm-bg"></div><div class="jconfirm-box"><div class="jconfirm-title-c"><span class="jconfirm-title"></span></div>'
              + '<div class="jconfirm-content-pane"><div class="jconfirm-content"></div></div><div class="jconfirm-buttons"></div></div></div>');
  $('.jconfirm-title', d).textContent = tieuDe;
  $('.jconfirm-content', d).textContent = noiDung;
  for (const [chu, fn] of nut) {
    const b = tao('<button type="button" class="btn"></button>');
    b.textContent = chu;
    b.addEventListener('click', () => { d.remove(); if (fn) fn(); });
    $('.jconfirm-buttons', d).append(b);
  }
  d.style.zIndex = 150000;
  document.body.append(d);
}
function toast(chu, lop = 'toast-success') {
  const t = tao(`<div class="toast ${lop}"><div class="toast-message"></div></div>`);
  t.firstElementChild.textContent = chu;
  $('#toast-container').append(t);
  setTimeout(() => t.remove(), 1200);
}
function moHop(m) { m.style.display = 'block'; m.style.zIndex = ++Z; return m; }
function dongHop(m) { m.style.display = 'none'; }
function mau(id, goc = document.body) {  // dựng hộp từ <template>; {g} thành đuôi GUID như id của MPLIS
  const g = Math.random().toString(16).slice(2, 10);
  const m = tao($('#' + id).innerHTML.replaceAll('{g}', g));
  goc.append(m);
  s2(m);
  return m;
}
function doc(goc) {  // giá trị các ô có name; select lấy chữ mục đang chọn, ô số bỏ phần định dạng ("25,000,000 đ" -> "25000000")
  const o = {};
  for (const e of $$('[name]', goc)) {
    if (e.type === 'checkbox') o[e.name] = e.checked;
    else if (e.type === 'radio') { if (e.checked) o[e.name] = e.value; }
    else if (e.tagName === 'SELECT') o[e.name] = e.value ? e.selectedOptions[0].text.trim() : '';
    else o[e.name] = /\bso-(m2|tien)\b/.test(e.className) ? e.value.replace(/[^\d.]/g, '') : e.value;
  }
  return o;
}
function thieu(goc) { return $$('[data-bat-buoc]', goc).filter(e => !e.value).map(e => e.dataset.batBuoc); }

// ----- select2 -----
function s2(goc) {
  for (const sel of $$('select.s2', goc)) {
    if (sel.nextElementSibling && sel.nextElementSibling.classList.contains('select2')) continue;
    sel.classList.add('select2-hidden-accessible');
    const c = tao('<span class="select2 select2-container"><span class="selection"><span class="select2-selection select2-selection--single" role="combobox" tabindex="0">'
                + '<span class="select2-selection__rendered"></span></span></span></span>');
    sel.after(c);
    veChon(sel);
    $('.select2-selection', c).addEventListener('click', () => moS2(sel));
  }
}
function veChon(sel) {  // mục có data-ngan chỉ hiện phần đầu (như "Toà nhà CT3C" của MPLIS)
  const r = $('.select2-selection__rendered', sel.nextElementSibling);
  const op = sel.selectedOptions[0];
  if (op && op.value) r.textContent = op.dataset.ngan || op.text;
  else r.innerHTML = `<span class="select2-selection__placeholder">${sel.dataset.placeholder || 'Chọn'}</span>`;
}
function datSelect(sel, chu) {
  const op = [...sel.options].find(o => o.value && o.text.trim() === chu);
  sel.value = op ? op.value : '';
  veChon(sel);
}
function luaChon(sel) {
  let ds = [...sel.options].filter(o => o.value);
  if (sel.dataset.theo) {  // danh sách phụ thuộc ô khác (Đoạn đường theo Đường, Loại nhà theo Cấp nhà)
    const cha = $(`select[name=${sel.dataset.theo}]`, sel.closest('.modal, form'));
    ds = ds.filter(o => o.dataset.cha === cha.value);
  }
  return ds;
}
function dongS2() { $$('.select2-container--open').forEach(x => x.remove()); }
function moS2(sel) {
  dongS2();
  const r = sel.nextElementSibling.getBoundingClientRect();
  const d = tao('<span class="select2-container select2-container--open"><span class="select2-dropdown"><span class="select2-search">'
              + '<input class="select2-search__field" type="search" autocomplete="off"></span><ul class="select2-results__options"></ul></span></span>');
  d.style.cssText = `position:fixed;left:${r.left}px;top:${Math.max(0, Math.min(r.bottom, innerHeight - 300))}px;width:${Math.max(r.width, 420)}px;z-index:100000`;
  document.body.append(d);
  const ul = $('ul', d), o = $('input', d);
  const ve = tu => {
    ul.innerHTML = '';
    const ds = luaChon(sel).filter(x => chuan(x.text).includes(chuan(tu)));
    if (!ds.length) { ul.innerHTML = '<li class="select2-results__option select2-results__message">Không tìm thấy kết quả</li>'; return; }
    for (const x of ds) {
      const li = tao('<li class="select2-results__option" role="option"></li>');
      li.id = `select2-${sel.name}-result-gia-${x.value}`;  // như MPLIS thật: id kết quả kết thúc bằng '-<value>'
      li.textContent = x.text;
      li.addEventListener('click', () => { sel.value = x.value; dongS2(); veChon(sel); sel.dispatchEvent(new Event('change', { bubbles: true })); });
      ul.append(li);
    }
  };
  ve('');
  let lan = 0;
  o.addEventListener('input', () => {  // như select2 ajax: hiện "Đang tìm kiếm…" rồi mới có kết quả
    const n = ++lan;
    ul.innerHTML = '<li class="select2-results__option loading-results">Đang tìm kiếm…</li>';
    setTimeout(() => { if (n === lan) ve(o.value); }, 250);
  });
  o.focus();
}

// ----- sự kiện chung -----
document.addEventListener('click', e => {
  const t = e.target;
  const dv = t.closest('.vbdlis-dvhc-mode .dropdown-toggle, .dvhc-mode');
  if (dv) {
    e.preventDefault();
    if (dv.classList.contains('dvhc-mode')) {  // menu đang ở <body>: trả về chỗ cũ trong hộp
      const ul = dv.closest('.dropdown-menu');
      ul.classList.remove('open');
      ul._goc.append(ul);
      PC.dvhc = Number(dv.dataset.value);
      datDvhc(ul._goc.closest('.modal'), PC.dvhc);
    } else {  // như MPLIS: menu mở ra được chuyển sang <body>, nằm ngoài hộp
      const goc = dv.closest('.vbdlis-dvhc-mode'), ul = $('.dropdown-menu', goc);
      if (ul) { ul._goc = goc; document.body.append(ul); ul.classList.add('open'); }
    }
    return;
  }
  const cb = t.closest('td.select-checkbox');
  if (cb) { cb.parentElement.classList.toggle('selected'); return; }
  const tr = t.closest('table.dt-mot tbody tr, table.dt-user tbody tr');
  if (tr && tr.cells.length > 1) {  // chọn một dòng; bấm lại dòng đang chọn là bỏ chọn
    const lop = tr.closest('table').classList.contains('dt-user') ? 'selectUser' : 'selected';
    const co = !tr.classList.contains(lop);
    $$('tr', tr.parentElement).forEach(x => x.classList.toggle(lop, x === tr && co));
    if (tr.closest('table[id^=tblDonDangKy]')) veDon(tr);
  }
  const tab = t.closest('.nav-tabs a');
  if (tab) {
    e.preventDefault();
    const ul = tab.closest('.nav-tabs');
    $$('a', ul).forEach(a => { a.parentElement.classList.toggle('active', a === tab); document.getElementById(a.getAttribute('href').slice(1)).hidden = a !== tab; });
    return;
  }
  const nutMenu = t.closest('[data-menu]');
  if (nutMenu) {
    const ul = $('.dropdown-menu', nutMenu.parentElement), mo = !ul.classList.contains('open');
    $$('.dropdown-menu.open').forEach(x => x.classList.remove('open'));
    ul.classList.toggle('open', mo);
    return;
  }
  const muc = t.closest('.dropdown-menu a');
  if (muc) {
    e.preventDefault();
    const ul = muc.closest('.dropdown-menu');
    ul.classList.remove('open');
    LAM[ul.dataset.lam](muc.textContent.trim());
    return;
  }
  const jt = t.closest('.jstree-checkbox');
  if (jt) { tickCay(jt.closest('a.jstree-anchor')); return; }
  const b = t.closest('[data-lam]');
  if (b && b.tagName !== 'UL') {
    if (b.tagName !== 'INPUT') e.preventDefault();
    LAM[b.dataset.lam](b, e);
  }
});
document.addEventListener('change', e => {
  const o = e.target;
  if (o.id === 'rdVPCap' && o.checked) $('[name=soVaoSo]', o.closest('.modal')).value = 'VP';
  if (o.tagName !== 'SELECT') return;
  const goc = o.closest('.modal, form');
  if (goc && o.name) $$(`select[data-theo=${o.name}]`, goc).forEach(con => { con.value = ''; veChon(con); });  // MPLIS đặt lại ô con
  if (o.dataset.tai) xuLy();
});
document.addEventListener('input', e => { if (e.target.name === 'soPhatHanh') e.target.value = e.target.value.toUpperCase(); });
document.addEventListener('focusout', e => {  // ô số tự định dạng khi rời ô như autoNumeric của MPLIS
  const o = e.target;
  if (!o.matches || !o.matches('input.so-m2, input.so-tien')) return;
  const v = o.value.replace(/[^\d.]/g, '');
  if (v) o.value = o.classList.contains('so-tien') ? `${Number(v).toLocaleString('en-US')} đ` : `${v} m²`;
});
LAM.khongMoPhong = x => hop('Thông báo', `MPLIS giả chưa mô phỏng thao tác này (${typeof x === 'string' ? x : x.textContent.trim()})`);

// ===== /dc/TiepNhanHoSo =====
let dsThua = [], thuaChon = null;
LAM.moTimThua = () => { moHop($('#modalSearchThuaDat')); xuLy(); };
LAM.traThua = () => xuLy(async () => {
  const m = $('#modalSearchThuaDat');
  const kq = await goi('/dc/TaiSanAjax/AdvancedSearchThuaDat', { soThuTuThua: $('[name=soThuTuThua]', m).value, soHieuToBanDo: $('[name=soHieuToBanDo]', m).value });
  dsThua = kq.data || [];
  veBang($('#tblTraCuuThuaDat tbody'), dsThua.map(t => ['', String(t.soThuTuThua), String(t.soHieuToBanDo), `${t.dienTich} m²`, t.diaChi]), 5);
});
LAM.chonThua = () => {
  const tr = $('#tblTraCuuThuaDat tbody tr.selected');
  if (!tr) return hop('Thông báo', 'Vui lòng chọn thửa đất');
  const t = dsThua[viTri(tr)];
  xuLy(async () => {
    thuaChon = t;
    dongHop($('#modalSearchThuaDat'));
    veBang($('#tblThuaDaChon tbody'), [[String(t.soThuTuThua), String(t.soHieuToBanDo), t.diaChi]], 3);
    $('#hoTenNguoiNopHoSo').value = t.chuSuDung[0];  // MPLIS tự điền người nộp là chủ GCN cũ
  }).then(() => hop('Cập nhật địa chỉ tài sản', 'Địa chỉ thửa đất khác địa chỉ tài sản đang có. Bạn có muốn cập nhật lại địa chỉ tài sản theo thửa đất không?',
                    [['Đồng ý', () => { $('[name=diaChiTaiSan]').value = t.diaChi; }], ['Không']]));
};
LAM.luuHoSo = b => {
  if (b.textContent.trim() !== 'Lưu hồ sơ') return LAM.khongMoPhong(b);
  hop('Xác nhận thêm mới hồ sơ', 'Bạn có chắc chắn muốn thêm mới hồ sơ này không?', [['Đồng ý', luuHoSo], ['Không']]);
};
function luuHoSo() {
  ghi('/dc/DangKyAjax/TiepNhanHoSo', { ...doc($('#frmTiepNhan')), thua: thuaChon }, null, kq => {
    history.replaceState(null, '', '/dc/TiepNhanHoSo/CapNhatHoSo?id=' + kq.value.Id);
    $('#btnSaveDKHoSo').textContent = 'Cập nhật hồ sơ';
    if ((kq.listGiayChungNhan || []).length) moChonGcn(kq.listGiayChungNhan);
  });
}
function moChonGcn(ds) {
  const m = $('#mdlDanhSachGiayChungNhan'), tb = $('tbody', m);
  tb.innerHTML = '';
  ds.forEach((g, i) => themDong(tb, [null, g.soPhatHanh, g.soVaoSo, g.chu], i === 0 ? 'selected' : ''));
  moHop(m);
}
LAM.chonGcn = () => {
  const m = $('#mdlDanhSachGiayChungNhan');
  const chon = $$('tbody tr.selected', m).map(tr => tr.cells[1].textContent);
  if (!chon.length) return hop('Thông báo', 'Vui lòng chọn giấy chứng nhận');
  ghi('/dc/DangKyAjax/AddGiayChungNhanVaoThanhPhanHoSo', { soPhatHanh: chon }, null, () => dongHop(m))
    .then(kq => { if (kq) hop('Thông báo', 'Cập nhật thành phần hồ sơ thành công!'); });
};

// ===== /dc/TiepNhanHoSo/CapNhatHoSo?id=… : Quy trình xử lý, Chuyển phân công =====
const TAC_VU = {
  lien_ke: [['ChuyenQuyenTronGiay', 'Chuyển quyền trọn giấy'], ['LapPhieuChuyenThueDienTu', 'Lập phiếu chuyển thuế điện tử']],
  chung_cu: [['NhapDangKy', 'Nhập đăng ký'], ['LapPhieuChuyenThueDienTu', 'Lập phiếu chuyển thuế điện tử'], ['TrinhKyPhieuChuyen', 'Trình ký phiếu chuyển']],
  dat_nong_nghiep: [['CapNhatThanhPhanHoSo', 'Cập nhật thành phần hồ sơ'], ['ChuyenQuyenTronGiay', 'Chuyển quyền trọn giấy'],
                    ['ChuyenQuyenTronGiayCoTheChap', 'Chuyển quyền trọn giấy có thế chấp'], ['ChuyenQuyenMotPhanGiay', 'Chuyển quyền một phần giấy'], ['LapPhieuChuyenThueDienTu', 'Lập phiếu chuyển thuế điện tử']],
};
LAM.xuLyHoSo = () => {
  const tb = $('#modalQuyTrinhXuLy tbody');
  tb.innerHTML = '';
  (HS.daChuyen ? TAC_VU[HS.luong] : [['XuLyHoSo', 'Xử lý hồ sơ']]).forEach(([ma, ten], i) => {
    const tr = tao(`<table><tr><td>${i + 1}</td><td></td><td></td><td><a href="javascript:;" class="btnXuLyTacVu" data-lam="moTacVu" data-actioncode="${ma}">Xử lý tác vụ</a></td></tr></table>`).rows[0];
    tr.cells[1].textContent = ten;
    if (!HS.daChuyen) tr.cells[2].append(tao('<input type="checkbox" data-lam="daXuLy">'));
    tb.append(tr);
  });
  moHop($('#modalQuyTrinhXuLy'));
  xuLy();
};
LAM.daXuLy = o => ghi('/dc/DangKyAjax/UpdateTacVuDaXuLy', { actionCode: 'XuLyHoSo', daXuLy: o.checked });
function veCanBo(ds) {
  $('#txtLocCanBo').value = '';
  veBang($('[id^=modalSelectUser] tbody'), ds.map((u, i) => [String(i + 1), u.UserName, u.FullName, 'Văn phòng đăng ký đất đai']), 4);
}
const taiCanBo = forceReload => xuLy(async () => {
  const kq = await goi('/dc/DangKyAjax/GetUserInOuHasPermissionOnActivity', { state: 'ThuLyHoSo', forceReload });
  veCanBo(kq.value || []);
});
LAM.chuyenPhanCong = () => taiCanBo(false).then(() => moHop($('[id^=modalSelectUser]')));
LAM.taiLai = () => taiCanBo(true);
function locCanBo() {
  const tu = chuan($('#txtLocCanBo').value);
  for (const tr of $$('[id^=modalSelectUser] tbody tr')) tr.hidden = !(tr.cells.length > 2 && [1, 2].some(i => chuan(tr.cells[i].textContent).includes(tu)));
}
LAM.thucThi = () => {
  const tr = $('[id^=modalSelectUser] tbody tr.selectUser');
  if (!tr) return hop('Thông báo', 'Vui lòng chọn người xử lý');
  ghi('/dc/WorkflowAjax/executeCommand', { userName: tr.cells[1].textContent, buoc: $('#cbbActivity').selectedOptions[0].text }, null, () => {
    dongHop($('[id^=modalSelectUser]'));
    dongHop($('#modalQuyTrinhXuLy'));
    HS.daChuyen = true;
  });
};
LAM.moTacVu = a => {
  const ma = a.dataset.actioncode;
  if (!$('#tv-' + ma)) return LAM.khongMoPhong(a);
  dongHop($('#modalQuyTrinhXuLy'));
  const w = $('#mdlRemoteForm'), than = $('.modal-body', w);
  xuLy(async () => {
    than.innerHTML = '';
    const f = mau('tv-' + ma, than);
    if (KHOI[ma]) KHOI[ma](f);
    moHop(w);
  });
};

// ===== Nhập đăng ký (Chung cư) =====
let DK = null;
KHOI.NhapDangKy = f => { DK = { f, chu: [], taiSan: [], gcn: [] }; veDk(); };
function veDk() {
  veBang($('table[id^=tblChuSuDung] tbody', DK.f), DK.chu.map((t, i) => [String(i + 1), t, 'Vợ chồng']), 3);
  veBang($('table[id^=tblTaiSan] tbody', DK.f), DK.taiSan.map((t, i) => [String(i + 1), t]), 2);
  veBang($('table[id^=tblGcnDangKy] tbody', DK.f), DK.gcn.map((t, i) => [String(i + 1), t]), 2);
}
LAM.themChu = ten => {
  if (ten !== 'Vợ chồng') return LAM.khongMoPhong(ten);
  const m = mau('tpl-vo-chong');
  m._nguoi = [null, null];
  moHop(m);
  xuLy();
};
LAM.themNguoi = b => {
  const f = mau('tpl-ca-nhan');
  f._vc = b.closest('.modal');
  f._vai = Number(b.dataset.vai);
  // MPLIS thật (01/12/2026): hộp người thứ hai, khi người kia đã lưu, tự dựng lại nội dung ngay sau khi mở, không lớp phủ,
  // không gọi lệnh: ô vừa gõ bị thay bằng ô trống. Giả lập: dựng lại một lần, ngay sau lần gõ đầu tiên.
  if (f._vc._nguoi.some(Boolean)) {
    f.addEventListener(window.GIA_XOA_KHI || 'input', () => setTimeout(() => {  // 'change': xoá đúng lúc tool vừa đặt Năm sinh
      $$('input:not([type=checkbox])', f).forEach(i => { i.value = ''; });
      $$('input[type=checkbox]', f).forEach(i => { i.checked = i.defaultChecked; });
    }, window.GIA_XOA_KHI ? 0 : 30), { once: true });
  }
  moHop(f);
  xuLy();
};
LAM.luuCaNhan = b => {
  const f = b.closest('.modal'), n = doc(f);
  if (!n.hoTen) return;  // MPLIS thật: thiếu họ tên thì không gửi lệnh nào, không hộp thông báo
  const xong = () => { f._vc._nguoi[f._vai] = n; $('.ten-' + f._vai, f._vc).textContent = n.hoTen; f.remove(); };
  xuLy(async () => {
    const kq = await goi('/dc/ChuSoHuuAjax/CheckCaNhanIsExist', { soGiayTo: n.soGiayTo, hanh_dong: 'kiem_ca_nhan' });
    if (kq.Value && kq.Value.IsExist) {
      hop('Thông báo', 'Giấy tờ tùy thân đã tồn tại trong hệ thống. Bạn có muốn tiếp tục?', [['Đồng ý', xong], ['Không']]);
    } else xong();
  });
};
LAM.luuVoChong = b => {
  const m = b.closest('.modal');
  if (m._nguoi.some(x => !x)) return hop('Thông báo', 'Vui lòng nhập đủ thông tin chồng và vợ');
  const [chong, vo] = m._nguoi;
  ghi(GHI, { hanh_dong: 'vo_chong', chong, vo }, null, () => { m.remove(); DK.chu.push(chong.hoTen, vo.hoTen); veDk(); });
};
LAM.themTaiSan = ten => {
  if (ten !== 'Căn hộ') return LAM.khongMoPhong(ten);
  moHop(mau('tpl-can-ho'));
  xuLy();
};
LAM.luuCanHo = b => {
  const m = b.closest('.modal'), n = doc(m);
  if (!n.nhaChungCuId || !n.soHieuCanHo) return hop('Thông báo', 'Vui lòng nhập Thuộc chung cư và Số hiệu căn hộ');
  ghi(GHI, { hanh_dong: 'can_ho', ...n }, null, () => { m.remove(); DK.taiSan.push('Căn hộ ' + n.soHieuCanHo); veDk(); });
};
LAM.luuDangKy = () => ghi('/dc/DangKyAjax/ValidateThongTinDangKyJson', { hanh_dong: 'luu_dang_ky', chu: DK.chu, taiSan: DK.taiSan },
                          'Cập nhật đơn đăng ký thành công!');
LAM.hoanTatDangKy = () => ghi(GHI, { hanh_dong: 'hoan_tat_dk' }, 'Lưu đơn đăng ký thành công!');
LAM.themGcn = () => {
  const m = mau('tpl-gcn');
  const nhanh = con => `<li><a class="jstree-anchor" href="javascript:;"><i class="jstree-icon jstree-checkbox"></i><span></span></a><ul>${
    con.map(() => '<li><a class="jstree-anchor" href="javascript:;"><i class="jstree-icon jstree-checkbox"></i><span></span></a></li>').join('')}</ul></li>`;
  const cay = $('.cay', m);
  cay.innerHTML = `<ul class="jstree">${nhanh(DK.chu)}${nhanh(DK.taiSan)}</ul>`;
  const ten = ['Chủ sử dụng', ...DK.chu, 'Tài sản', ...DK.taiSan];
  $$('a.jstree-anchor span', cay).forEach((s, i) => { s.textContent = ten[i]; });
  moHop(m);
  xuLy();
};
function tickCay(a) {  // tích cha thì tích cả con; đủ con thì cha tự tích
  const co = !a.classList.contains('jstree-checked');
  $$('a.jstree-anchor', a.parentElement).forEach(x => x.classList.toggle('jstree-checked', co));
  for (let li = a.parentElement.parentElement.closest('li'); li; li = li.parentElement.closest('li')) {
    const con = $$(':scope > ul > li > a.jstree-anchor', li);
    $(':scope > a.jstree-anchor', li).classList.toggle('jstree-checked', con.every(x => x.classList.contains('jstree-checked')));
  }
}
LAM.luuGcn = b => {
  const m = b.closest('.modal'), n = doc(m);
  if (!n.soPhatHanh) return hop('Thông báo', 'Vui lòng nhập Số phát hành');
  const tick = $$('a.jstree-anchor.jstree-checked', m).map(a => a.textContent.trim());
  ghi(GHI, { hanh_dong: 'gcn', ...n, tick }, null, () => { m.remove(); DK.gcn.push(n.soPhatHanh); veDk(); });
};

// ===== Cập nhật thành phần hồ sơ, Chuyển quyền trọn giấy (Đất nông nghiệp) =====
LAM.luuThanhPhan = () => ghi(GHI, { hanh_dong: 'thanh_phan' }, 'Cập nhật thành phần hồ sơ thành công!');
let CQ = null;
KHOI.ChuyenQuyenTronGiay = f => { CQ = { f, buoc: 1, toChuc: null, ketQua: [] }; veBuoc(); };
function veBuoc() {
  $$('.wizard-steps li', CQ.f).forEach((li, i) => li.classList.toggle('active', i + 1 === CQ.buoc));
  $$('.buoc', CQ.f).forEach(d => { d.hidden = true; });
  const b = CQ.buoc;  // MPLIS thật: nút bước đổi ngay, nội dung bước hiện sau một nhịp
  setTimeout(() => $$('.buoc', CQ.f).forEach(d => { d.hidden = Number(d.dataset.buoc) !== b; }), 300);
  if (CQ.motPhan && b === 3) veDonMotPhan();
  $('[data-lam=buocSau]', CQ.f).hidden = CQ.buoc === 4;
}
KHOI.ChuyenQuyenMotPhanGiay = f => {
  // MPLIS thật (ChuyenQuyenMotPhanGiay.min.js, onSelectTaisan): cây GCN không ô tích; bấm một lần chỉ bôi xanh, bấm đúp mới
  // đưa thửa vào "Danh sách tài sản chuyển quyền" (đã có thì chỉ cảnh báo). HS.tsSan: thửa có sẵn trong danh sách lúc mở
  CQ = { f, buoc: 1, toChuc: null, ketQua: [], motPhan: true, ts: [...(HS.tsSan || [])] };
  const ul = tao('<ul></ul>');
  for (const t of HS.thuaGcn) {
    const li = tao(`<li class="jstree-node" aria-selected="false"><a class="jstree-anchor" data-lam="chonThuaCay" data-k="${t.to}|${t.so}">`
                 + `Thửa đất ${t.so}0_0 ${t.so}(${t.to}) - Diện tích: ${t.dt} m²</a><ul><li class="jstree-node"><a class="jstree-anchor">LUC - Số thứ tự 1</a></li></ul></li>`);
    ul.append(li);
  }
  $('.cay-gcn', f).append(ul);
  veTs();
  veBuoc();
};
function thuaDaChon() { return CQ.ts; }
function cayThua(ds) {  // [[tờ, thửa, dt]] → cây như MPLIS
  return '<ul>' + ds.map(([to, so, dt]) => `<li class="jstree-node"><a class="jstree-anchor">Thửa đất ${so}0_0 ${so} (${to}) - Diện tích: ${dt} m²</a></li>`).join('') + '</ul>';
}
function veTs() {
  const k = thuaDaChon();
  $('.cay-ts', CQ.f).innerHTML = cayThua(HS.thuaGcn.filter(t => k.includes(`${t.to}|${t.so}`)).map(t => [t.to, t.so, t.dt]));
}
LAM.chonThuaCay = a => {  // bấm một lần: chỉ bôi xanh
  $$('.cay-gcn a.jstree-clicked', CQ.f).forEach(x => { x.classList.remove('jstree-clicked'); x.parentElement.setAttribute('aria-selected', 'false'); });
  a.classList.add('jstree-clicked');
  a.parentElement.setAttribute('aria-selected', 'true');
};
document.addEventListener('dblclick', e => {
  const a = e.target.closest('[data-lam=chonThuaCay]');
  if (!a) return;
  if (CQ.ts.includes(a.dataset.k)) return;  // MPLIS: "Thửa đất này đã được chọn"
  CQ.ts.push(a.dataset.k);
  xuLy(veTs);
});
function veDonMotPhan() {  // Bước 3: đơn 1 chủ cũ + thửa còn lại, đơn 2 tổ chức + thửa chuyển (video)
  const k = thuaDaChon();
  CQ.don = [
    { chu: HS.nguoiBan.map(n => 'Cá nhân ' + n.hoTen), ts: HS.thuaGcn.filter(t => !k.includes(`${t.to}|${t.so}`)) },
    { chu: [`Tổ chức 887295_0 - Tên tổ chức: ${CQ.toChuc ? CQ.toChuc.ten : ''} - Mã định danh: -/-`], ts: HS.thuaGcn.filter(t => k.includes(`${t.to}|${t.so}`)) }];
  if (HS.donTre) CQ.don.reverse();
  veBang($('table[id^=tblDonDangKy] tbody', CQ.f), CQ.don.map((x, i) => [null, `00052${i}.CN.001`, String(520 + i), x.chu[0].startsWith('Cá') ? HS.nguoiBan[0].hoTen : '']), 4);
  $('.don-chu', CQ.f).innerHTML = '';
  $('.don-ts', CQ.f).innerHTML = '';
}
function veDon(tr) {  // donTre: khung còn hiện đơn bấm trước, 1,5 giây sau mới vẽ đơn vừa bấm, không có lớp chờ (rà soát cuối)
  if (HS.donTre && !tr._ve) { const cu = CQ.donCu; CQ.donCu = tr; if (cu) { cu._ve = 1; veDon(cu); cu._ve = 0; } else veDon({ _ve: 1, rong: 1 }); setTimeout(() => { tr._ve = 1; veDon(tr); tr._ve = 0; }, 1500); return; }
  const x = !tr.rong && (tr._ve || tr.classList.contains('selected')) ? CQ.don[viTri(tr)] : { chu: [], ts: [] };
  $('.don-chu', CQ.f).innerHTML = '<ul>' + x.chu.map(c => `<li class="jstree-node"><a class="jstree-anchor">${c}</a></li>`).join('') + '</ul>';
  $('.don-ts', CQ.f).innerHTML = cayThua(x.ts.map(t => [t.to, t.so, t.dt]));
}
LAM.luuDonMotPhan = () => {
  const tr = $('table[id^=tblDonDangKy] tbody tr.selected', CQ.f);
  if (!tr) return hop('Thông báo', 'Vui lòng chọn đơn đăng ký');
  const i = viTri(tr), luu = () => ghi(GHI, { hanh_dong: 'luu_don', don: i }, 'Cập nhật đơn đăng ký thành công!');
  if (!CQ.don[i].chu[0].startsWith('Tổ chức')) return luu();
  hop('CẢNH BÁO TÀI SẢN ĐÃ ĐƯỢC ĐĂNG KÝ TRONG ĐƠN KHÁC',
      `Thửa đất số ${CQ.don[i].ts.map(t => `${t.so}(${t.to})`).join(', ')} đang đăng ký đã tồn tại trong đơn đăng ký khác. Bạn có muốn tiếp tục lưu thông tin đăng ký hay không?`,
      [['Tiếp tục', luu], ['Không']]);
};
LAM.timChu = ten => {
  if (ten !== 'Tổ chức') return LAM.khongMoPhong(ten);
  $('#txtTraCuuToChuc').value = '';
  veBang($('#tblTraCuuToChuc tbody'), [], 6);
  moHop($('#mdlTraCuuToChuc'));
  xuLy();
};
LAM.traToChuc = () => xuLy(async () => {
  const kq = await goi('/dc/__gia__/tra_cuu_to_chuc', { tuKhoa: $('#txtTraCuuToChuc').value });
  CQ.ketQua = kq.data || [];
  veBang($('#tblTraCuuToChuc tbody'), CQ.ketQua.map((t, i) => [String(i + 1), t.ten, t.maSoThue, t.soGiayTo, t.maDinhDanh, t.diaChi]), 6);
});
LAM.chonToChuc = () => {
  const tr = $('#tblTraCuuToChuc tbody tr.selected');
  if (!tr) return hop('Thông báo', 'Vui lòng chọn tổ chức');
  CQ.toChuc = CQ.ketQua[viTri(tr)];
  dongHop($('#mdlTraCuuToChuc'));
  veBang($('table[id^=tblChuMoi] tbody', CQ.f), [[CQ.toChuc.ten, CQ.toChuc.soGiayTo, CQ.toChuc.diaChi]], 3);
  xuLy();
};
LAM.buocSau = () => {
  const n = CQ.buoc;
  const than = n === 1 ? { toChucId: CQ.toChuc && CQ.toChuc.id, kieuChuyenQuyen: doc($('.buoc[data-buoc="1"]', CQ.f)).loaiChuyenQuyen,
                            ...(CQ.motPhan ? { thua: thuaDaChon().map(k => k.split('|').map(Number)) } : {}) }
             : n === 2 ? doc($('.buoc[data-buoc="2"]', CQ.f)) : {};
  xuLy(async () => {
    const kq = await goi('/dc/DangKyAjax/ChuyenQuyenTronGiayBuoc' + n, { hanh_dong: 'chuyen_quyen_buoc_' + n, ...than });
    if (!kq.success) return toast(kq.Error || kq.message, 'toast-error');  // MPLIS chỉ báo thoáng qua
    CQ.buoc = n + 1;
    veBuoc();
  });
};
LAM.hoanTatBd = () => xuLy(async () => {
  const kq = await goi('/dc/DangKyAjax/ChuyenQuyenTronGiayBuoc4', { hanh_dong: 'chuyen_quyen_buoc_4' });
  if (!kq.success) return hop('Thông báo', kq.message || kq.Error);
  await goi('/dc/DangKyAjax/UpdateTacVuDaXuLy', { actionCode: CQ.motPhan ? 'ChuyenQuyenMotPhanGiay' : 'ChuyenQuyenTronGiay', daXuLy: true });
});

// ===== Lập phiếu chuyển thuế → Xử lý phiếu chuyển (hai luồng) =====
KHOI.LapPhieuChuyenThueDienTu = f => {
  const tb = $('table[id^=tblGiayChungNhan] tbody', f);
  if (!HS.gcn.length) veBang(tb, [], 3);
  HS.gcn.forEach(g => themDong(tb, [null, g.soPhatHanh, g.chu], 'selected'));  // video: GCN đã tích sẵn
};
let PC = null;
LAM.lapPc = b => {
  const chon = $$('table[id^=tblGiayChungNhan] tbody tr.selected', b.closest('.tac-vu'));
  if (!chon.length) return hop('Thông báo', 'Vui lòng chọn giấy chứng nhận để lập phiếu chuyển');
  ghi(GHI, { hanh_dong: 'lap_pc', gcn: chon.map(tr => tr.cells[1].textContent) }, null, () => {
    const m = mau('tpl-pc');
    PC = { m, mua: HS.nguoiMua.map(x => ({ ...x })), ban: HS.nguoiBan.map(x => ({ ...x })) };
    $('[name=maHoSo]', m).value = HS.soBienNhan;  // tool ghi đè bằng Mã hồ sơ trong Excel
    $('[name=maVachGCN]', m).value = HS.maVach;
    $('[name=soVaoSoGCN]', m).value = HS.soGcn;
    $('#chkThuNhapCaNhan', m).checked = !!HS.tncn;
    PC.thua = HS.thuaPhieu.map(t => ({ ...t, vt: t.mdsd.map(x => [...x]) }));  // GCN nhiều thửa: mọi thửa; một phần giấy: thửa còn lại
    veNguoi();
    vePcThua();
    veBang($('#frmPhieuChuyenThueNha tbody', m), HS.nha ? [[HS.nha, '']] : [], 2);
    moHop(m);
  });
};
function vePcThua() {
  const m = PC.m, ds = PC.thua;
  veBang($('#frmPhieuChuyenThueThuaDat tbody', m), ds.map(t => [t.tenXa, t.soThuTuThua, t.soHieuToBanDo, `${t.dienTich} m²`]), 4);
  // như MPLIS thật: cột 3 là Mục đích sử dụng ở cả hai bảng, mỗi mục đích một dòng
  veBang($('#frmPhieuChuyenThueThuaMucDich tbody', m), ds.flatMap(t => t.mdsd.map(([md, dt]) => [t.soThuTuThua, t.soHieuToBanDo, md, dt, '', ''])), 6);
  veBang($('#frmPhieuChuyenThueViTri tbody', m), ds.flatMap(t => t.vt.map(([md, dt]) => [t.soThuTuThua, t.soHieuToBanDo, md, '', '', '', dt])), 7);
}
function veNguoi() {
  for (const [vai, frm] of [['mua', '#frmNguoiMua'], ['ban', '#frmNguoiBan']])
    veBang($(frm + ' tbody', PC.m), PC[vai].map(x => [x.hoTen, x.loaiGiayTo || '', x.soGiayTo || '', x.diaChi || '']), 4);
}
LAM.capNhatPc = b => {
  const pane = b.closest('.tab-pane'), t = thieu(pane);
  if (t.length) return hop('Thông báo', 'Vui lòng nhập ' + t.join(', '));
  ghi(GHI, { hanh_dong: 'phieu_chuyen', ...doc(pane) }, 'Cập nhật phiếu chuyển thành công!');
};
LAM.laySoPc = b => xuLy(async () => {  // MPLIS cấp số phiếu chuyển kế tiếp chưa dùng
  const kq = await goi('/dc/PhieuChuyenAjax/LaySoPhieuChuyen', {});
  if (kq.success) $('[name=soPhieuChuyen]', b.closest('.tab-pane')).value = kq.value;
});
LAM.xemPc = () => xuLy(() => moHop(mau('tpl-xem-pc')));
LAM.xuatWord = b => {  // như MPLIS (xulyphieuchuyen.min.js): form POST, trình duyệt nhận file .docx
  const m = b.closest('.modal');
  if (!$('#chkInTheoTemplateWord', m).checked) return;
  const f = tao('<form method="post" enctype="multipart/form-data" action="/dc/PhieuChuyen/DownloadPhieuChuyen" style="display:none">'
                + '<input type="text" name="phoGiamDoc"><input type="hidden" name="templateId"></form>');
  f.phoGiamDoc.value = $('#chkHienThiPhoGiamDoc', m).checked ? '1' : '0';
  document.body.append(f);
  f.submit();
  setTimeout(() => f.remove(), 100);
};
LAM.trinhKy = () => ghi(GHI, { hanh_dong: 'trinh_ky' }, 'Trình ký phiếu chuyển thành công!');
function dongChon(b) {
  const tr = $('tbody tr.selected', b.closest('form'));
  if (!tr) hop('Thông báo', 'Vui lòng chọn một dòng để chỉnh sửa');
  return tr;
}
// Như MPLIS (xulyphieuchuyen.min.js, 24/12/2026): người mua/bán dùng chung một hộp; Thêm mở ở ĐVHC 3 cấp, Chỉnh sửa sau đó
// vẫn kẹt 3 cấp với ô Xã* trống (người cũ không có huyện) tới khi chọn lại "ĐVHC 2 cấp" ở nút cờ lê; MPLIS tự điền lại Xã.
function datDvhc(m, cap) {
  $('[name=maTinh]', m).setAttribute('dvhc-mode', String(cap));
  $('[name=maXa]', m).value = cap === 2 && m._i >= 0 ? '12004' : '';
}
function moNguoi(vai, i, x) {
  const m = mau('tpl-nguoi');
  Object.assign(m, { _vai: vai, _i: i });
  for (const k of ['hoTen', 'soGiayTo', 'maSoThue', 'diaChi']) $(`[name=${k}]`, m).value = x[k] || '';
  datSelect($('[name=loaiGiayTo]', m), x.loaiGiayTo || '');
  if (i < 0) PC.dvhc = 3;
  datDvhc(m, PC.dvhc || 2);
  moHop(m);
  xuLy();
}
LAM.suaNguoi = b => { const tr = dongChon(b); if (tr) moNguoi(b.dataset.vai, viTri(tr), PC[b.dataset.vai][viTri(tr)]); };
LAM.themNguoiBan = () => moNguoi('ban', -1, {});
LAM.capNhatNguoi = b => {
  const m = b.closest('.modal'), n = doc(m), mua = m._vai === 'mua';
  if (m._i >= 0 && !n.maXa) return;  // MPLIS: ô bắt buộc trống thì bỏ qua Cập nhật, không thông báo
  if (!n.hoTen || !n.soGiayTo || !n.diaChi) return hop('Thông báo', 'Vui lòng nhập Họ tên, Số giấy tờ và Địa chỉ');
  ghi(GHI, { hanh_dong: mua ? 'nguoi_mua' : 'nguoi_ban', dong_so: m._i, ...n },
      mua ? 'Cập nhật chủ sử dụng/người mua thành công!' : 'Cập nhật người bán thành công!',
      () => { const ds = PC[m._vai]; if (m._i < 0) ds.push(n); else ds[m._i] = n; m.remove(); veNguoi(); });
};
const MAU_SUA = { thua: 'tpl-thua', mdsd: 'tpl-mdsd', vi_tri: 'tpl-vi-tri', nha: 'tpl-nha' };
LAM.suaChiTiet = b => {
  const tr = dongChon(b);
  if (!tr) return;
  const m = mau(MAU_SUA[b.dataset.loai]);
  if (b.dataset.loai === 'thua') $('[name=dienTich]', m).value = tr.cells[3].textContent;  // diện tích của dòng đang chọn
  moHop(m);
  xuLy();
};
LAM.capNhatChiTiet = b => {
  const m = b.closest('.modal'), t = thieu(m), n = doc(m);
  if (t.length) return hop('Thông báo', 'Vui lòng nhập ' + t.join(', '));
  ghi(GHI, { hanh_dong: (m._them ? 'them_' : '') + b.dataset.hd, ...n }, b.dataset.tb, () => { if (m._them) m._them(n); m.remove(); });
};
LAM.themNguoiMua = () => moNguoi('mua', -1, {});
function dongDangChon(frm) { const tr = $(frm + ' tbody tr.selected', PC.m); return tr && tr.cells.length > 1 ? viTri(tr) : -1; }
LAM.themChiTiet = b => {  // một hộp cho Thêm và Chỉnh sửa (MPLIS thật); mục đích gắn vào thửa đang chọn, vị trí vào mục đích đang chọn
  const loai = b.dataset.loai;
  const phang = loai === 'mdsd' ? PC.thua.map(t => [t]) : PC.thua.flatMap(t => t.mdsd.map(x => [t, x]));
  const i = loai === 'thua' ? 0 : dongDangChon(loai === 'mdsd' ? '#frmPhieuChuyenThueThuaDat' : '#frmPhieuChuyenThueThuaMucDich');
  if (loai !== 'thua' && i < 0 && phang.length !== 1) return hop('Thông báo', 'Vui lòng chọn ' + (loai === 'mdsd' ? 'thửa đất' : 'mục đích sử dụng'));
  const m = mau(loai === 'thua' ? 'tpl-thua-them' : MAU_SUA[loai]);
  let them;
  if (loai === 'thua') {
    them = n => PC.thua.push({ tenXa: n.maXa, soThuTuThua: n.soThuTuThua, soHieuToBanDo: n.soHieuToBanDo, dienTich: n.dienTich, mdsd: [], vt: [] });
  } else {
    const [t, x] = phang[Math.max(i, 0)];
    them = loai === 'mdsd' ? n => t.mdsd.push([n.mucDichSuDung.split(' ')[0], t.dienTich]) : () => t.vt.push([...x]);
  }
  m._them = n => { them(n); vePcThua(); };
  moHop(m);
  xuLy();
};
LAM.xoaDong = b => {
  const frm = b.closest('form'), i = dongDangChon('#' + frm.id), vai = b.dataset.vai;
  if (i < 0) return hop('Thông báo', 'Vui lòng chọn một dòng để xóa');
  const ten = { mua: 'chủ sử dụng/người mua', thua: 'thửa đất' }[vai];
  if (!ten) return LAM.khongMoPhong(b);
  hop('THÔNG BÁO', `Bạn có thật sự muốn xóa ${ten} đang chọn không?`, [['Đồng ý', () => ghi(GHI, { hanh_dong: 'xoa_' + vai, dong_so: i }, 'Xóa thành công!', () => {
    if (vai === 'mua') { PC.mua.splice(i, 1); veNguoi(); } else { PC.thua.splice(i, 1); vePcThua(); }  // xóa thửa: xóa luôn mục đích, vị trí
  })], ['Không']]);
};

// ----- khởi động -----
s2(document);
setTimeout(hetPhu, 250);
if (window.HS) $('#soBienNhan').textContent = HS.soBienNhan;
if ($('#txtLocCanBo')) $('#txtLocCanBo').addEventListener('input', locCanBo);
