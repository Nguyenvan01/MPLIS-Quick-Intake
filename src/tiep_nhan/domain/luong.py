"""Các luồng nhập theo cấu hình config/luong/<mã>.toml (Chung cư, Liền kề, Đất nông nghiệp).

Một dòng Excel là một hồ sơ; Đất nông nghiệp: dòng không STT là thửa tiếp theo của hồ sơ ngay trên. Lớp này chỉ kiểm tra dữ liệu (BR-01, 02, 03, 09, 10, 11); không biết gì về web.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any

from pydantic import ValidationError

from .chuan_hoa import chuan_ma_phat_hanh, chuan_ten, ten_xa, to_decimal, to_int
from .models import Nguoi, VanDe
from .rules import _loi_de_doc, _nguoi

THU_TU = ("lien_ke", "chung_cu", "dat_nong_nghiep")  # thứ tự 3 tab
BUOC_LUU = "luu_ho_so"  # bước tạo hồ sơ trên MPLIS: chạy thử dừng ngay trước bước này
BUOC_THUE = "lap_phieu_chuyen"  # từ bước này trở đi là Chuyển thuế, chạy riêng trên hồ sơ đã tạo
BUOC_CAP_NHAT_PHIEU = "cap_nhat_phieu_chuyen"  # bước duy nhất ghi phiếu chuyển thuế lên MPLIS
BUOC_TRUOC_LUU = ("tiep_nhan",)  # các bước chỉ điền form, không ghi gì lên MPLIS: chỉ chúng được đứng trước BUOC_LUU

TEN_BUOC = {
    "tiep_nhan": "Tiếp nhận hồ sơ", "luu_ho_so": "Lưu hồ sơ", "chon_gcn": "Chọn GCN thực hiện biến động",
    "chuyen_phan_cong": "Chuyển phân công", "nhap_chu_su_dung": "Nhập đăng ký: chủ sử dụng", "nhap_can_ho": "Nhập đăng ký: căn hộ",
    "luu_dang_ky": "Lưu thông tin đăng ký", "them_gcn": "Thêm giấy chứng nhận", "hoan_tat_dang_ky": "Hoàn tất nhập đăng ký",
    "cap_nhat_thanh_phan": "Cập nhật thành phần hồ sơ", "chuyen_quyen_buoc_1": "Chuyển quyền Bước 1",
    "chuyen_quyen_buoc_2": "Chuyển quyền Bước 2", "chuyen_quyen_buoc_3": "Chuyển quyền Bước 3",
    "hoan_tat_chuyen_quyen": "Hoàn tất chuyển quyền", "lap_phieu_chuyen": "Lập phiếu chuyển thuế",
    "phieu_chuyen_chung": "Phiếu chuyển: thông tin chung", "nguoi_mua": "Phiếu chuyển: người mua", "nguoi_ban": "Phiếu chuyển: người bán",
    "thua_dat": "Phiếu chuyển: thửa đất", "nha": "Phiếu chuyển: nhà", "cap_nhat_phieu_chuyen": "Cập nhật phiếu chuyển",
    "xuat_phieu_word": "Xuất phiếu chuyển Word",
    "xac_dinh_loai": "Xác định trọn giấy / một phần giấy",  # không phải bước cấu hình: runner làm trước bước đầu (Đất NN)
}


@dataclass(frozen=True)
class CauHinhLuong:
    ma: str
    ten: str
    trang_thai: str                      # "san_sang" | "luong_cu" (Nhà ở liền kề: app/tab_lien_ke.py) | "cho_video"
    sheet: str
    so_dong_tieu_de: int
    khoa: tuple[str, ...]
    bat_buoc: tuple[str, ...]
    buoc: tuple[str, ...]
    hang_so: dict[str, Any]
    cot: dict[str, dict[str, str]]       # trường -> {"cot": "B", "tieu_de": "Họ và tên"}
    khac_nhau: tuple[tuple[str, str], ...] = ()

    def xa(self, d: DongLuong | None) -> str:
        """Xã của thửa. Có cột Địa chỉ bên chuyển (Đất NN) thì lấy tên xã trong cột đó (người dùng chốt 15/12/2026);
        không ghi xã thì lỗi, không đoán. Luồng không có cột này (Chung cư) dùng hang_so.xa."""
        if "dia_chi_ben_chuyen" not in self.cot:
            return str(self.hang_so.get("xa", ""))
        xa = ten_xa(d.chu("dia_chi_ben_chuyen") if d else "")
        if not xa:
            raise ValueError("Cột Địa chỉ không ghi xã (vd 'Xã Như Quỳnh, tỉnh Hưng Yên'): không biết thửa ở xã nào")
        return xa

    @classmethod
    def tu_dict(cls, ma: str, d: dict[str, Any]) -> "CauHinhLuong":
        thieu = [ten for ten in d.get("bat_buoc", []) + d.get("khoa", []) + [x for c in d.get("khac_nhau", []) for x in c]
                 if ten not in d.get("cot", {})]
        if thieu:
            raise ValueError(f"config/luong/{ma}.toml: trường {', '.join(sorted(set(thieu)))} chưa khai báo cột trong [cot]")
        buoc = list(d.get("buoc", []))
        if d.get("trang_thai") == "san_sang":  # chạy thử dừng trước BUOC_LUU: thiếu nó hay có bước ghi đứng trước là chạy thử sẽ ghi
            la = [b for b in buoc if b not in TEN_BUOC]
            if la:
                raise ValueError(f"config/luong/{ma}.toml: bước {', '.join(la)} không có trong danh sách bước của tool")
            if buoc.count(BUOC_LUU) != 1:
                raise ValueError(f"config/luong/{ma}.toml: danh sách buoc phải có đúng một bước '{BUOC_LUU}'")
            truoc = [b for b in buoc[:buoc.index(BUOC_LUU)] if b not in BUOC_TRUOC_LUU]
            if truoc:
                raise ValueError(f"config/luong/{ma}.toml: bước {', '.join(truoc)} đứng trước '{BUOC_LUU}'; trước Lưu chỉ được "
                                 f"{', '.join(BUOC_TRUOC_LUU)} (chạy thử không được ghi lên MPLIS)")
        return cls(ma=ma, ten=d["ten"], trang_thai=d.get("trang_thai", "cho_video"), sheet=d.get("sheet", ""),
                   so_dong_tieu_de=int(d.get("so_dong_tieu_de", 1)), khoa=tuple(d.get("khoa", [])), bat_buoc=tuple(d.get("bat_buoc", [])),
                   buoc=tuple(buoc), hang_so=dict(d.get("hang_so", {})), cot=dict(d.get("cot", {})),
                   khac_nhau=tuple(tuple(c) for c in d.get("khac_nhau", [])))

    def tach_thue(self) -> tuple["CauHinhLuong", "CauHinhLuong"]:
        """(các bước tạo hồ sơ, các bước chuyển thuế)."""
        i = self.buoc.index(BUOC_THUE) if BUOC_THUE in self.buoc else len(self.buoc)
        return replace(self, buoc=self.buoc[:i]), replace(self, buoc=self.buoc[i:])

    @property
    def san_sang(self) -> bool:
        return self.trang_thai == "san_sang" and bool(self.buoc)


def so_chu(v: Any) -> str:
    """Giá trị ô thành chữ để gõ lên MPLIS: 25000000.0 -> '25000000', 46.41 -> '46.41', None -> ''."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, (int, float)):
        return str(int(v)) if float(v).is_integer() else f"{v:.10f}".rstrip("0").rstrip(".")
    return str(v)


def chu_so(v: Any) -> str:
    """Số tiền: '125.000 đồng' -> '125000' (dấu chấm là phân nghìn), 25000000 -> '25000000'."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return so_chu(v)
    return re.sub(r"\D", "", str(v or ""))


@dataclass(frozen=True)
class NguoiBan:
    ten: str
    so_giay_to: str | None


def tach_nguoi(o: Any) -> list[NguoiBan]:
    """'Hộ ông A, CCCD số: 0123… và Bà B, CCCD số: 0456…' -> [A, B]. Ô thiếu dấu phẩy hay chữ 'CCCD số:' vẫn lấy dãy số
    sau tên ('bà B CCCD 0456…', 'bà B, 0456…')."""
    out: list[NguoiBan] = []
    for phan in re.split(r"\s+và\s+", str(o or ""), flags=re.IGNORECASE):
        m = re.match(r"\s*(?:hộ\s+)?(?:(?:ông|bà)\s+)?([^,\d]*)(.*)$", phan, re.IGNORECASE | re.DOTALL)
        ten = re.sub(r"(?:\s|:|\b(?:cccd|cmnd|số)\b)+$", "", m.group(1), flags=re.IGNORECASE)  # bỏ 'CCCD số:' dính sau tên
        if not ten.strip():
            continue
        so = re.search(r"\d{9,12}", re.sub(r"[\s.]", "", m.group(2)))
        out.append(NguoiBan(" ".join(ten.split()), so.group(0) if so else None))
    return out


def dem_so_giay_to(o: Any) -> int:
    """Số dãy 9–12 chữ số trong ô (dấu cách, dấu chấm giữa các chữ số không tách dãy)."""
    return len(re.findall(r"(?<!\d)\d{9,12}(?!\d)", re.sub(r"(?<=\d)[\s.]+(?=\d)", "", str(o or ""))))


def so_phat_hanh_trong(o: Any) -> str | None:
    """'...mang số phát hành: BC 482530 được UBND...' -> 'BC 482530'."""
    m = re.search(r"số phát hành\s*:?\s*([A-Za-zĐđ]{1,2}\s*\d+)", str(o or ""), re.IGNORECASE)  # GCN cũ: "DĐ 456467", "S 000123"
    return chuan_ma_phat_hanh(m.group(1)) if m else None


@dataclass(frozen=True)
class NguoiNhan:
    """Người nhận chuyển nhượng (Chung cư). Cùng thuộc tính với DongPhieu để dùng lại bước thêm chủ sử dụng."""
    nguoi: tuple[Nguoi, ...]

    @property
    def la_vo_chong(self) -> bool:
        return len(self.nguoi) == 2

    @property
    def chong_vo(self) -> tuple[Nguoi, Nguoi]:
        """(chồng, vợ) theo giới tính trong CCCD (BR-09), không theo cột."""
        a, b = self.nguoi
        return (a, b) if a.gioi_tinh == "Nam" else (b, a)


def so_thua_excel(o: Any) -> int | None:
    """Số thửa trong ô: 849, '849', '870 (tách từ thửa 777)' -> số đứng đầu (phần ngoặc là ghi chú); '849, 825' -> None."""
    if o is None or o == "" or isinstance(o, bool):
        return None
    if isinstance(o, (int, float)):
        return int(o) if float(o).is_integer() else None
    m = re.fullmatch(r"\s*(\d+)\s*(?:\(.*\))?\s*", str(o), re.DOTALL)
    return int(m[1]) if m else None


@dataclass(frozen=True)
class ThuaExcel:
    """Một thửa của hồ sơ Đất nông nghiệp (dòng đầu hoặc dòng tiếp theo không STT)."""
    excel_row: int
    so_to: int
    so_thua: int
    dien_tich: Decimal | None
    loai_dat: str


@dataclass(frozen=True)
class DongLuong:
    luong: str
    excel_row: int
    key: str
    gia_tri: dict[str, Any] = field(default_factory=dict)
    nguoi_nhan: NguoiNhan | None = None
    thua: tuple[ThuaExcel, ...] = ()  # luồng mà thửa là đối tượng hồ sơ (Đất NN); thửa dòng đầu đứng đầu

    def chu(self, truong: str) -> str:
        return so_chu(self.gia_tri.get(truong))

    @property
    def cac_dong(self) -> tuple[int, ...]:
        """Các dòng Excel của hồ sơ: dòng đầu rồi các dòng tiếp theo."""
        return (self.excel_row, *(t.excel_row for t in self.thua[1:]))

    @property
    def mo_ta(self) -> str:
        ten = " & ".join(n.ho_ten for n in self.nguoi_nhan.nguoi) if self.nguoi_nhan else ""
        nhan = self.chu("ma_can_ho") or (f"tờ {self.chu('so_to')}/thửa {self.chu('so_thua')}" if self.chu("so_thua") else "")
        return " · ".join(x for x in (f"Dòng {self.excel_row}", nhan, ten) if x)


def loai_chuyen_quyen(thua: tuple[ThuaExcel, ...], gcn: dict[tuple[int, int], Decimal]) -> str:
    """Thửa có trong Excel chuyển cho bên nhận; thửa của GCN không có trong Excel vẫn của chủ cũ (người dùng chốt 23/12/2026).
    Excel đủ mọi thửa của GCN -> "tron_giay"; thiếu -> "mot_phan_giay". Không chắc thì ValueError, không đoán."""
    if not gcn:
        raise ValueError("MPLIS không trả thửa nào của GCN")
    if not thua:
        raise ValueError("Hồ sơ không có thửa")
    for t in thua:
        k = (t.so_to, t.so_thua)
        if k not in gcn:
            con = ", ".join(f"tờ {a} thửa {b}" for a, b in sorted(gcn))
            raise ValueError(f"Tờ {t.so_to} thửa {t.so_thua} không có trong GCN trên MPLIS (GCN có: {con})")
        if t.dien_tich is not None and t.dien_tich != gcn[k]:
            raise ValueError(f"Tờ {t.so_to} thửa {t.so_thua}: diện tích Excel {so_chu(float(t.dien_tich))} khác GCN trên MPLIS "
                             f"{so_chu(float(gcn[k]))}")
    return "tron_giay" if {(t.so_to, t.so_thua) for t in thua} == set(gcn) else "mot_phan_giay"


def _cot(cfg: CauHinhLuong, truong: str) -> str:
    c = cfg.cot.get(truong, {})
    return f"{c.get('cot', '?')} ({c.get('tieu_de') or truong})"


def _kiem_to_thua(cfg: CauHinhLuong, v: dict[str, Any], bao: Callable[[str, str], None]) -> None:
    for t in ("so_to", "so_thua"):
        if t in cfg.cot and isinstance(v.get(t), str) and len(re.findall(r"\d+", v[t])) > 1:  # như models.ThuaDat._nguyen
            bao("BR-03", f"Cột {_cot(cfg, t)} ghi nhiều số '{v[t]}', tool chưa hỗ trợ: tách mỗi thửa một dòng hoặc làm tay")
        elif t in cfg.cot and v.get(t) is not None:
            try:
                if not (to_int(v[t]) or 0) > 0:
                    raise ValueError
            except ValueError:
                bao("BR-03", f"Cột {_cot(cfg, t)} không phải số nguyên dương: '{v[t]}'")


def _chuan_so_thua(v: dict[str, Any]) -> dict[str, Any]:
    """'870 (tách từ thửa 777)' -> 870 (người dùng ghi chú để tự đọc; GCN trên MPLIS đã ghi thửa mới)."""
    n = so_thua_excel(v.get("so_thua"))
    return {**v, "so_thua": n} if isinstance(v.get("so_thua"), str) and n is not None else v


def _thua(r: int, v: dict[str, Any], loai_dat: str = "") -> ThuaExcel:
    dt = to_decimal(v.get("dien_tich"))
    return ThuaExcel(excel_row=r, so_to=to_int(v["so_to"]) or 0, so_thua=to_int(v["so_thua"]) or 0,
                     dien_tich=Decimal(so_chu(dt)) if dt is not None else None, loai_dat=so_chu(v.get("loai_dat")) or loai_dat)


def _kiem_thua_tiep(cfg: CauHinhLuong, r: int, v: dict[str, Any]) -> list[VanDe]:
    """Dòng tiếp theo của hồ sơ chỉ cần Thửa, Tờ, Diện tích."""
    loi: list[VanDe] = []

    def bao(ma: str, chu: str) -> None:
        loi.append(VanDe(excel_row=r, muc="loi", ma=ma, noi_dung=chu))

    for t in ("so_to", "so_thua", "dien_tich"):
        if v.get(t) in (None, ""):
            bao("BR-10", f"Ô cột {_cot(cfg, t)} trống (dòng tiếp theo của hồ sơ cần Thửa, Tờ, Diện tích)")
    _kiem_to_thua(cfg, v, bao)
    try:
        to_decimal(v.get("dien_tich"))
    except ValueError:
        bao("BR-03", f"Cột {_cot(cfg, 'dien_tich')} không phải số: '{v.get('dien_tich')}'")
    return loi


def kiem_tra_dong(cfg: CauHinhLuong, excel_row: int, v: dict[str, Any],
                  cot_khac: dict[str, set[str]] | None = None) -> tuple[DongLuong | None, list[VanDe]]:
    """cot_khac: trường -> mọi giá trị (đã chuẩn hóa) của cột đó trong file, cho quy tắc khac_nhau (BR-11)."""
    r = excel_row
    loi: list[VanDe] = []

    def bao(ma: str, chu: str, muc: str = "loi") -> None:
        loi.append(VanDe(excel_row=r, muc=muc, ma=ma, noi_dung=chu))

    for t in cfg.bat_buoc:
        if v.get(t) in (None, ""):
            bao("BR-10", f"Ô cột {_cot(cfg, t)} trống")
    for a, b in cfg.khac_nhau:
        if v.get(a) and chuan_ten(so_chu(v[a])) in (cot_khac or {}).get(b, set()):
            bao("BR-11", f"Cột {_cot(cfg, a)} đang là một giá trị của cột {_cot(cfg, b)} ('{v[a]}'): chưa rõ cột nào đúng, "
                         "sửa Excel rồi nạp lại")
    for t in cfg.cot:
        if t.endswith("_so_giay_to") and isinstance(v.get(t), (int, float)) and not isinstance(v.get(t), bool):
            bao("BR-02", f"Cột {_cot(cfg, t)} đang là kiểu số, có thể mất số 0 đầu: định dạng ô thành Văn bản")
    _kiem_to_thua(cfg, v, bao)
    if "gcn_cu" in cfg.cot and v.get("gcn_cu") and not so_phat_hanh_trong(v["gcn_cu"]):
        bao("BR-10", f"Không đọc được số phát hành GCN cũ trong cột {_cot(cfg, 'gcn_cu')}")
    if "ben_chuyen" in cfg.cot and v.get("ben_chuyen"):
        ds = tach_nguoi(v["ben_chuyen"])
        if not ds:
            bao("BR-01", f"Không tách được tên người chuyển nhượng trong cột {_cot(cfg, 'ben_chuyen')}")
        elif dem_so_giay_to(v["ben_chuyen"]) > len(ds):  # nhiều số hơn người: tách sót người; ít hơn thì người bán vẫn lấy từ GCN cũ
            bao("BR-01", f"Cột {_cot(cfg, 'ben_chuyen')} có {dem_so_giay_to(v['ben_chuyen'])} số giấy tờ nhưng tách được {len(ds)} "
                         "người: ghi theo dạng 'Hộ ông A, CCCD số: … và bà B, CCCD số: …'")
        for n in ds:
            if not (n.so_giay_to and len(n.so_giay_to) == 12):
                bao("BR-02", f"{n.ten}: không thấy CCCD 12 số trong cột {_cot(cfg, 'ben_chuyen')}", "canh_bao")

    nguoi_nhan = None
    if "ong_ho_ten" in cfg.cot or "ba_ho_ten" in cfg.cot:
        ghi: list[tuple[str, str]] = []
        ds: list[Nguoi] = []
        for prefix, vai in (("ong", "Ông"), ("ba", "Bà")):
            try:
                n = _nguoi(v, prefix, vai, ghi)
            except ValidationError as e:
                bao("BR-02", f"{vai}: {_loi_de_doc(e)}")
                continue
            except ValueError as e:
                bao("BR-02", f"{vai}: {e}")
                continue
            if n:
                ds.append(n)
        loi += [VanDe(excel_row=r, muc="canh_bao", ma=ma, noi_dung=chu) for ma, chu in ghi]
        if not ds and not any(x.ma == "BR-02" and x.muc == "loi" for x in loi):
            bao("BR-01", "Không có người nhận chuyển nhượng (cột Ông và Bà đều trống)")
        elif len(ds) == 2 and ds[0].gioi_tinh == ds[1].gioi_tinh:
            bao("BR-09", f"Hai người nhận đều là {ds[0].gioi_tinh}, không xác định được vợ/chồng")
        nguoi_nhan = NguoiNhan(tuple(ds)) if ds else None

    if any(x.muc == "loi" for x in loi):
        return None, loi
    key = "|".join([cfg.ma, *(so_chu(v.get(k)) for k in cfg.khoa)])
    return DongLuong(luong=cfg.ma, excel_row=r, key=key, gia_tri=dict(v), nguoi_nhan=nguoi_nhan), loi


def kiem_tra_file(cfg: CauHinhLuong, dong: list[tuple[int, dict[str, Any]]]) -> tuple[list[DongLuong], list[VanDe]]:
    """Kiểm từng dòng, rồi chặn khóa, tờ/thửa, số phát hành và số phát hành GCN cũ lặp trong file (BR-03)."""
    ok: list[DongLuong] = []
    van_de: list[VanDe] = []
    cot_khac = {b: {chuan_ten(so_chu(v[b])) for _, v in dong if v.get(b)} for _, b in cfg.khac_nhau}
    theo_thua = {"so_to", "so_thua"} <= set(cfg.khoa)  # chỉ luồng mà thửa là đối tượng hồ sơ; chung cư nhiều căn chung một thửa
    # Gom: dòng không STT, không người chuyển, không GCN là thửa tiếp theo của hồ sơ ngay trên (xét ô gốc, không theo ô gộp)
    # Dòng không STT nhưng có B hoặc L ngay dưới hồ sơ có STT: không rõ thửa tiếp theo hay hồ sơ riêng → chặn nó và hồ sơ ngay trên, không đoán.
    nhom: list[tuple[int, dict[str, Any], list[tuple[int, dict[str, Any]]]]] = []
    mo_ho: dict[int, str] = {}
    for r, v in dong:
        gom_duoc = theo_thua and "stt" in cfg.cot and nhom and v.get("stt") in (None, "")
        if gom_duoc and all(v.get(t) in (None, "") for t in ("ben_chuyen", "gcn_cu")):
            nhom[-1][2].append((r, _chuan_so_thua(v)))
            continue
        if gom_duoc and nhom[-1][1].get("stt") not in (None, ""):  # file không đánh STT: mỗi dòng có B/L là một hồ sơ như cũ
            mo_ho[nhom[-1][0]] = f"Dòng {r} không có STT nhưng có người chuyển/GCN: không rõ là thửa tiếp theo hay hồ sơ riêng"
            mo_ho[r] = "Không có STT nhưng có người chuyển/GCN: ghi STT nếu là hồ sơ riêng, xóa B/L nếu là thửa tiếp theo"
        nhom.append((r, _chuan_so_thua(v) if theo_thua else v, []))
    for r, v, tiep in nhom:
        d, vd = kiem_tra_dong(cfg, r, v, cot_khac)
        van_de += vd
        if r in mo_ho:
            van_de.append(VanDe(excel_row=r, muc="loi", ma="BR-10", noi_dung=mo_ho[r]))
            d = None
        loi_tiep = {x: _kiem_thua_tiep(cfg, x, vt) for x, vt in tiep}
        for x, _ in tiep:
            van_de += loi_tiep[x] or ([VanDe(excel_row=x, muc="loi", ma="BR-10", noi_dung=f"Thuộc hồ sơ dòng {r} đang bị chặn")]
                                      if not d or any(loi_tiep.values()) else [])
        if d and any(loi_tiep.values()):
            hong = ", ".join(str(x) for x, l in loi_tiep.items() if l)
            van_de.append(VanDe(excel_row=r, muc="loi", ma="BR-10", noi_dung=f"Thửa tiếp theo của hồ sơ bị lỗi (dòng {hong})"))
        elif d:
            if theo_thua:
                dau = _thua(r, v)
                d = replace(d, thua=(dau, *(_thua(x, vt, dau.loai_dat) for x, vt in tiep)))
            ok.append(d)

    def to_thua(d: DongLuong) -> list[str]:
        return [f"{t.so_to}|{t.so_thua}" for t in d.thua if t.so_to and t.so_thua]

    def mot(f: Callable[[DongLuong], str | None]) -> Callable[[DongLuong], list[str]]:
        return lambda d: [x] if (x := f(d)) else []

    lay: dict[str, Callable[[DongLuong], list[str]]] = {
        "khóa hồ sơ": mot(lambda d: d.key), "số phát hành": mot(lambda d: chuan_ma_phat_hanh(d.gia_tri.get("ma_phat_hanh"))),
        "số phát hành GCN cũ": mot(lambda d: so_phat_hanh_trong(d.gia_tri.get("gcn_cu")))}
    if theo_thua:
        lay["tờ/thửa"] = to_thua
    for ten, gia_tri in lay.items():
        gap: dict[str, int] = {}
        for d in list(ok):
            gt = gia_tri(d)
            trung = next((g for g in gt if g in gap), None)
            if trung:
                van_de.append(VanDe(excel_row=d.excel_row, muc="loi", ma="BR-03", noi_dung=f"Trùng {ten} với dòng {gap[trung]}"))
                ok.remove(d)
            else:
                gap.update({g: d.excel_row for g in gt})
    return ok, van_de
