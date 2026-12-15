"""Luồng 1 — Chung cư, theo video "thủ tục làm Chung cư.mp4". Thứ tự bước: config/luong/chung_cu.toml."""
from __future__ import annotations

import re
from types import SimpleNamespace

from playwright.sync_api import expect

from ...domain.chuan_hoa import chuan_ma_phat_hanh
from ...domain.luong import DongLuong
from .luong import LuongPage, co_tu


class ChungCuPage(LuongPage):
    # ----- A. Tiếp nhận -----
    def tiep_nhan(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Phường Mỹ Hào → quy trình 1.012787 (dưới 30 hồ sơ) → gõ Mã căn hộ vào ô Người nộp hồ sơ
        (người dùng chọn 15/12/2026, thay "lhp" của video). Không thêm thửa đất."""
        self._tiep_nhan_chung(ctx["xa"])
        o = self.tn._el("o_ten_nop")
        o.fill(d.chu("ma_can_ho"))
        expect(o).to_have_value(d.chu("ma_can_ho"))
        self.tn._khong_co_hop("điền người nộp")

    # ----- B. Nhập đăng ký -----
    def nhap_chu_su_dung(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Quy trình xử lý → "Nhập đăng ký" → Chủ sử dụng → Thêm → Vợ chồng (hai người) hoặc Cá nhân (một người);
        hộp "Giấy tờ tùy thân đã tồn tại" thì Đồng ý."""
        if not d.nguoi_nhan:
            raise ValueError("Dòng không có người nhận chuyển nhượng")
        self._mo_tv("lk_nhap_dang_ky")
        self._them_chu(d.nguoi_nhan)

    def nhap_can_ho(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Tài sản → Thêm → Căn hộ: Thuộc chung cư (Tòa), Tên căn hộ, Số hiệu căn hộ, Diện tích sàn, Diện tích sử dụng,
        tích "In theo tên căn hộ" → Lưu."""
        self._o("nut_them_ts", self._wiz()).click()
        self._muc(self.hs["loai_tai_san"])
        m = self._thay("modal_can_ho")
        self._chon("can_ho_toa", m, d.chu("toa"), khop=co_tu)
        self._dien("can_ho_ten", m, d.chu("ten_can_ho"))
        self._dien("can_ho_so_hieu", m, d.chu("ma_can_ho"))
        self._go("can_ho_dt_san", m, d.chu("dt_san_can_ho"))
        self._go("can_ho_dt_su_dung", m, d.chu("dt_su_dung_can_ho"))
        self._tick("can_ho_in_theo_ten", m, True)
        self._lh("nut_luu_can_ho", m).click()
        expect(m).to_be_hidden()
        self._cho()
        self._khong_co_hop("lưu căn hộ")

    def luu_dang_ky(self, d: DongLuong, ctx: dict[str, str]) -> None:
        self._bam(self._o("nut_luu_dang_ky", self._wiz()), "tb_luu_dang_ky")

    def them_gcn(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Tab Giấy chứng nhận → Thêm: tích cây chủ sử dụng và căn hộ, VPĐK cấp, Số phát hành (cột Mã phát hành),
        Người ký (Cài đặt) → Lưu. MPLIS báo trùng số thì hỏi số mới như luồng cũ."""
        self._them_gcn(SimpleNamespace(thua=SimpleNamespace(ma_phat_hanh=chuan_ma_phat_hanh(d.chu("ma_phat_hanh")),
                                                           so_to=d.chu("so_to"), so_thua=d.chu("so_thua"))), mo_ta=f"căn {d.chu('ma_can_ho')}")

    def hoan_tat_dang_ky(self, d: DongLuong, ctx: dict[str, str]) -> None:
        self._bam(self._lh("nut_hoan_tat_dk", self._wiz()), "tb_hoan_tat_dang_ky")

    # ----- C. Phiếu chuyển thuế -----
    def nguoi_ban(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Người mua đã có sẵn. Thêm người bán: Họ tên, Loại giấy tờ, Số giấy tờ, Mã số thuế, Địa chỉ (cột AC–AF)."""
        self._tab("tab_pc_chu")
        k = self._lh("khung_nguoi_ban", self._pc())
        self._lh("nut_them_nguoi_ban", k).click()
        m = self._thay("modal_nguoi_ban")
        self._sua_nguoi(m, d.chu("ben_ban_ten"), d.chu("ben_ban_loai_giay_to"), d.chu("ben_ban_so_giay_to"), d.chu("ben_ban_dia_chi"))
        self._cap_nhat(m, "tb_nguoi_ban")

    def thua_dat(self, d: DongLuong, ctx: dict[str, str]) -> None:
        self._thua_dat(d, self.hs.get("vi_tri"), d.chu("he_so") or None)

    def nha(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Tab Nhà, Miễn giảm → Sửa: Cấp nhà, Loại nhà, Năm hoàn công, Diện tích xây dựng, Diện tích sàn và Diện tích
        sở hữu riêng (cùng cột AJ). Số nhà, số tầng có sẵn."""
        self._tab("tab_pc_nha")
        m = self._sua("khung_nha", "nut_sua", "modal_nha", "nhà")
        self._chon("nha_cap", m, d.chu("cap_nha"))
        loai = d.chu("loai_nha")
        self._chon("nha_loai", m, loai, tim=re.split(r"[<>=]", loai)[0].strip())  # Excel và MPLIS khác khoảng trắng quanh "<"
        self._go("nha_nam_hoan_cong", m, d.chu("nam_hoan_cong"))
        self._go("nha_dt_xay_dung", m, d.chu("dt_xay_dung"))
        self._go("nha_dt_san", m, d.chu("dt_san"))
        self._go("nha_dt_rieng", m, d.chu("dt_san"))
        self._cap_nhat(m, "tb_nha")
