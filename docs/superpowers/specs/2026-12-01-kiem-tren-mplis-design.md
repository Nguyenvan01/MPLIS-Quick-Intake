# Thiết kế: nút "Kiểm trên MPLIS" — đối chiếu file Excel với MPLIS trước khi chạy

Ngày: 01/12/2026. Trạng thái: chờ người dùng duyệt.

## 1. Ý định và lý do

Việc tốn công nhất khi chạy một lô thật là **sửa file Excel**: người dùng tra từng thửa trên MPLIS rồi chép giá trị đúng vào Excel.
Tool chỉ phát hiện chỗ lệch khi chạy tới dòng đó và dừng, nên phải sửa – chạy – gặp dòng hỏng tiếp – sửa lại nhiều vòng.
Lượt chạy thử 01/12/2026: 16/52 dòng dừng vì dữ liệu (số phát hành đã cấp, diện tích lệch, tên chủ GCN khác cột B).

Người dùng xác nhận:
- Với diện tích và tên chủ GCN, **MPLIS là bên đúng**; hiện họ tra MPLIS rồi sửa Excel bằng tay.
- **Lệch nhỏ thì lấy theo MPLIS; lệch lớn thì không tự sửa, đánh dấu để người dùng xem** (lệch lớn có thể là sai số thửa hoặc sai người).
- Kết quả là **một file Excel mới** cạnh file gốc; file gốc giữ nguyên.

## 2. Mục tiêu, không làm, không được làm

Mục tiêu
- Trong mỗi tab của màn "Luồng chuyển nhượng" (Chung cư, Đất nông nghiệp) có nút **Kiểm trên MPLIS**: tra MPLIS cho mọi dòng của file
  đã nạp, sửa lệch nhỏ theo MPLIS, đánh dấu lệch lớn, ghi `<tên file>_da_kiem.xlsx` cạnh file gốc.
- Người dùng mở file mới, xem các dòng đánh dấu, rồi nạp file đó để chạy như bình thường.

Không làm (lần này)
- Tab Liền kề (luồng cũ Lô mới → Kết quả) không có nút này.
- Không có lệnh dòng lệnh (CLI) riêng.
- Không tự sửa số phát hành, số phiếu chuyển (số phiếu đã được tự lấy lúc chạy, bản 0.4.1).

Không được làm (làm vậy là hỏng dù "chạy được")
- **Không ghi gì lên MPLIS.** Chỉ lệnh đọc.
- **Không sửa file Excel gốc.**
- **Không tự sửa lệch lớn** (khác họ/tên, diện tích chênh nhiều, GCN khác).
- Không đổi cách chạy hiện tại: các lớp kiểm khi chạy (diện tích, người nộp, chống trùng) giữ nguyên.

## 3. Ràng buộc

- Kiến trúc `app → core → domain / mplis → infra` (CLAUDE.md). So khớp là hàm thuần trong `domain/`, không biết Playwright.
- Mọi lệnh MPLIS là lệnh đọc mà chính trang MPLIS gọi; đi qua `PlaywrightMplis._goi_form`/`_doc_cho` (tự gọi lại khi 429 hoặc `Faulted`).
- Không ghi CCCD đầy đủ ra log (`che_so_trong_chu`). File Excel kết quả nằm cạnh file gốc của người dùng, không vào repo.
- Test không cần mạng: logic so khớp và ghi file test bằng dữ liệu giả; phần web test bằng MPLIS giả (`tests/e2e`).
- Không thêm thư viện mới (dùng openpyxl có sẵn).

## 4. Các cách làm đã cân nhắc

| Cách | Mô tả | Được | Mất |
|---|---|---|---|
| **A. Nút "Kiểm trên MPLIS" (đã chọn)** | Tra MPLIS bằng lệnh đọc từng dòng → so khớp → ghi file mới | Nhanh (2–4 lệnh/dòng, 38 dòng ~1–3 phút), tách khỏi lúc chạy, test được | Thêm một bước người dùng phải bấm |
| B. Gộp vào Chạy thử | Mở form từng dòng, lệch nhỏ thì điền theo MPLIS, cuối lượt ghi file | Dùng đúng dữ liệu form hiện | Chậm (13 phút/38 dòng), dừng giữa chừng thì file nửa vời |
| C. Chỉ lệnh dòng lệnh | Như A nhưng không nút | Ít code nhất | Người dùng dùng app giao diện |

Người dùng chọn **A** (01/12/2026). Đã loại: tự sửa ngầm lúc chạy thật (trái với "đánh dấu để xem" và "Excel là gốc").

## 5. Những gì đã quyết

### 5.1 Dữ liệu tra trên MPLIS (đều chỉ đọc, đã thử trên MPLIS thật)
- **Diện tích thửa**: `TaiSanAjax/AdvancedSearchThuaDat` theo xã + tờ + thửa (đang dùng ở `kiem_thua`); trường `dienTich`.
- **Chủ và số phát hành GCN cũ**: `DangKyAjax/AdvancedSearchGiayChungNhan` theo xã + tờ + thửa (`tham_so_tim_gcn`); lấy GCN hiện hành
  (`isLastest`, như `chon_gcn_hien_hanh`); trường `hoTenChu` (tên chủ) và `soPhatHanh`. Đã xác nhận các trường có trong phản hồi thật.
- **Số phát hành mới đã cấp** (chung cư): lệnh kiểm số đang dùng (`so_da_cap`).
- **Đã có hồ sơ**: hồ sơ chưa trả trên thửa (đất NN, `ho_so_chua_tra`); Mã hồ sơ đã nằm trên phiếu chuyển của hồ sơ chưa trả
  (chung cư, `ma_ho_so_da_lap_phieu`, tra một lần cho cả file).

### 5.2 Quy tắc so khớp (đề xuất của Claude, người dùng đồng ý)
| Trường | Lệch nhỏ → sửa theo MPLIS | Lệch lớn → CẦN XEM |
|---|---|---|
| Diện tích (đất NN, cột F) | chênh ≤ 2% so với MPLIS | chênh > 2% |
| Tên người chuyển (đất NN, cột B) so với chủ GCN | cùng số người; từng cặp cùng họ (từ đầu) và cùng tên (từ cuối), chỉ khác tên đệm | khác số người, khác họ hoặc khác tên |
| Số phát hành GCN mới (chung cư, cột Z) | — | MPLIS báo đã cấp |
| Thửa không có trên MPLIS / không có GCN hiện hành / nhiều GCN hiện hành | — | CẦN XEM |
| Đã có hồ sơ (hai lớp chống trùng ở 5.1) | — | CẦN XEM |

So tên dùng `chuan_ten` có sẵn (bỏ khác biệt hoa thường, khoảng trắng, dạng dấu).
Sửa tên: chỉ thay phần họ tên trong ô cột B, giữ nguyên phần còn lại ("Hộ ông …, CCCD số: … và bà …").

Chốt sau khi rà (Claude quyết, 01/12/2026):
- **Chung cư chỉ kiểm số phát hành cột Z và chống trùng (Mã hồ sơ trên phiếu chuyển)**; không tra thửa/GCN (thửa J/K là thửa chung của tòa nhà).
  Các dòng "thửa không có / GCN" ở bảng trên chỉ áp cho đất nông nghiệp.
- **Số phát hành GCN cũ ở cột L khác `soPhatHanh` của GCN hiện hành trên MPLIS → CẦN XEM** (có thể sai thửa/GCN), không sửa tên.
- **Dòng có bất kỳ lệch lớn nào thì không sửa gì**, kể cả lệch nhỏ: chỉ đánh dấu, ghi giá trị MPLIS của lệch nhỏ vào lý do
  (lệch lớn có thể là sai thửa; sửa lệch nhỏ sẽ che mất dấu hiệu đó).
- **Dòng tool đã chạy** (trạng thái trong file trạng thái của tool): xong → `Đã chạy xong (hồ sơ <số>)`; đã Lưu nhưng dở →
  `Đang dở trên MPLIS (hồ sơ <số>)`; không tra MPLIS cho các dòng này (hồ sơ của chính tool sẽ làm chống trùng báo "đã có hồ sơ").

### 5.3 File kết quả
- Tên `<tên file gốc>_da_kiem.xlsx`, cạnh file gốc; chép nguyên workbook (giữ định dạng), chỉ đổi các ô cần sửa.
- Ô đã sửa: nền vàng, kèm ghi chú ô (comment) "Cũ: <giá trị Excel> · theo MPLIS".
- Thêm cột cuối **"Kiểm trên MPLIS"** cho mỗi dòng dữ liệu: `Khớp` · `Đã sửa theo MPLIS: <trường>` · `CẦN XEM: <lý do>`
  · `Đã chạy xong (hồ sơ <số>)` · `Đang dở trên MPLIS (hồ sơ <số>)`.
  Dòng CẦN XEM tô nền đỏ nhạt cả ô trạng thái.
- Dòng đã bị chặn khi đọc Excel (BR-01…BR-11) không tra MPLIS; trạng thái `Bị chặn từ Excel: <lý do>`.
- File đang mở trong Excel (không ghi được) → báo "đóng file rồi bấm lại", như nút Xuất Excel hiện có.

### 5.4 Giao diện
- Nút **Kiểm trên MPLIS** trong mỗi tab Chung cư / Đất nông nghiệp, bật khi đã nạp file và không có lượt chạy nào.
- Bấm → chạy nền (luồng riêng như `LuongWorker`), mở Chromium nếu chưa mở, chờ đăng nhập như lúc chạy; thanh tiến độ "x/y dòng".
  Khoá các nút chạy/chọn file trong lúc kiểm (dùng cờ `dang_chay` hiện có).
- Xong: hộp báo tóm tắt (`N khớp · M đã sửa · K cần xem`) với hai nút **Nạp file đã kiểm** (nạp ngay `_da_kiem.xlsx` vào tab) và **Mở thư mục**.

## 6. Để người làm tự quyết

- Tên hàm, tên lớp, chia file cụ thể; cách gom lệnh để ít bị 429.
- Hình thức hiển thị tiến độ chi tiết.
- Cách tách nhiều tên chủ trong `hoTenChu` (cần xem dạng thật của trường này khi có nhiều chủ; nếu không chắc tách đúng thì coi là CẦN XEM, không đoán).
