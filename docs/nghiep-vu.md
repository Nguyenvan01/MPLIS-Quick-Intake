# Nghiệp vụ

Hồ sơ đi qua bốn bên: chủ đầu tư lập danh sách người mua → Văn phòng đăng ký đất đai tỉnh Hưng Yên ra
Phiếu chuyển kèm danh sách Excel → cán bộ tiếp nhận dùng tool tạo hồ sơ trên MPLIS → cán bộ xử lý
(cột *Cán bộ XL*) làm tiếp.

```mermaid
flowchart TD
  A[Chủ đầu tư lập danh sách] --> B[VPĐKĐĐ ra phiếu chuyển]
  B --> C[Cán bộ nạp file vào tool]
  C --> D[Kiểm tra, ánh xạ danh mục]
  D --> E{Có lỗi chặn?}
  E -- có --> F[Sửa Excel, nạp lại]
  E -- không --> G{Đã có trên MPLIS?}
  G -- có --> H[Ghi mã hồ sơ có sẵn]
  G -- không --> I[Thêm mới nhanh, bấm Lưu]
  I --> J[Tra cứu lại, so khớp]
  J --> K[Excel kết quả có mã hồ sơ]
  H --> K
  K --> L[Cán bộ XL xử lý tiếp]
```

## Dữ liệu một dòng phiếu chuyển

Dòng tiêu đề là dòng có ô `STT` (file mẫu: dòng 5), nhóm Ông/Bà ở dòng trên. Tool tìm cột **theo tên**.

| Nhóm | Cột Excel | Bắt buộc | Ghi chú |
| --- | --- | --- | --- |
| Bên chuyển nhượng | F1, F2, F3 | — | Vd: công ty chủ đầu tư |
| Căn cứ | Xác nhận Vinhomes | — | Số phụ lục, ngày |
| Người nhận – Ông | Họ và tên, Năm sinh, CCCD, Địa chỉ | Ông hoặc Bà | CCCD dạng chữ, 12 số |
| Người nhận – Bà | Họ và tên, Năm sinh, CCCD, Địa chỉ | Ông hoặc Bà | |
| Thửa đất | Thửa đất, Số tờ, Diện tích (m2), Mã phát hành, Thời hạn sử dụng đất, Đường | Tờ, thửa | Dấu phẩy thập phân. Đường là địa chỉ tài sản đầy đủ (tên căn, khu, xã, tỉnh): ghi nguyên cho nhà; địa chỉ thửa trên GCN chỉ lấy phần "xã/phường … trở đi" (trùng địa chỉ tài sản thì MPLIS không in địa chỉ tài sản). Đoạn trống ", ," tự bỏ |
| Nhà ở | Loại nhà, Cấp nhà, DT xây dựng, DT sàn, Số tầng, Năm hoàn công, Kết cấu | — | "5 tầng" → 5, điền vào ô Số tầng của nhà. DT xây dựng → ô Diện tích xây dựng; DT sàn → ô Diện tích sàn và ô Diện tích sử dụng (người dùng chốt 28/12/2026) |
| Xử lý | Mẫu nhà, Phân loại đường, Cán bộ XL, Mã đầu vào | Mã đầu vào | |

## Quy tắc nghiệp vụ

Chuẩn chung: Excel là nguồn gốc, tool chỉ chặn khi không thể nhập (xem mục "Chuẩn chung của tool" trong `plan.md`).

| Mã | Quy tắc | Mức | Code |
| --- | --- | --- | --- |
| BR-01 | Mỗi hồ sơ có ít nhất một người nhận có họ tên | Lỗi | `domain/rules.py` |
| BR-02 | CCCD 12 số; chữ số thứ 4 khớp giới tính theo cột (Ông chẵn, Bà lẻ), số 5–6 khớp năm sinh. CCCD 11 số (ô đã mất số 0 đầu) thì tự thêm số 0 nếu mã tỉnh hợp lệ và số 5–6 khớp năm sinh; không khớp hoặc thiếu năm sinh thì vẫn là lỗi | Cảnh báo (sai định dạng: Lỗi) | `domain/chuan_hoa.py` |
| BR-03 | Tờ, thửa nguyên dương; cặp tờ–thửa và số phát hành không lặp trong file. Trùng tờ–thửa: giữ dòng đầu, loại các dòng sau khỏi lô và báo ngay khi nạp file (cảnh báo, không chặn). Trùng số phát hành: lỗi chặn | Lỗi / Cảnh báo | `domain/rules.py` |
| BR-04 | Không tạo nếu MPLIS đã có hồ sơ cùng tờ, thửa và người nộp là một trong những người nhận (theo CCCD); ghi lại số biên nhận có sẵn và làm tiếp từ bước hồ sơ đang đứng (xem `kien-truc.md`). Hồ sơ cùng thửa của người khác (lần chuyển nhượng trước) không tính là trùng. Hồ sơ đã trả (trả lại để làm lại) vẫn tính là trùng, trừ khi người dùng chọn "Tạo mới cho hồ sơ đã trả" và xác nhận | — | `core/runner.py`, `mplis/pages/tra_cuu.py` |
| BR-05 | Giá trị danh mục (loại nhà, cấp nhà, kết cấu, thời hạn, xã trong địa chỉ thửa) phải ánh xạ được sang MPLIS. Loại nhà, cấp nhà, kết cấu, thời hạn, diện tích xây dựng, diện tích sàn không được trống (thời hạn lấy mặc định ở Cài đặt nếu Excel trống) | Lỗi | `domain/danh_muc.py` |
| BR-06 | Thiếu Mã phát hành, Thời hạn, Mẫu nhà, Phân loại đường, Cán bộ XL | Cảnh báo | `domain/rules.py` |
| BR-07 | Chỉ ghi Thành công khi tra cứu lại thấy hồ sơ và dữ liệu khớp Excel | — | `mplis/port.py::so_sanh` |
| BR-08 | Ô tiêu đề gộp lấn xuống dữ liệu, hoặc dòng không có STT/tờ/thửa: báo, không tự đoán | Cảnh báo | `infra/excel_in.py` |
| BR-09 | Cột Người nộp (nếu có) có thể là người nhận hoặc người khác; có cột này thì tool gõ thẳng, không tra bảng cá nhân. Trùng tên một người nhận thì điền cả CCCD, địa chỉ của người đó; người khác thì chỉ điền họ tên (cảnh báo). Một người nhận là cá nhân, hai người là vợ chồng. Chồng/vợ xác định theo chữ số thứ 4 của CCCD (chẵn Nam, lẻ Nữ), không theo cột; không có CCCD thì theo cột. Hai người cùng giới: chặn | Lỗi | `domain/rules.py` |
| BR-10 | Luồng mới (`config/luong`): ô bắt buộc của luồng không được trống; tiêu đề cột trong Excel phải khớp cấu hình (lệch thì chặn cả file); số phát hành GCN cũ phải đọc được (một hoặc hai chữ cái rồi tới số: `S 000123`, `BC 482530`) | Lỗi | `domain/luong.py`, `infra/excel_luong.py` |
| BR-11 | Luồng mới: cột khai báo `khac_nhau` (vd Đường) mang một giá trị của cột kia (vd Loại đất) thì chặn dòng, không đoán cột nào đúng | Lỗi | `domain/luong.py` |
| BR-12 | Liền kề, chế độ "Gộp các dòng cùng Mã đầu vào": các dòng gộp phải cùng người nhận (họ tên + CCCD); khác người nhận thì chặn mọi dòng của nhóm, hướng dẫn chuyển "Mỗi dòng một hồ sơ" | Lỗi | `domain/gom_ho_so.py` |
| BR-13 | Liền kề, thửa có nhiều GCN hiện hành: cùng số phát hành (MPLIS nhập trùng) thì lấy bản duy nhất gắn với thửa đang dùng (`thuaDatId`); khác số, hoặc không phân biệt được thì dừng trước khi Lưu | Lỗi | `mplis/api_ghi.py` |

Cán bộ XL là tài khoản hoặc đuôi họ tên. Tên khớp nhiều người trên MPLIS thì lấy người chọn ở ô "Người xử lý tác vụ tiếp theo" nếu
người đó nằm trong số khớp, không thì dừng hồ sơ. Tên chỉ khớp một người thì luôn theo Excel.

File mẫu (đã ẩn danh trong `tests/data/`) đang vi phạm BR-08 (ô gộp AA5:AC6, dòng 9 lạc) và BR-06.
