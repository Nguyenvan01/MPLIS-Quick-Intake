"""Tách Chuyển thuế (bước 4) khỏi Chạy thật (bước 3) cho mọi loại hồ sơ."""
from __future__ import annotations

import pytest

from tiep_nhan.core.chuyen_thue import THUE, can_chuyen_thue, da_chuyen_thue
from tiep_nhan.core.luong_runner import LuongRunner
from tiep_nhan.core.state import StateStore, TrangThai
from tiep_nhan.mplis.fake import FakeLuong

from .test_luong import DONG_CC, cau_hinh, tao_file


@pytest.fixture
def store(tmp_path):
    return StateStore(tmp_path / "s.sqlite3")


@pytest.mark.parametrize("ma, cuoi", [("chung_cu", "hoan_tat_dang_ky"), ("dat_nong_nghiep", "hoan_tat_chuyen_quyen")])
def test_tach_cac_buoc_thue_khoi_chay_that(ma, cuoi):
    cfg = cau_hinh(ma)
    tao, thue = cfg.tach_thue()
    assert tao.buoc + thue.buoc == cfg.buoc and tao.buoc[-1] == cuoi
    assert thue.buoc[0] == "lap_phieu_chuyen" and "luu_ho_so" in tao.buoc


def test_luong_chi_co_buoc_thue_thi_phan_tao_rong():
    tao, thue = cau_hinh("lien_ke").tach_thue()
    assert tao.buoc == () and thue.buoc[0] == "lap_phieu_chuyen"


def test_chay_that_roi_chuyen_thue_mo_dung_ho_so_da_tao(store, tmp_path):
    from tiep_nhan.core.batch import nap_lo_luong
    cfg = cau_hinh("chung_cu")
    tao, thue = cfg.tach_thue()
    d = nap_lo_luong(tao_file(tmp_path, cfg, [DONG_CC]), cfg).dong[0]
    port = FakeLuong()
    LuongRunner(tao, [d], port, store, dry_run=False).run()
    assert "lap_phieu_chuyen" not in [b for _, b in port.goi] and port.so_lan_luu == 1
    assert can_chuyen_thue(cfg, store, d.key) and not da_chuyen_thue(cfg, store, d.key)
    from dataclasses import replace
    bg = store.get(d.key)
    LuongRunner(thue, [], port, store, dry_run=False).chay_ho_so_co_san([(replace(d, key=THUE + d.key), bg.duong_dan, bg.ma_ho_so)])
    assert port.so_lan_luu == 1 and port.mo == [bg.duong_dan] and port.goi[-1][1] == "cap_nhat_phieu_chuyen"
    assert da_chuyen_thue(cfg, store, d.key) and not can_chuyen_thue(cfg, store, d.key)


def test_ho_so_ban_cu_da_lam_ca_thue_thi_khong_chuyen_lai(store):
    """Bản 0.6.7 trở về trước làm thuế luôn trong Chạy thật: ghi chú "Xong đến bước Cập nhật phiếu chuyển"."""
    cfg = cau_hinh("dat_nong_nghiep")
    store.mark("k", TrangThai.THANH_CONG, "Xong đến bước Cập nhật phiếu chuyển", "BN-1", duong_dan="u")
    assert da_chuyen_thue(cfg, store, "k") and not can_chuyen_thue(cfg, store, "k")


def test_ho_so_ban_cu_dung_ngay_luc_lap_phieu_thi_chuyen_thue_duoc(store):
    cfg = cau_hinh("dat_nong_nghiep")
    store.mark("k", TrangThai.CAN_KIEM_TRA, "Dòng 4, bước 'Lập phiếu chuyển thuế': MPLIS chậm", "BN-1", duong_dan="u")
    assert can_chuyen_thue(cfg, store, "k")
    store.mark("k2", TrangThai.CAN_KIEM_TRA, "Dòng 4, bước 'Phiếu chuyển: thửa đất': MPLIS chậm", "BN-2", duong_dan="u")
    assert not can_chuyen_thue(cfg, store, "k2")  # phiếu đã lập dở: làm tay


def test_chuyen_thue_dung_giua_chung_thi_khong_tu_lam_lai(store):
    cfg = cau_hinh("chung_cu")
    store.mark("k", TrangThai.THANH_CONG, "Xong đến bước Hoàn tất nhập đăng ký", "BN-1", duong_dan="u")
    store.mark(THUE + "k", TrangThai.CAN_KIEM_TRA, "lỗi", "BN-1")
    assert not can_chuyen_thue(cfg, store, "k")
    store.mark(THUE + "k", TrangThai.CAN_KIEM_TRA, "Dòng 4, bước 'Cập nhật phiếu chuyển': MPLIS chậm", "BN-1")
    assert not can_chuyen_thue(cfg, store, "k")
    store.mark(THUE + "k", TrangThai.CAN_KIEM_TRA, "Dòng 4, bước 'Phiếu chuyển: thông tin chung': MPLIS chậm", "BN-1")
    assert can_chuyen_thue(cfg, store, "k")  # chưa lưu phiếu nào trên MPLIS
    store.mark(THUE + "k", TrangThai.LOI, "lỗi trước khi lập phiếu", "BN-1")
    assert can_chuyen_thue(cfg, store, "k")


def test_ho_so_khong_co_dia_chi_thi_khong_chuyen_thue(store):
    cfg = cau_hinh("chung_cu")
    store.mark("k", TrangThai.THANH_CONG, "Người dùng đánh dấu đã xong", "BN-1")
    assert not can_chuyen_thue(cfg, store, "k")
