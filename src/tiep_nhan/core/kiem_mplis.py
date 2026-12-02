"""Kiểm trên MPLIS cho cả một file của luồng mới: tra MPLIS (chỉ đọc) từng dòng, so khớp, ghi <file>_da_kiem.xlsx.

Không ghi gì lên MPLIS, không sửa file gốc. Một dòng tra lỗi thì dòng đó CẦN XEM, các dòng khác vẫn kiểm; hết phiên đăng nhập
thì dừng cả lượt, không ghi file nửa vời. Chỉ biết LuongPort, không biết Playwright.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from ..domain.kiem_mplis import KetQuaKiem, doi_chieu
from ..domain.luong import so_chu
from ..infra.excel_kiem import ghi_file_kiem
from ..infra.logging import che_so_trong_chu
from ..mplis.port import HetPhien, KhongDungApi, LuongPort
from .batch import LoLuong
from .state import StateStore, TrangThai

NHOM = (("Khớp", "khớp"), ("Đã sửa", "đã sửa"), ("CẦN XEM", "cần xem"), ("Đã chạy", "đã chạy"), ("Đang dở", "đã chạy"))


def kiem_lo(lo: LoLuong, port: LuongPort, store: StateStore, tien_do: Callable[[int, int], None] = lambda i, n: None,
            should_stop: Callable[[], bool] = lambda: False) -> tuple[Path, Counter[str]]:
    cfg = lo.cfg
    phieu: dict[str, str] = {}
    if cfg.hang_so.get("ma_quy_trinh"):  # chung cư: Mã hồ sơ đã nằm trên phiếu chuyển của hồ sơ chưa trả (tra một lần cả file)
        phieu = port.ma_ho_so_da_lap_phieu(str(cfg.hang_so.get("xa", "")), str(cfg.hang_so["ma_quy_trinh"]))
    tot = {d.excel_row for d in lo.dong}
    bi_chan: dict[int, str] = {}
    for v in lo.van_de:
        if v.muc == "loi" and v.excel_row and v.excel_row not in tot:
            bi_chan[v.excel_row] = "; ".join(x for x in (bi_chan.get(v.excel_row), f"{v.ma}: {v.noi_dung}") if x)

    ket_qua: list[KetQuaKiem] = []
    for i, d in enumerate(lo.dong, 1):
        if should_stop():
            raise RuntimeError("Đã dừng, chưa ghi file")
        bg = store.get(d.key)
        hs = f"hồ sơ {bg.ma_ho_so}" if bg.ma_ho_so else "đã bấm Lưu, chưa có số biên nhận"
        if bg.trang_thai.ket_thuc:  # hồ sơ của chính tool: chống trùng sẽ báo "đã có hồ sơ", không tra
            kq = KetQuaKiem(d.excel_row, f"Đã chạy xong ({hs})")
        elif bg.trang_thai not in (TrangThai.CHO, TrangThai.LOI):
            kq = KetQuaKiem(d.excel_row, f"Đang dở trên MPLIS ({hs})")
        else:
            try:
                m = port.tra_mplis(cfg, d)
            except (HetPhien, KhongDungApi):  # hết phiên / tắt API: giống nhau cho mọi dòng, dừng cả lượt
                raise
            except Exception as e:  # noqa: BLE001 — một dòng tra lỗi không dừng cả file
                ly_do = che_so_trong_chu(f"{type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}")[:150]
                kq = KetQuaKiem(d.excel_row, f"CẦN XEM: không tra được MPLIS ({ly_do})")
            else:
                ma = so_chu(d.gia_tri.get("ma_ho_so")).strip()
                if ma in phieu:
                    m = replace(m, ho_so_mo=m.ho_so_mo + (f"phiếu của hồ sơ {phieu[ma]}",))
                kq = doi_chieu(cfg, d, m)
        ket_qua.append(kq)
        tien_do(i, len(lo.dong))

    dem: Counter[str] = Counter(next(ten for dau, ten in NHOM if kq.trang_thai.startswith(dau)) for kq in ket_qua)
    if bi_chan:
        dem["bị chặn"] = len(bi_chan)
    return ghi_file_kiem(lo.file, cfg, ket_qua, bi_chan), dem
