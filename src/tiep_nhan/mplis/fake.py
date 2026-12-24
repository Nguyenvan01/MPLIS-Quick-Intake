"""MPLIS giả lập trong bộ nhớ — cho test Runner mà không cần web."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal

from ..domain.kiem_mplis import TrenMplis
from ..domain.luong import so_phat_hanh_trong
from ..domain.models import HoSo
from .port import BuocHoSo, SoPhatHanhTrung, gia_tri_so_khop


class GiaLapNgat(RuntimeError):
    """Giả lập mất mạng/tắt máy ngay sau khi bấm Lưu."""


@dataclass
class FakeMplis:
    da_co: dict[str, dict[str, str]] = field(default_factory=dict)  # mã hồ sơ -> dữ liệu
    ngat_sau_luu: set[str] = field(default_factory=set)              # key hồ sơ sẽ "ngắt" sau Lưu (1 lần)
    lech_khi_doc: set[str] = field(default_factory=set)              # key hồ sơ sẽ đọc lại bị lệch
    so_lan_luu: int = 0
    tai_khoan_chuyen: str = "toi"                                    # tài khoản nhận ở bước chuyển
    dang_nhap: str = ""                                              # tài khoản MPLIS đang đăng nhập ("" = không đọc được)
    loi_chon_gcn: set[str] = field(default_factory=set)              # key hồ sơ lỗi một lần khi chọn GCN
    loi_chuyen: set[str] = field(default_factory=set)                # key hồ sơ lỗi một lần khi chuyển xử lý
    loi_chuyen_quyen: set[str] = field(default_factory=set)          # key hồ sơ lỗi trong wizard
    so_phat_hanh_trung: set[str] = field(default_factory=set)        # key hồ sơ bị MPLIS báo trùng số phát hành
    hoi_so_moi: Callable[[str, str], str | None] | None = None
    nguoi_chon: str = ""
    so_moi_nhan: list[str] = field(default_factory=list)
    loi_dau_wizard: set[str] = field(default_factory=set)            # key hồ sơ lỗi một lần ở wizard trước khi gửi Bước 1
    buoc: BuocHoSo | None = None                                     # bước MPLIS báo cho hồ sơ đã có; None = theo các lệnh ghi đã nhận
    loi_buoc: Exception | None = None                                # lỗi khi đọc bước
    loi_hoan_tat: set[str] = field(default_factory=set)              # key hồ sơ lỗi khi Hoàn tất
    loi_du_thao: set[str] = field(default_factory=set)               # key hồ sơ lỗi khi mở Dự thảo GCN
    loi_luu_du_thao: set[str] = field(default_factory=set)           # key hồ sơ lỗi khi tạo QR / Lưu dự thảo
    mo_lai: list[str] = field(default_factory=list)                  # các hồ sơ được mở lại khi chạy lại
    goi: list[str] = field(default_factory=list)                     # thứ tự các thao tác ghi
    so_da_cap_san: set[str] = field(default_factory=set)             # số phát hành MPLIS coi là đã cấp
    so_da_quet: list[str] = field(default_factory=list)              # các số đã gửi đi kiểm tra
    so_dung: dict[str, str | None] = field(default_factory=dict)     # key hồ sơ -> số phát hành wizard dùng
    loi_quet: bool = False                                           # giả lập không gọi được lệnh kiểm tra số
    danh_ba: dict[str, str] = field(default_factory=dict)            # người xử lý MPLIS trả về
    loi_thua: dict[str, str] = field(default_factory=dict)           # key hồ sơ -> vấn đề thửa MPLIS báo
    loi_kiem_thua: bool = False                                      # giả lập không gọi được lệnh tìm thửa
    _form: HoSo | None = None
    _dem: int = 0
    _da_ghi: bool = False
    _da_lam: dict[str, set[str]] = field(default_factory=dict)       # key hồ sơ -> lệnh ghi MPLIS đã làm xong

    def cho_dang_nhap(self) -> None: ...

    def dia_chi_ho_so(self) -> str:
        return f"fake://HS-{self._dem:04d}"

    def mo_ho_so(self, duong_dan: str) -> None:
        self.mo_lai.append(duong_dan)

    def tim_trung(self, hs: HoSo, bo_qua_da_tra: bool = False) -> str | None:
        can = gia_tri_so_khop(hs)
        for ma, data in self.da_co.items():
            if bo_qua_da_tra and data.get("_da_tra"):
                continue
            if all(data.get(k) == can.get(k) for k in ("so_to", "so_thua")) and data.get("_key") == hs.key:
                return ma
        return None

    def buoc_hien_tai(self, hs: HoSo, ma_ho_so: str) -> BuocHoSo:
        if self.loi_buoc:
            raise self.loi_buoc
        if self.buoc:
            return self.buoc
        da = self._da_lam.get(hs.key, set())
        return (BuocHoSo.DA_CHUYEN_QUYEN if "hoan_tat" in da else BuocHoSo.THU_LY if "chuyen_xu_ly" in da
                else BuocHoSo.DA_GAN_GCN if "chon_gcn" in da else BuocHoSo.CHUA_GAN_GCN)

    def wizard_da_ghi(self) -> bool:
        return self._da_ghi

    def mo_form(self) -> None:
        self._form = None

    def dien(self, hs: HoSo) -> None:
        self._form = hs

    def chup(self, key: str) -> str:
        return f"fake/{key}.png"

    def huy(self) -> None:
        self._form = None

    def luu(self) -> str:
        assert self._form is not None, "chưa điền form"
        hs, self._form = self._form, None
        self._dem += 1
        self.so_lan_luu += 1
        self.goi.append("luu")
        ma = f"HS-{self._dem:04d}"
        data = dict(gia_tri_so_khop(hs), _key=hs.key)
        if hs.key in self.lech_khi_doc:
            data["dien_tich"] = "0"
        self.da_co[ma] = data
        if hs.key in self.ngat_sau_luu:
            self.ngat_sau_luu.discard(hs.key)
            raise GiaLapNgat("mất kết nối sau khi bấm Lưu")
        return ma

    def chon_gcn(self, hs: HoSo, ma_ho_so: str) -> None:
        self.goi.append("chon_gcn")
        if hs.key in self.loi_chon_gcn:
            self.loi_chon_gcn.discard(hs.key)
            raise RuntimeError("lỗi giả lập khi chọn GCN")
        self._da_lam.setdefault(hs.key, set()).add("chon_gcn")

    def chuyen_xu_ly(self, hs: HoSo, ma_ho_so: str) -> str:
        self.goi.append("chuyen_xu_ly")
        if hs.key in self.loi_chuyen:
            self.loi_chuyen.discard(hs.key)
            raise RuntimeError("lỗi giả lập khi chuyển xử lý")
        self._da_lam.setdefault(hs.key, set()).add("chuyen_xu_ly")
        return self.tai_khoan_chuyen

    def tai_khoan_dang_nhap(self) -> str:
        return self.dang_nhap

    def kiem_thua(self, hs: HoSo) -> str | None:
        if self.loi_kiem_thua:
            raise RuntimeError("lỗi giả lập khi tìm thửa")
        return self.loi_thua.get(hs.key)

    def ds_nguoi_xu_ly(self) -> dict[str, str]:
        return dict(self.danh_ba)

    def so_da_cap(self, ds: list[str]) -> set[str]:
        if self.loi_quet:
            raise RuntimeError("lỗi giả lập khi kiểm tra số phát hành")
        self.so_da_quet += ds
        return set(ds) & self.so_da_cap_san

    def dien_chuyen_quyen(self, hs: HoSo, ma_ho_so: str) -> None:
        self.goi.append("dien_chuyen_quyen")
        self._da_ghi = False
        if hs.key in self.loi_dau_wizard:
            self.loi_dau_wizard.discard(hs.key)
            raise RuntimeError("lỗi giả lập ở Bước 1 wizard")
        self._da_ghi = True
        self.so_dung[hs.key] = hs.dau.thua.ma_phat_hanh
        if hs.key in self.so_phat_hanh_trung:
            moi = self.hoi_so_moi("tờ/thửa", "AA 1") if self.hoi_so_moi else None
            if not moi:
                raise SoPhatHanhTrung("AA 1")
            self.so_phat_hanh_trung.discard(hs.key)
            self.so_moi_nhan.append(moi)
        if hs.key in self.loi_chuyen_quyen:
            raise RuntimeError("lỗi giả lập trong wizard")

    def hoan_tat(self, hs: HoSo, ma_ho_so: str) -> None:
        self.goi.append("hoan_tat")
        if hs.key in self.loi_hoan_tat:
            raise RuntimeError("lỗi giả lập khi Hoàn tất")
        self._da_lam.setdefault(hs.key, set()).add("hoan_tat")

    def mo_du_thao(self, hs: HoSo, ma_ho_so: str) -> None:
        self.goi.append("mo_du_thao")
        if hs.key in self.loi_du_thao:
            raise RuntimeError("lỗi giả lập khi mở Dự thảo")

    def luu_du_thao(self, hs: HoSo, ma_ho_so: str) -> None:
        self.goi.append("luu_du_thao")
        if hs.key in self.loi_luu_du_thao:
            raise RuntimeError("lỗi giả lập khi Lưu dự thảo")

    def doc(self, hs: HoSo, ma_ho_so: str) -> dict[str, str]:
        return {k: v for k, v in self.da_co[ma_ho_so].items() if not k.startswith("_")}

    def ve_trang_dau(self) -> None: ...
    def trace_start(self, key: str) -> None: ...
    def trace_stop(self, key: str, keep: bool) -> str | None:
        return f"fake/{key}.zip" if keep else None


@dataclass
class FakeLuong:
    """LuongPort giả cho test LuongRunner: ghi lại các bước đã gọi, gây lỗi ở bước chỉ định."""
    loi: dict[tuple[int, str], Exception] = field(default_factory=dict)  # (dòng Excel, bước) -> lỗi gây ra
    goi: list[tuple[int, str]] = field(default_factory=list)
    ctx_nhan: list[dict[str, str]] = field(default_factory=list)
    so_lan_luu: int = 0
    hoi_so_moi: Callable[[str, str], str | None] | None = None
    so_da_cap_san: set[str] = field(default_factory=set)  # số phát hành MPLIS coi là đã cấp
    loi_kiem_so: Exception | None = None                 # lỗi khi tra số phát hành (vd KhongDungApi)
    chua_tra_san: dict[tuple[str, str], list[str]] = field(default_factory=dict)  # (tờ, thửa) -> hồ sơ chưa trả trên MPLIS
    loi_tra_thua: Exception | None = None
    tren_mplis_san: dict[int, TrenMplis] = field(default_factory=dict)  # dòng Excel -> dữ liệu MPLIS cho "Kiểm trên MPLIS"
    loi_tra_mplis: dict[int, Exception] = field(default_factory=dict)
    goi_tra: list[int] = field(default_factory=list)
    mo: list[str] = field(default_factory=list)  # địa chỉ hồ sơ đã mở để chạy tiếp
    thua_gcn_san: dict[str, dict[tuple[int, int], Decimal]] = field(default_factory=dict)  # số phát hành -> thửa của GCN
    loi_thua_gcn: Exception | None = None

    def cho_dang_nhap(self) -> None: ...

    def so_da_cap(self, ds: list[str]) -> set[str]:
        if self.loi_kiem_so:
            raise self.loi_kiem_so
        return set(ds) & self.so_da_cap_san

    def tra_mplis(self, cfg, d) -> TrenMplis:
        self.goi_tra.append(d.excel_row)
        if d.excel_row in self.loi_tra_mplis:
            raise self.loi_tra_mplis[d.excel_row]
        return self.tren_mplis_san.get(d.excel_row, TrenMplis())


    def thua_cua_gcn(self, xa: str, d) -> dict[tuple[int, int], Decimal]:
        """Mặc định GCN có đúng các thửa của hồ sơ (trọn giấy), như luồng trọn thửa có sẵn."""
        if self.loi_thua_gcn:
            raise self.loi_thua_gcn
        so = so_phat_hanh_trong(d.gia_tri.get("gcn_cu"))
        return self.thua_gcn_san.get(so) or {(t.so_to, t.so_thua): t.dien_tich for t in d.thua}

    def ho_so_chua_tra(self, xa: str, so_to: str, so_thua: str) -> list[str]:
        if self.loi_tra_thua:
            raise self.loi_tra_thua
        return self.chua_tra_san.get((so_to, so_thua), [])

    def buoc(self, luong: str, ten: str, d, ctx: dict[str, str]) -> str | None:
        self.goi.append((d.excel_row, ten))
        self.ctx_nhan.append(dict(ctx))
        if (d.excel_row, ten) in self.loi:
            raise self.loi[(d.excel_row, ten)]
        if ten == "luu_ho_so":
            self.so_lan_luu += 1
            return f"BN-{self.so_lan_luu:04d}"
        return None

    def dia_chi_ho_so(self) -> str:
        return f"fake://BN-{self.so_lan_luu:04d}"

    def mo_ho_so(self, duong_dan: str) -> None:
        self.mo.append(duong_dan)

    def chup(self, key: str) -> str:
        return f"fake/{key}.png"

    def huy(self) -> None: ...

    def ve_trang_dau(self) -> None: ...

    def trace_start(self, key: str) -> None: ...

    def trace_stop(self, key: str, keep: bool) -> str | None:
        return None
