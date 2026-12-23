"""Gom dòng phiếu thành hồ sơ. Chế độ do Cài đặt quyết định (câu hỏi mở trong plan.md)."""
from __future__ import annotations

from collections import OrderedDict
from enum import StrEnum

from .chuan_hoa import chuan_ten
from .models import DongPhieu, HoSo, VanDe


class CheDoGom(StrEnum):
    MOI_DONG = "moi_dong"          # mỗi dòng có STT = một hồ sơ (mặc định)
    THEO_MA_DAU_VAO = "ma_dau_vao"  # các dòng cùng Mã đầu vào = một hồ sơ


def gom(dong: list[DongPhieu], che_do: CheDoGom = CheDoGom.MOI_DONG) -> list[HoSo]:
    if che_do is CheDoGom.MOI_DONG:
        return [HoSo(key=d.khoa_dong, dong=(d,)) for d in dong]
    groups: OrderedDict[str, list[DongPhieu]] = OrderedDict()
    for d in dong:
        groups.setdefault(d.ma_dau_vao, []).append(d)
    return [HoSo(key=f"{ma}|gop", dong=tuple(ds)) for ma, ds in groups.items()]


def kiem_gop(ho_so: list[HoSo]) -> list[VanDe]:
    """BR-12: hồ sơ gộp nhiều dòng phải cùng người nhận. Cùng Mã đầu vào mà mỗi dòng một chủ (file thật 23/12/2026) thì
    gộp là sai: chặn mọi dòng của nhóm, không tạo một hồ sơ cho nhiều chủ."""
    out: list[VanDe] = []
    for hs in ho_so:
        chu = {frozenset((chuan_ten(n.ho_ten), n.cccd or "") for n in d.nguoi) for d in hs.dong}
        if len(chu) > 1:
            dong = ", ".join(str(r) for r in hs.excel_rows)
            out += [VanDe(excel_row=d.excel_row, muc="loi", ma="BR-12",
                          noi_dung=f"Các dòng {dong} cùng Mã đầu vào nhưng khác người nhận, không gộp được: Cài đặt → "
                                   "\"Mỗi dòng một hồ sơ\" rồi nạp lại (file đã chạy ở chế độ gộp thì lưu thành tên khác)")
                    for d in hs.dong]
    return out
