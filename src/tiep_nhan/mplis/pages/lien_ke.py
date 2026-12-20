"""Luồng 2 — Nhà ở liền kề, lần 2 "Chuyển thuế" trên hồ sơ lần 1 đã tạo, theo video "Screen Recording 2026-12-15 095055.mp4".
Thứ tự bước: config/luong/lien_ke.toml. Lập phiếu, tab Phiếu chuyển, Thửa đất, Cập nhật phiếu dùng chung LuongPage."""
from __future__ import annotations

from pathlib import Path

from ...domain.luong import DongLuong
from .luong import LuongPage, khop_chu

THU_MUC_PHIEU = Path.home() / "Downloads" / "Phieu chuyen thue"  # nơi lưu phiếu chuyển Word, tên file bắt đầu bằng số biên nhận


class LienKePage(LuongPage):
    def nguoi_ban(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Người bán (chủ đầu tư) MPLIS lấy sẵn: chọn dòng duy nhất → Chỉnh sửa → Loại giấy tờ (AK), Số giấy tờ (AL) → Cập nhật.
        Tên trên phiếu phải khớp cột AJ nếu cột có ghi."""
        self._tab("tab_pc_chu")
        k = self._lh("khung_nguoi_ban", self._pc())
        dong = self._mot_dong(k, "người bán")
        ten = d.chu("ben_ban_ten")
        if ten and not any(khop_chu(o, ten) for o in self._o_bang(dong)):
            raise RuntimeError(f"Người bán trên phiếu ('{' | '.join(self._o_bang(dong))}') khác cột Tên chủ đầu tư ('{ten}')")
        dong.click()
        self._lh("nut_chinh_sua", k).click()
        m = self._thay("modal_nguoi_ban")
        self._chon("ng_loai_giay_to", m, d.chu("ben_ban_loai_giay_to"))
        self._dien("ng_so_giay_to", m, d.chu("ben_ban_so_giay_to"))
        self._cap_nhat(m, "tb_nguoi_ban")

    def thua_dat(self, d: DongLuong, ctx: dict[str, str]) -> None:
        self._thua_dat(d, d.chu("vi_tri") or None, d.chu("he_so") or None, cap_nhat_thua=False)  # video không mở dòng thửa

    def nha(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Tab Nhà → Sửa: Cấp nhà, Loại nhà, Nguồn gốc nhà → Cập nhật. Diện tích, số tầng có sẵn như video."""
        self._tab("tab_pc_nha")
        m = self._sua("khung_nha", "nut_sua", "modal_nha", "nhà")
        self._chon("nha_cap", m, d.chu("cap_nha"))
        loai = d.chu("loai_nha")
        self._chon("nha_loai", m, loai, tim=loai.split(",")[0].strip())  # chữ dài, Excel và MPLIS có thể khác khoảng trắng sau dấu phẩy
        if d.chu("nguon_goc_nha"):
            self._chon("nha_nguon_goc", m, d.chu("nguon_goc_nha"))
        self._cap_nhat(m, "tb_nha")

    def xuat_phieu_word(self, d: DongLuong, ctx: dict[str, str]) -> None:
        """Cuối video: Xem PC → tích "Hiển thị người ký là phó giám đốc" → Xuất phiếu chuyển Word. Chỉ tải file, không ghi gì
        lên MPLIS. File lưu ở THU_MUC_PHIEU, tên bắt đầu bằng số biên nhận."""
        self._lh("pc_nut_xem", self._pc()).click()
        m = self._thay("modal_xem_pc")
        self._lh("xem_pc_pho_gd", m).check()
        self._lh("xem_pc_template_word", m).check()  # MPLIS mặc định đã tích; bỏ tích thì nút Xuất không tải file Word
        THU_MUC_PHIEU.mkdir(parents=True, exist_ok=True)
        with self.page.expect_download(timeout=120_000) as tai:
            self._lh("nut_xuat_word", m).click()
        tai.value.save_as(THU_MUC_PHIEU / f"{ctx.get('ma_ho_so') or d.chu('ma_ho_so')}_{tai.value.suggested_filename}")
