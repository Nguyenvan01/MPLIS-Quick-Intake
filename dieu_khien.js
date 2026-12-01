'use strict';
// Cửa sổ để Claude đọc và thao tác qua cổng 9222; người dùng tự đăng nhập.
// Mọi lệnh ghi lên hye.mplis.gov.vn bị chặn, trừ khi có file cho_ghi (chỉ tạo khi người dùng đồng ý cho từng lần Lưu).
// cho_ghi tự hết hạn sau 20 phút kể từ lúc tạo/sửa (nội dung là một số thì đó là số phút).
// Giới hạn: chỉ chặn request đi từ trang (context.route); KHÔNG chặn APIRequestContext hay kết nối CDP khác.
// Đây là lớp chống bấm nhầm, không phải hàng rào bảo mật.
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const { gan } = require('./harvest');

const RA = path.join(__dirname, 'harvest', 'dieu_khien'); // theo vị trí file, không theo cwd, để luôn nằm trong chỗ .gitignore
const CHO_GHI = path.join(RA, 'cho_ghi');
const CHO_PHEP = path.join(RA, 'cho_phep.txt'); // lệnh đọc đã được người dùng duyệt, mỗi dòng một 'Controller/Action'

// Host không chứa dữ liệu MPLIS: đăng nhập và reCAPTCHA. Mọi host khác áp quy tắc chặn ghi.
const HOST_TU_DO = ['authen.mplis.gov.vn', 'google.com', 'www.google.com', 'gstatic.com', 'www.gstatic.com'];
const SIGNALR_DOC = /\/signalr\/(negotiate|start|connect|reconnect|poll|ping)\/?$/i; // 'send' là ghi

function choPhep(url, method, coChoGhi, them = []) {
  const u = new URL(url);
  const host = u.hostname.toLowerCase().replace(/\.$/, '');
  if (coChoGhi || ['GET', 'HEAD'].includes(method) || HOST_TU_DO.includes(host)) return true;
  if (SIGNALR_DOC.test(u.pathname)) return true;
  const m = u.pathname.match(/^\/dc\/([^/]+)\/([^/]+)\/?$/);
  if (!m) return false;
  return /^get/i.test(m[2]) || them.some((x) => x.trim() === `${m[1]}/${m[2]}`);
}

function choGhiConHan(mtimeMs, noiDung, bayGio) {
  const phut = Number(noiDung.trim()) > 0 ? Number(noiDung.trim()) : 20;
  return bayGio - mtimeMs < phut * 60000;
}

function docChoGhi() {
  let st;
  try { st = fs.statSync(CHO_GHI); } catch { return false; }
  if (choGhiConHan(st.mtimeMs, fs.readFileSync(CHO_GHI, 'utf8'), Date.now())) return true;
  fs.rmSync(CHO_GHI, { force: true }); // hết hạn: về trạng thái chặn
  return false;
}

async function main() {
  fs.mkdirSync(RA, { recursive: true });
  fs.rmSync(CHO_GHI, { force: true }); // mở lại luôn về trạng thái chặn
  const context = await chromium.launchPersistentContext(path.join(RA, 'profile'), {
    headless: false, args: ['--remote-debugging-port=9222', '--remote-debugging-address=127.0.0.1'],
  });
  await context.route('**/*', (route) => {
    const r = route.request();
    const them = fs.existsSync(CHO_PHEP) ? fs.readFileSync(CHO_PHEP, 'utf8').split('\n') : []; // đọc mỗi lần để khỏi mở lại trình duyệt
    if (choPhep(r.url(), r.method(), docChoGhi(), them)) return route.continue();
    fs.appendFileSync(path.join(RA, 'bi_chan.jsonl'), JSON.stringify({ t: new Date().toISOString(), method: r.method(), url: r.url().split('?')[0] }) + '\n');
    return route.abort();
  });
  await gan(context, RA);
  const page = context.pages()[0] || await context.newPage();
  await page.goto('https://hye.mplis.gov.vn/dc/TiepNhanHoSo');
  console.log('Sẵn sàng. Đăng nhập trong cửa sổ này.');
  await new Promise((r) => context.on('close', r));
}

if (require.main === module) main();
module.exports = { choPhep, choGhiConHan, RA };
