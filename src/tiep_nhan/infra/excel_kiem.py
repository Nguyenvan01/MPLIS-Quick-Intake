"""Ghi kết quả "Kiểm trên MPLIS" ra file <tên gốc>_da_kiem.xlsx cạnh file gốc; file gốc giữ nguyên."""
from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

from openpyxl import load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import column_index_from_string

from .logging import che_so_trong_chu

if TYPE_CHECKING:  # chỉ để chú thích kiểu: infra không phụ thuộc domain lúc chạy
    from ..domain.kiem_mplis import KetQuaKiem
    from ..domain.luong import CauHinhLuong

TIEU_DE = "Kiểm trên MPLIS"
VANG = PatternFill("solid", fgColor="FFF2CC")   # ô đã sửa theo MPLIS
DO = PatternFill("solid", fgColor="F8CBAD")     # dòng cần người xem


def file_kiem(goc: Path) -> Path:
    return goc.with_name(f"{goc.stem.removesuffix('_da_kiem')}_da_kiem.xlsx")


def co_the_ghi(f: Path) -> bool:
    """File kết quả ghi được không (đang mở trong Excel trên Windows thì bị khoá): kiểm trước khi tra MPLIS cả lượt."""
    try:
        if f.exists():
            with open(f, "r+b"):
                return True
        return os.access(f.parent, os.W_OK)
    except OSError:
        return False


def ghi_file_kiem(goc: Path, cfg: CauHinhLuong, ket_qua: list[KetQuaKiem], bi_chan: dict[int, str]) -> Path:
    dich = file_kiem(goc)
    wb = load_workbook(goc, data_only=True)  # công thức thành giá trị đã tính: openpyxl không ghi lại kết quả công thức
    ws = wb[cfg.sheet] if cfg.sheet else wb.worksheets[0]
    h = cfg.so_dong_tieu_de
    c = next((i for i in range(1, ws.max_column + 1) if ws.cell(h, i).value == TIEU_DE), ws.max_column + 1)
    ws.cell(h, c, TIEU_DE).font = Font(bold=True)
    trang_thai = {r: f"Bị chặn từ Excel: {ly_do}" for r, ly_do in bi_chan.items()}
    for kq in ket_qua:
        trang_thai[kq.excel_row] = kq.trang_thai
        for truong, (cu, moi) in kq.sua.items():
            o = ws.cell(kq.excel_row, column_index_from_string(cfg.cot[truong]["cot"]), moi)
            o.fill = VANG
            moi_gc = che_so_trong_chu(f"Cũ: {cu} · theo MPLIS")  # ghi chú không chép nguyên số giấy tờ
            o.comment = Comment(f"{o.comment.text}\n---\n{moi_gc}" if o.comment else moi_gc, TIEU_DE)
    for r, chu in trang_thai.items():
        o = ws.cell(r, c, chu)
        o.fill = DO if chu.startswith(("CẦN XEM", "Bị chặn")) else PatternFill()
    wb.save(dich)
    return dich
