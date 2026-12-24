"""Tra cứu hồ sơ tiếp nhận: tìm trùng (BR-04) và đọc lại để so khớp (BR-07)."""
from __future__ import annotations

import re
from collections.abc import Callable
from decimal import Decimal
from typing import Any
from urllib.parse import urljoin

from ...domain.models import HoSo
from ..port import so
from .tiep_nhan import TiepNhanPage, khop_dien_tich

# Lệnh chỉ đọc mà chính trang tra cứu và hộp tìm thửa của MPLIS gọi (lấy từ trace). Phân trang kiểu DataTables.
API_TRA_HO_SO = "/dc/DangKyAjax/AdvancedSearchHoSoTiepNhan"
API_TIM_THUA = "/dc/TaiSanAjax/AdvancedSearchThuaDat"
API_DS_PHIEU = "/dc/Actions/GetSettingsPhieuChuyenThue"  # trang hồ sơ gọi khi mở, trả danh sách phiếu chuyển của hồ sơ
API_GCN_THEO_ID = "/dc/DangKyAjax/GetGiayChungNhanById"  # chi tiết GCN, kèm đăng ký quyền (thửa) khi getDangKyQuyen=true
TINH_ID = 33  # Hưng Yên
TRANG_GIAO_DIEN = 10  # bảng tra cứu trên giao diện hiện 10 dòng một trang


def tham_so_tra_ho_so(xa_id: int, so_thua: str = "", so_to: str = "", so_bien_nhan: str = "", start: int = 0,
                      length: int = 100, quy_trinh: str = "") -> list[tuple[str, str]]:
    m = [("tinhId", TINH_ID), ("huyenId", ""), ("xaId", xa_id), ("quytrinh", quy_trinh), ("state", ""), ("soBienNhan", so_bien_nhan),
         ("laHoSoMotCua", "false"), ("tiepNhanTuNgay", ""), ("tiepNhanDenNgay", ""), ("henTraTuNgay", ""), ("henTraDenNgay", ""),
         ("trangThaiHoSo", 0), ("trangThaiKetISO][", 0), ("diaChiTaiSan", ""), ("soThua", so_thua), ("soTo", so_to), ("diaChi", ""),
         ("hoTen", ""), ("soDienThoai", ""), ("giayChungMinh", ""), ("daXuLy", -1)]
    return [("start", str(start)), ("length", str(length))] + [(f"model[{k}]", str(v)) for k, v in m]


def _tham_so_bang(cot: list[str], start: int, length: int) -> list[tuple[str, str]]:
    ts = [("draw", "1")]
    for i, c in enumerate(cot):
        ts += [(f"columns[{i}][data]", c), (f"columns[{i}][name]", ""), (f"columns[{i}][searchable]", "true"),
               (f"columns[{i}][orderable]", "false"), (f"columns[{i}][search][value]", ""), (f"columns[{i}][search][regex]", "false")]
    return ts + [("start", str(start)), ("length", str(length)), ("search[value]", ""), ("search[regex]", "false")]


def tham_so_tim_ca_nhan(so_giay_to: str, start: int = 0, length: int = 100) -> list[tuple[str, str]]:
    ts = _tham_so_bang(["", "caNhanId", "hoTen", "gioiTinh", "namSinh", "diaChi"], start, length)
    m = [("hoTen", ""), ("soGiayTo", so_giay_to), ("namSinh", ""), ("diaChiChiTiet", "")]
    return ts + [(f"model[{k}]", v) for k, v in m]


def tham_so_tim_thua(xa_id: int, so_thua: str, so_to: str, start: int = 0, length: int = 100) -> list[tuple[str, str]]:
    ts = _tham_so_bang(["", "soThuTuThua", "soHieuToBanDo", "dienTich", "diaChi", "ListMucDichSuDung"], start, length)
    m = [("soThuTuThua", so_thua), ("soHieuToBanDo", so_to), ("soThuTuThuaCu", ""), ("soHieuToBanDoCu", ""), ("loaiMucDichSuDungId", ""),
         ("loaiNguonGocSuDungDatId", ""), ("thoiHanSuDung", ""), ("ngaySuDungTu", ""), ("ngaySuDungDen", ""), ("diaChiThua", ""),
         ("xaId", xa_id), ("huyenId", 0)]
    return ts + [(f"model[{k}]", str(v)) for k, v in m]


def tham_so_tim_gcn(xa_id: int, so_thua: str, so_to: str, start: int = 0, length: int = 100) -> list[tuple[str, str]]:
    """Tra cứu GCN theo thửa (màn "Cập nhật thành phần hồ sơ" → Tra cứu), lấy từ lượt người dùng làm mẫu 10/11/2026."""
    ts = _tham_so_bang(["", "soPhatHanh", "soHoSoGoc", "soVaoSo", "ngayVaoSo", "maVach"], start, length)
    m = [("xaId", xa_id), ("huyenId", ""), ("loaiGiayChungNhanId", ""), ("soPhatHanh", ""), ("maVach", ""), ("soVaoSo", ""),
         ("soVaoSoCu", ""), ("ngayVaoSo", ""), ("soHoSoGoc", ""), ("soHoSoGocCu", ""), ("hoTen", ""), ("soGiayTo", ""), ("namSinh", ""),
         ("soThuTuThua", so_thua), ("soHieuToBanDo", so_to), ("soThuTuThuaCu", ""), ("soHieuToBanDoCu", ""), ("soNha", ""),
         ("diaChiChiTiet", ""), ("tuNgayVaoSo", ""), ("denNgayVaoSo", "")]
    return ts + [(f"model[{k}]", str(v)) for k, v in m]


def chon_gcn_theo_so(ds: list[dict[str, Any]], so_phat_hanh: str) -> int:
    """giayChungNhanId của GCN số phát hành cột L, trong kết quả tra GCN theo thửa. Như bước chọn GCN trên giao diện: theo số,
    không xét isLastest; cùng số có nhiều bản thì lấy bản hiện hành (isLastest)."""
    gon = lambda s: re.sub(r"\s", "", str(s or "")).upper()  # noqa: E731
    khop = [g for g in ds if gon(g.get("soPhatHanh")) == gon(so_phat_hanh)]
    khop = [g for g in khop if g.get("isLastest")] or khop
    if len(khop) != 1:
        raise RuntimeError(f"MPLIS có {len(khop)} GCN số {so_phat_hanh} trên thửa, cần người kiểm")
    return int(khop[0]["giayChungNhanId"])


def doc_thua_cua_gcn(kq: dict[str, Any]) -> dict[tuple[int, int], Decimal]:
    """(tờ, thửa) → diện tích của mọi thửa hiện hành trên GCN, từ GetGiayChungNhanById (MPLIS thật 23/12/2026: một dòng
    ListDangKyQuyen cho mỗi chủ × thửa, thửa có typeItem 6 và ThuaDat; cùng thửa lặp lại theo số chủ)."""
    ds = ((kq.get("Value") or {}).get("ListDangKyQuyen") or []) if kq.get("success") else []
    thua = {(int(t["soHieuToBanDo"]), int(t["soThuTuThua"])): Decimal(str(t["dienTich"]))
            for t in (x.get("ThuaDat") for x in ds) if t and t.get("isLastest")}
    if not thua:
        raise RuntimeError("MPLIS không trả thửa nào của GCN")
    # Thửa không hiện hành mà khác số mọi thửa hiện hành: bỏ đi thì có thể thành "trọn giấy" sai → dừng, không đoán.
    cu = {(int(t["soHieuToBanDo"]), int(t["soThuTuThua"])) for t in (x.get("ThuaDat") for x in ds)
          if t and not t.get("isLastest")} - set(thua)
    if cu:
        ds_cu = ", ".join(f"{so}({to})" for to, so in sorted(cu))
        raise RuntimeError(f"GCN trên MPLIS có thửa không hiện hành {ds_cu}: không chắc trọn giấy hay một phần giấy, cần người kiểm")
    return thua


def doc_het_trang(mot_trang: Callable[[int, int], dict], length: int = 100, toi_da: int = 5000) -> list[dict[str, Any]]:
    """Đọc mọi trang (không dừng ở 10 kết quả đầu như giao diện)."""
    kq: list[dict[str, Any]] = []
    start = 0
    while True:
        trang = mot_trang(start, length)
        ds = trang.get("data") or []
        kq += ds
        start += length
        if not ds or start >= (trang.get("recordsFiltered") or 0) or start >= toi_da:
            return kq


def doi_chieu_thua(ban_ghi: list[dict[str, Any]], hs: HoSo) -> str | None:
    """Thửa có trên MPLIS không, diện tích có khớp Excel không. None là khớp."""
    t = hs.dau.thua
    khop = [r for r in ban_ghi if (str(r.get("soThuTuThua")), str(r.get("soHieuToBanDo"))) == (str(t.so_thua), str(t.so_to))]
    if not khop:
        return f"Không thấy thửa {t.so_to}/{t.so_thua} trên MPLIS"
    if t.dien_tich is None or any(khop_dien_tich(str(r.get("dienTich") or "0"), t.dien_tich) for r in khop):
        return None
    return f"Diện tích trên MPLIS ({so(float(str(khop[0].get('dienTich')).replace(',', '.')))}) khác Excel ({so(t.dien_tich)})"


def mot_trang_giao_dien(kq: dict[str, Any]) -> list[dict[str, Any]]:
    """Kết quả tra cứu qua giao diện chỉ có trang đầu: còn trang sau thì không kết luận được có trùng hay không."""
    ds = kq.get("data") or []
    if len(ds) >= TRANG_GIAO_DIEN or (kq.get("recordsFiltered") or 0) > len(ds):
        raise RuntimeError("Kết quả tra cứu nhiều hơn một trang, không xác định được trùng; tắt chế độ giao diện hoặc kiểm tay")
    return ds


def chon_trung(ban_ghi: list[dict[str, Any]], hs: HoSo, bo_qua_da_tra: bool = False) -> str | None:
    """Số biên nhận của hồ sơ cùng thửa và cùng người nộp. MPLIS bỏ qua lọc giấy tờ nên phải tự so.
    `bo_qua_da_tra`: người dùng chọn tạo mới cho hồ sơ đã trả (trả lại để làm lại) thì hồ sơ daTra không tính là trùng."""
    d = hs.dau
    if bo_qua_da_tra:
        ban_ghi = [x for x in ban_ghi if x.get("daTra") is not True]
    thua = (str(d.thua.so_thua), str(d.thua.so_to))
    giay = {n.cccd for n in d.nguoi if n.cccd}
    cung_thua = [x for x in ban_ghi if thua in {(str(t.get("soThua")), str(t.get("soTo"))) for t in x.get("thuaDat") or []}]
    if not giay and cung_thua:  # không so được người nộp: coi là chưa có thì có thể tạo trùng
        raise ValueError("Thửa đã có hồ sơ tiếp nhận mà người nhận không có CCCD nên không tra trùng được; kiểm tra tay trên MPLIS")
    return next((str(x["soBienNhan"]) for x in cung_thua if (x.get("nguoiNopDon") or {}).get("giayChungMinh") in giay), None)


def chua_tra(ban_ghi: list[dict[str, Any]], so_to: str, so_thua: str) -> list[str]:
    """Hồ sơ có thửa này mà chưa trả kết quả (daTra không phải True: đang thụ lý, chờ bổ sung…), dạng "số biên nhận (trạng thái)".
    Hồ sơ đã trả, kể cả trả vì không đủ điều kiện, thì MPLIS cho tạo hồ sơ mới trên thửa (đối chiếu dữ liệu thật 30/11/2026)."""
    thua = (str(so_thua), str(so_to))
    return [f"{x.get('soBienNhan')} ({x.get('StateName') or 'không rõ trạng thái'})" for x in ban_ghi
            if x.get("daTra") is not True and thua in {(str(t.get("soThua")), str(t.get("soTo"))) for t in x.get("thuaDat") or []}]


def doc_ds_phieu(kq: dict[str, Any]) -> list[str]:
    """Mã hồ sơ (soBienNhanHoSo: ô "Mã hồ sơ" tool điền từ Excel) trên các phiếu chuyển chưa hủy, từ GetSettingsPhieuChuyenThue."""
    if kq.get("success") is not True:
        raise RuntimeError(f"MPLIS không trả danh sách phiếu chuyển: {kq.get('status') or kq.get('Error') or kq.get('message') or ''}")
    ds = ((kq.get("value") or {}).get("JsonSettings") or {}).get("DanhSachPhieuChuyen") or []
    return [str(p["soBienNhanHoSo"]).strip() for p in ds if p.get("soBienNhanHoSo") and p.get("daHuyPhieuChuyen") is not True]


def gia_tri_doc(x: dict[str, Any]) -> dict[str, str]:
    t = (x.get("thuaDat") or [{}])[0]
    return {
        "so_to": str(t.get("soTo", "")), "so_thua": str(t.get("soThua", "")),
        "dien_tich": so(t.get("dienTich")), "cccd_nop": str((x.get("nguoiNopDon") or {}).get("giayChungMinh", "")),
    }


class TraCuuPage(TiepNhanPage):
    P = "tra_cuu"

    def _tim(self, xa: str, gia_tri: dict[str, str]) -> list[dict[str, Any]]:
        self._goto(urljoin(self.base_url, self.L.data[self.P]["duong_dan"]))
        self._cho()
        self._chon_xa(xa)
        for o, v in gia_tri.items():
            self._dat(self._el(o), v)
        # ponytail: chỉ đọc trang đầu; đầy trang thì dừng (chưa có locator nút lật trang), API đọc đủ mọi trang.
        with self.page.expect_response(lambda r: "AdvancedSearchHoSoTiepNhan" in r.url) as ri:
            self._el("nut_tim").click()
        self._cho()
        return mot_trang_giao_dien(ri.value.json())


    def tim(self, hs: HoSo, bo_qua_da_tra: bool = False) -> str | None:
        d = hs.dau
        xa = d.thua.ten_xa
        if not xa:
            raise ValueError(f"Không tách được tên xã từ địa chỉ: {d.thua.dia_chi!r}")
        return chon_trung(self._tim(xa, {"o_so_thua": str(d.thua.so_thua), "o_so_to": str(d.thua.so_to)}), hs, bo_qua_da_tra)

    def doc(self, hs: HoSo, ma_ho_so: str) -> dict[str, str]:
        kq = self._tim(hs.dau.thua.ten_xa or "", {"o_so_bien_nhan": ma_ho_so})
        return gia_tri_doc(kq[0]) if len(kq) == 1 else {}
