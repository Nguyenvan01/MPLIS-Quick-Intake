"""Luồng thật /dc/TiepNhanHoSo: tiếp nhận, chọn GCN cũ, chuyển người xử lý."""
from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

from loguru import logger
from playwright.sync_api import Locator, TimeoutError as PwTimeout, expect

from ...domain.chuan_hoa import chuan_ma_phat_hanh
from ...domain.danh_muc import DanhMuc
from ...domain.models import DongPhieu, HoSo, Nguoi
from ..api_ghi import DUONG_DAN_HO_SO, khop_duoi_ten
from ..port import HetPhien, so
from .base import BasePage

HET_PHIEN = "Phiên làm việc MPLIS đã hết, đăng nhập lại rồi chạy tiếp"


def da_dang_nhap(url: str, base_url: str) -> bool:
    u = urlparse(url)
    return u.hostname == urlparse(base_url).hostname and u.path.startswith("/dc")


def _chuan(s: str) -> str:
    return " ".join(s.split()).upper()


def khop_can_bo(o: list[str], ten: str) -> bool:
    """Dòng bảng người xử lý: khớp đúng tài khoản (cột 2) hoặc đuôi họ tên trọn từ (cột 3)."""
    return len(o) >= 3 and (o[1].strip() == ten or khop_duoi_ten(o[2], ten))


def chon_ca_nhan(dong: list[list[str]], n: Nguoi) -> int | None:
    """Vị trí bản ghi khớp họ tên và năm sinh (cột 3 và 5). Nhiều bản ghi khớp mà cùng họ tên, giới tính, năm sinh (bảng đã
    lọc theo số giấy tờ: một người bị nhập trùng hoặc có bản ghi theo địa chỉ cũ) thì lấy bản trùng địa chỉ Excel, không có
    thì bản đầu như người dùng; khác nhau thì None."""
    ten, nam = [i for i, c in enumerate(dong) if _chuan(c[2]) == _chuan(n.ho_ten)], str(n.nam_sinh or "")
    # năm sinh chỉ mâu thuẫn khi MPLIS và Excel cùng có mà khác nhau (MPLIS hay để trống: đợt 26 dòng 10); có bản trùng năm thì lấy
    # bảng ghi năm sinh trống là "-/-" (MPLIS 25/12/2026): ô không có chữ số là trống
    khop = [i for i in ten if nam and dong[i][4].strip().endswith(nam)] or [i for i in ten if not nam or not re.search(r"\d", dong[i][4])]
    if not khop or len({tuple(_chuan(x) for x in dong[i][2:5]) for i in khop}) != 1:
        return None
    return next((i for i in khop if n.dia_chi and _chuan(dong[i][5]) == _chuan(n.dia_chi)), khop[0])


def khop_ten_xa(xa: str) -> re.Pattern:
    """Khớp tên chính trước ngoặc: "Phường Mỹ Hào (phường Bần Yên Nhân - thị xã Mỹ Hào cũ)" khớp "Mỹ Hào",
    còn "xã Cẩm Xá (thị xã Mỹ Hào cũ)" thì không (danh sách MPLIS sau sáp nhập ghi tên cũ trong ngoặc)."""
    return re.compile(rf"^\s*(xã|phường|thị trấn|tt)\s+{re.escape(xa.strip())}\s*(\(|$)", re.IGNORECASE)


def khop_dien_tich(tren_mplis: str, excel: float) -> bool:
    """Bảng thửa của MPLIS ghi số thập phân bằng dấu chấm, Excel đã đọc thành số."""
    return so(float(tren_mplis.replace(",", "."))) == so(excel)


def chu_khop_quy_trinh(cfg: dict, quy_trinh: str) -> str:
    """Chữ để chọn đúng một quy trình 1.012787: "1" đơn lẻ dưới 30 hồ sơ, "2" chủ đầu tư từ 30 hồ sơ trở lên."""
    if quy_trinh not in ("1", "2"):
        raise ValueError(f"Quy trình không hợp lệ: {quy_trinh!r}")
    return cfg["quy_trinh_khop_don_le"] if quy_trinh == "1" else cfg["quy_trinh_khop"]


class TiepNhanPage(BasePage):
    P = "tiep_nhan"
    quy_trinh = "2"  # PlaywrightMplis gán theo Cài đặt trước khi mở form
    dm: DanhMuc | None = None  # bảng [xa] tên -> mã xã; PlaywrightMplis gán

    def __init__(self, page, L, base_url: str):
        super().__init__(page, L)
        self.base_url = base_url
        self.url_ho_so: str | None = None

    def _el(self, ten: str, scope=None) -> Locator:
        return self.el(f"{self.P}.{ten}", scope)

    def _hien(self, ten: str, scope=None) -> Locator:
        return self._el(ten, scope).filter(visible=True)

    def _cho(self) -> None:
        expect(self._hien("overlay")).to_have_count(0)

    def _khong_co_hop(self, buoc: str) -> None:
        hop = self._hien("hop")
        for _ in range(5):
            n = hop.count()
            if not n:
                return
            for i in range(n):
                if re.search(r"\w", " ".join(self.el("tiep_nhan.hop_noi_dung", hop.nth(i)).all_inner_texts())):
                    raise RuntimeError(f"MPLIS thông báo ở bước {buoc}: {' '.join(hop.nth(i).inner_text().split())[:200]}")
            # hộp THÔNG BÁO trống (☹ + Đồng ý) MPLIS hiện khi thao tác lúc trang chưa tải xong: bấm Đồng ý rồi chạy tiếp
            logger.info(f"Bấm Đồng ý ở hộp thông báo trống ({buoc})")
            self.el("tiep_nhan.hop_dong_y", hop.last).filter(visible=True).click()
            expect(hop).to_have_count(n - 1)
            self._cho()
        raise RuntimeError(f"MPLIS hiện hộp thông báo trống liên tục ở bước {buoc}")

    def _chon_xa(self, xa: str) -> None:
        """Ô Phường/Xã có cả xã 2 cấp và xã/thị trấn cũ cùng tên ('xã Như Quỳnh (xã Đình Dù…)' 12004 và 'TT Như Quỳnh' 11986).
        Có mã trong danh_muc.toml [xa] thì chọn đúng mục mang mã đó (id kết quả select2 kết thúc bằng '-<mã>', như MPLIS thật
        15/12/2026); không có mã thì chọn theo tên, phải khớp đúng một mục."""
        ma = self.dm.anh_xa("xa", xa) if self.dm else None
        if not ma:
            self._select2("select2_xa", xa, khop_ten_xa(xa))
            return
        self._el("select2_xa").click()
        self._el("select2_tim").fill(xa)
        ds = self._el("select2_lua_chon").filter(has_text=khop_ten_xa(xa))
        expect(ds.first).to_be_visible()
        hop = [i for i in range(ds.count()) if (ds.nth(i).get_attribute("id") or "").endswith(f"-{ma}")]
        if len(hop) != 1:
            co = "; ".join(f"{(ds.nth(i).get_attribute('id') or '').rsplit('-', 1)[-1]} {ds.nth(i).inner_text().strip()}" for i in range(ds.count()))
            raise RuntimeError(f"Ô Phường/Xã MPLIS không có mục mã {ma} cho '{xa}' (đang có: {co}): sửa mã trong danh_muc.toml [xa]")
        ds.nth(hop[0]).click()
        self._cho()

    def _select2(self, o: str, tim: str, khop: str | re.Pattern) -> None:
        self._el(o).click()
        self._el("select2_tim").fill(tim)
        lua_chon = self._el("select2_lua_chon").filter(has_text=khop)
        expect(lua_chon).to_have_count(1)  # khớp nhiều hơn một thì dừng, không chọn đại
        lua_chon.click()
        self._cho()

    @staticmethod
    def _dat(o: Locator, value: str) -> None:
        # Gõ phím vào các ô số của MPLIS có lúc mất chữ số (1133 thành 113) nên đặt thẳng giá trị.
        o.evaluate("(e, v) => { e.value = v; e.dispatchEvent(new Event('change', { bubbles: true })); }", value)
        expect(o).to_have_value(value)

    def _dong_du_lieu(self, dong: Locator) -> Locator:
        return dong.filter(has=self._el("o_cot_2", self.page))  # bảng rỗng chỉ có một ô "Không tìm thấy"

    def _goto(self, url: str) -> None:
        """Hết phiên thì MPLIS chuyển về trang đăng nhập: dừng hẳn thay vì chờ locator tới hết giờ."""
        self.page.goto(url)
        if not da_dang_nhap(self.page.url, self.base_url):
            raise HetPhien(HET_PHIEN)

    def _ve_ho_so(self) -> None:
        if not self.url_ho_so:
            raise RuntimeError("Không có địa chỉ hồ sơ trong phiên này, cần mở hồ sơ tay trên MPLIS")
        self._goto(self.url_ho_so)
        self._cho()

    # ----- phần A -----
    def mo(self) -> None:
        self._goto(urljoin(self.base_url, self.L.data[self.P]["duong_dan"]))
        expect(self._el("nut_luu")).to_be_visible()
        self._cho()
        expect(self._el("nut_luu")).to_have_text(re.compile(r"Lưu hồ sơ"))

    def dien(self, hs: HoSo) -> None:
        if len(hs.dong) != 1:
            raise NotImplementedError("Chưa xác minh luồng gộp nhiều dòng vào một hồ sơ")
        d = hs.dau
        xa = d.thua.ten_xa
        if not xa:
            raise ValueError(f"Không tách được tên xã từ địa chỉ: {d.thua.dia_chi!r}")
        cfg = self.L.data[self.P]
        self._chon_xa(xa)
        self._select2("select2_quy_trinh", cfg["quy_trinh_tim"], chu_khop_quy_trinh(cfg, self.quy_trinh))
        self._khong_co_hop("chọn quy trình")
        self._chon_thua(d)
        self._dat_dia_chi(d)
        self._chon_nguoi_nop(d.nguoi_nop, tra_cuu=not d.nguoi_nop_excel)
        self._el("nhan_mot_cua").click()
        expect(self._el("o_mot_cua")).to_be_checked()
        self._khong_co_hop("điền người nộp")  # vd "Giấy tờ tùy thân đã tồn tại"

    def _chon_thua(self, d: DongPhieu) -> None:
        self._el("nut_tim_thua").click()
        m = self._el("modal_tim_thua")
        expect(m).to_be_visible()
        self._cho()
        self._dat(self._el("o_so_thua", m), str(d.thua.so_thua))
        self._dat(self._el("o_so_to", m), str(d.thua.so_to))
        with self.page.expect_response(lambda r: "AdvancedSearchThuaDat" in r.url):
            self._el("nut_tra_thua", m).click()
        self._cho()
        dong = self._dong_du_lieu(self._el("dong_thua", m))
        expect(dong).to_have_count(1)
        o = self._el("o_bang", dong)
        if o.nth(1).inner_text().strip() != str(d.thua.so_thua) or o.nth(2).inner_text().strip() != str(d.thua.so_to):
            raise RuntimeError("Dòng tìm được không đúng số thửa/tờ")
        dt = o.nth(3).inner_text().split()[0]
        if d.thua.dien_tich is not None and not khop_dien_tich(dt, d.thua.dien_tich):
            raise RuntimeError(f"Diện tích trên MPLIS ({dt}) khác Excel ({so(d.thua.dien_tich)})")
        dong.click()
        self._el("nut_chon_thua", m).click()
        expect(m).to_be_hidden()
        self._cho()

    def _dat_dia_chi(self, d: DongPhieu) -> None:
        hop = self._hien("hop").filter(has_text=self.L.data[self.P]["chu_cap_nhat_dia_chi"])
        try:  # chỉ hiện khi địa chỉ thửa khác địa chỉ đang có
            hop.wait_for(timeout=5000)
            self._el("hop_khong", hop).click()
            expect(hop).to_have_count(0)
        except PwTimeout:
            pass
        self._khong_co_hop("chọn thửa")
        o = self._el("o_dia_chi_ts")
        o.fill(d.dia_chi_tai_san)
        expect(o).to_have_value(d.dia_chi_tai_san)

    def _chon_nguoi_nop(self, n: Nguoi, tra_cuu: bool = True) -> None:
        if not (n.cccd and tra_cuu and self._tim_nguoi_nop(n)):
            o = self._el("o_ten_nop")
            o.fill(n.ho_ten)
            expect(o).to_have_value(n.ho_ten)
            if n.cccd:
                self._el("o_giay_nop").fill(n.cccd)
            if n.dia_chi:
                self._el("o_dia_chi_nop").fill(n.dia_chi)

    def _tim_nguoi_nop(self, n: Nguoi) -> bool:
        self._el("nut_tim_nguoi").click()
        m = self._el("modal_tim_nguoi")
        expect(m).to_be_visible()
        self._cho()
        self._dat(self._el("o_so_giay_to", m), n.cccd or "")
        with self.page.expect_response(lambda r: "AdvancedSearchCaNhan" in r.url):
            self._el("nut_tra_nguoi", m).click()
        self._cho()
        dong = self._dong_du_lieu(self._el("dong_nguoi", m))
        so_dong = dong.count()
        if so_dong == 0:
            self._el("nut_dong", m).last.click()
            expect(m).to_be_hidden()
            return False
        o = dong.evaluate_all("rs => rs.map(r => [...r.cells].map(c => c.innerText))")
        i = chon_ca_nhan(o, n)
        if i is None:
            raise RuntimeError(f"{so_dong} cá nhân cùng số giấy tờ, không xác định được bản ghi khớp họ tên và năm sinh")
        dong.nth(i).click()
        self._el("nut_chon_nguoi", m).click()
        expect(m).to_be_hidden()
        self._cho()
        self._khong_co_hop("chọn người nộp")
        expect(self._el("o_ten_nop")).not_to_have_value("")
        return True

    def luu(self) -> str:
        self._khong_co_hop("trước khi lưu")
        nut = self._el("nut_luu")
        expect(nut).to_have_text(re.compile(r"Lưu hồ sơ"))  # sau khi lưu, nút này thành "Cập nhật hồ sơ"
        nut.click()
        hop = self._hien("hop").filter(has_text=self.L.data[self.P]["chu_xac_nhan_luu"])
        expect(hop).to_be_visible()
        with self.page.expect_response(lambda r: r.url.split("?")[0].endswith("/DangKyAjax/TiepNhanHoSo"), timeout=90_000) as ri:
            self._el("hop_dong_y", hop).click()
        kq = ri.value.json()
        if not kq.get("success"):
            raise RuntimeError(f"MPLIS không lưu được: {kq.get('message')}")
        try:  # đã lưu trên MPLIS: "Đang xử lý..." còn lâu cũng không được làm mất số biên nhận; bước sau tự chờ tiếp
            expect(self._hien("overlay")).to_have_count(0, timeout=90_000)
        except AssertionError:
            pass
        # trang có thể chưa chuyển sang CapNhatHoSo khi phản hồi về: dựng địa chỉ từ mã hồ sơ như nhánh API
        ma = str((kq.get("value") or {}).get("Id") or "")
        self.url_ho_so = urljoin(self.base_url, DUONG_DAN_HO_SO + ma) if ma else self.page.url
        return str(kq["value"]["soBienNhan"])

    def huy(self) -> None:
        self.mo()  # form chưa lưu chỉ nằm trên trình duyệt, tải lại là mất

    # ----- đầu phần B -----
    def chon_gcn(self, so_phat_hanh: str | None = None) -> None:
        """Popup GCN sau khi Lưu. Có số phát hành thì tích đúng GCN đó (cột 2), bỏ tích GCN khác; không có thì thửa phải có đúng 1 GCN."""
        m = self._el("popup_gcn")
        expect(m).to_be_visible()
        dong = self._el("dong_gcn", m)
        if so_phat_hanh is None:
            if dong.count() != 1:
                raise RuntimeError(f"Thửa có {dong.count()} GCN, cần người chọn")
            chon = 0
        else:
            so = [chuan_ma_phat_hanh(x.strip()) for x in self._el("o_cot_2", dong).all_inner_texts()]
            vt = [i for i, x in enumerate(so) if x == so_phat_hanh]
            if len(vt) != 1:
                raise RuntimeError(f"Hộp chọn GCN không có đúng một GCN số {so_phat_hanh} (đang có: {', '.join(x or '?' for x in so)})")
            chon = vt[0]
        for i in range(dong.count()):
            if ("selected" in (dong.nth(i).get_attribute("class") or "")) != (i == chon):  # bấm lần hai sẽ bỏ chọn
                self._el("o_chon_gcn", dong.nth(i)).click()
        expect(dong.nth(chon)).to_have_class(re.compile(r"selected"))
        self._el("nut_chon_gcn", m).click()
        hop = self._hien("hop").filter(has_text=self.L.data[self.P]["chu_gan_gcn_xong"])

        expect(hop).to_be_visible(timeout=60_000)
        self._el("hop_dong_y", hop).click()
        expect(hop).to_have_count(0)
        expect(m).to_be_hidden()  # popup tự đóng sau khi gắn GCN

    def _dong_can_bo(self, m: Locator, ten: str) -> list[Locator]:
        dong = self._el("dong_can_bo", m).filter(visible=True)
        expect(dong.first).to_be_visible()
        return [x for x in dong.all() if khop_can_bo(self._el("o_bang", x).all_inner_texts(), ten)]

    def _chon_dong(self, dong: Locator) -> None:
        """Bảng có thể vẽ lại ngay sau khi lọc làm mất lựa chọn; chỉ bấm khi chưa chọn vì bấm lại là bỏ chọn."""
        lop = self.L.data[self.P]["lop_da_chon"]
        da_chon = re.compile(rf"\b{lop}\b")
        for _ in range(5):
            if not da_chon.search(dong.get_attribute("class") or ""):
                dong.click()
            try:
                expect(dong).to_have_class(da_chon, timeout=1500)
                return
            except AssertionError:
                continue
        raise RuntimeError("Không chọn được dòng người xử lý")

    def chuyen_xu_ly(self, hs: HoSo, nguoi_chon: str = "") -> str:
        if not hs.dau.can_bo:
            raise ValueError("Excel thiếu Cán bộ XL")
        return self.chuyen_phan_cong(hs.dau.can_bo, nguoi_chon)

    def chuyen_phan_cong(self, ten: str, nguoi_chon: str = "") -> str:
        """Quy trình xử lý → (tick Đã xử lý) → Chuyển phân công → chọn người ở bước Thụ lý → Thực thi. Trả tài khoản đã nhận.
        nguoi_chon: tài khoản chọn trên màn hình, chỉ dùng khi ten khớp nhiều người và người đó nằm trong số khớp."""
        if not ten:
            raise ValueError("Chưa có người nhận bước Thụ lý")
        self._ve_ho_so()
        self._el("nut_xu_ly").click()
        q = self._el("modal_quy_trinh")
        expect(q).to_be_visible()
        self._cho()
        o = self._el("o_da_xu_ly", q).filter(visible=True)
        expect(o).to_have_count(1)
        if not o.is_checked():
            o.click()
            expect(o).to_be_checked()
            self._khong_co_hop("đánh dấu đã xử lý")
        self._el("nut_chuyen", q).click()
        self._cho()
        m = self._hien("modal_chon_nguoi")
        expect(m).to_be_visible()
        buoc = self._el("cbb_buoc", m).evaluate("s => s.selectedOptions[0].text")
        if not buoc.strip().startswith(self.L.data[self.P]["buoc_chuyen"]):
            raise RuntimeError(f"Bước kế tiếp không như dự kiến: {buoc}")
        khop = self._dong_can_bo(m, ten)
        for _ in range(3):  # MPLIS có lúc trả danh sách rỗng hoặc rút gọn: bấm Tải lại danh sách tài khoản như người dùng
            if khop:
                break
            with self.page.expect_response(lambda r: "GetUserInOuHasPermissionOnActivity" in r.url):
                self._el("tai_lai_can_bo", m).first.click()
            self._cho()
            khop = self._dong_can_bo(m, ten)
        if len(khop) > 1 and nguoi_chon:
            dung = [x for x in khop if self._el("o_bang", x).all_inner_texts()[1].strip() == nguoi_chon]
            if dung:
                khop, ten = dung, nguoi_chon
        if khop and ten.isascii() and " " not in ten:  # là tài khoản; ô lọc của MPLIS không tìm được họ tên có dấu
            self._el("o_loc_can_bo", m).press_sequentially(ten)
            expect(self._el("dong_can_bo", m).filter(visible=True)).to_have_count(1)
            khop = self._dong_can_bo(m, ten)
        if len(khop) != 1:
            raise RuntimeError(f"Danh sách người xử lý của MPLIS có {len(khop)} người khớp '{ten}' (đã tải lại 3 lần)" if not khop
                               else f"Danh sách người xử lý của MPLIS có {len(khop)} người khớp '{ten}', không biết chọn ai")
        nhan = self._el("o_bang", khop[0]).all_inner_texts()[1].strip()
        self._chon_dong(khop[0])
        nut = self._el("nut_thuc_thi", m)
        expect(nut).to_be_visible()
        with self.page.expect_response(lambda r: r.url.split("?")[0].endswith("/WorkflowAjax/executeCommand"), timeout=90_000) as ri:
            nut.click()
        if not ri.value.json().get("success"):
            raise RuntimeError("MPLIS không chuyển được hồ sơ")
        self._cho()
        return nhan
