"""Dựng và đọc dữ liệu các lệnh ghi MPLIS (Đợt 1: Lưu, chọn GCN, chuyển Thụ lý). Không mở trình duyệt."""
import pytest

from tiep_nhan.domain.gom_ho_so import gom
from tiep_nhan.domain.rules import kiem_tra_file
from tiep_nhan.infra.excel_in import read_phieu
from tiep_nhan.mplis.pages.tra_cuu import tham_so_tim_ca_nhan, tham_so_tim_gcn
from tiep_nhan.mplis.port import BuocHoSo
from tiep_nhan.mplis.api_ghi import (buoc_cua_ho_so, so_gcn_da_gan, chon_ban_ghi_ca_nhan, chon_gcn_hien_hanh, loc_gcn_trung, kiem_phap_ly, kiem_so_khac_gcn_cu, chon_tai_khoan, doc_ket_qua_luu, doc_ngay_hen_tra, kiem_ngan_chan,
                                     than_chuyen, than_luu, than_ngan_chan_thua, ten_quy_trinh)

GUID = "d3022e23-3933-4d30-8182-bea1097ed8c9"


@pytest.fixture
def hs(mau):
    rows, _ = kiem_tra_file(read_phieu(mau))
    return gom(rows)[0]


def _thua(hs, **them):
    t = hs.dau.thua
    return {"thuaDatId": 729983, "soThuTuThua": t.so_thua, "soHieuToBanDo": t.so_to, "dienTich": t.dien_tich, "diaChi": "địa chỉ thửa", **them}


def test_than_luu_dung_cau_truc_ban_ghi(hs):
    b = than_luu(hs, xa_id=12031, thua=_thua(hs), nguoi_nop={"hoTen": "A", "giayChungMinh": "", "diachi": "", "caNhanId": ""},
                 quy_trinh=("QD_1_012787_2", "Tên quy trình"), ngay_tiep_nhan="2026-11-10T01:00:00.000Z",
                 ngay_hen_tra="2026-11-25T01:00:00.000Z")
    h = b["hoSo"]
    assert b["capNhatSoBienNhanMoi"] is False and b["thoiGianTiepNhanTheoHeThong"] is True
    assert (h["xaId"], h["tinhId"], h["huyenId"], h["phuongThucNhanHoSo"], h["phuongThucTraKetQua"]) == ("12031", "33", "0", "1", "0")
    assert h["thuaDat"] == [{"soThua": hs.dau.thua.so_thua, "soTo": hs.dau.thua.so_to, "dienTich": hs.dau.thua.dien_tich,
                             "diaChi": "địa chỉ thửa", "thuaDatId": 729983, "xaId": 12031}]
    assert h["listQuyTrinh"] == [{"TenQuyTrinh": "Tên quy trình", "MaQuyTrinh": "QD_1_012787_2", "TrangThai": 0, "IsStartFirst": True}]
    assert h["diaChiTaiSan"] == hs.dau.dia_chi_tai_san
    assert h["nguoiNopDon"]["hoTen"] == "A" and h["nguoiNopDon"]["vaiTroNguoiNopDon"] == "0"
    assert h["ngayhenTra"] == "2026-11-25T01:00:00.000Z"


def test_than_luu_thieu_ma_thua_thi_dung(hs):
    with pytest.raises(ValueError, match="mã thửa"):
        than_luu(hs, xa_id=1, thua=_thua(hs, thuaDatId=None), nguoi_nop={}, quy_trinh=("a", "b"), ngay_tiep_nhan="", ngay_hen_tra="")


def test_than_ngan_chan_thua(hs):
    b = than_ngan_chan_thua(_thua(hs), 12031)
    assert b == {"kiemTraNganChanThuaInputs": [{"thuaDatId": 729983, "soTo": hs.dau.thua.so_to, "soThua": hs.dau.thua.so_thua,
                                                "dienTich": hs.dau.thua.dien_tich, "xaId": 12031, "diaChi": "địa chỉ thửa"}]}


@pytest.mark.parametrize("kq", [
    {"success": True, "value": {"coNganChan": True}},
    {"success": True, "value": {"coNganChan": False}, "coTheChap": True, "theChapMessage": "đang thế chấp"},
    {"success": True, "value": {"coNganChan": False}, "listThuaDangThuLy": [{"x": 1}]},
    {"success": True, "value": {"coNganChan": False}, "coGhiNoNghiaVuTaiChinh": True},
    {"success": False, "message": "lỗi"},
    # phản hồi khác khuôn: không coi là không ngăn chặn
    {"value": {"coNganChan": False}},
    {"success": "true", "value": {"coNganChan": False}},
    {"success": True},
    {"success": True, "value": None},
    {"success": True, "value": [{"coNganChan": True}]},
])
def test_ngan_chan_thi_dung(kq):
    with pytest.raises(RuntimeError):
        kiem_ngan_chan(kq, "chọn thửa")


def test_khong_ngan_chan_thi_qua():
    kiem_ngan_chan({"success": True, "value": {"coNganChan": False}, "coTheChap": False, "listThuaDangThuLy": []}, "chọn thửa")


def test_doc_ket_qua_luu():
    kq = {"success": True, "value": {"soBienNhan": "12031", "Id": GUID, "processId": "711d5baa-1718-46f8-a05f-92dfdc8cdc25"},
          "listGiayChungNhan": [{"giayChungNhanId": 2566210, "Id": "216c8607-f52f-4ec1-a12b-295bf20f711a"}]}
    r = doc_ket_qua_luu(kq)
    assert (r.so_bien_nhan, r.id, r.process_id) == ("12031", GUID, "711d5baa-1718-46f8-a05f-92dfdc8cdc25")
    assert r.gcn == kq["listGiayChungNhan"]


@pytest.mark.parametrize("kq", [
    {"success": False, "message": "trùng"},
    {"success": True, "value": {"soBienNhan": "1", "Id": "0", "processId": GUID}},
    {"success": True, "value": {"soBienNhan": "", "Id": GUID, "processId": GUID}},
])
def test_ket_qua_luu_thieu_thi_bao(kq):
    with pytest.raises(RuntimeError):
        doc_ket_qua_luu(kq)


def test_ngay_hen_tra_chi_nhan_iso():
    assert doc_ngay_hen_tra({"success": True, "value": "2026-11-23T01:00:00.000Z"}) == "2026-11-23T01:00:00.000Z"
    assert doc_ngay_hen_tra({"success": True, "value": "/Date(1795395600123)/"}) == "2026-11-23T01:00:00.123Z"
    with pytest.raises(RuntimeError):
        doc_ngay_hen_tra({"success": True, "value": "23/11/2026"})


def test_ten_quy_trinh():
    ds = [{"SchemaCode": "QD_1_012787_1", "SchemaName": "một"}, {"SchemaCode": "QD_1_012787_2", "SchemaName": "hai"}]
    assert ten_quy_trinh({"success": True, "value": ds}, "QD_1_012787_2") == "hai"
    with pytest.raises(RuntimeError):
        ten_quy_trinh({"success": True, "value": ds}, "QD_9")


def test_chon_ban_ghi_ca_nhan(hs):
    n = hs.dau.nguoi_nop
    dung = {"caNhanId": 5, "hoTen": n.ho_ten.lower(), "namSinh": n.nam_sinh}
    assert chon_ban_ghi_ca_nhan([], n) is None
    assert chon_ban_ghi_ca_nhan([dung, {"caNhanId": 6, "hoTen": "KHÁC", "namSinh": n.nam_sinh}], n) == dung
    assert chon_ban_ghi_ca_nhan([dung, dict(dung, caNhanId=7)], n) == dung  # một người bị nhập trùng: lấy bản đầu
    # một người, MPLIS lưu thêm bản ghi khi đổi địa chỉ: lấy bản trùng địa chỉ Excel, không có thì bản đầu
    hai_noi = [dict(dung, diaChi="Nơi cũ"), dict(dung, caNhanId=7, diaChi=n.dia_chi)]
    assert chon_ban_ghi_ca_nhan(hai_noi, n)["caNhanId"] == 7
    assert chon_ban_ghi_ca_nhan(hai_noi, n.model_copy(update={"dia_chi": "Chỗ khác"}))["caNhanId"] == 5
    with pytest.raises(RuntimeError):
        chon_ban_ghi_ca_nhan([dict(dung, gioiTinh=True), dict(dung, caNhanId=7, gioiTinh=False)], n)
    # MPLIS trống năm sinh (đợt 26 dòng 10): chọn theo họ tên; MPLIS ghi năm khác Excel thì vẫn dừng
    vo = {"caNhanId": 8, "hoTen": "Trịnh Thị Yến", "namSinh": None}
    assert chon_ban_ghi_ca_nhan([vo, dict(dung, caNhanId=9, namSinh=None)], n)["caNhanId"] == 9
    assert chon_ban_ghi_ca_nhan([dict(dung, caNhanId=9, namSinh=None), dung], n) == dung
    with pytest.raises(RuntimeError):
        chon_ban_ghi_ca_nhan([dict(dung, namSinh=n.nam_sinh - 1)], n)


def test_chon_tai_khoan():
    ds = {"ltmung.nnmt": "Lê Thị Mừng", "abc": "Nguyễn Văn A"}
    assert chon_tai_khoan(ds, "ltmung.nnmt") == "ltmung.nnmt"
    assert chon_tai_khoan(ds, "Mừng") == "ltmung.nnmt"
    with pytest.raises(RuntimeError):
        chon_tai_khoan(ds, "Không Ai")


def test_chon_tai_khoan_trung_ten_thi_theo_nguoi_chon_tren_man_hinh():
    ds = {"a.tnmt": "Trần Văn Thử", "b.tnmt": "Lê Thử", "c.tnmt": "Nguyễn Mẫu"}
    assert chon_tai_khoan(ds, "Thử", "b.tnmt") == "b.tnmt"
    assert chon_tai_khoan(ds, "Mẫu", "b.tnmt") == "c.tnmt"  # Excel chỉ rõ một người: theo Excel
    for nguoi_chon in ("", "c.tnmt"):  # chưa chọn, hoặc chọn người không mang tên đó: không đoán
        with pytest.raises(RuntimeError, match="khớp 2"):
            chon_tai_khoan(ds, "Thử", nguoi_chon)


def test_chon_tai_khoan_doi_ten_tron_tu():
    ds = {"ltoanh": "Lê Thị Oanh", "ndanh.tnmt": "Nguyễn Đức Anh"}
    assert chon_tai_khoan(ds, "Anh") == "ndanh.tnmt"  # "Oanh" không khớp "Anh"
    assert chon_tai_khoan(ds, "Lê Thị Oanh") == "ltoanh"
    assert chon_tai_khoan(ds, " ndanh.tnmt ") == "ndanh.tnmt"
    with pytest.raises(RuntimeError):
        chon_tai_khoan(ds, "nh")



def test_than_chuyen():
    assert than_chuyen("2", GUID, "pid", "abc") == {"schemaCode": "QD_1_012787_2", "processId": "pid", "commandName": "Chuyển phân công",
                                                    "hoSoTiepNhanId": GUID, "userName": "abc", "moveToState": None, "ghiChuChuyenViec": ""}


def test_tham_so_tim_ca_nhan():
    ts = dict(tham_so_tim_ca_nhan("001", 0, 50))
    assert ts["model[soGiayTo]"] == "001" and ts["columns[1][data]"] == "caNhanId" and ts["length"] == "50"


def test_tham_so_tim_gcn():
    ts = dict(tham_so_tim_gcn(12031, "1265", "2"))
    assert (ts["model[xaId]"], ts["model[soThuTuThua]"], ts["model[soHieuToBanDo]"]) == ("12031", "1265", "2")
    assert ts["columns[1][data]"] == "soPhatHanh" and ts["model[soPhatHanh]"] == ""


def test_chon_gcn_hien_hanh():
    cu = {"giayChungNhanId": 1, "Id": GUID, "isLastest": False}
    moi = {"giayChungNhanId": 2, "Id": GUID, "isLastest": True}
    assert chon_gcn_hien_hanh([cu, moi]) == moi
    with pytest.raises(RuntimeError, match="0 GCN"):
        chon_gcn_hien_hanh([cu])
    with pytest.raises(RuntimeError, match="2 GCN"):
        chon_gcn_hien_hanh([moi, dict(moi, giayChungNhanId=3)])


def _chi_tiet(*thua, ok=True):
    return {"success": ok, "Value": {"ListDangKyQuyen": [{"typeItem": 1, "ThuaDat": None}] + [
        {"typeItem": 6, "ThuaDat": {"thuaDatId": i, "isLastest": moi}} for i, moi in thua]}}


def test_gcn_trung_so_thi_lay_ban_gan_voi_thua_hien_tai():
    """Mỹ Hào 7/1736 (29/12/2026): 'DC 188650' nhập hai bản hiện hành, bản cũ không còn gắn với thửa đang dùng."""
    cu = {"giayChungNhanId": 1, "soPhatHanh": "DC 000001", "isLastest": True}
    moi = {"giayChungNhanId": 2, "soPhatHanh": "DC000001", "isLastest": True}
    assert loc_gcn_trung([cu, moi], {1: _chi_tiet((5, True)), 2: _chi_tiet((9, True))}, 9) == [moi]
    assert loc_gcn_trung([cu, moi], {1: _chi_tiet(), 2: _chi_tiet((9, True))}, 9) == [moi]
    assert loc_gcn_trung([cu, moi], {1: _chi_tiet((9, False)), 2: _chi_tiet((9, True))}, 9) == [moi]
    for ct in ({1: _chi_tiet((9, True)), 2: _chi_tiet((9, True))}, {1: _chi_tiet(), 2: _chi_tiet()}):  # không phân biệt được
        with pytest.raises(RuntimeError, match="cần người chọn"):
            loc_gcn_trung([cu, moi], ct, 9)
    with pytest.raises(RuntimeError, match="không trả chi tiết GCN 1"):
        loc_gcn_trung([cu, moi], {1: _chi_tiet(ok=False), 2: _chi_tiet((9, True))}, 9)


def test_kiem_phap_ly():
    kiem_phap_ly({"daCongNhanPhapLy": True})
    with pytest.raises(RuntimeError, match="pháp lý"):
        kiem_phap_ly({"daCongNhanPhapLy": False})


def test_so_phat_hanh_trung_gcn_cu_thi_dung():
    kiem_so_khac_gcn_cu({"soPhatHanh": "AA 00000001"}, "AA 12345678")
    with pytest.raises(RuntimeError, match="GCN cũ"):
        kiem_so_khac_gcn_cu({"soPhatHanh": "AA 00000001"}, "aa00000001")


@pytest.mark.parametrize(("state", "tac_vu", "tra", "buoc"), [
    ("TiepNhan", None, False, BuocHoSo.CHUA_GAN_GCN), ("TiepNhan", "XuLyHoSo", False, BuocHoSo.DA_GAN_GCN),
    ("ThuLyHoSo", "XuLyHoSo", False, BuocHoSo.THU_LY), ("ThuLyHoSo", "XuLyHoSo|ChuyenQuyenTronGiay", False, BuocHoSo.DA_CHUYEN_QUYEN),
    ("ThuLyHoSo", "KetISO|TraHoSo", True, BuocHoSo.DA_TRA), ("TraKetQua", "CapNhatThanhPhanHoSo|KetISO|TraHoSo", True, BuocHoSo.DA_TRA),
    ("TraKetQua", "CapNhatThanhPhanHoSo|ChuyenQuyenTronGiay|KetISO|TraHoSo", True, BuocHoSo.DA_TRA),  # đợt 26: làm xong rồi trả lại
    ("BuocLa", "XuLyHoSo", False, BuocHoSo.KHAC)])
def test_buoc_cua_ho_so(state, tac_vu, tra, buoc):
    assert buoc_cua_ho_so({"StateName": state, "TacVuDaXuLy": tac_vu, "daTra": tra}) is buoc


def test_so_gcn_da_gan():
    def kq(ds):
        return {"success": True, "value": {"thanhPhanHoSo": {"ThanhPhanHoSoTruocBienDong": {"ListGiayChungNhan": ds}}}}
    assert so_gcn_da_gan(kq([{}])) == 1 and so_gcn_da_gan(kq([])) == 0 and so_gcn_da_gan({"success": True, "value": {}}) == 0
    with pytest.raises(RuntimeError, match="Không có quyền"):
        so_gcn_da_gan({"success": False, "Error": "Không có quyền truy cập hồ sơ"})
