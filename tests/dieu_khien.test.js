'use strict';
const assert = require('node:assert');
const path = require('path');
const { test } = require('node:test');
const { choPhep, choGhiConHan, RA } = require('../dieu_khien');

const HYE = 'https://hye.mplis.gov.vn/dc/';

test('chặn lệnh ghi lên MPLIS, cho phép đọc và đăng nhập', () => {
  assert.strictEqual(choPhep(HYE + 'DangKyAjax/LuuHoSo', 'POST', false), false);
  assert.strictEqual(choPhep(HYE + 'DangKyAjax/HoanTat?x=GetA', 'POST', false), false);
  assert.strictEqual(choPhep(HYE + 'DangKyAjax/SaveGetThing', 'POST', false), false);
  assert.strictEqual(choPhep(HYE + 'DangKyAjax/LuuHoSo', 'PUT', false), false);
  assert.strictEqual(choPhep(HYE + 'DangKyAjax/GetQuyTrinh', 'POST', false), true);
  assert.strictEqual(choPhep(HYE + 'TiepNhanHoSo', 'GET', false), true);
  assert.strictEqual(choPhep('https://authen.mplis.gov.vn/Account/Api/Login', 'POST', false), true);
  assert.strictEqual(choPhep(HYE + 'DangKyAjax/LuuHoSo', 'POST', true), true);
});

test('Action phải bắt đầu bằng Get, không phải đoạn cuối URL', () => {
  assert.strictEqual(choPhep(HYE + 'DangKyAjax/LuuHoSo/GetX', 'POST', false), false);
  assert.strictEqual(choPhep(HYE + 'DangKyAjax/GetQuyTrinh/', 'POST', false), true);
  assert.strictEqual(choPhep('https://hye.mplis.gov.vn/api/GetX', 'POST', false), false);
});

test('signalr: cho đọc, chặn send', () => {
  for (const x of ['negotiate', 'start', 'connect', 'reconnect', 'poll', 'ping']) {
    assert.strictEqual(choPhep(HYE + 'signalr/' + x + '?transport=x', 'POST', false), true, x);
  }
  assert.strictEqual(choPhep(HYE + 'signalr/send', 'POST', false), false);
  assert.strictEqual(choPhep('https://hye.mplis.gov.vn/signalr/send?transport=longPolling', 'POST', false), false);
});

test('host: chuẩn hoá và chỉ cho qua danh sách cố định', () => {
  assert.strictEqual(choPhep('https://hye.mplis.gov.vn./dc/DangKyAjax/LuuHoSo', 'POST', false), false);
  assert.strictEqual(choPhep('https://HYE.MPLIS.GOV.VN/dc/DangKyAjax/LuuHoSo', 'POST', false), false);
  assert.strictEqual(choPhep('https://khac.mplis.gov.vn/dc/DangKyAjax/LuuHoSo', 'POST', false), false);
  assert.strictEqual(choPhep('https://authen.mplis.gov.vn./Account/Api/Login', 'POST', false), true);
  assert.strictEqual(choPhep('https://www.google.com/recaptcha/api2/reload', 'POST', false), true);
  assert.strictEqual(choPhep('https://x.authen.mplis.gov.vn/Login', 'POST', false), false);
  assert.strictEqual(choPhep('https://google.com.evil.test/recaptcha', 'POST', false), false);
});

test('chỉ lệnh đúng controller trong danh sách bổ sung mới được qua', () => {
  const them = ['TaiSanAjax/AdvancedSearchThuaDat'];
  assert.strictEqual(choPhep(HYE + 'TaiSanAjax/AdvancedSearchThuaDat', 'POST', false, them), true);
  assert.strictEqual(choPhep(HYE + 'KhacAjax/AdvancedSearchThuaDat', 'POST', false, them), false);
  assert.strictEqual(choPhep(HYE + 'DangKyAjax/LuuHoSo', 'POST', false, them), false);
});

test('cho_phep.txt so khớp chính xác sau trim, bỏ dòng rỗng', () => {
  const them = 'TaiSanAjax/AdvancedSearchThuaDat\r\n\r\n  \nAjax/TimKiem\r\n'.split('\n');
  assert.strictEqual(choPhep(HYE + 'TaiSanAjax/AdvancedSearchThuaDat', 'POST', false, them), true);
  assert.strictEqual(choPhep(HYE + 'KhacAjax/TimKiem', 'POST', false, them), false); // trước đây endsWith cho qua
  assert.strictEqual(choPhep(HYE + 'Ajax/TimKiem', 'POST', false, them), true);
  assert.strictEqual(choPhep(HYE + 'TaiSanAjax/AdvancedSearchThuaDat/LuuHoSo', 'POST', false, them), false);
});

test('cho_ghi hết hạn theo mtime, mặc định 20 phút', () => {
  const t0 = 1_000_000_000_000;
  const phut = 60_000;
  assert.strictEqual(choGhiConHan(t0, '', t0), true);
  assert.strictEqual(choGhiConHan(t0, '', t0 + 19 * phut), true);
  assert.strictEqual(choGhiConHan(t0, '', t0 + 20 * phut), false);
  assert.strictEqual(choGhiConHan(t0, 'đồng ý\n', t0 + 21 * phut), false);
  assert.strictEqual(choGhiConHan(t0, ' 5\r\n', t0 + 4 * phut), true);
  assert.strictEqual(choGhiConHan(t0, '5', t0 + 5 * phut), false);
  assert.strictEqual(choGhiConHan(t0, '0', t0 + 19 * phut), true); // số không hợp lệ: dùng mặc định
});

test('thư mục dữ liệu theo vị trí file, không theo cwd', () => {
  assert.strictEqual(RA, path.join(__dirname, '..', 'harvest', 'dieu_khien'));
});
