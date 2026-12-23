"""Kiểm trên MPLIS: so khớp từng dòng Excel với dữ liệu MPLIS (chỉ đọc) và ghi file _da_kiem.xlsx."""
import pytest

from tiep_nhan.core.batch import nap_lo_luong
from tiep_nhan.core.state import StateStore
from tiep_nhan.domain.kiem_mplis import TrenMplis, dien_tich_lech_nho, doi_chieu, khac_ten_dem, tach_chu

from .test_luong import CHONG, DONG_CC, DONG_NN, VO, cau_hinh, tao_file


@pytest.fixture
def store(tmp_path):
    return StateStore(tmp_path / "s.sqlite3")


KHOP_NN = dict(thua_co=True, dien_tich=696, so_gcn_hien_hanh=1, chu="Lê Văn Bán và Phạm Thị Bán", so_phat_hanh_gcn="BC 000001")


def _dong(tmp_path, ma: str, **sua):
    cfg = cau_hinh(ma)
    lo = nap_lo_luong(tao_file(tmp_path, cfg, [dict(DONG_NN if ma == "dat_nong_nghiep" else DONG_CC, **sua)]), cfg)
    assert len(lo.dong) == 1, lo.van_de
    return cfg, lo.dong[0]


def test_dien_tich_lech_nho_thi_sua_lech_lon_thi_can_xem(tmp_path):
    cfg, d = _dong(tmp_path, "dat_nong_nghiep")
    ok = doi_chieu(cfg, d, TrenMplis(**dict(KHOP_NN, dien_tich=700)))
    assert ok.trang_thai == "Đã sửa theo MPLIS: diện tích" and ok.sua == {"dien_tich": (696, 700)}
    lon = doi_chieu(cfg, d, TrenMplis(**dict(KHOP_NN, dien_tich=900)))
    assert lon.trang_thai.startswith("CẦN XEM: diện tích MPLIS 900") and lon.sua == {}


def test_ten_chi_khac_ten_dem_thi_sua_khac_nguoi_thi_can_xem(tmp_path):
    cfg, d = _dong(tmp_path, "dat_nong_nghiep")
    ok = doi_chieu(cfg, d, TrenMplis(**dict(KHOP_NN, chu="Lê Hữu Bán và Phạm Thị Bán")))
    cu, moi = ok.sua["ben_chuyen"]
    assert ok.trang_thai == "Đã sửa theo MPLIS: tên người chuyển" and cu == DONG_NN["ben_chuyen"]
    assert moi == f"Hộ ông Lê Hữu Bán, CCCD số: {CHONG} và Bà Phạm Thị Bán, CCCD số: {VO}"
    khac = doi_chieu(cfg, d, TrenMplis(**dict(KHOP_NN, chu="Nguyễn Văn Khác và Phạm Thị Bán")))
    assert khac.trang_thai == "CẦN XEM: chủ GCN trên MPLIS (Nguyễn Văn Khác, Phạm Thị Bán) khác cột B" and khac.sua == {}
    dai_dien = doi_chieu(cfg, d, TrenMplis(**dict(KHOP_NN, chu="Lê Văn Bán")))  # MPLIS chỉ trả người đại diện: có trong cột B là khớp
    assert (dai_dien.trang_thai, dai_dien.sua) == ("Khớp", {})


def test_lech_lon_thi_khong_sua_ca_lech_nho(tmp_path):
    cfg, d = _dong(tmp_path, "dat_nong_nghiep")
    kq = doi_chieu(cfg, d, TrenMplis(**dict(KHOP_NN, dien_tich=700, chu="Nguyễn Văn Khác và Phạm Thị Bán")))
    assert kq.sua == {} and kq.trang_thai.startswith("CẦN XEM:") and "diện tích MPLIS 700 (lệch nhỏ)" in kq.trang_thai


def test_gcn_khong_co_nhieu_hoac_khac_so_thi_can_xem(tmp_path):
    cfg, d = _dong(tmp_path, "dat_nong_nghiep")
    assert doi_chieu(cfg, d, TrenMplis(**dict(KHOP_NN, so_gcn_hien_hanh=0, chu=None, so_phat_hanh_gcn=None))).trang_thai == \
        "CẦN XEM: thửa không có GCN hiện hành trên MPLIS"
    assert doi_chieu(cfg, d, TrenMplis(**dict(KHOP_NN, so_gcn_hien_hanh=2, chu=None, so_phat_hanh_gcn=None))).trang_thai == \
        "CẦN XEM: thửa có 2 GCN hiện hành trên MPLIS"
    khac = doi_chieu(cfg, d, TrenMplis(**dict(KHOP_NN, so_phat_hanh_gcn="BC 000009", chu="Lê Hữu Bán và Phạm Thị Bán")))
    assert khac.trang_thai == "CẦN XEM: GCN hiện hành trên MPLIS là BC 000009, khác cột L (BC 000001)" and khac.sua == {}


def test_thua_khong_co_tren_mplis_thi_can_xem(tmp_path):
    cfg, d = _dong(tmp_path, "dat_nong_nghiep")
    assert doi_chieu(cfg, d, TrenMplis(thua_co=False)).trang_thai == "CẦN XEM: không thấy tờ 57 thửa 1075 trên MPLIS"


def test_chung_cu_so_phat_hanh_da_cap_thi_can_xem(tmp_path):
    cfg, d = _dong(tmp_path, "chung_cu")
    assert doi_chieu(cfg, d, TrenMplis(so_ph_moi_da_cap=True)).trang_thai == "CẦN XEM: số phát hành TT 00000001 đã cấp trên MPLIS"
    assert doi_chieu(cfg, d, TrenMplis(so_ph_moi_da_cap=False)).trang_thai == "Khớp"


def test_da_co_ho_so_thi_can_xem(tmp_path):
    cfg, d = _dong(tmp_path, "dat_nong_nghiep")
    kq = doi_chieu(cfg, d, TrenMplis(**KHOP_NN, ho_so_mo=("1204912026002341 (ThuLyHoSo)",)))
    assert kq.trang_thai == "CẦN XEM: đã có hồ sơ trên MPLIS: 1204912026002341 (ThuLyHoSo)"


def test_khop_het_thi_khop(tmp_path):
    cfg, d = _dong(tmp_path, "dat_nong_nghiep")
    kq = doi_chieu(cfg, d, TrenMplis(**dict(KHOP_NN, chu="lê văn  bán, Phạm Thị Bán")))
    assert (kq.trang_thai, kq.sua) == ("Khớp", {})


def test_dien_tich_excel_khong_doc_duoc_thi_can_xem(tmp_path):
    cfg, d = _dong(tmp_path, "dat_nong_nghiep", dien_tich="khoảng 300")
    kq = doi_chieu(cfg, d, TrenMplis(**KHOP_NN))
    assert kq.trang_thai == "CẦN XEM: diện tích Excel 'khoảng 300' không đọc được" and kq.sua == {}


def test_tach_chu_va_khac_ten_dem():
    assert tach_chu("Ông: Trần Văn Thử") == ["Trần Văn Thử"]
    assert tach_chu("Lê Văn A và Trần Thị B") == ["Lê Văn A", "Trần Thị B"]
    assert khac_ten_dem("Đỗ Xuân Mẫu", "Đỗ Văn Mẫu") and not khac_ten_dem("Nguyễn Minh Giả", "Nguyễn Văn Khác")
    assert not khac_ten_dem("Đỗ Văn Mẫu", "đỗ  văn mẫu")  # bằng nhau sau chuan_ten: không phải lệch
    assert dien_tich_lech_nho(366, 368) and not dien_tich_lech_nho(368, 368) and not dien_tich_lech_nho(291, 368)


@pytest.mark.parametrize("excel, mplis, nho", [(307, 311, True), (209, 219, False), (311.5, 311.5, False)])
def test_nguong_dien_tich_2_phan_tram(excel, mplis, nho):
    assert dien_tich_lech_nho(excel, mplis) is nho


def test_dien_tich_dang_chu_co_don_vi_van_doc_duoc(tmp_path):
    cfg, d = _dong(tmp_path, "dat_nong_nghiep", dien_tich="690 m2")
    kq = doi_chieu(cfg, d, TrenMplis(**KHOP_NN))
    assert kq.trang_thai == "Đã sửa theo MPLIS: diện tích" and kq.sua == {"dien_tich": ("690 m2", 696)}


def test_ghi_file_kiem_to_mau_ghi_chu_va_nap_lai_duoc(tmp_path):
    from openpyxl import load_workbook

    from tiep_nhan.domain.kiem_mplis import KetQuaKiem
    from tiep_nhan.infra.excel_kiem import ghi_file_kiem
    cfg = cau_hinh("dat_nong_nghiep")
    f = tao_file(tmp_path, cfg, [DONG_NN, dict(DONG_NN, so_thua=1076, gcn_cu="GCN số phát hành: BC 000002 được cấp"),
                                 dict(DONG_NN, so_thua="3 + 4", gcn_cu="GCN số phát hành: BC 000003 được cấp")])
    r = cfg.so_dong_tieu_de + 1
    ket_qua = [KetQuaKiem(r, "Đã sửa theo MPLIS: diện tích", {"dien_tich": (696, 700)}), KetQuaKiem(r + 1, "CẦN XEM: x", {})]
    f2 = ghi_file_kiem(f, cfg, ket_qua, {r + 2: "BR-03 nhiều thửa"})
    assert f2.name == f"{f.stem}_da_kiem.xlsx" and load_workbook(f)[cfg.sheet][f"F{r}"].value == 696  # file gốc không đổi
    ws = load_workbook(f2)[cfg.sheet]
    o = ws[f"F{r}"]
    assert o.value == 700 and o.fill.fgColor.rgb.endswith("FFF2CC") and o.comment.text.startswith("Cũ: 696 · theo MPLIS")
    c = next(c for c in range(1, ws.max_column + 1) if ws.cell(cfg.so_dong_tieu_de, c).value == "Kiểm trên MPLIS")
    assert [ws.cell(r + i, c).value for i in range(3)] == ["Đã sửa theo MPLIS: diện tích", "CẦN XEM: x", "Bị chặn từ Excel: BR-03 nhiều thửa"]
    assert ws.cell(r + 1, c).fill.fgColor.rgb.endswith("F8CBAD") and ws.cell(r + 2, c).fill.fgColor.rgb.endswith("F8CBAD")
    lo = nap_lo_luong(f2, cfg)
    assert len(lo.dong) == 2 and lo.dong[0].gia_tri["dien_tich"] == 700  # nạp lại được để chạy
    assert ghi_file_kiem(f2, cfg, ket_qua, {}) == f2  # kiểm lại file đã kiểm: cùng tên
    ws = load_workbook(f2)[cfg.sheet]
    assert [ws.cell(cfg.so_dong_tieu_de, c).value for c in range(1, ws.max_column + 1)].count("Kiểm trên MPLIS") == 1


# ----- Task 3: điều phối cả file (FakeLuong, không mạng) -----
def _lo_nn(tmp_path, n=3):
    cfg = cau_hinh("dat_nong_nghiep")
    dong = [dict(DONG_NN, so_thua=1075 + i, gcn_cu=f"GCN mang số phát hành: BC 00000{i + 1} được cấp") for i in range(n)]
    return nap_lo_luong(tao_file(tmp_path, cfg, dong), cfg)


def _khop(i: int, **sua) -> "TrenMplis":
    return TrenMplis(**dict(KHOP_NN, so_phat_hanh_gcn=f"BC 00000{i + 1}", **sua))


def test_kiem_lo_ghi_file_dem_dung_va_dong_loi_tra_khong_dung_ca_file(tmp_path, store):
    from collections import Counter

    from tiep_nhan.core.kiem_mplis import kiem_lo
    from tiep_nhan.mplis.fake import FakeLuong
    lo = _lo_nn(tmp_path)
    r = [d.excel_row for d in lo.dong]
    port = FakeLuong(tren_mplis_san={r[0]: _khop(0), r[1]: _khop(1, dien_tich=700)}, loi_tra_mplis={r[2]: RuntimeError("mạng")})
    tien = []
    f2, dem = kiem_lo(lo, port, store, tien_do=lambda i, n: tien.append((i, n)))
    assert dem == Counter({"khớp": 1, "đã sửa": 1, "cần xem": 1}) and f2.exists() and tien[-1] == (3, 3)
    from openpyxl import load_workbook
    ws = load_workbook(f2)[lo.cfg.sheet]
    assert ws.cell(r[2], ws.max_column).value == "CẦN XEM: không tra được MPLIS (mạng)"


def test_kiem_lo_het_phien_thi_dung_khong_ghi_file(tmp_path, store):
    from tiep_nhan.core.kiem_mplis import kiem_lo
    from tiep_nhan.mplis.fake import FakeLuong
    from tiep_nhan.mplis.port import HetPhien
    lo = _lo_nn(tmp_path, 2)
    port = FakeLuong(loi_tra_mplis={lo.dong[1].excel_row: HetPhien("Phiên đăng nhập MPLIS đã hết")})
    with pytest.raises(HetPhien):
        kiem_lo(lo, port, store)
    assert not lo.file.with_name(f"{lo.file.stem}_da_kiem.xlsx").exists()


def test_kiem_lo_dong_tool_da_chay_khong_tra_mplis(tmp_path, store):
    from tiep_nhan.core.kiem_mplis import kiem_lo
    from tiep_nhan.core.state import TrangThai
    from tiep_nhan.mplis.fake import FakeLuong
    lo = _lo_nn(tmp_path, 2)
    store.mark(lo.dong[0].key, TrangThai.THANH_CONG, "", "BN-1")
    store.mark(lo.dong[1].key, TrangThai.CAN_KIEM_TRA, "dở", "BN-2")
    port = FakeLuong()
    _f2, dem = kiem_lo(lo, port, store)
    assert dem == {"đã chạy": 2} and port.goi_tra == []


# ----- Sửa sau rà soát toàn nhánh -----
def _co_gia_tri_cong_thuc(f, o: str, gia_tri: str) -> None:
    """openpyxl không ghi kết quả công thức: chèn <v> như file Excel thật đã tính sẵn."""
    import re
    import shutil
    import zipfile
    tam = f.with_suffix(".tmp")
    with zipfile.ZipFile(f) as z, zipfile.ZipFile(tam, "w") as ra:
        for it in z.infolist():
            b = z.read(it.filename)
            if it.filename.startswith("xl/worksheets/sheet"):
                b = re.sub(rf'(<c r="{o}"[^>]*>\s*<f>[^<]*</f>)\s*(<v\s*/>|<v></v>)?', rf"\1<v>{gia_tri}</v>", b.decode()).encode()
            ra.writestr(it, b)
    shutil.move(tam, f)


def test_ghi_file_kiem_giu_gia_tri_o_cong_thuc(tmp_path):
    from openpyxl import load_workbook

    from tiep_nhan.domain.kiem_mplis import KetQuaKiem
    from tiep_nhan.infra.excel_kiem import ghi_file_kiem
    from openpyxl.utils import column_index_from_string
    cfg = cau_hinh("dat_nong_nghiep")
    f = tao_file(tmp_path, cfg, [DONG_NN])
    r = cfg.so_dong_tieu_de + 1
    cot = cfg.cot["so_phieu_chuyen"]["cot"]
    wb = load_workbook(f)
    wb[cfg.sheet].cell(r, column_index_from_string(cot), "=25*2")
    wb.save(f)
    _co_gia_tri_cong_thuc(f, f"{cot}{r}", "50")
    assert nap_lo_luong(f, cfg).dong[0].gia_tri["so_phieu_chuyen"] == 50  # file gốc đọc ra 50
    f2 = ghi_file_kiem(f, cfg, [KetQuaKiem(r, "Khớp", {})], {})
    assert nap_lo_luong(f2, cfg).dong[0].gia_tri["so_phieu_chuyen"] == 50  # file đã kiểm vẫn đọc ra 50, không thành trống


def test_sua_ten_khi_o_co_khoang_trang_thua_hoac_xuong_dong(tmp_path):
    """Đọc file đã chuẩn hóa khoảng trắng (lam_sach); hàm so khớp vẫn không được báo "Đã sửa" khi không thay được tên."""
    from dataclasses import replace
    goc = f"Hộ ông Lê  Văn\nBán, CCCD số: {CHONG} và Bà Phạm\xa0Thị Bán, CCCD số: {VO}"
    cfg, d0 = _dong(tmp_path, "dat_nong_nghiep")
    d = replace(d0, gia_tri=dict(d0.gia_tri, ben_chuyen=goc))
    kq = doi_chieu(cfg, d, TrenMplis(**dict(KHOP_NN, chu="Lê Hữu Bán và Phạm Thị Bán")))
    assert kq.trang_thai == "Đã sửa theo MPLIS: tên người chuyển"
    cu, moi = kq.sua["ben_chuyen"]
    assert cu == goc and moi == f"Hộ ông Lê Hữu Bán, CCCD số: {CHONG} và Bà Phạm\xa0Thị Bán, CCCD số: {VO}"  # chỉ thay tên lệch


def test_kiem_lo_loi_cai_dat_thi_dung_ca_luot(tmp_path, store):
    from tiep_nhan.core.kiem_mplis import kiem_lo
    from tiep_nhan.mplis.fake import FakeLuong
    from tiep_nhan.mplis.port import KhongDungApi
    lo = _lo_nn(tmp_path, 2)
    with pytest.raises(KhongDungApi):
        kiem_lo(lo, FakeLuong(loi_tra_mplis={lo.dong[0].excel_row: KhongDungApi("tắt API")}), store)
    assert not lo.file.with_name(f"{lo.file.stem}_da_kiem.xlsx").exists()



# ----- Người đại diện chủ GCN (KiemTraNganChanThua.thongTinNguoiDaiDien), như lúc chạy so người nộp với cột B -----
def test_khong_doc_duoc_chu_gcn_thi_can_xem_khong_bao_khop(tmp_path):
    cfg, d = _dong(tmp_path, "dat_nong_nghiep")
    for chu in (None, ""):
        kq = doi_chieu(cfg, d, TrenMplis(**dict(KHOP_NN, chu=chu)))
        assert kq.trang_thai == "CẦN XEM: không đọc được chủ GCN trên MPLIS" and kq.sua == {}


def test_nguoi_dai_dien_khac_ten_dem_thi_sua_khac_nguoi_thi_can_xem(tmp_path):
    cfg, d = _dong(tmp_path, "dat_nong_nghiep")
    sua = doi_chieu(cfg, d, TrenMplis(**dict(KHOP_NN, chu="Phạm Văn Bán")))  # khác tên đệm với "Phạm Thị Bán"
    assert sua.trang_thai == "Đã sửa theo MPLIS: tên người chuyển"
    assert sua.sua["ben_chuyen"][1] == f"Hộ ông Lê Văn Bán, CCCD số: {CHONG} và Bà Phạm Văn Bán, CCCD số: {VO}"
    khac = doi_chieu(cfg, d, TrenMplis(**dict(KHOP_NN, chu="Nguyễn Văn Khác")))
    assert khac.trang_thai == "CẦN XEM: người đại diện chủ GCN trên MPLIS (Nguyễn Văn Khác) không có trong cột B" and khac.sua == {}


# ----- Điểm nhỏ sau 0.5.0 -----
def test_mplis_co_nhieu_thua_trung_so_thi_can_xem(tmp_path):
    cfg, d = _dong(tmp_path, "dat_nong_nghiep")
    kq = doi_chieu(cfg, d, TrenMplis(**KHOP_NN, so_ban_ghi_thua=2))
    assert kq.trang_thai == "CẦN XEM: MPLIS có 2 thửa tờ 57 thửa 1075" and kq.sua == {}


def test_kiem_lo_dong_dang_tao_khong_hien_ho_so_trong(tmp_path, store):
    from tiep_nhan.core.kiem_mplis import kiem_lo
    from tiep_nhan.core.state import TrangThai
    from tiep_nhan.mplis.fake import FakeLuong
    from openpyxl import load_workbook
    lo = _lo_nn(tmp_path, 1)
    store.mark(lo.dong[0].key, TrangThai.DANG_TAO, "Đã bấm Lưu hồ sơ, chưa có số biên nhận")
    f2, _dem = kiem_lo(lo, FakeLuong(), store)
    ws = load_workbook(f2)[lo.cfg.sheet]
    assert ws.cell(lo.dong[0].excel_row, ws.max_column).value == "Đang dở trên MPLIS (đã bấm Lưu, chưa có số biên nhận)"


def test_ghi_chu_o_noi_vao_ghi_chu_cu_va_che_so_giay_to(tmp_path):
    from openpyxl import load_workbook
    from openpyxl.comments import Comment
    from openpyxl.utils import column_index_from_string

    from tiep_nhan.domain.kiem_mplis import KetQuaKiem
    from tiep_nhan.infra.excel_kiem import ghi_file_kiem
    cfg = cau_hinh("dat_nong_nghiep")
    f = tao_file(tmp_path, cfg, [DONG_NN])
    r = cfg.so_dong_tieu_de + 1
    wb = load_workbook(f)
    wb[cfg.sheet].cell(r, column_index_from_string(cfg.cot["dien_tich"]["cot"])).comment = Comment("đo lại năm 2020", "cán bộ")
    wb.save(f)
    moi_b = DONG_NN["ben_chuyen"].replace("Lê Văn Bán", "Lê Hữu Bán")
    ghi_file_kiem(f, cfg, [KetQuaKiem(r, "Đã sửa theo MPLIS: diện tích, tên người chuyển",
                                      {"dien_tich": (696, 700), "ben_chuyen": (DONG_NN["ben_chuyen"], moi_b)})], {})
    ws = load_workbook(f.with_name(f"{f.stem}_da_kiem.xlsx"))[cfg.sheet]
    o = ws.cell(r, column_index_from_string(cfg.cot["dien_tich"]["cot"])).comment.text
    assert o.startswith("đo lại năm 2020") and "Cũ: 696 · theo MPLIS" in o
    b = ws.cell(r, column_index_from_string(cfg.cot["ben_chuyen"]["cot"])).comment.text
    assert "Lê Văn Bán" in b and CHONG not in b and VO not in b  # ghi chú không chép nguyên số giấy tờ


def test_co_the_ghi_bao_false_khi_file_chi_doc(tmp_path):
    import os
    from tiep_nhan.infra.excel_kiem import co_the_ghi
    f = tmp_path / "a_da_kiem.xlsx"
    assert co_the_ghi(f)
    f.write_bytes(b"x")
    os.chmod(f, 0o444)
    try:
        assert not co_the_ghi(f)
    finally:
        os.chmod(f, 0o644)


# ----- 6.21: trọn giấy / một phần giấy -----
def _doc_cot_kiem(lo, f2, r):
    from openpyxl import load_workbook
    ws = load_workbook(f2)[lo.cfg.sheet]
    return ws.cell(r, ws.max_column).value


def test_kiem_mplis_ghi_loai_chuyen_quyen(tmp_path, store):
    from decimal import Decimal

    from tiep_nhan.core.kiem_mplis import kiem_lo
    from tiep_nhan.mplis.fake import FakeLuong
    lo = _lo_nn(tmp_path, 3)
    r = [d.excel_row for d in lo.dong]
    port = FakeLuong(tren_mplis_san={r[0]: _khop(0), r[1]: _khop(1), r[2]: _khop(2, dien_tich=700)},
                     thua_gcn_san={"BC 000002": {(57, 1076): Decimal(696), (57, 9): Decimal(100)},
                                   "BC 000003": {(57, 1077): Decimal(700), (57, 9): Decimal(100)}})
    f2, dem = kiem_lo(lo, port, store)
    assert _doc_cot_kiem(lo, f2, r[0]) == "Khớp · Trọn giấy"
    assert _doc_cot_kiem(lo, f2, r[1]) == "Khớp · Một phần giấy"
    # diện tích Excel lệch nhỏ đã sửa theo MPLIS: xác định loại theo diện tích sau sửa
    assert _doc_cot_kiem(lo, f2, r[2]).startswith("Đã sửa theo MPLIS") and _doc_cot_kiem(lo, f2, r[2]).endswith(" · Một phần giấy")
    assert dem["khớp"] == 2 and dem["đã sửa"] == 1


def test_kiem_mplis_loai_khong_xac_dinh_la_can_xem(tmp_path, store):
    from decimal import Decimal

    from tiep_nhan.core.kiem_mplis import kiem_lo
    from tiep_nhan.mplis.fake import FakeLuong
    lo = _lo_nn(tmp_path, 2)
    r = [d.excel_row for d in lo.dong]
    port = FakeLuong(tren_mplis_san={r[0]: _khop(0), r[1]: _khop(1)},
                     thua_gcn_san={"BC 000001": {(57, 9): Decimal(100)}})
    f2, dem = kiem_lo(lo, port, store)
    assert _doc_cot_kiem(lo, f2, r[0]) == "CẦN XEM: Tờ 57 thửa 1075 không có trong GCN trên MPLIS (GCN có: tờ 57 thửa 9)"
    assert _doc_cot_kiem(lo, f2, r[1]) == "Khớp · Trọn giấy"
    assert dem["cần xem"] == 1


def test_kiem_mplis_doc_thua_gcn_loi_thi_can_xem_het_phien_thi_dung(tmp_path, store):
    from tiep_nhan.core.kiem_mplis import kiem_lo
    from tiep_nhan.mplis.fake import FakeLuong
    from tiep_nhan.mplis.port import HetPhien
    lo = _lo_nn(tmp_path, 1)
    r = lo.dong[0].excel_row
    port = FakeLuong(tren_mplis_san={r: _khop(0)}, loi_thua_gcn=RuntimeError("MPLIS có 2 GCN số BC 000001 trên thửa, cần người kiểm"))
    f2, _ = kiem_lo(lo, port, store)
    assert _doc_cot_kiem(lo, f2, r) == "CẦN XEM: MPLIS có 2 GCN số BC 000001 trên thửa, cần người kiểm"
    with pytest.raises(HetPhien):
        kiem_lo(lo, FakeLuong(tren_mplis_san={r: _khop(0)}, loi_thua_gcn=HetPhien("hết")), store)


def test_kiem_mplis_loai_can_xem_thi_khong_sua_lech_nho(tmp_path, store):
    from decimal import Decimal

    from tiep_nhan.core.kiem_mplis import kiem_lo
    from tiep_nhan.mplis.fake import FakeLuong
    lo = _lo_nn(tmp_path, 1)
    r = lo.dong[0].excel_row
    port = FakeLuong(tren_mplis_san={r: _khop(0, dien_tich=700)}, thua_gcn_san={"BC 000001": {(57, 9): Decimal(100)}})
    f2, _ = kiem_lo(lo, port, store)
    from openpyxl import load_workbook
    ws = load_workbook(f2)[lo.cfg.sheet]
    assert ws.cell(r, ws.max_column).value.startswith("CẦN XEM: Tờ 57 thửa 1075")
    assert ws[f"{lo.cfg.cot['dien_tich']['cot']}{r}"].value == 696  # không sửa thành 700
