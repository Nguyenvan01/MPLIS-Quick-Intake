# plan.md — kế hoạch triển khai

Mục tiêu: cán bộ chọn file phiếu chuyển → xem lỗi → chạy thử → chạy thật → nhận file kết quả có mã hồ sơ,
không bao giờ tạo trùng hồ sơ trên MPLIS. Tài liệu gốc: `docs/`. Tính năng F01–F16: `docs/tinh-nang.md`.

Ký hiệu: `[x]` xong · `[ ]` chưa · **👤** cần người dùng làm/cung cấp · **🔒** cần người dùng cho phép.

---

## Chuẩn chung của tool (áp dụng cho mọi phần, mọi lô)

**Dữ liệu**
1. Excel là nguồn gốc. Điền đúng giá trị trong Excel, tool không tự sửa và không tự chặn giá trị lạ nhưng vẫn nhập được (vd năm hoàn công tương lai).
2. Chỉ chặn khi không thể nhập hoặc không xác định được: không có người nhận (BR-01), CCCD sai định dạng (BR-02), tờ/thửa hoặc ô số không hợp lệ, trùng tờ/thửa trong file (BR-03), chưa có danh mục (BR-05), không xác định được vợ chồng (BR-09). Còn lại chỉ cảnh báo. Không ghim năm hiện tại làm giới hạn trên.
3. Cột tìm theo tên, không theo vị trí. Khác tên cột giữa các mẫu thì khai báo thêm tên, không đổi logic. Mã hồ sơ là Mã đầu vào, không có thì Số hợp đồng.
4. Một người nhận là cá nhân, hai người là vợ chồng; chồng/vợ theo chữ số thứ 4 của CCCD, không theo cột.
5. Ô Excel trống mới dùng giá trị mặc định (cán bộ, thời hạn). Có giá trị thì theo Excel.
6. Danh mục chỉ lấy từ `config/danh_muc.toml`, chưa có thì hỏi người dùng, không đoán.
7. Tờ + thửa và số phát hành đều là duy nhất: lặp trong file thì chặn (BR-03). Mỗi tờ + thửa có một diện tích riêng, lệch với MPLIS thì dừng hồ sơ và báo. Điền số phát hành theo Excel; MPLIS báo trùng thì tool báo và hỏi số mới ngay lúc đó, người dùng không nhập thì hồ sơ chuyển "Cần kiểm tra" với ghi chú `Cần kiểm tra lại số phát hành "<số>"`. Tool không tự đổi số.

**Thao tác trên MPLIS**
8. Mọi locator nằm trong `config/locators.toml`, không đoán selector.
9. Chọn từ danh sách phải khớp đúng một mục. Khớp nhiều hoặc không khớp thì dừng; riêng mục trùng hệt chữ trong danh mục thì lấy mục đầu.
10. Sau khi điền phải đọc lại giá trị trong ô. Ô số không nhận `fill()` ổn định: đặt bằng script hoặc gõ từng phím.
11. MPLIS hiện hộp thông báo ngoài dự kiến thì dừng hồ sơ và ghi nguyên văn lý do.
12. Quy trình mặc định như video (`quy_trinh_tim`, `quy_trinh_khop` trong `config/locators.toml`). Cho người dùng chọn quy trình ở màn Lô mới: làm ở Giai đoạn 4.
13. Người dùng tự đăng nhập; tool chờ, không lưu mật khẩu MPLIS.

**Ghi dữ liệu và chống trùng**
14. Mặc định chạy thử (`dry_run=True`). Lưu thật chỉ khi người dùng bật cho từng lô; công tắc này làm ở Giai đoạn 4.
15. Tìm trùng theo thửa + tờ + người nộp trước khi tạo. Hồ sơ cùng thửa của người khác không tính là trùng.
16. Mỗi lần ghi có một mốc trạng thái trong `core/state.py`, ghi mốc qua `StateStore.mark`, chạy lại đi tiếp từ mốc đó.
17. Không tự bấm lại nút ghi khi lỗi. Lỗi trong wizard hoặc lúc Hoàn tất chuyển Cần kiểm tra để người xử lý.
18. Chỉ ghi Thành công khi tra cứu lại khớp Excel (BR-07).

**An toàn và kiểm thử**
19. Không commit dữ liệu thật; không ghi CCCD đầy đủ ra log; `harvest/`, `auth.json`, ảnh chụp, file Excel gốc đều bị chặn trong git.
20. Hành vi mới của Runner phải có test với `FakeMplis` trước. Lên MPLIS thật chỉ sau khi người dùng cho phép, dữ liệu thử phải dễ nhận ra và ghi vào `plan.md` để dọn.

---

## Giai đoạn 0 — Khung repo (ĐÃ XONG trong bản khởi tạo)
- [x] Cấu trúc 5 lớp `app/ core/ domain/ mplis/ infra/` theo `docs/kien-truc.md`
- [x] Đọc Excel theo tên cột, cảnh báo ô gộp lấn dữ liệu và dòng lạc (`infra/excel_in.py`)
- [x] Model pydantic + BR-01…BR-08 (`domain/models.py`, `domain/rules.py`)
- [x] Gom hồ sơ 2 chế độ (`domain/gom_ho_so.py`), ánh xạ danh mục (`domain/danh_muc.py`)
- [x] StateStore SQLite + máy trạng thái 6 trạng thái (`core/state.py`)
- [x] Runner: tìm trùng → điền → Lưu → tra cứu lại; chạy thử; xử lý bị ngắt (`core/runner.py`)
- [x] `MplisPort` + `FakeMplis` + 25 test (`tests/`)
- [x] Khung Page Object + bộ đọc `config/locators.toml` (toàn bộ locator đang `TODO`)
- [x] CLI `kiem-tra`, `locator-todo`, `kiem-locator`, `chay-thu`; khung GUI; build PyInstaller + Inno Setup + CI
- [x] `uv lock` rồi commit `uv.lock` (CI release dùng `--locked`)
- [x] `uv run pytest -q` xanh trên Windows (GitHub Actions `windows-latest`, 125 test, 09/11/2026)

## Giai đoạn 1 — Locator và luồng thật
Luồng thật là `TiepNhanHoSo` → chọn GCN cũ → wizard 4 bước (`docs/luong-thao-tac.md`). Phần còn thiếu: `docs/con-thieu.md`.
`selectors.json` không làm: `CLAUDE.md` quy định mọi locator nằm trong `config/locators.toml`.

- [x] Công cụ `login.js`, `harvest.js`, `dieu_khien.js` (lớp chặn lệnh ghi)
- [x] Tiếp nhận, chọn GCN cũ, chuyển xử lý: `[tiep_nhan]`, `mplis/pages/tiep_nhan.py`
- [x] Tìm trùng và đọc lại: `[tra_cuu]`, `mplis/pages/tra_cuu.py`
- [x] Wizard 4 bước: `[chuyen_quyen]`, `mplis/pages/chuyen_quyen.py` (viết theo lần chạy thật bằng script, chưa chạy bằng code này)
- [x] 1.0 Máy trạng thái nhiều mốc (`DA_LUU` … `DANG_HOAN_TAT`), tài liệu luồng và danh sách còn thiếu
- [x] Danh mục cho lô Đợt 27 trong `config/danh_muc.toml`
- [ ] 👤 Số phát hành GCN mới cho lô (câu hỏi 20) và các câu hỏi mở còn lại
- [x] 1.1 Đăng nhập: người dùng tự đăng nhập trong cửa sổ, tool chờ (`cho_dang_nhap`)
- [x] 1.2 Lưu địa chỉ hồ sơ vào trạng thái (`duong_dan`) để chạy lại sau khi tắt tool
- [x] 1.3 Xóa phần Thêm mới nhanh, đăng nhập bằng mật khẩu và `mapping.py`

## Giai đoạn 2 — Chạy thử bằng tool, không Lưu
- [x] 2.1 `chay-thu` cả lô Đợt 27 (`--can-bo <tài khoản Thụ lý>`), ghi lại lỗi từng hồ sơ. Kết quả 08/11/2026: 36 hồ sơ, 23 điền xong không Lưu, 2 đã có sẵn (hồ sơ thử 1203112026009003, 1203112026009004), 11 lỗi: 7 cá nhân trùng trên MPLIS (câu 22), 2 so sai định dạng diện tích (đã sửa code, chưa chạy lại trên MPLIS), 1 lệch diện tích (câu 23), 1 địa chỉ hai xã (câu 21).
    - Chạy lại 09/11/2026 với file có cột Người nộp: 36 hồ sơ, 32 điền xong không Lưu, 2 đã có sẵn (bỏ qua), 2 lỗi dữ liệu đã biết (tờ 59/thửa 3904, tờ 3/thửa 3938). 2 hồ sơ sửa diện tích và 7 hồ sơ gõ thẳng người nộp đều qua. Chưa kiểm chứng phần sau Lưu.
- [x] 2.2 Ghi lỗi có trace: không cần cố ý làm sai locator, 11 lỗi thật của 2.1 đều có dòng Lỗi và file trace đọc được bằng chương trình (chưa mở bằng trace viewer).
- Xong khi: chạy thử cả file không lỗi ngoài các dòng dữ liệu đã biết.

## Giai đoạn 3 — 🔒 Chạy thật có kiểm soát
- [x] 3.1 🔒 Chạy đủ luồng 1 hồ sơ bằng tool → Thành công + số biên nhận
    - Thử 09/11/2026 với dòng 9 (tờ 3/thửa 3959), hồ sơ thật `1203112026009006`: Lưu, gắn GCN, chuyển Thụ lý cho `ltmung.nnmt` đều chạy được bằng tool. Dừng ở lưu GCN trong wizard vì MPLIS báo số phát hành "đã được cấp phát cho giấy chứng nhận khác"; trạng thái Cần kiểm tra, chưa Hoàn tất, cần xử lý tay.
    - Đã sửa khi thử: bấm "Tải lại danh sách tài khoản" khi danh sách thiếu người nhận (MPLIS có lúc trả 33 thay vì 125 tài khoản), gõ tài khoản vào ô lọc, xác nhận dòng đã chọn bằng lớp `selectUser`.
    - Xong 09/11/2026 với dòng 10 (tờ 3/thửa 3955), hồ sơ `1203112026009009`: chạy qua giao diện, MPLIS báo trùng số, người dùng nhập số mới, máy chủ nhận đủ Bước 1–4 và Hoàn tất, tra cứu lại khớp Excel (BR-07) → Thành công. Lần đó kiểm tra sau Hoàn tất của tool bị sai (chờ hộp thoại không xuất hiện), đã sửa sang xác nhận bằng phản hồi `UpdateTacVuDaXuLy`, bản sửa chưa chạy trên MPLIS.
- [x] 3.2 🔒 Chạy lại cùng file → hồ sơ đó "Bỏ qua", số lần Lưu không tăng Không cần lên MPLIS: `test_chay_lai_khong_tao_trung` và trạng thái thật của hồ sơ 009009 là kết thúc, Runner bỏ qua trước khi đụng MPLIS.
- [x] 3.3 🔒 Xóa file trạng thái rồi chạy lại → "Đã có sẵn" (tìm trùng trên web hoạt động) Tìm trùng trên web đã chứng minh ở lần chạy thử 2.1: thửa 3485 và 3387 ra "Đã có sẵn" khi chưa có trạng thái. Không xóa file trạng thái thật.
- [x] 3.4 `infra/excel_out.py` nối vào luồng: xuất `<file>_ket_qua.xlsx` (F10) + test (đã nối vào `chay-thu`; màn M6 dùng lại `core/batch.py::xuat_ket_qua` ở 4.6)
- [x] 3.5 Đo thời gian/hồ sơ **theo từng bước** (mở form, điền, Lưu, chờ popup, wizard, tra cứu lại), ghi vào log (dòng `Thời gian <khóa>: ...`). Code và test đã xong; còn lấy số đo từ một lượt chạy thật. Lượt 09/11/2026: khoảng 3–4 phút/hồ sơ trọn luồng; đo được tim_trung 6–8s, mo_form 8–9s, wizard 80–95s, hoan_tat 1–3s, doc khoảng 6s. Còn thiếu số đo `luu`, `chon_gcn`, `chuyen_xu_ly` (lô không còn hồ sơ tạo mới để đo). Lượt 10/11/2026 (API ghi): dien ~9s, luu ~9s, chon_gcn ~1.7s, chuyen_xu_ly ~3s, wizard 47–69s, mo_du_thao ~9s; trọn luồng 95–120s/hồ sơ.
- [x] 3.6 Cột "Người nộp" trong Excel: là họ tên một người nhận, tool gõ thẳng không tra bảng cá nhân (BR-09). Có test, chưa chạy trên MPLIS.
- [x] 3.7 Chuyển cho tài khoản khác tài khoản đang đăng nhập (`Settings.username`, trống thì coi là khác): dừng sau Thực thi, báo "Đã chuyển cho ...", chạy lại bỏ qua. Có test với `FakeMplis`, chưa chạy trên MPLIS.
- [x] 3.8 Quét số phát hành trước khi chạy thật bằng lệnh chỉ đọc `DangKyAjax/CheckExistThongTinGiayChungNhan` (`PlaywrightMplis.so_da_cap`). Số đã cấp thì hỏi số mới trước khi tạo hồ sơ; bỏ qua thì ghi Cần kiểm tra, không tạo gì. Hồ sơ đã có mã không quét lại; không gọi được thì chạy như cũ. Có test với `FakeMplis`, đã gọi thử trên MPLIS ngày 10/11/2026 (chỉ đọc).
- [x] 3.9 Số phát hành mới phải đúng dạng 2 chữ cái + 8 chữ số (người dùng chốt 10/11/2026); hộp hỏi số từ chối số sai dạng.
- [x] 3.10 Danh sách người xử lý lấy từ MPLIS (`GetUserInOuHasPermissionOnActivity`, chỉ đọc), tự làm mới mỗi lần chạy, ô chọn hiện "tài khoản — họ tên". Đã lấy 125 tài khoản ngày 10/11/2026.
- [x] 3.11 Rà soát 10/11/2026 (agent độc lập, sửa theo TDD): chạy thử không còn đụng hồ sơ `DANG_TAO` và không ghi trạng thái; thiếu CCCD mà thửa đã có hồ sơ thì báo lỗi thay vì tạo; Chạy lại giữ `DANG_TAO`; thiếu số phát hành, diện tích xây dựng, diện tích sàn thì không tạo hồ sơ; ghi mốc trước wizard; khoá đổi file khi đang chạy; mở lô từ Lịch sử bỏ danh sách chạy lại cũ; chạy lại một hồ sơ từ menu chỉ lấy đúng hồ sơ đó; che CCCD trong ghi chú, file xuất, dòng lệnh; so tài khoản không phân biệt hoa thường.
- [x] 3.13 Hướng 1, API chỉ đọc (10/11/2026): tra trùng và tra cứu lại qua `AdvancedSearchHoSoTiepNhan`, đọc đủ mọi trang (hết giới hạn 10 kết quả); quét thửa và diện tích cả lô trước khi tạo qua `AdvancedSearchThuaDat`. API lỗi hoặc thiếu mã xã thì quay về giao diện như cũ. Kiểm chứng trên MPLIS: tra trùng 1,4–2,2 giây (trước 6–8 giây), tra cứu lại 1,2–1,6 giây (trước khoảng 6 giây), bắt đúng thửa 3938 lệch diện tích và 59/3904 không có ở xã Nghĩa Trụ.
- [ ] 3.14 API ghi Đợt 1 (10/11/2026, người dùng đồng ý): khi **chạy thật** và tắt "Chạy trên giao diện", Lưu hồ sơ (`TiepNhanHoSo`, trước đó kiểm `KiemTraNganChanThua`), gắn GCN (`KiemTraNganChanThanhPhan…`, `AddGiayChungNhanVaoThanhPhanHoSo`), chuyển Thụ lý (`UpdateTacVuDaXuLy` XuLyHoSo, `executeCommand` "Chuyển phân công") gọi thẳng API; chạy thử vẫn điền giao diện. Code `mplis/api_ghi.py` + `ui_adapter.py`, test `tests/test_api_ghi.py`. Đã đối chiếu với 13 trace chạy thật: cấu trúc thân Lưu khớp hoàn toàn, mã hồ sơ/GCN/tiến trình đúng. Chạy thật 10/11/2026 (file khách gửi, 3 hồ sơ, giao Cán bộ XL = ltmung.nnmt vì Excel trống): ...9062 (vợ chồng) và ...9063 (cá nhân) Thành công tới màn Dự thảo, tra cứu lại khớp; phần API (điền+Lưu+GCN+chuyển) ~23 giây/hồ sơ. ...9061 dừng ở Bước 1 wizard vì GCN cũ trên MPLIS `daCongNhanPhapLy=false` ("GCN chưa có pháp lý") — lỗi dữ liệu, giao diện cũng bị chặn; hồ sơ đã ở Thụ lý của ltmung.nnmt, cần cập nhật pháp lý GCN rồi làm tiếp. `_sau` giờ báo đúng lý do MPLIS trả về. ❓ Có nên kiểm pháp lý GCN TRƯỚC khi Lưu (chưa biết API chỉ đọc nào trả GCN theo thửa trước Lưu)? Còn: (b) nhánh người nộp lấy từ danh bạ MPLIS (không có cột Người nộp) chưa có trace để đối chiếu; (c) chạy lại hồ sơ dở từ phiên trước vẫn dùng giao diện. Đợt 2 (wizard) cần bản ghi đầy đủ thân lệnh (bản ghi cũ cắt ở 2.000 ký tự).
- [x] 3.16 (10/11/2026) Tra cứu GCN theo thửa `AdvancedSearchGiayChungNhan` (chỉ đọc, học từ lượt người dùng gắn GCN tay cho 9069): (a) kiểm pháp lý GCN TRƯỚC khi Lưu — trả lời câu hỏi mở ở 3.14; (b) chạy tiếp hồ sơ dở (Lưu bị ngắt/phiên trước) dựng lại mã, tiến trình, GCN bằng lệnh đọc rồi gắn GCN + chuyển Thụ lý bằng API — giải 3.12(a)/3.14(c) khi chạy API. Đối chiếu thật: GCN tra cứu = GCN lệnh Lưu trả (4/4), thửa 1566 phapLy=false. ponytail: hồ sơ dở mà GCN đã gắn nhưng chưa kịp ghi DA_CHON_GCN thì chạy lại sẽ gắn lần 2 (MPLIS tạo bản ghi thừa, wizard vẫn thấy 1 GCN như 9069).
- [ ] 3.15 ⏸ HOÃN (10/11/2026 người dùng chọn B: giữ wizard trên giao diện). Đã đối chiếu offline bản ghi 4 hồ sơ: các lệnh Buoc1–4 gửi tuần tự theo wizard giao diện, thời gian nằm ở phần nhập liệu giao diện; chỉ đưa Buoc2/Buoc4 sang API thì vô ích và lệch trạng thái wizard. Nếu làm lại: chuyển CẢ wizard (Buoc1, Buoc2, Validate, AddTinhTrang, Buoc3, Buoc4 ~1.600 trường), bắt buộc so offline thân lệnh dựng ra với bản ghi thật (khớp từng trường trừ mã tạm âm-timestamp và giờ) trước khi gửi thật; cần thêm bản ghi hồ sơ cá nhân có cả GET. Kế hoạch cũ: wizard 4 bước + Hoàn tất + tạo QR qua API; Lưu dự thảo GIỮ giao diện (thân lệnh chứa PDF trình duyệt vẽ). Bước: (1) 👤 người dùng gửi 2–3 hồ sơ mới (cá nhân + vợ chồng), chạy thật có ghi đủ thân lệnh (script chay_dong_ghi.py, `--ghi=`); (2) đối chiếu trường cố định / từ Excel / từ phản hồi trước; (3) test trước rồi code như Đợt 1, API lỗi thì quay về giao diện; (4) chạy thật 1–2 hồ sơ kiểm chứng.
- [ ] 3.12 Còn mở sau rà soát: (a) tiếp tục từ mốc `DA_LUU` luôn hỏng ở bước chọn GCN vì popup chỉ hiện ngay sau Lưu, cần biết cách mở lại popup trên MPLIS; (b) đã xử lý 10/11/2026: bảng `lo` lưu chế độ gộp và sheet, tự nâng cấp file cũ; (c) đã xử lý ở 3.13.
      `docs/do-hieu-nang.md`; bỏ chờ thừa ở bước chậm nhất trước. Không chạy song song nhiều trình duyệt
      (dễ tạo trùng, chung một tài khoản) trừ khi số đo cho thấy cần và người dùng đồng ý.

## Giai đoạn 4 — Giao diện M1–M8 (`docs/wireframe.md`)
- [x] 4.1 M1 Đăng nhập (F01) — keyring, giữ phiên Chromium **Không làm màn riêng:** người dùng tự đăng nhập trong Chromium, tool không lưu mật khẩu (Chuẩn chung mục 13).
- [x] 4.2 M2 Lô mới (F02, F14) — kéo thả file, chọn sheet, chế độ gộp; cho người dùng điền Người nộp hồ sơ và chọn loại quy trình (để trống: người nộp là người nhận chuyển nhượng, quy trình `_2`) Thêm combobox người xử lý tác vụ tiếp theo (áp dụng cả lô, dòng Excel có Cán bộ XL thì theo Excel; danh sách trong cấu hình, cho gõ tài khoản mới). Người nộp lấy từ cột Excel (3.6). Chọn quy trình tách sang 4.10.
- [x] 4.3 M3 Kiểm tra dữ liệu (F03, F05) — bảng hồ sơ, panel xem trước, nhóm lỗi theo BR
- [x] 4.4 M4 Ánh xạ danh mục (F04) — sửa và lưu `%APPDATA%\…\danh_muc.toml`; chặn chạy thật khi còn BR-05 Gợi ý là các giá trị đã có trong bảng, còn lại người dùng gõ.
- [x] 4.5 M5 Chạy (F06–F09) — Worker QThread, tiến độ, Dừng sau hồ sơ hiện tại, nhật ký, ảnh form
- [x] 4.6 M6 Kết quả (F10–F12) — xuất Excel, mở trace/ảnh, Chạy lại dòng chọn (`StateStore.reset`) Chưa có nút So sánh của wireframe; lệch dữ liệu nằm trong cột Ghi chú.
- [x] 4.7 M7 Lịch sử (F13) — cần bảng `lo` trong SQLite (thêm vào `core/state.py` + test) Tìm theo tên file và tờ/thửa; không lưu CCCD vào lịch sử nên không tìm theo CCCD.
- [x] 4.8 M8 Cài đặt (F14) — các trường của `infra/config.py::Settings` Ô "Tài khoản của tôi" là `username`. Bỏ nút xóa mật khẩu vì tool không lưu mật khẩu.
- [x] 4.9 Test UI cơ bản bằng pytest-qt (mở cửa sổ, chuyển màn hình, nạp file mẫu) `tests/test_app.py`, chạy không màn hình với `FakeMplis`.
- [x] 4.10 Chọn loại quy trình trên màn Lô mới: `_1` đơn lẻ dưới 30 hồ sơ, `_2` từ 30 hồ sơ trở lên (mặc định). Chữ lấy từ danh sách quy trình MPLIS trả về (`GetQuyTrinh`); danh sách người xử lý đổi theo quy trình. Chưa chạy thật với `_1`.
- [x] 4.11 Áp dụng hệ giao diện trong `app/giao_dien.py`: nền trắng, viền `#E5E7EB`, bóng nhiều lớp, ô nhập bo 12px, nút chính có độ nâng.
- [x] 4.12 Khi MPLIS báo trùng số phát hành, màn Chạy hiện hộp hỏi số mới, tool điền lại vào hộp GCN đang mở và lưu tiếp. Có test với `FakeMplis`, chưa chạy trên MPLIS.
- [x] 4.13 Ô "Chạy tối đa ... hồ sơ" trên màn Chạy, chỉ tính các hồ sơ còn phải làm.
- [x] 4.14 Làm lại toàn bộ giao diện theo `prompts/00`–`07` (09/11/2026): nền tảng chung trong `app/giao_dien.py`, 7 màn, thanh điều hướng có mốc và huy hiệu, dải chế độ, hộp thoại riêng (nút mặc định luôn an toàn). Có test, đã xem ảnh ở 1280×820 và 1100×700 bằng MPLIS giả; chưa chạy trên Windows, chưa chạy thật trên MPLIS. Không có ảnh mẫu `thiet-ke/` nên làm theo mô tả chữ.
- [x] 4.15 Icon lấy từ bộ Lucide (SVG, `app/icon_lucide.py`, giấy phép ISC). Chuyển động dựng bằng Qt theo kiểu animate-ui: màn mờ dần, ô chọn trượt trên thanh trái, hộp thoại hiện dần, thanh tiến độ chạy mượt. `lucide-react` và `animate-ui` là thư viện React nên không nhúng được vào PySide6.
- [x] 4.16 Combobox thoáng (mục 36px, popup có viền, nở theo chữ), ghi chú tách dòng dưới ô Người xử lý, tên file trong Lô gần đây cắt giữa; xoá lịch sử lô (từng lô, toàn bộ) có xác nhận, chỉ xoá bảng `lo`, giữ trạng thái hồ sơ.
- [x] 4.17 Hệ thiết kế theo prompt thứ hai, đổi sang tông xanh dương – trắng theo người dùng (10/11/2026): token tập trung trong `app/giao_dien.py`, card inset không bóng, nút dạng viên thuốc, 5 cỡ chữ, 33 cặp chữ/nền đạt WCAG AA (test). Font Host Grotesk và Instrument Sans đã có trong `assets/fonts` nhưng thiếu chữ Việt nên chưa dùng, đang chờ chọn font thay thế.
- [x] 4.18 Font Be Vietnam Pro (OFL, đủ chữ Việt) cho tiêu đề và nội dung, kiểm bằng `QFontInfo` trong test.

## Giai đoạn 5 — Đóng gói và phát hành
- [x] 5.1 `build.ps1` chạy được trên Windows sạch (không cần cài trình duyệt), app mở và chạy thử được — kiểm tự động 10/11/2026 trên máy Windows mới của GitHub Actions (workflow `kiem-cai.yml`): cài im lặng `/CURRENTUSER` vào `%LOCALAPPDATA%\Programs`, app tự kiểm đạt (cửa sổ, font Be Vietnam Pro, Chromium đi kèm), gỡ cài đặt xoá app nhưng giữ `%APPDATA%\NhapPhieuMPLIS`. Máy kiểm có quyền admin nên chưa thử trên máy bị khoá admin thật.
- [x] 5.2 Bộ cài không cần quyền admin; gỡ cài đặt giữ `%APPDATA%\NhapPhieuMPLIS` — kiểm tự động 10/11/2026 trên máy Windows mới của GitHub Actions (workflow `kiem-cai.yml`): cài im lặng `/CURRENTUSER` vào `%LOCALAPPDATA%\Programs`, app tự kiểm đạt (cửa sổ, font Be Vietnam Pro, Chromium đi kèm), gỡ cài đặt xoá app nhưng giữ `%APPDATA%\NhapPhieuMPLIS`. Máy kiểm có quyền admin nên chưa thử trên máy bị khoá admin thật.
- [x] 5.3 Gắn tag `v0.1.0` → GitHub Actions đính Setup.exe vào Release (09/11/2026, build thành công; 5.1 và 5.2 còn cần cài thử trên máy Windows)

## Giai đoạn 6 — Ba luồng chuyển nhượng theo video (27/11/2026)
Tài liệu: `docs/luong-chuyen-nhuong.md` (bảng cột Excel → trường MPLIS từng tab, danh sách kiểm tra).
- [x] 6.1 Cấu hình mỗi luồng `config/luong/{chung_cu,lien_ke,dat_nong_nghiep}.toml`: cột (kiểm tiêu đề), hằng số, thứ tự bước
- [x] 6.2 Đọc + làm sạch Excel (`infra/excel_luong.py`), kiểm tra dòng BR-01/02/03/09/10/11, tách người cột B (`domain/luong.py`)
- [x] 6.3 Bộ chạy từng bước `core/luong_runner.py`: mốc trạng thái mỗi bước, lỗi ghi dòng + bước, dòng sau chạy tiếp (test `tests/test_luong.py` với `FakeLuong`)
- [x] 6.4 Các bước theo video: `mplis/pages/luong.py` (chung, phiếu chuyển), `chung_cu.py`, `dat_nong_nghiep.py`
- [x] 6.5 Màn "Luồng chuyển nhượng" 3 tab (`app/man_luong.py`); tab Liền kề dẫn sang luồng cũ Lô mới → Kết quả (người dùng xác nhận 01/12/2026 đó là luồng nhà ở liền kề)
- [x] 6.6 Locator `[luong]` lấy từ DOM thật 27/11/2026 (tài khoản ndanh.tnmt, `dieu_khien.js` chặn mọi lệnh ghi, chỉ mở hộp rồi Đóng) trên hồ sơ đất nông nghiệp 1204912026002268 và chung cư 1210312026003374; kiểm lại mỗi locator ra đúng 1 phần tử. Phát hiện: Bước 1 phải bấm **Tìm** → Tổ chức (Thêm → Tổ chức mở hộp tạo tổ chức mới); mở tác vụ theo `data-actioncode`; GCN trong hộp Lập phiếu phải được chọn trước khi Lập; phiếu đã lập mở bằng chuột phải → Sửa.
- [x] 6.7 Chạy thử phần tiếp nhận bằng code tool trên MPLIS (không Lưu, 27/11/2026): Chung cư dòng 18 qua; Đất nông nghiệp dòng 6 qua (thửa 1014/62). Dòng 3 dừng vì thửa đang được thụ lý (hồ sơ video); dòng 4 lệch diện tích (MPLIS 368, Excel 366); dòng 5 tên người nộp MPLIS tự điền khác tên ở cột B (lệch tên đệm). Các bước sau Lưu chưa chạy được khi chưa Lưu.
- [x] 6.8 🔒 Chạy thật 1 dòng mỗi luồng tới "Cập nhật phiếu chuyển" (danh sách kiểm tra trong tài liệu) — XONG 30/11/2026, cả hai luồng không phải sửa tay
    - [x] Chung cư dòng 18 (căn CT3C-08.09), hồ sơ thật **1210312026003477**, người dùng cho phép 27/11/2026: chạy bằng code tool tới "Cập nhật phiếu chuyển thành công" (30/11/2026), đọc lại phiếu chuyển 29 khớp Excel mọi trường; phiếu ở trạng thái "Chưa trình ký". Lần đầu dừng ở bước Căn hộ (lỗi đọc lại ô "Thuộc chung cư", đã sửa `da_chon` + test), lần hai dừng ở Lập phiếu vì hết phiên MPLIS (đã sửa: tool ghi nguyên văn hộp thông báo); làm tiếp từ mốc, không tạo hồ sơ mới.
    - [x] Đất nông nghiệp dòng 6 (thửa 1014/62), file người dùng sửa "Copy of ds test dat nong nghiep.xlsx" (V/W = "Xã Mễ Sở"/"Thuộc địa bàn xã Bình Minh" cả 38 dòng), hồ sơ thật **1204912026002341**: chạy một lượt 16 bước bằng `LuongRunner` tới "Cập nhật phiếu chuyển" (30/11/2026). Đọc lại khớp Excel: người nộp/người bán, GCN cũ, tổ chức nhận chuyển nhượng, kiểu chuyển quyền, In xác nhận, phiếu 53, Đường/Đoạn đường, giá 125.000; phiếu "Chưa trình ký".
- [x] 6.10 Chạy thật lần 2 (01/12/2026, bản sau 0.4.0): chung cư dòng 5 (vợ chồng, hồ sơ 1210312026003497) và đất NN dòng 3 (1204912026002363)
  lộ 3 lỗi thời điểm/dữ liệu: hộp người thứ hai bị dựng lại, nội dung Bước 2 hiện trễ, số phiếu chuyển trùng. Đã sửa, tái hiện trong e2e, chạy tiếp
  hai hồ sơ tới "Cập nhật phiếu chuyển" (số phiếu MPLIS cấp 1029, 1030).
- [x] 6.11 Nút "Kiểm trên MPLIS" (01/12/2026): đối chiếu file với MPLIS chỉ đọc, sửa lệch nhỏ, đánh dấu lệch lớn, ghi `_da_kiem.xlsx`
- [x] 6.9 Liền kề: người dùng xác nhận 01/12/2026 là luồng cũ (Lô mới → Kết quả); tab Liền kề dẫn sang đó, không có bước riêng
- [x] 6.12 Ba tab "thả file là chạy" (02/12/2026): tab Nhà ở liền kề chạy luồng cũ ngay trong tab, hai nút Chạy thử / Chạy thật
  ở cả 3 tab, nút Tải file mẫu ở cả 3 tab (Chung cư, Đất nông nghiệp sinh từ config/luong), bỏ 5 màn của lô; thanh bên còn Tiếp nhận hồ sơ, Lịch sử, Cài đặt (`docs/superpowers/specs/2026-12-02-tab-lien-ke-design.md`)
- [x] 6.13 Bản 0.6.1 (02/12/2026): tích chọn từng dòng để chạy (Chọn tất cả, Chỉ chọn dòng lỗi; sau chạy thật dòng Lỗi tích sẵn
  để chạy lại); câu lỗi dễ hiểu thay lỗi Playwright (`core/loi.py`); Lưu xong mà MPLIS còn "Đang xử lý..." lâu vẫn giữ số biên nhận;
  so tên không phân biệt dấu kiểu cũ/mới (Thuỷ = Thủy)
- [x] 6.14 Bản 0.6.2 (02/12/2026): Đất nông nghiệp không kiểm tên người nộp / người bán MPLIS lấy từ GCN cũ với cột B
  (người dùng chốt: tên được phép khác); MPLIS không tự điền người nộp thì vẫn dừng trước khi Lưu
  · Chạy tiếp dòng Cần kiểm tra: tích dòng rồi Chạy thật thì mở đúng hồ sơ đã Lưu và làm lại bước dở (chỉ 5 bước tự mở được:
  Chuyển phân công, Cập nhật thành phần, Chuyển quyền Bước 1, Nhập đăng ký: chủ sử dụng, Lập phiếu chuyển; bước khác làm tay),
  `core/luong_runner.py::buoc_lam_tiep` · dòng bị bỏ qua hiện trạng thái thật · "Chỉ chọn dòng lỗi" chọn cả Cần kiểm tra
  · người nhận Thụ lý mặc định = tài khoản đăng nhập, khác thì không cho chạy thật (MPLIS báo "không có quyền" sau Chuyển phân công)
  · thả file vào nhầm tab thì hỏi mở ở tab đúng mẫu · báo thiếu cột liền kề bằng tên cột Excel; sửa lỗi đọc file có STT ở dòng 1
- [x] 6.15 Bản 0.6.3 (07/12/2026): cột Người nộp không bắt buộc là người nhận (BR-09 thành cảnh báo; người khác thì chỉ
  điền họ tên) · hộp THÔNG BÁO trống của MPLIS (☹ + Đồng ý, hiện khi trang chưa tải xong) tự bấm Đồng ý rồi chạy tiếp, mọi tab
  · danh sách người xử lý rỗng/thiếu người thì bấm "Tải lại danh sách tài khoản" tối đa 3 lần (trước 1 lần)
- [x] 6.16 Bản 0.6.4 (07/12/2026): Chung cư bỏ chặn theo Mã hồ sơ trên phiếu chuyển (một mã nhiều căn, người dùng báo
  chặn oan cả lô); còn chống trùng bằng trạng thái tool, căn đã có hồ sơ mã khác, số phát hành đã cấp · menu chuột phải
  "Đánh dấu đã xong" (làm tay trên MPLIS) cho cả 3 tab · nút "Kiểm tra bản mới" ở Cài đặt: tải bộ cài từ GitHub Releases,
  cài im lặng rồi mở lại (`infra/cap_nhat.py`, setup.iss bỏ skipifsilent)
- [x] 6.17 Bản 0.6.5 (15/12/2026): Đất nông nghiệp lấy xã của thửa từ cột C Địa chỉ từng dòng (người dùng chốt; trước cố
  định Mễ Sở nên file xã Như Quỳnh chạy sai xã); cột C không ghi xã thì dòng Lỗi, không đoán (`CauHinhLuong.xa`)
  · câu lỗi bỏ chữ kỹ thuật (Chromium, trace, net::ERR, tên lớp, tên lệnh MPLIS)
- [x] 6.18 Bản 0.6.6 (15/12/2026): Ô Phường/Xã chọn theo mã xã 2 cấp: danh sách MPLIS có 422 mục trộn xã 2 cấp với xã/thị
  trấn cũ, 41 tên trùng ('xã Như Quỳnh (xã Đình Dù…)' 12004 và 'TT Như Quỳnh' 11986) nên chọn theo tên bị dừng. Tool lấy mã
  trong `danh_muc.toml [xa]` (104 xã, đối chiếu đủ với MPLIS thật 15/12/2026) và bấm đúng mục có id kết quả `-<mã>`; tên
  chưa có mã thì chọn theo tên như cũ (`TiepNhanPage._chon_xa`, dùng cho cả 3 luồng và màn Tra cứu)
  · Liền kề lần 2 "Chuyển thuế" (video Screen Recording 2026-12-15 095055): nút trên tab Nhà ở liền kề, chỉ cho hồ sơ lần 1
  Thành công có địa chỉ hồ sơ; mở lại hồ sơ → Lập phiếu chuyển thuế → tab Phiếu chuyển (thêm Số/Ngày cấp GCN, Hình thức sử
  dụng) → sửa người bán có sẵn (Loại, Số giấy tờ) → Thửa đất (Đường, Đoạn, Vị trí, giá, hệ số) → Nhà (Cấp, Loại, Nguồn gốc)
  → Cập nhật phiếu chuyển. Nhóm cột Thuế AA–AT tìm theo tiêu đề từ cột "Mã đầu vào" sang phải. Trạng thái riêng khóa
  `thue|<khóa lần 1>`; lỗi trước khi lập phiếu chạy lại được (bước Lập tự dừng nếu đã có phiếu), lỗi sau đó Cần kiểm tra.
  Ba ô mới lấy từ DOM thật đã lưu: `ngayVaoSo`, `hinhThucSuDungSoHuu`, `nguonGocNha`
- [x] 6.19 Bản 0.6.7: Chung cư: ô Người nộp hồ sơ lúc tiếp nhận điền Mã căn hộ (cột Y) thay cho `lhp` (người dùng yêu cầu 15/12/2026)
  · Sửa lỗi có từ 0.4.1: hộp người thứ hai (vợ) tự xoá trắng đúng lúc đặt Năm sinh thì điền lại, không thành Cần kiểm tra
- [ ] 6.20 Liền kề (người dùng yêu cầu 16/12/2026): (a) xong: Bước 3 wizard nhận cả thửa ONT khi đặt Lâu dài; (b) xong: hồ sơ đã có
  trên MPLIS thì xem đang ở bước nào và làm tiếp; (c) còn: hồ sơ đã gửi Bước 1–2 rồi đứt, cần xem MPLIS hiện gì khi mở lại wizard
  bằng đúng tài khoản giữ hồ sơ (tài khoản khác bị báo "Không có quyền truy cập hồ sơ")
  (d) xong 17/12/2026: hồ sơ đã ở Thụ lý mà tool không rõ wizard nhập dở chưa (Cần kiểm tra): chuột phải → Chạy lại, người dùng
  xác nhận chưa ai bấm "Bước sau" thì tool làm Chuyển quyền trọn giấy từ Bước 1
  (e) xong 17/12/2026, bản 0.7.5: file mẫu Liền kề thêm nhóm cột Thuế (AF–AX, sau "Mã đầu vào") theo `config/luong/lien_ke.toml`,
  dòng ví dụ đọc được cho bước Chuyển thuế
  (f) xong 20/12/2026, bản 0.7.6: Chuyển thuế Liền kề đúng video "Lập phiếu chuyển thuế.mp4" (= video 15/12): bỏ Chỉnh sửa → Cập nhật
  dòng thửa (video không làm); thêm bước cuối Xem PC → tích "Hiển thị người ký là phó giám đốc" → Xuất phiếu chuyển Word, lưu
  `Downloads\Phieu chuyen thue\<số biên nhận>_<tên MPLIS>.docx`. Locator lấy từ DOM thật và mã MPLIS đã lưu. Ngày cấp GCN: Excel lưu
  2/10/2026 (ngày 2 tháng 10), video gõ nhầm 10/02/2026; tool điền theo Excel
  (g) xong 21/12/2026, bản 0.7.7: MPLIS có hai loại nhà riêng "Nhà ở liền kề" và "Nhà ở liên kế" (người dùng xác nhận):
  Excel "Liền kề"/"Nhà ở liền kề" → "Nhà ở liền kề", "Liên kế" → "Nhà ở liên kế". danh_muc.toml %APPDATA% nay đè lên bản mặc định
  (không thay hẳn), mặc định cũ sai ở bản người dùng được sửa (`DA_SUA`). Ô Mã đầu vào trống báo "Thiếu Mã đầu vào" thay lỗi pydantic.
  (h) xong 21/12/2026, bản 0.7.8: thêm cột "Đơn vị hành chính nộp hồ sơ" (không bắt buộc, vd "phường Mỹ Hào") trước cột địa chỉ,
  đổi tên "Đường" thành "Vị trí thửa đất" (file cũ ghi "Đường" vẫn đọc). Tên xã ưu tiên cột mới, không có thì tách từ địa chỉ;
  không ra xã thì báo BR-05 ngay lúc nạp. Cột của nhóm Thuế (trừ Mã đầu vào) không còn bị lấy nhầm cho hồ sơ (vd "Đường" ở AM).
  (i) xong 21/12/2026, bản 0.7.9: cột Đơn vị hành chính ghi "phường Mỹ Hào, tỉnh Hưng Yên" thì lấy "Mỹ Hào" (phần trước dấu phẩy).
  (j) xong 21/12/2026, bản 0.8.0: Đất nông nghiệp đọc được số phát hành GCN cũ mẫu A3 có chữ Đ ("DĐ 456467", 6 chữ số).
  (k) xong 22/12/2026, bản 0.8.1: phiếu chuyển thuế có nhiều dòng Mục đích/Vị trí cùng mục đích (vd LUC 45 m² + LUC 225 m²) thì sửa
  từng dòng như nhau; khác mục đích vẫn dừng. Tab Đất nông nghiệp: file không có sheet cấu hình ("Sheet1") thì đọc/ghi sheet đầu.
  (l) xong 22/12/2026, bản 0.8.2: Đất nông nghiệp, Tiếp nhận: người nộp hồ sơ là công ty bên nhận (cột R tên, T số giấy tờ,
  U địa chỉ), gõ đè lên chủ GCN cũ mà MPLIS tự điền (người dùng chốt 22/12/2026).
  (m) xong 23/12/2026, bản 0.9.0: Liền kề, ô STT trống không chặn dòng (STT chỉ để hiển thị).
  (n) xong 23/12/2026, bản 0.9.1: Liền kề, chế độ gộp theo Mã đầu vào: các dòng cùng mã mà khác người nhận thì chặn cả nhóm (BR-12),
  không gộp nhiều chủ vào một hồ sơ (file thật của người dùng: 21 dòng, mỗi mã nhiều chủ khác nhau).
  (o) xong 23/12/2026, bản 0.9.2, sau lần chạy thật của người dùng: (1) Đất NN một phần giấy dừng ở Bước 1 "Danh sách tài sản
  chuyển quyền có trống": cây MPLIS thật ghi "3390 (3)" (có dấu cách), tool chỉ đọc "824(5)" → đọc được cả hai; hồ sơ đã lưu
  chạy tiếp từ Bước 1. (2) Liền kề "Đã chuyển" mà wizard trống: người dùng đăng nhập trong trình duyệt, Cài đặt "Tài khoản của
  tôi" không khớp/trống nên tool coi là chuyển cho người khác → tool hỏi MPLIS tài khoản đang đăng nhập
  (`HomeAjax/GetClientSettings`, chỉ đọc); hồ sơ đã ghi "Đã chuyển cho <mình>" chạy lại được, làm tiếp wizard.
  (p) xong 24/12/2026, bản 0.9.3: Đất NN một phần giấy, Chuyển thuế dừng ở "Phiếu chuyển: người bán" (thửa 812, 815). Người
  mua/bán dùng chung một hộp; "Thêm người mua" (chỉ một phần giấy làm) mở hộp ở ĐVHC 3 cấp, Chỉnh sửa người bán sau đó có lúc
  vẫn 3 cấp với ô Xã* trống và MPLIS bỏ qua Cập nhật không báo gì (xulyphieuchuyen.min.js; làm lại được trên MPLIS thật, cửa sổ
  có lớp chặn, không lưu phiếu). Tool chọn lại "ĐVHC 2 cấp" (menu mở ra nằm ở <body>) trước khi Cập nhật người bán.
  (q) xong 24/12/2026, bản 0.9.4, Liền kề đợt 26 (người dùng chạy bằng tài khoản khác rồi trả hồ sơ để làm lại): (1) hồ sơ cũ
  đã trả (`daTra`) vẫn là "Đã có sẵn" nhưng ghi rõ "đã trả hồ sơ"; người dùng chọn "Hỏi rồi mới tạo": chuột phải → "Tạo mới
  cho hồ sơ đã trả", xác nhận, lượt chạy thật tới tạo hồ sơ mới (tra trùng bỏ qua hồ sơ đã trả). (2) "3 cá nhân cùng số giấy tờ":
  MPLIS có nhiều bản ghi một người (cùng số giấy tờ, họ tên, năm sinh, giới tính) chỉ khác địa chỉ (địa danh cũ/mới) → coi là
  một người, lấy bản trùng địa chỉ Excel, không có thì bản đầu (bản 0.8 chỉ gộp bản ghi giống hệt nhau). (3) Đất NN một phần
  giấy, Bước 1: tool bấm một lần vào thửa trong cây GCN, MPLIS chỉ bôi xanh, người dùng phải tự chọn (video 26/12/2026).
  ChuyenQuyenMotPhanGiay.min.js (`onSelectTaisan`): chỉ bấm đúp mới đưa thửa vào "Danh sách tài sản chuyển quyền" → tool bấm
  đúp thửa có trong Excel mà danh sách chưa có; MPLIS giả sửa theo.
  (r) bản 0.9.5, 25/12/2026: đợt 26 trên 0.9.4 vẫn "Đã có sẵn" mà chuột phải không tạo mới được. MPLIS (chỉ đọc) cho thấy
  9061–9076 đều `daTra` = true, `TraKetQua`; dòng lưu từ lượt chạy trước khi hồ sơ bị trả mang ghi chú cũ (vd "đã chuyển quyền")
  nên bị lọc. Nay "Tạo mới cho hồ sơ đã trả" nhận mọi dòng Đã có sẵn: lượt tạo mới tra lại MPLIS, hồ sơ chưa trả vẫn không tạo.
  (s) bản 0.9.6, 25/12/2026: 0.9.5 vẫn "Tạo mới cho 0 hồ sơ" vì "Đã có sẵn" trong ảnh là của lượt chạy thử (chạy thử không ghi
  trạng thái; "Đánh dấu 1 hồ sơ đã xong" còn bật chứng tỏ hồ sơ chưa kết thúc). Nay nhận cả dòng chạy thử báo Đã có sẵn (`co_san`);
  chọn tạo mới thì hồ sơ về bước Chạy thử (tra trùng bỏ qua hồ sơ đã trả → đạt), rồi Chạy thật.
  (t) bản 0.9.7, 25/12/2026: đợt 26 dòng 10 vẫn "2 cá nhân cùng số giấy tờ". MPLIS (chỉ đọc): CCCD người nộp gắn 2 bản ghi
  (chồng và vợ nhập nhầm cùng số), cả hai trống năm sinh; Excel ghi năm sinh nên không bản nào khớp. Nay năm sinh chỉ là mâu thuẫn
  khi MPLIS và Excel cùng có mà khác nhau; có bản trùng năm thì lấy bản đó, không thì bản trùng tên mà trống năm (giao diện và API).
  (u) bản 0.9.8, 25/12/2026: 0.9.7 vẫn lỗi ở đường giao diện vì bảng "Tìm cá nhân" ghi năm sinh trống là "-/-" (mở hộp trên
  MPLIS, chỉ đọc); nay ô năm sinh không có chữ số là trống. Đối chiếu đúng hai dòng thật của bảng: chọn đúng người nộp.
  (v) bản 0.9.9, 28/12/2026: Đất NN dừng ở Chuyển quyền Bước 1 vì MPLIS có 2 tổ chức cùng tên và số giấy tờ, khác cột khác. Người
  dùng chốt: cùng tên, cùng số đăng ký kinh doanh là được; nay lấy dòng đầu (`chon_to_chuc`). Tên hoặc số lệch vẫn dừng.
  (w) bản 0.9.10, 28/12/2026: Liền kề, hộp Nhà riêng lẻ: ô Diện tích sàn = ô Diện tích sử dụng = cột Diện tích sàn của Excel
  (người dùng chốt, thay bản 16/12/2026 ghi cột Diện tích xây dựng).
  (x) bản 0.9.11, 29/12/2026: Liền kề dừng vì thửa 7/1736 Mỹ Hào có 2 GCN hiện hành cùng số (MPLIS nhập trùng, trace). Nay cùng số
  thì lấy bản duy nhất gắn với thửa đang dùng (`loc_gcn_trung`, BR-13); khác số hoặc không phân biệt được vẫn dừng trước khi Lưu.
  Chưa đối chiếu trên MPLIS thật.
  (y) bản 0.9.12, 29/12/2026: Chuyển thuế dừng trước "Cập nhật phiếu chuyển" thì chạy lại từ đầu được: nút Lập phiếu chỉ mở hộp,
  MPLIS chưa có phiếu (nhật ký 24/12/2026); bước Lập phiếu vẫn tra phiếu đã có. Ngày cấp GCN dạng chữ '01/6/2023' đổi thành
  '01/06/2023' (nghi là lý do dừng ở thông tin chung, chưa có trace xác nhận). Chưa chạy trên MPLIS thật.
  (z) bản 0.9.13, 30/12/2026: đất NN nhận số phát hành GCN cũ một chữ cái (`S 000123`, `S000123`) và thừa dấu cách ở cột L;
  trước đó chỉ nhận đúng hai chữ cái nên báo BR-10. Chọn GCN trên MPLIS vẫn phải khớp đúng số. Chưa chạy trên MPLIS thật.
- [ ] 6.21 Đất nông nghiệp nhiều thửa và chuyển quyền một phần giấy (người dùng yêu cầu 23/12/2026, 2 video + file lô công ty,
  không đưa vào repo). Thiết kế `docs/superpowers/specs/2026-12-23-dat-nn-nhieu-thua-design.md`, kế hoạch
  `docs/superpowers/plans/2026-12-23-dat-nn-nhieu-thua.md`. Người dùng chốt: dòng không STT là thửa tiếp theo của hồ sơ trên;
  thửa có trong Excel chuyển cho công ty, thửa còn lại của GCN là của chủ cũ; "(tách từ thửa …)" chỉ là ghi chú, GCN đã ghi thửa
  mới; người dùng sửa cột V/W theo chữ MPLIS; mọi hồ sơ Đất NN tích "Thuế thu nhập cá nhân".
  ⚠ Trước khi xong: KHÔNG chạy thật sheet "một phần" bằng bản ≤ 0.8.2 (tool chạy "Chuyển quyền trọn giấy", chuyển luôn thửa của chủ cũ).
  - [x] (a) Gom dòng thành hồ sơ nhiều thửa, đọc "870 (tách từ thửa 777)" (Task 1)
  - [x] (b) Tab: chọn sheet, một dòng mỗi hồ sơ, ghi kết quả mọi dòng (Task 2)
  - [x] (c) Runner tự chọn trọn giấy / một phần giấy theo thửa của GCN (Task 3)
  - [x] (d) 👤 Lấy locator + lệnh chỉ đọc thửa của GCN (Task 4): `DangKyAjax/GetGiayChungNhanById`; chỗ chưa kiểm xem câu 37, 38
  - [x] (e) Trọn giấy nhiều thửa + tích TNCN (Task 5)
  - [x] (f) Một phần giấy: tác vụ, cây thửa, Bước 3, xóa/thêm người mua và thửa trên phiếu (Task 6)
  - [x] (g) Kiểm trên MPLIS ghi loại, tài liệu, bản 0.9.0 (Task 7)
  - [ ] (h) 🔒 Chạy thật 3 hồ sơ có người dùng ngồi xem (Task 8)

Câu hỏi mở của Giai đoạn 6 (đang làm theo video cho đến khi người dùng trả lời):
29. ~~Đất nông nghiệp V/W~~ Đã rõ 30/11/2026: người dùng sửa file (Copy of …), V = "Xã Mễ Sở", W = "Thuộc địa bàn xã Bình Minh". Cũ: 37/38 dòng: cột V là loại đất, W = "Xã Mễ Sở" (chỉ dòng 3 có V = "Xã Mễ Sở", W = "Thuộc địa bàn xã Bình Minh" như video). Đường/Đoạn đường điền gì? Tool đang chặn các dòng này (BR-11).
30. Giá đất đất nông nghiệp: video gõ 125000; tool lấy cột I ("125.000 đồng") chứ không lấy X (= 125). Đúng chưa?
31. Diện tích riêng (F) và thời hạn (J = 15/10/2063, MPLIS đang 15/10/2013): video không sửa, tool cũng không sửa. Có cần ghi đè theo Excel?
32. Người bán đất nông nghiệp có sẵn từ GCN cũ (số CMND 9 số); tool đối chiếu họ tên với cột B, lệch thì dừng. Dòng có 2 người (10 dòng) chưa có video.
33. Chung cư: quy trình "dưới 30 hồ sơ", người nộp là mã căn hộ (đổi 15/12/2026, trước là `lhp`), người ký GCN (Cài đặt) và bước Chuyển phân công làm như video. Video chung cư mở phiếu chuyển ở dòng nào (con trỏ ở dòng "Dự thảo giấy chứng nhận")? Tool mở dòng "Lập phiếu chuyển thuế điện tử".
34. Luồng cũ (Vinhomes, nhà riêng lẻ) có phải luồng Liền kề không? Đang giữ nguyên ở các màn Lô mới → Kết quả.
36. Dữ liệu đất nông nghiệp lệch MPLIS (6.7): dòng 4 diện tích 368/366, dòng 5 tên chủ GCN khác cột B (lệch tên đệm). Tool dừng các dòng này; sửa Excel hay MPLIS?
35. ~~Chung cư báo trùng số phát hành~~ Đã làm: hỏi số mới ngay như luồng cũ, bỏ qua thì Cần kiểm tra.
37. Đất NN một phần giấy (6.21, 23/12/2026): wizard "Chuyển quyền một phần giấy" chưa mở được ở chế độ chỉ đọc. Các khóa có dấu (*)
    trong `[luong]` (khung GCN Bước 1, nút thửa trong cây, "Danh sách tài sản chuyển quyền") đoán theo DOM wizard trọn giấy và video;
    nút của hộp "CẢNH BÁO TÀI SẢN ĐÃ ĐƯỢC ĐĂNG KÝ TRONG ĐƠN KHÁC": mã MPLIS ghi "Đồng ý", video hiện "TIẾP TỤC" (locator nhận cả hai).
    Chưa rõ: lúc mở Bước 1, cây GCN đã tích sẵn thửa nào (tool đọc trạng thái rồi tích/bỏ tích cho đúng); chữ thông báo sau Thêm/Xóa
    người mua, thửa, mục đích, vị trí (video chỉ thấy "Thành công"). Kiểm ở lần chạy 🔒 đầu tiên có người dùng ngồi xem.
38. Người mua thêm vào phiếu: "Loại đối tượng biến động" để trống như phiếu anh làm trong video (đọc phiếu 23/12/2026); danh sách
    MPLIS không có "Tổ chức", mục gần nhất là "Đối tượng nhận chuyển nhượng" (DT30). Có cần chọn DT30 không?

## Giai đoạn 7 — Giao diện 4 bước và đăng nhập bằng Chrome (15/12/2026)
- [x] 7.1 Giao diện theo bản thiết kế 4 bước cho cả ba loại hồ sơ (`docs/wireframe.md`)
- [x] 7.2 Tách Chuyển thuế khỏi Chạy thật ở Chung cư, Đất nông nghiệp; Chuyển thuế chỉ nhận hồ sơ Đã tạo
- [x] 7.3 Đăng nhập bằng Chrome trên máy, hồ sơ trình duyệt riêng; kiểm phiên ẩn lúc mở app; Edge dự phòng; một bản app một lúc
- [x] 7.4 Bản 0.7.0; tự kiểm bản cài trên Windows mở thử Chrome và Edge của máy
- [ ] 7.5 👤 Kiểm trên Windows và MPLIS thật: phiên có còn sau khi đóng Chrome không, máy chỉ có Edge, chạy ẩn
- [ ] 7.6 Liền kề, phiếu chuyển thuế, tab Chủ sử dụng: người bán cần Ngày cấp, Nơi cấp, Địa chỉ. 👤 Excel chưa có cột, lấy từ đâu?

## Sau (không làm khi chưa được yêu cầu)
- F15 tự khai báo cột khi mẫu Excel khác
- F16 `mplis/api_adapter.py` gọi thẳng request của nút Lưu — 🔒 chỉ khi đơn vị quản lý MPLIS đồng ý

---

## Câu hỏi mở (👤 trả lời ngay dưới mỗi câu)
1. Mỗi dòng Excel là một hồ sơ, hay các dòng cùng *Mã đầu vào* gộp thành một hồ sơ? (mặc định đang là mỗi dòng)
2. *Mã đầu vào* (vd H31.36-260316-0024) nhập vào ô nào trên form, hay là mã do MPLIS sinh?
3. Màn tra cứu tìm được theo tờ + thửa + CCCD không? Nếu không, khóa tìm trùng là gì?
4. STT 1 của file mẫu mất Mẫu nhà, Phân loại đường, Cán bộ XL do ô gộp: lấy ở dòng 9 hay để trống?
5. Thiếu Mã phát hành / Thời hạn: vẫn tạo hồ sơ (cảnh báo) hay chặn?
6. Mẫu nhà, Phân loại đường, Cán bộ XL có điền lên form Thêm mới nhanh không? (hiện chưa ánh xạ vào form)
7. Có môi trường MPLIS thử nghiệm để chạy thật ở Giai đoạn 3 không?
8. Tool làm đến đâu: hết phần A, hay đến hết wizard ở phần C? (tên selector người dùng đề xuất như `buoc1.menuThem.caNhan` gợi ý là đến hết C, chưa xác nhận)
9. Số GCN cũ (vd AA 08008381) không có trong Excel: lấy từ đâu?
10. Thửa 1133/tờ 2: Excel ghi Mã phát hành AA 11488897, mô tả luồng ghi AA 11488900. Số nào đúng, và tool lấy theo đâu?
11. Người ký, cấp VPĐK, người nộp hồ sơ: cố định cả lô hay đổi theo hồ sơ? Lấy từ đâu?
12. Popup "Giấy tờ tùy thân đã tồn tại": khi nào bấm Đồng ý, khi nào Bỏ qua?
13. ~~Hồ sơ một người có thể chỉ có cột Bà~~ Đã rõ: 1 người là cá nhân, 2 người là vợ chồng; chồng/vợ theo CCCD (BR-09).
15. Đăng nhập có captcha và mã Authenticator, phiên hết hạn nhanh: M1/`dang_nhap` (đang tính dùng keyring) phải đổi thành người tự đăng nhập, tool chờ. Phiên chạy cả lô dài có đủ không?
14. Dừng ở dự thảo GCN (phần D) để người kiểm tra, hay tool có việc gì ở bước này?
   - 10/11/2026: người dùng yêu cầu luồng phải đi tới màn "Dự thảo giấy chứng nhận" (video v1) cho cả cá nhân lẫn vợ chồng. Tool mở màn dự thảo sau Hoàn tất, **không** bấm "Lưu dự thảo"/"In giấy". 👤 Có cần tool bấm "Lưu dự thảo" không? → 10/11/2026 người dùng trả lời: "ấn tạo QR trước rồi in". Màn dự thảo là iframe `DonDangKy/InGiayChungNhan` (nạp ~5s), thanh công cụ có: Giấy 2024 (biểu tượng QR), Cấu hình (Mặc định/In Vin), Lưu dự thảo, In giấy. ❓ Chưa biết nút nào tạo QR, có phải chọn cấu hình 'In Vin', có bấm Lưu dự thảo không, và 'In giấy' in ra máy in hay PDF → cần người dùng làm mẫu một lần (có ghi thao tác). harvest/ đã xoá 10/11/2026 theo yêu cầu. → ĐÃ LÀM 10/11/2026 theo lượt người dùng làm mẫu (hồ sơ 9063): tool chọn khung QR → biểu tượng QR → Tạo QR mới → Lưu dự thảo → Đồng ý, không in. GCN đã có QR thì bấm Không (tạo mới làm QR cũ hết tra cứu được), giữ QR cũ rồi Lưu dự thảo — đã chạy thật nhánh này trên 9062, lưu thành công (MPLIS trả lời >60s nên chờ 3 phút). Chưa kiểm chứng bằng tool: nhánh tạo QR mới (chưa có QR) — hộp QR có tự đóng sau khi tạo không; kiểm ở lượt chạy thật kế tiếp. 'In biên nhận': người dùng trả lời 10/11/2026 là KHÔNG bấm — luồng tool kết thúc ở Lưu dự thảo.
16. Quy trình 1.012787 có 2 lựa chọn: `QD_1_012787_1` (đơn lẻ dưới 30 hồ sơ) và `QD_1_012787_2` (chủ đầu tư, từ 30 hồ sơ). Chọn theo số hồ sơ của lô hay cố định? **Đã chốt 08/11/2026:** mặc định dùng `_2` (từ 30 hồ sơ trở lên) đúng như video; các hồ sơ tạo trước 08/11/2026 22:40 dùng `_1`. Về sau cho người dùng chọn ở màn Cài đặt/Lô mới (F14).
18. Người nộp: danh mục MPLIS có nhiều bản ghi cá nhân cùng số giấy tờ (gặp ở STT 1 lô Đức Anh Đợt 27). **Đã chốt:** chọn bản ghi khớp họ tên và năm sinh; không duy nhất thì dừng.
28. Lô Đợt 27: cột số phát hành trong Excel là số GCN cũ, đã có trên MPLIS, nên mọi hồ sơ đều bị hỏi số mới. 20 hồ sơ Thành công đã Lưu GCN mới với số nhập tay dạng thử (`TEST0001`, `9912323`, `AA 12312312323`…), bảng đối chiếu ở trace ngày 09/11/2026; 6 hồ sơ (3766, 3767, 3483, 3689, 3488, 3294) không có trace để biết số. Các hồ sơ này cần sửa số phát hành trên MPLIS hay là dữ liệu thử? Số phát hành mới lấy từ đâu, theo dạng nào (ví dụ hai chữ cái và 8 chữ số) để tool kiểm tra trước khi nhận?
27. Lượt chạy 09/11/2026, 7 hồ sơ cá nhân (tờ 3, thửa 3312, 3364, 3399, 3766, 3767, 3483, 3689) dừng ở thao tác đầu của wizard, chưa ghi gì. Đã sửa locator `modal_ca_nhan`, form cá nhân chạy được trên MPLIS. Kết quả chạy lại: 3312 (`...009020`) dở ở Bước 3, đã ghi Bước 1–2, làm tay tiếp, không chạy lại; 3364 (`...009023`) qua Bước 3 đến GCN thì trùng số `AA 06296529`, làm tay tiếp với số mới. Chạy lại qua giao diện: 3766, 3767, 3483, 3689 Thành công đến Hoàn tất; 3399 (`...009028`) dừng ở GCN vì trùng số `AA 06296164`, làm tay tiếp với số mới.
26. Tờ 3/thửa 3785 (`1203112026009032`): mạng ngắt lúc wizard gọi `ValidateThongTinDangKyJson`, wizard đã nhập chủ và tài sản. Cần xem tay trên MPLIS, không chạy lại để tránh ghi lặp.
25. Tờ 3/thửa 3528 (`1203112026009026`): thửa có 2 GCN, tool dừng sau Lưu. Popup chọn GCN chỉ hiện ngay sau Lưu nên chạy lại không chọn được (đã thử 09/11/2026): chọn GCN và làm tiếp trên MPLIS bằng tay.
24. Hồ sơ một căn nằm trên 2 thửa ở 2 xã (dòng 7): làm tay trên MPLIS hay cần tool hỗ trợ? Nếu cần, Excel ghi thửa thứ hai ở đâu?
23. Lô Đức Anh Đợt 27, dòng 11 (tờ 3/thửa 3938): diện tích trên MPLIS 107.5, Excel 112. Tool dừng hồ sơ này. Số nào đúng?
    - Trả lời: để sau, tool tiếp tục dừng hồ sơ này cho đến khi người dùng kiểm tra xong.
22. Lô Đức Anh Đợt 27, 7 hồ sơ (tờ 3, thửa 3666, 3312, 3329, 3294, 3395, 3782, 3528): tra giấy tờ người nộp ra 2–10 bản ghi cá nhân trùng họ tên, năm sinh, số giấy tờ, chỉ khác mã nội bộ. Tool đang dừng các hồ sơ này. Khi làm tay chọn dòng nào? (Thửa 3528 có 10 bản ghi, trong đó có 3 giá trị `maSoDinhDanh` khác nhau.)
    - Trả lời: bổ sung cột "Người nộp" trong Excel, ghi họ tên của chính một người nhận. Đã làm ở 3.6, người dùng cần thêm cột vào file.
21. Lô Đức Anh Đợt 27, dòng 7: địa chỉ thửa ghi hai xã (Nghĩa Trụ + Như Quỳnh), cả hai đều có trong danh sách ĐVHC. Tool chặn theo BR-05 vì không xác định được xã, cần người dùng chọn xã đúng rồi sửa Excel. Dòng 7 là tờ 59/thửa 3904, chạy thử đã lỗi đúng ở bước chọn xã.
    - Trả lời: dòng 7 là xã Nghĩa Trụ. Tool giữ nguyên địa chỉ theo Excel, chọn xã đầu tiên khi địa chỉ nối nhiều xã bằng `+` và cảnh báo BR-05.
    - Bổ sung 09/11/2026: dòng 7 nằm trên 2 xã, gồm thửa 3904 tờ 59 và thửa 2149 tờ 3. Tool chưa hỗ trợ một hồ sơ nhiều thửa, Excel cũng chỉ ghi một thửa, nên hồ sơ này vẫn bị dừng (xem câu 24).
20. Lô Đức Anh Đợt 27: cột Mã phát hành của STT 3 (`AA 06296552`) trùng GCN cũ của thửa, không phải số phôi mới; MPLIS từ chối: "đã được cấp phát cho giấy chứng nhận khác" (`DangKyAjax/CheckExistThongTinGiayChungNhan`, 08/11/2026). Số phát hành GCN mới lấy từ đâu?
    - Trả lời 09/11/2026: cột Mã phát hành chính là số nhập vào hệ thống. Lần thử trước MPLIS từ chối số của STT 3, cần kiểm chứng ở task 3.1.
    - Kết quả 09/11/2026: số của dòng 9 cũng bị MPLIS báo đã cấp phát. Đã có 2/2 số thử bị báo như vậy; chưa chạy thật thêm hồ sơ nào cho đến khi rõ nguyên nhân.
    - Người dùng xác nhận 09/11/2026: `AA 06253064` là GCN cũ của thửa 3959, tức cột Mã phát hành của lô này chứa số GCN cũ. Chưa chạy thật tiếp cho đến khi có số phát hành mới của từng hồ sơ.
    - Trả lời 09/11/2026: vẫn điền số theo Excel; khi MPLIS báo trùng thì tool báo và cho điền số mới (task 4.12).
19. Cả hai video đều chọn quy trình biến thể "từ 30 hồ sơ trở lên" (`_2`), code đang để `_1`. Người nộp trong video không phải người nhận chuyển nhượng: **đã chốt** sau này tool cho người dùng điền (task 4.2). Video dùng tài khoản `ndanh.tnmt` cho cả tiếp nhận lẫn wizard.
17. Thửa: dùng "Thêm thửa đất" (nhập diện tích, địa chỉ) hay "Tìm thửa đất" (chọn thửa có sẵn)?

**Đã xác minh trên MPLIS thật (08/11/2026, không Lưu):** phải chọn Phường/Xã trước khi thêm thửa (Excel có tên xã trong cột Đường); chọn quy trình thêm một dòng vào bảng rồi ô chọn tự về trống; ô số thửa trong modal tìm không nhận `fill()` (1133 thành 3), phải gõ từng phím; nhiều modal có GUID trong id nên locator bắt theo phần đầu id; tìm thửa gọi `POST TaiSanAjax/AdvancedSearchThuaDat`. Ô số thửa có lúc mất chữ số ngay cả khi gõ từng phím (1133 thành 113): sau khi gõ phải kiểm tra giá trị, sai thì gõ lại, không đúng thì không tìm. Thửa 1133/tờ 2 đã có sẵn trên MPLIS (75 m²). Dữ liệu thử dùng số phát hành dạng `Test01` (người dùng chốt 08/11/2026), chưa kiểm tra ô này có nhận giá trị ngoài danh sách gợi ý không. Dữ liệu thử phải chưa có trong CSDL. `Lưu` của modal Thêm thửa gọi `POST DangKyAjax/KiemTraNganChanThua` trước; ô diện tích tự đổi thành `75 m²`; đặt giá trị ô số thửa bằng script (rồi kiểm tra tham số gửi đi) ổn định hơn gõ phím. Nút `#btnSaveDKHoSo` → hộp "Xác nhận thêm mới hồ sơ" → `POST DangKyAjax/TiepNhanHoSo` → trang chuyển sang `/dc/TiepNhanHoSo/CapNhatHoSo`, phản hồi có `tiepNhanHoSoId`, `soBienNhan`, `processId`. Sau khi lưu, `#btnSaveDKHoSo` giữ nguyên id nhưng đổi thành "Cập nhật hồ sơ": tool phải kiểm tra chữ trên nút. `a#btnXuLyHoSo` mở `#modalQuyTrinhXuLy`. Hồ sơ không có GCN chỉ có một tác vụ "Xử lý hồ sơ", không có popup chọn GCN cũ và tác vụ chuyển quyền, nên wizard cần thửa đã có GCN.

**Hồ sơ thử đã tạo trên MPLIS thật, cần dọn khi xong:** số biên nhận `1203112026008995` (id 594769), thửa 99901/tờ 999, xã Nghĩa Trụ, tạo 08/11/2026 21:26.

**Hồ sơ thật lô Đức Anh Đợt 27, STT 3 (thửa 3387/tờ 3), 08/11/2026:** số biên nhận `1203112026009004`, quy trình `_2`, đã Lưu, gắn GCN, chuyển cho chính `ltmung.nnmt` (bước 3 Thụ lý). Popup GCN tự đóng sau khi gắn. Đã chạy hết wizard và Hoàn tất ngày 08/11/2026 với GCN số giả `TEST01` (đã ghi vào kho số phát hành qua `AddTinhTrangSoPhatHanh`), cần đơn vị sửa hoặc hủy. Lệnh các bước: `BienDongAjax/XuLyDuLieuChuyenQuyenTronGiayBuoc1..4`. **Quy trình `_2` cho phép `ltmung.nnmt` nhận bước Thụ lý, sau đó bảng có đủ 7 tác vụ và mở được wizard** (`_1` thì không). Wizard Bước 1: `#btnThemChuSuDung` (lấy phần tử đang hiện) → menu Cá nhân/Vợ chồng/... → `mdlChiTietChuSuDung-<GUID>` → nút cộng ở khối chồng/vợ → `mdlCaNhanChiTiet-<GUID>` (`hoTen`, `namSinh`, `gioiTinh`, `soGiayTo`, `diaChiChiTiet`). Ô `namSinh` không nhận `fill()`.

**Hồ sơ thật lô Đức Anh Đợt 27, STT 2 (thửa 3485/tờ 3), 08/11/2026:** số biên nhận `1203112026009003`, đã Lưu, gắn GCN và chuyển `ndanh.tnmt` (bước 3 Thụ lý) lúc 22:38, tạo bằng quy trình `_1`. Chạy lại từ mốc dở: Runner cần mở đúng hồ sơ trước khi đi tiếp (`CapNhatHoSo?id=<GUID>`), tool chưa có bước này.

**Hồ sơ thật STT 2 đã tiếp nhận trên MPLIS (08/11/2026):** số biên nhận `1203112026008996`, id 594773, thửa 3549/tờ 3. Thửa có GCN thì sau khi lưu hiện `#mdlDanhSachGiayChungNhan`, số GCN cũ đọc được ngay trong popup này, không cần có trong Excel. Tìm người nộp theo số giấy tờ gọi `POST ChuSoHuuAjax/AdvancedSearchCaNhan`. Câu hỏi 9 đã có hướng trả lời nếu thửa chỉ có một GCN. Chọn GCN: bấm `td.select-checkbox` (bấm lần hai sẽ bỏ chọn, kiểm tra lớp `selected`) → `a` "Chọn" (không phải thẻ button) → `POST DangKyAjax/KiemTraNganChanThanhPhanHoSoTruocBienDongByGCNIds` → `POST DangKyAjax/AddGiayChungNhanVaoThanhPhanHoSo` → hộp "Cập nhật thành phần hồ sơ thành công". Đã chọn GCN `AA 09649603` cho hồ sơ này. Quy trình có 6 bước: 1 Tiếp nhận, 2 Phân công, 3 Thụ lý, 4 Lãnh đạo ký duyệt, 5 Lưu trữ, 6 Trả kết quả. `Chuyển phân công` mở `modalSelectUser-<GUID>`; cột Cán bộ XL trong Excel chỉ có tên ngắn ("Đức Anh"), trong danh sách là `ndanh.tnmt`, và ô lọc gõ tiếng Việt có dấu không ra kết quả nên tool cần tự so khớp trên bảng. Nút `#btnExecuteCommand` chỉ hiện sau khi tick "Đã xử lý" (`POST DangKyAjax/UpdateTacVuDaXuLy`). Chuyển việc: `POST WorkflowAjax/executeCommand`, xong trang về form tiếp nhận trống. Hồ sơ `1203112026008996` đã chuyển cho `ndanh.tnmt` (bước 3 Thụ lý) lúc 21:43 ngày 08/11/2026; wizard chuyển quyền phải làm bằng tài khoản có quyền bước 3.
