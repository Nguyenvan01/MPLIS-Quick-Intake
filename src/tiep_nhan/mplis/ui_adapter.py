"""MplisPort bằng Playwright trên trình duyệt của mplis/trinh_duyet.py."""
from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import parse_qs, urljoin, urlsplit

from loguru import logger
from playwright.sync_api import expect

from ..domain.danh_muc import DanhMuc
from ..domain.luong import TEN_BUOC, CauHinhLuong, DongLuong, so_phat_hanh_trong
from ..domain.models import HoSo
from ..infra.config import SHOT_DIR, TRACE_DIR, Settings, doc_luong
from . import api_ghi as G
from .locators import Locators
from .port import BuocHoSo, HetPhien, KhongDungApi
from .trinh_duyet import TrinhDuyet
from .pages.chung_cu import ChungCuPage
from .pages.chuyen_quyen import ChuyenQuyenPage
from .pages.dat_nong_nghiep import DatNongNghiepPage
from .pages.lien_ke import LienKePage
from .pages.luong import LuongPage
from .pages.tiep_nhan import HET_PHIEN, TiepNhanPage, da_dang_nhap
from ..domain.chuan_hoa import chuan_ma_phat_hanh, to_int
from ..domain.kiem_mplis import TrenMplis
from .pages.tra_cuu import (API_DS_PHIEU, API_GCN_THEO_ID, chon_gcn_theo_so, doc_thua_cua_gcn, API_TIM_THUA, API_TRA_HO_SO, TraCuuPage, chon_trung, chua_tra, doc_het_trang, doc_ds_phieu, doi_chieu_thua, gia_tri_doc,
                            tham_so_tim_ca_nhan, tham_so_tim_gcn, tham_so_tim_thua, tham_so_tra_ho_so)


def kiem_phien(kq: dict) -> dict:
    """JS_GOI_FORM/JS_KIEM_SO trả het_phien khi MPLIS chuyển hướng lệnh về trang đăng nhập (trả HTML thay vì JSON)."""
    if kq.get("het_phien"):
        raise HetPhien(HET_PHIEN)
    return kq


# Selector token chống giả mạo (__RequestVerificationToken) trong hai đoạn JS dưới đây chạy trong trang để gửi lệnh như
# chính MPLIS gửi, không phải locator thao tác nên không đưa vào locators.toml.
# Lệnh kiểm tra số phát hành mà chính wizard MPLIS gọi trước khi Lưu GCN. Chỉ đọc; kiểm tra trên toàn hệ thống, không phụ thuộc
# tỉnh/xã, chạy được khi chưa có hồ sơ; bắt buộc có loại GCN; phân biệt khoảng trắng (đã thử trên MPLIS ngày 10/11/2026).
API_KIEM_SO = "/dc/DangKyAjax/CheckExistThongTinGiayChungNhan"
THAN_KIEM_SO = {"tinhId": 0, "huyenId": 0, "xaId": 0, "soVaoSo": "VP", "maGiayChungNhan": "", "giayChungNhanId": 0, "tinhHinhDangKyId": 0,
                "hoSoTiepNhanId": "00000000-0000-0000-0000-000000000000", "loaiGiayChungNhanId": "97", "donViCap": "3"}
JS_KIEM_SO = """async ([url, ds]) => {
    const o = document.querySelector('input[name="__RequestVerificationToken"]');
    const ra = [];
    for (const b of ds) {
        const r = await fetch(url, {method: 'POST', credentials: 'include', body: JSON.stringify(b), headers: {
            'Content-Type': 'application/json; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest', '__RequestVerificationToken': o ? o.value : ''}});
        const json = (r.headers.get('content-type') || '').includes('json');
        ra.push(!r.ok ? {success: false, status: r.status} : (r.redirected || !json) ? {success: false, het_phien: true} : await r.json());
    }
    return ra;
}"""


# Danh sách người nhận bước Thụ lý mà hộp "Chọn người xử lý" của MPLIS tải (lấy từ trace). forceReload=true vì có lúc
# trả thiếu (33 thay vì 125 tài khoản). Quy trình QD_1_012787_2 là quy trình mặc định đã chốt trong plan.md.
API_NGUOI_XU_LY = "/dc/DangKyAjax/GetUserInOuHasPermissionOnActivity"
def than_nguoi_xu_ly(quy_trinh: str) -> dict:
    """Quy trình _1 và _2 có người nhận bước Thụ lý khác nhau (vd. ltmung.nnmt không nhận được ở _1)."""
    # ponytail: xaId cố định 12031 vì chỗ gọi (ds_nguoi_xu_ly, quét trước) chưa có hồ sơ để lấy xã; nếu người nhận
    # bước Thụ lý khác nhau theo xã thì phải truyền xã của hồ sơ vào đây.
    return {"schemaCode": f"QD_1_012787_{quy_trinh}", "state": "ThuLyHoSo", "tinhId": 33, "xaId": 12031, "forceReload": True}


JS_GOI_FORM = """async ([url, ts]) => {
    const o = document.querySelector('input[name="__RequestVerificationToken"]');
    const r = await fetch(url, {method: 'POST', credentials: 'include', body: new URLSearchParams(ts), headers: {
        'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest',
        '__RequestVerificationToken': o ? o.value : ''}});
    if (!r.ok) return {success: false, status: r.status};
    if (r.redirected || !(r.headers.get('content-type') || '').includes('json')) return {success: false, het_phien: true};
    return await r.json();
}"""


TRANG_LUONG: dict[str, type[LuongPage]] = {"chung_cu": ChungCuPage, "dat_nong_nghiep": DatNongNghiepPage,
                                           "lien_ke": LienKePage}  # Liền kề: chỉ lần 2 Chuyển thuế; lần 1 là luồng cũ (Runner)


def _safe(s: str) -> str:
    return re.sub(r"[^\w.-]", "_", s)


class PlaywrightMplis:
    """Dùng: with PlaywrightMplis(settings, L, dm) as mplis: Runner(..., port=mplis).run()"""

    def __init__(self, settings: Settings, L: Locators, dm: DanhMuc, trinh_duyet: TrinhDuyet | None = None):
        self.settings, self.L, self.dm = settings, L, dm
        self._rieng = trinh_duyet is None  # lệnh dòng lệnh: tự mở, tự đóng
        self.trinh_duyet = trinh_duyet or TrinhDuyet(settings)
        self.hoi_so_moi = None  # giao diện gán vào để hỏi số mới khi MPLIS báo trùng
        self.ghi_api = False    # Worker bật khi chạy thật: Lưu, gắn GCN, chuyển Thụ lý gọi thẳng API (Đợt 1)
        self.nguoi_chon = ""    # Worker gán: tài khoản chọn trên màn hình, dùng khi Cán bộ XL trong Excel khớp nhiều người
        self._cho_luu: dict | None = None
        self._da_luu: G.KetQuaLuu | None = None
        # nhớ trong một lượt chạy để không hỏi MPLIS lặp lại (mỗi lệnh 1–4 giây)
        self._ds_nxl: dict[str, str] | None = None
        self._thua: dict[str, list] = {}       # key hồ sơ -> kết quả tra thửa của bước quét trước
        self._ten_qt: dict[str, str] = {}
        self._luong: dict[str, LuongPage] = {}

    def __enter__(self) -> "PlaywrightMplis":
        self.ctx = self.trinh_duyet.muon(hien=not self.settings.headless)
        expect.set_options(timeout=self.settings.timeout_ms)  # mặc định 5s, ngắn hơn overlay của MPLIS
        self.ctx.tracing.start(screenshots=True, snapshots=True)
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
        self.tra_cuu = TraCuuPage(self.page, self.L, self.settings.mplis_url)
        self.form = TiepNhanPage(self.page, self.L, self.settings.mplis_url)
        self.form.dm = self.tra_cuu.dm = self.dm
        self.wizard = ChuyenQuyenPage(self.page, self.L, self.settings.mplis_url, self.dm, self.settings.nguoi_ky)
        return self

    def __exit__(self, *exc) -> None:
        try:
            self.ctx.tracing.stop()
        finally:
            self.trinh_duyet.tra(self.ctx)
            if self._rieng:
                self.trinh_duyet.dong()

    # ----- MplisPort -----
    def cho_dang_nhap(self) -> None:
        self.page.goto(urljoin(self.settings.mplis_url, "/dc/"))
        if self.settings.headless and not da_dang_nhap(self.page.url, self.settings.mplis_url):  # không có cửa sổ để đăng nhập
            raise HetPhien(HET_PHIEN)
        logger.info("Đăng nhập trong cửa sổ trình duyệt, tool sẽ tự chạy tiếp khi vào được MPLIS")
        self.page.wait_for_url(lambda u: da_dang_nhap(u, self.settings.mplis_url), timeout=600_000)

    def dia_chi_ho_so(self) -> str:
        return self.form.url_ho_so or ""

    def mo_ho_so(self, duong_dan: str) -> None:
        self.form.url_ho_so = duong_dan
        for t in self._luong.values():  # trang luồng giữ địa chỉ hồ sơ riêng (gán ở bước Lưu)
            t.url_ho_so = duong_dan

    def _can_api(self) -> None:
        if self.settings.chay_giao_dien:
            raise KhongDungApi("Đang bật Chạy hoàn toàn trên giao diện nên không gọi API")

    def _goi_form(self, duong_dan: str, tham_so: list[tuple[str, str]]) -> dict:
        if not da_dang_nhap(self.page.url, self.settings.mplis_url):
            self.cho_dang_nhap()
        kq = self._doc_cho(lambda: kiem_phien(self.page.evaluate(JS_GOI_FORM, [urljoin(self.settings.mplis_url, duong_dan), tham_so])))
        if kq.get("success") is False or "data" not in kq:
            logger.warning(f"MPLIS không trả lời {duong_dan}: {kq.get('status', '')}")
            raise RuntimeError("MPLIS không trả lời khi tra cứu, chạy lại sau ít phút")
        return kq

    def _goi_json(self, duong_dan: str, than: dict) -> dict:
        if not da_dang_nhap(self.page.url, self.settings.mplis_url):
            self.cho_dang_nhap()
        return kiem_phien(self.page.evaluate(JS_KIEM_SO, [urljoin(self.settings.mplis_url, duong_dan), [than]])[0])

    def _doc_cho(self, goi: Callable[[], dict], lan: int = 5) -> dict:
        """Chỉ cho lệnh đọc (lệnh ghi không gọi lại): MPLIS trả 429 khi gọi dồn (khoảng 3 lệnh liền), hoặc lỗi nhất thời
        "Faulted|One or more errors occurred." (01/12/2026: lỗi 1 lần rồi đọc lại được) thì đợi 5, 10, 20, 40 giây rồi gọi lại."""
        for i in range(lan):
            kq = goi()
            if (kq.get("status") != 429 and "Faulted" not in str(kq.get("Error") or "")) or i == lan - 1:
                break
            self.page.wait_for_timeout(5000 * 2 ** i)
        if kq.get("status") == 429:
            raise RuntimeError("MPLIS báo gọi quá nhiều lệnh (429), thử lại sau ít phút")
        return kq  # vẫn Faulted sau 5 lần: trả nguyên để nơi gọi báo lỗi

    def _dung_api_ghi(self) -> bool:
        return self.ghi_api and not self.settings.chay_giao_dien

    def _cua_ho_so(self, hs: HoSo, ma_ho_so: str) -> G.KetQuaLuu | None:
        """Kết quả Lưu bằng API của hồ sơ này. Hồ sơ dở (Lưu bị ngắt, phiên trước) thì dựng lại bằng lệnh đọc:
        mã và tiến trình từ tra cứu hồ sơ, GCN từ tra cứu GCN theo thửa (cùng GCN lệnh Lưu trả, đối chiếu 10/11/2026)."""
        if not self._dung_api_ghi():
            return None
        r = self._da_luu
        if r and r.so_bien_nhan == ma_ho_so:
            return r
        ds = self._tra_ho_so(hs, so_bien_nhan=ma_ho_so)
        if len(ds) != 1:
            raise RuntimeError(f"Tra cứu thấy {len(ds)} hồ sơ {ma_ho_so}")
        r = G.doc_ket_qua_luu({"success": True, "value": ds[0], "listGiayChungNhan": [self._gcn_cua_thua(hs)]})
        self._da_luu = r
        self.form.url_ho_so = urljoin(self.settings.mplis_url, G.DUONG_DAN_HO_SO + r.id)
        return r

    def _gcn_cua_thua(self, hs: HoSo) -> dict:
        t = hs.dau.thua
        xa = self._xa_id(hs)
        hien = [g for g in doc_het_trang(lambda s, n: self._goi_form(G.API_TIM_GCN, tham_so_tim_gcn(xa, str(t.so_thua), str(t.so_to), s, n)))
                if g.get("isLastest")]
        so = {chuan_ma_phat_hanh(g.get("soPhatHanh")) for g in hien}
        if len(hien) > 1 and len(so) == 1 and None not in so:  # khác số thì có thể đã cấp cho người khác
            thua = [r["thuaDatId"] for r in doc_het_trang(lambda s, n: self._goi_form(API_TIM_THUA, tham_so_tim_thua(xa, str(t.so_thua), str(t.so_to), s, n)))
                    if (str(r.get("soThuTuThua")), str(r.get("soHieuToBanDo"))) == (str(t.so_thua), str(t.so_to))]
            if len(thua) != 1:
                raise RuntimeError(f"MPLIS có {len(thua)} thửa {t.so_to}/{t.so_thua}")
            ct = {i: self._doc_cho(lambda i=i: self._goi_json(API_GCN_THEO_ID, {"giayChungNhanId": i, "getDangKyQuyen": True}))
                  for i in (g["giayChungNhanId"] for g in hien)}
            hien = G.loc_gcn_trung(hien, ct, thua[0])
            logger.info(f"{hs.key}: GCN nhập trùng trên MPLIS, chọn bản {hien[0]['giayChungNhanId']} trong {list(ct)}")
        return G.chon_gcn_hien_hanh(hien)

    def _chuan_bi_luu(self, hs: HoSo) -> dict:
        """Mọi tra cứu và kiểm tra giao diện làm trước khi Lưu, bằng API chỉ đọc. Lỗi ở đây thì chưa ghi gì lên MPLIS."""
        if len(hs.dong) != 1:
            raise NotImplementedError("Chưa xác minh luồng gộp nhiều dòng vào một hồ sơ")
        d, xa = hs.dau, self._xa_id(hs)
        ds = self._thua.pop(hs.key, None) or doc_het_trang(
            lambda s, n: self._goi_form(API_TIM_THUA, tham_so_tim_thua(xa, str(d.thua.so_thua), str(d.thua.so_to), s, n)))
        lech = doi_chieu_thua(ds, hs)
        if lech:
            raise RuntimeError(lech)
        thua = [r for r in ds if (str(r.get("soThuTuThua")), str(r.get("soHieuToBanDo"))) == (str(d.thua.so_thua), str(d.thua.so_to))]
        if len(thua) != 1:
            raise RuntimeError(f"MPLIS có {len(thua)} thửa {d.thua.so_to}/{d.thua.so_thua}")
        G.kiem_ngan_chan(self._goi_json(G.API_NGAN_CHAN_THUA, G.than_ngan_chan_thua(thua[0], xa)), "chọn thửa")
        gcn_cu = self._gcn_cua_thua(hs)
        G.kiem_phap_ly(gcn_cu)  # GCN chưa có pháp lý thì wizard bị chặn ở Bước 1: dừng trước khi tạo hồ sơ
        G.kiem_so_khac_gcn_cu(gcn_cu, d.thua.ma_phat_hanh)
        n = d.nguoi_nop
        nguoi = {"hoTen": n.ho_ten, "giayChungMinh": n.cccd or "", "diachi": n.dia_chi or ""}
        if n.cccd and not d.nguoi_nop_excel:  # có cột Người nộp thì gõ thẳng như giao diện (BR-09)
            r = G.chon_ban_ghi_ca_nhan(doc_het_trang(lambda s, k: self._goi_form(G.API_TIM_CA_NHAN, tham_so_tim_ca_nhan(n.cccd or "", s, k))), n)
            if r:  # ponytail: nhánh này chưa có lượt thật để đối chiếu (13 trace đều gõ tay); lần đầu chạy API cần xem lại hồ sơ
                nguoi.update(hoTen=str(r.get("hoTen") or n.ho_ten), diachi=str(r.get("diaChi") or n.dia_chi or ""), caNhanId=str(r["caNhanId"]))
        ma = f"QD_1_012787_{self.settings.quy_trinh}"
        bay_gio = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:00.000Z")
        return G.than_luu(hs, xa_id=xa, thua=thua[0], nguoi_nop=nguoi,
                          quy_trinh=(ma, self._ten_quy_trinh(ma)), ngay_tiep_nhan=bay_gio,
                          ngay_hen_tra=G.doc_ngay_hen_tra(self._goi_json(G.API_NGAY_HEN_TRA, {"ngayTiepNhan": bay_gio, "schemaCode": [ma]})))

    def _ten_quy_trinh(self, ma: str) -> str:
        if ma not in self._ten_qt:
            self._ten_qt[ma] = G.ten_quy_trinh(self._goi_json(G.API_QUY_TRINH, {}), ma)
        return self._ten_qt[ma]

    def _xa_id(self, hs: HoSo) -> int:
        v = self.dm.anh_xa("xa", hs.dau.thua.ten_xa)
        if not (v and v.isdigit()):
            raise ValueError(f"Chưa có mã xã cho địa chỉ {hs.dau.thua.dia_chi!r}")
        return int(v)

    def _tra_ho_so(self, hs: HoSo, **loc: str) -> list[dict]:
        xa = self._xa_id(hs)
        return doc_het_trang(lambda s, n: self._goi_form(API_TRA_HO_SO, tham_so_tra_ho_so(xa, start=s, length=n, **loc)))

    def tim_trung(self, hs: HoSo, bo_qua_da_tra: bool = False) -> str | None:
        """Tra trùng bằng API, đọc đủ mọi trang; API lỗi hoặc người dùng chọn chạy trên giao diện thì tra qua giao diện."""
        if self.settings.chay_giao_dien:
            return self.tra_cuu.tim(hs, bo_qua_da_tra)
        try:
            ds = self._tra_ho_so(hs, so_thua=str(hs.dau.thua.so_thua), so_to=str(hs.dau.thua.so_to))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Tra trùng bằng API không được, chuyển sang giao diện: {type(e).__name__}: {str(e)[:150]}")
            return self.tra_cuu.tim(hs, bo_qua_da_tra)
        return chon_trung(ds, hs, bo_qua_da_tra)

    def buoc_hien_tai(self, hs: HoSo, ma_ho_so: str) -> BuocHoSo:
        self._can_api()
        ds = self._tra_ho_so(hs, so_bien_nhan=ma_ho_so)
        if len(ds) != 1:
            raise RuntimeError(f"Tra cứu thấy {len(ds)} hồ sơ {ma_ho_so}")
        self.form.url_ho_so = urljoin(self.settings.mplis_url, G.DUONG_DAN_HO_SO + str(ds[0]["Id"]))
        buoc = G.buoc_cua_ho_so(ds[0])
        if buoc is BuocHoSo.CHUA_GAN_GCN and G.so_gcn_da_gan(self._doc_cho(
                lambda: self._goi_json(G.API_THANH_PHAN, {"hoSoTiepNhanId": ds[0]["Id"]}))):
            return BuocHoSo.DA_GAN_GCN  # đã gắn GCN mà chưa kịp đánh dấu xử lý
        return buoc

    def ho_so_chua_tra(self, xa: str, so_to: str, so_thua: str) -> list[str]:
        """Chỉ đọc: hồ sơ trên thửa chưa trả kết quả. Bật chạy trên giao diện thì tra qua màn Tra cứu như tim_trung."""
        if self.settings.chay_giao_dien:
            return chua_tra(self.tra_cuu._tim(xa, {"o_so_thua": so_thua, "o_so_to": so_to}), so_to, so_thua)
        v = self.dm.anh_xa("xa", xa)
        if not (v and v.isdigit()):
            raise ValueError(f"Chưa có mã xã cho {xa!r} trong danh_muc.toml")
        return chua_tra(doc_het_trang(lambda s, n: self._goi_form(
            API_TRA_HO_SO, tham_so_tra_ho_so(int(v), so_thua=so_thua, so_to=so_to, start=s, length=n))), so_to, so_thua)

    def thua_cua_gcn(self, xa: str, d: DongLuong) -> dict[tuple[int, int], Decimal]:
        """Chỉ đọc: tra GCN theo thửa đầu của hồ sơ, lấy GCN hiện hành số phát hành cột L, rồi đọc mọi thửa của GCN đó.
        Gọi API cả khi bật chạy trên giao diện, như kiểm phiếu chuyển đã lập: màn hình không có chỗ đọc thửa của GCN."""
        v = self.dm.anh_xa("xa", xa)
        if not (v and v.isdigit()):
            raise ValueError(f"Chưa có mã xã cho {xa!r} trong danh_muc.toml")
        if not d.thua:
            raise RuntimeError("Lỗi của phần mềm (hồ sơ không có thửa), báo người hỗ trợ")
        to, thua = str(d.thua[0].so_to), str(d.thua[0].so_thua)
        gcn = chon_gcn_theo_so(doc_het_trang(lambda s, n: self._goi_form(G.API_TIM_GCN, tham_so_tim_gcn(int(v), thua, to, s, n))),
                               so_phat_hanh_trong(d.gia_tri.get("gcn_cu")) or "")
        return doc_thua_cua_gcn(self._doc_cho(lambda: self._goi_json(API_GCN_THEO_ID, {"giayChungNhanId": gcn, "getDangKyQuyen": True})))

    def tra_mplis(self, cfg: CauHinhLuong, d: DongLuong) -> TrenMplis:
        """Chỉ đọc, cho "Kiểm trên MPLIS". Đất NN: thửa (diện tích), GCN hiện hành (chủ, số phát hành), hồ sơ chưa trả trên thửa.
        Chung cư: số phát hành cột Z đã cấp chưa."""
        self._can_api()
        if "dien_tich" not in cfg.cot:
            so_moi = chuan_ma_phat_hanh(d.gia_tri.get("ma_phat_hanh"))
            if not so_moi:
                return TrenMplis(so_ph_moi_da_cap=False)
            if not da_dang_nhap(self.page.url, self.settings.mplis_url):
                self.cho_dang_nhap()
            url = urljoin(self.settings.mplis_url, API_KIEM_SO)
            kq = self._doc_cho(lambda: kiem_phien(self.page.evaluate(JS_KIEM_SO, [url, [dict(THAN_KIEM_SO, soPhatHanh=so_moi)]])[0]))
            if not kq.get("success"):
                logger.warning(f"Kiểm tra số phát hành: {kq}")
                raise RuntimeError("MPLIS không trả lời khi kiểm tra số phát hành")
            return TrenMplis(so_ph_moi_da_cap=bool(kq.get("isExistSoPhatHanh")))
        ten_xa_ = cfg.xa(d)
        v = self.dm.anh_xa("xa", ten_xa_)
        if not (v and v.isdigit()):
            raise ValueError(f"Chưa có mã xã cho {ten_xa_!r} trong danh_muc.toml")
        xa, to, thua = int(v), str(to_int(d.gia_tri.get("so_to"))), str(to_int(d.gia_tri.get("so_thua")))
        khop = [r for r in doc_het_trang(lambda s, n: self._goi_form(API_TIM_THUA, tham_so_tim_thua(xa, thua, to, s, n)))
                if (str(r.get("soThuTuThua")), str(r.get("soHieuToBanDo"))) == (thua, to)]
        if not khop:
            return TrenMplis(thua_co=False)
        gcn = [g for g in doc_het_trang(lambda s, n: self._goi_form(G.API_TIM_GCN, tham_so_tim_gcn(xa, thua, to, s, n))) if g.get("isLastest")]
        mot = gcn[0] if len(gcn) == 1 else {}
        # hoTenChu của kết quả tra GCN luôn trống (MPLIS thật 01/12/2026); chủ chỉ có ở lệnh kiểm ngăn chặn thửa: người đại diện,
        # đúng người MPLIS tự điền làm người nộp khi chọn thửa
        ngan = self._doc_cho(lambda: self._goi_json(G.API_NGAN_CHAN_THUA, G.than_ngan_chan_thua(khop[0], xa)))
        dt = khop[0].get("dienTich")
        return TrenMplis(thua_co=True, so_ban_ghi_thua=len(khop), dien_tich=None if dt in (None, "") else float(str(dt).replace(",", ".")),
                         so_gcn_hien_hanh=len(gcn), chu=(ngan.get("thongTinNguoiDaiDien") or {}).get("hoTen"),
                         so_phat_hanh_gcn=mot.get("soPhatHanh"),
                         ho_so_mo=tuple(self.ho_so_chua_tra(ten_xa_, to, thua)))

    def kiem_thua(self, hs: HoSo) -> str | None:
        self._can_api()
        xa, t = self._xa_id(hs), hs.dau.thua
        ds = self._thua[hs.key] = doc_het_trang(lambda s, n: self._goi_form(API_TIM_THUA, tham_so_tim_thua(xa, str(t.so_thua), str(t.so_to), s, n)))
        return doi_chieu_thua(ds, hs)

    def so_da_cap(self, ds: list[str]) -> set[str]:
        self._can_api()
        if not da_dang_nhap(self.page.url, self.settings.mplis_url):
            self.cho_dang_nhap()
        kq = [kiem_phien(x) for x in self.page.evaluate(
            JS_KIEM_SO, [urljoin(self.settings.mplis_url, API_KIEM_SO), [dict(THAN_KIEM_SO, soPhatHanh=s) for s in ds]])]
        if not all(x.get("success") for x in kq):
            logger.warning(f"Kiểm tra số phát hành: {next(x for x in kq if not x.get('success'))}")
            raise RuntimeError("MPLIS không trả lời khi kiểm tra số phát hành")
        return {s for s, x in zip(ds, kq) if x.get("isExistSoPhatHanh")}

    def ds_nguoi_xu_ly(self) -> dict[str, str]:
        self._can_api()
        if not da_dang_nhap(self.page.url, self.settings.mplis_url):
            self.cho_dang_nhap()
        if self._ds_nxl is None:
            kq = kiem_phien(self.page.evaluate(JS_KIEM_SO, [urljoin(self.settings.mplis_url, API_NGUOI_XU_LY), [than_nguoi_xu_ly(self.settings.quy_trinh)]])[0])

            if not kq.get("success"):
                logger.warning(f"Danh sách người xử lý: {kq}")
                raise RuntimeError("MPLIS không trả danh sách người xử lý")
            self._ds_nxl = {x["UserName"]: (x.get("FullName") or "").strip() for x in kq.get("value") or [] if x.get("UserName")}
        return self._ds_nxl

    def mo_form(self) -> None:
        self._cho_luu = None
        if self._dung_api_ghi():
            return
        self.form.quy_trinh = self.settings.quy_trinh
        self.form.mo()

    def dien(self, hs: HoSo) -> None:
        if self._dung_api_ghi():
            self._cho_luu = self._chuan_bi_luu(hs)
            return
        self.form.dien(hs)

    def chup(self, key: str) -> str:
        path = SHOT_DIR / f"{datetime.now():%Y%m%d_%H%M%S}_{_safe(key)}.png"
        self.page.screenshot(path=str(path), full_page=True)
        return str(path)

    def huy(self) -> None:
        self.form.huy()

    def luu(self) -> str:
        if not self._dung_api_ghi():
            return self.form.luu()
        than, self._cho_luu, self._da_luu = self._cho_luu, None, None
        if than is None:
            raise RuntimeError("Lỗi của phần mềm (chưa chuẩn bị dữ liệu Lưu), báo người hỗ trợ")
        r = G.doc_ket_qua_luu(self._goi_json(G.API_LUU, than))
        self._da_luu = r
        self.form.url_ho_so = urljoin(self.settings.mplis_url, G.DUONG_DAN_HO_SO + r.id)
        return r.so_bien_nhan

    def chon_gcn(self, hs: HoSo, ma_ho_so: str) -> None:
        r = self._cua_ho_so(hs, ma_ho_so)
        if not r:
            return self.form.chon_gcn()
        ds = r.gcn
        if len(ds) > 1:  # lệnh Lưu trả mọi GCN của thửa: chỉ gắn bản đã chọn
            chon = self._gcn_cua_thua(hs)["giayChungNhanId"]
            ds = [x for x in ds if x["giayChungNhanId"] == chon]
        if len(ds) != 1:
            raise RuntimeError(f"Thửa có {len(r.gcn)} GCN, cần người chọn")
        g = ds[0]
        G.kiem_ngan_chan(self._goi_json(G.API_NGAN_CHAN_GCN, {"giayChungNhanIds": [g["giayChungNhanId"]], "hoSoTiepNhanId": r.id}), "chọn GCN")
        kq = self._goi_json(G.API_THEM_GCN, {"hoSoTiepNhanId": r.id, "guids": [g["Id"]]})
        if not (kq.get("success") and kq.get("value") is True):
            raise RuntimeError(f"MPLIS không gắn được GCN vào hồ sơ: {kq.get('message') or kq.get('status') or ''}")

    def chuyen_xu_ly(self, hs: HoSo, ma_ho_so: str) -> str:
        r = self._cua_ho_so(hs, ma_ho_so)
        if not r:
            return self.form.chuyen_xu_ly(hs, self.nguoi_chon)
        if not hs.dau.can_bo:
            raise ValueError("Excel thiếu Cán bộ XL")
        tk = G.chon_tai_khoan(self.ds_nguoi_xu_ly(), hs.dau.can_bo, self.nguoi_chon)
        kq = self._goi_json(G.API_DA_XU_LY, {"hoSoTiepNhanId": r.id, "actionCode": "XuLyHoSo", "daXuLy": True})
        if not kq.get("success"):
            raise RuntimeError(f"MPLIS không đánh dấu được đã xử lý: {kq.get('message') or kq.get('status') or ''}")
        kq = self._goi_json(G.API_CHUYEN, G.than_chuyen(self.settings.quy_trinh, r.id, r.process_id, tk))
        if not (kq.get("success") and kq.get("value") is True):
            raise RuntimeError(f"MPLIS không chuyển được cho {tk}: {kq.get('message') or kq.get('status') or ''}")
        return tk

    def tai_khoan_dang_nhap(self) -> str:
        """Người dùng đăng nhập trong cửa sổ trình duyệt nên tool không biết là ai: hỏi MPLIS. Lỗi thì "" (theo Cài đặt)."""
        try:
            kq = self._goi_json(G.API_CAI_DAT_TRANG, {})
        except HetPhien:
            raise
        except Exception as e:  # noqa: BLE001 — không đọc được thì theo "Tài khoản của tôi" như trước
            logger.info(f"Không đọc được tài khoản đang đăng nhập: {type(e).__name__}")
            return ""
        return str(((kq.get("value") or {}).get("currentUserInfo") or {}).get("UserName") or "").strip()

    def dien_chuyen_quyen(self, hs: HoSo, ma_ho_so: str) -> None:
        self.wizard.url_ho_so = self.form.url_ho_so
        self.wizard.hoi_so_moi = self.hoi_so_moi
        self.wizard.dien(hs)

    def wizard_da_ghi(self) -> bool:
        return self.wizard.da_ghi

    def hoan_tat(self, hs: HoSo, ma_ho_so: str) -> None:
        self.wizard.hoan_tat()

    def mo_du_thao(self, hs: HoSo, ma_ho_so: str) -> None:
        self.wizard.url_ho_so = self.form.url_ho_so
        self.wizard.mo_du_thao()

    def luu_du_thao(self, hs: HoSo, ma_ho_so: str) -> None:
        self.wizard.luu_du_thao()

    def doc(self, hs: HoSo, ma_ho_so: str) -> dict[str, str]:
        if self.settings.chay_giao_dien:
            return self.tra_cuu.doc(hs, ma_ho_so)
        try:
            kq = self._tra_ho_so(hs, so_bien_nhan=ma_ho_so)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Tra cứu lại bằng API không được, chuyển sang giao diện: {type(e).__name__}: {str(e)[:150]}")
            return self.tra_cuu.doc(hs, ma_ho_so)
        return gia_tri_doc(kq[0]) if len(kq) == 1 else {}

    # ----- LuongPort (các luồng mới, config/luong) -----
    def buoc(self, luong: str, ten: str, d: DongLuong, ctx: dict[str, str]) -> str | None:
        """Gọi hàm cùng tên bước trong mplis/pages/<luồng>.py. Chỉ tên có trong TEN_BUOC và viết ở LuongPage hoặc lớp con:
        không gọi nhầm hàm kế thừa từ TiepNhanPage/ChuyenQuyenPage (luu, hoan_tat, chon_gcn…) khi toml bị sửa sai."""
        if luong not in self._luong:
            if luong not in TRANG_LUONG:
                raise RuntimeError(f"Lỗi của phần mềm (luồng {luong} chưa có các bước), báo người hỗ trợ")
            hs = CauHinhLuong.tu_dict(luong, doc_luong(luong)).hang_so
            self._luong[luong] = TRANG_LUONG[luong](self.page, self.L, self.settings.mplis_url, self.dm, self.settings.nguoi_ky, self.form, hs)
            self._luong[luong].url_ho_so = self.form.url_ho_so  # chạy tiếp: mo_ho_so đã gán trước khi trang được tạo
        trang = self._luong[luong]
        trang.hoi_so_moi = self.hoi_so_moi
        cua_luong = ten in TEN_BUOC and any(ten in vars(k) for k in type(trang).__mro__ if issubclass(k, LuongPage))
        ham = getattr(trang, ten, None) if cua_luong else None
        if not callable(ham):
            raise RuntimeError(f"Lỗi của phần mềm (luồng {luong} chưa có bước {ten}), báo người hỗ trợ")
        if ten == "lap_phieu_chuyen":  # hồ sơ đã có phiếu chuyển thì thôi, không lập thêm (người dùng dặn 01/12/2026)
            id_ = parse_qs(urlsplit(trang.url_ho_so or self.form.url_ho_so or "").query).get("id", [""])[0]
            if not id_:
                raise RuntimeError("Không biết mã hồ sơ để kiểm phiếu chuyển đã lập, không lập phiếu")
            da = doc_ds_phieu(self._doc_cho(lambda: self._goi_json(API_DS_PHIEU, {"hoSoTiepNhanId": id_, "getTraCuuBienDong": True})))
            if da:
                raise RuntimeError(f"Hồ sơ đã có phiếu chuyển (Mã hồ sơ trên phiếu: {', '.join(da)}), không lập thêm")
        return ham(d, ctx)

    def ve_trang_dau(self) -> None:
        self.page.goto(self.settings.mplis_url)

    def trace_start(self, key: str) -> None:
        self.ctx.tracing.start_chunk(title=key)

    def trace_stop(self, key: str, keep: bool) -> str | None:
        if not keep:
            self.ctx.tracing.stop_chunk()
            return None
        path = TRACE_DIR / f"{datetime.now():%Y%m%d_%H%M%S}_{_safe(key)}.zip"
        self.ctx.tracing.stop_chunk(path=str(path))
        logger.info(f"Đã lưu trace: {path}")
        return str(path)

    # ----- tiện ích cho lệnh kiem-locator -----
    def kiem_section(self, section: str) -> list[tuple[str, str]]:
        """Kiểm từng locator trong section trên TRANG HIỆN TẠI: (đường dẫn, kết quả)."""
        out = []
        for key in self.L.section(section):
            path = f"{section}.{key}"
            try:
                n = self.L.get(self.page, path).count()
                out.append((path, "OK" if n == 1 else f"thấy {n} phần tử"))
            except Exception as e:  # noqa: BLE001
                out.append((path, str(e)))
        return out
