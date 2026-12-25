# Kiến trúc

Năm lớp, chỉ gọi từ trên xuống. Lớp Miền không biết gì về web; mọi thao tác MPLIS đi qua `MplisPort`.

```
app/     PySide6: main_window, screens/ (M1–M8), worker.py (QThread chạy Runner)
core/    runner.py (vòng lặp từng hồ sơ) · state.py (SQLite, máy trạng thái) · batch.py (nạp lô)
domain/  models.py · rules.py (BR) · gom_ho_so.py · danh_muc.py · chuan_hoa.py
mplis/   port.py (MplisPort, so_sanh) · fake.py (test) · ui_adapter.py (Playwright) · trinh_duyet.py (Chrome/Edge, phiên đăng nhập)
         locators.py (đọc config/locators.toml) · pages/
infra/   excel_in.py · excel_out.py · config.py (%APPDATA%) · credentials.py (keyring) · logging.py
config/  locators.toml · danh_muc.toml       (người dùng sửa được, không cần build lại)
```

## Hợp đồng với MPLIS (`mplis/port.py`)

`cho_dang_nhap · tim_trung · mo_form · dien · chup · huy · luu · doc · ve_trang_dau · trace_start · trace_stop`

## Máy trạng thái một hồ sơ (`core/state.py`)

```mermaid
stateDiagram-v2
  [*] --> CHO
  CHO --> DA_CO_SAN: tìm thấy trùng
  CHO --> DANG_TAO: không trùng, bấm Lưu
  CHO --> LOI: lỗi trước khi Lưu
  LOI --> CHO: chạy lại
  DANG_TAO --> DA_LUU: có số biên nhận
  DA_LUU --> DA_CHON_GCN: đã gắn GCN cũ
  DA_CHON_GCN --> DA_CHUYEN_XU_LY: đã chuyển Thụ lý cho chính mình
  DA_CHON_GCN --> DA_CHUYEN_NGUOI_KHAC: đã chuyển cho tài khoản khác, kết thúc
  DA_CHUYEN_XU_LY --> DANG_HOAN_TAT: đã điền wizard
  DANG_HOAN_TAT --> THANH_CONG: Hoàn tất, tra cứu lại khớp
  DA_CHUYEN_XU_LY --> CAN_KIEM_TRA: lỗi trong wizard
  DANG_HOAN_TAT --> CAN_KIEM_TRA: bị ngắt hoặc lỗi lúc Hoàn tất
  DANG_TAO --> DANG_TAO: bị ngắt → lần sau tìm trùng trước
  CAN_KIEM_TRA --> THANH_CONG: xử lý tay
  CAN_KIEM_TRA --> CHO: Excel đổi số phát hành, chưa có mã hồ sơ
```

- Khóa hồ sơ: `Mã đầu vào|to<số tờ>|thua<số thửa>` (chế độ gộp: `Mã đầu vào|gop`).
- Chạy lại bỏ qua `THANH_CONG`, `DA_CO_SAN`, `CAN_KIEM_TRA`.
- Hồ sơ tra thấy trên MPLIS mà tool không có mốc: `buoc_hien_tai` đọc `StateName`, `TacVuDaXuLy` rồi làm tiếp, không tạo mới.
  Tiếp nhận chưa gắn GCN → `DA_LUU`; đã gắn → `DA_CHON_GCN`; đã Hoàn tất chuyển quyền hoặc đã trả → `DA_CO_SAN`
  (đã trả ghi "Đã có trên MPLIS, đã trả hồ sơ"; người dùng chọn "Tạo mới cho hồ sơ đã trả" thì lượt tới tra trùng bỏ qua hồ sơ
  `daTra` và tạo hồ sơ mới, gặp hồ sơ chưa trả vẫn không tạo; mục này nhận mọi dòng Đã có sẵn, kể cả do chạy thử báo, vì
  ghi chú lưu từ lượt trước có thể có trước khi hồ sơ bị trả; chọn xong thì chạy thử lại rồi chạy thật);
  Thụ lý chưa Hoàn tất → `CAN_KIEM_TRA` vì không biết wizard đã nhập dở chưa.
- `DA_CHUYEN_NGUOI_KHAC` mà người nhận chính là "Tài khoản của tôi" hiện tại (khai sau): vào wizard làm tiếp.
- Nhà ở liền kề: hồ sơ `CAN_KIEM_TRA` vì trùng số phát hành, chưa có mã hồ sơ, mà cột Mã phát hành nay ghi số khác thì nạp file
  đưa về `CHO` (`runner.py::mo_lai_doi_so`) và buộc tra trùng trước khi tạo.
- `DANG_TAO` khi chạy lại: **bắt buộc** `tim_trung` trước; thấy thì xác nhận, không thấy mới tạo lại.
- `DA_LUU`, `DA_CHON_GCN`, `DA_CHUYEN_XU_LY` khi chạy lại: hỏi MPLIS hồ sơ đang ở bước nào (`buoc_hien_tai`) rồi đi tiếp bằng mã đã có,
  không tạo mới và không ghi lặp khi lần trước MPLIS đã ghi mà mất phản hồi. Bật chạy trên giao diện thì theo mốc đã lưu. Chạy thử bỏ qua các hồ sơ này.
- Lỗi trong wizard trước khi gửi Bước 1: về `DA_CHUYEN_XU_LY`, chạy lại được vì MPLIS chưa ghi gì.
- Lỗi trong wizard sau đó hoặc lúc Hoàn tất chuyển `CAN_KIEM_TRA`, không tự chạy lại vì wizard ghi dần lên máy chủ.
- Chạy thử không ghi trạng thái.

## Bộ công nghệ

| Thành phần | Chọn | Lý do |
| --- | --- | --- |
| Ngôn ngữ | Python 3.13 | |
| Môi trường | uv + uv.lock | build lặp lại được |
| Web | Playwright 1.62.0 (ghim) | locator theo vai trò/nhãn, `expect`, tracing |
| Trình duyệt | Google Chrome trên máy, không có thì Microsoft Edge (`mplis/trinh_duyet.py`) | hồ sơ trình duyệt riêng của tool giữ phiên, không đụng hồ sơ Chrome người dùng. Chromium của Playwright chỉ còn dùng cho test e2e và tự kiểm sau khi cài |
| Giao diện | PySide6 ≥ 6.8 | Playwright trong QThread |
| Excel | openpyxl | đọc ô gộp, giữ CCCD dạng chữ, ghi kết quả |
| Kiểm tra | pydantic v2 | |
| Trạng thái | SQLite (stdlib) | bền khi tắt máy giữa chừng |
| Cấu hình | TOML (`tomllib`) | sửa locator/danh mục không cần build |
| Log | loguru | 30 ngày, không ghi CCCD đầy đủ |
| Mật khẩu | keyring | Windows Credential Manager |
| Test | pytest, pytest-qt | |
| Đóng gói | PyInstaller `--onedir` + Inno Setup 6 | không cần quyền admin |
| CI | GitHub Actions (windows-latest) | tag `v*` → Release |

Dữ liệu chạy (`%APPDATA%\NhapPhieuMPLIS`): `settings.json`, `trang_thai.sqlite3`, `logs/`, `traces/`,
`screenshots/`, `dang_mo.lock` (mỗi máy một bản app), bản sửa của `danh_muc.toml` / `locators.toml`.
Hồ sơ trình duyệt: `%LOCALAPPDATA%\ThemMoiNhanhMPLIS\chrome-profile`, hoặc `edge-profile` khi dùng Edge.

## Bốn bước và trạng thái

Nạp file → Chạy thử → Chạy thật → Chuyển thuế, giống nhau ở cả ba loại hồ sơ (`app/man_luong.py`, `TabLienKe` thay cách đọc file).
Chỉ dòng chạy thử đạt mới được chạy thật; đổi file, loại hồ sơ hoặc người xử lý thì phải chạy thử lại. Kết quả chạy thử chỉ nằm
trong bộ nhớ. Chuyển thuế chạy riêng trên hồ sơ đã tạo (`core/chuyen_thue.py`), trạng thái giữ ở khóa `thue|<khóa hồ sơ>`.
