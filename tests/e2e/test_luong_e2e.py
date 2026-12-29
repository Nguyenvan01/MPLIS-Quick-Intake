"""Hai luồng chuyển nhượng chạy thật qua LuongRunner + PlaywrightMplis trên MPLIS giả (Chromium headless, không ra mạng).

Chạy: uv run pytest -q -m e2e
"""
from __future__ import annotations

from dataclasses import replace

import pytest

from tiep_nhan.core.batch import nap_lo_luong
from tiep_nhan.core.chuyen_thue import THUE, can_chuyen_thue
from tiep_nhan.core.luong_runner import LuongRunner
from tiep_nhan.core.state import TrangThai

from ..test_luong import CHONG, DONG_CC, DONG_LK_THUE, DONG_NN, VO, cau_hinh, tao_file
from .mplis_gia import TO_CHUC_DUNG

pytestmark = pytest.mark.e2e

CC_2 = dict(DONG_CC, ma_can_ho="T1-01.02", ma_phat_hanh="TT 00000002")
NN_2 = dict(DONG_NN, so_thua=1076, gcn_cu="Giấy chứng nhận quyền sử dụng đất mang số phát hành: BC 000002 được UBND huyện X cấp")  # mỗi thửa một GCN (BR-03)


def nap(tmp_path, ma: str, dong: list[dict]):
    cfg = cau_hinh(ma)
    lo = nap_lo_luong(tao_file(tmp_path, cfg, dong), cfg)
    assert not [v for v in lo.van_de if v.muc == "loi"] and len(lo.dong) == len(dong)
    return cfg, lo.dong


def chay(m, cfg, dong, store, dry: bool = False) -> list[tuple]:
    ev: list[tuple] = []
    LuongRunner(cfg, dong, m, store, dry_run=dry, on_event=lambda *e: ev.append(e)).run()
    return [e for e in ev if e[1] != "Đang chạy"]


def _chung_phieu_chuyen(gia, hs, so_phieu, ma_ho_so, loai_ho_so, loai_de_nghi, phap_ly, so_gcn):
    pc = gia.ghi(hs, "phieu_chuyen")
    assert (pc["soPhieuChuyen"], pc["maHoSo"], pc["maVachGCN"]) == (so_phieu, ma_ho_so, "0")
    assert (pc["loaiBienDong"], pc["loaiHoSo"], pc["hoSoPhapLy"], pc["soVaoSoGCN"]) == (loai_ho_so, loai_de_nghi, phap_ly, so_gcn)
    assert "trinh_ky" not in hs["ghi"]  # không trình ký phiếu chuyển
    assert gia.ghi(hs, "da_xu_ly:XuLyHoSo")["daXuLy"] is True and hs["can_bo"] == "ndanh.tnmt"


# ----- Chung cư -----
def test_chung_cu_chay_that(mplis, gia, store, tmp_path):
    cfg, dong = nap(tmp_path, "chung_cu", [DONG_CC])
    ev = chay(mplis, cfg, dong, store)
    hs = gia.ho_so[0]
    bg = store.get(dong[0].key)
    assert ev[-1][1:] == ("Thành công", "Xong đến bước Cập nhật phiếu chuyển", hs["soBienNhan"])
    assert (bg.trang_thai, bg.ma_ho_so, bg.duong_dan) == (TrangThai.THANH_CONG, hs["soBienNhan"],
                                                          f"https://hye.mplis.gov.vn/dc/TiepNhanHoSo/CapNhatHoSo?id={hs['Id']}")
    tn = hs["tiep_nhan"]
    assert tn["xaId"].startswith("Phường Mỹ Hào (") and tn["quytrinh"].endswith("dưới 30 hồ sơ") and tn["hoTenNguoiNopHoSo"] == DONG_CC["ma_can_ho"]
    assert len(gia.da_goi("TiepNhanHoSo")) == 1

    vc = gia.ghi(hs, "vo_chong")
    assert {k: vc["chong"][k] for k in ("hoTen", "namSinh", "soGiayTo", "gioiTinh", "loaiGiayToTuyThanId")} == \
        {"hoTen": "Nguyễn Văn Thử", "namSinh": "1990", "soGiayTo": CHONG, "gioiTinh": True, "loaiGiayToTuyThanId": "Căn cước công dân"}
    assert {k: vc["vo"][k] for k in ("hoTen", "namSinh", "soGiayTo", "gioiTinh", "loaiGiayToTuyThanId")} == \
        {"hoTen": "Trần Thị Mẫu", "namSinh": "1991", "soGiayTo": VO, "gioiTinh": False, "loaiGiayToTuyThanId": "Căn Cước"}
    ch = gia.ghi(hs, "can_ho")
    assert ch["nhaChungCuId"].startswith("Toà nhà T1 /")
    assert (ch["tenCanHo"], ch["soHieuCanHo"], ch["dienTichSan"], ch["dienTichSuDung"], ch["inTheoTenCanHo"]) == \
        ("Căn hộ chung cư số T1-01.01", "T1-01.01", "46.41", "42.58", True)
    assert "luu_dang_ky" in hs["ghi"] and "hoan_tat_dk" in hs["ghi"]
    g = gia.ghi(hs, "gcn")
    assert (g["donViCap"], g["soVaoSo"], g["soPhatHanh"], g["tenNguoiKy"]) == ("VP", "VP", "TT 00000001", mplis.settings.nguoi_ky)
    assert g["tick"] == ["Chủ sử dụng", "Nguyễn Văn Thử", "Trần Thị Mẫu", "Tài sản", "Căn hộ T1-01.01"]

    _chung_phieu_chuyen(gia, hs, "16", "H00.00-000000-0001", "Cấp giấy chứng nhận lần đầu", "Cấp GCN quyền sử dụng đất",
                        "Hợp đồng mua bán căn hộ", "")
    nb = gia.ghi(hs, "nguoi_ban")
    assert (nb["dong_so"], nb["hoTen"], nb["loaiGiayTo"], nb["soGiayTo"], nb["maSoThue"], nb["diaChi"]) == \
        (-1, "CÔNG TY THỬ", "Giấy chứng nhận kinh doanh", "0000000001", "0000000001", "Xã A, tỉnh B")
    assert "thua_dat" in hs["ghi"]
    assert (gia.ghi(hs, "mdsd")["maDuong"], gia.ghi(hs, "mdsd")["maDoanDuong"]) == ("Khu đô thị Thử", "Đường Thử")
    vt = gia.ghi(hs, "vi_tri")
    assert (vt["viTriHienTai"], vt["giaDatTheoBangGia"], vt["heSoDieuChinh"]) == ("vitri_1", "25000000", "1.15")
    nha = gia.ghi(hs, "nha")
    assert (nha["capNha"], nha["loaiNha"], nha["namHoanCong"]) == \
        ("Nhà chung cư - Cấp II", "Nhà chung cư 10< số tầng <=15 không có tầng hầm", "2025")
    assert (nha["dienTichXayDung"], nha["dienTichSan"], nha["dienTichSoHuuRieng"]) == ("46.41", "42.58", "42.58")


def test_chung_cu_chay_thu_khong_luu(mplis, gia, store, tmp_path):
    cfg, dong = nap(tmp_path, "chung_cu", [DONG_CC])
    ev = chay(mplis, cfg, dong, store, dry=True)
    assert [e[1] for e in ev] == ["Chạy thử"]
    assert not gia.da_goi("TiepNhanHoSo") and not gia.ho_so
    assert store.get(dong[0].key).trang_thai is TrangThai.CHO


def test_chung_cu_hop_ngoai_y_sau_luu_thi_can_kiem_tra_va_chay_dong_sau(mplis, gia, store, tmp_path):
    cfg, dong = nap(tmp_path, "chung_cu", [DONG_CC, CC_2])
    loi = "Thửa đất đang bị ngăn chặn, không thể cập nhật đơn đăng ký"
    gia.hop_ngoai_y[(1, "luu_dang_ky")] = loi
    chay(mplis, cfg, dong, store)
    bg1, bg2 = store.get(dong[0].key), store.get(dong[1].key)
    assert bg1.trang_thai is TrangThai.CAN_KIEM_TRA and bg1.ma_ho_so == gia.ho_so[0]["soBienNhan"]
    assert bg1.ghi_chu.startswith(f"Dòng {dong[0].excel_row}, bước 'Lưu thông tin đăng ký': MPLIS thông báo ở bước sau khi bấm: ")
    assert loi in bg1.ghi_chu
    assert "gcn" not in gia.ho_so[0]["ghi"]  # dừng ngay, không làm bước sau
    assert bg2.trang_thai is TrangThai.THANH_CONG and bg2.ma_ho_so == gia.ho_so[1]["soBienNhan"]
    assert gia.ghi(gia.ho_so[1], "can_ho")["soHieuCanHo"] == "T1-01.02"


# ----- Đất nông nghiệp -----
def test_dat_nong_nghiep_chay_that(mplis, gia, store, tmp_path):
    cfg, dong = nap(tmp_path, "dat_nong_nghiep", [DONG_NN])
    ev = chay(mplis, cfg, dong, store)
    hs = gia.ho_so[0]
    bg = store.get(dong[0].key)
    assert ev[-1][1] == "Thành công", ev
    assert (bg.trang_thai, bg.ma_ho_so) == (TrangThai.THANH_CONG, hs["soBienNhan"])
    tn = hs["tiep_nhan"]
    assert tn["xaId"] == "Xã Mễ Sở (huyện Văn Giang cũ)" and "_đối với thủ tục chuyển đổi" in tn["quytrinh"]
    assert (tn["thua"]["soThuTuThua"], tn["thua"]["soHieuToBanDo"]) == (1075, 57)
    assert (tn["hoTenNguoiNopHoSo"], tn["giayChungMinh"], tn["diachi"]) == ("CÔNG TY THỬ", "0000000002", "Xã A, tỉnh B")  # người dùng chốt 22/12/2026: người nộp là công ty (R, T, U)
    assert tn["diaChiTaiSan"] == hs["thua"]["diaChi"]  # hộp "Cập nhật địa chỉ tài sản": đã bấm Đồng ý
    # popup GCN: MPLIS tích sẵn BC 000009; tool bỏ tích và chỉ chọn số phát hành ghi ở cột L
    assert gia.ghi(hs, "AddGiayChungNhanVaoThanhPhanHoSo")["soPhatHanh"] == ["BC 000001"]
    assert "thanh_phan" in hs["ghi"]
    b1 = gia.ghi(hs, "chuyen_quyen_buoc_1")
    assert (b1["toChucId"], b1["kieuChuyenQuyen"]) == (TO_CHUC_DUNG, "Chuyển nhượng quyền sử dụng đất")  # dòng giống hệt đầu tiên
    b2 = gia.ghi(hs, "chuyen_quyen_buoc_2")
    assert (b2["inXacNhan"], b2["inXacNhanThuHoi"]) == (True, False)
    assert {"chuyen_quyen_buoc_3", "chuyen_quyen_buoc_4", "da_xu_ly:ChuyenQuyenTronGiay"} <= set(hs["ghi"])

    _chung_phieu_chuyen(gia, hs, "50", "H00.00-000000-0006", "Chuyển nhượng quyền sử dụng đất", "Chuyển nhượng",
                        "Hợp đồng chuyển nhượng", "CS 00123")  # Số GCN giữ nguyên
    nm = gia.ghi(hs, "nguoi_mua")
    assert (nm["hoTen"], nm["loaiGiayTo"], nm["soGiayTo"], nm["maSoThue"], nm["diaChi"]) == \
        ("CÔNG TY THỬ", "Giấy chứng nhận kinh doanh", "0000000002", "0000000002", "Xã A, tỉnh B")
    assert [(x["dong_so"], x["hoTen"], x["soGiayTo"]) for x in hs["ghi"]["nguoi_ban"]] == \
        [(0, "Lê Văn Bán", CHONG), (1, "Phạm Thị Bán", VO)]  # Chỉnh sửa → Cập nhật không sửa
    assert (gia.ghi(hs, "mdsd")["maDuong"], gia.ghi(hs, "mdsd")["maDoanDuong"]) == ("Xã A:", "Thuộc địa bàn xã A")
    vt = gia.ghi(hs, "vi_tri")
    assert (vt["viTriHienTai"], vt["giaDatTheoBangGia"], vt["heSoDieuChinh"]) == ("", "125000", "")
    assert "nha" not in hs["ghi"]
    assert gia.ghi(hs, "phieu_chuyen")["thuNhapCaNhan"] is True  # người dùng dặn 23/12/2026: mọi hồ sơ Đất NN tích TNCN


def test_dat_nong_nghiep_ten_cot_b_khac_mplis_van_chay(mplis, gia, store, tmp_path):
    """Người dùng chốt 02/12/2026: tên người chuyển nhượng ở cột B được phép khác tên MPLIS lấy từ GCN cũ
    (người bán trên phiếu chuyển): không kiểm, tool chạy tiếp và giữ tên MPLIS."""
    khac = DONG_NN["ben_chuyen"].replace("Lê Văn Bán", "Lê Văn Khác").replace("Phạm Thị Bán", "Phạm Thị Khác")
    cfg, dong = nap(tmp_path, "dat_nong_nghiep", [dict(DONG_NN, ben_chuyen=khac)])
    ev = chay(mplis, cfg, dong, store)
    hs = gia.ho_so[0]
    assert ev[-1][1] == "Thành công", ev
    assert [x["hoTen"] for x in hs["ghi"]["nguoi_ban"]] == ["Lê Văn Bán", "Phạm Thị Bán"]


def test_xa_trung_ten_xa_cu_thi_chon_theo_ma_xa_2_cap(mplis, gia, store, tmp_path):
    """Ô Phường/Xã MPLIS có cả 'xã Như Quỳnh (xã Đình Dù…)' (12004, xã 2 cấp) và 'TT Như Quỳnh' (11986, cũ):
    chọn theo mã trong danh_muc.toml [xa] (người dùng chốt 15/12/2026)."""
    cfg, dong = nap(tmp_path, "dat_nong_nghiep", [dict(DONG_NN, dia_chi_ben_chuyen="Xã Như Quỳnh, tỉnh Hưng Yên")])
    ev = chay(mplis, cfg, dong, store)
    assert ev[-1][1] == "Thành công", ev
    assert gia.ho_so[0]["tiep_nhan"]["xaId"] == "xã Như Quỳnh (xã Đình Dù - huyện Văn Lâm cũ)"


def test_luu_xong_ma_mplis_con_dang_xu_ly_lau_van_giu_so_bien_nhan(mplis, gia, store, tmp_path):
    """MPLIS báo lưu thành công nhưng "Đang xử lý..." còn hiện lâu hơn thời gian chờ thường: tool phải chờ tiếp và giữ số
    biên nhận, không báo lỗi bước Lưu (hồ sơ đã có trên MPLIS mà tool mất mã, dòng 11 ngày 02/12/2026)."""
    mplis.page.add_init_script("""(() => { const f = window.fetch; window.fetch = async (...a) => {
        const r = await f(...a);
        if (String(a[0]).includes('/DangKyAjax/TiepNhanHoSo')) {
            const d = document.createElement('div'); d.textContent = 'Đang xử lý...'; document.body.append(d);
            setTimeout(() => d.remove(), 6000);
        }
        return r; }; })()""")
    cfg, dong = nap(tmp_path, "dat_nong_nghiep", [DONG_NN])
    ev = chay(mplis, cfg, dong, store)
    bg = store.get(dong[0].key)
    assert ev[-1][1] == "Thành công", ev
    assert bg.ma_ho_so == gia.ho_so[0]["soBienNhan"]


def test_dat_nong_nghiep_chay_thu_khong_luu(mplis, gia, store, tmp_path):
    cfg, dong = nap(tmp_path, "dat_nong_nghiep", [DONG_NN])
    ev = chay(mplis, cfg, dong, store, dry=True)
    assert [e[1] for e in ev] == ["Chạy thử"], ev
    assert gia.da_goi("AdvancedSearchThuaDat") and not gia.da_goi("TiepNhanHoSo") and not gia.ho_so
    assert store.get(dong[0].key).trang_thai is TrangThai.CHO


def test_dat_nong_nghiep_hop_ngoai_y_sau_luu_thi_can_kiem_tra_va_chay_dong_sau(mplis, gia, store, tmp_path):
    cfg, dong = nap(tmp_path, "dat_nong_nghiep", [DONG_NN, NN_2])
    loi = "Phiên làm việc của bạn đã kết thúc"
    gia.hop_ngoai_y[(1, "vi_tri")] = loi
    chay(mplis, cfg, dong, store)
    bg1, bg2 = store.get(dong[0].key), store.get(dong[1].key)
    assert bg1.trang_thai is TrangThai.CAN_KIEM_TRA and bg1.ma_ho_so == gia.ho_so[0]["soBienNhan"]
    assert bg1.ghi_chu.startswith(f"Dòng {dong[0].excel_row}, bước 'Phiếu chuyển: thửa đất': MPLIS thông báo ở bước sau khi bấm: ")
    assert loi in bg1.ghi_chu and "phieu_chuyen" not in gia.ho_so[0]["ghi"]
    assert bg2.trang_thai is TrangThai.THANH_CONG and gia.ho_so[1]["tiep_nhan"]["thua"]["soThuTuThua"] == 1076


def test_danh_sach_nguoi_xu_ly_rong_thi_tai_lai_nhieu_lan(mplis, gia, store, tmp_path):
    """MPLIS thỉnh thoảng trả danh sách người xử lý rỗng: bấm Tải lại danh sách tài khoản (tối đa 3 lần) như người dùng."""
    cfg, dong = nap(tmp_path, "dat_nong_nghiep", [DONG_NN])
    gia.ds_can_bo_rong = 3  # lần mở hộp + 2 lần tải lại đầu đều rỗng
    ev = chay(mplis, cfg, dong, store)
    assert ev[-1][1] == "Thành công", ev
    assert gia.ds_can_bo_rong == 0 and gia.ho_so[0]["can_bo"]


def test_hop_thong_bao_trong_thi_bam_dong_y_roi_chay_tiep(mplis, gia, store, tmp_path):
    """Hộp THÔNG BÁO không có nội dung (MPLIS hiện khi trang chưa tải xong): bấm Đồng ý rồi chạy tiếp, không dừng dòng."""
    cfg, dong = nap(tmp_path, "dat_nong_nghiep", [DONG_NN])
    gia.hop_trong.add((1, "thanh_phan"))
    ev = chay(mplis, cfg, dong, store)
    assert ev[-1][1] == "Thành công", ev
    assert "phieu_chuyen" in gia.ho_so[0]["ghi"]


def test_nut_buoc_sau_xe_dich_luc_dang_bam_van_sang_buoc(mplis, gia, store, tmp_path):
    """Nội dung bước hiện trễ đẩy nút Bước sau xuống đúng lúc nhấn chuột: cú bấm không được mất (gặp khi chạy e2e 16/12/2026)."""
    cfg, dong = nap(tmp_path, "dat_nong_nghiep", [DONG_NN])
    mplis.page.add_init_script("""addEventListener('mousedown', e => {
        const nut = e.target.closest('[data-lam=buocSau]');
        if (nut) nut.parentElement.style.paddingTop = '80px'; }, true);""")
    ev = chay(mplis, cfg, dong, store)
    assert ev[-1][1] == "Thành công", ev


def test_dat_nong_nghiep_chay_tiep_tu_buoc_loi_khong_tao_ho_so_moi(mplis, gia, store, tmp_path):
    """Dòng Cần kiểm tra (đã Lưu, dừng ở bước sau): sửa xong chạy lại thì mở đúng hồ sơ, làm lại bước lỗi rồi đi tiếp."""
    cfg, dong = nap(tmp_path, "dat_nong_nghiep", [DONG_NN])
    gia.hop_ngoai_y[(1, "thanh_phan")] = "Phiên làm việc của bạn đã kết thúc"
    chay(mplis, cfg, dong, store)
    assert store.get(dong[0].key).trang_thai is TrangThai.CAN_KIEM_TRA and "thanh_phan" not in gia.ho_so[0]["ghi"]
    gia.hop_ngoai_y.clear()
    mplis.page.goto("about:blank")  # như mở tool lại: trang đang ở chỗ khác
    ev = chay(mplis, cfg, dong, store)
    bg = store.get(dong[0].key)
    assert ev[-1][1] == "Thành công", ev
    assert len(gia.ho_so) == 1 and len(gia.da_goi("TiepNhanHoSo")) == 1 and bg.ma_ho_so == gia.ho_so[0]["soBienNhan"]
    assert gia.ghi(gia.ho_so[0], "vi_tri")["giaDatTheoBangGia"] == "125000" and "phieu_chuyen" in gia.ho_so[0]["ghi"]


def test_dat_nong_nghiep_thua_dang_co_ho_so_thi_khong_tao_lai(mplis, gia, store, tmp_path):
    """Chạy lại với bộ trạng thái mới (vd máy khác): thửa đã có hồ sơ chưa trả trên MPLIS thì dừng trước khi tạo."""
    cfg, dong = nap(tmp_path, "dat_nong_nghiep", [DONG_NN])
    assert chay(mplis, cfg, dong, store)[-1][1] == "Thành công"
    from tiep_nhan.core.state import StateStore
    ev = chay(mplis, cfg, dong, StateStore(tmp_path / "moi.sqlite3"))
    assert len(gia.ho_so) == 1 and [e[1] for e in ev] == ["Lỗi"], ev
    assert f"{gia.ho_so[0]['soBienNhan']} (ThuLyHoSo)" in ev[0][2]


def test_hop_nguoi_thu_hai_xoa_trang_dung_luc_dat_nam_sinh_thi_dien_lai(mplis, gia, store, tmp_path):
    """Hộp người vợ tự dựng lại ngay khi tool đặt Năm sinh (trước khi Lưu): điền lại từ đầu, không báo lỗi."""
    mplis.page.add_init_script("window.GIA_XOA_KHI = 'change'")
    cfg, dong = nap(tmp_path, "chung_cu", [DONG_CC])
    assert chay(mplis, cfg, dong, store)[-1][1] == "Thành công"
    vo = gia.ghi(gia.ho_so[0], "vo_chong")["vo"]
    assert (vo["namSinh"], vo["soGiayTo"]) == ("1991", VO) and vo["hoTen"]


def test_chung_cu_can_da_co_gcn_thi_khong_tao_lai(mplis, gia, store, tmp_path):
    """Chạy lại với bộ trạng thái mới (máy khác): số phát hành của căn đã cấp trên MPLIS thì dừng trước khi tạo.
    Không chặn theo Mã hồ sơ: một mã có nhiều căn."""
    cfg, dong = nap(tmp_path, "chung_cu", [DONG_CC])
    assert chay(mplis, cfg, dong, store)[-1][1] == "Thành công"
    from tiep_nhan.core.state import StateStore
    ev = chay(mplis, cfg, dong, StateStore(tmp_path / "moi.sqlite3"))
    assert len(gia.ho_so) == 1 and [e[1] for e in ev] == ["Lỗi"], ev
    assert "đã cấp trên MPLIS" in ev[0][2]


def test_so_phieu_chuyen_da_dung_thi_lay_so_mplis_va_khong_lap_phieu_lan_hai(mplis, gia, store, tmp_path):
    """Số phiếu ở Excel đã có trên MPLIS: Đồng ý thông báo → "Lấy số phiếu chuyển" → Cập nhật lại. Hồ sơ đã có phiếu: không lập thêm."""
    gia.so_phieu_da_dung = {str(DONG_CC["so_phieu_chuyen"])}
    cfg, dong = nap(tmp_path, "chung_cu", [DONG_CC])
    assert chay(mplis, cfg, dong, store)[-1][1] == "Thành công"
    hs = gia.ho_so[0]
    assert [x["soPhieuChuyen"] for x in hs["ghi"]["phieu_chuyen"]] == ["900"]  # lần với số trùng bị từ chối, không ghi
    with pytest.raises(RuntimeError, match="đã có phiếu chuyển"):
        mplis.buoc("chung_cu", "lap_phieu_chuyen", dong[0], {"ma_ho_so": hs["soBienNhan"]})


def test_mplis_khong_cap_so_phieu_thi_can_kiem_tra_ghi_nguyen_van(mplis, gia, store, tmp_path):
    gia.so_phieu_da_dung = {str(DONG_CC["so_phieu_chuyen"])}
    gia.loi_lay_so = "Chưa cấu hình kho số phiếu chuyển"
    cfg, dong = nap(tmp_path, "chung_cu", [DONG_CC])
    ev = chay(mplis, cfg, dong, store)
    assert ev[-1][1] == "Cần kiểm tra" and "MPLIS không cấp được số phiếu chuyển: Chưa cấu hình kho số phiếu chuyển" in ev[-1][2]
    assert "phieu_chuyen" not in gia.ho_so[0]["ghi"]  # không lưu phiếu với số trùng


def test_kiem_tren_mplis_dat_nong_nghiep(mplis, gia, store, tmp_path):
    """Chỉ đọc: thửa 1075/57 (MPLIS 696, GCN hiện hành BC 000009) Excel 690 → sửa; thửa 1076/57 Excel 500 → CẦN XEM."""
    from openpyxl import load_workbook

    from tiep_nhan.core.kiem_mplis import kiem_lo
    gcn_hien_hanh = "Giấy chứng nhận quyền sử dụng đất mang số phát hành: BC 000009 được UBND huyện X cấp"
    cfg, _dong = nap(tmp_path, "dat_nong_nghiep", [dict(DONG_NN, dien_tich=690, gcn_cu=gcn_hien_hanh), dict(NN_2, dien_tich=500)])
    lo = nap_lo_luong(tmp_path / "dat_nong_nghiep.xlsx", cfg)
    f2, dem = kiem_lo(lo, mplis, store)
    assert dem == {"đã sửa": 1, "cần xem": 1}, dem
    ws = load_workbook(f2)[cfg.sheet]
    r = cfg.so_dong_tieu_de + 1
    assert ws[f"F{r}"].value == 696 and ws.cell(r + 1, ws.max_column).value.startswith("CẦN XEM: diện tích MPLIS 696 khác Excel 500")
    assert ws.cell(r, ws.max_column).value.endswith(" · Trọn giấy")  # loại theo diện tích sau sửa (696 = GCN)
    assert not [p for p, _ in gia.nhan if p.endswith("/__gia__/ghi") or p.endswith("/TiepNhanHoSo")]  # không lệnh ghi nào


# ----- Nhà ở liền kề, lần 2: Chuyển thuế -----
def test_lien_ke_chuyen_thue_tren_ho_so_lan_1(mplis, gia, store, tmp_path, monkeypatch):
    from tiep_nhan.mplis.pages import lien_ke
    monkeypatch.setattr(lien_ke, "THU_MUC_PHIEU", tmp_path / "phieu")
    hs = gia.them_ho_so_lien_ke()
    cfg, dong = nap(tmp_path, "lien_ke", [dict(DONG_LK_THUE, duong="Khu đô thị Thử", loai_nha="Nhà từ 4 đến 5 tầng, kết cấu khung,DTxd 90-dưới 140 m2")])
    d = replace(dong[0], key="thue|lien_ke|99|999")
    url = f"https://hye.mplis.gov.vn/dc/TiepNhanHoSo/CapNhatHoSo?id={hs['Id']}"
    ev: list[tuple] = []
    r = LuongRunner(cfg, [], mplis, store, dry_run=False, on_event=lambda *e: ev.append(e))
    r.chay_ho_so_co_san([(replace(d, gia_tri=d.gia_tri | {"hinh_thuc": "Sử dụng riêng/sở hữu riêng"}), url, hs["soBienNhan"])])
    assert ev[-1][1] == "Cần kiểm tra" and "phieu_chuyen" not in hs["ghi"], ev  # Excel sai chữ: sửa rồi chạy lại được
    r.chay_ho_so_co_san([(d, url, hs["soBienNhan"])])
    assert ev[-1][1] == "Thành công", ev
    assert len(gia.da_goi("TiepNhanHoSo")) == 0  # không tạo hồ sơ mới
    pc = gia.ghi(hs, "phieu_chuyen")
    assert (pc["soPhieuChuyen"], pc["maHoSo"], pc["maVachGCN"], pc["soVaoSoGCN"], pc["ngayVaoSo"]) == \
        ("1230", "H00.00-000000-0009", "0", "AA 00000009", "02/10/2026")
    assert (pc["loaiBienDong"], pc["loaiHoSo"], pc["hinhThucSuDungSoHuu"], pc["hoSoPhapLy"]) == \
        ("Chuyển nhượng nhà", "Chuyển nhượng", "Sử dụng/sở hữu riêng", "Hợp đồng mua bán nhà ở")
    nb = gia.ghi(hs, "nguoi_ban")
    assert (nb["dong_so"], nb["hoTen"], nb["loaiGiayTo"], nb["soGiayTo"]) == (0, "CÔNG TY THỬ", "Giấy chứng nhận kinh doanh", "0000000001")
    assert (gia.ghi(hs, "mdsd")["maDuong"], gia.ghi(hs, "mdsd")["maDoanDuong"]) == ("Khu đô thị Thử", "Đường Thử")
    vt = gia.ghi(hs, "vi_tri")
    assert (vt["viTriHienTai"], vt["giaDatTheoBangGia"], vt["heSoDieuChinh"]) == ("vitri_1", "35000000", "1.15")
    assert "thua_dat" not in hs["ghi"]  # video Liền kề: không mở và Cập nhật dòng thửa
    # video: Xem PC → tích "Hiển thị người ký là phó giám đốc" → Xuất phiếu chuyển Word
    assert [x for _, x in gia.nhan_form] == ["phoGiamDoc=1"]
    assert (tmp_path / "phieu" / f"{hs['soBienNhan']}_PhieuChuyen1158.docx").read_bytes() == b"docx gia"
    nha = gia.ghi(hs, "nha")
    assert (nha["capNha"], nha["loaiNha"], nha["nguonGocNha"]) == \
        ("Nhà ở riêng lẻ - Cấp III", "Nhà từ 4 đến 5 tầng,kết cấu khung,DTxd 90-dưới 140 m2", "Nhà dự án")
    assert "trinh_ky" not in hs["ghi"]
    assert store.get(d.key).trang_thai is TrangThai.THANH_CONG


# ----- Chuyển thuế tách khỏi Chạy thật -----
@pytest.mark.parametrize("ma, mau", [("chung_cu", DONG_CC), ("dat_nong_nghiep", DONG_NN)])
def test_chay_that_roi_chuyen_thue_thanh_hai_luot(mplis, gia, store, tmp_path, ma, mau):
    """Bước 3 tạo hồ sơ và chưa đụng tới phiếu chuyển; bước 4 mở lại đúng hồ sơ đó, lập và điền phiếu."""
    cfg, dong = nap(tmp_path, ma, [mau])
    tao, thue = cfg.tach_thue()
    ev = chay(mplis, tao, dong, store)
    assert ev[-1][1] == "Thành công", ev
    hs, bg = gia.ho_so[0], store.get(dong[0].key)
    assert can_chuyen_thue(cfg, store, dong[0].key) and "phieu_chuyen" not in hs["ghi"]
    ev = []
    LuongRunner(thue, [], mplis, store, dry_run=False, on_event=lambda *e: ev.append(e)).chay_ho_so_co_san(
        [(replace(dong[0], key=THUE + dong[0].key), bg.duong_dan, bg.ma_ho_so)])
    assert ev[-1][1] == "Thành công", ev
    assert gia.ghi(hs, "phieu_chuyen")["soPhieuChuyen"] and "mdsd" in hs["ghi"] and "trinh_ky" not in hs["ghi"]
    assert len(gia.ho_so) == 1 and len(gia.da_goi("TiepNhanHoSo")) == 1  # không tạo hồ sơ thứ hai
    assert not can_chuyen_thue(cfg, store, dong[0].key)


@pytest.mark.parametrize("so_thua, xong", [(1077, True), (1078, False)])
def test_dat_nong_nghiep_chuyen_thue_thua_hai_dong_muc_dich(mplis, gia, store, tmp_path, so_thua, xong):
    """Thửa có 2 dòng mục đích (LUC 45 m² + LUC 225 m², người dùng gửi 22/12/2026): cùng mục đích thì sửa từng dòng như nhau;
    khác mục đích (LUC + CLN) thì giá đất có thể khác nên vẫn dừng cho người chọn."""
    cfg, dong = nap(tmp_path, "dat_nong_nghiep", [dict(DONG_NN, so_thua=so_thua,
                    gcn_cu=f"Giấy chứng nhận quyền sử dụng đất mang số phát hành: BC 00{so_thua} được UBND huyện X cấp")])
    tao, thue = cfg.tach_thue()
    assert chay(mplis, tao, dong, store)[-1][1] == "Thành công"
    hs, bg = gia.ho_so[0], store.get(dong[0].key)
    ev = []
    LuongRunner(thue, [], mplis, store, dry_run=False, on_event=lambda *e: ev.append(e)).chay_ho_so_co_san(
        [(replace(dong[0], key=THUE + dong[0].key), bg.duong_dan, bg.ma_ho_so)])
    if xong:
        assert ev[-1][1] == "Thành công", ev
        assert len(hs["ghi"]["mdsd"]) == 2 and len(hs["ghi"]["vi_tri"]) == 2
        assert {x["maDuong"] for x in hs["ghi"]["mdsd"]} == {gia.ghi(hs, "mdsd")["maDuong"]}
    else:
        assert ev[-1][1] != "Thành công" and "khác mục đích" in str(ev[-1]), ev
        assert "mdsd" not in hs["ghi"]


# ----- Đất nông nghiệp nhiều thửa (6.21) -----
NN_HAI = dict(DONG_NN, stt=1, so_thua=849, so_to=5, dien_tich=193, loai_dat="Đất chuyên trồng lúa",
              gcn_cu="Giấy chứng nhận quyền sử dụng đất mang số phát hành: BC 000849 được cấp")
NN_HAI_TIEP = {"so_thua": 825, "so_to": 5, "dien_tich": 523}  # dòng không STT: thửa tiếp theo của hồ sơ trên


def _nap_gop(tmp_path, dong: list[dict]):
    cfg = cau_hinh("dat_nong_nghiep")
    lo = nap_lo_luong(tao_file(tmp_path, cfg, dong), cfg)
    assert not [v for v in lo.van_de if v.muc == "loi"], lo.van_de
    return cfg, lo.dong


def test_dat_nong_nghiep_tron_giay_hai_thua(mplis, gia, store, tmp_path):
    """GCN có đúng hai thửa trong Excel: trọn giấy; phiếu chuyển: Cập nhật cả 2 thửa, 4 dòng mục đích, 4 dòng vị trí."""
    cfg, dong = _nap_gop(tmp_path, [NN_HAI, NN_HAI_TIEP])
    assert len(dong) == 1 and len(dong[0].thua) == 2
    ev = chay(mplis, cfg, dong, store)
    hs = gia.ho_so[0]
    assert ev[-1][1] == "Thành công", ev
    assert gia.da_goi("GetGiayChungNhanById") and "da_xu_ly:ChuyenQuyenTronGiay" in hs["ghi"]
    assert [x["dienTich"] for x in hs["ghi"]["thua_dat"]] == ["193", "523"]
    assert len(hs["ghi"]["mdsd"]) == 4 and len(hs["ghi"]["vi_tri"]) == 4
    assert {x["giaDatTheoBangGia"] for x in hs["ghi"]["vi_tri"]} == {"125000"}
    assert gia.ghi(hs, "phieu_chuyen")["thuNhapCaNhan"] is True


def test_dat_nong_nghiep_tncn_da_tich_thi_khong_bo_tich(mplis, gia, store, tmp_path):
    gia.tncn_san = True
    cfg, dong = nap(tmp_path, "dat_nong_nghiep", [DONG_NN])
    ev = chay(mplis, cfg, dong, store)
    assert ev[-1][1] == "Thành công", ev
    assert gia.ghi(gia.ho_so[0], "phieu_chuyen")["thuNhapCaNhan"] is True


# ----- Đất nông nghiệp một phần giấy: GCN có 824 + 722, Excel chỉ 824 (video 23/12/2026) -----
NN_MOT = dict(DONG_NN, so_thua=824, so_to=5, dien_tich=214, loai_dat="Đất chuyên trồng lúa",
              gcn_cu="Giấy chứng nhận quyền sử dụng đất mang số phát hành: BC 000824 được cấp")


def test_dat_nong_nghiep_mot_phan_giay(mplis, gia, store, tmp_path):
    cfg, dong = nap(tmp_path, "dat_nong_nghiep", [NN_MOT])
    ev = chay(mplis, cfg, dong, store)
    hs = gia.ho_so[0]
    assert ev[-1][1] == "Thành công", ev
    assert "da_xu_ly:ChuyenQuyenMotPhanGiay" in hs["ghi"] and "da_xu_ly:ChuyenQuyenTronGiay" not in hs["ghi"]
    b1 = gia.ghi(hs, "chuyen_quyen_buoc_1")
    assert (b1["toChucId"], b1["thua"]) == (TO_CHUC_DUNG, [[5, 824]])  # cây tích sẵn cả 722: tool bỏ tích
    assert [x["don"] for x in hs["ghi"]["luu_don"]] == [1]  # đơn của công ty, qua hộp cảnh báo bấm Tiếp tục
    assert [x["dong_so"] for x in hs["ghi"]["xoa_mua"]] == [1, 0]  # xóa 2 chủ cũ từ dưới lên
    nm = gia.ghi(hs, "nguoi_mua")
    assert (nm["dong_so"], nm["hoTen"], nm["loaiGiayTo"], nm["soGiayTo"], nm["maSoThue"], nm["diaChi"]) == \
        (-1, "CÔNG TY THỬ", "Giấy chứng nhận kinh doanh", "0000000002", "0000000002", "Xã A, tỉnh B")
    # Thêm người mua làm hộp người bán kẹt ĐVHC 3 cấp, Xã trống (MPLIS thật 24/12/2026): tool chuyển về 2 cấp rồi mới Cập nhật
    nb = hs["ghi"]["nguoi_ban"]
    assert [x["dong_so"] for x in nb] == list(range(len(nb))) and nb and {x["maXa"] for x in nb} == {"xã Như Quỳnh"}
    assert len(hs["ghi"]["xoa_thua"]) == 1
    th = gia.ghi(hs, "them_thua")
    assert (th["soThuTuThua"], th["soHieuToBanDo"], th["dienTich"], th["diaChi"], th["maXa"]) == \
        ("824", "5", "214", "Xã Mễ Sở, tỉnh Hưng Yên", "Xã Mễ Sở (huyện Văn Giang cũ)")
    md = gia.ghi(hs, "them_mdsd")
    assert (md["maDuong"], md["maDoanDuong"], md["mucDichSuDung"]) == ("Xã A:", "Thuộc địa bàn xã A", "LUC (Đất chuyên trồng lúa)")
    assert gia.ghi(hs, "them_vi_tri")["giaDatTheoBangGia"] == "125000"
    assert not {"thua_dat", "mdsd", "vi_tri"} & set(hs["ghi"])  # không Chỉnh sửa như trọn giấy
    assert gia.ghi(hs, "phieu_chuyen")["thuNhapCaNhan"] is True


def test_mot_phan_tai_san_chuyen_quyen_sai_thi_dung(mplis, gia, store, tmp_path):
    """'Danh sách tài sản chuyển quyền' vẫn có 722 sau khi chọn: Cần kiểm tra, không bấm Bước sau."""
    gia.ts_san = ["5|722"]
    cfg, dong = nap(tmp_path, "dat_nong_nghiep", [NN_MOT])
    chay(mplis, cfg, dong, store)
    bg = store.get(dong[0].key)
    assert bg.trang_thai is TrangThai.CAN_KIEM_TRA
    assert "Danh sách tài sản chuyển quyền có 722(5), 824(5), Excel cần 824(5)" in bg.ghi_chu
    assert "chuyen_quyen_buoc_1" not in gia.ho_so[0]["ghi"]


def test_mot_phan_khung_don_ve_tre_van_luu_dung_don_cong_ty(mplis, gia, store, tmp_path):
    """Bước 3: đơn công ty đứng đầu, khung chủ/tài sản còn hiện đơn bấm trước một lúc (không lớp chờ): không lưu nhầm đơn chủ cũ."""
    gia.don_tre = True
    cfg, dong = nap(tmp_path, "dat_nong_nghiep", [NN_MOT])
    chay(mplis, cfg, dong, store)
    assert store.get(dong[0].key).trang_thai is TrangThai.THANH_CONG, store.get(dong[0].key).ghi_chu
    assert [x["don"] for x in gia.ho_so[0]["ghi"]["luu_don"]] == [0]  # đơn 0 là công ty khi don_tre


def test_mot_phan_khong_thay_dong_thua_thi_dung(mplis, gia, store, tmp_path, monkeypatch):
    """Cột Số tờ cấu hình sai: không tìm thấy dòng thửa để gắn mục đích → dừng, không Thêm vào dòng MPLIS đang chọn."""
    monkeypatch.setitem(mplis.L.data["luong"], "thua_cot_so_to", 3)  # cột Diện tích: vẫn đọc ra số
    cfg, dong = nap(tmp_path, "dat_nong_nghiep", [NN_MOT])
    chay(mplis, cfg, dong, store)
    bg = store.get(dong[0].key)
    assert bg.trang_thai is TrangThai.CAN_KIEM_TRA
    assert "Excel cần 5|824" in bg.ghi_chu and "them_mdsd" not in gia.ho_so[0]["ghi"]
