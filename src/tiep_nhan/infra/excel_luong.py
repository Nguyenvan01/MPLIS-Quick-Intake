"""Đọc file Excel của một luồng theo config/luong/<mã>.toml: cột theo chữ cột, kiểm tiêu đề, làm sạch ô."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Font
from openpyxl.utils import column_index_from_string, get_column_letter

from .excel_in import _merged_lookup, clean, norm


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
    ws = wb[ten_sheet(wb.sheetnames, sheet)]
    vi_tri = {t: column_index_from_string(c["cot"]) for t, c in cot.items()}
    loi = _loi_tieu_de(ws, so_dong_tieu_de, cot)
    dong = []
    for r in range(so_dong_tieu_de + 1, ws.max_row + 1):
        v = {t: lam_sach(ws.cell(r, c).value) for t, c in vi_tri.items()}
        if any(x is not None for x in v.values()):
            dong.append((r, v))
    return dong, loi


def ten_sheet(ten_cac_sheet: list[str], sheet: str | None) -> str:
    """Sheet sẽ đọc: sheet chỉ định nếu có, không thì sheet đầu (file không có sheet cấu hình "Sheet1"; sai sheet thì BR-10)."""
    return sheet if sheet in ten_cac_sheet else ten_cac_sheet[0]


def _loi_tieu_de(ws: Any, so_dong_tieu_de: int, cot: dict[str, dict[str, str]]) -> list[str]:
    gop = _merged_lookup(ws)
    loi = []
    for t, c in cot.items():
        k = column_index_from_string(c["cot"])
        o_td = [ws.cell(*gop.get((r, k), (r, k))).value for r in range(1, so_dong_tieu_de + 1)]
        tieu_de = " ".join(norm(x) for x in o_td)
        if c.get("tieu_de") and not any(khop_tieu_de(x, c["tieu_de"]) for x in o_td):
            loi.append(f"Cột {c['cot']} phải là '{c['tieu_de']}' (trường {t}) nhưng tiêu đề là '{tieu_de.strip()}': "
                       f"sửa chữ cột trong config/luong")
    return loi


def sheet_dung_mau(path: str | Path, so_dong_tieu_de: int, cot: dict[str, dict[str, str]]) -> list[str]:
    """Các sheet có tiêu đề đúng mẫu của luồng, theo thứ tự trong file (file nhiều sheet cùng mẫu: người dùng chọn sheet)."""
    wb = load_workbook(path, data_only=True)
    return [ws.title for ws in wb.worksheets if not _loi_tieu_de(ws, so_dong_tieu_de, cot)]


def cot_theo_tieu_de(path: str | Path, sheet: str, so_dong_tieu_de: int, cot: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Chữ cột của từng trường tìm theo tiêu đề, lần lượt theo thứ tự khai báo, bắt đầu từ cột tiêu đề của trường đầu (vd "Mã đầu
    vào" của nhóm Thuế Liền kề): người dùng thêm/bớt cột phía trước vẫn đọc đúng, và tiêu đề trùng ở phần trước (Đường, Cấp nhà)
    không bị lấy nhầm. Trường không thấy giữ chữ cột cấu hình để doc_file báo BR-10."""
    wb = load_workbook(path, data_only=True)
    ws = wb[sheet] if sheet in wb.sheetnames else wb.worksheets[0]
    gop = _merged_lookup(ws)
    td = [[ws.cell(*gop.get((r, c), (r, c))).value for r in range(1, so_dong_tieu_de + 1)] for c in range(1, ws.max_column + 1)]
    ra, tu = {}, 0
    for t, c in cot.items():
        i = next((i for i in range(tu, len(td)) if c.get("tieu_de") and any(khop_tieu_de(x, c["tieu_de"]) for x in td[i])), None)
        ra[t] = c if i is None else {**c, "cot": get_column_letter(i + 1)}
        tu = tu if i is None else i + 1
    return ra


def ghi_file_mau(dich: str | Path, sheet: str, so_dong_tieu_de: int, cot: dict[str, dict[str, Any]], bat_buoc: tuple[str, ...] = ()) -> Path:
    """File Excel mẫu theo cấu hình luồng: dòng tiêu đề đúng cột tool đọc, ví dụ và mô tả nằm trong ghi chú ô tiêu đề.
    Cố ý không có dòng dữ liệu: file mẫu để trống thì không có gì để chạy nhầm lên MPLIS."""
    wb = Workbook()
    ws = wb.active
    ws.title = sheet or "Sheet1"
    if so_dong_tieu_de > 1:
        ws.cell(1, 1, f"Nhập mỗi hồ sơ một dòng, từ dòng {so_dong_tieu_de + 1}. Rê chuột vào tên cột để xem ví dụ.").font = Font(italic=True)
    for ten, c in cot.items():
        o = ws.cell(so_dong_tieu_de, column_index_from_string(c["cot"]), c.get("tieu_de") or c.get("mo_ta") or ten)
        o.font = Font(bold=True)
        chu = "\n".join(x for x in (c.get("mo_ta", ""), f"Ví dụ: {c['vi_du']}" if "vi_du" in c else "",
                                     "Bắt buộc" if ten in bat_buoc else "") if x)
        if chu:
            o.comment = Comment(chu, "Nhập phiếu MPLIS", width=320, height=110)
        ws.column_dimensions[c["cot"]].width = max(12, min(40, len(str(o.value)) + 4))
    ws.freeze_panes = ws.cell(so_dong_tieu_de + 1, 1)
    wb.save(dich)
    return Path(dich)
