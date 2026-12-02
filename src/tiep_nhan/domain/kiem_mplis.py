"""Kiểm trên MPLIS: so một dòng Excel của luồng mới với dữ liệu đọc từ MPLIS (hàm thuần, không biết Playwright).

Người dùng chốt 01/12/2026: diện tích và tên chủ GCN thì MPLIS đúng. Lệch nhỏ sửa theo MPLIS; lệch lớn chỉ đánh dấu CẦN XEM.
Dòng có bất kỳ lệch lớn nào thì không sửa gì (lệch lớn có thể là sai thửa; sửa lệch nhỏ sẽ che mất dấu hiệu đó).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .chuan_hoa import chuan_ma_phat_hanh, chuan_ten, to_decimal
from .luong import CauHinhLuong, DongLuong, so_phat_hanh_trong, tach_nguoi

NGUONG_DIEN_TICH = 0.02  # chênh ≤ 2% so với MPLIS là lệch nhỏ


@dataclass(frozen=True)
class TrenMplis:
    """Dữ liệu MPLIS của một dòng; None là không áp dụng cho luồng này."""
    thua_co: bool | None = None            # thửa có trên MPLIS (đất NN)
    dien_tich: float | None = None
    so_gcn_hien_hanh: int | None = None    # số GCN isLastest của thửa
    chu: str | None = None                 # hoTenChu của GCN hiện hành
    so_phat_hanh_gcn: str | None = None    # soPhatHanh của GCN hiện hành
    so_ph_moi_da_cap: bool | None = None   # chung cư: số cột Z đã cấp
    ho_so_mo: tuple[str, ...] = ()         # hồ sơ đã có trên MPLIS (chống trùng)
    so_ban_ghi_thua: int | None = None     # số bản ghi thửa trùng tờ/thửa (lúc chạy MPLIS cũng không chọn được khi > 1)


@dataclass
class KetQuaKiem:
    excel_row: int
    trang_thai: str
    sua: dict[str, tuple[Any, Any]] = field(default_factory=dict)  # trường -> (giá trị Excel cũ, giá trị mới)


def _so(v: float) -> str:
    return f"{v:g}".replace(".", ",")


def _gon(v: float) -> float | int:
    return int(v) if float(v).is_integer() else v


def _doc_dien_tich(v: Any) -> float | None:
    """Số, hoặc chữ chỉ gồm số (có thể kèm m2/m²). Chữ khác ('khoảng 300') là không đọc được, không đoán."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    if isinstance(v, str) and re.fullmatch(r"\s*[\d.,]+\s*(?:m2|m²)?\s*", v, re.IGNORECASE):
        try:
            return to_decimal(re.sub(r"(?i)m2|m²", "", v).strip())
        except ValueError:
            return None
    return None


def tach_chu(ho_ten_chu: str) -> list[str]:
    """'Ông: Trần Văn Thử' -> ['Trần Văn Thử']; 'Lê Văn A và Trần Thị B' -> ['Lê Văn A', 'Trần Thị B']."""
    out = []
    for phan in re.split(r",|;|&|\s+và\s+|\s+-\s+", ho_ten_chu or "", flags=re.IGNORECASE):
        ten = re.sub(r"^\s*(?:hộ\s+)?(?:(?:ông|bà)\b)?\s*:?\s*", "", phan, flags=re.IGNORECASE)
        if ten.strip():
            out.append(" ".join(ten.split()))
    return out


def khac_ten_dem(excel: str, mplis: str) -> bool:
    """Cùng họ (từ đầu) và cùng tên (từ cuối), chỉ khác tên đệm. Bằng nhau thì không phải lệch."""
    a, b = chuan_ten(excel).split(), chuan_ten(mplis).split()
    return a != b and len(a) >= 2 and len(b) >= 2 and a[0] == b[0] and a[-1] == b[-1]


def dien_tich_lech_nho(excel: float, mplis: float) -> bool:
    """0 < chênh ≤ 2% so với MPLIS."""
    if mplis <= 0 or _so(excel) == _so(mplis):
        return False
    return abs(excel - mplis) / mplis <= NGUONG_DIEN_TICH


def _so_nguoi(cfg: CauHinhLuong, d: DongLuong, m: TrenMplis, sua: dict, lon: list[str], nho: list[str]) -> None:
    """Người chuyển ở cột B so với chủ GCN trên MPLIS: cùng người thì thôi, chỉ khác tên đệm thì sửa, khác nữa là lệch lớn.
    MPLIS thường chỉ cho một người đại diện (KiemTraNganChanThua.thongTinNguoiDaiDien, đúng người MPLIS tự điền làm người nộp):
    như lúc chạy, người này phải có trong cột B. Không đọc được chủ thì CẦN XEM, không bao giờ coi là khớp."""
    goc = str(d.gia_tri.get("ben_chuyen") or "")
    excel, mplis = [n.ten for n in tach_nguoi(goc)], tach_chu(m.chu or "")
    if not mplis:
        lon.append("không đọc được chủ GCN trên MPLIS")
        return
    cap: list[tuple[str, str]] = []  # (tên ở cột B, tên trên MPLIS) cần sửa
    if len(mplis) == 1:
        dai_dien = mplis[0]
        if any(chuan_ten(x) == chuan_ten(dai_dien) for x in excel):
            return
        gan = [x for x in excel if khac_ten_dem(x, dai_dien)]
        if len(gan) != 1:
            lon.append(f"người đại diện chủ GCN trên MPLIS ({dai_dien}) không có trong cột B")
            return
        cap = [(gan[0], dai_dien)]
    else:
        con = list(mplis)
        for ten in excel:
            bang = next((x for x in con if chuan_ten(x) == chuan_ten(ten)), None)
            gan1 = bang or next((x for x in con if khac_ten_dem(ten, x)), None)
            if gan1 is None or len(excel) != len(mplis):
                lon.append(f"chủ GCN trên MPLIS ({', '.join(mplis)}) khác cột B")
                return
            con.remove(gan1)
            if bang is None:
                cap.append((ten, gan1))
    moi = goc
    for ten, dung in cap:
        moi, n = re.subn(r"\s+".join(map(re.escape, ten.split())), lambda _m, g=dung: g, moi, count=1)
        if not n:  # không tìm lại được tên trong ô: không báo "Đã sửa" khi chưa sửa gì
            lon.append(f"không thay được tên '{ten}' trong cột B; sửa tay theo MPLIS ({dung})")
            return
    if cap:
        sua["ben_chuyen"] = (goc, moi)
        nho.append("tên người chuyển")


def doi_chieu(cfg: CauHinhLuong, d: DongLuong, m: TrenMplis) -> KetQuaKiem:
    lon: list[str] = []          # lý do CẦN XEM
    nho: list[str] = []          # tên trường sửa theo MPLIS
    ghi_nho: list[str] = []      # mô tả lệch nhỏ để ghi kèm khi có lệch lớn
    sua: dict[str, tuple[Any, Any]] = {}

    if "dien_tich" in cfg.cot:   # đất nông nghiệp: tra thửa và GCN cũ
        if m.thua_co is False:
            lon.append(f"không thấy tờ {d.chu('so_to')} thửa {d.chu('so_thua')} trên MPLIS")
        elif (m.so_ban_ghi_thua or 0) > 1:
            lon.append(f"MPLIS có {m.so_ban_ghi_thua} thửa tờ {d.chu('so_to')} thửa {d.chu('so_thua')}")
        else:
            excel = _doc_dien_tich(d.gia_tri.get("dien_tich"))
            if excel is None:
                lon.append(f"diện tích Excel '{d.chu('dien_tich')}' không đọc được")
            elif m.dien_tich is not None and _so(excel) != _so(m.dien_tich):
                if dien_tich_lech_nho(excel, m.dien_tich):
                    sua["dien_tich"] = (d.gia_tri.get("dien_tich"), _gon(m.dien_tich))
                    nho.append("diện tích")
                    ghi_nho.append(f"diện tích MPLIS {_so(m.dien_tich)} (lệch nhỏ)")
                else:
                    lon.append(f"diện tích MPLIS {_so(m.dien_tich)} khác Excel {_so(excel)}")
            if m.so_gcn_hien_hanh == 0:
                lon.append("thửa không có GCN hiện hành trên MPLIS")
            elif m.so_gcn_hien_hanh is not None and m.so_gcn_hien_hanh > 1:
                lon.append(f"thửa có {m.so_gcn_hien_hanh} GCN hiện hành trên MPLIS")
            elif m.so_gcn_hien_hanh == 1:
                cot_l = chuan_ma_phat_hanh(so_phat_hanh_trong(d.gia_tri.get("gcn_cu")))
                tren = chuan_ma_phat_hanh(m.so_phat_hanh_gcn)
                if cot_l and tren and cot_l != tren:
                    lon.append(f"GCN hiện hành trên MPLIS là {tren}, khác cột L ({cot_l})")
                elif "ben_chuyen" in cfg.cot:
                    truoc = len(nho)
                    _so_nguoi(cfg, d, m, sua, lon, nho)
                    if len(nho) > truoc:
                        ghi_nho.append("tên người chuyển theo MPLIS (lệch nhỏ)")
    if m.so_ph_moi_da_cap:
        lon.append(f"số phát hành {chuan_ma_phat_hanh(d.gia_tri.get('ma_phat_hanh'))} đã cấp trên MPLIS")
    if m.ho_so_mo:
        lon.append(f"đã có hồ sơ trên MPLIS: {', '.join(m.ho_so_mo)}")

    if lon:
        return KetQuaKiem(d.excel_row, "CẦN XEM: " + "; ".join(lon + ghi_nho), {})
    if nho:
        return KetQuaKiem(d.excel_row, "Đã sửa theo MPLIS: " + ", ".join(nho), sua)
    return KetQuaKiem(d.excel_row, "Khớp", {})
