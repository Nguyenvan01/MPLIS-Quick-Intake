"""Tìm trùng và đọc lại trên dữ liệu MPLIS trả về. Dữ liệu giả, cùng dạng phản hồi AdvancedSearchHoSoTiepNhan."""
import pytest

from tiep_nhan.domain.models import HoSo, Nguoi
from tiep_nhan.domain.rules import kiem_tra_dong
from tiep_nhan.infra.excel_in import RawRow
from tiep_nhan.mplis.pages.tiep_nhan import chon_ca_nhan, khop_can_bo, khop_ten_xa
from tiep_nhan.mplis.pages.tra_cuu import chon_trung, chua_tra, doc_ds_phieu, gia_tri_doc
from tiep_nhan.mplis.port import so_sanh

NAM, NU = "001063000001", "001163000002"


def _hs():
    dong, _ = kiem_tra_dong(RawRow(excel_row=6, values={
        "stt": 1, "ma_dau_vao": "H31-1", "so_to": 3, "so_thua": 3549, "dien_tich": 56,
        "ong_ho_ten": "Người Chồng", "ong_cccd": NAM, "ba_ho_ten": "Người Vợ", "ba_cccd": NU}))
    return HoSo(key="k", dong=(dong,))


def _ban_ghi(so_bn, giay, thua=(("3549", "3", 56),)):
    return {"soBienNhan": so_bn, "nguoiNopDon": {"giayChungMinh": giay, "hoTen": "X"},
            "thuaDat": [{"soThua": a, "soTo": b, "dienTich": c} for a, b, c in thua]}


def test_ho_so_da_tra_chi_bo_qua_khi_nguoi_dung_cho_tao_moi():
    da_tra = dict(_ban_ghi("A", NAM), daTra=True)
    assert chon_trung([da_tra], _hs()) == "A"  # mặc định vẫn là trùng: hồ sơ làm xong đã trả kết quả cũng daTra
    assert chon_trung([da_tra], _hs(), bo_qua_da_tra=True) is None
    assert chon_trung([da_tra, _ban_ghi("B", NU)], _hs(), bo_qua_da_tra=True) == "B"  # hồ sơ mới tạo lại vẫn là trùng


def test_trung_khi_cung_thua_cung_nguoi_nop():
    assert chon_trung([_ban_ghi("A", "999999999999"), _ban_ghi("B", NAM)], _hs()) == "B"


def test_nguoi_nop_la_vo_van_tinh_trung():
    assert chon_trung([_ban_ghi("B", NU)], _hs()) == "B"


def test_cung_thua_nguoi_khac_khong_trung():
    assert chon_trung([_ban_ghi("A", "999999999999")], _hs()) is None


def test_cung_nguoi_thua_khac_khong_trung():
    assert chon_trung([_ban_ghi("A", NAM, thua=(("3576", "3", 64),))], _hs()) is None


def test_ho_so_nhieu_thua_co_thua_can_tim():
    assert chon_trung([_ban_ghi("A", NAM, thua=(("3576", "3", 64), ("3549", "3", 56)))], _hs()) == "A"


def test_doc_lai_khop_excel():
    assert so_sanh(_hs(), gia_tri_doc(_ban_ghi("B", NAM))) == {}


def test_doc_lai_lech_dien_tich():
    assert "dien_tich" in so_sanh(_hs(), gia_tri_doc(_ban_ghi("B", NAM, thua=(("3549", "3", 60),))))


def _nguoi(nam=1962):
    return Nguoi(vai_tro="Ông", ho_ten="Nguyễn Văn A", nam_sinh=nam, cccd=NAM)


def _dong(ten, nam, dia_chi="Địa chỉ", ma="123"):
    return ["", ma, ten, "Nam", nam, dia_chi]


def test_chon_ban_ghi_khop_ten_va_nam_sinh():
    assert chon_ca_nhan([_dong("NGUYỄN VĂN B", "1962"), _dong("Nguyễn  Văn A", "1962")], _nguoi()) == 1


def test_nam_sinh_dang_ngay_day_du():
    assert chon_ca_nhan([_dong("Nguyễn Văn A", "05/03/1962"), _dong("Nguyễn Văn A", "1970")], _nguoi()) == 0


def test_mot_nguoi_nhieu_ban_ghi_khac_dia_chi_thi_chon_ban_trung_dia_chi_excel():
    # cùng số giấy tờ, họ tên, năm sinh, giới tính: một người, MPLIS lưu thêm bản ghi khi đổi địa chỉ (đợt 26, 24/12/2026)
    ds = [_dong("NGUYỄN VĂN A", "1962", "Tây Hồ, Hà Nội"), _dong("Nguyễn Văn A", "1962", "xã  Long Hưng, Văn Giang", "124")]
    assert chon_ca_nhan(ds, _nguoi()) == 0
    assert chon_ca_nhan(ds, _nguoi().model_copy(update={"dia_chi": "Xã Long Hưng, Văn Giang"})) == 1


def test_cung_ten_nam_sinh_nhung_khac_gioi_tinh_thi_khong_chon():
    nu = ["", "124", "Nguyễn Văn A", "Nữ", "1962", "Địa chỉ"]
    assert chon_ca_nhan([_dong("Nguyễn Văn A", "1962"), nu], _nguoi()) is None


def test_mplis_hoac_excel_trong_nam_sinh_thi_chon_theo_ten():
    # đợt 26 dòng 10: CCCD gắn hai bản ghi (chồng, vợ nhập nhầm cùng số), cả hai trống năm sinh; Excel ghi 1962
    # bảng "Tìm cá nhân" của MPLIS ghi năm sinh trống là "-/-" (xem trên MPLIS 25/12/2026)
    ds = [_dong("Trịnh Thị Yến", "-/-", ma="1"), _dong("Nguyễn Văn A", "-/-", ma="2")]
    assert chon_ca_nhan(ds, _nguoi()) == 1
    assert chon_ca_nhan([_dong("Nguyễn Văn A", "1962")], _nguoi().model_copy(update={"nam_sinh": None})) == 0
    # có bản trùng cả năm sinh thì lấy bản đó; năm sinh hai bên đều có mà khác nhau thì không chọn
    assert chon_ca_nhan([_dong("Nguyễn Văn A", "-/-", ma="1"), _dong("Nguyễn Văn A", "1962", ma="2")], _nguoi()) == 1
    assert chon_ca_nhan([_dong("Nguyễn Văn A", "", ma="1")], _nguoi()) == 0
    assert chon_ca_nhan([_dong("Nguyễn Văn A", "1961")], _nguoi()) is None


def test_mot_nguoi_bi_nhap_trung_thi_chon_ban_dau():
    # danh bạ MPLIS có 3 bản ghi giống hệt nhau, chỉ khác mã (file khách 10/11/2026)
    assert chon_ca_nhan([_dong("Nguyễn Văn A", "1962", ma=m) for m in ("1", "2", "3")], _nguoi()) == 0


def test_khong_ban_ghi_nao_khop_thi_khong_chon():
    assert chon_ca_nhan([_dong("Nguyễn Văn B", "1962")], _nguoi()) is None


def test_khop_can_bo_theo_tai_khoan_hoac_ten():
    o = ["", "ltmung.nnmt", "Lê Thị Mừng", "Hưng Yên"]
    assert khop_can_bo(o, "ltmung.nnmt")
    assert khop_can_bo(o, "Thị Mừng")
    assert not khop_can_bo(o, "Đức Anh")
    assert not khop_can_bo(["Không có dữ liệu"], "Đức Anh")


def test_khop_can_bo_doi_ten_tron_tu():
    assert not khop_can_bo(["", "ltoanh", "Lê Thị Oanh"], "Anh")
    assert khop_can_bo(["", "ndanh.tnmt", "Nguyễn  Đức anh"], "Đức Anh")
    assert khop_can_bo(["", "x", "Đức Anh"], "Đức Anh")


def _hs_dia_chi(dia_chi, ma="AD7-46/VHOCP3/HD"):
    dong, _ = kiem_tra_dong(RawRow(excel_row=6, values={
        "stt": 1, "ma_dau_vao": ma, "so_to": 3, "so_thua": 1, "dia_chi_thua": dia_chi, "ong_ho_ten": "Người Chồng", "ong_cccd": NAM}))
    return dong


def test_so_nha_tu_dau_dia_chi():
    assert _hs_dia_chi("TĐ18-107, Khu đô thị Đại An, xã Nghĩa Trụ").so_nha == "TĐ18-107"


def test_so_nha_tu_ma_can_khi_dia_chi_khong_co_so():
    assert _hs_dia_chi("Khu đô thị Đại An, xã Nghĩa Trụ").so_nha == "AD7-46"


def test_nhan_biet_da_dang_nhap():
    from tiep_nhan.mplis.ui_adapter import da_dang_nhap
    base = "https://hye.mplis.gov.vn"
    assert da_dang_nhap("https://hye.mplis.gov.vn/dc/TiepNhanHoSo", base)
    assert not da_dang_nhap("https://authen.mplis.gov.vn/account/login?x=/dc/", base)
    assert not da_dang_nhap("about:blank", base)


def test_het_phien_thi_dung_ro_ly_do():
    from tiep_nhan.mplis.ui_adapter import kiem_phien
    assert kiem_phien({"success": True, "data": []}) == {"success": True, "data": []}
    with pytest.raises(RuntimeError, match="Phiên làm việc MPLIS đã hết"):
        kiem_phien({"success": False, "het_phien": True})


@pytest.mark.parametrize("kq", [
    {"recordsFiltered": 10, "data": [{"i": i} for i in range(10)]},   # đầy trang
    {"recordsFiltered": 12, "data": [{"i": i} for i in range(3)]},    # còn trang sau
])
def test_tra_cuu_giao_dien_nhieu_trang_thi_dung(kq):
    from tiep_nhan.mplis.pages.tra_cuu import mot_trang_giao_dien
    with pytest.raises(RuntimeError, match="nhiều hơn một trang"):
        mot_trang_giao_dien(kq)


def test_tra_cuu_giao_dien_mot_trang():
    from tiep_nhan.mplis.pages.tra_cuu import mot_trang_giao_dien
    assert mot_trang_giao_dien({"recordsFiltered": 2, "data": [{"i": 1}, {"i": 2}]}) == [{"i": 1}, {"i": 2}]
    assert mot_trang_giao_dien({"data": None}) == []



def test_dien_tich_mplis_dung_dau_cham_van_khop():
    from tiep_nhan.mplis.pages.tiep_nhan import khop_dien_tich
    assert khop_dien_tich("123.53", 123.53)
    assert khop_dien_tich("70", 70.0)
    assert khop_dien_tich("123,50", 123.5)
    assert not khop_dien_tich("107.5", 112.0)


def _hs_khong_cccd():
    dong, _ = kiem_tra_dong(RawRow(excel_row=6, values={
        "stt": 1, "ma_dau_vao": "H31-1", "so_to": 3, "so_thua": 3549, "dien_tich": 56, "ong_ho_ten": "Người Chồng"}))
    return HoSo(key="k", dong=(dong,))


def test_khong_co_cccd_ma_thua_da_co_ho_so_thi_bao_loi_khong_coi_la_moi():
    with pytest.raises(ValueError, match="CCCD"):
        chon_trung([_ban_ghi("A", None)], _hs_khong_cccd())


def test_khong_co_cccd_va_thua_chua_co_ho_so_thi_tao_moi_duoc():
    assert chon_trung([_ban_ghi("A", None, thua=(("3576", "3", 64),))], _hs_khong_cccd()) is None


def test_tham_so_tra_ho_so_dung_cac_truong_mplis_gui():
    from tiep_nhan.mplis.pages.tra_cuu import tham_so_tra_ho_so
    ts = dict(tham_so_tra_ho_so(12031, so_thua="3549", so_to="3", start=200, length=100))
    assert ts["model[xaId]"] == "12031" and ts["model[tinhId]"] == "33"
    assert ts["model[soThua]"] == "3549" and ts["model[soTo]"] == "3" and ts["model[soBienNhan]"] == ""
    assert ts["start"] == "200" and ts["length"] == "100" and ts["model[daXuLy]"] == "-1" and ts["model[trangThaiKetISO][]"] == "0"


def test_doc_het_moi_trang_ket_qua():
    from tiep_nhan.mplis.pages.tra_cuu import doc_het_trang
    goi = []

    def mot_trang(start, length):
        goi.append(start)
        return {"recordsFiltered": 250, "data": [{"i": i} for i in range(start, min(start + length, 250))]}

    kq = doc_het_trang(mot_trang, length=100)
    assert len(kq) == 250 and goi == [0, 100, 200]


def test_doc_het_trang_khi_khong_co_ket_qua():
    from tiep_nhan.mplis.pages.tra_cuu import doc_het_trang
    assert doc_het_trang(lambda s, n: {"recordsFiltered": 0, "data": []}) == []


@pytest.mark.parametrize("ban_ghi, mong", [
    ([{"soThuTuThua": 3549, "soHieuToBanDo": 3, "dienTich": 56.0}], None),
    ([{"soThuTuThua": "3549", "soHieuToBanDo": "3", "dienTich": "56"}], None),
    ([{"soThuTuThua": 3549, "soHieuToBanDo": 3, "dienTich": 107.5}], "Diện tích trên MPLIS (107,5) khác Excel (56)"),
    ([{"soThuTuThua": 3576, "soHieuToBanDo": 3, "dienTich": 56.0}], "Không thấy thửa 3/3549 trên MPLIS"),
    ([], "Không thấy thửa 3/3549 trên MPLIS"),
])
def test_doi_chieu_thua(ban_ghi, mong):
    from tiep_nhan.mplis.pages.tra_cuu import doi_chieu_thua
    assert doi_chieu_thua(ban_ghi, _hs()) == mong


def test_chu_khop_quy_trinh_theo_lua_chon():
    import tomllib
    from tiep_nhan.mplis.pages.tiep_nhan import chu_khop_quy_trinh
    from tiep_nhan.infra.config import resource_dir
    cfg = tomllib.loads((resource_dir() / "locators.toml").read_text(encoding="utf-8"))["tiep_nhan"]
    assert chu_khop_quy_trinh(cfg, "1") == "dưới 30 hồ sơ"
    assert chu_khop_quy_trinh(cfg, "2") == "(từ 30 hồ"
    with pytest.raises(ValueError):
        chu_khop_quy_trinh(cfg, "3")


def test_danh_sach_nguoi_xu_ly_theo_quy_trinh_dang_chon():
    from tiep_nhan.mplis.ui_adapter import than_nguoi_xu_ly
    assert than_nguoi_xu_ly("1")["schemaCode"] == "QD_1_012787_1"
    assert than_nguoi_xu_ly("2")["schemaCode"] == "QD_1_012787_2" and than_nguoi_xu_ly("2")["forceReload"] is True


def _adapter(chay_giao_dien: bool):
    from tiep_nhan.domain.danh_muc import DanhMuc
    from tiep_nhan.infra.config import Settings
    from tiep_nhan.mplis.locators import Locators
    from tiep_nhan.mplis.ui_adapter import PlaywrightMplis
    from tiep_nhan.infra.config import resource_dir
    m = PlaywrightMplis(Settings(chay_giao_dien=chay_giao_dien), Locators.doc(resource_dir() / "locators.toml"), DanhMuc({}))
    goi = []

    class TraCuuGia:
        def tim(self, hs, bo_qua_da_tra=False):
            goi.append("ui_tim")
            return "HS-UI"

        def doc(self, hs, ma):
            goi.append("ui_doc")
            return {"so_to": "3"}

    def api(*a, **k):
        goi.append("api")
        return []

    m.tra_cuu = TraCuuGia()
    m._tra_ho_so = api
    m._goi_form = api
    return m, goi


def test_bat_chay_tren_giao_dien_thi_tra_cuu_qua_giao_dien_khong_goi_api():
    from tiep_nhan.mplis.port import KhongDungApi
    m, goi = _adapter(True)
    assert m.tim_trung(_hs()) == "HS-UI" and m.doc(_hs(), "HS-UI") == {"so_to": "3"}
    for ham in (lambda: m.kiem_thua(_hs()), lambda: m.so_da_cap(["AA 12345678"]), m.ds_nguoi_xu_ly):
        with pytest.raises(KhongDungApi):
            ham()
    assert goi == ["ui_tim", "ui_doc"]


def test_tat_chay_tren_giao_dien_thi_tra_cuu_bang_api():
    m, goi = _adapter(False)
    m.dm = type("DM", (), {"anh_xa": lambda self, b, v: "12031"})()
    m.tim_trung(_hs())
    assert goi and goi[0] == "api" and "ui_tim" not in goi


MY_HAO = ["Phường Đường Hào (xã Xuân Dục - thị xã Mỹ Hào cũ)", "Phường Mỹ Hào (phường Bần Yên Nhân - thị xã Mỹ Hào cũ)",
          "phường Bạch Sam (thị xã Mỹ Hào cũ)", "xã Cẩm Xá (thị xã Mỹ Hào cũ)", "xã Ngọc Lâm (thị xã Mỹ Hào cũ)",
          "xã Nghĩa Trụ (huyện Văn Giang cũ)", "TT Như Quỳnh (huyện Văn Lâm cũ)", "Xã Ngọc Lâm (xã Quỳnh Ngọc - huyện Quỳnh Phụ cũ)"]


@pytest.mark.parametrize("xa, dung", [("Mỹ Hào", ["Phường Mỹ Hào (phường Bần Yên Nhân - thị xã Mỹ Hào cũ)"]),
                                      ("Nghĩa Trụ", ["xã Nghĩa Trụ (huyện Văn Giang cũ)"]),
                                      ("Như Quỳnh", ["TT Như Quỳnh (huyện Văn Lâm cũ)"]),
                                      ("Ngọc Lâm", ["xã Ngọc Lâm (thị xã Mỹ Hào cũ)", "Xã Ngọc Lâm (xã Quỳnh Ngọc - huyện Quỳnh Phụ cũ)"])])
def test_khop_ten_xa_theo_ten_chinh_truoc_ngoac(xa, dung):
    # tên cũ trong ngoặc (vd "thị xã Mỹ Hào cũ") không được tính; trùng tên thật thì vẫn ra nhiều để tool dừng hỏi
    assert [t for t in MY_HAO if khop_ten_xa(xa).search(t)] == dung


def test_chua_tra_chi_lay_ho_so_cung_thua_chua_tra_ket_qua():
    """Mẫu theo phản hồi thật AdvancedSearchHoSoTiepNhan: hồ sơ trả vì không đủ ĐK (TraKetQua) thì tạo mới được."""
    t = [{"soThua": "1075", "soTo": "57"}]
    ds = [{"soBienNhan": "A", "StateName": "TraKetQua", "daTra": True, "thuaDat": t},
          {"soBienNhan": "B", "StateName": "ThuLyHoSo", "daTra": False, "thuaDat": t},
          {"soBienNhan": "C", "thuaDat": t},                                              # thiếu daTra: coi là chưa trả
          {"soBienNhan": "D", "daTra": False, "thuaDat": [{"soThua": "1075", "soTo": "58"}]}]
    assert chua_tra(ds, "57", "1075") == ["B (ThuLyHoSo)", "C (không rõ trạng thái)"]


def test_doc_ds_phieu_bo_phieu_huy_va_bao_loi_khi_mplis_khong_tra():
    """Mẫu theo phản hồi thật GetSettingsPhieuChuyenThue của hồ sơ đã chạy thật (soBienNhanHoSo là Mã hồ sơ cột AL)."""
    ds = [{"soBienNhanHoSo": "H00.00-000000-0035", "daHuyPhieuChuyen": False}, {"soBienNhanHoSo": "H.CU", "daHuyPhieuChuyen": True},
          {"soBienNhanHoSo": None}]
    assert doc_ds_phieu({"success": True, "value": {"JsonSettings": {"DanhSachPhieuChuyen": ds}}}) == ["H00.00-000000-0035"]
    assert doc_ds_phieu({"success": True, "value": {"JsonSettings": {"DanhSachPhieuChuyen": None}}}) == []
    with pytest.raises(RuntimeError, match="429"):
        doc_ds_phieu({"success": False, "status": 429})


def test_doc_cho_goi_lai_khi_429_hoac_faulted():
    m, _goi = _adapter(False)
    cho = []
    m.page = type("P", (), {"wait_for_timeout": lambda _s, ms: cho.append(ms)})()
    kq = iter([{"status": 429}, {"success": False, "Error": "Faulted|One or more errors occurred."}, {"success": True, "value": 1}])
    assert m._doc_cho(lambda: next(kq)) == {"success": True, "value": 1} and cho == [5000, 10000]
    cho.clear()
    assert m._doc_cho(lambda: {"success": False, "Error": "Faulted|x"}, lan=2)["Error"] == "Faulted|x" and cho == [5000]
    assert m._doc_cho(lambda: {"success": False, "Error": "Không có quyền"}) == {"success": False, "Error": "Không có quyền"}
    with pytest.raises(RuntimeError, match="429"):
        m._doc_cho(lambda: {"status": 429}, lan=2)


def test_tra_mplis_chung_cu_goi_lai_khi_429():
    from tiep_nhan.domain.luong import CauHinhLuong
    from .test_luong import CONFIG, DONG_CC, tao_file  # noqa: F401
    import tomllib
    m, _goi = _adapter(False)
    cfg = CauHinhLuong.tu_dict("chung_cu", tomllib.loads((CONFIG / "luong" / "chung_cu.toml").read_text(encoding="utf-8")))
    d = type("D", (), {"gia_tri": {"ma_phat_hanh": "TT 00000001"}, "excel_row": 4})()
    tra = iter([[{"status": 429}], [{"success": True, "isExistSoPhatHanh": True}]])
    cho = []
    m.page = type("P", (), {"url": m.settings.mplis_url.rstrip("/") + "/dc/TiepNhanHoSo", "evaluate": lambda _s, *_a: next(tra),
                            "wait_for_timeout": lambda _s, ms: cho.append(ms)})()
    assert m.tra_mplis(cfg, d).so_ph_moi_da_cap is True and cho == [5000]


def test_doc_buoc_ho_so_chi_hoi_gcn_khi_chua_danh_dau_xu_ly():
    from tiep_nhan.mplis.port import BuocHoSo
    m, _ = _adapter(False)
    r = {"Id": "guid-1", "StateName": "TiepNhan", "TacVuDaXuLy": "XuLyHoSo", "daTra": False}
    m.form = type("F", (), {"url_ho_so": ""})()
    m._tra_ho_so = lambda hs, **k: [r]
    hoi, gcn = [], [{}]

    def goi(url, than):
        hoi.append((url, than))
        return {"success": True, "value": {"thanhPhanHoSo": {"ThanhPhanHoSoTruocBienDong": {"ListGiayChungNhan": gcn}}}}
    m._goi_json = goi
    assert m.buoc_hien_tai(_hs(), "HS-1") is BuocHoSo.DA_GAN_GCN and hoi == [] and m.form.url_ho_so.endswith("CapNhatHoSo?id=guid-1")
    r["TacVuDaXuLy"] = None
    assert m.buoc_hien_tai(_hs(), "HS-1") is BuocHoSo.DA_GAN_GCN  # tool đứt giữa gắn GCN và đánh dấu: không gắn lần hai
    gcn.clear()
    assert m.buoc_hien_tai(_hs(), "HS-1") is BuocHoSo.CHUA_GAN_GCN and hoi[0][1] == {"hoSoTiepNhanId": "guid-1"}
    m._tra_ho_so = lambda hs, **k: []
    with pytest.raises(RuntimeError, match="thấy 0 hồ sơ"):
        m.buoc_hien_tai(_hs(), "HS-1")


@pytest.mark.parametrize(("hong", "da_ghi"), [("_them_chu", False), ("_sau", True)])
def test_wizard_biet_da_gui_buoc_1_chua(hong, da_ghi):
    from tiep_nhan.mplis.pages.chuyen_quyen import ChuyenQuyenPage
    w = ChuyenQuyenPage.__new__(ChuyenQuyenPage)
    w._mo = w._them_chu = w._sau = lambda *a: None

    def loi(*a):
        raise RuntimeError("x")
    setattr(w, hong, loi)
    with pytest.raises(RuntimeError):
        w.dien(_hs())
    assert w.da_ghi is da_ghi


# ----- Thửa của GCN (Đất NN một phần giấy): AdvancedSearchGiayChungNhan → GetGiayChungNhanById, dạng phản hồi MPLIS thật 23/12/2026 -----
from decimal import Decimal  # noqa: E402

from tiep_nhan.mplis.pages.tra_cuu import chon_gcn_theo_so, doc_thua_cua_gcn  # noqa: E402


def _dkq(to, thua, dt, moi=True, loai=6):
    return {"typeItem": loai, "ThuaDat": {"soHieuToBanDo": to, "soThuTuThua": thua, "dienTich": dt, "isLastest": moi} if loai == 6 else None}


def test_doc_thua_cua_gcn():
    kq = {"success": True, "Value": {"giayChungNhanId": 1, "ListDangKyQuyen": [
        _dkq(5, 849, 193), _dkq(5, 825, 523.0), _dkq(5, 849, 193), _dkq(0, 0, 0, loai=1), _dkq(5, 849, 190, moi=False)]}}
    assert doc_thua_cua_gcn(kq) == {(5, 849): Decimal("193"), (5, 825): Decimal("523")}  # bản cũ của thửa hiện hành: bỏ


def test_doc_thua_cua_gcn_co_thua_khong_hien_hanh_thi_dung():
    """Bỏ qua thửa không hiện hành chỉ đẩy về "trọn giấy" (chuyển luôn thửa của chủ cũ) → dừng, người kiểm (rà soát cuối)."""
    kq = {"success": True, "Value": {"ListDangKyQuyen": [_dkq(5, 849, 193), _dkq(5, 700, 50, moi=False)]}}
    with pytest.raises(RuntimeError, match=r"không hiện hành.*700\(5\)"):
        doc_thua_cua_gcn(kq)


@pytest.mark.parametrize("kq", [{"success": False, "Value": None}, {"success": True, "Value": {"ListDangKyQuyen": []}}])
def test_doc_thua_cua_gcn_khong_co_thua_thi_dung(kq):
    with pytest.raises(RuntimeError):
        doc_thua_cua_gcn(kq)


def test_chon_gcn_theo_so_phat_hanh():
    ds = [{"giayChungNhanId": 7, "soPhatHanh": "AA 00000077", "isLastest": True},
          {"giayChungNhanId": 8, "soPhatHanh": "AA 00000077", "isLastest": False},
          {"giayChungNhanId": 9, "soPhatHanh": "AB 1", "isLastest": True}]
    assert chon_gcn_theo_so(ds, "aa00000077") == 7


@pytest.mark.parametrize("ds", [[], [{"giayChungNhanId": 7, "soPhatHanh": "AA 1", "isLastest": True},
                                    {"giayChungNhanId": 9, "soPhatHanh": "AA1", "isLastest": True}]])
def test_chon_gcn_theo_so_khong_dung_mot_thi_dung(ds):
    with pytest.raises(RuntimeError):
        chon_gcn_theo_so(ds, "AA 1")


def test_chon_gcn_theo_so_mot_ban_khong_hien_hanh_van_lay():
    """Bước chọn GCN trên giao diện cũng chỉ theo số cột L, không xét isLastest: đọc thửa cùng GCN đó."""
    assert chon_gcn_theo_so([{"giayChungNhanId": 3, "soPhatHanh": "BC 000001", "isLastest": False},
                             {"giayChungNhanId": 4, "soPhatHanh": "BC 000009", "isLastest": True}], "BC 000001") == 3
