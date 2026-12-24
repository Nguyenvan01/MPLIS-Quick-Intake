"""Phần dùng chung của các luồng mới (config/luong): mở tác vụ, chọn ô select2 đúng một mục, gõ ô số, chờ thông báo
thành công như trong video, và các tab của hộp "Xử lý phiếu chuyển" (cả Chung cư và Đất nông nghiệp đều đi qua).

Mỗi bước là một hàm công khai trùng tên trong danh sách `buoc` của config/luong/<luồng>.toml, nhận (dòng, ctx).
Locator mới nằm ở mục [luong] của config/locators.toml.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from datetime import date, datetime
from typing import Any

from playwright.sync_api import Locator, expect

from ...domain.chuan_hoa import chuan_ma_phat_hanh, chuan_ten
from ...domain.danh_muc import DanhMuc
from ...domain.luong import DongLuong, chu_so
from .chuyen_quyen import ChuyenQuyenPage
from .tiep_nhan import TiepNhanPage


def _gon(s: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFC", s or "")).rstrip(":").casefold()


def ngay_vn(v: Any) -> str:
    """Ngày Excel thành chữ ô ngày MPLIS (jQuery UI 'dd/mm/yy' = 02/10/2026). Ô Excel đã là chữ thì giữ nguyên."""
    return v.strftime("%d/%m/%Y") if isinstance(v, (date, datetime)) else str(v).strip()


def khop_chu(chu_mplis: str, gia_tri: str) -> bool:
    """So chữ trên MPLIS với Excel: không phân biệt hoa thường, bỏ mọi khoảng trắng và dấu ':' cuối.
    ('Xã Mễ Sở:' = 'Xã Mễ Sở'; 'Đường Trịnh Văn Bô' = 'đường Trịnh Văn Bô'; '10< số tầng <=15' = '10<số tầng<=15')."""
    return _gon(chu_mplis) == _gon(gia_tri)


def chon_mot(lua_chon: list[str], gia_tri: str, khop: Callable[[str, str], bool] = khop_chu) -> int:
    """Vị trí mục khớp. Nhiều mục giống hệt chữ thì lấy mục đầu (chuẩn chung mục 9); không có hoặc khớp nhiều mục khác nhau thì dừng."""
    vt = [i for i, t in enumerate(lua_chon) if khop(t, gia_tri)]
    if not vt:
        raise RuntimeError(f"MPLIS không có lựa chọn '{gia_tri}' (đang có: {'; '.join(t.strip() for t in lua_chon[:6])})")
    if len({chuan_ten(lua_chon[i]) for i in vt}) > 1:
        raise RuntimeError(f"'{gia_tri}' khớp {len(vt)} lựa chọn khác nhau: {'; '.join(lua_chon[i].strip() for i in vt[:4])}")
    return vt[0]


def chenh_lech(tren_phieu: list[str], can_co: list[str], khop: Callable[[str, str], bool] = khop_chu) -> tuple[list[int], list[str]]:
    """Bảng trên phiếu chuyển so với cần có: (vị trí dòng cần xóa, mục cần thêm). Mỗi mục cần có giữ đúng một dòng khớp;
    chạy lại sau lỗi thì dòng đã đúng không xóa, không thêm trùng."""
    con = list(can_co)
    xoa = []
    for i, t in enumerate(tren_phieu):
        j = next((k for k, c in enumerate(con) if khop(t, c)), None)
        if j is None:
            xoa.append(i)
        else:
            con.pop(j)
    return xoa, con


def thua_trong_chu(chu: str) -> tuple[int, int] | None:
    """(tờ, thửa) trong chữ nút thửa của cây MPLIS: 'Thửa đất 729821_11 3390 (3) - Diện tích…' → (3, 3390). MPLIS thật có
    dấu cách trước ngoặc (wizard 23/12/2026); khung hình video đọc ra liền '824(5)' nên nhận cả hai."""
    m = re.match(r"\s*Thửa đất\s+\S+\s+(\d+)\s*\((\d+)\)", chu or "")
    return (int(m.group(2)), int(m.group(1))) if m else None


def da_chon(hien: str, lua_chon: str) -> bool:
    """Ô select2 đã nhận mục vừa chọn: chữ đang hiện là mục đó hoặc phần đầu của mục
    ('Toà nhà CT3C' khi chọn 'Toà nhà CT3C / thuộc Dự án …'). Ô còn chữ chờ ('Tìm nhà chung cư') thì không."""
    h = _gon(hien)
    return bool(h) and _gon(lua_chon).startswith(h)


def co_tu(chu_mplis: str, gia_tri: str) -> bool:
    """'Toà nhà CT3C / thuộc Dự án…' có mã tòa 'CT3C' đứng riêng (không khớp CT3C1)."""
    return re.search(rf"(?<![\w.-]){re.escape(gia_tri.strip())}(?![\w.-])", chu_mplis, re.IGNORECASE) is not None


def doc_so(chu: str) -> float | None:
    """Số trong chữ MPLIS hiện: '25,000,000 đ' → 25000000, '65.09 m²' → 65.09 (dấu phẩy phân nghìn, dấu chấm thập phân)."""
    m = re.search(r"[0-9][0-9,]*(\.[0-9]+)?", chu or "")
    return float(m.group().replace(",", "")) if m else None


def chon_to_chuc(dong: list[list[str]], ten: str, so_giay_to: str, cot_ten: int, cot_so: int) -> int:
    """Dòng kết quả "Tra cứu tổ chức" khớp tên và số giấy tờ. Video ra 66 dòng giống hệt nhau và chọn dòng đầu;
    các dòng khớp mà khác nhau ở cột khác thì dừng để người chọn."""
    so = re.sub(r"\D", "", so_giay_to)
    khop = [i for i, r in enumerate(dong) if len(r) > max(cot_ten, cot_so) and khop_chu(r[cot_ten], ten) and re.sub(r"\D", "", r[cot_so]) == so]
    if not khop:
        raise RuntimeError(f"Tra cứu tổ chức không có '{ten}' với số giấy tờ {so_giay_to} ở trang kết quả đầu")
    if len({tuple(chuan_ten(x) for x in dong[i][1:]) for i in khop}) > 1:
        raise RuntimeError(f"{len(khop)} tổ chức cùng tên và số giấy tờ nhưng khác thông tin khác, cần người chọn")
    return khop[0]


class LuongPage(ChuyenQuyenPage):
    """Locator wizard/Nhập đăng ký dùng lại mục [chuyen_quyen]; phần mới ở mục [luong]; tiếp nhận dùng TiepNhanPage."""

    def __init__(self, page, L, base_url: str, dm: DanhMuc, nguoi_ky: str, tn: TiepNhanPage, hang_so: dict[str, Any]):
        super().__init__(page, L, base_url, dm, nguoi_ky)
        self.tn, self.hs = tn, hang_so

    # ----- tiện ích -----
    def _l(self, ten: str, scope=None) -> Locator:
        return self.el(f"luong.{ten}", scope)

    def _lh(self, ten: str, scope=None) -> Locator:
        return self._l(ten, scope).filter(visible=True).first

    def _thay(self, ten: str, timeout: int = 60_000) -> Locator:
        m = self._l(ten).filter(visible=True).last  # hộp mới mở nằm trên cùng
        try:  # MPLIS có thể hiện hộp thông báo thay cho hộp chờ (vd "Phiên làm việc của bạn đã kết thúc"): báo nguyên văn
            expect(m.or_(self._hien("hop")).first).to_be_visible(timeout=timeout)
        except AssertionError:
            raise RuntimeError(f"Không mở được hộp {ten}") from None
        self._khong_co_hop(f"mở {ten}")
        expect(m).to_be_visible()
        self._cho()
        return m

    def _bam(self, nut: Locator, thong_bao: str, timeout: int = 90_000) -> None:
        """Bấm nút ghi, chờ hết "Đang xử lý…" và đúng thông báo thành công đã thấy trong video. MPLIS hiện hộp thông báo
        khác thì dừng và ghi nguyên văn; không thấy thông báo thì báo lỗi, không bấm lại."""
        tb = self._l(thong_bao).filter(visible=True)
        expect(tb).to_have_count(0, timeout=15_000)  # thông báo cùng chữ của lần bấm trước đã tắt
        self._khong_co_hop("trước khi bấm")
        nut.click()
        hop = self._hien("hop")
        try:
            expect(tb.or_(hop).first).to_be_visible(timeout=timeout)
        except AssertionError:
            raise RuntimeError(f"Không thấy thông báo '{self.L.spec('luong.' + thong_bao).get('text', thong_bao)}'") from None
        self._khong_co_hop("sau khi bấm")
        self._cho()

    def _chon(self, ten: str, scope: Locator, gia_tri: str, tim: str | None = None,
              khop: Callable[[str, str], bool] = khop_chu, ma: str | None = None) -> None:
        """Ô select2: mở, gõ tìm, chờ hết "Đang tìm kiếm…", chọn đúng một mục rồi đọc lại. Có `ma` (danh_muc.toml) thì chọn
        mục khớp chữ mà id kết thúc bằng '-<mã>' (như _chon_xa: 'xã Như Quỳnh (…)' và 'TT Như Quỳnh' cùng tên)."""
        if not gia_tri:
            raise ValueError(f"Thiếu giá trị cho ô {ten}")
        o = self._lh(ten, scope)
        o.click()
        self._el("select2_tim").fill(gia_tri if tim is None else tim)
        ds = self._el("select2_lua_chon")
        expect(ds.first).to_be_visible()
        expect(self._l("select2_dang_tim")).to_have_count(0, timeout=30_000)
        chu = ds.all_inner_texts()
        for _ in range(3):  # select2 có debounce: danh sách đang hiện có thể còn là kết quả của chữ gõ trước
            if any(khop(t, gia_tri) for t in chu):
                break
            try:
                expect(ds).not_to_have_text(chu, timeout=10_000)
            except AssertionError:
                break  # danh sách không đổi nữa: để chon_mot báo không có lựa chọn
            expect(self._l("select2_dang_tim")).to_have_count(0, timeout=30_000)
            chu = ds.all_inner_texts()
        if ma:
            vt = [i for i, t in enumerate(chu) if khop(t, gia_tri) and (ds.nth(i).get_attribute("id") or "").endswith(f"-{ma}")]
            if len(vt) != 1:
                raise RuntimeError(f"Ô {ten} MPLIS có {len(vt)} mục mã {ma} cho '{gia_tri}' (đang có: {'; '.join(t.strip() for t in chu[:6])})"
                                   ": sửa mã trong danh_muc.toml")
            i = vt[0]
        else:
            i = chon_mot(chu, gia_tri, khop)
        ds.nth(i).click()
        self._cho()
        if not da_chon(o.inner_text(), chu[i]):
            raise RuntimeError(f"Ô {ten} không nhận '{chu[i].strip()}' (đang là '{o.inner_text().strip()}')")

    def _dien(self, ten: str, scope: Locator, gia_tri: str) -> None:
        o = self._lh(ten, scope)
        o.fill(gia_tri)
        expect(o).to_have_value(gia_tri)

    def _dien_ngay(self, ten: str, scope: Locator, gia_tri: str) -> None:
        """Ô ngày jQuery UI: gõ dd/mm/yyyy rồi Tab (lịch tự đóng khi Tab, Esc có thể đóng cả hộp)."""
        o = self._lh(ten, scope)
        o.fill(gia_tri)
        o.press("Tab")
        expect(o).to_have_value(gia_tri)

    def _go(self, ten: str, scope: Locator, gia_tri: str) -> None:
        """Ô số: gõ từng phím như người dùng (fill() không ổn định với ô số MPLIS), rời ô rồi so lại giá trị số
        ('25000000' hiện '25,000,000 đ', '65.09' hiện '65.09 m²'; '6509' thì sai)."""
        if not gia_tri:
            raise ValueError(f"Thiếu giá trị cho ô {ten}")
        o = self._lh(ten, scope)
        o.click()
        o.fill("")
        o.press_sequentially(gia_tri, delay=60)
        o.press("Tab")
        hien = doc_so(o.input_value())
        if hien is None or hien != doc_so(gia_tri):

            raise RuntimeError(f"Ô {ten} nhận '{o.input_value()}' thay vì '{gia_tri}'")

    def _tick(self, ten: str, scope: Locator, co: bool) -> None:
        o = self._l(ten, scope).first  # ô tích MPLIS có lúc bị giao diện che: bấm thẳng vào ô như người dùng
        expect(o).to_be_visible()  # force=True không chờ ô hiện; nội dung bước wizard hiện sau nút bước (MPLIS thật 01/12/2026)
        if o.is_checked() != co:
            o.check(force=True) if co else o.uncheck(force=True)
        expect(o).to_be_checked(checked=co)

    def _dong_bang(self, khung: Locator) -> Locator:
        """Các dòng có dữ liệu (bảng rỗng chỉ có một ô "Không có …")."""
        return self._l("dong_bang", khung).filter(visible=True).filter(has=self._l("o_cot_2"))

    @staticmethod
    def _o_bang(dong: Locator) -> list[str]:
        return dong.evaluate("r => [...r.cells].map(c => c.innerText.trim())")

    def _mot_dong(self, khung: Locator, mo_ta: str) -> Locator:
        dong = self._dong_bang(khung)
        expect(dong.first).to_be_visible()
        if dong.count() != 1:
            raise RuntimeError(f"Bảng {mo_ta} có {dong.count()} dòng, cần người chọn")
        return dong.first

    def _so_dong_cung_muc_dich(self, khung: str, mo_ta: str) -> int:
        """Bảng mục đích/vị trí của phiếu chuyển: nhiều dòng chỉ làm khi cùng mục đích (cột 3, như MPLIS thật), vd LUC 45 m² +
        LUC 225 m² (người dùng 22/12/2026). Excel chỉ có một giá đất, khác mục đích thì giá có thể khác nên dừng cho người chọn."""
        dong = self._dong_bang(self._lh(khung, self._pc()))
        expect(dong.first).to_be_visible()
        n = dong.count()
        md = {self._o_bang(dong.nth(i))[2] for i in range(n)} if n > 1 else set()
        if len(md) > 1:
            raise RuntimeError(f"Bảng {mo_ta} có {n} dòng khác mục đích ({', '.join(sorted(md))}), cần người chọn")
        return n

    def _sua(self, khung: str, nut: str, hop: str, mo_ta: str, i: int | None = None) -> Locator:
        """Chọn dòng duy nhất (hoặc dòng thứ i) của bảng → Chỉnh sửa/Sửa → trả hộp vừa mở."""
        k = self._lh(khung, self._pc())
        (self._mot_dong(k, mo_ta) if i is None else self._dong_bang(k).nth(i)).click()
        self._lh(nut, k).click()
        return self._thay(hop)

    def _mo_tv(self, lk: str) -> None:
        """Mở hồ sơ → Xử lý hồ sơ → "Xử lý tác vụ" ở dòng có mã tác vụ `lk` (data-actioncode, không phụ thuộc chữ) → chờ hộp tác vụ."""
        self._ve_ho_so()
        self._el("nut_xu_ly").click()
        expect(self._el("modal_quy_trinh")).to_be_visible()
        self._cho()
        self._l(lk).click()
        expect(self._wiz()).to_be_visible(timeout=60_000)
        self._cho()

    def _cap_nhat(self, hop: Locator, thong_bao: str) -> None:
        self._bam(self._lh("nut_cap_nhat", hop), thong_bao)
        expect(hop).to_be_hidden()

    # ----- các bước chung -----
    def _tiep_nhan_chung(self, xa: str) -> None:
        """Mở form tiếp nhận, chọn Phường/Xã và đúng biến thể quy trình như video."""
        self.tn.mo()
        self.tn._chon_xa(xa)
        self.tn._select2("select2_quy_trinh", self.hs["quy_trinh_tim"], self.hs["quy_trinh_khop"])
        self.tn._khong_co_hop("chọn quy trình")

    def luu_ho_so(self, d: DongLuong, ctx: dict[str, str]) -> str:
        """Lưu hồ sơ → "Xác nhận thêm mới hồ sơ" → Đồng ý. Trả số biên nhận."""
        ma = self.tn.luu()
        self.url_ho_so = self.tn.url_ho_so
        return ma

    def chuyen_phan_cong(self, d: DongLuong, ctx: dict[str, str]) -> None:
        self.tn.url_ho_so = self.url_ho_so or self.tn.url_ho_so
        self.tn.chuyen_phan_cong(ctx.get("can_bo", ""))

    def lap_phieu_chuyen(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Quy trình xử lý → "Lập phiếu chuyển thuế điện tử" → hộp "Lập phiếu chuyển thuế" (GCN đã tích sẵn)
        → nút "Lập phiếu chuyển thuế" → hộp "Xử lý phiếu chuyển"."""
        self._mo_tv("lk_phieu_chuyen")
        dong = self._dong_bang(self._lh("bang_gcn_pc"))
        expect(dong.first).to_be_visible()
        if dong.count() != 1:
            raise RuntimeError(f"Hộp Lập phiếu chuyển thuế có {dong.count()} GCN, cần người chọn")
        if "selected" not in (dong.first.get_attribute("class") or ""):  # video: GCN đã tích sẵn; bấm lần hai là bỏ chọn
            self._l("o_chon_gcn_pc", dong.first).click()
        expect(dong.first).to_have_class(re.compile(r"\bselected\b"))
        self._lh("nut_lap_pc").click()
        self._thay("modal_pc")

    def _pc(self) -> Locator:
        return self._l("modal_pc").filter(visible=True).first

    def _tab(self, ten: str) -> None:
        self._lh(ten, self._pc()).click()
        self._cho()

    def phieu_chuyen_chung(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Tab Phiếu chuyển: Số phiếu chuyển, Mã hồ sơ (ghi đè), Mã vạch (cột hoặc hằng số, mặc định 0), Loại hồ sơ, Loại đề nghị,
        Hình thức sử dụng, Hồ sơ pháp lý. Số và ngày cấp GCN: Liền kề điền theo cột; Chung cư xóa số như video."""
        self._tab("tab_pc_chung")
        pc = self._pc()
        self._dien("pc_so_phieu", pc, d.chu("so_phieu_chuyen"))
        self._dien("pc_ma_ho_so", pc, d.chu("ma_ho_so"))
        self._dien("pc_ma_vach", pc, d.chu("ma_vach") or str(self.hs.get("ma_vach", "0")))
        if d.chu("loai_ho_so"):
            self._chon("pc_loai_ho_so", pc, d.chu("loai_ho_so"))
        self._chon("pc_loai_de_nghi", pc, d.chu("loai_de_nghi"))
        if d.chu("hinh_thuc"):
            self._chon("pc_hinh_thuc", pc, d.chu("hinh_thuc"))
        if d.chu("ho_so_phap_ly"):
            self._dien("pc_ho_so_phap_ly", pc, d.chu("ho_so_phap_ly"))
        if self.hs.get("tich_tncn"):  # Đất NN: tích "Thuế thu nhập cá nhân" (người dùng dặn 23/12/2026)
            self._tick("pc_tncn", pc, True)
        if self.hs.get("xoa_so_gcn"):
            self._dien("pc_so_gcn", pc, "")
        elif d.chu("so_gcn"):
            self._dien("pc_so_gcn", pc, chuan_ma_phat_hanh(d.chu("so_gcn")))
        if d.gia_tri.get("ngay_cap_gcn"):
            self._dien_ngay("pc_ngay_cap_gcn", pc, ngay_vn(d.gia_tri["ngay_cap_gcn"]))

    def _dvhc_2_cap(self, hop: Locator) -> None:
        """Hộp người mua/bán dùng chung: Thêm mở ở ĐVHC 3 cấp, Chỉnh sửa sau đó có lúc vẫn 3 cấp với ô Xã* trống, MPLIS bỏ qua
        Cập nhật không báo gì (xulyphieuchuyen.min.js, MPLIS thật 24/12/2026). Chọn lại "ĐVHC 2 cấp" như Chỉnh sửa: MPLIS tự điền Xã."""
        if self._l("ng_tinh_2_cap", hop).count():
            return
        self._lh("ng_dvhc_menu", hop).click()
        self._lh("ng_dvhc_2_cap").click()  # menu mở ra nằm ở <body>, không trong hộp
        expect(self._l("ng_tinh_2_cap", hop)).to_have_count(1)
        expect(self._l("ng_xa", hop)).not_to_have_value("")

    def _sua_nguoi(self, hop: Locator, ten: str | None, loai_giay_to: str, so_giay_to: str, dia_chi: str) -> None:
        """Hộp người mua/người bán: Số giấy tờ và Mã số thuế cùng một số như video."""
        if ten is not None:
            self._dien("ng_ho_ten", hop, ten)
        self._chon("ng_loai_giay_to", hop, loai_giay_to)
        self._dien("ng_so_giay_to", hop, so_giay_to)
        self._dien("ng_ma_so_thue", hop, so_giay_to)
        self._dien("ng_dia_chi", hop, dia_chi)

    def _thua_dat(self, d: DongLuong, vi_tri: str | None, he_so: str | None, cap_nhat_thua: bool = True) -> None:
        """Tab Thửa đất: thửa (Cập nhật không sửa; video Liền kề không làm) → Mục đích sử dụng (Đường, Đoạn đường) → Vị trí (giá đất…).
        Diện tích và thời hạn để nguyên như video."""
        self._tab("tab_pc_thua")
        if cap_nhat_thua:  # GCN nhiều thửa (trọn giấy): Cập nhật từng thửa như video "trọn 2 thửa" 23/12/2026
            dong = self._dong_bang(self._lh("khung_thua", self._pc()))
            expect(dong.first).to_be_visible()
            for i in range(dong.count()):
                self._cap_nhat(self._sua("khung_thua", "nut_chinh_sua", "modal_thua", "thửa đất", i), "tb_thua_dat")
        for i in range(self._so_dong_cung_muc_dich("khung_mdsd", "mục đích sử dụng")):
            m = self._sua("khung_mdsd", "nut_chinh_sua", "modal_mdsd", "mục đích sử dụng", i)
            self._chon("mdsd_duong", m, d.chu("duong"))
            self._chon("mdsd_doan_duong", m, d.chu("doan_duong"))  # chọn Đường xong MPLIS đặt lại Đoạn đường
            self._cap_nhat(m, "tb_mdsd")
        for i in range(self._so_dong_cung_muc_dich("khung_vi_tri", "vị trí")):
            m = self._sua("khung_vi_tri", "nut_chinh_sua", "modal_vi_tri", "vị trí", i)
            if vi_tri:
                self._chon("vt_vi_tri", m, vi_tri)
            self._go("vt_gia_dat", m, chu_so(d.gia_tri.get("gia_dat")))
            if he_so:
                self._go("vt_he_so", m, he_so)
            self._cap_nhat(m, "tb_vi_tri")

    def cap_nhat_phieu_chuyen(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Bước cuối của video: tab Phiếu chuyển → "Cập nhật phiếu chuyển". Không trình ký, không chuyển.
        Số phiếu ở Excel đã có trên MPLIS thì Đồng ý thông báo, bấm "Lấy số phiếu chuyển" cho MPLIS cấp số rồi Cập nhật lại
        (người dùng chọn 01/12/2026)."""
        self._tab("tab_pc_chung")
        nut = self._lh("nut_cap_nhat_pc", self._pc())  # không bấm "Trình ký phiếu chuyển"/"Hủy PC"
        trung = self.L.data["luong"]["chu_so_phieu_trung"]
        try:
            self._bam(nut, "tb_phieu_chuyen")
            return
        except RuntimeError as e:
            if trung.lower() not in str(e).lower():
                raise
        hop = self._hien("hop").filter(has_text=re.compile(re.escape(trung), re.IGNORECASE))
        self._el("hop_dong_y", hop).click()
        expect(hop).to_have_count(0)
        self._cho()
        o = self._lh("pc_so_phieu", self._pc())
        cu = o.input_value()
        # MPLIS thật có lúc 45 giây mới trả lời lệnh lấy số (01/12/2026): chờ đúng phản hồi, MPLIS báo lỗi thì ghi nguyên văn
        with self.page.expect_response(lambda r: "LaySoPhieuChuyen" in r.url, timeout=120_000) as ri:
            self._lh("pc_nut_lay_so", self._pc()).click()
        kq = ri.value.json()
        if not (isinstance(kq, dict) and kq.get("success")):
            loi = " ".join(re.sub(r"<[^>]+>", " ", str((kq or {}).get("Error") or (kq or {}).get("message") or "")).split())
            raise RuntimeError(f"MPLIS không cấp được số phiếu chuyển: {loi or 'không rõ lý do'}")
        expect(o).not_to_have_value(re.compile(rf"^\s*(?:{re.escape(cu)})?\s*$"))  # MPLIS điền số mới, khác số trùng
        self._cho()
        self._khong_co_hop("lấy số phiếu chuyển")
        self._bam(nut, "tb_phieu_chuyen")
