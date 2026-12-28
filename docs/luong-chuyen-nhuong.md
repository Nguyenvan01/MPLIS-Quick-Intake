# Ba luồng chuyển nhượng (màn "Luồng chuyển nhượng")

Mỗi tab là một luồng. Cấu hình (cột Excel → trường, hằng số, thứ tự bước) nằm ở `config/luong/<mã>.toml`; các bước
thao tác nằm ở `src/tiep_nhan/mplis/pages/<mã>.py` (phần dùng chung: `pages/luong.py`); bộ chạy: `core/luong_runner.py`.
Viết theo 2 video người dùng quay ngày 17/11/2026. Chỗ video khác bản tóm tắt thì làm theo video.

Thêm luồng mới (ví dụ Liền kề khi có video): điền `config/luong/lien_ke.toml` (`trang_thai = "san_sang"`, `[cot]`,
`[hang_so]`, `buoc`), viết `pages/lien_ke.py` (mỗi bước một hàm cùng tên), thêm vào `TRANG_LUONG` trong
`mplis/ui_adapter.py`, thêm locator vào `[luong]` của `config/locators.toml`. Test `test_moi_buoc_trong_cau_hinh_co_ham`
báo bước nào khai báo mà chưa có hàm.

## Quy tắc chạy (cả 3 luồng)
- Mỗi dòng Excel là một hồ sơ. Dòng lỗi dữ liệu bị chặn trước khi chạy (BR-01/02/03/09/10/11), các dòng khác vẫn chạy.
- **Chạy thử**: làm phần tiếp nhận, chụp ảnh, **không Lưu**. **Chạy thật**: Lưu rồi làm hết tới "Cập nhật phiếu chuyển". Không bấm "Chuyển lãnh đạo", "Trình ký phiếu chuyển", "Trình ký hồ sơ quét".
- Mỗi lần bấm nút ghi: chờ hết "Đang xử lý…" và chờ đúng thông báo thành công như video (vd "Cập nhật vị trí thành công!"). Hộp thông báo khác thì dừng và ghi nguyên văn.
- Lỗi: dừng dòng đó, ghi `Dòng <n>, bước '<bước>': <lý do>` vào cột Ghi chú, chạy tiếp dòng sau. Lỗi trước Lưu → **Lỗi** (sửa rồi chạy lại được). Lỗi từ lúc bấm Lưu trở đi → **Cần kiểm tra** kèm mã hồ sơ; tool không làm lại (các bước đã ghi lên MPLIS), người xử lý tiếp tay.
- Chọn trong danh sách: khớp chữ không phân biệt hoa thường và khoảng trắng; không có hoặc khớp nhiều mục khác nhau thì dừng.
- **Số phiếu chuyển** lấy từ Excel như video. MPLIS báo "Số phiếu chuyển ĐÃ TỒN TẠI" thì bấm Đồng ý → nút "..." **Lấy số phiếu chuyển**
  (`#btnLaySoPC`) cho MPLIS cấp số → Cập nhật lại (người dùng chọn 01/12/2026). MPLIS không cấp được số thì dừng, ghi nguyên văn lý do.
  Vì vậy số trên phiếu có thể khác số ở Excel.
- **Đã lập phiếu thì thôi**: trước "Lập phiếu chuyển thuế", hồ sơ đã có phiếu chuyển chưa hủy thì dừng, không lập thêm.
- **Vợ chồng**: MPLIS có lúc dựng lại hộp người thứ hai ngay sau khi mở (ô vừa điền thành trống, Lưu không gửi gì); tool điền lại, tối đa 3 lần.
- Lệnh đọc của MPLIS trả 429 hoặc `Faulted|One or more errors occurred.` thì tool đợi rồi gọi lại (tối đa 5 lần).

## Kiểm trên MPLIS (trước khi chạy)
Nút **Kiểm trên MPLIS** trong tab Chung cư / Đất nông nghiệp (sau khi nạp file). **Chỉ đọc MPLIS**, không tạo hồ sơ, không sửa file gốc;
ghi `<tên file>_da_kiem.xlsx` cạnh file gốc rồi hỏi "Nạp file đã kiểm". Thiết kế: `docs/superpowers/specs/2026-12-01-kiem-tren-mplis-design.md`.
- Đất nông nghiệp: diện tích chênh ≤ 2% → sửa theo MPLIS; tên người chuyển chỉ khác tên đệm → sửa theo MPLIS; lệch lớn hơn,
  thửa không có, không/nhiều GCN hiện hành, cột L khác GCN hiện hành, đã có hồ sơ chưa trả → **CẦN XEM**.
  Dòng khớp/đã sửa ghi thêm loại: "· Trọn giấy" hoặc "· Một phần giấy" (đọc các thửa của GCN cột L, như khi chạy); thửa Excel
  không có trong GCN hoặc diện tích khác GCN → **CẦN XEM**.
- Chung cư: số phát hành cột Z đã cấp, Mã hồ sơ đã nằm trên phiếu chuyển → **CẦN XEM**.
- Dòng có lệch lớn thì không sửa gì. Dòng tool đã chạy → "Đã chạy xong / Đang dở trên MPLIS (hồ sơ …)", không tra.
- Ô sửa tô vàng kèm ghi chú "Cũ: … · theo MPLIS"; cột cuối "Kiểm trên MPLIS"; dòng CẦN XEM / bị chặn tô đỏ.

## Tab 1 — Chung cư (`config/luong/chung_cu.toml`)
File mẫu `ds chung cu test.xlsx`, sheet "Sheet1 (2)", tiêu đề 3 dòng, dữ liệu từ dòng 4 (dòng trống bỏ qua).

| Cột | Tiêu đề Excel | Trường MPLIS | Ở đâu |
|---|---|---|---|
| — | (hằng số) Mỹ Hào | Phường/Xã* | Tiếp nhận |
| — | (hằng số) 1.012787 "dưới 30 hồ sơ" | Quy trình/Thủ tục* | Tiếp nhận |
| Y | Mã căn hộ | Người nộp hồ sơ* (gõ thẳng) | Tiếp nhận |
| — | ô trên tab, mặc định ndanh.tnmt | Chuyển phân công → 3. Thụ lý hồ sơ | Quy trình xử lý |
| B, C, D, E | Ông: Họ và tên, Năm sinh, CMND/CCCD, Địa chỉ | Thông tin chồng: Họ tên chủ, Năm sinh, Số giấy tờ, Địa chỉ chi tiết | Nhập đăng ký → Chủ sử dụng → Thêm → Vợ chồng |
| F, G, H, I | Bà: (như trên) | Thông tin vợ | như trên (một người thì "Cá nhân") |
| R | Tòa | Thuộc chung cư (gõ tìm, chọn mục có mã tòa) | Tài sản → Thêm → Căn hộ |
| S | Loại nhà ở | Tên căn hộ | Căn hộ |
| Y | Mã căn hộ | Số hiệu căn hộ* | Căn hộ |
| V | Diện tích – Xây dựng | Diện tích sàn | Căn hộ |
| W | Diện tích – Sử dụng | Diện tích sử dụng | Căn hộ (+ tích "In theo tên căn hộ") |
| Z | Mã phát hành | Số phát hành (VPĐK cấp, Người ký lấy ở Cài đặt) | Tab Giấy chứng nhận → Thêm |
| AM | Số phiếu chuyển | Số phiếu chuyển* | Phiếu chuyển |
| AL | Mã hồ sơ | Mã hồ sơ* (ghi đè) | Phiếu chuyển |
| — | (hằng số) 0 | Mã vạch* | Phiếu chuyển |
| AA | Loại hồ sơ | Loại hồ sơ | Phiếu chuyển |
| AB | Loại đề nghị | Loại đề nghị* | Phiếu chuyển |
| AN | Hồ sơ pháp lý | Hồ sơ pháp lý | Phiếu chuyển (+ xóa trống Số giấy chứng nhận) |
| AC | Bên chuyển nhượng | Họ tên* | Chủ sử dụng → Thêm người bán |
| AD | (không tiêu đề) | Loại giấy tờ | Thêm người bán |
| AE | (không tiêu đề) | Số giấy tờ* và Mã số thuế | Thêm người bán |
| AF | (không tiêu đề) | Địa chỉ* | Thêm người bán |
| M | Đường, Vị trí thửa đất (1) | Đường* | Thửa đất → Mục đích sử dụng → Chỉnh sửa |
| N | Đường, Vị trí thửa đất (2) | Đoạn đường* | Mục đích sử dụng |
| — | (hằng số) vitri_1 | Vị trí hiện tại | Thửa đất → Vị trí → Chỉnh sửa |
| O | Giá đất theo bảng giá | Giá đất theo bảng giá | Vị trí |
| P | hệ số | Hệ số điều chỉnh | Vị trí |
| AG | Cấp nhà ở | Cấp nhà | Nhà, Miễn giảm → Nhà → Sửa |
| AH | (không tiêu đề) | Loại nhà | Nhà |
| AK | Năm hoàn thành xây dựng | Năm hoàn công | Nhà |
| AI | Diện tích xây dựng | Diện tích xây dựng | Nhà |
| AJ | Diện tích sàn | Diện tích sàn và Diện tích sở hữu riêng | Nhà |

Không dùng: A, J, K, L, Q (thửa đã có sẵn ở phiếu chuyển; video không thêm thửa lúc tiếp nhận), T, U (số tầng MPLIS có sẵn), X.
Làm sạch: bỏ xuống dòng, ngoặc kép, khoảng trắng thừa; CCCD bỏ tiền tố "CC"/"CC:" (là thẻ Căn cước).

## Tab 2 — Liền kề (`config/luong/lien_ke.toml`)
**Dùng luồng cũ** (người dùng xác nhận 01/12/2026): nhà ở liền kề chạy ở các màn Lô mới → Kiểm tra dữ liệu → Ánh xạ danh mục →
Chạy → Kết quả (mẫu Vinhomes, wizard chuyển quyền + dự thảo QR), có từ trước hai luồng mới. Tab Liền kề chỉ có thẻ giải thích và nút
"Mở Lô mới →"; `lien_ke.toml` để `trang_thai = "luong_cu"`, không có bước.

## Tab 3 — Đất nông nghiệp (`config/luong/dat_nong_nghiep.toml`)
File mẫu `ds test dat nong nghiep.xlsx`, Sheet1, tiêu đề 2 dòng, dữ liệu từ dòng 3.

| Cột | Tiêu đề Excel | Trường MPLIS | Ở đâu |
|---|---|---|---|
| — | (hằng số) Mễ Sở | Phường/Xã* | Tiếp nhận |
| — | (hằng số) 1.012765 "…đối với thủ tục chuyển đổi…" | Quy trình/Thủ tục* | Tiếp nhận |
| D, E | Thửa đất, Tờ bản đồ | Số thửa, Số tờ | Tìm thửa đất → Chọn → "Cập nhật địa chỉ tài sản": Đồng ý |
| F | Diện tích | đối chiếu diện tích thửa trên MPLIS (lệch thì dừng) | Tìm thửa đất |
| B | Tên người chuyển quyền | đối chiếu người nộp MPLIS tự điền, và người bán trên phiếu | Tiếp nhận, Phiếu chuyển |
| L | Giấy tờ về quyền sử dụng đất | tích GCN có số phát hành ghi trong ô | "Chọn giấy chứng nhận thực hiện biến động" |
| — | ô trên tab, mặc định ndanh.tnmt | Chuyển phân công → 3. Thụ lý hồ sơ | Quy trình xử lý |
| — | — | Cập nhật thành phần hồ sơ → Cập nhật | Quy trình xử lý |
| R | Bên chuyển nhượng (thực tế là bên mua) | Tra cứu tổ chức (ô tìm chung) | Chuyển quyền trọn giấy, Bước 1 → **Tìm** → Tổ chức (Thêm → Tổ chức là tạo tổ chức mới) |
| T | Giấy tờ | chọn dòng có Số giấy tờ khớp (nhiều dòng cùng tên, cùng số thì lấy dòng đầu, kể cả khác địa chỉ) | Tra cứu tổ chức |
| — | (hằng số) | Kiểu chuyển quyền* = "Chuyển nhượng quyền sử dụng đất" | Bước 1 |
| — | (hằng số) | tích "In xác nhận", bỏ "In xác nhận thu hồi giấy chứng nhận" | Bước 2 |
| — | — | Bước 3 không sửa → Bước 4 → Hoàn tất | |
| M | Số phiếu chuyển | Số phiếu chuyển* | Phiếu chuyển |
| N | Mã hồ sơ | Mã hồ sơ* | Phiếu chuyển |
| — | (hằng số) 0 | Mã vạch* | Phiếu chuyển |
| P | Loại hồ sơ | Loại hồ sơ | Phiếu chuyển |
| Q | Loại đề nghị | Loại đề nghị* | Phiếu chuyển |
| O | Hồ sơ pháp lý | Hồ sơ pháp lý | Phiếu chuyển (Số GCN giữ nguyên) |
| S | (không tiêu đề) | Loại giấy tờ | Chủ sử dụng → người mua → Chỉnh sửa |
| T | Giấy tờ | Số giấy tờ* và Mã số thuế | người mua |
| U | Địa chỉ | Địa chỉ* | người mua |
| — | — | người bán có sẵn từ GCN: Chỉnh sửa → Cập nhật (không sửa) | Chủ sử dụng |
| V | Đường | Đường* | Thửa đất → Mục đích sử dụng |
| W | Đoạn đường | Đoạn đường* | Mục đích sử dụng |
| I | Giá đất ("125.000 đồng") | Giá đất theo bảng giá (gõ 125000) | Thửa đất → Vị trí |

Không dùng: G, J (video không sửa thời hạn), K, X (= I/1000).

### Nhiều thửa, trọn giấy / một phần giấy (6.21, 2 video 23/12/2026)
- File nhiều sheet thì chọn sheet khi nạp. Dòng **không có STT (cột A)** là thửa tiếp theo của hồ sơ ngay trên: bảng hiện
  một dòng cho cả hồ sơ, kết quả ghi vào mọi dòng của hồ sơ. Dòng không STT mà có cột B hoặc L ngay dưới hồ sơ có STT:
  không rõ thửa tiếp theo hay hồ sơ riêng → chặn cả hai dòng (BR-10), sửa file rồi nạp lại.
- Trước mọi bước, tool đọc các thửa của GCN cột L (chỉ đọc): Excel đủ mọi thửa của GCN → **Trọn giấy**; thiếu → **Một phần giấy**
  (thửa có trong Excel chuyển cho bên mua, thửa còn lại vẫn của chủ cũ). Thửa Excel không có trong GCN, diện tích khác, GCN có
  thửa không hiện hành → dừng.
- **Trọn giấy nhiều thửa**: như một thửa, ở phiếu chuyển Chỉnh sửa → Cập nhật từng thửa.
- **Một phần giấy**: tác vụ "Chuyển quyền một phần giấy"; Bước 1 chỉ tích các thửa có trong Excel và đối chiếu "Danh sách tài
  sản chuyển quyền"; Bước 3 chọn đơn của bên mua (đúng tên, đúng thửa) → "Lưu thông tin đăng ký" → cảnh báo "Tài sản đã được
  đăng ký trong đơn khác" → Tiếp tục. Phiếu chuyển: xóa các chủ cũ ở người mua, Thêm công ty (R/S/T/U); xóa thửa còn lại,
  Thêm thửa trong Excel (số thửa, số tờ, diện tích, Địa chỉ = **cột C**, Xã = xã của thửa); thêm Mục đích (V, W, Loại đất)
  và Vị trí (giá đất I) cho thửa đó. Chạy lại sau lỗi: dòng đã đúng thì giữ, chỉ thêm phần thiếu.
- Mọi hồ sơ Đất nông nghiệp tích **Thuế thu nhập cá nhân** ở phiếu chuyển (người dùng chốt 23/12/2026).
- Khóa locator của một phần giấy chưa kiểm trên MPLIS thật: câu hỏi mở 37 trong `plan.md`.
Chặn (BR-11): 37/38 dòng của file mẫu có cột V là một loại đất (giá trị của cột H) và W = "Xã Mễ Sở"; chỉ dòng 3 khớp video. Chưa rõ cột nào đúng nên tool chặn các dòng này.

## Danh sách kiểm tra chạy thử (người dùng)
Locator đã đủ và đã kiểm trên MPLIS thật (27/11/2026). Phần tiếp nhận đã chạy thử qua với chung cư dòng 18 và đất nông nghiệp dòng 6.

**Chung cư — 1 dòng**
1. Mở tab Chung cư → Chọn file → bảng hiện 14 dòng chạy được, dòng 11 bị chặn BR-09 (hai người cùng là Nữ theo CCCD).
2. Chạy thử 1 dòng: Chromium mở, tự chọn Phường Mỹ Hào, quy trình "dưới 30 hồ sơ", Người nộp là mã căn hộ; không bấm Lưu; dòng thành "Chạy thử" kèm ảnh.
3. 🔒 Chạy thật 1 dòng có số phát hành chưa cấp (vd dòng 19 đã làm tay thì KHÔNG dùng lại): kiểm trên MPLIS lần lượt
   - [ ] hồ sơ mới có số biên nhận, đã chuyển Thụ lý cho người chọn;
   - [ ] Nhập đăng ký: vợ chồng đúng chồng/vợ, căn hộ đúng Tòa/Tên/Số hiệu/diện tích, GCN đúng số phát hành, đã Hoàn tất;
   - [ ] Phiếu chuyển: số phiếu, mã hồ sơ, mã vạch 0, loại hồ sơ/đề nghị, hồ sơ pháp lý, Số GCN trống;
   - [ ] người bán đủ tên/loại/số giấy tờ/MST/địa chỉ; Đường/Đoạn đường; vitri_1, giá, hệ số; Nhà: cấp, loại, năm, 3 diện tích;
   - [ ] "Cập nhật phiếu chuyển thành công!"; tool dừng, không trình ký; dòng "Thành công".
4. Chạy lại cùng file → dòng đó "Bỏ qua", MPLIS không có hồ sơ thứ hai.

**Đất nông nghiệp — 1 dòng**
1. Mở tab Đất nông nghiệp → Chọn file → chỉ dòng 3 chạy được, 37 dòng BR-11 (chờ trả lời về cột V/W).
2. Chạy thử: chọn xã Mễ Sở, quy trình 1.012765 đúng biến thể, tìm thửa 1075/57, Đồng ý cập nhật địa chỉ, người nộp khớp cột B; không Lưu.
3. 🔒 Chạy thật một thửa CHƯA làm tay (dòng 3 đã làm trong video): kiểm GCN đúng số ở cột L; thành phần hồ sơ; Bước 1 tổ chức đúng mã số thuế và kiểu chuyển quyền; Bước 2 In xác nhận; Hoàn tất; phiếu chuyển các trường như bảng trên; người bán khớp cột B; "Cập nhật phiếu chuyển thành công!".

Xong khi: 1 dòng chung cư và 1 dòng đất nông nghiệp chạy tới "Cập nhật phiếu chuyển" mà không phải sửa tay.
