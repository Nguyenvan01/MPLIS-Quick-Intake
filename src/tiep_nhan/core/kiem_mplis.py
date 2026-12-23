"""Kiểm trên MPLIS cho cả một file của luồng mới: tra MPLIS (chỉ đọc) từng dòng, so khớp, ghi <file>_da_kiem.xlsx.

Không ghi gì lên MPLIS, không sửa file gốc. Một dòng tra lỗi thì dòng đó CẦN XEM, các dòng khác vẫn kiểm; hết phiên đăng nhập
thì dừng cả lượt, không ghi file nửa vời. Chỉ biết LuongPort, không biết Playwright.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from ..domain.kiem_mplis import KetQuaKiem, doi_chieu
from ..domain.luong import DongLuong, loai_chuyen_quyen
from ..infra.excel_kiem import ghi_file_kiem
from ..infra.logging import che_so_trong_chu
from ..mplis.port import HetPhien, KhongDungApi, LuongPort
from .batch import LoLuong
from .loi import ly_do_loi
from .state import StateStore, TrangThai

TEN_LOAI = {"tron_giay": "Trọn giấy", "mot_phan_giay": "Một phần giấy"}
NHOM = (("Khớp", "khớp"), ("Đã sửa", "đã sửa"), ("CẦN XEM", "cần xem"), ("Đã chạy", "đã chạy"), ("Đang dở", "đã chạy"))


def kiem_lo(lo: LoLuong, port: LuongPort, store: StateStore, tien_do: Callable[[int, int], None] = lambda i, n: None,
            should_stop: Callable[[], bool] = lambda: False) -> tuple[Path, Counter[str]]:
    cfg = lo.cfg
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
                ly_do = che_so_trong_chu(ly_do_loi(e))[:150]
                kq = KetQuaKiem(d.excel_row, f"CẦN XEM: không tra được MPLIS ({ly_do})")
            else:
                kq = doi_chieu(cfg, d, m)
                if cfg.hang_so.get("tac_vu_mot_phan") and not kq.trang_thai.startswith("CẦN XEM"):
                    kq = _ghi_loai(port, cfg.xa(d), d, kq)
        ket_qua.append(kq)
        tien_do(i, len(lo.dong))

    dem: Counter[str] = Counter(next(ten for dau, ten in NHOM if kq.trang_thai.startswith(dau)) for kq in ket_qua)
    if bi_chan:
        dem["bị chặn"] = len(bi_chan)
    return ghi_file_kiem(lo.file, cfg, ket_qua, bi_chan), dem


def _ghi_loai(port: LuongPort, xa: str, d: DongLuong, kq: KetQuaKiem) -> KetQuaKiem:
    """Đất NN: nối "· Trọn giấy" / "· Một phần giấy" như khi chạy; không xác định được thì CẦN XEM và
    không sửa gì (như doi_chieu: lệch lớn thì không sửa cả lệch nhỏ)."""
    if "dien_tich" in kq.sua and d.thua:  # diện tích lệch nhỏ đã sửa theo MPLIS: xác định loại theo số sau sửa
        d = replace(d, thua=(replace(d.thua[0], dien_tich=Decimal(str(kq.sua["dien_tich"][1]))), *d.thua[1:]))
    try:
        loai = loai_chuyen_quyen(d.thua, port.thua_cua_gcn(xa, d))
    except (HetPhien, KhongDungApi):
        raise
    except Exception as e:  # noqa: BLE001 — ValueError của loai_chuyen_quyen hoặc lỗi đọc GCN: dòng này CẦN XEM
        ly_do = str(e) if isinstance(e, ValueError) else ly_do_loi(e)
        return KetQuaKiem(kq.excel_row, "CẦN XEM: " + che_so_trong_chu(ly_do)[:150], {})
    return KetQuaKiem(kq.excel_row, f"{kq.trang_thai} · {TEN_LOAI[loai]}", kq.sua)
