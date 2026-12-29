"""Lệnh ghi MPLIS gọi thẳng API (Đợt 1): Lưu hồ sơ tiếp nhận, gắn GCN, chuyển Thụ lý.

Cấu trúc lấy từ bản ghi harvest 08/11/2026 (các lệnh chính giao diện MPLIS gửi). Hàm ở đây chỉ dựng/đọc dữ liệu,
không gọi mạng; PlaywrightMplis gửi đi. Chỗ nào thiếu hoặc lạ thì báo lỗi TRƯỚC khi gửi lệnh ghi.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from ..domain.models import HoSo, Nguoi
from .port import BuocHoSo

API_NGAN_CHAN_THUA = "/dc/DangKyAjax/KiemTraNganChanThua"
API_LUU = "/dc/DangKyAjax/TiepNhanHoSo"
API_NGAY_HEN_TRA = "/dc/DangKyAjax/GetNgayHenTra"
API_QUY_TRINH = "/dc/DangKyAjax/GetQuyTrinh"
API_TIM_CA_NHAN = "/dc/ChuSoHuuAjax/AdvancedSearchCaNhan"
API_NGAN_CHAN_GCN = "/dc/DangKyAjax/KiemTraNganChanThanhPhanHoSoTruocBienDongByGCNIds"
API_THEM_GCN = "/dc/DangKyAjax/AddGiayChungNhanVaoThanhPhanHoSo"
API_DA_XU_LY = "/dc/DangKyAjax/UpdateTacVuDaXuLy"
API_CAI_DAT_TRANG = "/dc/HomeAjax/GetClientSettings"  # chỉ đọc, trang MPLIS tự gọi: value.currentUserInfo.UserName (harvest 17/12)
API_CHUYEN = "/dc/WorkflowAjax/executeCommand"
API_TIM_GCN = "/dc/DangKyAjax/AdvancedSearchGiayChungNhan"  # chỉ đọc; trả GCN theo thửa kèm daCongNhanPhapLy
API_THANH_PHAN = "/dc/BienDongAjax/GetTraCuuBienDongChuyenQuyenTronGiay"  # chỉ đọc; wizard gọi khi mở, trả GCN đã gắn vào hồ sơ
DUONG_DAN_HO_SO = "/dc/TiepNhanHoSo/CapNhatHoSo?id="

_GUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_MSDATE = re.compile(r"^/Date\((-?\d+)\)/$")
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z?$")


def _chuan(s: str) -> str:
    return " ".join(str(s or "").split()).upper()


def _ds(v: Any) -> list:
    return v if isinstance(v, list) else []


def khop_duoi_ten(ho_ten: str, ten: str) -> bool:
    """'Đức Anh' khớp 'Nguyễn Đức Anh' nhưng 'Anh' không khớp 'Lê Thị Oanh' (đuôi phải trọn từ)."""
    h, t = _chuan(ho_ten), _chuan(ten)
    return bool(t) and (h == t or h.endswith(" " + t))


def kiem_ngan_chan(kq: dict, buoc: str) -> None:
    """Giao diện MPLIS hiện hộp cảnh báo ở các trường hợp này và tool (chạy giao diện) đã dừng; API cũng dừng như vậy.
    Phản hồi khác khuôn (không success=True, value không phải object) cũng dừng: không đọc được thì không coi là không ngăn chặn."""
    if kq.get("success") is not True or not isinstance(kq.get("value"), dict):
        raise RuntimeError(f"MPLIS báo lỗi ở bước {buoc}: {kq.get('message') or kq.get('status') or 'phản hồi không đúng khuôn'}")
    v = kq["value"]
    if v.get("coNganChan"):
        raise RuntimeError(f"MPLIS báo ngăn chặn ở bước {buoc}: {v.get('noiDungNganChan') or ''}")
    if kq.get("coTheChap"):
        raise RuntimeError(f"MPLIS báo đang thế chấp ở bước {buoc}: {kq.get('theChapMessage') or ''}")
    if _ds(kq.get("listThuaDangThuLy")):
        raise RuntimeError(f"MPLIS báo thửa đang có hồ sơ thụ lý ở bước {buoc}")
    if kq.get("coGhiNoNghiaVuTaiChinh"):
        raise RuntimeError(f"MPLIS báo ghi nợ nghĩa vụ tài chính ở bước {buoc}: {kq.get('noiDungGhiNoNghiaVuTaiChinh') or ''}")


def _ma_thua(thua: dict) -> int:
    v = thua.get("thuaDatId")
    if not v:
        raise ValueError("Bản ghi thửa trên MPLIS không có mã thửa (thuaDatId)")
    return int(v)


def than_ngan_chan_thua(thua: dict, xa_id: int) -> dict:
    return {"kiemTraNganChanThuaInputs": [{"thuaDatId": _ma_thua(thua), "soTo": thua["soHieuToBanDo"], "soThua": thua["soThuTuThua"],
                                           "dienTich": thua.get("dienTich"), "xaId": xa_id, "diaChi": thua.get("diaChi") or ""}]}


def than_luu(hs: HoSo, *, xa_id: int, thua: dict, nguoi_nop: dict, quy_trinh: tuple[str, str], ngay_tiep_nhan: str,
             ngay_hen_tra: str) -> dict:
    """Thân lệnh TiepNhanHoSo giống hệt giao diện gửi khi chọn thửa từ bảng tra cứu và bấm "Một cửa"."""
    t = hs.dau.thua
    nguoi = {"hoTen": "", "giayChungMinh": "", "soDienThoai": "", "noidung": "", "email": "", "vaiTroNguoiNopDon": "0",
             "nhanThongTin": "email", "diachi": "", "caNhanId": "", "caNhanChuId": "", "hoTenChu": "", "giayChungMinhChu": "",
             "soDienThoaiChu": "", "emailChu": "", "diachiChu": "", **nguoi_nop}
    ma, ten = quy_trinh
    return {"hoSo": {
        "huyenId": "0", "xaId": str(xa_id), "quytrinh": "", "soBienNhan": "", "ngayTiepNhan": ngay_tiep_nhan, "ngayhenTra": ngay_hen_tra,
        "nguoiNopDon": nguoi, "phuongThucNhanHoSo": "1", "phuongThucTraKetQua": "0", "giayToDinhKem": [],
        "thuaDat": [{"soThua": t.so_thua, "soTo": t.so_to, "dienTich": thua.get("dienTich"), "diaChi": thua.get("diaChi") or "",
                     "thuaDatId": _ma_thua(thua), "xaId": xa_id}],
        "listQuyTrinh": [{"TenQuyTrinh": ten, "MaQuyTrinh": ma, "TrangThai": 0, "IsStartFirst": True}],
        "nhanThongTin": "email", "tinhId": "33", "dangKyHoSoTrucTuyenId": "", "diaChiTaiSan": hs.dau.dia_chi_tai_san,
    }, "capNhatSoBienNhanMoi": False, "thoiGianTiepNhanTheoHeThong": True}


@dataclass
class KetQuaLuu:
    so_bien_nhan: str
    id: str             # GUID hồ sơ, dùng cho các lệnh sau và địa chỉ trang hồ sơ
    process_id: str     # GUID tiến trình, dùng khi chuyển phân công
    gcn: list[dict] = field(default_factory=list)  # GCN cũ của thửa (giao diện hiện thành popup "Chọn giấy chứng nhận")


def doc_ket_qua_luu(kq: dict) -> KetQuaLuu:
    if not kq.get("success"):
        raise RuntimeError(f"MPLIS không lưu được: {kq.get('message') or kq.get('status') or ''}")
    v = kq.get("value") or {}
    r = KetQuaLuu(str(v.get("soBienNhan") or ""), str(v.get("Id") or ""), str(v.get("processId") or ""), _ds(kq.get("listGiayChungNhan")))
    if not (r.so_bien_nhan and _GUID.match(r.id) and _GUID.match(r.process_id)):
        # có thể đã lưu trên máy chủ: Runner để DANG_TAO, lần sau tra trùng sẽ tìm lại, không tạo thêm
        raise RuntimeError("MPLIS trả kết quả Lưu thiếu số biên nhận hoặc mã hồ sơ")
    return r


def doc_ngay_hen_tra(kq: dict) -> str:
    """MPLIS trả "/Date(ms)/"; giao diện gửi lại dạng Date.toISOString() của JavaScript."""
    v = str(kq.get("value") or "")
    m = _MSDATE.match(v)
    if kq.get("success") and m:
        ms = int(m.group(1))
        return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{ms % 1000:03d}Z"
    if kq.get("success") and _ISO.match(v):
        return v
    raise RuntimeError(f"Không đọc được ngày hẹn trả từ MPLIS: {v[:40]!r}")


def ten_quy_trinh(kq: dict, ma: str) -> str:
    ten = [x.get("SchemaName") for x in _ds(kq.get("value")) if x.get("SchemaCode") == ma]
    if not (kq.get("success") and len(ten) == 1 and ten[0]):
        raise RuntimeError(f"MPLIS không có quy trình {ma}")
    return str(ten[0])


def chon_ban_ghi_ca_nhan(ds: list[dict], n: Nguoi) -> dict | None:
    """Như giao diện (câu hỏi 18): không có bản ghi thì gõ tay; có thì phải đúng một bản ghi khớp họ tên và năm sinh."""
    if not ds:
        return None
    ten, nam = [r for r in ds if _chuan(r.get("hoTen")) == _chuan(n.ho_ten)], str(n.nam_sinh or "")
    # năm sinh chỉ mâu thuẫn khi MPLIS và Excel cùng có mà khác nhau (MPLIS hay để trống: đợt 26 dòng 10); có bản trùng năm thì lấy
    khop = [r for r in ten if nam and str(r.get("namSinh") or "").endswith(nam)] or [r for r in ten if not nam or not r.get("namSinh")]
    # cùng số giấy tờ, họ tên, năm sinh, giới tính là một người: MPLIS nhập trùng hoặc lưu thêm bản ghi khi đổi địa chỉ
    # (đợt 26, 24/12/2026). Lấy bản trùng địa chỉ Excel, không có thì bản đầu như người dùng chọn trên giao diện
    if not khop or len({tuple(_chuan(r.get(k)) for k in ("hoTen", "namSinh", "gioiTinh")) for r in khop}) != 1:
        raise RuntimeError(f"{len(ds)} cá nhân cùng số giấy tờ, không xác định được bản ghi khớp họ tên và năm sinh")
    return next((r for r in khop if n.dia_chi and _chuan(r.get("diaChi")) == _chuan(n.dia_chi)), khop[0])


def chon_gcn_hien_hanh(ds: list[dict]) -> dict:
    """GCN đang hiệu lực của thửa (isLastest), đúng cái lệnh Lưu trả về (đối chiếu 4 hồ sơ thật 10/11/2026)."""
    hien = [g for g in ds if g.get("isLastest")]
    if len(hien) != 1:
        raise RuntimeError(f"MPLIS có {len(hien)} GCN hiện hành của thửa, cần người chọn")
    return hien[0]


def loc_gcn_trung(hien: list[dict], chi_tiet: dict[int, dict], thua_id: int) -> list[dict]:
    """Một GCN bị nhập trùng (cùng số phát hành, đều hiện hành): lấy đúng một bản có đăng ký quyền trên thửa đang dùng."""
    khop = []
    for g in hien:
        i = g["giayChungNhanId"]
        kq = chi_tiet[i]
        if not (kq.get("success") and kq.get("Value")):
            raise RuntimeError(f"MPLIS không trả chi tiết GCN {i}, chưa chọn được trong {len(hien)} GCN trùng số của thửa")
        thua = [x.get("ThuaDat") or {} for x in kq["Value"].get("ListDangKyQuyen") or []]
        if any(t.get("thuaDatId") == thua_id and t.get("isLastest") for t in thua):
            khop.append(g)
    if len(khop) != 1:
        ds = ", ".join(str(g["giayChungNhanId"]) for g in hien)
        raise RuntimeError(f"MPLIS có {len(hien)} GCN hiện hành trùng số của thửa (ID {ds}), cần người chọn")
    return khop


def kiem_phap_ly(gcn: dict) -> None:
    """Wizard chuyển quyền bị MPLIS chặn ở Bước 1 nếu GCN cũ chưa có pháp lý: dừng trước khi Lưu."""
    if not gcn.get("daCongNhanPhapLy"):
        raise RuntimeError("GCN cũ của thửa chưa có pháp lý trên MPLIS: cập nhật pháp lý GCN rồi chạy lại")


def kiem_so_khac_gcn_cu(gcn: dict, so_moi: str | None) -> None:
    """Excel hay ghi nhầm số phát hành của GCN cũ (của chủ đầu tư) vào cột Mã phát hành: dừng trước khi Lưu."""
    if so_moi and _chuan(re.sub(r"\s", "", str(gcn.get("soPhatHanh") or ""))) == _chuan(re.sub(r"\s", "", so_moi)):
        raise RuntimeError(f"Mã phát hành {so_moi} trong Excel là số của GCN cũ của thửa: cần số phát hành GCN mới")


def chon_tai_khoan(ds: dict[str, str], ten: str, nguoi_chon: str = "") -> str:
    """Cán bộ XL trong Excel là tài khoản hoặc đuôi họ tên; phải khớp đúng một người nhận bước Thụ lý.
    Khớp nhiều người thì lấy nguoi_chon (tài khoản chọn trên màn hình) nếu người đó nằm trong số khớp."""
    khop = [tk for tk, ho_ten in ds.items() if tk.strip() == ten.strip() or khop_duoi_ten(ho_ten, ten)]
    if nguoi_chon in khop and len(khop) > 1:
        return nguoi_chon
    if len(khop) != 1:
        raise RuntimeError(f"Cán bộ xử lý '{ten}' khớp {len(khop)} tài khoản nhận bước Thụ lý")
    return khop[0]


def buoc_cua_ho_so(r: dict) -> BuocHoSo:
    """Bước của một dòng kết quả tra cứu hồ sơ. Giá trị StateName, TacVuDaXuLy, daTra đối chiếu trace 11/2026 và MPLIS 16/12/2026."""
    tac_vu = set(str(r.get("TacVuDaXuLy") or "").split("|"))
    if r.get("daTra") is True:
        return BuocHoSo.DA_TRA
    if "ChuyenQuyenTronGiay" in tac_vu:
        return BuocHoSo.DA_CHUYEN_QUYEN
    if r.get("StateName") == "ThuLyHoSo":
        return BuocHoSo.THU_LY
    if r.get("StateName") == "TiepNhan":
        return BuocHoSo.DA_GAN_GCN if "XuLyHoSo" in tac_vu else BuocHoSo.CHUA_GAN_GCN
    return BuocHoSo.KHAC


def so_gcn_da_gan(kq: dict) -> int:
    """Số GCN đã gắn vào hồ sơ. MPLIS không trả lời rõ thì báo lỗi: đoán là chưa gắn sẽ gắn hai lần."""
    if kq.get("success") is not True or not isinstance(kq.get("value"), dict):
        raise RuntimeError(f"Không đọc được GCN đã gắn vào hồ sơ: {kq.get('Error') or kq.get('message') or kq.get('status') or ''}")
    return len(_ds(((kq["value"].get("thanhPhanHoSo") or {}).get("ThanhPhanHoSoTruocBienDong") or {}).get("ListGiayChungNhan")))


def than_chuyen(quy_trinh: str, id_ho_so: str, process_id: str, tai_khoan: str) -> dict:
    return {"schemaCode": f"QD_1_012787_{quy_trinh}", "processId": process_id, "commandName": "Chuyển phân công",
            "hoSoTiepNhanId": id_ho_so, "userName": tai_khoan, "moveToState": None, "ghiChuChuyenViec": ""}
