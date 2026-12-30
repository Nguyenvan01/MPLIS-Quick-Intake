"""Các luồng mới (config/luong): đọc Excel, kiểm tra, tách người, chạy từng bước với MPLIS giả. Dữ liệu đều là giả."""
import re
import tomllib
from dataclasses import replace
from datetime import datetime

import pytest
from openpyxl import Workbook
from openpyxl.utils import column_index_from_string

from tiep_nhan.core.batch import nap_lo_luong
from tiep_nhan.core.luong_runner import LuongRunner
from tiep_nhan.core.state import StateStore, TrangThai
from tiep_nhan.domain.luong import BUOC_LUU, TEN_BUOC, CauHinhLuong, chu_so, so_chu, so_phat_hanh_trong, tach_nguoi
from tiep_nhan.infra.excel_luong import khop_tieu_de, lam_sach
from tiep_nhan.mplis.fake import FakeLuong
from tiep_nhan.mplis.port import SoPhatHanhTrung

from .conftest import CONFIG


def cau_hinh(ma: str) -> CauHinhLuong:
    return CauHinhLuong.tu_dict(ma, tomllib.loads((CONFIG / "luong" / f"{ma}.toml").read_text(encoding="utf-8")))


CHONG = "001090012345"  # chữ số thứ 4 chẵn: Nam
VO = "001191012346"     # lẻ: Nữ

DONG_CC = {
    "ong_ho_ten": "Nguyễn Văn Thử \n", "ong_nam_sinh": 1990, "ong_cccd": CHONG, "ong_dia_chi": "Xã A, tỉnh B",
    "ba_ho_ten": "Trần Thị Mẫu", "ba_nam_sinh": 1991, "ba_cccd": f"CC\n{VO}", "ba_dia_chi": "Xã A, tỉnh B",
    "so_thua": 999, "so_to": 99, "duong": "Khu đô thị Thử", "doan_duong": "đường Thử", "gia_dat": 25000000, "he_so": 1.15,
    "toa": "T1", "ten_can_ho": "Căn hộ chung cư số T1-01.01\n", "dt_san_can_ho": 46.41, "dt_su_dung_can_ho": 42.58,
    "ma_can_ho": "T1-01.01", "ma_phat_hanh": "TT 00000001", "loai_ho_so": "Cấp giấy chứng nhận lần đầu",
    "loai_de_nghi": "Cấp GCN quyền sử dụng đất", "ben_ban_ten": "CÔNG TY THỬ", "ben_ban_loai_giay_to": "Giấy chứng nhận kinh doanh",
    "ben_ban_so_giay_to": "0000000001", "ben_ban_dia_chi": "Xã A, tỉnh B", "cap_nha": "Nhà chung cư - Cấp II",
    "loai_nha": "Nhà chung cư 10<số tầng<=15 không có tầng hầm", "dt_xay_dung": 46.41, "dt_san": 42.58, "nam_hoan_cong": 2025,
    "ma_ho_so": "H00.00-000000-0001", "so_phieu_chuyen": 16, "ho_so_phap_ly": "Hợp đồng mua bán căn hộ",
}

DONG_NN = {
    "ben_chuyen": f"Hộ ông Lê Văn Bán, CCCD số: {CHONG} và Bà Phạm Thị Bán, CCCD số: {VO}", "dia_chi_ben_chuyen": "Xã Mễ Sở, tỉnh Hưng Yên",
    "so_thua": 1075, "so_to": 57, "dien_tich": 696, "loai_dat": "Đất trồng cây ăn quả lâu năm", "gia_dat": "125.000 đồng",
    "gcn_cu": "Giấy chứng nhận quyền sử dụng đất mang số phát hành: BC 000001 được UBND huyện X cấp", "so_phieu_chuyen": 50,
    "ma_ho_so": "H00.00-000000-0006", "ho_so_phap_ly": "Hợp đồng chuyển nhượng", "loai_ho_so": "Chuyển nhượng quyền sử dụng đất",
    "loai_de_nghi": "Chuyển nhượng", "ben_mua_ten": "CÔNG TY THỬ", "ben_mua_loai_giay_to": "Giấy chứng nhận kinh doanh",
    "ben_mua_so_giay_to": "0000000002", "ben_mua_dia_chi": "Xã A, tỉnh B", "duong": "Xã A", "doan_duong": "Thuộc địa bàn xã A",
}


def tao_file(tmp_path, cfg: CauHinhLuong, dong: list[dict], sua_tieu_de: dict[str, str] | None = None):
    """File Excel đúng bố cục cấu hình: tiêu đề ở dòng tiêu đề cuối, dữ liệu ngay sau."""
    wb = Workbook()
    ws = wb.active
    ws.title = cfg.sheet or "Sheet1"
    for t, c in cfg.cot.items():
        ws.cell(cfg.so_dong_tieu_de, column_index_from_string(c["cot"]), (sua_tieu_de or {}).get(t, c.get("tieu_de", "")))
    for i, v in enumerate(dong):
        for t, x in v.items():
            ws.cell(cfg.so_dong_tieu_de + 1 + i, column_index_from_string(cfg.cot[t]["cot"]), x)
    f = tmp_path / f"{cfg.ma}.xlsx"
    wb.save(f)
    return f


@pytest.fixture
def store(tmp_path):
    return StateStore(tmp_path / "s.sqlite3")


# ----- dữ liệu -----
def test_tach_nguoi_mot_va_hai_nguoi():
    assert tach_nguoi(f"Hộ ông Lê Văn A, CCCD số: {CHONG}") == [tach_nguoi(f"ông Lê Văn A, CCCD số:{CHONG}")[0]]
    ds = tach_nguoi(f"Hộ ông Lê Văn A, CCCD số: {CHONG} và Bà Phạm Thị B, CCCD số: {VO}")
    assert [(n.ten, n.so_giay_to) for n in ds] == [("Lê Văn A", CHONG), ("Phạm Thị B", VO)]


def test_tach_nguoi_thieu_chu_cccd_va_ten_bat_dau_bang_ba():
    ds = tach_nguoi(f"Hộ ông Lê Văn A, CCCD số: {CHONG} và bà Bàng Thị B, {VO}")
    assert [(n.ten, n.so_giay_to) for n in ds] == [("Lê Văn A", CHONG), ("Bàng Thị B", VO)]


def test_tach_nguoi_khong_dau_phay_truoc_so():
    for o in (f"Hộ ông Lê A, CCCD số: {CHONG} và bà Bùi B CCCD {VO}", f"ông Lê A CCCD số: {CHONG} và bà Bùi B {VO}",
              f"Hộ ông Lê A, CCCD số:{CHONG} và Bà Bùi B, CCCD số: {VO[:3]} {VO[3:]}"):
        assert [(n.ten, n.so_giay_to) for n in tach_nguoi(o)] == [("Lê A", CHONG), ("Bùi B", VO)], o


def test_so_phat_hanh_va_so_tien():
    assert so_phat_hanh_trong("mang số phát hành: BC 482530 được UBND") == "BC 482530"
    assert so_phat_hanh_trong("không có số") is None
    gcn_a3 = "Giấy chứng nhận quyền sử dụng đất mang số phát hành: DĐ 456467 được Chi nhánh văn phòng đăng ký đất đai cấp"
    assert so_phat_hanh_trong(gcn_a3) == "DĐ 456467"  # GCN cũ mẫu A3: chữ Đ, 6 chữ số
    assert so_phat_hanh_trong("số phát hành: dđ456467") == "DĐ 456467"
    for o in ("S 000123", "S000123", "s   000123"):  # GCN cũ: một chữ cái, có khi thừa dấu cách
        assert so_phat_hanh_trong(f"Giấy chứng nhận mang số phát hành: {o} được UBND huyện cấp") == "S 000123"
    assert so_phat_hanh_trong("số phát hành: Đ 000123") == "Đ 000123"
    assert so_phat_hanh_trong("số phát hành: BH   000123") == "BH 000123"
    assert so_phat_hanh_trong("số phát hành: QSD 000123") is None
    assert chu_so("125.000 đồng") == "125000" and chu_so(25000000) == "25000000"
    assert so_chu(25000000.0) == "25000000" and so_chu(46.41) == "46.41" and so_chu(None) == ""


def test_lam_sach_o_excel():
    assert lam_sach('"Nguyễn Văn A \n"') == "Nguyễn Văn A"
    assert lam_sach(" Căn hộ số 1\n") == "Căn hộ số 1"
    assert lam_sach(2025) == 2025 and lam_sach("  ") is None


def test_chung_cu_doc_va_lam_sach(tmp_path):
    cfg = cau_hinh("chung_cu")
    lo = nap_lo_luong(tao_file(tmp_path, cfg, [DONG_CC, dict(DONG_CC, ma_can_ho="T1-01.02", ma_phat_hanh="TT 00000002",
                                                                 ba_cccd=f"CC '{VO}")]), cfg)
    assert not [v for v in lo.van_de if v.muc == "loi"]
    d = lo.dong[0]
    assert d.key == "chung_cu|H00.00-000000-0001|T1-01.01"
    assert d.chu("ten_can_ho") == "Căn hộ chung cư số T1-01.01"
    chong, vo = d.nguoi_nhan.chong_vo
    assert (chong.ho_ten, vo.cccd, vo.loai_giay_to) == ("Nguyễn Văn Thử", VO, "Căn cước")  # "CC\n" là thẻ Căn cước
    assert lo.dong[1].nguoi_nhan.chong_vo[1].cccd == VO


def test_chung_cu_chan_dong_sai(tmp_path):
    cfg = cau_hinh("chung_cu")
    dong = [DONG_CC,
            dict(DONG_CC, ma_can_ho="T1-02", ma_phat_hanh=None),                          # thiếu số phát hành
            dict(DONG_CC, ma_can_ho="T1-03", ma_phat_hanh="TT 3", ong_cccd=VO),          # hai người cùng là Nữ
            dict(DONG_CC, ma_phat_hanh="TT 4"),                                          # trùng khóa dòng 4
            dict(DONG_CC, ma_can_ho="T1-05", ong_ho_ten=None, ong_cccd=None, ong_nam_sinh=None, ong_dia_chi=None,
                 ba_ho_ten=None, ba_cccd=None, ba_nam_sinh=None, ba_dia_chi=None, ma_phat_hanh="TT 5")]  # không có người nhận
    lo = nap_lo_luong(tao_file(tmp_path, cfg, dong), cfg)
    assert [d.excel_row for d in lo.dong] == [4]
    ma = {(v.excel_row, v.ma) for v in lo.van_de if v.muc == "loi"}
    assert {(5, "BR-10"), (6, "BR-09"), (7, "BR-03"), (8, "BR-01")} <= ma


def test_nong_nghiep_chan_dong_sai(tmp_path):
    cfg = cau_hinh("dat_nong_nghiep")
    dong = [DONG_NN,
            dict(DONG_NN, so_thua=2, ben_mua_so_giay_to=100000002),                                # ô kiểu số: mất số 0 đầu
            dict(DONG_NN, so_thua="3 + 4"),                                                         # nhiều thửa một dòng
            dict(DONG_NN, so_thua=5, ben_chuyen=f"Hộ ông Lê A, CCCD số: {CHONG}, {VO}"),           # 2 số, 1 người
            dict(DONG_NN, ma_ho_so="H00.00-000000-0007"),                                          # trùng tờ/thửa dòng 3
            dict(DONG_NN, so_thua=6, gcn_cu="GCN mang số phát hành: bc000001 được cấp")]          # trùng GCN cũ dòng 3
    lo = nap_lo_luong(tao_file(tmp_path, cfg, dong), cfg)
    assert [d.excel_row for d in lo.dong] == [3]
    ma = {(v.excel_row, v.ma) for v in lo.van_de if v.muc == "loi"}
    assert {(4, "BR-02"), (5, "BR-03"), (6, "BR-01"), (7, "BR-03"), (8, "BR-03")} <= ma
    assert any("kiểu số" in v.noi_dung for v in lo.van_de if v.excel_row == 4)
    assert CHONG not in " ".join(v.noi_dung for v in lo.van_de)


def test_chung_cu_nhieu_can_chung_thua_khong_bao_trung(tmp_path):
    cfg = cau_hinh("chung_cu")
    lo = nap_lo_luong(tao_file(tmp_path, cfg, [DONG_CC, dict(DONG_CC, ma_can_ho="T1-02", ma_phat_hanh="TT 2")]), cfg)
    assert len(lo.dong) == 2 and not [v for v in lo.van_de if v.muc == "loi"]


def test_file_hong_bao_loi_file(tmp_path):
    cfg = cau_hinh("chung_cu")
    for ten in ("hong.xlsx", "cu.xls"):
        f = tmp_path / ten
        f.write_bytes(b"khong phai file excel")
        lo = nap_lo_luong(f, cfg)
        assert lo.dong == [] and [v.ma for v in lo.van_de] == ["FILE"]


def test_tieu_de_khop_tron_hoac_dau_o():
    assert khop_tieu_de("CMND/ ", "CMND") and khop_tieu_de("Địa chỉ thường trú", "Địa chỉ")
    assert khop_tieu_de("Mã căn hộ ", "Mã căn hộ") and khop_tieu_de("Đường, Vị trí thửa đất", "Đường")
    assert not khop_tieu_de("Ghi chú Mã phát hành", "Mã phát hành") and not khop_tieu_de("Đường đi", "Đường đ")
    assert not khop_tieu_de("Thông tin về bên chuyển nhượng quyền", "bên chuyển nhượng")


@pytest.mark.parametrize("ma, cot", [("chung_cu", "Y"), ("dat_nong_nghiep", "S")])
def test_chen_cot_lam_lech_thi_bao_br10(tmp_path, ma, cot):
    from openpyxl import load_workbook
    cfg = cau_hinh(ma)
    f = tao_file(tmp_path, cfg, [DONG_CC if ma == "chung_cu" else DONG_NN])
    assert not nap_lo_luong(f, cfg).van_de
    wb = load_workbook(f)
    wb.active.insert_cols(column_index_from_string(cot))
    wb.save(f)
    lo = nap_lo_luong(f, cfg)
    assert lo.dong == [] and lo.van_de and {v.ma for v in lo.van_de} == {"BR-10"}


def test_tieu_de_that_qua_kiem_tra(tmp_path):
    """Tiêu đề như file thật (3 dòng, ô gộp) phải qua với cấu hình chung_cu."""
    cfg = cau_hinh("chung_cu")
    wb = Workbook()
    ws = wb.active
    ws.title = cfg.sheet
    dong3 = {"B": "Họ và tên", "C": "Năm sinh", "D": "CMND/ ", "E": "Địa chỉ thường trú", "F": "Họ và tên", "G": "Năm sinh",
             "H": "CMND/\n", "I": "Địa chỉ thường trú", "V": "Xây dựng (m²)", "W": "Sử dụng (m²)", "U": "Tầng hầm"}
    dong2 = {"B": "Ông", "F": "Bà", "J": "Thửa đất", "K": "Tờ bản đồ", "L": "Địa chỉ", "M": "Đường, Vị trí thửa đất",
             "N": "Đường, Vị trí thửa đất", "O": "Giá đất theo bảng giá (đồng/m", "P": "hệ số", "Q": "Diện \ntích (m²)\n",
             "R": "Tòa", "S": "Loại nhà ở", "T": "Số tầng", "V": "Diện tích", "X": "Năm hoàn thành xây dựng", "Y": "Mã căn hộ ",
             "Z": "Mã phát hành", "AA": "Loại hồ sơ", "AB": "Loại đề nghị",
             "AC": "Thông tin về bên chuyển nhượng quyền sử dụng đất , tài sản gắn liền với đất", "AG": "Cấp nhà ở",
             "AI": "Diện tích xây dựng", "AJ": "Diện tích sàn", "AK": "Năm hoàn thành xây dựng", "AL": "Mã hồ sơ",
             "AM": "Số phiếu chuyển", "AN": "Hồ sơ pháp lý"}
    for c, x in dong2.items():
        ws[f"{c}2"] = x
    for c, x in dong3.items():
        ws[f"{c}3"] = x
    for a, b in (("B2", "E2"), ("F2", "I2"), ("J2", "J3"), ("Y2", "Y3"), ("Z2", "Z3")):
        ws.merge_cells(f"{a}:{b}")
    ws["A1"] = "Thông tin về đất"
    f = tmp_path / "that.xlsx"
    wb.save(f)
    from tiep_nhan.infra.excel_luong import doc_file
    assert doc_file(f, cfg.sheet, cfg.so_dong_tieu_de, cfg.cot)[1] == []


def test_tieu_de_lech_thi_dung_ca_file(tmp_path):
    cfg = cau_hinh("chung_cu")
    lo = nap_lo_luong(tao_file(tmp_path, cfg, [DONG_CC], sua_tieu_de={"ma_phat_hanh": "Ghi chú"}), cfg)
    assert lo.dong == [] and lo.van_de[0].ma == "BR-10" and "Mã phát hành" in lo.van_de[0].noi_dung


def test_nong_nghiep_duong_mang_gia_tri_loai_dat(tmp_path):
    cfg = cau_hinh("dat_nong_nghiep")
    dong = [DONG_NN,
            dict(DONG_NN, so_thua=1076, duong="Đất trồng cây ăn quả lâu năm", doan_duong="Xã A"),
            dict(DONG_NN, so_thua=1077, loai_dat="Đất bằng trồng cây hàng năm khác", duong="Đất trồng cây ăn quả lâu năm")]
    lo = nap_lo_luong(tao_file(tmp_path, cfg, dong), cfg)
    assert [d.excel_row for d in lo.dong] == [3]
    assert {v.excel_row for v in lo.van_de if v.ma == "BR-11"} == {4, 5}  # dòng 5: giá trị của cột Loại đất ở dòng khác
    assert [n.ten for n in tach_nguoi(lo.dong[0].gia_tri["ben_chuyen"])] == ["Lê Văn Bán", "Phạm Thị Bán"]


def test_lien_ke_dung_luong_cu():
    """Lần 1 (tạo hồ sơ) vẫn chạy bằng Runner cũ; config chỉ khai các bước Chuyển thuế (lần 2)."""
    cfg = cau_hinh("lien_ke")
    assert cfg.trang_thai == "luong_cu" and not cfg.san_sang and BUOC_LUU not in cfg.buoc
    with pytest.raises(ValueError, match="không chạy ở màn Luồng"):
        LuongRunner(cfg, [], FakeLuong(), None).run()


@pytest.mark.parametrize("buoc, chu", [
    (["tiep_nhan", "chuyen_phan_cong"], "đúng một bước 'luu_ho_so'"),                  # thiếu Lưu: chạy thử sẽ làm hết
    (["tiep_nhan", "luu_ho_so", "luu_ho_so"], "đúng một bước 'luu_ho_so'"),
    (["tiep_nhan", "chuyen_phan_cong", "luu_ho_so"], "chuyen_phan_cong đứng trước"),  # bước ghi trước Lưu
    (["tiep_nhan", "luu", "luu_ho_so"], "bước luu không có"),                          # tên lạ (hàm kế thừa)
])
def test_cau_hinh_buoc_sai_bao_ngay(buoc, chu):
    d = tomllib.loads((CONFIG / "luong" / "chung_cu.toml").read_text(encoding="utf-8"))
    d["buoc"] = buoc
    with pytest.raises(ValueError, match=re.escape(chu)):
        CauHinhLuong.tu_dict("chung_cu", d)


def test_cau_hinh_thieu_cot_bao_ngay():
    d = tomllib.loads((CONFIG / "luong" / "chung_cu.toml").read_text(encoding="utf-8"))
    del d["cot"]["ma_phat_hanh"]
    with pytest.raises(ValueError, match="ma_phat_hanh"):
        CauHinhLuong.tu_dict("chung_cu", d)


# ----- chạy từng bước -----
def _lo(tmp_path, n=2):
    cfg = cau_hinh("chung_cu")
    dong = [dict(DONG_CC, ma_can_ho=f"T1-{i}", ma_phat_hanh=f"TT {i}") for i in range(n)]
    return cfg, nap_lo_luong(tao_file(tmp_path, cfg, dong), cfg).dong


def chay(cfg, dong, port, store, dry=False, can_bo=""):
    ev = []
    LuongRunner(cfg, dong, port, store, dry_run=dry, can_bo=can_bo, on_event=lambda *e: ev.append(e)).run()
    return ev


def test_chay_thu_dung_truoc_luu(tmp_path, store):
    cfg, dong = _lo(tmp_path)
    port = FakeLuong()
    ev = chay(cfg, dong, port, store, dry=True)
    assert port.so_lan_luu == 0
    assert {b for _, b in port.goi} == set(cfg.buoc[:cfg.buoc.index(BUOC_LUU)])
    assert [e[1] for e in ev if e[1] != "Đang chạy"] == ["Chạy thử"] * 2
    assert all(store.get(d.key).trang_thai is TrangThai.CHO for d in dong)


def test_chay_that_di_het_cac_buoc(tmp_path, store):
    cfg, dong = _lo(tmp_path, 1)
    port = FakeLuong()
    chay(cfg, dong, port, store)
    assert [b for _, b in port.goi] == list(cfg.buoc)
    bg = store.get(dong[0].key)
    assert (bg.trang_thai, bg.ma_ho_so, bg.duong_dan) == (TrangThai.THANH_CONG, "BN-0001", "fake://BN-0001")
    assert port.ctx_nhan[-1] == {"can_bo": "ndanh.tnmt", "ma_ho_so": "BN-0001", "xa": "Mỹ Hào"}  # cán bộ, xã mặc định của luồng


def test_loi_truoc_luu_la_loi_va_chay_dong_sau(tmp_path, store):
    cfg, dong = _lo(tmp_path)
    port = FakeLuong(loi={(dong[0].excel_row, "tiep_nhan"): RuntimeError("Không chọn được quy trình")})
    ev = chay(cfg, dong, port, store, can_bo="abc")
    bg = store.get(dong[0].key)
    assert bg.trang_thai is TrangThai.LOI and bg.ghi_chu == f"Dòng {dong[0].excel_row}, bước 'Tiếp nhận hồ sơ': Không chọn được quy trình"
    assert store.get(dong[1].key).trang_thai is TrangThai.THANH_CONG and port.so_lan_luu == 1
    assert port.ctx_nhan[-1]["can_bo"] == "abc"
    assert ("Lỗi" in [e[1] for e in ev if e[0] == dong[0].key])


def test_loi_sau_luu_can_kiem_tra_va_khong_lam_lai(tmp_path, store):
    cfg, dong = _lo(tmp_path, 1)
    r = dong[0].excel_row
    port = FakeLuong(loi={(r, "them_gcn"): SoPhatHanhTrung("TT 0")})
    chay(cfg, dong, port, store)
    bg = store.get(dong[0].key)
    assert bg.trang_thai is TrangThai.CAN_KIEM_TRA and bg.ma_ho_so == "BN-0001"
    assert bg.ghi_chu == f"Dòng {r}, bước 'Thêm giấy chứng nhận': MPLIS báo số phát hành \"TT 0\" đã cấp cho GCN khác"
    port.loi.clear()
    chay(cfg, dong, port, store)  # chạy lại: bỏ qua, không Lưu lần hai
    assert port.so_lan_luu == 1 and port.goi.count((r, "luu_ho_so")) == 1


def test_bi_ngat_sau_luu_thi_chuyen_nguoi_kiem_tra(tmp_path, store):
    cfg, dong = _lo(tmp_path, 1)
    store.mark(dong[0].key, TrangThai.DA_LUU, "Xong bước: Lưu hồ sơ", "BN-0009")
    port = FakeLuong()
    assert chay(cfg, dong, port, store, dry=True)[0][1] == "Bỏ qua"
    chay(cfg, dong, port, store)
    bg = store.get(dong[0].key)
    assert port.goi == [] and bg.trang_thai is TrangThai.CAN_KIEM_TRA and "dừng giữa chừng" in bg.ghi_chu


def test_so_phat_hanh_da_cap_thi_dung_truoc_khi_tao(tmp_path, store):
    cfg, dong = _lo(tmp_path)
    port = FakeLuong(so_da_cap_san={"TT 0"})
    ev = chay(cfg, dong, port, store, dry=True)
    assert [r for r, _ in port.goi] == [dong[1].excel_row] and store.get(dong[0].key).trang_thai is TrangThai.CHO
    assert ev[0][1] == "Lỗi" and 'Số phát hành "TT 0" đã cấp trên MPLIS' in ev[0][2]
    port.goi.clear()
    chay(cfg, dong, port, store)
    bg = store.get(dong[0].key)
    assert bg.trang_thai is TrangThai.LOI and "có thể căn đã có hồ sơ" in bg.ghi_chu
    assert port.so_lan_luu == 1 and dong[0].excel_row not in [r for r, _ in port.goi]


def test_khong_tra_duoc_so_phat_hanh_van_chay(tmp_path, store):
    from tiep_nhan.mplis.port import KhongDungApi
    cfg, dong = _lo(tmp_path, 1)
    port = FakeLuong(so_da_cap_san={"TT 0"}, loi_kiem_so=KhongDungApi("tắt API"))
    chay(cfg, dong, port, store)
    assert store.get(dong[0].key).trang_thai is TrangThai.THANH_CONG


def _lo_nn(tmp_path, n=2):
    cfg = cau_hinh("dat_nong_nghiep")
    dong = [dict(DONG_NN, so_thua=1075 + i, gcn_cu=f"GCN mang số phát hành: BC 00000{i} được cấp") for i in range(n)]
    return cfg, nap_lo_luong(tao_file(tmp_path, cfg, dong), cfg).dong


def test_thua_dang_co_ho_so_chua_tra_thi_dung_truoc_khi_tao(tmp_path, store):
    cfg, dong = _lo_nn(tmp_path)
    port = FakeLuong(chua_tra_san={("57", "1075"): ["1204912026002341 (ThuLyHoSo)"]})
    ev = chay(cfg, dong, port, store, dry=True)
    assert [r for r, _ in port.goi][:1] == [dong[1].excel_row] and ev[0][1] == "Lỗi"
    assert "tờ 57 thửa 1075 đang có hồ sơ chưa trả kết quả trên MPLIS: 1204912026002341 (ThuLyHoSo)" in ev[0][2]
    chay(cfg, dong, port, store)
    assert store.get(dong[0].key).trang_thai is TrangThai.LOI and store.get(dong[1].key).trang_thai is TrangThai.THANH_CONG
    assert port.so_lan_luu == 1


def test_khong_tra_duoc_ho_so_theo_thua_thi_dung(tmp_path, store):
    from tiep_nhan.mplis.port import KhongDungApi
    cfg, dong = _lo_nn(tmp_path, 1)
    port = FakeLuong(loi_tra_thua=KhongDungApi("hết phiên"))
    ev = chay(cfg, dong, port, store)
    assert port.goi == [] and ev[0][1] == "Lỗi" and "không tra được hồ sơ của tờ 57 thửa 1075" in ev[0][2]
    assert store.get(dong[0].key).trang_thai is TrangThai.LOI


def test_can_ho_da_luu_duoi_ma_ho_so_khac_thi_khong_tao_lai(tmp_path, store):
    """Sửa Mã hồ sơ trong Excel sau khi đã chạy: khóa đổi nhưng căn hộ vẫn là căn đã có hồ sơ."""
    cfg, dong = _lo(tmp_path, 1)
    port = FakeLuong(loi={(dong[0].excel_row, "nhap_chu_su_dung"): RuntimeError("hết phiên")})
    chay(cfg, dong, port, store)  # dừng sau Lưu, trước Thêm GCN: MPLIS chưa có số phát hành để chặn
    assert store.get(dong[0].key).trang_thai is TrangThai.CAN_KIEM_TRA
    moi = nap_lo_luong(tao_file(tmp_path, cfg, [dict(DONG_CC, ma_can_ho="T1-0", ma_phat_hanh="TT 0", ma_ho_so="H00.00-000000-0099")]),
                       cfg).dong
    assert moi[0].key != dong[0].key
    port.loi.clear()
    ev = chay(cfg, moi, port, store)
    assert port.so_lan_luu == 1 and ev[0][1] == "Lỗi"
    assert "căn T1-0 đã có hồ sơ BN-0001 từ lần chạy trước với Mã hồ sơ khác (H00.00-000000-0001)" in ev[0][2]
    assert store.get(moi[0].key).trang_thai is TrangThai.LOI


def test_can_ho_chi_loi_truoc_luu_thi_van_chay_voi_ma_ho_so_moi(tmp_path, store):
    cfg, dong = _lo(tmp_path, 1)
    store.mark(dong[0].key, TrangThai.LOI, "lỗi trước Lưu")
    moi = nap_lo_luong(tao_file(tmp_path, cfg, [dict(DONG_CC, ma_can_ho="T1-0", ma_phat_hanh="TT 0", ma_ho_so="H00.00-000000-0099")]),
                       cfg).dong
    chay(cfg, moi, FakeLuong(), store)
    assert store.get(moi[0].key).trang_thai is TrangThai.THANH_CONG


def test_nhieu_can_chung_mot_ma_ho_so_deu_chay(tmp_path, store):
    """Một Mã hồ sơ (cột AL) có nhiều căn: căn này đã lập phiếu chuyển không chặn các căn khác cùng mã."""
    cfg, dong = _lo(tmp_path, 3)
    assert len({d.gia_tri["ma_ho_so"] for d in dong}) == 1 and len({d.key for d in dong}) == 3
    ev = chay(cfg, dong, FakeLuong(), store)
    assert [e[1] for e in ev if e[1] in ("Thành công", "Lỗi")] == ["Thành công"] * 3, ev


def test_chung_cu_khong_tra_ho_so_theo_thua(tmp_path, store):
    cfg, dong = _lo(tmp_path, 1)  # nhiều căn hộ chung một thửa: không chặn theo thửa
    port = FakeLuong(chua_tra_san={("99", "999"): ["x (ThuLyHoSo)"]})
    chay(cfg, dong, port, store)
    assert store.get(dong[0].key).trang_thai is TrangThai.THANH_CONG


def test_trace_hong_van_ghi_trang_thai(tmp_path, store):
    cfg, dong = _lo(tmp_path, 1)
    port = FakeLuong(loi={(dong[0].excel_row, "tiep_nhan"): RuntimeError("lỗi")})

    def hong(key, keep):
        raise RuntimeError("Target closed")
    port.trace_stop = hong
    ev = chay(cfg, dong, port, store)
    assert store.get(dong[0].key).trang_thai is TrangThai.LOI and ev[-1][1] == "Lỗi"


def test_loi_luc_luu_khong_ve_loi(tmp_path, store):
    """Bấm Lưu rồi mới lỗi: hồ sơ có thể đã tạo nên phải Cần kiểm tra, không cho chạy lại tạo trùng."""
    cfg, dong = _lo(tmp_path, 1)
    from playwright.sync_api import TimeoutError as PwTimeout
    ev = chay(cfg, dong, FakeLuong(loi={(dong[0].excel_row, "luu_ho_so"): PwTimeout("Timeout 30000ms exceeded.")}), store)
    assert store.get(dong[0].key).trang_thai is TrangThai.CAN_KIEM_TRA
    assert ev[-1][2].startswith(f"Dòng {dong[0].excel_row}, bước 'Lưu hồ sơ': MPLIS tải chậm: chờ 30 giây chưa thấy ô hoặc nút")


# ----- thao tác MPLIS: hàm thuần và đối chiếu cấu hình với code -----
from pathlib import Path  # noqa: E402

from tiep_nhan.mplis.locators import Locators  # noqa: E402
from tiep_nhan.mplis.pages.luong import chon_mot, chon_to_chuc, co_tu, da_chon, khop_chu  # noqa: E402
from tiep_nhan.mplis.ui_adapter import TRANG_LUONG  # noqa: E402


def test_khop_chu_nhu_nguoi_dung_chon():
    assert khop_chu("Xã Mễ Sở:", "Xã Mễ Sở") and khop_chu("Đường Trịnh Văn Bô", "đường Trịnh Văn Bô")
    assert khop_chu("Nhà chung cư 10< số tầng <=15 không có tầng hầm", "Nhà chung cư 10<số tầng<=15 không có tầng hầm")
    assert not khop_chu("Khu đấu giá cho nhân dân làm nhà ở xã Mễ Sở (cũ):", "Xã Mễ Sở")


def test_chon_mot_dung_mot_muc():
    ds = ["Khu đấu giá cho nhân dân làm nhà ở xã Mễ Sở (cũ):", "Xã Mễ Sở:"]
    assert chon_mot(ds, "Xã Mễ Sở") == 1
    assert chon_mot(["Cấp 3", "Cấp 3"], "Cấp 3") == 0  # mục trùng hệt chữ: lấy mục đầu
    with pytest.raises(RuntimeError, match="không có lựa chọn"):
        chon_mot(ds, "Xã Khác")
    with pytest.raises(RuntimeError, match="khớp 2 lựa chọn khác nhau"):
        chon_mot(["Toà nhà T1 / dự án A", "Toà nhà T1 / dự án B"], "T1", khop=co_tu)


def test_co_tu_ma_toa():
    assert co_tu("Toà nhà CT3C / thuộc Dự án Lạc Hồng Phúc", "CT3C")
    assert not co_tu("Toà nhà CT3C1 / thuộc Dự án", "CT3C")


def test_chon_to_chuc_nhieu_dong_khop_lay_dong_dau():
    dong = [["", "Công ty cổ phần Thử", "", "0900000001", "", "Xã A"]] * 3
    assert chon_to_chuc(dong, "CÔNG TY CỔ PHẦN THỬ", "0900000001", 1, 3) == 0
    with pytest.raises(RuntimeError, match="Tra cứu tổ chức không có"):
        chon_to_chuc(dong, "CÔNG TY CỔ PHẦN THỬ", "0900000002", 1, 3)
    khac = dong[:1] + [["", "Công ty cổ phần Thử", "", "0900000001", "", "Xã B"]]
    assert chon_to_chuc(khac, "Công ty cổ phần Thử", "0900000001", 1, 3) == 0  # khác địa chỉ vẫn lấy dòng đầu


def test_buoc_chi_goi_ham_cua_luong():
    from tiep_nhan.mplis.pages.chung_cu import ChungCuPage
    from tiep_nhan.mplis.ui_adapter import PlaywrightMplis

    class Trang(ChungCuPage):
        def __init__(self): ...
        def tiep_nhan(self, d, ctx):
            return "đã điền"
    ad = PlaywrightMplis.__new__(PlaywrightMplis)
    ad._luong, ad.hoi_so_moi = {"chung_cu": Trang()}, None
    assert ad.buoc("chung_cu", "tiep_nhan", None, {}) == "đã điền"
    for ten in ("luu", "hoan_tat", "chon_gcn", "_l", "__init__"):  # kế thừa từ TiepNhanPage/ChuyenQuyenPage, hoặc hàm nội bộ
        with pytest.raises(RuntimeError, match="chưa có bước"):
            ad.buoc("chung_cu", ten, None, {})


@pytest.mark.parametrize("ma", ["chung_cu", "dat_nong_nghiep", "lien_ke"])
def test_moi_buoc_trong_cau_hinh_co_ham(ma):
    cfg, lop = cau_hinh(ma), TRANG_LUONG[ma]
    assert cfg.buoc and not [b for b in cfg.buoc if b not in TEN_BUOC or not callable(getattr(lop, b, None))]


def test_moi_locator_code_goi_deu_co_trong_toml():
    L = Locators.doc(CONFIG / "locators.toml")
    nguon = "".join((Path(__file__).parents[1] / "src/tiep_nhan/mplis/pages" / f).read_text(encoding="utf-8")
                    for f in ("luong.py", "chung_cu.py", "dat_nong_nghiep.py", "lien_ke.py"))
    ten = set(re.findall(r'_(?:l|lh|thay|tab|chon|dien|dien_ngay|go|tick)\("(\w+)"', nguon))
    ten |= set(re.findall(r'_(?:bam|cap_nhat)\([^"\n]*"(tb_\w+)"', nguon))
    ten |= {x for m in re.findall(r'_sua\("(\w+)", "(\w+)", "(\w+)"', nguon) for x in m}
    assert len(ten) > 40
    assert not sorted(t for t in ten if t not in L.data["luong"])


def test_da_chon_doc_lai_o_select2():
    mua = "Toà nhà CT3C\n thuộc Dự án đầu tư xây dựng nhà ở, phường Mỹ Hào"
    assert da_chon("Toà nhà CT3C", mua)            # MPLIS chỉ hiện phần đầu (lượt chạy thật 27/11/2026)
    assert da_chon("Xã Mễ Sở:", "Xã Mễ Sở:")
    assert not da_chon("Tìm nhà chung cư", mua) and not da_chon("", mua)


def test_mot_nguoi_khong_ghi_so_giay_to_van_chay(tmp_path):
    """Người bán lấy từ GCN cũ: ô cột B thiếu số giấy tờ chỉ cảnh báo; nhiều số hơn số người (tách sót) mới chặn."""
    cfg = cau_hinh("dat_nong_nghiep")
    lo = nap_lo_luong(tao_file(tmp_path, cfg, [dict(DONG_NN, ben_chuyen="Hộ bà Phạm Thị Thử")]), cfg)
    assert [d.excel_row for d in lo.dong] == [3]
    assert {v.ma for v in lo.van_de} == {"BR-02"} and all(v.muc == "canh_bao" for v in lo.van_de)


@pytest.mark.parametrize("ma", ["chung_cu", "dat_nong_nghiep"])
def test_file_mau_doc_lai_khong_loi_va_khong_co_dong_du_lieu(tmp_path, ma):
    from openpyxl import load_workbook
    from tiep_nhan.infra.excel_luong import ghi_file_mau
    cfg = cau_hinh(ma)
    f = ghi_file_mau(tmp_path / "mau.xlsx", cfg.sheet, cfg.so_dong_tieu_de, cfg.cot, cfg.bat_buoc)
    lo = nap_lo_luong(f, cfg)
    assert lo.dong == [] and lo.van_de == []  # không có dòng ví dụ: file mẫu để trống không chạy nhầm lên MPLIS được
    ws = load_workbook(f)[cfg.sheet]
    for ten, c in cfg.cot.items():
        o = ws[f"{c['cot']}{cfg.so_dong_tieu_de}"]
        assert o.value and o.comment and f"Ví dụ: {c['vi_du']}" in o.comment.text, ten
        assert ("Bắt buộc" in o.comment.text) is (ten in cfg.bat_buoc), ten


@pytest.mark.parametrize("ma", ["chung_cu", "dat_nong_nghiep"])
def test_vi_du_cua_moi_cot_dung_dinh_dang_tool_doc(tmp_path, ma):
    cfg = cau_hinh(ma)
    lo = nap_lo_luong(tao_file(tmp_path, cfg, [{t: c["vi_du"] for t, c in cfg.cot.items()}]), cfg)
    assert len(lo.dong) == 1 and [v for v in lo.van_de if v.muc == "loi"] == []


# ----- chạy tiếp hồ sơ Cần kiểm tra (người dùng tích dòng rồi Chạy thật, 02/12/2026) -----
def test_chay_tiep_tu_buoc_loi_khong_tao_ho_so_moi(tmp_path, store):
    cfg, dong = _lo_nn(tmp_path, 1)
    k = cfg.buoc.index("cap_nhat_thanh_phan")
    port = FakeLuong(loi={(dong[0].excel_row, cfg.buoc[k]): RuntimeError("MPLIS chậm")})
    chay(cfg, dong, port, store)
    bg = store.get(dong[0].key)
    assert bg.trang_thai is TrangThai.CAN_KIEM_TRA and bg.ma_ho_so == "BN-0001" and bg.duong_dan
    port.loi.clear()
    port.goi.clear()
    ev = chay(cfg, dong, port, store)
    assert [b for _, b in port.goi] == list(cfg.buoc[k:]) and port.so_lan_luu == 1  # làm lại bước lỗi rồi đi tiếp, không Lưu lại
    assert port.mo == [bg.duong_dan]
    sau = store.get(dong[0].key)
    assert (sau.trang_thai, sau.ma_ho_so) == (TrangThai.THANH_CONG, "BN-0001") and ev[-1][1] == "Thành công"


def test_chay_tiep_loi_lan_nua_van_can_kiem_tra_o_buoc_moi(tmp_path, store):
    cfg, dong = _lo_nn(tmp_path, 1)
    r = dong[0].excel_row
    port = FakeLuong(loi={(r, "cap_nhat_thanh_phan"): RuntimeError("a")})
    chay(cfg, dong, port, store)
    port.loi = {(r, "lap_phieu_chuyen"): RuntimeError("b")}
    chay(cfg, dong, port, store)
    bg = store.get(dong[0].key)
    assert bg.trang_thai is TrangThai.CAN_KIEM_TRA and "'Lập phiếu chuyển thuế'" in bg.ghi_chu and port.so_lan_luu == 1


def test_chay_tiep_sau_khi_tool_bi_tat_giua_chung(tmp_path, store):
    """Tắt tool sau mốc "Xong bước: X": lần sau làm từ bước kế tiếp X."""
    cfg, dong = _lo_nn(tmp_path, 1)
    store.mark(dong[0].key, TrangThai.DA_LUU, "Xong bước: Chuyển phân công", "BN-7", duong_dan="https://x/CapNhatHoSo?id=7")
    port = FakeLuong()
    chay(cfg, dong, port, store)
    assert [b for _, b in port.goi] == list(cfg.buoc[cfg.buoc.index("chuyen_phan_cong") + 1:]) and port.so_lan_luu == 0
    assert store.get(dong[0].key).trang_thai is TrangThai.THANH_CONG and port.mo == ["https://x/CapNhatHoSo?id=7"]


@pytest.mark.parametrize("buoc", ["luu_ho_so", "chon_gcn", "chuyen_quyen_buoc_2", "thua_dat"])
def test_khong_chay_tiep_khi_dung_o_buoc_khong_tu_mo_duoc(tmp_path, store, buoc):
    cfg, dong = _lo_nn(tmp_path, 1)
    port = FakeLuong(loi={(dong[0].excel_row, buoc): RuntimeError("x")})
    chay(cfg, dong, port, store)
    port.loi.clear()
    port.goi.clear()
    ev = chay(cfg, dong, port, store)
    bg = store.get(dong[0].key)
    assert not port.goi and bg.trang_thai is TrangThai.CAN_KIEM_TRA and ev[-1][1] == "Cần kiểm tra"
    assert "làm tiếp tay trên MPLIS" in ev[-1][2]


def test_chay_thu_khong_dung_dong_can_kiem_tra(tmp_path, store):
    cfg, dong = _lo_nn(tmp_path, 1)
    port = FakeLuong(loi={(dong[0].excel_row, "cap_nhat_thanh_phan"): RuntimeError("x")})
    chay(cfg, dong, port, store)
    port.loi.clear()
    port.goi.clear()
    ev = chay(cfg, dong, port, store, dry=True)
    assert not port.goi and ev[-1][1] == "Bỏ qua" and store.get(dong[0].key).trang_thai is TrangThai.CAN_KIEM_TRA


def test_dat_nong_nghiep_xa_cua_thua_lay_tu_cot_dia_chi(tmp_path, store):
    """Người dùng chốt 15/12/2026: xã của thửa là tên xã trong cột C Địa chỉ, không cố định Mễ Sở."""
    cfg = cau_hinh("dat_nong_nghiep")
    dong = nap_lo_luong(tao_file(tmp_path, cfg, [dict(DONG_NN, dia_chi_ben_chuyen="Xã Như Quỳnh, tỉnh Hưng Yên")]), cfg).dong
    assert cfg.xa(dong[0]) == "Như Quỳnh"
    port = FakeLuong()
    xa = []
    port.ho_so_chua_tra = lambda x, to, thua: xa.append(x) or []
    chay(cfg, dong, port, store)
    assert xa == ["Như Quỳnh"]


def test_dat_nong_nghiep_cot_dia_chi_khong_ghi_xa_thi_loi_khong_lay_xa_mac_dinh(tmp_path, store):
    cfg = cau_hinh("dat_nong_nghiep")
    dong = nap_lo_luong(tao_file(tmp_path, cfg, [dict(DONG_NN, dia_chi_ben_chuyen="Tỉnh Hưng Yên")]), cfg).dong
    with pytest.raises(ValueError, match="không ghi xã"):
        cfg.xa(dong[0])
    ev = chay(cfg, dong, FakeLuong(), store)
    assert ev[-1][1] == "Lỗi" and "không ghi xã" in ev[-1][2]


def test_chung_cu_xa_theo_cau_hinh():
    cfg = cau_hinh("chung_cu")
    assert cfg.xa(None) == "Mỹ Hào"


# ----- Liền kề lần 2: Chuyển thuế trên hồ sơ đã tạo ở lần 1 (người dùng gửi video 15/12/2026) -----
DONG_LK_THUE = {
    "ma_ho_so": "H00.00-000000-0009", "so_phieu_chuyen": 1230, "ma_vach": 0, "so_gcn": "AA 00000009",
    "ngay_cap_gcn": datetime(2026, 10, 2), "loai_ho_so": "Chuyển nhượng nhà", "loai_de_nghi": "Chuyển nhượng",
    "hinh_thuc": "Sử dụng/sở hữu riêng", "ho_so_phap_ly": "Hợp đồng mua bán nhà ở", "ben_ban_ten": "CÔNG TY THỬ",
    "ben_ban_loai_giay_to": "Giấy chứng nhận kinh doanh", "ben_ban_so_giay_to": "0000000001", "duong": "Khu nhà ở thử",
    "doan_duong": "Đường Thử", "vi_tri": "vitri_1", "gia_dat": 35000000, "he_so": 1.15, "cap_nha": "Nhà ở riêng lẻ - Cấp III",
    "loai_nha": "Nhà từ 4 đến 5 tầng,kết cấu khung", "nguon_goc_nha": "Nhà dự án",
}
URL_LK = "https://x/CapNhatHoSo?id=lk1"


def _lo_thue(tmp_path):
    cfg = cau_hinh("lien_ke")
    lo = nap_lo_luong(tao_file(tmp_path, cfg, [DONG_LK_THUE]), cfg)
    assert [v for v in lo.van_de if v.muc == "loi"] == [] and len(lo.dong) == 1
    return cfg, replace(lo.dong[0], key="thue|lien_ke|99|999")


def chay_thue(cfg, d, port, store, dry=False):
    ev = []
    LuongRunner(cfg, [], port, store, dry_run=dry, on_event=lambda *e: ev.append(e)).chay_ho_so_co_san([(d, URL_LK, "BN-9")])
    return ev


def test_lien_ke_doc_cot_thue(tmp_path):
    cfg, d = _lo_thue(tmp_path)
    assert cfg.so_dong_tieu_de == 4 and cfg.cot["ma_ho_so"]["cot"] == "AA" and cfg.cot["nguon_goc_nha"]["cot"] == "AT"
    assert (d.chu("so_phieu_chuyen"), d.chu("ma_vach"), d.gia_tri["ngay_cap_gcn"]) == ("1230", "0", datetime(2026, 10, 2))


def test_chuyen_thue_mo_ho_so_lan_1_roi_lam_het_buoc(tmp_path, store):
    cfg, d = _lo_thue(tmp_path)
    port = FakeLuong()
    ev = chay_thue(cfg, d, port, store)
    assert port.mo == [URL_LK] and port.so_lan_luu == 0
    assert [b for _, b in port.goi] == list(cfg.buoc) == ["lap_phieu_chuyen", "phieu_chuyen_chung", "nguoi_ban", "thua_dat", "nha",
                                                          "cap_nhat_phieu_chuyen", "xuat_phieu_word"]
    bg = store.get(d.key)
    assert (bg.trang_thai, bg.ma_ho_so) == (TrangThai.THANH_CONG, "BN-9") and ev[-1][1:] == ("Thành công", ev[-1][2], "BN-9")


def test_chuyen_thue_loi_khi_lap_phieu_thi_loi_va_chay_lai_duoc(tmp_path, store):
    """Bước Lập phiếu tự dừng nếu hồ sơ đã có phiếu (ui_adapter), nên lỗi ở bước này chạy lại không lập trùng."""
    cfg, d = _lo_thue(tmp_path)
    port = FakeLuong(loi={(d.excel_row, "lap_phieu_chuyen"): RuntimeError("x")})
    assert chay_thue(cfg, d, port, store)[-1][1] == "Lỗi" and store.get(d.key).trang_thai is TrangThai.LOI
    port.loi.clear()
    assert chay_thue(cfg, d, port, store)[-1][1] == "Thành công"


def test_chuyen_thue_dung_truoc_khi_luu_phieu_thi_chay_lai_tu_dau(tmp_path, store):
    """Lập phiếu chỉ mở hộp, chưa có phiếu trên MPLIS (người dùng báo 29/12/2026: 9 hồ sơ dừng ở thông tin chung)."""
    cfg, d = _lo_thue(tmp_path)
    port = FakeLuong(loi={(d.excel_row, "phieu_chuyen_chung"): RuntimeError("x")})
    assert chay_thue(cfg, d, port, store)[-1][1] == "Cần kiểm tra"
    port.loi = {(d.excel_row, "lap_phieu_chuyen"): RuntimeError("đã có phiếu")}
    assert chay_thue(cfg, d, port, store)[-1][1] == "Lỗi"  # MPLIS báo đã có phiếu: dừng, không làm bước nào sau đó
    port.loi.clear()
    port.goi.clear()
    assert chay_thue(cfg, d, port, store)[-1][1] == "Thành công" and [b for _, b in port.goi] == list(cfg.buoc)


@pytest.mark.parametrize("v, chu", [("01/6/2023", "01/06/2023"), (" 1/6/2023 ", "01/06/2023"), ("29/08/2025", "29/08/2025"),
                                    (datetime(2023, 6, 1), "01/06/2023"), ("2023", "2023")])
def test_ngay_vn_them_so_0(v, chu):
    from tiep_nhan.mplis.pages.luong import ngay_vn
    assert ngay_vn(v) == chu


def test_chuyen_thue_loi_khi_luu_phieu_thi_can_kiem_tra_va_khong_lam_lai(tmp_path, store):
    cfg, d = _lo_thue(tmp_path)
    port = FakeLuong(loi={(d.excel_row, "cap_nhat_phieu_chuyen"): RuntimeError("x")})
    assert chay_thue(cfg, d, port, store)[-1][1] == "Cần kiểm tra"
    port.loi.clear()
    port.goi.clear()
    ev = chay_thue(cfg, d, port, store)
    assert not port.goi and ev[-1][1] == "Cần kiểm tra" and "làm tiếp tay trên MPLIS" in ev[-1][2]


def test_chuyen_thue_da_xong_thi_bo_qua(tmp_path, store):
    cfg, d = _lo_thue(tmp_path)
    port = FakeLuong()
    chay_thue(cfg, d, port, store)
    port.goi.clear()
    assert chay_thue(cfg, d, port, store)[-1][1] == "Bỏ qua" and not port.goi


def test_chuyen_thue_khong_co_chay_thu(tmp_path, store):
    """Bước đầu (Lập phiếu chuyển thuế) đã ghi lên MPLIS: không có chế độ chạy thử."""
    cfg, d = _lo_thue(tmp_path)
    with pytest.raises(ValueError, match="chạy thử"):
        chay_thue(cfg, d, FakeLuong(), store, dry=True)


def test_file_khong_co_sheet_cau_hinh_thi_doc_va_ghi_sheet_dau(tmp_path):
    """Danh sách thật có sheet "Trọn thửa" (đầu) và "1 phần tách", không có "Sheet1": làm sheet đầu (người dùng 22/12/2026)."""
    from openpyxl import load_workbook
    from tiep_nhan.infra.excel_out import KetQuaDong, ghi_ket_qua
    cfg = cau_hinh("dat_nong_nghiep")
    f = tao_file(tmp_path, cfg, [DONG_NN])
    wb = load_workbook(f)
    wb.active.title = "Trọn thửa"
    wb.create_sheet("1 phần tách")
    wb.save(f)
    lo = nap_lo_luong(f, cfg)
    assert not [v for v in lo.van_de if v.muc == "loi"] and len(lo.dong) == 1
    ra = load_workbook(ghi_ket_qua(f, cfg.so_dong_tieu_de, [KetQuaDong(lo.dong[0].excel_row, "H31-1", "Thành công", "")],
                                   sheet=cfg.sheet, dich=tmp_path / "kq.xlsx"))
    assert "H31-1" in [c.value for c in ra["Trọn thửa"][lo.dong[0].excel_row]] and ra["1 phần tách"].max_column == 1


# ----- Đất NN: hồ sơ nhiều thửa (dòng không STT là thửa tiếp theo) -----
from decimal import Decimal  # noqa: E402

from tiep_nhan.domain.luong import ThuaExcel, so_thua_excel  # noqa: E402

GCN_2 = "Giấy chứng nhận quyền sử dụng đất mang số phát hành: AA 00000002 được cấp"
DAU_2 = dict(DONG_NN, stt=1, so_thua=849, so_to=5, dien_tich=193, loai_dat="Đất chuyên trồng lúa", gcn_cu=GCN_2)
TIEP_2 = {"so_thua": 825, "so_to": 5, "dien_tich": 523}


def tao_file_gop(tmp_path, cfg, dong, gop=()):
    f = tao_file(tmp_path, cfg, dong)
    from openpyxl import load_workbook
    wb = load_workbook(f)
    for x in gop:
        wb.active.merge_cells(x)
    wb.save(f)
    return f


def _nap_nn(tmp_path, dong, gop=()):
    cfg = cau_hinh("dat_nong_nghiep")
    return nap_lo_luong(tao_file_gop(tmp_path, cfg, dong, gop), cfg)


def test_so_thua_excel():
    assert so_thua_excel(849) == 849 and so_thua_excel("849") == 849
    assert so_thua_excel("870 (tách từ thửa 777)") == 870
    assert so_thua_excel("849, 825") is None


def test_gom_hai_dong_thanh_mot_ho_so(tmp_path):
    lo = _nap_nn(tmp_path, [DAU_2, TIEP_2], gop=["A3:A4", "B3:B4", "L3:L4", "M3:M4", "N3:N4"])
    assert not [v for v in lo.van_de if v.muc == "loi"]
    assert len(lo.dong) == 1
    d = lo.dong[0]
    assert [(t.so_to, t.so_thua, t.dien_tich) for t in d.thua] == [(5, 849, Decimal(193)), (5, 825, Decimal(523))]
    assert d.cac_dong == (3, 4) and d.key == "dat_nong_nghiep|H00.00-000000-0006|5|849"
    assert d.thua[1].loai_dat == "Đất chuyên trồng lúa"  # dòng tiếp theo không ghi H thì lấy của dòng đầu


def test_gom_khong_dua_vao_o_gop(tmp_path):
    lo = _nap_nn(tmp_path, [DAU_2, TIEP_2])
    assert [t.so_thua for t in lo.dong[0].thua] == [849, 825]


def test_so_thua_co_ghi_chu_tach_thua(tmp_path):
    lo = _nap_nn(tmp_path, [dict(DAU_2, so_thua="870 (tách từ thửa 777)")])
    assert lo.dong[0].thua[0].so_thua == 870 and lo.dong[0].gia_tri["so_thua"] == 870
    assert lo.dong[0].key.endswith("|5|870")


def test_so_thua_nhieu_so_van_chan(tmp_path):
    lo = _nap_nn(tmp_path, [dict(DAU_2, so_thua="849, 825")])
    assert not lo.dong and any(v.ma == "BR-03" for v in lo.van_de)


def test_file_cu_co_stt_moi_dong_khong_gom(tmp_path):
    dong = [dict(DONG_NN, stt=i + 1, so_thua=1075 + i, gcn_cu=f"GCN mang số phát hành: BC 00000{i} được cấp") for i in range(2)]
    lo = _nap_nn(tmp_path, dong)
    assert [d.cac_dong for d in lo.dong] == [(3,), (4,)]
    assert [d.key for d in lo.dong] == ["dat_nong_nghiep|H00.00-000000-0006|57|1075", "dat_nong_nghiep|H00.00-000000-0006|57|1076"]
    assert [len(d.thua) for d in lo.dong] == [1, 1]


def test_dong_dau_bi_chan_thi_dong_tiep_theo_cung_chan(tmp_path):
    lo = _nap_nn(tmp_path, [dict(DAU_2, so_phieu_chuyen=None), TIEP_2])
    assert not lo.dong
    assert {v.excel_row for v in lo.van_de if v.muc == "loi"} == {3, 4}


def test_dong_tiep_theo_thieu_dien_tich_chan_ca_ho_so(tmp_path):
    lo = _nap_nn(tmp_path, [DAU_2, dict(TIEP_2, dien_tich=None)])
    assert not lo.dong and any(v.excel_row == 4 and v.ma == "BR-10" for v in lo.van_de)
    assert any(v.excel_row == 3 and v.muc == "loi" for v in lo.van_de)


def test_dong_khong_stt_nhung_co_ben_chuyen_thi_chan_ca_ho_so_tren(tmp_path):
    """Không rõ là thửa tiếp theo (ô gộp không đều, lặp cột B) hay hồ sơ riêng: chạy dòng trên một mình có thể thành một phần
    giấy ngoài ý người dùng (rà soát cuối nhánh) → chặn cả hai."""
    lo = _nap_nn(tmp_path, [DAU_2, dict(DONG_NN, so_thua=1075)])
    assert not lo.dong
    assert {v.excel_row for v in lo.van_de if v.muc == "loi" and v.ma == "BR-10"} >= {3, 4}


def test_dong_tiep_theo_lap_lai_gcn_thi_chan_ca_ho_so_tren(tmp_path):
    lo = _nap_nn(tmp_path, [DAU_2, dict(TIEP_2, gcn_cu=GCN_2)])
    assert not lo.dong and any(v.excel_row == 3 and "Dòng 4" in v.noi_dung for v in lo.van_de)


def test_thua_dong_tiep_theo_trung_ho_so_khac(tmp_path):
    khac = dict(DONG_NN, stt=2, so_thua=825, so_to=5, gcn_cu="GCN mang số phát hành: AA 00000009 được cấp")
    lo = _nap_nn(tmp_path, [DAU_2, TIEP_2, khac])
    assert any(v.ma == "BR-03" and v.excel_row == 5 for v in lo.van_de)


def test_chung_cu_khong_co_thua(tmp_path):
    _, dong = _lo(tmp_path, 1)
    assert dong[0].thua == () and dong[0].cac_dong == (dong[0].excel_row,)


def tao_file_nhieu_sheet(tmp_path, cfg, sheets: dict[str, list[dict]], them_trong: str | None = None):
    """Mỗi sheet đúng mẫu cfg; them_trong: thêm một sheet trống cuối file."""
    wb = Workbook()
    wb.remove(wb.active)
    for ten, dong in sheets.items():
        ws = wb.create_sheet(ten)
        for t, c in cfg.cot.items():
            ws.cell(cfg.so_dong_tieu_de, column_index_from_string(c["cot"]), c.get("tieu_de", ""))
        for i, v in enumerate(dong):
            for t, x in v.items():
                ws.cell(cfg.so_dong_tieu_de + 1 + i, column_index_from_string(cfg.cot[t]["cot"]), x)
    if them_trong:
        wb.create_sheet(them_trong)
    f = tmp_path / "nhieu_sheet.xlsx"
    wb.save(f)
    return f


MOT_PHAN = dict(DONG_NN, stt=1, so_thua=824, so_to=5, dien_tich=214, gcn_cu="GCN mang số phát hành: AA 00000003 được cấp")


def test_sheet_dung_mau_bo_sheet_trong(tmp_path):
    from tiep_nhan.infra.excel_luong import sheet_dung_mau
    cfg = cau_hinh("dat_nong_nghiep")
    f = tao_file_nhieu_sheet(tmp_path, cfg, {"an phat tron 2 thua": [DAU_2, TIEP_2], "an phát tách thửa": [MOT_PHAN]}, "Sheet3")
    assert sheet_dung_mau(f, cfg.so_dong_tieu_de, cfg.cot) == ["an phat tron 2 thua", "an phát tách thửa"]


def test_nap_lo_luong_doc_sheet_chon(tmp_path):
    cfg = cau_hinh("dat_nong_nghiep")
    f = tao_file_nhieu_sheet(tmp_path, cfg, {"an phat tron 2 thua": [DAU_2, TIEP_2], "an phát tách thửa": [MOT_PHAN]})
    lo = nap_lo_luong(f, cfg, sheet="an phát tách thửa")
    assert lo.cfg.sheet == "an phát tách thửa" and [d.gia_tri["so_thua"] for d in lo.dong] == [824]


def test_nap_lo_luong_khong_co_sheet_cau_hinh_thi_ghi_ten_sheet_dau(tmp_path):
    cfg = cau_hinh("dat_nong_nghiep")
    f = tao_file_nhieu_sheet(tmp_path, cfg, {"an phat tron 2 thua": [DAU_2, TIEP_2], "an phát tách thửa": [MOT_PHAN]})
    lo = nap_lo_luong(f, cfg)
    assert lo.cfg.sheet == "an phat tron 2 thua" and [t.so_thua for t in lo.dong[0].thua] == [849, 825]


# ----- Trọn giấy / một phần giấy theo thửa của GCN trên MPLIS -----
from tiep_nhan.domain.luong import loai_chuyen_quyen  # noqa: E402
from tiep_nhan.mplis.port import KhongDungApi as _KhongDungApi  # noqa: E402

MOT_PHAN_TV = "Chuyển quyền một phần giấy"


def _cfg_nn_bat():
    cfg = cau_hinh("dat_nong_nghiep")
    return replace(cfg, hang_so=cfg.hang_so | {"tac_vu_mot_phan": MOT_PHAN_TV})


def test_loai_chuyen_quyen():
    t = (ThuaExcel(3, 5, 849, Decimal(193), ""), ThuaExcel(4, 5, 825, Decimal(523), ""))
    gcn = {(5, 849): Decimal(193), (5, 825): Decimal(523)}
    assert loai_chuyen_quyen(t, gcn) == "tron_giay"
    assert loai_chuyen_quyen(t[:1], gcn) == "mot_phan_giay"
    with pytest.raises(ValueError, match="825"):
        loai_chuyen_quyen(t, {(5, 849): Decimal(193)})
    with pytest.raises(ValueError):
        loai_chuyen_quyen(t[:1], {})
    with pytest.raises(ValueError, match="diện tích"):
        loai_chuyen_quyen(t[:1], {(5, 849): Decimal(250)})
    assert loai_chuyen_quyen((ThuaExcel(3, 5, 849, None, ""),), {(5, 849): Decimal(193)}) == "tron_giay"  # Excel trống thì không so


def test_runner_dat_loai_vao_ctx(tmp_path, store):
    _, dong = _lo_nn(tmp_path, 1)
    port = FakeLuong(thua_gcn_san={"BC 000000": {(57, 1075): Decimal(696), (57, 9999): Decimal(10)}})
    chay(_cfg_nn_bat(), dong, port, store)
    assert port.ctx_nhan and {c["loai_chuyen_quyen"] for c in port.ctx_nhan} == {"mot_phan_giay"}


def test_runner_gcn_chi_co_thua_cua_ho_so_la_tron_giay(tmp_path, store):
    _, dong = _lo_nn(tmp_path, 1)
    port = FakeLuong()
    chay(_cfg_nn_bat(), dong, port, store)
    assert {c["loai_chuyen_quyen"] for c in port.ctx_nhan} == {"tron_giay"}


def test_loai_chuyen_quyen_khong_xac_dinh_thi_dung_truoc_tiep_nhan(tmp_path, store):
    _, dong = _lo_nn(tmp_path, 1)
    port = FakeLuong(loi_thua_gcn=_KhongDungApi("hết phiên"))
    ev = chay(_cfg_nn_bat(), dong, port, store)
    assert port.goi == [] and ev[-1][1] == "Lỗi" and "trọn giấy / một phần giấy" in ev[-1][2]
    assert store.get(dong[0].key).trang_thai is TrangThai.LOI


def test_thua_excel_khong_co_trong_gcn_thi_dung(tmp_path, store):
    _, dong = _lo_nn(tmp_path, 1)
    port = FakeLuong(thua_gcn_san={"BC 000000": {(57, 9999): Decimal(10)}})
    ev = chay(_cfg_nn_bat(), dong, port, store)
    assert port.goi == [] and ev[-1][1] == "Lỗi" and "1075" in ev[-1][2]


def test_chay_thu_ghi_loai_chuyen_quyen(tmp_path, store):
    _, dong = _lo_nn(tmp_path, 1)
    port = FakeLuong(thua_gcn_san={"BC 000000": {(57, 1075): Decimal(696), (57, 9999): Decimal(10)}})
    ev = chay(_cfg_nn_bat(), dong, port, store, dry=True)
    assert ev[-1][1] == "Chạy thử" and "Một phần giấy" in ev[-1][2]


def test_chay_tiep_ho_so_da_luu_van_co_loai(tmp_path, store):
    _, dong = _lo_nn(tmp_path, 1)
    cfg = _cfg_nn_bat()
    port = FakeLuong(loi={(dong[0].excel_row, "chuyen_phan_cong"): RuntimeError("hết phiên")})
    chay(cfg, dong, port, store)
    port2 = FakeLuong()
    chay(cfg, dong, port2, store)
    assert port2.mo and port2.ctx_nhan and all(c["loai_chuyen_quyen"] == "tron_giay" for c in port2.ctx_nhan)


def test_cau_hinh_chua_bat_thi_khong_tra_thua_gcn(tmp_path, store):
    cfg, dong = _lo_nn(tmp_path, 1)
    cfg = replace(cfg, hang_so={k: v for k, v in cfg.hang_so.items() if k != "tac_vu_mot_phan"})  # cấu hình thật đã bật (Task 4)
    port = FakeLuong(loi_thua_gcn=_KhongDungApi("không được gọi"))
    chay(cfg, dong, port, store)
    assert "loai_chuyen_quyen" not in port.ctx_nhan[0] and store.get(dong[0].key).trang_thai is TrangThai.THANH_CONG
