"""Luồng 3 — Đất nông nghiệp trọn thửa, theo video "thủ tục chuyển nhượng đất nông nghiệp trọn thửa.mp4".
Thứ tự bước: config/luong/dat_nong_nghiep.toml."""
from __future__ import annotations

import re
from types import SimpleNamespace

from playwright.sync_api import TimeoutError as PwTimeout, expect

from ...domain.chuan_hoa import chuan_ten, to_decimal, to_int
from ...domain.luong import DongLuong, so_phat_hanh_trong, tach_nguoi
from .luong import LuongPage, chon_to_chuc, khop_chu


class DatNongNghiepPage(LuongPage):
    def _ben_chuyen(self, d: DongLuong) -> list[str]:
        return [n.ten for n in tach_nguoi(d.gia_tri.get("ben_chuyen"))]

    # ----- A. Tiếp nhận -----
    def tiep_nhan(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Xã Mễ Sở → quy trình 1.012765 → Tìm thửa đất (đối chiếu diện tích) → "Cập nhật địa chỉ tài sản": Đồng ý.
        MPLIS tự điền người nộp là chủ GCN cũ; tool chỉ kiểm người đó có trong cột B."""
        self._tiep_nhan_chung()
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
        o = self.tn._el("o_ten_nop")
        try:  # MPLIS điền người nộp sau khi chọn thửa, không cùng lúc
            expect(o).not_to_have_value("")
        except AssertionError:
            pass  # vẫn trống: báo lỗi người nộp bên dưới
        ten = o.input_value().strip()
        ds = self._ben_chuyen(d)
        if chuan_ten(ten) not in {chuan_ten(x) for x in ds}:
            raise RuntimeError(f"Người nộp MPLIS tự điền ('{ten}') không phải người chuyển nhượng ở cột B ({', '.join(ds)})")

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
        self._mo_tv("lk_chuyen_quyen")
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
        self._chon("kieu_chuyen_quyen", w, self.hs["kieu_chuyen_quyen"])
        self._sau(2)

    def chuyen_quyen_buoc_2(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Bước 2: tích "In xác nhận", bỏ tích "In xác nhận thu hồi giấy chứng nhận" như video → Bước sau."""
        w = self._wiz()
        self._tick("in_xac_nhan", w, True)
        self._tick("in_thu_hoi", w, False)
        self._sau(3)

    def chuyen_quyen_buoc_3(self, d: DongLuong, ctx: dict[str, str]) -> None:
        self._sau(4)  # video không sửa gì ở Bước 3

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
        """Người mua (công ty) đã có sẵn nhưng thiếu giấy tờ: Chỉnh sửa → Loại giấy tờ (S), Số giấy tờ và MST (T), Địa chỉ (U)."""
        self._tab("tab_pc_chu")
        k = self._lh("khung_nguoi_mua", self._pc())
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
        """Người bán MPLIS lấy sẵn từ GCN cũ (video không Thêm người bán): đối chiếu họ tên với cột B, rồi mỗi người
        Chỉnh sửa → Cập nhật không sửa như video."""
        self._tab("tab_pc_chu")
        k = self._lh("khung_nguoi_ban", self._pc())
        dong = self._dong_bang(k)
        expect(dong.first).to_be_visible()
        tren_mplis = [self._o_bang(dong.nth(i))[0] for i in range(dong.count())]
        excel = self._ben_chuyen(d)
        if sorted(map(chuan_ten, tren_mplis)) != sorted(map(chuan_ten, excel)):
            raise RuntimeError(f"Người bán trên phiếu ({', '.join(tren_mplis)}) khác cột B ({', '.join(excel)})")
        for i in range(len(tren_mplis)):
            self._dong_bang(k).nth(i).click()
            self._lh("nut_chinh_sua", k).click()
            self._cap_nhat(self._thay("modal_nguoi_ban"), "tb_nguoi_ban")

    def thua_dat(self, d: DongLuong, ctx: dict[str, str]) -> None:
        self._thua_dat(d, None, None)  # video không chọn Vị trí, không nhập hệ số
