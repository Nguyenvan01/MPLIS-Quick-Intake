"""Bước 4 – Chuyển thuế chạy riêng trên hồ sơ đã tạo ở bước 3. Trạng thái bước 4 giữ ở khóa THUE + khóa hồ sơ."""
from __future__ import annotations

from ..domain.luong import BUOC_THUE, CauHinhLuong
from .luong_runner import buoc_lam_tiep, chua_luu_phieu, ten_buoc
from .state import StateStore, TrangThai

THUE = "thue|"


def da_chuyen_thue(cfg: CauHinhLuong, store: StateStore, key: str) -> bool:
    """Kể cả hồ sơ do bản 0.6.7 trở về trước làm luôn phần thuế trong Chạy thật (Chung cư, Đất nông nghiệp)."""
    bg = store.get(key)
    return store.get(THUE + key).trang_thai.ket_thuc or (
        bg.trang_thai is TrangThai.THANH_CONG and bg.ghi_chu == f"Xong đến bước {ten_buoc(cfg.buoc[-1])}")


def can_chuyen_thue(cfg: CauHinhLuong, store: StateStore, key: str) -> bool:
    """Hồ sơ "Đã tạo", tool biết địa chỉ trên MPLIS và chưa chuyển thuế, kể cả lần trước dừng khi chưa lưu phiếu.
    Đã bấm Cập nhật phiếu chuyển mà lỗi thì không: người dùng xem trên MPLIS."""
    bg = store.get(key)
    if not (bg.ma_ho_so and bg.duong_dan) or da_chuyen_thue(cfg, store, key):
        return False
    bt = store.get(THUE + key)
    if bt.trang_thai not in (TrangThai.CHO, TrangThai.LOI) and not chua_luu_phieu(cfg, bt):
        return False
    if bg.trang_thai is TrangThai.THANH_CONG:
        return True
    i = None if bg.trang_thai in (TrangThai.CHO, TrangThai.LOI) else buoc_lam_tiep(cfg, bg)  # bản cũ dừng ngay lúc lập phiếu
    return i is not None and cfg.buoc[i] == BUOC_THUE
