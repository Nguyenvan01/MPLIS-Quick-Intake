# Wireframe M1–M8

> **Từ 15/12/2026 giao diện theo bản thiết kế 4 bước:**
> - Tiếp nhận hồ sơ: thanh 4 bước (Nạp file Excel, Chạy thử, Chạy thật, Chuyển thuế), thẻ chọn loại hồ sơ, vùng thả file, bảng
>   "Hồ sơ trong file" lọc Tất cả / Cần xử lý, khung "Lần chạy này" có người xử lý và **một nút chính là việc tiếp theo**.
> - Nhãn dòng: Hợp lệ, Cần sửa, Chạy thử đạt, Chạy thử lỗi, Đã tạo, Chưa tạo được, Cần kiểm tra, Đã chuyển thuế, Chưa chuyển thuế.
>   Dòng Cần sửa bị bỏ qua ở mọi bước sau.
> - M1: trạng thái đăng nhập và nút Đăng nhập ở cuối thanh bên. Lịch sử ghi cả ba loại hồ sơ.
>
> Phần dưới giữ để tra cứu quy tắc nghiệp vụ của các màn cũ.

Bản vẽ: https://claude.ai/artifact/QndsfoDxPfkD8YEqkD5LN8 (bấm Play để click qua thanh điều hướng).
Luồng chính: M2 Lô mới → M3 Kiểm tra → M4 Danh mục → M5 Chạy → M6 Kết quả. Thanh bên trái cố định.

> **Từ 02/12/2026, M2–M6 không còn là màn riêng.** Chúng gộp vào tab **Nhà ở liền kề** của màn Tiếp nhận hồ sơ (3 tab:
> Nhà ở liền kề, Chung cư, Đất nông nghiệp): thả file → bảng hồ sơ có lỗi → Chạy thử / Chạy thật. Thanh bên chỉ còn
> Tiếp nhận hồ sơ, Lịch sử, Cài đặt. Chi tiết và số phận từng chức năng cũ: `docs/superpowers/specs/2026-12-02-tab-lien-ke-design.md`.
> Bảng dưới giữ để tra cứu quy tắc nghiệp vụ của từng phần.

| Mã | Màn hình | Thành phần | Hành động / quy tắc |
| --- | --- | --- | --- |
| M1 | Đăng nhập (không làm màn riêng: người dùng tự đăng nhập trong cửa sổ Chromium, tool không lưu mật khẩu) | Địa chỉ MPLIS, tài khoản, mật khẩu, "Nhớ mật khẩu" | Đăng nhập → M2. Có mã xác thực: để người dùng nhập trong cửa sổ Chromium |
| M2 | Lô mới | Vùng kéo thả, thẻ file (số cột nhận diện, số dòng, cảnh báo cấu trúc), chọn sheet, dòng tiêu đề, chế độ gộp, bảng lô gần đây | "Kiểm tra dữ liệu →" |
| M3 | Kiểm tra dữ liệu | Băng cảnh báo cấu trúc (BR-08), 3 ô số Hợp lệ/Lỗi/Cảnh báo, bảng hồ sơ (STT, dòng, tờ/thửa, người nhận, CCCD↔năm sinh, kiểm tra), panel xem trước | Lỗi chặn > 0 thì không sang bước sau. "Tải lại file" |
| M4 | Ánh xạ danh mục | Bảng: trường, giá trị Excel, số hồ sơ, ô chọn giá trị MPLIS, trạng thái | Còn "Chưa ánh xạ" thì chặn chạy thật. Lưu vào `danh_muc.toml` của người dùng |
| M5 | Chạy | Chọn Chạy thử/Chạy thật, thanh tiến độ, bảng bước hiện tại từng hồ sơ, nhật ký, ảnh form | Chạy thật hỏi xác nhận. "Dừng sau hồ sơ này" |
| M6 | Kết quả | 4 ô số Thành công/Đã có sẵn/Cần kiểm tra/Lỗi, bảng có mã hồ sơ và ghi chú | Xuất Excel kết quả, mở thư mục log/trace, Ảnh, So sánh, Chạy lại |
| M7 | Lịch sử | Ô tìm (file, tờ/thửa, CCCD), bảng lô | Mở → M6, Chạy tiếp → M5 |
| M8 | Cài đặt | Kết nối (URL, timeout, làm chậm), Hồ sơ (gộp, cho chạy khi còn cảnh báo, tìm trùng), Trình duyệt (Chromium ẩn, xóa mật khẩu, xóa phiên), Dữ liệu & phiên bản | Tự lưu |

Màu trạng thái: Thành công xanh lá, Đã có sẵn xanh dương, Cần kiểm tra cam, Lỗi đỏ, Chạy thử xanh dương nhạt;
luôn kèm chữ, không chỉ dựa vào màu.
