"""Luồng 3 — Đất nông nghiệp trọn thửa, theo video "thủ tục chuyển nhượng đất nông nghiệp trọn thửa.mp4".
Thứ tự bước: config/luong/dat_nong_nghiep.toml."""
from __future__ import annotations

import re
from types import SimpleNamespace

from playwright.sync_api import Locator, TimeoutError as PwTimeout, expect

from ...domain.chuan_hoa import to_decimal, to_int
from ...domain.luong import DongLuong, ThuaExcel, chu_so, so_phat_hanh_trong
from .tiep_nhan import khop_ten_xa
from .luong import LuongPage, _gon, chenh_lech, chon_to_chuc, khop_chu, thua_trong_chu


def _mot_phan(ctx: dict[str, str]) -> bool:
    return ctx.get("loai_chuyen_quyen") == "mot_phan_giay"


def _khoa(to: object, thua: object) -> str:
    return f"{to}|{thua}"


def khop_xa_thua(chu_mplis: str, xa: str) -> bool:
    """Ô Xã của hộp thửa ghi 'xã Như Quỳnh (xã Đình Dù - huyện Văn Lâm cũ)': so như ô Xã khi tiếp nhận."""
    return khop_ten_xa(xa).search(chu_mplis) is not None


def khop_loai_dat(chu_mplis: str, loai_dat: str) -> bool:
    """Ô Mục đích sử dụng ghi 'LUC (Đất chuyên trồng lúa)': so phần trong ngoặc với cột Loại đất."""
    m = re.search(r"\((.*)\)", chu_mplis)
    return bool(m) and khop_chu(m.group(1), loai_dat)


class DatNongNghiepPage(LuongPage):
    # ----- A. Tiếp nhận -----
    def tiep_nhan(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Xã của thửa (cột Địa chỉ) → quy trình 1.012765 → Tìm thửa đất (đối chiếu diện tích) → "Cập nhật địa chỉ tài sản": Đồng ý.
        MPLIS tự điền người nộp là chủ GCN cũ; tool chờ xong rồi gõ đè tên, số giấy tờ, địa chỉ công ty cột R, T, U (người dùng chốt 22/12/2026)."""
        self._tiep_nhan_chung(ctx["xa"])
        thua = SimpleNamespace(so_thua=to_int(d.gia_tri["so_thua"]), so_to=to_int(d.gia_tri["so_to"]),
                               dien_tich=to_decimal(d.gia_tri.get("dien_tich")))
        self.tn._chon_thua(SimpleNamespace(thua=thua))
        hop = self._hien("hop").filter(has_text=self.L.data["tiep_nhan"]["chu_cap_nhat_dia_chi"])
        try:
            hop.wait_for(timeout=5000)
            self._el("hop_dong_y", hop).click()
            expect(hop).to_have_count(0)
            self._cho()
        except PwTimeout:
            pass
        self.tn._khong_co_hop("chọn thửa")
        if not self.tn._el("o_ten_nop").input_value().strip():  # MPLIS điền người nộp sau khi chọn thửa, không cùng lúc
            try:
                expect(self.tn._el("o_ten_nop")).not_to_have_value("")
            except AssertionError:
                raise RuntimeError("MPLIS không tự điền người nộp sau khi chọn thửa") from None
        for o, cot in (("o_ten_nop", "ben_mua_ten"), ("o_giay_nop", "ben_mua_so_giay_to"), ("o_dia_chi_nop", "ben_mua_dia_chi")):
            self.tn._el(o).fill(d.chu(cot))
            expect(self.tn._el(o)).to_have_value(d.chu(cot))

    def chon_gcn(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Hộp "Chọn giấy chứng nhận thực hiện biến động": tích GCN có số phát hành ghi trong cột L → Chọn."""
        self.tn.chon_gcn(so_phat_hanh_trong(d.gia_tri.get("gcn_cu")))

    # ----- B. Quy trình xử lý -----
    def cap_nhat_thanh_phan(self, d: DongLuong, ctx: dict[str, str]) -> None:
        self._mo_tv("lk_thanh_phan")
        self._bam(self._lh("nut_cap_nhat_thanh_phan", self._wiz()), "tb_thanh_phan")

    def chuyen_quyen_buoc_1(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Chuyển quyền trọn giấy, Bước 1: Danh sách chủ sử dụng → Tìm → Tổ chức → Tra cứu tổ chức theo tên (cột R),
        chọn dòng khớp số giấy tờ (cột T) → Chọn; Kiểu chuyển quyền = "Chuyển nhượng quyền sử dụng đất" → Bước sau.
        (Không dùng "Thêm → Tổ chức": nút đó mở hộp tạo tổ chức mới.)"""
        self._mo_tv("lk_chuyen_quyen_mot_phan" if _mot_phan(ctx) else "lk_chuyen_quyen")
        w = self._wiz()
        self._lh("nut_tim_chu", w).click()
        self._muc(self.hs["loai_chu_moi"])
        m = self._thay("modal_to_chuc")
        ten, so_giay_to = d.chu("ben_mua_ten"), d.chu("ben_mua_so_giay_to")
        self._dien("tc_o_tim", m, ten)
        self._lh("tc_nut_tim", m).click()
        self._cho()
        dong = self._dong_bang(self._lh("tc_bang", m))
        expect(dong.filter(has_text=ten).first).to_be_visible(timeout=30_000)  # bảng cũ (lần tìm trước) không có tên này
        doc = "rs => rs.map(r => [...r.cells].map(c => c.innerText.trim()))"
        cfg = self.L.data["luong"]
        i = chon_to_chuc(dong.evaluate_all(doc), ten, so_giay_to, cfg["tc_cot_ten"], cfg["tc_cot_so_giay_to"])
        dong.nth(i).click()
        # bảng có thể vẽ lại sau khi bấm: đọc lại dòng đang chọn rồi mới bấm Chọn
        expect(dong.nth(i)).to_have_class(re.compile(r"\bselected\b"))
        da_chon = dong.evaluate_all("rs => rs.filter(r => r.classList.contains('selected')).map(r => [...r.cells].map(c => c.innerText.trim()))")

        if len(da_chon) != 1:
            raise RuntimeError(f"Bảng tra cứu tổ chức có {len(da_chon)} dòng đang chọn, cần đúng một")
        chon_to_chuc(da_chon, ten, so_giay_to, cfg["tc_cot_ten"], cfg["tc_cot_so_giay_to"])  # lệch tên/số giấy tờ thì dừng
        self._lh("nut_chon_to_chuc", m).click()

        expect(m).to_be_hidden()
        self._cho()
        self._khong_co_hop("chọn tổ chức")
        if _mot_phan(ctx):
            self._chon_thua_chuyen(d)
        self._chon("kieu_chuyen_quyen", w, self.hs["kieu_chuyen_quyen"])
        self._sau(2)

    def _chon_thua_chuyen(self, d: DongLuong) -> None:
        """Một phần giấy, Bước 1: trong cây GCN chỉ tích các thửa có trong Excel (video: chỉ 824, không 722), rồi đối chiếu
        "Danh sách tài sản chuyển quyền". Không biết lúc mở cây đã tích sẵn thửa nào nên đọc trạng thái từng nút."""
        w = self._wiz()
        can = {(t.so_to, t.so_thua) for t in d.thua}
        nut = self._l("cay_gcn_thua", self._lh("khung_gcn_chuyen_quyen", w))
        expect(nut.first).to_be_visible(timeout=60_000)  # cây tự nạp sau khi mở tác vụ
        da_chon = "a => a.classList.contains('jstree-clicked') || a.classList.contains('jstree-checked')" \
                  " || a.parentElement.getAttribute('aria-selected') === 'true'"
        for i in range(nut.count()):
            tt = thua_trong_chu(nut.nth(i).inner_text())
            if tt is not None and (tt in can) != nut.nth(i).evaluate(da_chon):
                nut.nth(i).click()
                self._cho()
        ts = self._l("cay_gcn_thua", self._lh("khung_ts_chuyen_quyen", w))
        try:
            expect(ts).to_have_count(len(can))
        except AssertionError:
            pass  # báo đúng danh sách ở dưới
        co = {thua_trong_chu(t) for t in ts.all_inner_texts()} - {None}
        if co != can:
            ds = lambda x: ", ".join(f"{so}({to})" for to, so in sorted(x)) or "trống"  # noqa: E731
            raise RuntimeError(f"Danh sách tài sản chuyển quyền có {ds(co)}, Excel cần {ds(can)}")

    def chuyen_quyen_buoc_2(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Bước 2: tích "In xác nhận", bỏ tích "In xác nhận thu hồi giấy chứng nhận" như video → Bước sau."""
        w = self._wiz()
        self._tick("in_xac_nhan", w, True)
        self._tick("in_thu_hoi", w, False)
        self._sau(3)

    def chuyen_quyen_buoc_3(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Trọn giấy: video không sửa gì. Một phần giấy: có 2 đơn (chủ cũ + thửa còn lại; công ty + thửa chuyển): chọn đơn của
        công ty → "Lưu thông tin đăng ký" → hộp "CẢNH BÁO TÀI SẢN ĐÃ ĐƯỢC ĐĂNG KÝ TRONG ĐƠN KHÁC" → TIẾP TỤC (video 23/12/2026)."""
        if _mot_phan(ctx):
            self._luu_don_ben_nhan(d)
        self._sau(4)

    def _luu_don_ben_nhan(self, d: DongLuong) -> None:
        w = self._wiz()
        bang = self._lh("khung_don_dang_ky", w)
        dong = self._dong_bang(bang)
        expect(dong.first).to_be_visible()
        ten, can = d.chu("ben_mua_ten"), {(t.so_to, t.so_thua) for t in d.thua}
        chu_o = self._lh("cay_don_chu", w)

        def doc() -> tuple[str, set[tuple[int, int] | None]]:
            return (" ".join(chu_o.all_inner_texts()),
                    {thua_trong_chu(t) for t in self._l("cay_gcn_thua", self._lh("cay_don_tai_san", w)).all_inner_texts()} - {None})

        def bam(i: int) -> None:
            """Khung chủ/tài sản có thể nạp sau khi dòng đã đổi màu (không lớp chờ): chờ chữ khung đổi khỏi đơn trước."""
            truoc = chu_o.all_inner_texts()
            dong.nth(i).click()
            expect(dong.nth(i)).to_have_class(re.compile(r"\bselected\b"))
            self._cho()
            try:
                expect(chu_o).not_to_have_text(truoc, timeout=10_000)
            except AssertionError:
                pass  # hai đơn cùng chữ chủ: kiểm lại ở dưới trước khi lưu

        khop = []
        for i in range(dong.count()):  # bảng đơn chỉ có mã, STT, đại diện: bấm từng đơn rồi đọc chủ và tài sản bên dưới
            bam(i)
            chu, ts = doc()
            if _gon(ten) in _gon(chu) and ts == can:
                khop.append(i)
        if len(khop) != 1:
            raise RuntimeError(f"Bước 3 có {len(khop)} đơn đăng ký của '{ten}' đúng các thửa trong Excel, cần đúng một")
        if "selected" not in (dong.nth(khop[0]).get_attribute("class") or ""):
            bam(khop[0])
        try:  # đọc lại đơn đang chọn ngay trước khi lưu: khung nạp trễ thì lần đọc trên có thể là của đơn khác
            expect(chu_o).to_contain_text(ten.strip(), timeout=10_000)
        except AssertionError:
            pass
        chu, ts = doc()
        if not (_gon(ten) in _gon(chu) and ts == can):
            raise RuntimeError(f"Bước 3: đơn đang chọn không còn là đơn của '{ten}' với các thửa trong Excel, không lưu")
        tb = self._l("tb_luu_dang_ky").filter(visible=True)
        canh_bao = self._hien("hop").filter(has_text=self.L.data["luong"]["chu_canh_bao_don_khac"])
        self._khong_co_hop("trước Lưu thông tin đăng ký")
        self._o("nut_luu_dang_ky", w).click()
        expect(tb.or_(self._hien("hop")).first).to_be_visible(timeout=90_000)
        if canh_bao.count():
            self._lh("hop_tiep_tuc", canh_bao).click()
            expect(canh_bao).to_have_count(0)
            expect(tb.or_(self._hien("hop")).first).to_be_visible(timeout=90_000)
        self._khong_co_hop("lưu thông tin đăng ký")  # hộp khác (vd trùng số thứ tự hồ sơ) thì dừng, ghi nguyên văn
        self._cho()

    def hoan_tat_chuyen_quyen(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Bước 4 → Hoàn tất (không có hộp xác nhận); chờ MPLIS ghi nhận tác vụ đã xử lý như luồng cũ."""
        self._khong_co_hop("trước Hoàn tất")
        with self.page.expect_response(lambda r: r.url.split("?")[0].endswith("/DangKyAjax/UpdateTacVuDaXuLy"), timeout=120_000) as ri:
            self._lh("nut_hoan_tat_bd", self._wiz()).click()
        if not ri.value.json().get("success"):
            raise RuntimeError("MPLIS không hoàn tất được chuyển quyền")
        self._cho()

    # ----- C. Phiếu chuyển thuế -----
    def nguoi_mua(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Người mua (công ty) đã có sẵn nhưng thiếu giấy tờ: Chỉnh sửa → Loại giấy tờ (S), Số giấy tờ và MST (T), Địa chỉ (U).
        Một phần giấy: phiếu sinh người mua là các chủ cũ → Xóa hết, Thêm công ty (Loại đối tượng biến động để trống như phiếu
        người dùng làm 23/12/2026). Chạy lại: dòng công ty đã có thì giữ và Chỉnh sửa như trọn giấy."""
        self._tab("tab_pc_chu")
        k = self._lh("khung_nguoi_mua", self._pc())
        if _mot_phan(ctx):
            xoa, them = chenh_lech([self._o_bang(r)[0] for r in self._dong_bang(k).all()], [d.chu("ben_mua_ten")])
            for i in reversed(xoa):
                self._xoa_dong(k, i, "người mua")
            if them:
                self._lh("nut_them", k).click()
                m = self._thay("modal_nguoi_mua")
                self._sua_nguoi(m, d.chu("ben_mua_ten"), d.chu("ben_mua_loai_giay_to"), d.chu("ben_mua_so_giay_to"), d.chu("ben_mua_dia_chi"))
                self._luu_them(m, k, "người mua")
                return
        dong = self._mot_dong(k, "người mua")
        ten = self._o_bang(dong)[0]
        if not khop_chu(ten, d.chu("ben_mua_ten")):
            raise RuntimeError(f"Người mua trên phiếu ('{ten}') khác cột R ('{d.chu('ben_mua_ten')}')")
        dong.click()
        self._lh("nut_chinh_sua", k).click()
        m = self._thay("modal_nguoi_mua")
        self._sua_nguoi(m, None, d.chu("ben_mua_loai_giay_to"), d.chu("ben_mua_so_giay_to"), d.chu("ben_mua_dia_chi"))
        self._cap_nhat(m, "tb_nguoi_mua")

    def nguoi_ban(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Người bán MPLIS lấy sẵn từ GCN cũ (video không Thêm người bán): mỗi người Chỉnh sửa → Cập nhật không sửa như video.
        Tên được phép khác cột B (người dùng chốt 02/12/2026): giữ tên MPLIS, không đối chiếu."""
        self._tab("tab_pc_chu")
        k = self._lh("khung_nguoi_ban", self._pc())
        dong = self._dong_bang(k)
        expect(dong.first).to_be_visible()
        for i in range(dong.count()):
            self._dong_bang(k).nth(i).click()
            self._lh("nut_chinh_sua", k).click()
            m = self._thay("modal_nguoi_ban")
            self._dvhc_2_cap(m)  # một phần giấy: Thêm người mua vừa để hộp ở 3 cấp
            self._cap_nhat(m, "tb_nguoi_ban")

    def thua_dat(self, d: DongLuong, ctx: dict[str, str]) -> None:
        if _mot_phan(ctx):
            self._thua_mot_phan(d, ctx)
            return
        self._thua_dat(d, None, None)  # video không chọn Vị trí, không nhập hệ số

    # ----- một phần giấy: bảng thửa / mục đích / vị trí sinh ra là thửa còn lại → xóa, thêm thửa trong Excel -----
    def _xoa_dong(self, k: Locator, i: int, mo_ta: str) -> None:
        """Chọn dòng → Xóa → "Bạn có thật sự muốn xóa … đang chọn không?" → Đồng ý (video)."""
        n = self._dong_bang(k).count()
        self._dong_bang(k).nth(i).click()
        self._lh("nut_xoa", k).click()
        hoi = self._hien("hop").filter(has_text=re.compile(r"muốn\s+x", re.IGNORECASE))
        expect(hoi).to_be_visible()
        self._el("hop_dong_y", hoi).click()
        expect(hoi).to_have_count(0)
        self._cho()
        self._khong_co_hop(f"xóa {mo_ta}")
        expect(self._dong_bang(k)).to_have_count(n - 1, timeout=30_000)

    def _luu_them(self, m: Locator, k: Locator, mo_ta: str) -> None:
        """Cập nhật ở hộp Thêm: chờ hộp đóng hoặc MPLIS hiện hộp thông báo (báo nguyên văn), rồi bảng có thêm một dòng.
        Chữ thông báo sau Thêm chưa thấy rõ trong video nên không chờ theo chữ."""
        n = self._dong_bang(k).count()
        self._khong_co_hop(f"trước khi thêm {mo_ta}")
        self._lh("nut_cap_nhat", m).click()
        expect(self._hien("hop").or_(m.filter(visible=True))).not_to_have_count(1, timeout=90_000)  # 1 = hộp Thêm vẫn mở, chưa trả lời
        self._khong_co_hop(f"thêm {mo_ta}")
        expect(m).to_be_hidden()
        self._cho()
        expect(self._dong_bang(k)).to_have_count(n + 1, timeout=30_000)

    def _chon_dong_thua(self, khung: str, t: ThuaExcel) -> None:
        """Chọn dòng của thửa trước khi Thêm mục đích / vị trí (MPLIS gắn dòng mới vào thửa đang chọn khi có nhiều thửa)."""
        k = self._lh(khung, self._pc())
        cot_thua, cot_to = (self.L.data["luong"]["thua_cot_so_thua"], self.L.data["luong"]["thua_cot_so_to"]) if khung == "khung_thua" else (0, 1)
        dong = self._dong_bang(k)
        for i in range(dong.count() - 1, -1, -1):
            o = self._o_bang(dong.nth(i))
            if (to_int(o[cot_to]), to_int(o[cot_thua])) == (t.so_to, t.so_thua):
                dong.nth(i).click()
                return
        raise RuntimeError(f"Không thấy dòng thửa {t.so_thua}({t.so_to}) trong bảng {khung} để gắn dòng mới, không Thêm")

    def _thua_mot_phan(self, d: DongLuong, ctx: dict[str, str]) -> None:
        self._tab("tab_pc_thua")
        pc, cfg = self._pc(), self.L.data["luong"]
        k = self._lh("khung_thua", pc)
        tren = [_khoa(to_int(o[cfg["thua_cot_so_to"]]), to_int(o[cfg["thua_cot_so_thua"]]))
                for o in (self._o_bang(r) for r in self._dong_bang(k).all())]
        xoa, them = chenh_lech(tren, [_khoa(t.so_to, t.so_thua) for t in d.thua], khop=str.__eq__)
        for i in reversed(xoa):  # xóa thửa thì MPLIS xóa luôn mục đích, vị trí của thửa (video)
            self._xoa_dong(k, i, "thửa đất")
        for t in (t for t in d.thua if _khoa(t.so_to, t.so_thua) in them):
            self._lh("nut_them", k).click()
            m = self._thay("modal_thua")
            self._dien("thua_so_thua", m, str(t.so_thua))
            self._dien("thua_so_to", m, str(t.so_to))
            self._go("thua_dien_tich", m, format(t.dien_tich, "f") if t.dien_tich is not None else "")
            self._dien("thua_dia_chi", m, d.chu("dia_chi_ben_chuyen"))  # cột C (người dùng chốt 23/12/2026)
            self._chon("thua_xa", m, ctx["xa"], khop=khop_xa_thua, ma=self.dm.anh_xa("xa", ctx["xa"]) if self.dm else None)
            self._luu_them(m, k, "thửa đất")
        tren = sorted(_khoa(to_int(o[cfg["thua_cot_so_to"]]), to_int(o[cfg["thua_cot_so_thua"]]))
                      for o in (self._o_bang(r) for r in self._dong_bang(k).all()))
        if tren != sorted(_khoa(t.so_to, t.so_thua) for t in d.thua):  # xóa nhầm dòng / đọc sai cột thì dừng ở đây
            raise RuntimeError(f"Bảng thửa trên phiếu là {', '.join(tren) or 'trống'}, Excel cần "
                               f"{', '.join(_khoa(t.so_to, t.so_thua) for t in d.thua)}")
        # ponytail: thửa đã có mục đích / vị trí (chạy lại sau lỗi) thì giữ nguyên, chỉ thêm phần thiếu.
        for t in d.thua:
            for khung, hop, mo_ta, dien in (("khung_mdsd", "modal_mdsd", "mục đích sử dụng", self._dien_mdsd),
                                            ("khung_vi_tri", "modal_vi_tri", "vị trí", self._dien_vi_tri)):
                kk = self._lh(khung, pc)
                if any((to_int(o[1]), to_int(o[0])) == (t.so_to, t.so_thua) for o in (self._o_bang(r) for r in self._dong_bang(kk).all())):
                    continue
                self._chon_dong_thua("khung_mdsd" if khung == "khung_vi_tri" else "khung_thua", t)
                self._lh("nut_them", kk).click()
                m = self._thay(hop)
                dien(m, d, t)
                self._luu_them(m, kk, mo_ta)

    def _dien_mdsd(self, m: Locator, d: DongLuong, t: ThuaExcel) -> None:
        """Đường (V), Đoạn đường (W), Mục đích theo Loại đất của thửa ('Đất chuyên trồng lúa' → 'LUC (Đất chuyên trồng lúa)').
        Diện tích MPLIS tự điền theo thửa (video)."""
        self._chon("mdsd_duong", m, d.chu("duong"))
        self._chon("mdsd_doan_duong", m, d.chu("doan_duong"))
        self._chon("mdsd_muc_dich", m, t.loai_dat or d.chu("loai_dat"), khop=khop_loai_dat)

    def _dien_vi_tri(self, m: Locator, d: DongLuong, t: ThuaExcel) -> None:
        self._go("vt_gia_dat", m, chu_so(d.gia_tri.get("gia_dat")))  # Mục đích hiện tại MPLIS tự điền (video)
