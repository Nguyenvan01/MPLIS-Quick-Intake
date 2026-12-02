# 3 tab "thả file là chạy" — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Đưa luồng Nhà ở liền kề (luồng cũ) vào một tab cạnh Chung cư và Đất nông nghiệp, mỗi tab chỉ còn: thả file → bảng (lỗi trong bảng) → nút Chạy thử / Chạy thật; bỏ 5 màn "Các bước của lô".

**Architecture:** `TabLienKe` kế thừa `TabLuong` (khung file, chip lọc, ô tìm, tiến độ, Dừng, Xuất) và thay phần nạp/chạy bằng luồng cũ: `Phien.nap()` (nap_lo) + `Worker` (Runner). Bảng ánh xạ của `ManDanhMuc` thành hộp thoại `HopAnhXa`. Thanh bên còn 3 mục: Tiếp nhận hồ sơ (`ManLuong`), Lịch sử, Cài đặt. Không đổi `core/`, `mplis/`, `domain/` trừ `THU_TU`.

**Tech Stack:** Python 3.13, PySide6, pytest-qt (offscreen), FakeMplis / FakeLuong.

**Spec:** `docs/superpowers/specs/2026-12-02-tab-lien-ke-design.md`

## Global Constraints

- Thay đổi chỉ ở `src/tiep_nhan/app/`, `config/luong/lien_ke.toml` (tên), `domain/luong.py::THU_TU` (thứ tự), test và docs. Không sửa `core/runner.py`, `mplis/ui_adapter.py`, `mplis/pages/*`, mẫu Excel liền kề.
- Thứ tự và tên tab: **"Nhà ở liền kề", "Chung cư", "Đất nông nghiệp"**.
- Hai nút **"Chạy thử"** và **"Chạy thật"** ở cả 3 tab; Chạy thật luôn qua `hop_xac_nhan(..., kieu="chay_that")`.
- Liền kề: lô còn `Lo.co_loi` (kể cả giá trị chưa ánh xạ) → **cả hai nút khoá**, tooltip nêu lý do; còn cảnh báo mà `Settings.cho_chay_khi_canh_bao` tắt → cũng khoá.
- Không làm mất `trang_thai.sqlite3`, lịch sử lô, `danh_muc.toml`. Chỉ `StateStore.reset`/`mark` như code cũ đang dùng.
- Chữ hiển thị tiếng Việt có dấu; CCCD/số giấy tờ trong ghi chú luôn qua `che_so_trong_chu` / `che_so_giay_to`.
- Mỗi commit: `uv run pytest -q` xanh và `uvx ruff check src tests --select F` sạch (CI chạy lệnh này).
- Commit message kết thúc bằng `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. Đổi Người xử lý sau khi nạp file, rồi bấm chạy → hồ sơ phải mang người xử lý mới (nạp lại lô), và danh sách "chạy lại" đang chờ vẫn giữ đúng các hồ sơ đó. (Test ở Task 4.)
2. Thả nhầm file (file đang mở/hỏng, hay file Chung cư vào tab Liền kề) → báo trong khung file, hai nút khoá, không văng lỗi. (Task 3.)
3. Đang chạy mà thả file / chọn file / mở lô từ Lịch sử → bị bỏ qua, không thay lô giữa chừng. (Task 4, Task 5.)
4. File đã chạy với chế độ gộp khác mặc định Cài đặt → dùng lại chế độ gộp + sheet của lô gần nhất trong Lịch sử để khoá hồ sơ khớp, dòng đã xong hiện đã xong. (Task 3.)
5. Ghi chú lỗi có số CCCD → bảng chỉ hiện bản đã che. (Task 3.)

---

### Task 1: Cài đặt có Chế độ gộp và Quy trình

**Files:**
- Modify: `src/tiep_nhan/app/screens.py` (`ManCaiDat.__init__`, `ManCaiDat._luu`)
- Test: `tests/test_app.py`

**Interfaces:**
- Produces: `ManCaiDat.che_do_gom: QComboBox` (data = `CheDoGom` value str), `ManCaiDat.quy_trinh: QComboBox` (data `"2"` / `"1"`), lưu vào `Settings.che_do_gom`, `Settings.quy_trinh`.

- [ ] **Step 1: Write the failing test**

```python
def test_cai_dat_che_do_gom_va_quy_trinh_luu_ngay(cua_so):
    m = cua_so.man[S.CAI_DAT]
    m.che_do_gom.setCurrentIndex(m.che_do_gom.findData("ma_dau_vao"))
    m.quy_trinh.setCurrentIndex(m.quy_trinh.findData("1"))
    s = Settings.load()
    assert s.che_do_gom == "ma_dau_vao" and s.quy_trinh == "1"
```

- [ ] **Step 2:** `uv run pytest -q tests/test_app.py -k che_do_gom_va_quy_trinh` → FAIL (`AttributeError: che_do_gom`).
- [ ] **Step 3: Implement.** Hai combo đặt trong thẻ "Giá trị mặc định của hồ sơ" (dưới Thời hạn mặc định), nhãn **"Chế độ gộp"** (mục "Mỗi dòng một hồ sơ" = `moi_dong`, "Gộp các dòng cùng Mã đầu vào" = `ma_dau_vao`) và **"Quy trình 1.012787"** (mục "Chủ đầu tư nộp nhiều hồ sơ (từ 30 hồ sơ trở lên)" = `"2"`, "Cấp đơn lẻ (dưới 30 hồ sơ)" = `"1"`) — chép nhãn từ `ManLoMoi`. Chọn sẵn theo Settings; `currentIndexChanged` → `self._luu()`; `_luu` ghi `s.che_do_gom = self.che_do_gom.currentData()`, `s.quy_trinh = self.quy_trinh.currentData()`. Mô tả phụ dưới Chế độ gộp: "Dùng cho file Nhà ở liền kề mới; file đã chạy giữ chế độ của lần chạy trước."
- [ ] **Step 4:** chạy lại test → PASS; `uv run pytest -q` xanh.
- [ ] **Step 5: Commit** (kèm file spec chưa commit): `git add docs/superpowers/specs/2026-12-02-tab-lien-ke-design.md docs/superpowers/plans/2026-12-02-tab-lien-ke.md src tests && git commit -m "Cài đặt: chế độ gộp và quy trình mặc định cho Nhà ở liền kề"`

---

### Task 2: Hai nút Chạy thử / Chạy thật, thứ tự tab mới

**Files:**
- Modify: `src/tiep_nhan/app/man_luong.py` (`TabLuong`), `src/tiep_nhan/domain/luong.py:18`, `config/luong/lien_ke.toml:4`
- Test: `tests/test_app.py` (sửa các test tab đang dùng `r_that`, `chay`, `bat_dau()`)

**Interfaces:**
- Produces (TabLuong, dùng lại ở Task 4):
  - `nut_thu: NutPhu` ("Chạy thử"), `nut_that: NutChinh` ("Chạy thật", `dat_chay_that(True)`); bỏ `r_thu`, `r_that`, `chay`.
  - `bat_dau(self, that: bool = False) -> None`.
  - `_khoa_khi_chay(self, that: bool, n: int) -> None` — phần giao diện đầu lượt chạy hiện nằm trong `bat_dau` (đặt `p.dang_chay/che_do_chay/tien_do`, ẩn hai nút + Xuất, hiện Dừng + thanh tiến độ `cheDo`, `self.doi()`).
  - `_hien_nut_chay(self, hien: bool) -> None` — ẩn/hiện cả hai nút (thay mọi `self.chay.show()/hide()`).
  - `_ly_do_khoa(self) -> str` — "" nếu chạy được; TabLuong trả "Chọn file có dòng chạy được trước" / "" ; `_cap_nhat_nut` đặt `setEnabled(not ly_do)` và tooltip = lý do cho cả hai nút.
  - Hook giao diện cho lớp con: thuộc tính lớp `CO_KIEM = True` (False thì ẩn nút Kiểm trên MPLIS), `NHAN_CAN_BO = "Người nhận bước Thụ lý (Chuyển phân công)"`, phương thức `_nut_trong(self) -> QWidget` (nút bên phải khung file khi chưa có file; TabLuong trả `nut_cfg`), `_dung_duoc(self) -> bool` (TabLuong: `self.cfg.san_sang`). Bỏ nhánh `luong_cu` (thẻ "Mở Lô mới →", `nut_sang`).
- `THU_TU = ("lien_ke", "chung_cu", "dat_nong_nghiep")`; `lien_ke.toml`: `ten = "Nhà ở liền kề"`.
- Thẻ "Thiết lập chạy" chỉ còn ô người nhận (không còn cột Chế độ).

- [ ] **Step 1: Write the failing tests** (sửa `test_man_luong_ba_tab_va_chay_thu`; thay `r_that.setChecked(True); bat_dau()` bằng `bat_dau(that=True)` và `chay.isEnabled()` bằng `nut_thu.isEnabled()` ở mọi test tab)

```python
    assert [b.text() for b in m.nut_tab] == ["Nhà ở liền kề", "Chung cư", "Đất nông nghiệp"]
    ...
    assert cc.nut_thu.isEnabled() and cc.nut_that.isEnabled()
    assert cc.nut_thu.text() == "Chạy thử" and cc.nut_that.text() == "Chạy thật"
    cc.bat_dau()
```

```python
def test_tab_luong_chua_co_file_hai_nut_khoa_co_ly_do(qtbot, tmp_path, monkeypatch):
    w, p = _man_luong(qtbot, tmp_path, monkeypatch, lambda: nullcontext(None))
    t = w.man[S.LUONG].tabs["chung_cu"]
    assert not t.nut_thu.isEnabled() and not t.nut_that.isEnabled()
    assert t.nut_that.toolTip() == "Chọn file có dòng chạy được trước"
```

Ở Task 2 tab `lien_ke` vẫn là `TabLuong` của luồng cũ: bỏ dòng `nut_sang.click()` trong test; khẳng định `not m.tabs["lien_ke"].nut_thu.isEnabled()`.

- [ ] **Step 2:** `uv run pytest -q tests/test_app.py -k "luong or tab"` → FAIL (`nut_thu` chưa có, tên tab cũ).
- [ ] **Step 3: Implement** theo Interfaces. `bat_dau(that)` giữ nguyên nội dung xác nhận và `LuongWorker`; phần giao diện gọi `_khoa_khi_chay`. `_xong`/`_kiem_het` gọi `_hien_nut_chay(True)`. Hàng nút: `hang_nut(lay, self.nut_xuat, self.dung, self.nut_thu, self.nut_that, trai=(self.tom_tat,))`.
- [ ] **Step 4:** `uv run pytest -q` xanh; ruff F sạch.
- [ ] **Step 5: Commit** `"Tab luồng: hai nút Chạy thử / Chạy thật; thứ tự Nhà ở liền kề, Chung cư, Đất nông nghiệp"`

---

### Task 3: TabLienKe — nạp file, bảng hồ sơ, ánh xạ danh mục

**Files:**
- Create: `src/tiep_nhan/app/tab_lien_ke.py`
- Modify: `src/tiep_nhan/app/man_luong.py` (`ManLuong.__init__`: tab `lien_ke` là `TabLienKe`, import cục bộ trong hàm để tránh vòng import), `src/tiep_nhan/app/screens.py` (thêm `HopAnhXa`)
- Test: `tests/test_app.py`

**Interfaces:**
- Consumes: hook của Task 2; `Phien.nap()`, `Phien.file/sheet/che_do/can_bo/ket_qua/can_chay/da_reset`; `StateStore.ds_lo()`, `StateStore.get(key)`; `TRANG_THAI_THEO_ENUM`; `ten_sheet`; `DanhMuc.chua_anh_xa`.
- Produces:
  - `class TabLienKe(TabLuong)` — `__init__(self, p: Phien, doi: Callable[[], None])` gọi `super().__init__(p, "lien_ke", doi)`; `CO_KIEM = False`; `NHAN_CAN_BO = "Người xử lý tác vụ tiếp theo"`; `_dung_duoc() -> True`; `_nut_trong()` trả `nut_mau` (NutChu "Tải file mẫu", hành vi = `ManLoMoi._tai_mau`, câu cuối thông báo đổi thành "…rồi thả file này vào tab Nhà ở liền kề.").
  - `mo_file(self, f: Path, sheet: str | None = None, che_do: CheDoGom | None = None) -> None` — bỏ qua khi `p.dang_chay`. Khi `sheet/che_do` là None: lấy từ lô mới nhất trong `p.store.ds_lo()` có `file == str(f)` (`sheet`, `che_do_gom`), không có thì sheet = sheet đầu tiên mà `bo_dau(ten).startswith("phieu chuyen")`, không có thì sheet đầu; che_do = `CheDoGom(p.settings.che_do_gom)`. Đặt `p.file/sheet/che_do`, `p.can_bo = self._tai_khoan()`, `p.can_chay, p.da_reset = None, False`, `p.nap()`, `p.ket_qua` = `{k: (TRANG_THAI_THEO_ENUM.get(bg.trang_thai, bg.trang_thai.value), bg.ghi_chu, bg.ma_ho_so)}` cho mọi hồ sơ có `bg.so_lan`, rồi `hien_lo()`. Cảnh báo BR-03 (dòng trùng tờ/thửa bị loại) hiện `hop_thong_bao` như `ManLoMoi.mo_file`.
  - `hien_lo(self) -> None` — dựng lại khung file, bảng, dải ánh xạ, tóm tắt từ `p.lo` + `p.ket_qua`.
  - `_tai_khoan(self) -> str` — `can_bo.currentText().split(TACH_TEN)[0].strip()`.
  - `_nap_can_bo(self) -> None` — đổ combobox như `ManLoMoi.hien` (gần đây trước, rồi danh bạ sắp theo tên, dạng "tài khoản — họ tên", QCompleter MatchContains), giữ chữ đang gõ.
  - `anh_xa(self) -> None` — mở `HopAnhXa(self.p, self)` (`exec()`), sau đó `hien_lo()`.
  - `class HopAnhXa(QDialog)` trong `screens.py` — `__init__(self, p: Phien, parent: QWidget | None = None)`; bảng y như `ManDanhMuc` (cột Trường / Chữ trong Excel / Số hồ sơ / Giá trị trên MPLIS, combo tìm được); nút "Lưu" gọi `luu() -> None`: thêm ánh xạ, `dm.luu(dm_path)`, `p.nap()`, còn thiếu thì dựng lại bảng, hết thì `accept()`. Nút "Đóng" = `reject()`.
- Bảng: mỗi hồ sơ một dòng — cột Dòng = `", ".join(map(str, hs.excel_rows))`, Hồ sơ = `f"Tờ {so_to}, thửa {so_thua} · {ten_chu}"` (item cột 1 giữ `KHOA = hs.key`), Trạng thái = "Lỗi" nếu dòng của hồ sơ có vấn đề `muc == "loi"`, không thì `p.ket_qua[key][0]` hoặc "Chờ"; Ghi chú = các vấn đề `"Lỗi BR-xx: …"/"Cảnh báo BR-xx: …"` hoặc ghi chú kết quả, luôn qua `che_so_trong_chu`. Dòng Excel có lỗi mà không thuộc hồ sơ nào → dòng "Lỗi", Hồ sơ "Dòng bị chặn". Lỗi cấp file (`excel_row == 0`) → nhãn khung file "File chưa dùng được", tóm tắt, `hop_thong_bao(..., "loi")`. `self.hang: dict[key, row]`.
- Dải ánh xạ `self.dai_anh_xa` (ẩn khi không thiếu): chữ `f"{n} giá trị trong Excel chưa ánh xạ danh mục MPLIS"` + nút "Ánh xạ…" → `anh_xa()`.

- [ ] **Step 1: Write the failing tests** (helper mới thay `_nap`/`_het_loi` cũ)

```python
def _tab(w):
    return w.man[S.LUONG].tabs["lien_ke"]

def _nap(w, f):
    t = _tab(w)
    t.can_bo.setCurrentText("ndanh.tnmt")
    t.mo_file(f)
    _du_so(w)

def _het_loi(w):
    h = S.HopAnhXa(w.phien)
    for r in range(h.bang.rowCount()):
        h.bang.cellWidget(r, 3).setCurrentText("Giá trị A")
    h.luu()
    _du_so(w)
    _tab(w).hien_lo()

def test_lien_ke_nap_file_hien_bang_va_dai_anh_xa(cua_so, mau):
    _nap(cua_so, mau)
    t = _tab(cua_so)
    assert t.bang.rowCount() == 3 and t.bang.item(0, 1).text().startswith("Tờ ") and "|" not in t.bang.item(0, 1).text()
    assert not t.dai_anh_xa.isHidden() and "chưa ánh xạ" in t.dai_anh_xa_chu.text()
    assert not t.nut_thu.isEnabled() and not t.nut_that.isEnabled() and "lỗi chặn" in t.nut_that.toolTip()
    assert cua_so.phien.lo.ho_so[0].dau.can_bo == "ndanh.tnmt"

def test_lien_ke_anh_xa_xong_thi_mo_nut_va_luu_danh_muc(cua_so, mau):
    _nap(cua_so, mau)
    _het_loi(cua_so)
    t = _tab(cua_so)
    assert cua_so.phien.dm_path.exists() and t.dai_anh_xa.isHidden()
    assert t.nut_thu.isEnabled() and t.nut_that.isEnabled()

def test_lien_ke_file_moi_dung_mac_dinh_cai_dat(cua_so, mau):
    cua_so.phien.settings.che_do_gom = "ma_dau_vao"
    _tab(cua_so).mo_file(mau)
    assert cua_so.phien.che_do is CheDoGom.THEO_MA_DAU_VAO and cua_so.phien.sheet  # sheet tự chọn

def test_lien_ke_file_da_chay_dung_lai_che_do_gom_va_sheet_cua_lich_su(cua_so, mau):  # Review Focus 4
    p = cua_so.phien
    ten = load_workbook(mau).sheetnames[0]
    p.store.ghi_lo(str(mau), "Chạy thật", 3, "", [], che_do_gom="ma_dau_vao", sheet=ten)
    p.settings.che_do_gom = "moi_dong"
    _tab(cua_so).mo_file(mau)
    assert p.che_do is CheDoGom.THEO_MA_DAU_VAO and p.sheet == ten

def test_lien_ke_mo_lai_file_hien_trang_thai_da_chay(cua_so, mau):
    _nap(cua_so, mau)
    k = cua_so.phien.lo.ho_so[0].key
    cua_so.phien.store.mark(k, TrangThai.THANH_CONG, "xong", "HS-1")
    _tab(cua_so).mo_file(mau)
    t = _tab(cua_so)
    assert t.bang.item(t.hang[k], 2).text() == "Thành công" and t.bang.item(t.hang[k], 3).text() == "HS-1"

def test_lien_ke_file_khong_doc_duoc_bao_trong_khung(cua_so, tmp_path, monkeypatch):  # Review Focus 2
    from tiep_nhan.app import tab_lien_ke
    bao = []
    monkeypatch.setattr(tab_lien_ke, "hop_thong_bao", lambda *a, **k: bao.append(a))
    hong = tmp_path / "hong.xlsx"
    hong.write_bytes(b"khong phai excel")
    t = _tab(cua_so)
    t.mo_file(hong)
    assert t.nhan_file.text() == "Không đọc được" and not t.nut_thu.isEnabled()

def test_lien_ke_file_sai_mau_bao_loi_cap_file(cua_so, tmp_path, monkeypatch):  # Review Focus 2
    from tiep_nhan.app import tab_lien_ke
    from .test_luong import DONG_CC, cau_hinh, tao_file
    bao = []
    monkeypatch.setattr(tab_lien_ke, "hop_thong_bao", lambda _w, td, nd, *a, **k: bao.append(td))
    t = _tab(cua_so)
    t.mo_file(tao_file(tmp_path, cau_hinh("chung_cu"), [DONG_CC]))
    assert bao == ["File chưa dùng được"] and not t.nut_that.isEnabled()

def test_lien_ke_ghi_chu_loi_che_so_cccd(cua_so, mau, tmp_path):  # Review Focus 5
    # sửa một ô CCCD trong file mẫu thành giá trị sai dạng có 12 chữ số để sinh lỗi có số trong nội dung
    ...
    assert "001234567890" not in " ".join(t.bang.item(r, 4).data(S.KHOA) or "" for r in range(t.bang.rowCount()))
```

Chép sang (đổi đường vào thành `_tab(w).mo_file`) hai test cũ: `test_nap_file_trung_to_thua_thi_bao_va_loai_dong_trung` (patch `tab_lien_ke.hop_thong_bao`) và `test_tai_file_mau` (bấm `_tab(w).nut_mau`, patch `tab_lien_ke.QFileDialog`). Test CCCD: trước khi viết, đọc `domain/rules.py` để chọn ô sinh lỗi có in số CCCD; nếu không lỗi nào in số thì dùng một ghi chú kết quả trong store (`store.mark(k, TrangThai.LOI, "CCCD 001234567890 sai", "")`) rồi `mo_file`.

- [ ] **Step 2:** `uv run pytest -q tests/test_app.py -k lien_ke` → FAIL (tab chưa phải TabLienKe).
- [ ] **Step 3: Implement** theo Interfaces. Thả file khi đang chạy thì bỏ qua (`dropEvent` của TabLuong đã chặn). `ten_sheet` lỗi (`OSError, BadZipFile, InvalidFileException, KeyError`) → khung file hiện tên file, nhãn "Không đọc được", phụ đề lý do (≤120 ký tự), bảng trống, hai nút khoá với tooltip "Chọn file đọc được trước". Gọi `_nap_can_bo()` trong `__init__` và trong `ManLuong.hien()`.
- [ ] **Step 4:** `uv run pytest -q` xanh; ruff F sạch.
- [ ] **Step 5: Commit** `"Tab Nhà ở liền kề: thả file là có bảng hồ sơ, lỗi trong bảng, ánh xạ danh mục bằng hộp thoại"`

---

### Task 4: TabLienKe — chạy, dừng, xuất, chạy lại

**Files:**
- Modify: `src/tiep_nhan/app/tab_lien_ke.py`
- Test: `tests/test_app.py`

**Interfaces:**
- Consumes: `TabLuong._khoa_khi_chay`, `_hien_nut_chay`, `_hoi_so` (dùng `self.worker.tra_loi`), `_dung`, `_xong`; `Worker(ho_so, store, tao_port, opts)` với tín hiệu `event(k, st, note, ma)`, `hoi_so`, `danh_ba(dict)`, `finished`; `RunOptions(dry_run, tai_khoan, tim_trung_truoc)`; `xuat_ket_qua(lo, ket_qua)`.
- Produces:
  - `_ly_do_khoa(self) -> str` — theo thứ tự: không có lô/hồ sơ → "Chọn file đọc được trước"; `lo.co_loi` → `f"Lô còn {n} lỗi chặn. Sửa trong Excel rồi thả lại file"` (thêm `" hoặc bấm Ánh xạ…"` khi chỉ còn lỗi chưa ánh xạ); cảnh báo + `not cho_chay_khi_canh_bao` → "Lô còn cảnh báo và Cài đặt đang không cho chạy khi có cảnh báo"; còn lại "".
  - `bat_dau(self, that: bool = False) -> None` — bỏ qua khi `p.dang_chay` hoặc `_ly_do_khoa()`. Nếu `_tai_khoan() != p.can_bo`: cập nhật `p.can_bo`, `p.nap()`, ánh xạ lại `p.can_chay` theo key, `hien_lo()`. Lưu người xử lý vào đầu `settings.ds_can_bo` và `save()`. `ho_so = p.can_chay or p.lo.ho_so` (`None` = cả lô); `con` = hồ sơ có trạng thái store không thuộc `(CAN_KIEM_TRA, THANH_CONG, DA_CO_SAN, DA_CHUYEN_NGUOI_KHAC)`. Chạy thật: `hop_xac_nhan(self, f"Chạy thật {len(con)} hồ sơ?", "Tool sẽ Lưu {n} hồ sơ lên MPLIS. Hồ sơ đã lưu không xóa được từ tool.", [File, Hệ thống, Tài khoản, Người xử lý tiếp theo, Tra trùng], f"Chạy thật {len(con)} hồ sơ", kieu="chay_that")` — giống hệt `ManChay.bat_dau`. `opts = RunOptions(dry_run=not that, tai_khoan=s.username, tim_trung_truoc=s.tim_trung_truoc or p.da_reset)`. `self.chay_keys = [hs.key for hs in ho_so]`; dòng của chúng về "Chờ"; `_khoa_khi_chay(that, len(ho_so))`; `self.worker.start()`.
  - `_su_kien` (ghi đè): ngoài cập nhật dòng, `st != "Đang chạy"` thì `p.ket_qua[k] = (st, note, ma)`; tiến độ đếm trên `chay_keys`.
  - `_xong` (ghi đè): `p.store.ghi_lo(str(p.file), "Chạy thật"|"Chạy thử", len(chay_keys), tom_tat, chay_keys, che_do_gom=p.che_do.value, sheet=p.sheet or "")`; `p.can_chay, p.da_reset = None, False`; ẩn dải chạy lại; `QApplication.alert` khi cửa sổ không active; rồi `super()._xong()`.
  - `xuat(self) -> None` (ghi đè) — `xuat_ket_qua(p.lo, p.ket_qua)`; PermissionError → "Hãy đóng file kết quả trong Excel rồi bấm lại."; xong → `hop_xac_nhan(self, "Đã xuất kết quả", str(d), [], "Mở thư mục")` → `_mo(d.parent)`.
  - Menu chuột phải trên bảng (`SelectionMode.ExtendedSelection`, chọn nhiều dòng): "Chép mã hồ sơ", "Chép Tờ/thửa", "Mở ảnh form", "Mở trace" (theo dòng bấm, `tep_trong_ghi_chu`), "Chạy lại N hồ sơ đã chọn" (N = số dòng chọn có trạng thái Lỗi/Cần kiểm tra; khoá khi 0 hoặc đang chạy).
  - `chay_lai(self, keys: list[str]) -> None` — chép nguyên logic `ManKetQua.chay_lai` (giữ DANG_TAO, bỏ hồ sơ đã có mã kèm thông báo, xác nhận "Làm lại N hồ sơ"), thay `di_toi(CHAY)` bằng: dòng về "Chờ", `p.can_chay`/`p.da_reset = True`, hiện dải `self.dai_chay_lai` chữ `f"Lần chạy tới chỉ chạy lại {n} hồ sơ"` + nút "Bỏ" (`bo_chay_lai()`: `p.can_chay = None`, ẩn dải; `da_reset` giữ nguyên cho tới hết lượt chạy kế tiếp — hồ sơ đã reset vẫn được tra trùng).
  - Không giữ: giới hạn N hồ sơ, nhật ký, khung ảnh lớn.

- [ ] **Step 1: Write the failing tests** (chép từ test cũ, đổi đường vào; `_chay(w, qtbot, that=False)` = patch `tab_lien_ke.hop_xac_nhan` → True, `_tab(w).bat_dau(that)`, `qtbot.waitUntil(lambda: not w.phien.dang_chay, timeout=30_000)`)

```python
def test_lien_ke_chay_thu_khong_luu_co_ket_qua_va_lich_su(cua_so, mau, qtbot, monkeypatch):
    _nap(cua_so, mau); _het_loi(cua_so); _chay(cua_so, qtbot, monkeypatch)
    t = _tab(cua_so)
    assert cua_so.fake.so_lan_luu == 0 and [t.bang.item(r, 2).text() for r in range(3)] == ["Chạy thử"] * 3
    assert not t.nut_xuat.isHidden() and len(cua_so.phien.store.ds_lo()) == 1

def test_lien_ke_chay_that_phai_xac_nhan_dung_so_ho_so(cua_so, mau, monkeypatch):
    from tiep_nhan.app import tab_lien_ke
    _nap(cua_so, mau); _het_loi(cua_so)
    goi = []
    monkeypatch.setattr(tab_lien_ke, "hop_xac_nhan", lambda *a, **k: goi.append((a, k)) or False)
    _tab(cua_so).bat_dau(that=True)
    a, k = goi[0]
    assert a[1] == "Chạy thật 3 hồ sơ?" and a[4] == "Chạy thật 3 hồ sơ" and k["kieu"] == "chay_that"
    assert _tab(cua_so).worker is None and not cua_so.phien.dang_chay

def test_lien_ke_doi_nguoi_xu_ly_sau_khi_nap_thi_chay_voi_nguoi_moi(cua_so, mau, qtbot, monkeypatch):  # Review Focus 1
    _nap(cua_so, mau); _het_loi(cua_so)
    t = _tab(cua_so)
    k = cua_so.phien.lo.ho_so[1].key
    cua_so.phien.can_chay = [cua_so.phien.lo.ho_so[1]]
    t.can_bo.setCurrentText("moi.tnmt — Nguyễn Văn Mới")
    _chay(cua_so, qtbot, monkeypatch)
    assert cua_so.phien.can_bo == "moi.tnmt" and all(h.dau.can_bo == "moi.tnmt" for h in cua_so.phien.lo.ho_so if not h.dau.can_bo or h.key == k)
    assert [x["keys"] for x in cua_so.phien.store.ds_lo()] == [[k]]
    assert cua_so.phien.settings.ds_can_bo[0] == "moi.tnmt"
```

Ghi chú cho test trên: file mẫu có thể đã ghi sẵn cán bộ ở cột Excel; khẳng định đúng là "hồ sơ có ô cán bộ trống mang người mới" — đọc `mau` trước khi chốt assert.

Chép và chuyển (đổi `S.hop_*` → `tab_lien_ke.hop_xac_nhan`, `man_luong.hop_nhap`; `w.man[S.CHAY].ho_so_chay` → `_tab(w).chay_keys`; `m.chay_lai()` → `_tab(w).chay_lai([k])`):
`test_trung_so_thi_hoi_so_moi_va_di_tiep`, `test_trung_so_ma_huy_thi_can_kiem_tra`, `test_tra_loi_sai_dang_coi_nhu_bo_qua`, `test_lo_con_loi_khong_chay`, `test_chay_lai_khong_xoa_ho_so_da_co_ma`, `test_chay_lai_ho_so_dang_tao_giu_trang_thai_de_bat_buoc_tra_trung`, `test_chay_lai_mot_ho_so_chi_lay_dung_ho_so_do`, `test_danh_sach_nguoi_xu_ly_lay_tu_mplis_khi_chay_va_chon_theo_tai_khoan`, `test_dang_chay_khong_doi_duoc_file_hay_lo` (Review Focus 3: trong lúc chạy `mo_file(file_khac)` không đổi `p.file`, `bat_dau()` lần hai không tạo worker mới). Thêm:

```python
def test_lien_ke_chay_lai_hien_dai_va_bo_duoc(cua_so, mau, qtbot, monkeypatch):
    # sau một lượt chạy thật có hồ sơ Lỗi chưa có mã: chay_lai([k]) → dải hiện "Lần chạy tới chỉ chạy lại 1 hồ sơ",
    # p.can_chay == [hs k], p.da_reset; bấm Bỏ → p.can_chay is None, dải ẩn, p.da_reset vẫn True
    ...

def test_lien_ke_xuat_excel_ket_qua(cua_so, mau, qtbot, monkeypatch):
    # sau chạy thử: xuat() ghi <file>_ket_qua.xlsx, hỏi "Đã xuất kết quả", Mở thư mục → _mo(thư mục)
    ...
```

- [ ] **Step 2:** `uv run pytest -q tests/test_app.py -k lien_ke` → các test mới FAIL.
- [ ] **Step 3: Implement** theo Interfaces.
- [ ] **Step 4:** `uv run pytest -q` xanh (test cũ của màn Chạy/Kết quả vẫn chạy được vì màn cũ chưa xoá); ruff F sạch.
- [ ] **Step 5: Commit** `"Tab Nhà ở liền kề: Chạy thử / Chạy thật bằng luồng cũ, xuất kết quả, chạy lại từ menu chuột phải"`

---

### Task 5: Bỏ 5 màn của lô; thanh bên 3 mục; Lịch sử mở vào tab Liền kề

**Files:**
- Modify: `src/tiep_nhan/app/screens.py` (xoá `ManLoMoi`, `ManKiemTra`, `ManDanhMuc`, `_TheCheDo`, `ManChay`, `ManKetQua` và hàm/hằng/import chỉ chúng dùng; `MAN_HINH`; hằng màn), `src/tiep_nhan/app/main_window.py`, `src/tiep_nhan/app/man_luong.py` (`ManLuong`), `docs/wireframe.md`, `plan.md`
- Test: `tests/test_app.py` (xoá test của hành vi đã bỏ, sửa phần còn lại)

**Interfaces:**
- `LUONG, LICH_SU, CAI_DAT = range(3)`; `MAN_HINH = [("Tiếp nhận hồ sơ", ManLuong), ("Lịch sử", ManLichSu), ("Cài đặt", ManCaiDat)]`.
- `ManLuong.TIEU_DE = "Tiếp nhận hồ sơ"`, `MO_TA = "Chọn loại hồ sơ, thả file Excel vào rồi bấm Chạy thử hoặc Chạy thật."`; `ManLuong.mo_tab(self, ma: str) -> TabLuong` (chuyển trang + tích nút tab, trả tab).
- `ManLichSu.mo_lo = Signal(object)` — phát `dict` lô (Mở) hoặc `None` (Tạo lô mới). Một nút **"Mở lô"** thay cho "Mở kết quả" + "Chạy tiếp lô này"; bấm đúp và menu "Mở lô" cùng đường; bỏ qua khi `p.dang_chay`; file không còn → `hop_thong_bao("Không thấy file", …)` như cũ.
- `MainWindow`: nối `mo_lo` → `_mo_lo(x: dict | None)`: `di_toi(S.LUONG)`; `t = self.man[S.LUONG].mo_tab("lien_ke")`; nếu `x`: `t.mo_file(Path(x["file"]), sheet=x["sheet"] or None, che_do=CheDoGom(x["che_do_gom"]) if x["che_do_gom"] else None)`.
- Thanh bên: bỏ nhãn "CÁC BƯỚC CỦA LÔ", `SO_BUOC`, mốc tròn, `trang_thai_buoc`, đường kẻ; mọi mục vẽ icon (`excel`, `dong_ho`, `cai_dat`). Huy hiệu duy nhất: mục Tiếp nhận hồ sơ khi đang chạy, `f"{x}/{y}"` màu theo `CHE_DO[p.che_do_chay]`. Dải chế độ: `self.dai.dat(p.che_do_chay)`. Phím tắt Ctrl+1..3, Ctrl+, giữ.
- App mở vào Tiếp nhận hồ sơ, tab Nhà ở liền kề.

- [ ] **Step 1: Write the failing tests**

```python
def test_thanh_ben_chi_con_ba_muc_va_mo_vao_tab_lien_ke(cua_so):
    assert [cua_so.nav.item(i).text() for i in range(cua_so.nav.count())] == ["Tiếp nhận hồ sơ", "Lịch sử", "Cài đặt"]
    m = cua_so.man[S.LUONG]
    assert cua_so.stack.currentIndex() == S.LUONG and m.trang.currentWidget() is m.tabs["lien_ke"]

def test_lich_su_mo_lo_vao_tab_lien_ke_dung_che_do_gom_va_sheet(cua_so, mau, qtbot, monkeypatch):
    # chạy thử một lô ở chế độ ma_dau_vao, đổi Cài đặt về moi_dong, mở Lịch sử, chọn dòng, bấm "Mở lô"
    # → đang ở S.LUONG, tab lien_ke, p.che_do is THEO_MA_DAU_VAO, p.sheet đúng, bảng có kết quả "Chạy thử"
    ...

def test_lich_su_mo_lo_bo_danh_sach_chay_lai_cu(cua_so, mau, qtbot, monkeypatch):
    # p.can_chay đang có → mở lô từ Lịch sử → p.can_chay is None and not p.da_reset
    ...

def test_dang_chay_khong_mo_lo_tu_lich_su(cua_so, mau, qtbot, monkeypatch):  # Review Focus 3
    # p.dang_chay = True → bấm Mở lô → p.file không đổi
    ...

def test_dai_che_do_chi_hien_khi_dang_chay(cua_so, mau, qtbot, monkeypatch):
    # chưa chạy: dai ẩn; trong lúc chạy thật (giữ worker bằng hop_nhap chặn hoặc kiểm tra ngay sau bat_dau): dai hiện "that"
    ...
```

Xoá các test của hành vi đã bỏ (ghi lý do trong commit message): `test_xem_truoc_che_cccd`, `test_mac_dinh_la_chay_thu`, `test_gioi_han_chi_chay_dung_so_ho_so_con_lai`, `test_mo_lai_man_chay_luon_ve_chay_thu`, `test_xac_nhan_chay_that_neu_dung_so_ho_so` (đã thay ở Task 4), `test_ket_qua_mac_dinh_loc_ho_so_can_xu_ly_tay`, `test_ket_qua_tich_chon_cung_duoc_tinh_de_chay_lai`, `test_kiem_tra_loc_theo_the_loi`, `test_xoa_trong_lo_gan_day`, `test_xoa_the_lo_gan_day_xoa_moi_lan_chay_cua_file_do`, `test_khung_chon_file_gon_mot_hang`, `test_chon_quy_trinh_o_lo_moi_luu_vao_cai_dat` (thay bởi Task 1), `test_dai_che_do_chi_hien_o_man_chay_khi_chua_chay`, và bản cũ của các test đã chép ở Task 3–4. Sửa `_co_lich_su` và các test Lịch sử/xoá lịch sử/`test_dang_chay_khong_chay_lai_khong_luu_cai_dat` sang đường mới. Test chuyển cảnh giữ nguyên (đổi chỉ số màn nếu cần).

- [ ] **Step 2:** `uv run pytest -q tests/test_app.py` → test mới FAIL.
- [ ] **Step 3: Implement** theo Interfaces; dọn import thừa đến khi `uvx ruff check src tests --select F` sạch. `docs/wireframe.md`: thêm một đoạn đầu file "M2–M6 đã gộp vào tab Nhà ở liền kề (xem docs/superpowers/specs/2026-12-02-tab-lien-ke-design.md)". `plan.md`: thêm mục 6.12 "3 tab thả file là chạy" đã tick.
- [ ] **Step 4:** `uv run pytest -q` xanh; `uv run pytest -q -m e2e` xanh; ruff F sạch. Kiểm bằng mắt: chạy offscreen một script trong scratchpad dựng `MainWindow` với `FakeMplis`, nạp `tests/data/phieu_mau_an_danh.xlsx` vào tab Liền kề, `grab().save(png)` ở 3 trạng thái (trống, có file còn lỗi, sau chạy thử) và xem ảnh: không vỡ bố cục, chữ không bị cắt.
- [ ] **Step 5: Commit** `"Bỏ 5 màn của lô: thanh bên còn Tiếp nhận hồ sơ, Lịch sử, Cài đặt; Lịch sử mở lô vào tab Nhà ở liền kề"`
