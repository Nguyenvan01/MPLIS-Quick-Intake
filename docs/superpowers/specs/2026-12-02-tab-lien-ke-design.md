# Thiết kế: 3 tab "thả file là chạy" — đưa luồng Nhà ở liền kề vào tab, bỏ 5 bước của lô

Ngày: 02/12/2026. Trạng thái: đã duyệt (02/12/2026).

## 1. Ý định và lý do

Người dùng thấy giao diện thừa thao tác. Luồng Nhà ở liền kề (luồng cũ) bắt đi 5 màn: Lô mới → Kiểm tra dữ liệu → Ánh xạ danh
mục → Chạy → Kết quả. Trong khi đó Chung cư và Đất nông nghiệp đã gần như "thả file rồi chạy" trong màn Luồng chuyển nhượng.

Người dùng chốt (02/12/2026):
- **Giữ 3 tab**: Nhà ở liền kề, Chung cư, Đất nông nghiệp.
- Trong tab nào cũng vậy: **thả (import) file Excel vào là chạy thử hoặc chạy thật được ngay**.
- **Giảm thao tác thừa**: bỏ nhóm "Các bước của lô".
- Giữa các lô liền kề **chỉ đổi Người xử lý**; Sheet, Chế độ gộp, Quy trình 1.012787 để mặc định.
- Chọn **cách A**: đưa luồng liền kề hiện có vào tab, chỉ làm lại giao diện; phần chạy (Runner, ghi lên MPLIS) giữ nguyên.

## 2. Mục tiêu, không làm, không được làm

Mục tiêu
- Màn chính là màn 3 tab. Ở mỗi tab: thả file / Chọn file → bảng hồ sơ (lỗi hiện ngay trong bảng) → nút **Chạy thử** và
  **Chạy thật** → kết quả cập nhật ngay trong bảng → Xuất Excel kết quả.
- Tab Nhà ở liền kề chạy luồng cũ (tra trùng, tiếp nhận, chọn GCN, chuyển cán bộ, chuyển quyền tới Hoàn tất, dự thảo GCN) y như hiện nay.
- Thanh bên trái chỉ còn: **Tiếp nhận hồ sơ** (màn 3 tab), **Lịch sử**, **Cài đặt**.

Không làm (lần này)
- Không thêm "Kiểm trên MPLIS" cho tab liền kề.
- Không thêm bước phiếu chuyển thuế cho liền kề (chờ video/hồ sơ mẫu).
- Không giữ ô "Chạy tối đa N hồ sơ", khung nhật ký, khung xem ảnh lớn của màn Chạy cũ.
- Không đổi lệnh dòng lệnh (CLI).

Không được làm
- **Không đổi phần ghi lên MPLIS của luồng liền kề**: `core/runner.py`, `mplis/ui_adapter.py`, `mplis/pages/*`, mẫu Excel liền kề.
- Không làm mất trạng thái hồ sơ đã chạy (`trang_thai.sqlite3`), lịch sử lô cũ, danh mục đã ánh xạ (`danh_muc.toml`).
- Không bỏ lặng lẽ một khả năng đang dùng: mọi chức năng của 5 màn cũ phải nằm ở bảng 5.3 (giữ ở đâu, hoặc bỏ).
- Chạy thật vẫn phải hỏi xác nhận trước khi ghi lên MPLIS; còn giá trị chưa ánh xạ danh mục thì không chạy thật được (như cũ).

## 3. Ràng buộc

- Kiến trúc `app → core → domain / mplis → infra` (CLAUDE.md); thay đổi chỉ ở `app/` (và test).
- Dùng lại thành phần sẵn có: `TabLuong` (khung file kéo thả, chip lọc, ô tìm, thanh tiến độ, nút Dừng), `Worker` (luồng cũ),
  `LuongWorker`, `hop_xac_nhan`, `hop_nhap` (hỏi số phát hành mới), bảng ánh xạ của `ManDanhMuc`.
- Cấu hình mặc định đã có trong `Settings`: `che_do_gom`, `quy_trinh`, `ds_can_bo`, `danh_ba_can_bo`.
- Test không cần mạng (FakeMplis, FakeLuong; Qt offscreen).

## 4. Các cách làm đã cân nhắc

| Cách | Mô tả | Được | Mất |
|---|---|---|---|
| **A (đã chọn)** | Tab Liền kề bọc luồng cũ (nap_lo + Runner/Worker); bỏ 5 màn; Lịch sử mở vào tab | Phần ghi MPLIS không đổi, rủi ro thấp | Vài tính năng phụ của màn cũ phải chọn giữ/bỏ |
| B | Viết lại liền kề thành luồng cấu hình (config/luong) như hai luồng mới | 3 tab đồng nhất hoàn toàn | Viết lại + nghiệm thu lại trên MPLIS thật, chưa có file thật; rủi ro cao |
| C | Giữ 5 màn, ẩn đi, thêm đường tắt | Ít code nhất | Hai cách song song, vẫn rối |

## 5. Những gì đã quyết

### 5.1 Bố cục (Claude đề xuất, người dùng đồng ý hướng)

```
[ Nhà ở liền kề | Chung cư | Đất nông nghiệp ]
┌──────────────────────────────────────────────────────────┐
│ 📄 file.xlsx · 30 dòng · 2 dòng lỗi        [Chọn file khác] │
│ Người nhận/xử lý: [ndanh.tnmt ▾]                           │
│ [Kiểm trên MPLIS]*   [Chạy thử]   [Chạy thật]              │
├──────────────────────────────────────────────────────────┤
│ chip lọc · ô tìm                                           │
│ Dòng | Hồ sơ | Trạng thái | Mã hồ sơ | Ghi chú             │
└──────────────────────────────────────────────────────────┘
        tóm tắt · [Xuất Excel kết quả] [Dừng sau dòng này]
```
*chỉ ở Chung cư và Đất nông nghiệp.

- Thứ tự và tên tab theo lời người dùng: **Nhà ở liền kề, Chung cư, Đất nông nghiệp** (Claude quyết; hiện là "Chung cư | Liền kề | Đất nông nghiệp").
- **Hai nút Chạy thử / Chạy thật** thay cho chọn chế độ + "Bắt đầu" ở cả 3 tab. Chạy thật vẫn hỏi xác nhận (hộp hiện có).
- Thanh bên: bỏ nhóm "CÁC BƯỚC CỦA LÔ" và 5 mục; còn Tiếp nhận hồ sơ, Lịch sử, Cài đặt. App mở vào màn 3 tab.

### 5.2 Tab Nhà ở liền kề
- Thả/chọn file → đọc bằng luồng cũ với **mặc định**: Chế độ gộp = `Settings.che_do_gom`, Quy trình = `Settings.quy_trinh`,
  Sheet = sheet mặc định như màn Lô mới đang chọn khi mở file. Không còn ô chọn Sheet/Chế độ gộp/Quy trình trên tab;
  chỉnh trong Cài đặt nếu cần (thêm Chế độ gộp và Quy trình vào màn Cài đặt nếu chưa có).
- Ô **Người xử lý tác vụ tiếp theo** giữ như màn Lô mới (danh bạ lấy từ MPLIS, gõ để lọc, nhớ người dùng gần đây).
- Lỗi chặn (BR) hiện ngay trong bảng ở cột Trạng thái/Ghi chú. **Điều kiện chạy giữ như cũ** (Claude quyết sau rà, 02/12/2026):
  lô còn bất kỳ lỗi chặn nào (`Lo.co_loi`, kể cả lỗi cấp file và giá trị chưa ánh xạ) thì **cả Chạy thử lẫn Chạy thật đều khoá**,
  kèm lý do; còn cảnh báo mà `Settings.cho_chay_khi_canh_bao` tắt thì cũng khoá cả lô. Lý do: ở chế độ gộp, chạy bỏ qua từng dòng
  lỗi có thể lưu một hồ sơ thiếu dòng lên MPLIS.
- **Ánh xạ danh mục chỉ khi cần**: nếu còn giá trị Excel chưa khớp danh mục MPLIS → dải báo trong tab "N giá trị chưa ánh xạ" +
  nút **Ánh xạ…** mở hộp thoại chứa bảng ánh xạ hiện có; lưu vào `danh_muc.toml` và nạp lại lô như cũ.
- **Chế độ gộp và sheet**: file đã có lô trong Lịch sử thì dùng lại chế độ gộp và sheet của lô gần nhất đó (khoá hồ sơ phụ thuộc
  chế độ gộp; đổi chế độ làm mất trạng thái các dòng đã chạy). File mới thì dùng mặc định trong Cài đặt.
- **Chạy lại** (menu chuột phải, chọn được nhiều dòng): như nút "Chạy lại hồ sơ đã chọn" cũ — chỉ dòng Lỗi/Cần kiểm tra chưa có mã
  hồ sơ được đặt lại, buộc tra trùng (`da_reset`); tab hiện dải "Lần chạy tới chỉ chạy lại N hồ sơ" (có nút bỏ), và lần bấm
  Chạy thử/Chạy thật kế tiếp chỉ chạy các hồ sơ đó (`Phien.can_chay`).
- Chạy: dùng `Worker` hiện có; hộp hỏi số phát hành mới, Dừng sau hồ sơ này, thanh tiến độ, dải "CHẠY THẬT", chặn đóng app như cũ.

### 5.3 Số phận các chức năng của 5 màn cũ
| Chức năng cũ | Sau thay đổi |
|---|---|
| Chọn file, kéo thả, Tải file mẫu | Khung file của tab Liền kề (giữ nút Tải file mẫu) |
| Chọn Sheet, Chế độ gộp, Quy trình | Mặc định trong Cài đặt |
| Người xử lý tác vụ tiếp theo | Ô trên tab Liền kề |
| Lô gần đây (màn Lô mới) | Bỏ; dùng màn Lịch sử |
| Kiểm tra dữ liệu (thẻ Hợp lệ/Lỗi/Cảnh báo, xem trước) | Lỗi/cảnh báo trong bảng + chip lọc |
| Ánh xạ danh mục | Hộp thoại, chỉ hiện khi cần |
| Chạy thử/thật, Dừng, tiến độ, hỏi số phát hành | Trên tab |
| Chạy tối đa N hồ sơ, nhật ký, xem ảnh lớn | **Bỏ** (ảnh form mở qua menu chuột phải của dòng) |
| Kết quả: chip lọc, tìm, Xuất Excel | Trên tab |
| Kết quả: chọn dòng → Chạy lại; chép mã; mở ảnh/trace | Menu chuột phải trên dòng của tab |
| Thư mục log / trace | Cài đặt → Mở thư mục dữ liệu (đã có) |
| Lịch sử: Mở kết quả / Chạy tiếp lô này / Tạo lô mới | Mở lô vào tab Liền kề (nạp file, trạng thái từ file trạng thái); Tạo lô mới = tab Liền kề trống |

### 5.4 Hai tab Chung cư, Đất nông nghiệp
- Chỉ đổi phần nút: bỏ radio Chạy thử/Chạy thật + "Bắt đầu", thay bằng hai nút; giữ nút Kiểm trên MPLIS, người nhận Thụ lý.

## 6. Để người làm tự quyết
- Tên lớp/file (vd tách `app/tab_lien_ke.py`), cách dùng lại bảng ánh xạ trong hộp thoại, cách chia sẻ code với `TabLuong`.
- Xoá hẳn hay giữ lại lớp màn cũ không còn dùng (ưu tiên xoá, kèm test tương đương cho hành vi còn giữ).
- Cột của bảng liền kề (một dòng = một hồ sơ sau khi gộp).
