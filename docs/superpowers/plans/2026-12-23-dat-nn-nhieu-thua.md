# Đất nông nghiệp nhiều thửa và một phần giấy — Kế hoạch thực hiện

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tab Đất nông nghiệp chạy được hồ sơ nhiều dòng (một GCN nhiều thửa), tự chọn "Chuyển quyền trọn giấy" hay "Chuyển quyền một phần giấy" theo thửa của GCN trên MPLIS, và tích "Thuế thu nhập cá nhân" cho mọi hồ sơ.

**Architecture:** `domain/luong.py` gom dòng thành hồ sơ (`DongLuong.thua`) và quyết định loại chuyển quyền; `core/luong_runner.py` hỏi `LuongPort.thua_cua_gcn` (chỉ đọc) trước các bước rồi để loại vào `ctx["loai_chuyen_quyen"]`; các hàm bước trong `mplis/pages/dat_nong_nghiep.py` rẽ nhánh theo `ctx`. Danh sách `buoc` và tên bước giữ nguyên.

**Tech Stack:** Python 3.13, openpyxl, Playwright (sync), PySide6, pytest, uv.

**Spec:** `docs/superpowers/specs/2026-12-23-dat-nn-nhieu-thua-design.md`

## Global Constraints

- Gọi một chiều `app → core → domain / mplis → infra`; `domain/` không import `mplis/`, `app/`, Playwright.
- Mọi locator ở `config/locators.toml`; không viết selector trong `.py`; không đoán locator (thiếu → hỏi người dùng / "Câu hỏi mở").
- Không bấm Lưu / Cập nhật / Xóa / Lập phiếu / Trình ký trên MPLIS thật khi người dùng chưa nói rõ trong phiên. Mặc định `dry_run=True`.
- Không commit Excel thật, video, ảnh, trace, họ tên, CCCD. Test chỉ dùng dữ liệu ẩn danh (`CHONG`, `VO`, "CÔNG TY THỬ" như `tests/test_luong.py`).
- Không ghi CCCD đầy đủ ra log (`che_so_trong_chu`).
- Chờ bằng `expect(...)` / `wait_for_*`, không `time.sleep`.
- Trạng thái chỉ đổi qua `StateStore.mark`.
- Chữ hiển thị, log, docs: tiếng Việt có dấu. `from __future__ import annotations`, type hints đầy đủ.
- Khóa trạng thái của hồ sơ một dòng không đổi: `"dat_nong_nghiep|<ma_ho_so>|<so_to>|<so_thua>"`.
- Hai giá trị loại chuyển quyền, đúng chữ: `"tron_giay"`, `"mot_phan_giay"`.
- Mỗi lần commit cần người dùng đồng ý trong phiên (quy tắc harness). Nhánh làm việc: `dat-nn-nhieu-thua`, tách từ `nguoi-nop-cong-ty` (chứa bản 0.8.2 chưa merge).

## Review Focus

1. File Đất NN cũ (cột A có STT mọi dòng) → không gom gì, khóa và kết quả như trước. Test: `test_file_cu_co_stt_moi_dong_khong_gom` (Task 1).
2. Dòng đầu hồ sơ bị chặn → dòng tiếp theo cũng bị chặn, không thành hồ sơ riêng. Test: `test_dong_dau_bi_chan_thi_dong_tiep_theo_cung_chan` (Task 1).
3. Một thửa xuất hiện ở hai hồ sơ (dòng tiếp theo của hồ sơ này trùng thửa của hồ sơ kia) → BR-03. Test: `test_thua_dong_tiep_theo_trung_ho_so_khac` (Task 1).
4. GCN có thửa Excel không có, không tra được, hoặc thửa Excel lệch diện tích GCN → dừng trước Lưu (Lỗi), không chạy bước nào. Test: `test_loai_chuyen_quyen_khong_xac_dinh_thi_dung_truoc_tiep_nhan` (Task 3).
5. Chạy lại phiếu một phần sau lỗi giữa chừng (công ty đã thêm, thửa cũ đã xóa) → không xóa / thêm thừa. Test: `test_chenh_lech_chay_lai_khong_thua` (Task 6).

---

### Task 1: Gom dòng thành hồ sơ nhiều thửa

**Files:**
- Modify: `config/luong/dat_nong_nghiep.toml` (thêm cột `stt`)
- Modify: `src/tiep_nhan/domain/luong.py` (`ThuaExcel`, `DongLuong.thua`, `DongLuong.cac_dong`, `so_thua_excel`, `kiem_tra_file`, `kiem_tra_dong`)
- Test: `tests/test_luong.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class ThuaExcel: excel_row: int; so_to: int; so_thua: int; dien_tich: Decimal | None; loai_dat: str`
  - `DongLuong.thua: tuple[ThuaExcel, ...] = ()` — thửa của hồ sơ, thửa dòng đầu đứng đầu; rỗng với luồng không có `so_thua` (Chung cư).
  - `DongLuong.cac_dong -> tuple[int, ...]` (property): `(excel_row, *dòng tiếp theo)`.
  - `so_thua_excel(o: Any) -> int | None`: `849`, `"849"`, `"870 (tách từ thửa 777)"` → số đầu; `"849, 825"` → `None`.
  - `gia_tri["so_thua"]` của dòng đầu đã là số nguyên (đã bỏ phần ngoặc) sau `kiem_tra_file`.

- [ ] **Step 1: Thêm cột STT vào cấu hình**

`config/luong/dat_nong_nghiep.toml`, đầu `[cot]`: `stt = { cot = "A", tieu_de = "STT", vi_du = 1, mo_ta = "Dòng không có STT là thửa tiếp theo của hồ sơ ngay trên" }`. Không thêm vào `bat_buoc`.

- [ ] **Step 2: Viết test thất bại**

Thêm helper `tao_file_gop(tmp_path, cfg, dong, gop: list[str])` (như `tao_file`, sau đó `ws.merge_cells(x)` cho từng vùng, vd `"A3:A4"`). Hồ sơ hai dòng mẫu: dòng 1 = `dict(DONG_NN, stt=1, so_thua=849, so_to=5, dien_tich=193, loai_dat="Đất chuyên trồng lúa")`, dòng 2 = `{"so_thua": 825, "so_to": 5, "dien_tich": 523}` (không STT, không B/L/M/N).

```python
def test_gom_hai_dong_thanh_mot_ho_so(tmp_path):          # gop=["A3:A4", "B3:B4", "L3:L4", "M3:M4", "N3:N4"]
    assert len(lo.dong) == 1
    d = lo.dong[0]
    assert [(t.so_to, t.so_thua, t.dien_tich) for t in d.thua] == [(5, 849, Decimal(193)), (5, 825, Decimal(523))]
    assert d.cac_dong == (3, 4) and d.key == "dat_nong_nghiep|H00.00-000000-0006|5|849"
    assert d.thua[1].loai_dat == "Đất chuyên trồng lúa"    # dòng tiếp theo không ghi H thì lấy của dòng đầu
    assert not [v for v in lo.van_de if v.muc == "loi"]

def test_gom_khong_dua_vao_o_gop(tmp_path):                 # cùng dữ liệu, gop=[] (ô gộp không đều như file thật)
    assert [t.so_thua for t in lo.dong[0].thua] == [849, 825]

def test_so_thua_co_ghi_chu_tach_thua(tmp_path):            # so_thua="870 (tách từ thửa 777)"
    assert lo.dong[0].thua[0].so_thua == 870 and lo.dong[0].gia_tri["so_thua"] == 870
    assert lo.dong[0].key.endswith("|5|870")

def test_so_thua_nhieu_so_van_chan(tmp_path):               # so_thua="849, 825"
    assert not lo.dong and any(v.ma == "BR-03" for v in lo.van_de)

def test_file_cu_co_stt_moi_dong_khong_gom(tmp_path):       # _lo_nn kiểu cũ, stt=1,2
    assert [d.cac_dong for d in lo.dong] == [(3,), (4,)]
    assert [d.key for d in lo.dong] == ["dat_nong_nghiep|H00.00-000000-0006|57|1075", "dat_nong_nghiep|H00.00-000000-0006|57|1076"]

def test_dong_dau_bi_chan_thi_dong_tiep_theo_cung_chan(tmp_path):   # dòng 1 thiếu gcn_cu
    assert not lo.dong
    assert {v.excel_row for v in lo.van_de if v.muc == "loi"} == {3, 4}

def test_dong_tiep_theo_thieu_dien_tich_chan_ca_ho_so(tmp_path):
    assert not lo.dong and any(v.excel_row == 4 and v.ma == "BR-10" for v in lo.van_de)

def test_dong_khong_stt_nhung_co_ben_chuyen_la_ho_so_rieng(tmp_path):  # dòng 2 = DONG_NN đủ cột, không STT
    assert len(lo.dong) == 2

def test_thua_dong_tiep_theo_trung_ho_so_khac(tmp_path):    # hồ sơ A: 849+825; hồ sơ B (dòng 5, stt=2, GCN khác): thửa 825
    assert any(v.ma == "BR-03" and v.excel_row == 5 for v in lo.van_de)
```

- [ ] **Step 3: Chạy test, thấy thất bại**

Run: `uv run pytest -q tests/test_luong.py -k "gom or tach_thua or nhieu_so or file_cu or tiep_theo or khong_stt"`
Expected: FAIL (`DongLuong` không có `thua`).

- [ ] **Step 4: Viết code trong `domain/luong.py`**

`kiem_tra_file` chạy một lượt gom trước khi kiểm: chỉ khi `"stt" in cfg.cot`. Dòng là **dòng tiếp theo** khi `stt`, `ben_chuyen`, `gcn_cu` đều trống và đã có dòng đầu phía trên. Dòng tiếp theo chỉ kiểm `so_to`, `so_thua`, `dien_tich` (BR-10 khi trống, BR-03 như cũ). Lỗi ở dòng đầu hoặc ở dòng tiếp theo thì chặn cả hồ sơ: mỗi dòng bị chặn có một `VanDe`, dòng tiếp theo ghi `"Thuộc hồ sơ dòng <n> đang bị chặn"`. Trước kiểm BR-03, `so_thua` dạng `"N (…)"` đổi thành `N` bằng `so_thua_excel`. Quy tắc BR-03 "ghi nhiều số" vẫn chặn khi `so_thua_excel` trả `None`. Kiểm trùng "tờ/thửa" xét **mọi** thửa của mọi hồ sơ. Luồng không có `so_thua` thì `thua=()`.

- [ ] **Step 5: Chạy test, thấy qua, và cả bộ test**

Run: `uv run pytest -q`
Expected: PASS. Test tiêu đề của Đất NN có thể phải thêm "STT" vào file mẫu trong test.

- [ ] **Step 6: Commit** (khi người dùng đồng ý)

```bash
git add config/luong/dat_nong_nghiep.toml src/tiep_nhan/domain/luong.py tests/test_luong.py
git commit -m "Đất NN: gom dòng không STT thành hồ sơ nhiều thửa"
```

---

### Task 2: Tab Đất NN: chọn sheet, bảng một dòng mỗi hồ sơ, ghi kết quả mọi dòng

**Files:**
- Modify: `src/tiep_nhan/infra/excel_luong.py` (`sheet_dung_mau`)
- Modify: `src/tiep_nhan/core/batch.py` (`nap_lo_luong` nhận `sheet`)
- Modify: `src/tiep_nhan/app/man_luong.py` (`mo_file`, `_ghi_ket_qua`, ô chọn sheet)
- Test: `tests/test_luong.py`, `tests/test_giao_dien.py`

**Interfaces:**
- Consumes: `DongLuong.thua`, `DongLuong.cac_dong` (Task 1).
- Produces:
  - `sheet_dung_mau(path: str | Path, cfg: CauHinhLuong) -> list[str]`: tên các sheet có tiêu đề khớp `cfg.cot` (không lỗi BR-10), theo thứ tự trong file.
  - `nap_lo_luong(file: Path, cfg: CauHinhLuong, sheet: str | None = None) -> LoLuong`: `sheet` khác `None` thì đọc sheet đó (`LoLuong.cfg` là `replace(cfg, sheet=sheet)` để ghi kết quả và kiểm đúng sheet).

- [ ] **Step 1: Viết test thất bại**

```python
def test_sheet_dung_mau_bo_sheet_trong(tmp_path):   # file có "an phat tron 2 thua", "an phát tách thửa" đúng mẫu + "Sheet3" trống
    assert sheet_dung_mau(f, cfg) == ["an phat tron 2 thua", "an phát tách thửa"]

def test_nap_lo_luong_doc_sheet_chon(tmp_path):
    lo = nap_lo_luong(f, cfg, sheet="an phát tách thửa")
    assert lo.cfg.sheet == "an phát tách thửa" and [d.gia_tri["so_thua"] for d in lo.dong] == [824]
```

Trong `tests/test_giao_dien.py` (theo cách các test tab đang dựng tab): file 2 sheet đúng mẫu → tab hiện ô chọn sheet với 2 mục, mặc định mục đầu; file một sheet → ô ẩn. Hồ sơ 849 + 825 → bảng có **1** dòng, cột tờ/thửa ghi `"5/849, 5/825"`. `_ghi_ket_qua` ghi trạng thái vào cả dòng 3 và dòng 4.

- [ ] **Step 2: Chạy test, thấy thất bại**

Run: `uv run pytest -q tests/test_luong.py tests/test_giao_dien.py -k "sheet or nhieu_thua"`
Expected: FAIL.

- [ ] **Step 3: Viết code**

`sheet_dung_mau` dùng lại phần kiểm tiêu đề của `doc_file` (tách ra một hàm). `man_luong.py`:
- Chỉ tab có `"stt" in cfg.cot`, file có ≥ 2 sheet đúng mẫu thì hiện `QComboBox` "Sheet" cạnh tên file. Đổi mục thì gọi lại `mo_file` với sheet mới.
- Ô tờ/thửa nối mọi `d.thua` bằng `_to_thua` hiện có.
- `_ghi_ket_qua` thêm `KetQuaDong` cho mỗi dòng trong `cac_dong[1:]` với cùng mã / trạng thái / ghi chú. Ghi vào `self.lo.cfg.sheet`.
- "Kiểm trên MPLIS" và nút chạy dùng `self.lo.cfg` (đúng sheet).

- [ ] **Step 4: Chạy test, thấy qua**

Run: `uv run pytest -q`
Expected: PASS.

- [ ] **Step 5: Commit** (khi người dùng đồng ý)

---

### Task 3: Runner quyết định trọn giấy / một phần giấy (FakeLuong)

**Files:**
- Modify: `src/tiep_nhan/domain/luong.py` (`loai_chuyen_quyen`)
- Modify: `src/tiep_nhan/mplis/port.py` (`LuongPort.thua_cua_gcn`)
- Modify: `src/tiep_nhan/mplis/fake.py` (`FakeLuong`)
- Modify: `src/tiep_nhan/core/luong_runner.py` (`_chay_buoc`)
- Test: `tests/test_luong.py`

**Interfaces:**
- Consumes: `DongLuong.thua` (Task 1), `so_phat_hanh_trong` (có sẵn).
- Produces:
  - `loai_chuyen_quyen(thua: tuple[ThuaExcel, ...], gcn: dict[tuple[int, int], Decimal]) -> str`: trả `"tron_giay"` / `"mot_phan_giay"`. Gặp các trường hợp sau thì `ValueError` kèm câu tiếng Việt nêu tờ/thửa: thửa Excel không có trong GCN; `gcn` rỗng; diện tích Excel lệch với GCN. Diện tích so bằng cùng hàm mà `tiep_nhan` dùng để đối chiếu thửa (tìm trong `TiepNhanPage._chon_thua`; Excel `None` thì không so).
  - `LuongPort.thua_cua_gcn(self, xa: str, so_phat_hanh: str) -> dict[tuple[int, int], Decimal]`: (tờ, thửa) → diện tích, chỉ đọc. Không thấy GCN hoặc thấy nhiều GCN thì raise.
  - `FakeLuong.thua_gcn_san: dict[str, dict[tuple[int, int], Decimal]]` (số phát hành → thửa), `FakeLuong.loi_thua_gcn: Exception | None`. Số phát hành không có trong `thua_gcn_san` thì trả thửa của chính dòng (`{(to, thua): dien_tich}` cho mọi `d.thua`), để các test cũ vẫn ra trọn giấy.
  - `ctx["loai_chuyen_quyen"]`: đặt trước bước đầu (cả khi chạy tiếp hồ sơ đã Lưu), chỉ khi `cfg.hang_so` có `tac_vu_mot_phan`.

- [ ] **Step 1: Viết test thất bại**

```python
def test_loai_chuyen_quyen():
    t = (ThuaExcel(3, 5, 849, Decimal(193), ""), ThuaExcel(4, 5, 825, Decimal(523), ""))
    assert loai_chuyen_quyen(t, {(5, 849): Decimal(193), (5, 825): Decimal(523)}) == "tron_giay"
    assert loai_chuyen_quyen(t[:1], {(5, 849): Decimal(193), (5, 825): Decimal(523)}) == "mot_phan_giay"
    with pytest.raises(ValueError, match="825"):
        loai_chuyen_quyen(t, {(5, 849): Decimal(193)})
    with pytest.raises(ValueError):
        loai_chuyen_quyen(t[:1], {})
    with pytest.raises(ValueError, match="diện tích"):
        loai_chuyen_quyen(t[:1], {(5, 849): Decimal(250)})

def test_runner_dat_loai_vao_ctx(tmp_path, store):          # GCN BC 000000 có thêm thửa (57, 9999)
    port = FakeLuong(thua_gcn_san={"BC 000000": {(57, 1075): Decimal(696), (57, 9999): Decimal(10)}})
    chay(cfg, dong[:1], port, store)
    assert {c["loai_chuyen_quyen"] for c in port.ctx_nhan} == {"mot_phan_giay"}

def test_loai_chuyen_quyen_khong_xac_dinh_thi_dung_truoc_tiep_nhan(tmp_path, store):  # loi_thua_gcn=KhongDungApi(...)
    ev = chay(cfg, dong[:1], port, store)
    assert port.goi == [] and ev[-1][1] == "Lỗi" and store.get(dong[0].key).trang_thai is TrangThai.LOI

def test_chay_thu_ghi_loai_chuyen_quyen(tmp_path, store):
    ev = chay(cfg, dong[:1], port, store, dry=True)
    assert "Một phần giấy" in ev[-1][2]      # ghi chú "Chạy thử" nêu "Trọn giấy" / "Một phần giấy"

def test_chung_cu_khong_tra_thua_gcn(tmp_path, store):     # cfg chung_cu: không gọi thua_cua_gcn, ctx không có khóa này
```

- [ ] **Step 2: Chạy test, thấy thất bại**

Run: `uv run pytest -q tests/test_luong.py -k "loai_chuyen_quyen or thua_gcn"`
Expected: FAIL.

- [ ] **Step 3: Viết code**

Trong `_chay_buoc`, ngay sau `ctx["xa"] = ...` (trong `try`, nên lỗi đi đúng nhánh Lỗi / Cần kiểm tra như mọi bước): gọi `self.port.thua_cua_gcn(ctx["xa"], so_phat_hanh_trong(d.gia_tri["gcn_cu"]))` rồi `loai_chuyen_quyen(...)`. Lúc này biến `buoc` còn rỗng, nên ghi chú lỗi viết riêng: `"Dòng <n>: không xác định được trọn giấy / một phần giấy: <lý do>"`. Ghi chú "Chạy thử" thêm `" · Trọn giấy"` hoặc `" · Một phần giấy"`. Thêm `thua_cua_gcn` vào `PlaywrightMplis` (`mplis/ui_adapter.py`) dưới dạng `raise NotImplementedError("Chưa có lệnh đọc thửa của GCN")`, để kiểu Protocol khớp. **Chưa** thêm `tac_vu_mot_phan` vào `dat_nong_nghiep.toml` (Task 4 thêm, sau khi có lệnh đọc thật). Test của task này dùng `replace(cfg, hang_so=cfg.hang_so | {"tac_vu_mot_phan": "Chuyển quyền một phần giấy"})`.

- [ ] **Step 4: Chạy test, thấy qua**

Run: `uv run pytest -q && uv run pytest -q -m e2e`
Expected: PASS (cấu hình thật chưa bật nên e2e không gọi `thua_cua_gcn`).

- [ ] **Step 5: Commit** (khi người dùng đồng ý)

---

### Task 4: 👤 Lấy locator và lệnh đọc thửa của GCN; `PlaywrightMplis.thua_cua_gcn`

Cần người dùng: chạy `npm run dieu-khien`, người dùng tự đăng nhập. Chỉ đọc. Hồ sơ: hồ sơ làm tay trong video "1 phần" (số biên nhận người dùng đưa; không ghi vào repo).

**Files:**
- Modify: `config/locators.toml` (`[luong]`)
- Modify: `src/tiep_nhan/mplis/ui_adapter.py` hoặc `src/tiep_nhan/mplis/pages/tra_cuu.py` (lệnh đọc)
- Test: `tests/test_tra_cuu.py` (JSON mẫu đã ẩn danh)
- Modify: `plan.md` ("Câu hỏi mở" cho chỗ chưa lấy được)

**Interfaces:**
- Consumes: `LuongPort.thua_cua_gcn` (Task 3).
- Produces: các khóa locator dưới đây trong `[luong]`, đúng tên, để Task 5–6 dùng:
  - `lk_chuyen_quyen_mot_phan` (mã `data-actioncode` của "Chuyển quyền một phần giấy", như `lk_chuyen_quyen`)
  - `cay_gcn_thua` (nút thửa trong cây GCN Bước 1), `khung_ts_chuyen_quyen` ("Danh sách tài sản chuyển quyền")
  - `khung_don_dang_ky`, `nut_luu_dang_ky`, `chu_canh_bao_don_khac` (= "TÀI SẢN ĐÃ ĐƯỢC ĐĂNG KÝ TRONG ĐƠN KHÁC"), `hop_tiep_tuc`
  - `pc_tncn` (ô tích "Thuế thu nhập cá nhân")
  - `nut_xoa`, `nut_them`, `nut_them_nguoi_mua`, `ng_loai_doi_tuong`
  - `thua_so_thua`, `thua_so_to`, `thua_dien_tich`, `thua_dia_chi`, `thua_xa` (hộp thửa); `mdsd_muc_dich` (hộp mục đích)
  - `tb_luu_dang_ky`, `tb_xoa_nguoi_mua`, `tb_xoa_thua`, `tb_them_thua`, `tb_them_mdsd`, `tb_them_vi_tri`, `tb_them_nguoi_mua` (chữ thông báo thành công)

- [ ] **Step 1: Tìm lệnh chỉ đọc trả thửa của GCN.** Tìm trong `harvest/dieu_khien/` trước. Sau đó xem request của màn tra cứu GCN / chi tiết GCN bằng `mplis-devtools` (`list_network_requests`). Ghi URL, tham số, chỗ chứa tờ / thửa / diện tích trong JSON. **Không tìm được thì dừng và hỏi người dùng** (spec), không làm tiếp Task 5–6.
- [ ] **Step 2: Viết test thất bại** `test_doc_thua_cua_gcn` trong `tests/test_tra_cuu.py`: hàm thuần đọc JSON mẫu (ẩn danh, 2 thửa) → `{(5, 849): Decimal("193"), (5, 825): Decimal("523")}`; JSON 0 GCN hoặc 2 GCN → raise.
- [ ] **Step 3: Viết hàm đọc + `PlaywrightMplis.thua_cua_gcn`** gọi lệnh như các lệnh đọc khác (có thử lại khi 429 / `Faulted`, như `tra_cuu.py`). Bật trong cấu hình: `config/luong/dat_nong_nghiep.toml` `[hang_so] tac_vu_mot_phan = "Chuyển quyền một phần giấy"`.
- [ ] **Step 4: Lấy locator trên phiếu đã lập** (chuột phải → Sửa; mở hộp Thêm / Chỉnh sửa người mua, thửa, mục đích, vị trí rồi Đóng; không Cập nhật / Xóa). Kiểm hộp Thêm có phải cùng hộp với hộp Chỉnh sửa đang có (`modal_thua`, `modal_mdsd`, `modal_vi_tri`, `modal_nguoi_mua`) không. Kiểm hai mục "Xã Như Quỳnh" trong danh sách Đường khác nhau ở đâu.
- [ ] **Step 5: Phần không mở được ở chế độ chỉ đọc** (cây / đơn trong tác vụ một phần giấy, cảnh báo + TIẾP TỤC, hộp xác nhận Xóa, chữ thông báo): lấy chữ từ khung hình video (`/private/tmp/claude-501/s/069118712157/scratchpad/v1/`, nếu còn), dùng `hop` / `hop_dong_y` hiện có. Mỗi khóa ghi chú `# chưa kiểm trên MPLIS thật — chờ lần chạy 🔒 đầu tiên`. Khóa nào không có chữ chắc chắn thì ghi "Câu hỏi mở" trong `plan.md`.
- [ ] **Step 6:** `uv run tiep-nhan kiem-locator --section luong` (khóa chưa kiểm được thì báo, không sửa đoán) và `uv run pytest -q` → PASS, cả e2e Đất NN cũ (`uv run pytest -q -m e2e`). `mplis_gia.py` cần trả lời lệnh đọc mới với thửa của `DONG_NN`.
- [ ] **Step 7: Commit** (khi người dùng đồng ý). Không commit ảnh, snapshot, JSON thật.

---

### Task 5: Trọn giấy nhiều thửa + "Thuế thu nhập cá nhân"

**Files:**
- Modify: `src/tiep_nhan/mplis/pages/luong.py` (`_thua_dat`, `phieu_chuyen_chung`)
- Modify: `config/luong/dat_nong_nghiep.toml` (`[hang_so] tich_tncn = true`)
- Modify: `tests/e2e/mplis_gia.py`, `tests/e2e/trang/*` (phiếu 2 thửa × 2 dòng mục đích, ô TNCN)
- Test: `tests/e2e/test_luong_e2e.py`

**Interfaces:**
- Consumes: locator `pc_tncn` (Task 4), `ctx["loai_chuyen_quyen"]` (Task 3).

- [ ] **Step 1: Viết test e2e thất bại**

```python
def test_dat_nong_nghiep_tron_giay_hai_thua(mplis, gia, store, tmp_path):
    # hồ sơ 2 dòng 849 + 825; MPLIS giả: GCN có đúng 2 thửa, phiếu 2 thửa, mỗi thửa 2 dòng LUC
    # chạy thật → Thành công; gia ghi nhận: Cập nhật thửa 2 lần, Cập nhật mục đích 4 lần, Cập nhật vị trí 4 lần (giá 125000),
    # ô TNCN đã tích, tác vụ mở là lk_chuyen_quyen
def test_dat_nong_nghiep_tncn_da_tich_thi_khong_bo_tich(mplis, gia, store, tmp_path):
```

`test_dat_nong_nghiep_chay_that` hiện có thêm một assert: ô TNCN đã tích.

- [ ] **Step 2: Chạy, thấy thất bại.** Run: `uv run pytest -q -m e2e -k "tron_giay_hai_thua or tncn"` → FAIL.
- [ ] **Step 3: Viết code.** `_thua_dat(..., cap_nhat_thua=True)` Chỉnh sửa → Cập nhật **mọi** dòng của `khung_thua` (dùng `_sua(..., i)` như vòng mục đích). Mục đích / Vị trí giữ vòng `_so_dong_cung_muc_dich` (khác mục đích vẫn dừng). `phieu_chuyen_chung`: `if self.hs.get("tich_tncn"): self._tick("pc_tncn", pc, True)`. Chung cư, Liền kề không có `tich_tncn` nên không đổi.
- [ ] **Step 4: Chạy.** `uv run pytest -q` và `uv run pytest -q -m e2e` → PASS.
- [ ] **Step 5: Commit** (khi người dùng đồng ý)

---

### Task 6: Một phần giấy

**Files:**
- Modify: `src/tiep_nhan/mplis/pages/luong.py` (`chenh_lech`, `thua_trong_chu`)
- Modify: `src/tiep_nhan/mplis/pages/dat_nong_nghiep.py` (`chuyen_quyen_buoc_1`, `chuyen_quyen_buoc_3`, `nguoi_mua`, `thua_dat`)
- Modify: `config/luong/dat_nong_nghiep.toml` (`[hang_so] loai_doi_tuong_nguoi_mua = "Tổ chức"`)
- Modify: `tests/e2e/mplis_gia.py`, `tests/e2e/trang/*`
- Test: `tests/test_pages.py`, `tests/e2e/test_luong_e2e.py`

**Interfaces:**
- Consumes: `DongLuong.thua` (Task 1), `ctx["loai_chuyen_quyen"]` (Task 3), các locator của Task 4.
- Produces:
  - `chenh_lech(tren_phieu: list[str], can_co: list[str], khop: Callable[[str, str], bool] = khop_chu) -> tuple[list[int], list[str]]`: (vị trí dòng trên phiếu cần xóa, các mục cần thêm).
  - `thua_trong_chu(chu: str) -> tuple[int, int] | None`: `"Thửa đất 1158131_0 824(5) - Diện tích: 214 m²"` → `(5, 824)`.

- [ ] **Step 1: Viết test thất bại (không trình duyệt)**

```python
def test_chenh_lech():
    assert chenh_lech(["Chủ A", "Chủ B"], ["CÔNG TY THỬ"]) == ([0, 1], ["CÔNG TY THỬ"])

def test_chenh_lech_chay_lai_khong_thua():
    assert chenh_lech(["CÔNG TY THỬ"], ["CÔNG TY THỬ"]) == ([], [])
    assert chenh_lech(["5|722", "5|824"], ["5|824"], khop=str.__eq__) == ([0], [])

def test_thua_trong_chu():
    assert thua_trong_chu("Thửa đất 1158131_0 824(5) - Diện tích: 214 m² - Địa chỉ: …") == (5, 824)
    assert thua_trong_chu("LUC - Số thứ tự 1 - Diện tích 214 m²") is None
```

- [ ] **Step 2: Viết test e2e thất bại**

```python
def test_dat_nong_nghiep_mot_phan_giay(mplis, gia, store, tmp_path):
    # 1 dòng thửa 824; MPLIS giả: GCN có 824 + 722; phiếu sinh người mua = 2 chủ cũ, thửa = 722
    # chạy thật → Thành công; gia ghi nhận: mở lk_chuyen_quyen_mot_phan; trong cây chỉ chọn 824;
    # Bước 3 chọn đơn của công ty → Lưu thông tin đăng ký → TIẾP TỤC;
    # xóa 2 người mua, thêm "CÔNG TY THỬ" (Loại đối tượng "Tổ chức", Số giấy tờ = MST = cột T, địa chỉ cột U);
    # xóa thửa 722, thêm thửa 824/5/214 địa chỉ cột C; thêm mục đích (Đường V, Đoạn W, LUC), thêm vị trí giá 125000
def test_dat_nong_nghiep_mot_phan_chay_lai_phieu_khong_them_trung(mplis, gia, store, tmp_path):
    # phiếu giả đã có công ty và thửa 824 (lần trước lỗi ở Vị trí) → không xóa / thêm người mua, không thêm thửa
def test_mot_phan_tai_san_chuyen_quyen_sai_thi_dung(mplis, gia, store, tmp_path):
    # "Danh sách tài sản chuyển quyền" có cả 722 → Cần kiểm tra, không bấm Bước sau
```

- [ ] **Step 3: Chạy, thấy thất bại.** `uv run pytest -q tests/test_pages.py -k "chenh_lech or thua_trong_chu"` và `uv run pytest -q -m e2e -k mot_phan` → FAIL.
- [ ] **Step 4: Viết code** (mỗi hàm bước rẽ nhánh `ctx.get("loai_chuyen_quyen") == "mot_phan_giay"`; trọn giấy giữ nguyên đường cũ):
  - `chuyen_quyen_buoc_1`: mở `lk_chuyen_quyen_mot_phan`. Tìm tổ chức như cũ. Trong `cay_gcn_thua` chọn các nút có `thua_trong_chu` thuộc `d.thua`. Đọc `khung_ts_chuyen_quyen`: tập thửa khác `d.thua` thì raise. Kiểu chuyển quyền như cũ.
  - `chuyen_quyen_buoc_3`: chọn trong `khung_don_dang_ky` đúng một dòng có tên công ty (`chon_mot` với `co_tu`/`khop_chu`) → `nut_luu_dang_ky` → hộp có `chu_canh_bao_don_khac` → `hop_tiep_tuc` → chờ `tb_luu_dang_ky` → `_sau(4)`. Hộp khác hoặc không có cảnh báo thì `_khong_co_hop` báo như cũ.
  - `nguoi_mua`: `chenh_lech` (tên trên phiếu, `[cột R]`) → xóa từng dòng từ dưới lên (`nut_xoa` → `hop_dong_y` → `tb_xoa_nguoi_mua`) → nếu cần thêm thì `nut_them_nguoi_mua` → `_chon("ng_loai_doi_tuong", ..., hs["loai_doi_tuong_nguoi_mua"])` → `_sua_nguoi(m, R, S, T, U)` → `tb_them_nguoi_mua`. Có sẵn công ty thì Chỉnh sửa như trọn giấy.
  - `thua_dat`: `chenh_lech` theo `"tờ|thửa"` → xóa thửa thừa → thêm thửa còn thiếu (`thua_so_thua`, `thua_so_to`, `thua_dien_tich`, `thua_dia_chi` = cột C, `thua_xa` theo `ctx["xa"]`, chọn theo cách Task 4 ghi lại) → với mỗi thửa vừa thêm: thêm mục đích (`mdsd_duong` V, `mdsd_doan_duong` W, `mdsd_muc_dich` khớp `loai_dat` trong ngoặc, vd "LUC (Đất chuyên trồng lúa)") → thêm vị trí (`vt_gia_dat` = giá đất). Thửa có sẵn đúng thì sửa như trọn giấy.
- [ ] **Step 5: Chạy.** `uv run pytest -q` và `uv run pytest -q -m e2e` → PASS.
- [ ] **Step 6: Commit** (khi người dùng đồng ý)

---

### Task 7: "Kiểm trên MPLIS" theo hồ sơ, tài liệu, phiên bản

**Files:**
- Modify: `src/tiep_nhan/core/kiem_mplis.py` (thêm loại vào kết quả)
- Modify: `docs/luong-chuyen-nhuong.md` (Tab 3: gom dòng, hai loại, bảng cột STT, TNCN)
- Modify: `plan.md` (đánh dấu 6.21), `pyproject.toml`, `src/tiep_nhan/__init__.py`, `uv.lock` (bản **0.9.0**, như commit `ee003f6`)
- Test: `tests/test_kiem_mplis.py`

**Interfaces:**
- Consumes: `LuongPort.thua_cua_gcn`, `loai_chuyen_quyen` (Task 3).

- [ ] **Step 1: Viết test thất bại**

```python
def test_kiem_mplis_ghi_loai_chuyen_quyen(...):   # FakeLuong thua_gcn_san GCN có thêm thửa → cột kết quả có "Một phần giấy"
def test_kiem_mplis_loai_khong_xac_dinh_la_can_xem(...):   # thửa Excel không có trong GCN → "CẦN XEM: …"
```

- [ ] **Step 2: Chạy, thấy thất bại.**
- [ ] **Step 3: Viết code.** Trong `kiem_lo`, với cfg có `tac_vu_mot_phan`: sau `doi_chieu`, gọi `thua_cua_gcn` + `loai_chuyen_quyen`, nối `" · Trọn giấy"` / `" · Một phần giấy"` vào kết quả. `ValueError` → `CẦN XEM`. Lỗi `HetPhien` / `KhongDungApi` đi như cũ.
- [ ] **Step 4: Tài liệu + phiên bản.** Run: `uv run pytest -q && uv run pytest -q -m e2e && uv run tiep-nhan locator-todo` → PASS, không còn khóa TODO mới.
- [ ] **Step 5: Commit** (khi người dùng đồng ý) `"Bản 0.9.0: Đất NN nhiều thửa, chuyển quyền một phần giấy, tích thuế TNCN"`

---

### Task 8: 🔒 Chạy thật có người dùng ngồi xem

Chỉ làm khi người dùng nói rõ trong phiên. Người dùng sửa cột V/W của file trước.

- [ ] Chạy thử sheet 1 và sheet 2 → mỗi hồ sơ ghi "Trọn giấy" / "Một phần giấy" đúng, không Lưu.
- [ ] Chạy thật 1 hồ sơ trọn 2 thửa → tới "Cập nhật phiếu chuyển", 2 thửa × 2 dòng đủ Đường / Đoạn / giá, TNCN đã tích.
- [ ] Chạy thật 1 hồ sơ một phần giấy → kiểm từng chỗ của Task 6 trên MPLIS. Chỗ nào khác video thì Cần kiểm tra → sửa locator, làm tiếp tay.
- [ ] Chạy thật 1 hồ sơ trọn thửa kiểu cũ → TNCN đã tích, còn lại như trước.
- [ ] Ghi kết quả (số biên nhận chỉ ghi trong `plan.md` như các mục trước, không họ tên) và gỡ các ghi chú "chưa kiểm trên MPLIS thật" trong `locators.toml`.
