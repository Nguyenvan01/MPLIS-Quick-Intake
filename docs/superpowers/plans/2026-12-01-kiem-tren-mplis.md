# Kiểm trên MPLIS — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Nút "Kiểm trên MPLIS" trên tab Chung cư / Đất nông nghiệp: tra MPLIS (chỉ đọc) từng dòng, sửa lệch nhỏ theo MPLIS, đánh dấu lệch lớn, ghi `<file>_da_kiem.xlsx`.

**Architecture:** Hàm thuần `domain/kiem_mplis.py` so khớp một dòng với dữ liệu MPLIS; `mplis/ui_adapter.py` thêm một lệnh đọc gom dữ liệu MPLIS cho một dòng; `core/kiem_mplis.py` điều phối cả file và gọi `infra/excel_kiem.py` ghi file; `app/` thêm nút + `KiemWorker`.

**Tech Stack:** Python 3.13, PySide6, Playwright sync, openpyxl, pytest (+ marker `e2e` trên MPLIS giả).

**Spec:** `docs/superpowers/specs/2026-12-01-kiem-tren-mplis-design.md`

## Global Constraints

- Chỉ lệnh đọc MPLIS; không ghi gì lên MPLIS; không sửa file Excel gốc.
- Gọi một chiều `app → core → domain / mplis → infra`; `domain/` không import `mplis/`, `app/`, Playwright.
- Không viết selector trong `.py` (tính năng này chỉ dùng API, không cần locator mới).
- Lệnh đọc đi qua `PlaywrightMplis._goi_form` / `_doc_cho` (gọi lại khi 429 hoặc `Faulted`).
- Không ghi CCCD đầy đủ ra log/ghi chú: `infra/logging.py::che_so_trong_chu`.
- Chữ hiển thị tiếng Việt có dấu; `from __future__ import annotations`; type hints đầy đủ.
- Ngưỡng: diện tích lệch nhỏ khi `abs(excel − mplis) / mplis ≤ 0.02`; tên lệch nhỏ khi cùng số người, từng cặp cùng họ (từ đầu) và cùng tên (từ cuối) sau `chuan_ten`, chỉ khác tên đệm.
- Chữ cố định: cột `Kiểm trên MPLIS`; trạng thái `Khớp` · `Đã sửa theo MPLIS: <trường>` · `CẦN XEM: <lý do>` · `Bị chặn từ Excel: <lý do>` · `Đã chạy xong (hồ sơ <số>)` · `Đang dở trên MPLIS (hồ sơ <số>)`; ghi chú ô `Cũ: <giá trị Excel> · theo MPLIS`; tên file `<stem>_da_kiem.xlsx`; hộp xong `N khớp · M đã sửa · K cần xem` với nút `Nạp file đã kiểm`, `Mở thư mục`.
- Không thêm thư viện mới.

## Review Focus

1. **Hết phiên đăng nhập giữa chừng** → dừng cả lượt, báo "đăng nhập lại rồi bấm Kiểm lại"; không ghi file nửa vời, không gắn CẦN XEM cho mọi dòng còn lại. (Test ở Task 3.)
2. **Một dòng tra lỗi (mạng, MPLIS `Faulted` sau 5 lần)** → dòng đó `CẦN XEM: không tra được MPLIS (<lỗi>)`, các dòng khác vẫn kiểm. (Task 3.)
3. **Nạp lại file `_da_kiem.xlsx` vào tab** → đọc được, cùng số dòng, giá trị đã sửa; cột trạng thái thêm không làm lệch cột. Kiểm lại file đó thì ghi đè cùng tên, không thành `_da_kiem_da_kiem`. (Task 2.)
4. **File kết quả đang mở trong Excel** (`PermissionError`) → hộp "Hãy đóng file … rồi bấm lại", không treo. (Task 5.)
5. **Ô diện tích dạng chữ không đọc được** (`"366 m2"` đọc được bằng `to_decimal`; `"khoảng 300"` không) → CẦN XEM, không sửa. (Task 1.)

---

### Task 1: So khớp một dòng (domain, hàm thuần)

**Files:**
- Create: `src/tiep_nhan/domain/kiem_mplis.py`
- Test: `tests/test_kiem_mplis.py`

**Interfaces:**
- Consumes: `DongLuong`, `CauHinhLuong`, `tach_nguoi`, `so_phat_hanh_trong` (`domain/luong.py`); `chuan_ten`, `to_decimal`, `chuan_ma_phat_hanh` (`domain/chuan_hoa.py`).
- Produces:
  ```python
  @dataclass(frozen=True)
  class TrenMplis:                      # dữ liệu MPLIS của một dòng; None = không áp dụng cho luồng này
      thua_co: bool | None = None       # thửa có trên MPLIS (đất NN)
      dien_tich: float | None = None
      so_gcn_hien_hanh: int | None = None   # số GCN isLastest của thửa (0, 1, nhiều)
      chu: str | None = None            # hoTenChu của GCN hiện hành
      so_phat_hanh_gcn: str | None = None   # soPhatHanh của GCN hiện hành
      so_ph_moi_da_cap: bool | None = None  # chung cư: số cột Z đã cấp
      ho_so_mo: tuple[str, ...] = ()    # "số biên nhận (trạng thái)" hoặc "phiếu của hồ sơ X"

  @dataclass
  class KetQuaKiem:
      excel_row: int
      trang_thai: str                   # đúng một trong các chữ cố định ở Global Constraints
      sua: dict[str, tuple[Any, Any]]   # trường config -> (giá trị Excel cũ, giá trị mới)

  def tach_chu(ho_ten_chu: str) -> list[str]           # bỏ "Ông/Bà/Hộ", tách theo ",", ";", " và ", "&", " - "
  def khac_ten_dem(excel: str, mplis: str) -> bool     # cùng họ + cùng tên, khác tên đệm (bằng nhau → False)
  def dien_tich_lech_nho(excel: float, mplis: float) -> bool   # 0 < lệch ≤ 2%
  def doi_chieu(cfg: CauHinhLuong, d: DongLuong, m: TrenMplis) -> KetQuaKiem
  ```
  `doi_chieu` không đổi `d`; thay tên trong ô cột B bằng `str.replace(ten_cu, ten_moi, 1)` trên văn bản gốc, ghi vào `sua["ben_chuyen"]`.
  Có bất kỳ lệch lớn nào: `sua == {}` (không sửa cả lệch nhỏ), lệch nhỏ ghi vào lý do dạng `diện tích MPLIS 700 (lệch nhỏ)`. Lý do nối bằng `"; "`.
  Cột L (`so_phat_hanh_trong(gcn_cu)`) khác `so_phat_hanh_gcn` → CẦN XEM, không so tên.
  Chung cư (`cfg` không có `dien_tich`): chỉ xét `so_ph_moi_da_cap` và `ho_so_mo`.

- [ ] **Step 1: Viết test hỏng** — `tests/test_kiem_mplis.py` dùng `cau_hinh`, `DONG_NN`, `DONG_CC`, `tao_file`, `nap_lo_luong` từ `tests/test_luong.py` để có `DongLuong` thật:
  ```python
  def test_dien_tich_lech_nho_thi_sua_lech_lon_thi_can_xem(): # DONG_NN dien_tich=696
      ok = doi_chieu(cfg, d, TrenMplis(thua_co=True, dien_tich=700, so_gcn_hien_hanh=1, chu="Lê Văn Bán và Phạm Thị Bán", so_phat_hanh_gcn="BC 000001"))
      assert ok.trang_thai == "Đã sửa theo MPLIS: diện tích" and ok.sua == {"dien_tich": (696, 700)}
      lon = doi_chieu(cfg, d, TrenMplis(thua_co=True, dien_tich=900, ...cùng chủ/GCN...))
      assert lon.trang_thai.startswith("CẦN XEM: diện tích MPLIS 900") and lon.sua == {}
  def test_ten_chi_khac_ten_dem_thi_sua_khac_nguoi_thi_can_xem():
      # chu="Lê Hữu Bán và Phạm Thị Bán" → sua["ben_chuyen"][1] chứa "Lê Hữu Bán", giữ nguyên "CCCD số:" và số
      # chu="Nguyễn Văn Khác và Phạm Thị Bán" → "CẦN XEM: chủ GCN trên MPLIS (Nguyễn Văn Khác, Phạm Thị Bán) khác cột B"
      # chu="Lê Văn Bán" (1 người, Excel 2 người) → CẦN XEM
  def test_lech_lon_thi_khong_sua_ca_lech_nho():            # dien_tich 700 (1%) + chủ khác người → sua == {}, lý do có "diện tích MPLIS 700 (lệch nhỏ)"
  def test_gcn_khong_co_nhieu_hoac_khac_so_thi_can_xem():   # so_gcn_hien_hanh 0 / 2; so_phat_hanh_gcn "BC 000009" ≠ cột L "BC 000001"
  def test_thua_khong_co_tren_mplis_thi_can_xem():
  def test_chung_cu_so_phat_hanh_da_cap_thi_can_xem():      # cfg chung_cu, TrenMplis(so_ph_moi_da_cap=True) → "CẦN XEM: số phát hành TT 00000001 đã cấp trên MPLIS"
  def test_da_co_ho_so_thi_can_xem():                       # ho_so_mo=("1204912026002341 (ThuLyHoSo)",)
  def test_khop_het_thi_khop():                             # → "Khớp", sua == {}
  def test_dien_tich_excel_khong_doc_duoc_thi_can_xem():    # gia_tri dien_tich="khoảng 300" → CẦN XEM, không sửa (Review Focus 5)
  def test_tach_chu_va_khac_ten_dem():
      assert tach_chu("Ông: Trần Văn Thử") == ["Trần Văn Thử"]
      assert tach_chu("Lê Văn A và Trần Thị B") == ["Lê Văn A", "Trần Thị B"]
      assert khac_ten_dem("Đỗ Xuân Mẫu", "Đỗ Văn Mẫu") and not khac_ten_dem("Nguyễn Minh Giả", "Nguyễn Văn Khác")
      assert not khac_ten_dem("Đỗ Văn Mẫu", "đỗ  văn mẫu")   # bằng nhau sau chuan_ten: không phải lệch
  ```
- [ ] **Step 2: Chạy** `uv run pytest -q tests/test_kiem_mplis.py` → FAIL (`ModuleNotFoundError: tiep_nhan.domain.kiem_mplis`).
- [ ] **Step 3: Viết `domain/kiem_mplis.py`** theo Interfaces. Ghép người: mỗi người cột B tìm người MPLIS cùng họ+tên (chuan_ten); thiếu người nào → CẦN XEM. So số phát hành GCN bằng `chuan_ma_phat_hanh`.
- [ ] **Step 4: Chạy** `uv run pytest -q tests/test_kiem_mplis.py` → PASS; `uvx ruff check src tests --select F` sạch.
- [ ] **Step 5: Commit** `git add src/tiep_nhan/domain/kiem_mplis.py tests/test_kiem_mplis.py && git commit -m "Kiểm trên MPLIS: so khớp một dòng"`

### Task 2: Ghi file `_da_kiem.xlsx` (infra)

**Files:**
- Create: `src/tiep_nhan/infra/excel_kiem.py`
- Test: `tests/test_kiem_mplis.py` (thêm)

**Interfaces:**
- Consumes: `KetQuaKiem` (Task 1), `CauHinhLuong.cot` (`{truong: {"cot": "F", ...}}`), `cfg.sheet`, `cfg.so_dong_tieu_de`.
- Produces: `ghi_file_kiem(goc: Path, cfg: CauHinhLuong, ket_qua: list[KetQuaKiem], bi_chan: dict[int, str]) -> Path`
  - Đích `goc.with_name(f"{goc.stem.removesuffix('_da_kiem')}_da_kiem.xlsx")` (Review Focus 3); nạp `load_workbook(goc)`, sửa trong bộ nhớ, `save` đích.
  - Ô sửa: ghi giá trị mới, nền vàng `FFF2CC`, `Comment(f"Cũ: {cu} · theo MPLIS", "Kiểm trên MPLIS")`.
  - Cột mới ở `ws.max_column + 1` (tìm cột có tiêu đề `Kiểm trên MPLIS` ở dòng tiêu đề trước; có thì ghi đè cột đó): tiêu đề đậm ở `cfg.so_dong_tieu_de`; mỗi dòng: `trang_thai` hoặc `f"Bị chặn từ Excel: {bi_chan[r]}"`; trạng thái bắt đầu `CẦN XEM` hoặc `Bị chặn` tô `F8CBAD`.
  - `PermissionError` để nguyên cho nơi gọi bắt.

- [ ] **Step 1: Viết test hỏng**
  ```python
  def test_ghi_file_kiem_to_mau_ghi_chu_va_nap_lai_duoc(tmp_path):
      # tao_file NN 2 dòng; ket_qua: dòng 3 sửa dien_tich 696→700, dòng 4 "CẦN XEM: x"; bi_chan {5: "BR-03 ..."}
      f2 = ghi_file_kiem(f, cfg, ket_qua, bi_chan)
      assert f2.name == f"{f.stem}_da_kiem.xlsx" and load_workbook(f)[cfg.sheet]["F3"].value == 696   # gốc không đổi
      ws = load_workbook(f2)[cfg.sheet]
      assert ws["F3"].value == 700 and ws["F3"].fill.fgColor.rgb.endswith("FFF2CC") and "Cũ: 696" in ws["F3"].comment.text
      # cột "Kiểm trên MPLIS": dòng 3 "Đã sửa theo MPLIS: diện tích", dòng 4 "CẦN XEM: x" nền F8CBAD, dòng 5 "Bị chặn từ Excel: BR-03 ..."
      lo = nap_lo_luong(f2, cfg)
      assert len(lo.dong) == 2 and lo.dong[0].gia_tri["dien_tich"] == 700
      assert ghi_file_kiem(f2, cfg, ket_qua, bi_chan) == f2   # kiểm lại file đã kiểm: cùng tên, không thêm cột thứ hai
  ```
- [ ] **Step 2: Chạy** `uv run pytest -q tests/test_kiem_mplis.py::test_ghi_file_kiem_to_mau_ghi_chu_va_nap_lai_duoc` → FAIL (import).
- [ ] **Step 3: Viết `infra/excel_kiem.py`** theo Interfaces (dùng `openpyxl.styles.PatternFill`, `Font`, `openpyxl.comments.Comment`).
- [ ] **Step 4: Chạy** lại → PASS.
- [ ] **Step 5: Commit** `git commit -m "Kiểm trên MPLIS: ghi file _da_kiem.xlsx"`

### Task 3: Tra MPLIS và điều phối cả file (mplis + core)

**Files:**
- Modify: `src/tiep_nhan/mplis/port.py` (LuongPort), `src/tiep_nhan/mplis/ui_adapter.py`, `src/tiep_nhan/mplis/fake.py` (FakeLuong)
- Create: `src/tiep_nhan/core/kiem_mplis.py`
- Test: `tests/test_kiem_mplis.py` (thêm)

**Interfaces:**
- Consumes: Task 1 `TrenMplis`, `doi_chieu`, `KetQuaKiem`; Task 2 `ghi_file_kiem`; có sẵn `LoLuong`, `ho_so_chua_tra(xa, so_to, so_thua)`, `ma_ho_so_da_lap_phieu(xa, ma_quy_trinh)`, `so_da_cap(ds)`, `HET_PHIEN` (`mplis/pages/tiep_nhan.py`), `API_TIM_THUA`, `API_TIM_GCN` (`api_ghi.py`), `tham_so_tim_thua`, `tham_so_tim_gcn`, `doc_het_trang`.
- Produces:
  - `LuongPort.tra_mplis(self, cfg: CauHinhLuong, d: DongLuong) -> TrenMplis` (chỉ đọc).
    Adapter: `self._can_api()` (bật "Chạy hoàn toàn trên giao diện" → `KhongDungApi`); xã từ `cfg.hang_so["xa"]` qua `self.dm.anh_xa("xa", …)`.
    Có `so_thua`+`dien_tich` trong `cfg.cot` (đất NN): tra thửa (`thua_co`, `dien_tich` của bản ghi đúng tờ/thửa), tra GCN (`so_gcn_hien_hanh` = số bản ghi `isLastest`; đúng 1 thì lấy `hoTenChu`, `soPhatHanh`), `ho_so_mo` = `ho_so_chua_tra(...)`.
    Có `ma_phat_hanh` (chung cư): `so_ph_moi_da_cap` = số cột Z (đã `chuan_ma_phat_hanh`) có trong `so_da_cap([so])`.
  - `FakeLuong.tren_mplis_san: dict[int, TrenMplis]` (theo `excel_row`), `loi_tra_mplis: dict[int, Exception]`; `tra_mplis` trả mặc định `TrenMplis()`.
  - `core/kiem_mplis.py`:
    ```python
    def kiem_lo(lo: LoLuong, port: LuongPort, store: StateStore, tien_do: Callable[[int, int], None] = lambda i, n: None,
                should_stop: Callable[[], bool] = lambda: False) -> tuple[Path, Counter[str]]
    ```
    Chung cư (`ma_quy_trinh` trong `hang_so`): gọi `ma_ho_so_da_lap_phieu` một lần, dòng có Mã hồ sơ trong đó thì thêm `"phiếu của hồ sơ <số>"` vào `ho_so_mo`.
    Mỗi dòng: lỗi có `HET_PHIEN` trong chữ → raise ngay (Review Focus 1); lỗi khác → `KetQuaKiem(r, f"CẦN XEM: không tra được MPLIS ({che_so_trong_chu(...)[:150]})", {})` (Review Focus 2). Dòng chỉ có trong `lo.van_de` (lỗi, không có `DongLuong`) → `bi_chan`. Dừng theo `should_stop` → không ghi file, raise `RuntimeError("Đã dừng, chưa ghi file")`.
    Trước khi tra, đọc `store.get(d.key)` (tham số mới `store: StateStore`): `trang_thai.ket_thuc` → `Đã chạy xong (hồ sơ <ma>)`; trạng thái khác `CHO`/`LOI` → `Đang dở trên MPLIS (hồ sơ <ma>)`; hai loại này không tra MPLIS.
    Chữ ký đầy đủ: `kiem_lo(lo, port, store, tien_do=..., should_stop=...)`.
    Counter khóa `"khớp"`, `"đã sửa"`, `"cần xem"`, `"bị chặn"`, `"đã chạy"`.

- [ ] **Step 1: Viết test hỏng** (FakeLuong, không mạng)
  ```python
  def test_kiem_lo_ghi_file_dem_dung_va_dong_loi_tra_khong_dung_ca_file(tmp_path):
      # NN 3 dòng: r3 khớp, r4 tren_mplis_san dien_tich lệch 1% → sửa, r5 loi_tra_mplis RuntimeError("mạng") → CẦN XEM
      f2, dem = kiem_lo(lo, FakeLuong(...), store)
      assert dem == Counter({"khớp": 1, "đã sửa": 1, "cần xem": 1}) and f2.exists()
  def test_kiem_lo_het_phien_thi_dung_khong_ghi_file(tmp_path):   # loi_tra_mplis {r: RuntimeError(HET_PHIEN)} → raises, không có file _da_kiem
  def test_kiem_lo_chung_cu_ma_ho_so_tren_phieu_thi_can_xem(tmp_path):  # FakeLuong(phieu_san={ma: "1210312026003477"})
  def test_kiem_lo_dong_tool_da_chay_khong_tra_mplis(tmp_path):         # store.mark THANH_CONG "BN-1" → "Đã chạy xong (hồ sơ BN-1)", port không được gọi cho dòng đó
  ```
- [ ] **Step 2: Chạy** `uv run pytest -q tests/test_kiem_mplis.py -k kiem_lo` → FAIL.
- [ ] **Step 3: Viết port + FakeLuong + adapter `tra_mplis` + `core/kiem_mplis.py`** theo Interfaces.
- [ ] **Step 4: Chạy** `uv run pytest -q` → toàn bộ PASS (Protocol mới không làm hỏng test cũ).
- [ ] **Step 5: Commit** `git commit -m "Kiểm trên MPLIS: tra MPLIS chỉ đọc và điều phối cả file"`

### Task 4: E2E trên MPLIS giả

**Files:**
- Modify: `tests/e2e/mplis_gia.py` (thêm xử lý `AdvancedSearchGiayChungNhan` trước khối tra hồ sơ: trả GCN của `THUA[(thửa, tờ)]["gcn"]` với `isLastest` (GCN đầu), `hoTenChu` = `" và ".join(chuSuDung)`, `soPhatHanh`)
- Test: `tests/e2e/test_luong_e2e.py` (thêm)

**Interfaces:**
- Consumes: Task 3 `kiem_lo`, fixture `mplis`, `gia`, `nap`.

- [ ] **Step 1: Viết test hỏng**
  ```python
  def test_kiem_tren_mplis_dat_nong_nghiep(mplis, gia, store, tmp_path):
      # DONG_NN (thửa 1075/57, MPLIS 696) với dien_tich=690 (lệch <1%) → sửa; NN_2 (1076/57) với dien_tich=500 → CẦN XEM
      f2, dem = kiem_lo(lo, mplis, store)
      assert dem["đã sửa"] == 1 and dem["cần xem"] >= 1
      assert not [p for p, _ in gia.nhan if p.endswith("/ghi") or "TiepNhanHoSo" in p]   # không lệnh ghi nào
  ```
  (GCN hiện hành của 1075/57 trong MPLIS giả là `BC 000009` còn cột L là `BC 000001` → dòng đó CẦN XEM vì GCN khác; chỉnh dữ liệu test cho dòng "sửa" dùng `gcn_cu` chứa `BC 000009`.)
- [ ] **Step 2: Chạy** `uv run pytest -q -m e2e -k kiem_tren_mplis` → FAIL.
- [ ] **Step 3: Thêm xử lý giả trong `mplis_gia.py`.**
- [ ] **Step 4: Chạy** `uv run pytest -q -m e2e` → toàn bộ PASS.
- [ ] **Step 5: Commit** `git commit -m "Kiểm trên MPLIS: e2e trên MPLIS giả"`

### Task 5: Nút trong giao diện + tài liệu

**Files:**
- Modify: `src/tiep_nhan/app/worker.py` (thêm `KiemWorker`), `src/tiep_nhan/app/man_luong.py` (TabLuong), `docs/luong-chuyen-nhuong.md`, `plan.md`
- Test: `tests/test_app.py` (thêm)

**Interfaces:**
- Consumes: Task 3 `kiem_lo`; có sẵn `Phien.tao_port`, `p.dang_chay`, `hop_xac_nhan`, `hop_thong_bao`, `_mo`, `TabLuong.mo_file`.
- Produces:
  - `KiemWorker(QThread)`: `tien_do = Signal(int, int)`, `xong = Signal(str, dict)` (đường dẫn, đếm), `loi = Signal(str)`; `__init__(self, lo: LoLuong, store: StateStore, tao_port)`; `run`: `with tao_port() as m: m.cho_dang_nhap(); kiem_lo(...)`; `PermissionError` → `loi.emit("Hãy đóng file … trong Excel rồi bấm lại.")` (Review Focus 4); lỗi khác → `loi.emit(che_so_trong_chu(str(e)))`.
  - `TabLuong.nut_kiem: NutPhu("Kiểm trên MPLIS")` đặt cạnh `nut_khac` trong khung file; bật khi `self.lo and self.lo.dong and not p.dang_chay` (cập nhật trong `_cap_nhat_nut`); trong lúc kiểm: `p.dang_chay = True`, hiện `self.tien_do` với format `"%v/%m dòng"`.
  - Xong: `hop_xac_nhan(self, "Đã kiểm trên MPLIS", "<N> khớp · <M> đã sửa · <K> cần xem" (thêm " · <D> đã chạy" khi D > 0), [("File", tên)], "Nạp file đã kiểm", nut_huy="Mở thư mục")` — đồng ý → `self.mo_file(path)`, không → `_mo(path.parent)`.

- [ ] **Step 1: Viết test hỏng** (monkeypatch `man_luong.kiem_lo` hoặc dùng FakeLuong có `tren_mplis_san`; monkeypatch `man_luong.hop_xac_nhan` trả True)
  ```python
  def test_tab_luong_kiem_tren_mplis_nap_file_da_kiem(qtbot, tmp_path, monkeypatch):
      t.mo_file(f); assert t.nut_kiem.isEnabled()
      t.kiem_mplis(); qtbot.waitUntil(lambda: not p.dang_chay, timeout=5000)
      assert t.ten_file.text().endswith("_da_kiem.xlsx")       # đã nạp file mới
  def test_tab_luong_kiem_tren_mplis_file_dang_mo_bao_dong_file(...):   # kiem_lo raise PermissionError → hop_thong_bao có "đóng file"
  ```
- [ ] **Step 2: Chạy** `uv run pytest -q tests/test_app.py -k kiem_tren_mplis` → FAIL.
- [ ] **Step 3: Viết `KiemWorker`, nút và xử lý trong `TabLuong`; thêm mục "Kiểm trên MPLIS" vào `docs/luong-chuyen-nhuong.md` (quy tắc ngưỡng, file kết quả) và một dòng vào `plan.md`.**
- [ ] **Step 4: Chạy** `uv run pytest -q` và `uv run pytest -q -m e2e` → PASS; `uvx ruff check src tests --select F` sạch; chụp màn hình tab (offscreen) xem nút đặt đúng chỗ.
- [ ] **Step 5: Commit** `git commit -m "Kiểm trên MPLIS: nút trên màn Luồng"`
