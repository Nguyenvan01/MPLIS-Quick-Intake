# Đất nông nghiệp: hồ sơ nhiều thửa và chuyển nhượng một phần giấy

Ngày 23/12/2026. Người dùng chốt qua trò chuyện; video và file mẫu do người dùng gửi (không đưa vào repo):
- `chuyển nhượng trọn 2 thửa đất nn.mp4`: GCN có 2 thửa, chuyển nhượng cả hai (sheet 1 "an phat tron 2 thua").
- `chuyển nhượng 1 phần đất nn.mp4`: GCN có 2 thửa, chỉ chuyển nhượng 1 thửa (sheet 2 "an phát tách thửa").
- File `DS AN PHÁT NHƯ QUỲNH (1).xlsx`: 4 sheet cùng mẫu 24 cột với mẫu Đất nông nghiệp hiện có; người dùng chạy 2 sheet đầu.

## Vì sao
Lô hồ sơ của một công ty nhận chuyển nhượng nhiều thửa đất nông nghiệp. Có GCN chứa 2 thửa: có hồ sơ chuyển cả GCN,
có hồ sơ chỉ chuyển một thửa, thửa còn lại vẫn của chủ cũ. Tab Đất nông nghiệp hiện chỉ làm được "mỗi dòng một thửa, trọn giấy".

## Mục tiêu
1. Thả file vào tab Đất nông nghiệp → tool chạy đúng cả ba kiểu: trọn thửa (như cũ), trọn giấy nhiều thửa, một phần giấy.
2. Tool tự biết hồ sơ là trọn giấy hay một phần giấy; người dùng không phải đánh dấu hay tách sheet.
3. Mọi hồ sơ đất nông nghiệp (cả luồng trọn thửa đang chạy) tích "Thuế thu nhập cá nhân" trên phiếu chuyển.

## Không làm
- Không làm tác vụ "Tách thửa chuyển quyền": thửa ghi "870 (tách từ thửa 777)" đã tách xong trên MPLIS (người dùng xác nhận).
- Không đọc gộp mọi sheet: sheet "AN PHÁT" có vẻ trùng dòng với các sheet khác.
- Không tự đổi chữ Đường/Đoạn đường: người dùng sửa cột V/W cho đúng chữ MPLIS.
- Không trình ký, không chuyển lãnh đạo (như luồng hiện có).

## Điều tuyệt đối tránh (sai dù chạy "được")
- Tạo hai hồ sơ cho cùng một GCN (mỗi thửa của hồ sơ nhiều dòng thành một hồ sơ).
- Chuyển nhầm thửa còn lại của chủ cũ cho công ty, hoặc chạy trọn giấy khi Excel thiếu thửa. Hôm nay đây là rủi ro thật: dòng
  "một phần" ở sheet 2 đủ cột nên tool hiện tại chạy "Chuyển quyền trọn giấy" (sau Lưu). Dòng thứ hai của sheet 1 thì bị chặn
  vì `doc_file` đọc ô gốc (ô gộp ở dòng dưới là trống → thiếu cột bắt buộc).
- Đoán khi không chắc: không xác định được trọn/một phần, thửa Excel không có trong GCN, chọn danh sách khớp nhiều mục khác nhau
  → dừng dòng đó, ghi lý do.
- Làm hỏng luồng trọn thửa đang chạy hoặc đổi khóa trạng thái của hồ sơ một dòng (lịch sử, chống trùng dựa vào khóa).

## Ràng buộc
Theo `CLAUDE.md`: một chiều `app → core → domain / mplis → infra`; locator chỉ ở `config/locators.toml`, không đoán (thiếu thì
lấy bằng `mplis-devtools` chỉ đọc hoặc ghi "Câu hỏi mở"); không bấm Lưu trên MPLIS thật khi người dùng chưa nói rõ trong phiên;
không commit Excel thật, video, ảnh, họ tên, CCCD; test chỉ dùng dữ liệu ẩn danh; thêm hành vi Runner thì viết test với
`FakeLuong` trước.

## Cách làm đã chọn
### Các cách đã cân nhắc
| Cách | Được | Mất |
|---|---|---|
| **A. Mở rộng tab Đất nông nghiệp** (đã chọn) | một chỗ thả file; dòng nằm nhầm sheet vẫn đúng vì quyết định theo GCN; ít code | phải sửa bước chung của luồng trọn thửa cho nhiều thửa |
| B. Tab mới "Đất NN nhiều thửa / một phần" | không đụng luồng cũ | chép gần hết bước; người dùng phải nhớ thả tab nào; sheet 1 thực chất là trọn giấy |
| C. Cùng tab, hai bộ bước (hai file cấu hình) | mỗi bộ bước đọc rõ | bộ chạy hiện mỗi tab một danh sách bước, phải sửa runner và chạy tiếp dòng dở; nhiều việc hơn A mà kết quả như nhau |

Người dùng chọn A ngày 23/12/2026.

### Đọc Excel: gom dòng thành hồ sơ (người dùng chốt)
- Dòng **không có STT** (cột A) là thửa tiếp theo của hồ sơ ngay trên. Xét trên ô gốc như `doc_file` đang đọc dòng dữ liệu
  (cột A gộp A3:A4 thì ô A4 gốc trống); cột A phải được khai báo trong `[cot]` để đọc được.
- Dòng tiếp theo chỉ cần Thửa (D), Tờ (E), Diện tích (F). Cột khác lấy từ dòng đầu hồ sơ; có Loại đất (H) riêng thì dùng cho thửa đó.
- Ô gộp giữa hai dòng không đều nhau (có cặp gộp L/M/N, có cặp không) — không được dựa vào ô gộp.
- Cột D dạng "870 (tách từ thửa 777)": lấy số đứng đầu (870), phần trong ngoặc là ghi chú. GCN ở cột L trên MPLIS đã ghi
  thửa 870 (người dùng xác nhận 23/12/2026) nên so tập thửa dùng 870.
- Khóa trạng thái hồ sơ = khóa của dòng đầu (như cũ) → hồ sơ một dòng giữ nguyên khóa.
- Kết quả (trạng thái, ghi chú, số biên nhận) ghi cho mọi dòng của hồ sơ.
- File có nhiều sheet cùng mẫu: tab hiện ô chọn sheet, mặc định sheet đầu. File một sheet / có "Sheet1" như cũ.

### Trọn giấy hay một phần giấy (người dùng chốt quy tắc, cách nhận ra là quyết định của Claude)
Thửa có trong Excel thì chuyển cho công ty; thửa của GCN không có trong Excel là của chủ cũ.
- Tập thửa (số tờ, số thửa) của hồ sơ **bằng** tập thửa của GCN (cột L) trên MPLIS → **trọn giấy**.
- Tập Excel **là tập con thật sự** → **một phần giấy**.
- Thửa Excel không có trong GCN, hoặc không đọc được danh sách thửa của GCN → dừng dòng (trước Lưu là Lỗi).
- Lấy danh sách thửa của GCN bằng lệnh **chỉ đọc** của MPLIS, trước khi mở tác vụ chuyển quyền (mở nhầm tác vụ có thể làm MPLIS
  tích "Đã xử lý"). Nên quyết định được ngay lúc Chạy thử / "Kiểm trên MPLIS" và hiện cho người dùng thấy.
- Việc đầu tiên khi lấy locator (quyết định của Claude): tìm lệnh đọc đó qua `mplis-devtools` (vd màn tra cứu GCN). Trong code
  hiện có chưa có: `API_TIM_GCN` trả GCN theo thửa, không trả thửa của GCN; `GetTraCuuBienDongChuyenQuyenTronGiay` chỉ gọi khi
  đã mở wizard. Không tìm được thì quay lại hỏi người dùng, không tự chọn cách khác.
- Hai hồ sơ 2 dòng ở sheet 2 (735 + 822, 872 + 100) không cần xử lý riêng: tool tự xét theo GCN.

### Các bước — chung và rẽ nhánh
Trọn giấy (thửa đơn hoặc nhiều thửa) theo video "trọn 2 thửa"; một phần giấy theo video "1 phần".

| Bước | Trọn giấy | Một phần giấy |
|---|---|---|
| Tiếp nhận | như hiện nay; chỉ tìm **thửa đầu** của hồ sơ (video không tìm thửa thứ hai); người nộp = công ty (R, T, U) | như trọn giấy (video không quay; giả định giống) |
| Lưu, chọn GCN, chuyển phân công, cập nhật thành phần | như hiện nay | như hiện nay |
| Tác vụ chuyển quyền | "Chuyển quyền trọn giấy" | **"Chuyển quyền một phần giấy"** |
| Wizard Bước 1 | Tìm → Tổ chức (R/T); Kiểu chuyển quyền | như trọn giấy, **thêm**: trong cây GCN chỉ chọn các thửa có trong Excel; kiểm "Danh sách tài sản chuyển quyền" đúng các thửa đó |
| Bước 2 | tích "In xác nhận", bỏ "In xác nhận thu hồi GCN" | như trọn giấy |
| Bước 3 | không sửa | **2 đơn đăng ký**: chọn đơn có chủ là công ty (tài sản là thửa Excel) → "Lưu thông tin đăng ký" → hộp "CẢNH BÁO TÀI SẢN ĐÃ ĐƯỢC ĐĂNG KÝ TRONG ĐƠN KHÁC" → **TIẾP TỤC** → chờ Thành công |
| Bước 4 | Hoàn tất | Hoàn tất |
| Lập phiếu chuyển | như hiện nay | như hiện nay |
| Phiếu — thông tin chung | như hiện nay, **thêm tích "Thuế thu nhập cá nhân"** (chỉ tích nếu chưa tích; không đụng "Lệ phí trước bạ") | như trọn giấy |
| Phiếu — người mua | Chỉnh sửa người mua có sẵn (như hiện nay) | MPLIS sinh người mua = các chủ cũ → **xóa từng người** (Xóa → ĐỒNG Ý) → **"+ Thêm người mua"** |
| Phiếu — người bán | như hiện nay (Chỉnh sửa → Cập nhật; video mới không làm, giữ cho đỡ đổi luồng cũ) | như trọn giấy |
| Phiếu — thửa đất | **mỗi thửa** Chỉnh sửa → Cập nhật không sửa; Mục đích sử dụng / Vị trí sửa **từng dòng** (2 thửa × 2 dòng LUC = 4 dòng mỗi bảng) | MPLIS sinh thửa = **thửa còn lại** của chủ cũ → **xóa** thửa không có trong Excel → **Thêm** thửa Excel → **Thêm** Mục đích sử dụng → **Thêm** Vị trí |
| Cập nhật phiếu chuyển | như hiện nay | như hiện nay |

Giá trị điền ở phần mới của một phần giấy (người dùng duyệt 23/12/2026):
- Hộp "Thông tin người mua": Loại đối tượng biến động = "Tổ chức"; Họ tên = R; Loại giấy tờ = S; Số giấy tờ và Mã số thuế = T;
  Địa chỉ = U; Tỉnh/Huyện/Xã để mặc định.
- Hộp "Thông tin thửa đất": Số thửa, Số tờ, Diện tích từ Excel; Địa chỉ = cột C; Xã = xã của thửa (như ô Phường/Xã lúc tiếp nhận).
- Hộp "Thông tin mục đích sử dụng": Đường = V, Đoạn đường = W, Mục đích sử dụng theo Loại đất (H, vd "Đất chuyên trồng lúa" →
  mục "LUC (Đất chuyên trồng lúa)"); Diện tích MPLIS tự điền.
- Hộp "Thông tin vị trí": Giá đất theo bảng giá = giá đất (125000); mục đích, diện tích MPLIS tự điền.
- Mã vạch = 0 như luồng hiện có.

Xóa/thêm phải theo trạng thái thật trên phiếu, không theo số lần cố định: xóa người mua nào không phải công ty, thêm công ty nếu
chưa có; xóa thửa nào không có trong Excel, thêm thửa Excel nào chưa có. Nhờ vậy chạy lại sau lỗi giữa chừng không xóa/thêm thừa.

### Đường / Đoạn đường (người dùng chốt)
Người dùng sửa file: V = "Xã Như Quỳnh", W = "Thuộc địa bàn thị trấn Như Quỳnh cũ, xã Tân Quang cũ, xã Đình Dù cũ". File chưa
sửa ("Như quỳnh") → tool dừng dòng với "MPLIS không có lựa chọn…" như hiện nay. Danh sách Đường có **hai mục "Xã Như Quỳnh"
trùng chữ**; `chon_mot` lấy mục đầu. Khi lấy locator phải xem hai mục khác nhau ở đâu; mục đầu không có đoạn đường trên thì tool
dừng (không chọn nhầm), cần sửa cách chọn.

### Locator cần lấy (chưa có)
Cách lấy (người dùng chọn 23/12/2026):
1. `harvest/dieu_khien/` trước.
2. `mplis-devtools` chỉ đọc trên phiếu chuyển đã lập của hồ sơ làm tay trong video "1 phần": mở phiếu (chuột phải → Sửa), mở
   các hộp Thêm / Chỉnh sửa rồi Đóng; không bấm Cập nhật, Xóa, Lưu.
3. Chỗ chỉ hiện sau một lệnh ghi (cảnh báo Bước 3 + TIẾP TỤC, hộp xác nhận Xóa, thông báo thành công) và cây/đơn trong tác vụ
   "Chuyển quyền một phần giấy": dùng chữ đọc được trong video và locator hộp chung đã có (`hop`, `hop_dong_y`, hộp thông báo).
   Không mở tác vụ chuyển quyền trên hồ sơ thật để xem.
4. Lần chạy thật 🔒 đầu tiên của một phần giấy có người dùng ngồi xem; gặp gì khác video thì dừng (Cần kiểm tra), sửa locator rồi
   làm tiếp tay hoặc bằng "Chạy lại".
Ghi vào `[luong]`, chạy `uv run tiep-nhan kiem-locator`.
- tác vụ "Chuyển quyền một phần giấy" (mở theo `data-actioncode` như các tác vụ khác);
- cây GCN ở Bước 1 của một phần giấy: nút thửa, cách chọn/bỏ chọn, "Danh sách tài sản chuyển quyền";
- Bước 3: danh sách đơn đăng ký, nút "Lưu thông tin đăng ký", hộp cảnh báo và nút TIẾP TỤC;
- phiếu: ô tích "Thuế thu nhập cá nhân"; nút Xóa ở bảng người mua và bảng thửa, hộp xác nhận ĐỒNG Ý;
  "+ Thêm người mua" và ô "Loại đối tượng biến động"; nút Thêm ở bảng thửa / mục đích sử dụng / vị trí; ô Địa chỉ, Xã của hộp
  thửa; ô Mục đích sử dụng của hộp mục đích (hộp sửa có sẵn có thể chính là hộp thêm — kiểm, đừng giả định);
- lệnh chỉ đọc trả danh sách thửa của một GCN (xem `api_ghi.py::API_TIM_GCN`, `tra_cuu.py` trước).
Thông báo thành công của từng nút mới: lấy chữ thật, không đoán.

### Kiểm tra
- Test không mạng: gom dòng (ô gộp A, dòng tiếp theo, "(tách từ thửa …)"), khóa hồ sơ một dòng không đổi, nhận ra trọn/một phần
  (bằng, tập con, thửa lạ, không đọc được), runner rẽ nhánh với `FakeLuong`, xóa/thêm theo trạng thái thật (chạy lại không thừa).
- File mẫu ẩn danh mới trong `tests/data/` có hồ sơ 2 dòng với ô gộp không đều như file thật.
- `uv run pytest -q` và `uv run pytest -q -m e2e` qua.
- 🔒 Chạy thật trên MPLIS chỉ khi người dùng nói rõ trong phiên: 1 hồ sơ trọn 2 thửa, 1 hồ sơ một phần giấy, 1 hồ sơ trọn thửa
  (để thấy ô thuế thu nhập cá nhân), mỗi hồ sơ tới "Cập nhật phiếu chuyển" không phải sửa tay.

## Để người làm tự quyết
- Cấu trúc dữ liệu hồ sơ nhiều thửa trong `domain/` (danh sách thửa trong `DongLuong` hay kiểu mới), miễn khóa cũ giữ nguyên.
- Rẽ nhánh trong từng hàm bước hay thêm bước chỉ chạy cho một phần giấy (bước không áp dụng thì bỏ qua) — `buoc` trong
  `dat_nong_nghiep.toml` và `TEN_BUOC`, `LAM_TIEP_DUOC` phải nhất quán; chạy tiếp "Chuyển quyền Bước 1" phải mở đúng tác vụ.
- Nút "Kiểm trên MPLIS": kiểm theo hồ sơ (diện tích từng thửa, loại trọn/một phần) — mở rộng `doi_chieu` theo cách rẻ nhất,
  không được hỏng với hồ sơ nhiều dòng.
- Đối chiếu diện tích thửa thứ hai trở đi (với GCN trên MPLIS) đặt ở bước nào.
- Số phiên bản, ghi `plan.md` (Giai đoạn 6, mục mới), cập nhật `docs/luong-chuyen-nhuong.md`.
