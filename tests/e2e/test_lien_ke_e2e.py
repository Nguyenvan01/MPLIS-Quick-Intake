"""Nhà ở liền kề chạy thật trọn luồng trên MPLIS giả: API tiếp nhận → gắn GCN → Thụ lý → wizard chuyển quyền → Hoàn tất,
và chạy tiếp hồ sơ đã có từ đúng bước nó đang đứng. Không gồm màn Dự thảo GCN (tạo QR, Lưu dự thảo)."""
from __future__ import annotations

import json
from urllib.parse import parse_qs, urlparse

import pytest

from tiep_nhan.core.runner import Runner, RunOptions
from tiep_nhan.core.state import TrangThai
from tiep_nhan.domain.gom_ho_so import gom
from tiep_nhan.domain.rules import kiem_tra_file
from tiep_nhan.infra.excel_in import read_phieu
from tiep_nhan.mplis.pages.chuyen_quyen import ChuyenQuyenPage

from .mplis_gia import HOST, TRANG

pytestmark = pytest.mark.e2e
ID, TIEN_TRINH = "9e0c0000-0000-4000-8000-000000000001", "9e0c0000-0000-4000-8000-0000000000aa"
MA = "1203112026000001"
TRON = ["TiepNhanHoSo", "AddGiayChungNhanVaoThanhPhanHoSo", "XuLyHoSo", "executeCommand", "Buoc1", "Buoc2", "Buoc3", "ChuyenQuyenTronGiay"]


class MayChu:
    """Máy chủ MPLIS giả giữ trạng thái một hồ sơ. Tên lệnh và khuôn phản hồi theo trace 11/2026; từ chối lệnh ghi sai thứ tự hoặc ghi lặp."""

    def __init__(self, d, dm, muc_dich: str = "ODT (Đất ở tại đô thị)"):
        self.d, self.dm, self.muc_dich = d, dm, muc_dich
        self.state: str | None = None  # None = chưa có hồ sơ
        self.tac_vu: list[str] = []
        self.gcn = 0
        self.ghi: list[str] = []       # các lệnh ghi đã nhận, theo thứ tự
        self.wizard: dict = {}
        self.hong: str | None = None   # lệnh trả lỗi một lần
        self.mat_phan_hoi: str | None = None  # lệnh làm xong trên máy chủ nhưng phản hồi không về (một lần)
        self.sai: list[str] = []
        self.gcn_trung: dict[int, list[int]] | None = None  # giayChungNhanId → thuaDatId: thửa có nhiều GCN hiện hành
        self.so_trung = ("BB 00000009", "BB00000009")
        self.guid_gan: list[str] = []
        self.dang_nhap = ""            # GetClientSettings: tài khoản đang đăng nhập ("" = trang không trả)

    def dat(self, state: str, tac_vu: list[str], gcn: int) -> None:
        self.state, self.tac_vu, self.gcn = state, tac_vu, gcn

    def _nhan(self, ten: str, dung: bool) -> dict:
        if self.hong == ten:
            self.hong = None
            return {"success": False, "Error": "lỗi giả lập"}
        if not dung:
            self.sai.append(ten)
            return {"success": False, "message": f"{ten} sai thứ tự"}
        self.ghi.append(ten)
        return {"success": True, "value": True}

    def _ho_so(self) -> dict:
        t = self.d.thua
        return {"Id": ID, "soBienNhan": MA, "processId": TIEN_TRINH, "StateName": self.state, "TacVuDaXuLy": "|".join(self.tac_vu) or None, "daTra": False,
                "nguoiNopDon": {"giayChungMinh": self.d.nguoi_nop.cccd},
                "thuaDat": [{"soThua": str(t.so_thua), "soTo": str(t.so_to), "dienTich": t.dien_tich}]}

    def lenh(self, ten: str, than: dict) -> dict:
        t = self.d.thua
        ds = lambda x: {"data": x, "recordsFiltered": len(x)}  # noqa: E731
        if ten == "AdvancedSearchHoSoTiepNhan":
            return ds([self._ho_so()] if self.state else [])
        if ten == "GetClientSettings":  # chỉ đọc; khuôn theo harvest 17/12/2026
            return {"success": True, "value": {"aplicationName": "VBDLIS", "currentUserInfo": {"UserName": self.dang_nhap} if self.dang_nhap else None}}
        if ten == "AdvancedSearchThuaDat":
            return ds([{"thuaDatId": 1, "soThuTuThua": t.so_thua, "soHieuToBanDo": t.so_to, "dienTich": t.dien_tich, "diaChi": "xã A"}])
        if ten == "AdvancedSearchGiayChungNhan" and self.gcn_trung:
            return ds([{"Id": f"gcn-{i}", "giayChungNhanId": i, "isLastest": True, "daCongNhanPhapLy": True, "soPhatHanh": so}
                       for i, so in zip(self.gcn_trung, self.so_trung)])
        if ten == "GetGiayChungNhanById":
            return {"success": True, "Value": {"ListDangKyQuyen": [
                {"typeItem": 6, "ThuaDat": {"thuaDatId": x, "isLastest": True}} for x in (self.gcn_trung or {})[int(than["giayChungNhanId"])]]}}
        if ten == "AdvancedSearchGiayChungNhan":
            return ds([{"Id": "gcn-cu", "giayChungNhanId": 7, "isLastest": True, "daCongNhanPhapLy": True, "soPhatHanh": "BB 00000009"}])
        if ten == "AdvancedSearchCaNhan":
            return ds([])
        if ten in ("KiemTraNganChanThua", "KiemTraNganChanThanhPhanHoSoTruocBienDongByGCNIds"):
            return {"success": True, "value": {"coNganChan": False}}
        if ten == "GetQuyTrinh":
            return {"success": True, "value": [{"SchemaCode": "QD_1_012787_2", "SchemaName": "1.012787_Thử"}]}
        if ten == "GetNgayHenTra":
            return {"success": True, "value": "/Date(1796130892847)/"}
        if ten == "CheckExistThongTinGiayChungNhan":
            return {"success": True, "isExistSoPhatHanh": False}
        if ten == "GetUserInOuHasPermissionOnActivity":
            return {"success": True, "value": [{"UserName": "toi.tnmt", "FullName": "Nguyễn Đức Anh"}, {"UserName": "b.tnmt", "FullName": "Lê Thử"}]}
        if ten == "GetTraCuuBienDongChuyenQuyenTronGiay":
            return {"success": True, "value": {"thanhPhanHoSo": {"ThanhPhanHoSoTruocBienDong": {"ListGiayChungNhan": [{}] * self.gcn}}}}
        if ten == "CheckCaNhanIsExist":
            return {"success": True, "Value": {"IsExist": False}}
        if ten == "ValidateThongTinDangKyJson":
            return {"success": True}
        # ----- lệnh ghi -----
        if ten == "TiepNhanHoSo":
            kq = self._nhan(ten, self.state is None)
            if kq["success"]:
                self.state = "TiepNhan"
                kq.update(value=self._ho_so(), listGiayChungNhan=[{"Id": f"gcn-{i}", "giayChungNhanId": i} for i in self.gcn_trung]
                          if self.gcn_trung else [{"Id": "gcn-cu", "giayChungNhanId": 7}])
            return kq
        if than.get("hoSoTiepNhanId") != ID:
            self.sai.append(f"{ten}: sai hồ sơ")
            return {"success": False}
        if ten == "AddGiayChungNhanVaoThanhPhanHoSo":
            kq = self._nhan(ten, self.state == "TiepNhan" and self.gcn == 0)
            self.gcn += kq["success"]
            self.guid_gan += than["guids"]
            return kq
        if ten == "UpdateTacVuDaXuLy":
            ma = than["actionCode"]
            xong_wizard = "Buoc3" in self.ghi and ma not in self.tac_vu
            kq = self._nhan(ma, self.state == "TiepNhan" and self.gcn == 1 if ma == "XuLyHoSo" else xong_wizard)
            if kq["success"] and ma not in self.tac_vu:
                self.tac_vu.append(ma)
            return kq
        if ten == "executeCommand":
            kq = self._nhan(ten, self.state == "TiepNhan" and "XuLyHoSo" in self.tac_vu and than["userName"] == "toi.tnmt")
            if kq["success"]:
                self.state = "ThuLyHoSo"
            return kq
        if ten.startswith("XuLyDuLieuChuyenQuyenTronGiayBuoc"):
            b = ten[-5:]
            kq = self._nhan(b, self.state == "ThuLyHoSo" and b not in self.ghi)
            if kq["success"]:
                self.wizard = than["du_lieu"]
            return kq
        self.sai.append(f"lệnh lạ {ten}")
        return {"success": False}

    def xu_ly(self, route) -> None:
        r, u = route.request, urlparse(route.request.url)
        assert u.hostname == HOST
        if r.method == "POST":
            form = "json" not in (r.headers.get("content-type") or "")
            than = {k: v[0] for k, v in parse_qs(r.post_data or "").items()} if form else r.post_data_json
            ten = u.path.rsplit("/", 1)[-1]
            kq = self.lenh(ten, than)
            if ten == self.mat_phan_hoi:
                self.mat_phan_hoi = None
                return route.abort()
            return route.fulfill(json=kq)
        if u.path.endswith("CapNhatHoSo"):
            html = (TRANG / "lien_ke.html").read_text(encoding="utf-8")
            n = self.d.nha
            for khoa, bang, gt in (("__LOAI_NHA__", "loai_nha", n.loai_nha), ("__CAP_NHA__", "cap_nha", n.cap_nha), ("__KET_CAU__", "ket_cau", n.ket_cau)):
                html = html.replace(khoa, json.dumps(["Mục khác", self.dm.anh_xa(bang, gt)], ensure_ascii=False))
            return route.fulfill(body=html.replace("__MUC_DICH__", json.dumps(self.muc_dich, ensure_ascii=False)), content_type="text/html; charset=utf-8")
        return route.fallback()  # trang chủ và css: MPLIS giả chung


@pytest.fixture
def chay(mplis, store, mau):
    """chay(dòng, mục đích) -> (máy chủ, hồ sơ, hàm chạy một lượt)."""
    mplis.ghi_api = True
    mplis.wizard = ChuyenQuyenPage(mplis.page, mplis.L, mplis.settings.mplis_url, mplis.dm, "Người Ký Thử")
    mplis.mo_du_thao = mplis.luu_du_thao = lambda hs, ma: None
    rows, _ = kiem_tra_file(read_phieu(mau))
    may: list[MayChu] = []

    def dung(so_thua: int, muc_dich: str):
        hs = next(h for h in gom(rows) if h.dau.thua.so_thua == so_thua)
        d = hs.dau.model_copy(update={"can_bo": "toi.tnmt", "thua": hs.dau.thua.model_copy(update={"ma_phat_hanh": "AA 00000001", "thoi_han": "Lâu dài"})})
        hs = hs.model_copy(update={"dong": (d,)})
        m = MayChu(d, mplis.dm, muc_dich)
        may.append(m)
        mplis.page.route("**/*", m.xu_ly)

        def luot(that: bool = True, tai_khoan: str = "toi.tnmt") -> list[tuple]:
            ev: list[tuple] = []
            Runner([hs], mplis, store, RunOptions(dry_run=not that, tai_khoan=tai_khoan), on_event=lambda *e: ev.append(e)).run()
            return ev
        return m, hs, luot
    yield dung
    assert not may[0].sai, f"Tool gửi lệnh sai: {may[0].sai}"


def _kiem_wizard(m: MayChu) -> None:
    w, d = m.wizard, m.d
    assert [n["soGiayTo"] for n in w["chu"]] == [n.cccd for n in (d.chong_vo if d.la_vo_chong else d.nguoi)]
    assert w["thua"]["thoiHanSuDung"] == "Lâu dài" and w["thua"]["laDiaChiChinh"]
    assert len(w["nha"]) == 1 and len(w["gcn"]) == 1 and w["gcn"][0]["soPhatHanh"] == "AA 00000001"
    n = w["nha"][0]
    assert (n["soNha"], n["dienTichXayDung"], n["dienTichSuDung"], n["soTang"]) == (d.so_nha, f"{d.nha.dt_xay_dung:g}", f"{d.nha.dt_san:g}", "5")
    assert n["dienTichSan"] == f"{d.nha.dt_san:g}" and n["sanHangMuc"] == ""  # ô Diện tích sàn = ô Diện tích sử dụng
    assert (n["loaiNha"], n["capNha"], n["ketCau"]) == tuple(m.dm.anh_xa(b, v) for b, v in (
        ("loai_nha", d.nha.loai_nha), ("cap_nha", d.nha.cap_nha), ("ket_cau", d.nha.ket_cau)))


@pytest.mark.parametrize(("so_thua", "muc_dich"), [(1133, "ONT (Đất ở tại nông thôn)"), (3547, "ODT (Đất ở tại đô thị)")])  # vợ chồng, cá nhân
def test_tao_moi_chay_tron_luong(chay, store, so_thua, muc_dich):
    m, hs, luot = chay(so_thua, muc_dich)
    ev = luot()
    assert store.get(hs.key).trang_thai is TrangThai.THANH_CONG, ev[-1]
    assert m.ghi == TRON
    _kiem_wizard(m)
    luot()
    assert m.ghi == TRON  # chạy lại không ghi thêm gì


@pytest.mark.parametrize("da_luu", [False, True])
def test_gcn_nhap_trung_thi_gan_ban_dung_cua_thua(chay, store, da_luu):
    m, hs, luot = chay(3547, "ODT (Đất ở tại đô thị)")
    m.gcn_trung = {7: [99], 8: [1]}  # thửa đang dùng có thuaDatId 1
    if da_luu:
        m.dat("TiepNhan", [], 0)
    ev = luot()
    assert store.get(hs.key).trang_thai is TrangThai.THANH_CONG, ev[-1]
    assert m.guid_gan == ["gcn-8"]


@pytest.mark.parametrize(("gcn", "so"), [({7: [1], 8: [1]}, ("BB 00000009", "BB00000009")), ({7: [99], 8: [1]}, ("BB 00000009", "CC 00000001"))])
def test_nhieu_gcn_khong_phan_biet_duoc_thi_dung_truoc_khi_luu(chay, store, gcn, so):
    """Hai bản cùng gắn thửa, hoặc hai số phát hành khác nhau (có thể thửa đã cấp cho người khác): người chọn."""
    m, hs, luot = chay(3547, "ODT (Đất ở tại đô thị)")
    m.gcn_trung, m.so_trung = gcn, so
    assert "cần người chọn" in luot()[-1][2]
    assert m.ghi == [] and store.get(hs.key).trang_thai is TrangThai.LOI


@pytest.mark.parametrize(("tac_vu", "gcn", "bo_qua"), [([], 0, 1), ([], 1, 2), (["XuLyHoSo"], 1, 2)])
def test_ho_so_da_co_o_tiep_nhan_thi_lam_tiep(chay, store, tac_vu, gcn, bo_qua):
    m, hs, luot = chay(1133, "ONT (Đất ở tại nông thôn)")
    m.dat("TiepNhan", list(tac_vu), gcn)
    assert luot(that=False)[-1][1] == "Chạy thử" and m.ghi == []
    ev = luot()
    assert store.get(hs.key).trang_thai is TrangThai.THANH_CONG and store.get(hs.key).ma_ho_so == MA, ev[-1]
    assert m.ghi == TRON[bo_qua:]
    _kiem_wizard(m)


def test_da_chuyen_cho_minh_khi_chua_khai_tai_khoan_thi_lan_sau_vao_wizard(chay, store):
    m, hs, luot = chay(1133, "ONT (Đất ở tại nông thôn)")
    luot(tai_khoan="")
    assert m.ghi == TRON[:4] and store.get(hs.key).trang_thai is TrangThai.DA_CHUYEN_NGUOI_KHAC
    ev = luot()
    assert store.get(hs.key).trang_thai is TrangThai.THANH_CONG and m.ghi == TRON, ev[-1]


def test_chua_khai_tai_khoan_doc_tai_khoan_dang_nhap_tu_mplis_thi_vao_wizard_ngay(chay, store):
    """Người dùng đăng nhập trong trình duyệt, Cài đặt trống (23/12/2026: 3 hồ sơ "Đã chuyển", wizard trống)."""
    m, hs, luot = chay(1133, "ONT (Đất ở tại nông thôn)")
    m.dang_nhap = "Toi.Tnmt"
    ev = luot(tai_khoan="")
    assert store.get(hs.key).trang_thai is TrangThai.THANH_CONG and m.ghi == TRON, ev[-1]


def test_da_hoan_tat_thi_bao_da_xong(chay, store):
    m, hs, luot = chay(1133, "ONT (Đất ở tại nông thôn)")
    m.dat("ThuLyHoSo", ["XuLyHoSo", "ChuyenQuyenTronGiay"], 1)
    assert luot()[-1][1] == "Đã có sẵn" and m.ghi == [] and "Hoàn tất" in store.get(hs.key).ghi_chu


def test_dang_thu_ly_khong_ro_wizard_thi_khong_dung_vao(chay, store):
    m, hs, luot = chay(1133, "ONT (Đất ở tại nông thôn)")
    m.dat("ThuLyHoSo", ["XuLyHoSo"], 1)
    assert luot()[-1][1] == "Cần kiểm tra" and m.ghi == [] and store.get(hs.key).trang_thai is TrangThai.CAN_KIEM_TRA


def test_wizard_hong_truoc_buoc_1_chay_lai_duoc_sau_buoc_1_thi_khong(chay, store, monkeypatch):
    m, hs, luot = chay(1133, "ONT (Đất ở tại nông thôn)")
    goc = ChuyenQuyenPage._them_chu
    monkeypatch.setattr(ChuyenQuyenPage, "_them_chu", lambda self, d: (goc(self, d), 1 / 0))  # hỏng khi đã nhập chủ, chưa bấm Bước sau
    luot()
    assert store.get(hs.key).trang_thai is TrangThai.DA_CHUYEN_XU_LY and m.ghi == TRON[:4]
    monkeypatch.setattr(ChuyenQuyenPage, "_them_chu", goc)
    monkeypatch.setattr(ChuyenQuyenPage, "_them_nha", lambda self, d: 1 / 0)
    luot()
    assert store.get(hs.key).trang_thai is TrangThai.CAN_KIEM_TRA and m.ghi == TRON[:6]
    luot()
    assert m.ghi == TRON[:6]  # đã ghi dở trên máy chủ: không tự vào lại


@pytest.mark.parametrize(("lenh", "moc"), [("AddGiayChungNhanVaoThanhPhanHoSo", TrangThai.DA_LUU), ("executeCommand", TrangThai.DA_CHON_GCN)])
def test_mplis_da_ghi_ma_mat_phan_hoi_thi_chay_lai_khong_ghi_lap(chay, store, lenh, moc):
    m, hs, luot = chay(1133, "ONT (Đất ở tại nông thôn)")
    m.mat_phan_hoi = lenh
    luot()
    assert store.get(hs.key).trang_thai is moc
    ev = luot()
    assert m.ghi == TRON and store.get(hs.key).trang_thai is TrangThai.THANH_CONG, ev[-1]


def test_ho_so_khong_luu_dia_chi_thi_khong_ghi_vao_ho_so_truoc(chay, store, mplis):
    """Trình duyệt còn giữ địa chỉ hồ sơ vừa chạy trước đó: wizard của hồ sơ này phải mở đúng hồ sơ của nó."""
    m, hs, luot = chay(1133, "ONT (Đất ở tại nông thôn)")
    m.dat("ThuLyHoSo", ["XuLyHoSo"], 1)
    store.mark(hs.key, TrangThai.DA_CHUYEN_XU_LY, "Đã chuyển Thụ lý, chưa làm wizard", MA)  # không có duong_dan
    mplis.form.url_ho_so = "https://hye.mplis.gov.vn/dc/TiepNhanHoSo/CapNhatHoSo?id=9e0c0000-0000-4000-8000-0000000000ff"
    ev = luot()
    assert not m.sai and store.get(hs.key).trang_thai is TrangThai.THANH_CONG, (m.sai, ev[-1])


def test_chay_giao_dien_ma_khong_co_dia_chi_thi_dung_khong_mo_ho_so_truoc(chay, store, mplis):
    m, hs, luot = chay(1133, "ONT (Đất ở tại nông thôn)")
    m.dat("ThuLyHoSo", ["XuLyHoSo"], 1)
    mplis.settings.chay_giao_dien = True  # không đọc được bước và địa chỉ bằng API
    store.mark(hs.key, TrangThai.DA_CHUYEN_XU_LY, "Đã chuyển Thụ lý, chưa làm wizard", MA)
    mplis.form.url_ho_so = "https://hye.mplis.gov.vn/dc/TiepNhanHoSo/CapNhatHoSo?id=9e0c0000-0000-4000-8000-0000000000ff"
    ev = luot()
    assert m.ghi == [] and "Không có địa chỉ hồ sơ" in ev[-1][2] and store.get(hs.key).trang_thai is TrangThai.DA_CHUYEN_XU_LY
