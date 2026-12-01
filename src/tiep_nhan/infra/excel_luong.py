"""Đọc file Excel của một luồng theo config/luong/<mã>.toml: cột theo chữ cột, kiểm tiêu đề, làm sạch ô."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils import column_index_from_string

from .excel_in import ExcelFormatError, _merged_lookup, clean, norm


def lam_sach(v: Any) -> Any:
    """Bỏ xuống dòng, khoảng trắng thừa và ngoặc kép bao quanh ('"Tên \\n"' -> 'Tên'); số và ngày giữ nguyên."""
    v = clean(v)
    if isinstance(v, str):
        v = re.sub(r'^["“”\']+|["“”\']+$', "", v).strip() or None
    return v


def khop_tieu_de(o: Any, tieu_de: str) -> bool:
    """Ô tiêu đề khớp trọn chữ cấu hình, hoặc bắt đầu bằng chữ đó tại ranh giới từ ('Địa chỉ thường trú' khớp 'Địa chỉ';
    'Ghi chú Mã phát hành' không khớp 'Mã phát hành'). Bỏ '/', ':', '*' và khoảng trắng ở cuối ('CMND/ ' khớp 'CMND')."""
    o, t = (re.sub(r"[\s/:*]+$", "", norm(x)) for x in (o, tieu_de))
    return bool(t) and (o == t or (o.startswith(t) and not o[len(t)].isalnum()))


def doc_file(path: str | Path, sheet: str, so_dong_tieu_de: int, cot: dict[str, dict[str, str]]) -> tuple[list[tuple[int, dict[str, Any]]], list[str]]:
    """Trả (các dòng (số dòng Excel, {trường: giá trị}), lỗi tiêu đề BR-10). Dòng trống hết các cột khai báo bị bỏ qua."""
    wb = load_workbook(path, data_only=True)
    if sheet and sheet not in wb.sheetnames:
        raise ExcelFormatError(f"Không có sheet '{sheet}' (file có: {', '.join(wb.sheetnames)})")
    ws = wb[sheet] if sheet else wb.worksheets[0]
    gop = _merged_lookup(ws)

    def o(r: int, c: int) -> Any:
        return ws.cell(*gop.get((r, c), (r, c))).value

    vi_tri = {t: column_index_from_string(c["cot"]) for t, c in cot.items()}
    loi = []
    for t, c in cot.items():
        o_td = [o(r, vi_tri[t]) for r in range(1, so_dong_tieu_de + 1)]
        tieu_de = " ".join(norm(x) for x in o_td)
        if c.get("tieu_de") and not any(khop_tieu_de(x, c["tieu_de"]) for x in o_td):
            loi.append(f"Cột {c['cot']} phải là '{c['tieu_de']}' (trường {t}) nhưng tiêu đề là '{tieu_de.strip()}': "
                       f"sửa chữ cột trong config/luong")
    dong = []
    for r in range(so_dong_tieu_de + 1, ws.max_row + 1):
        v = {t: lam_sach(ws.cell(r, c).value) for t, c in vi_tri.items()}
        if any(x is not None for x in v.values()):
            dong.append((r, v))
    return dong, loi
