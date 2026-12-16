"""Hộp chọn người xử lý trên MPLIS giả: tên trong Excel trùng nhiều người thì theo người đã chọn trên màn hình."""
from __future__ import annotations

from urllib.parse import urljoin

import pytest

from tiep_nhan.mplis.api_ghi import DUONG_DAN_HO_SO

from . import mplis_gia

pytestmark = pytest.mark.e2e


@pytest.fixture
def hs(mplis, gia, monkeypatch):
    monkeypatch.setattr(mplis_gia, "CAN_BO", [{"UserName": "a.tnmt", "FullName": "Trần Văn Thử"}, {"UserName": "b.tnmt", "FullName": "Lê Thử"},
                                              {"UserName": "c.tnmt", "FullName": "Nguyễn Mẫu"},
                                              {"UserName": "d.tnmt", "FullName": "Trần Anh"}, {"UserName": "e.tnmt", "FullName": "Lê Anh"}])
    hs = gia.them_ho_so_lien_ke()
    del hs["can_bo"]  # chưa chuyển người: trang giả còn hiện tác vụ Xử lý hồ sơ
    mplis.form.url_ho_so = urljoin(mplis.settings.mplis_url, DUONG_DAN_HO_SO + hs["Id"])
    return hs


@pytest.mark.parametrize(("ten", "nguoi_chon", "nhan"), [("Thử", "b.tnmt", "b.tnmt"), ("Mẫu", "b.tnmt", "c.tnmt"), ("b.tnmt", "", "b.tnmt"),
                                                          ("Anh", "e.tnmt", "e.tnmt")])
def test_chuyen_dung_nguoi(mplis, hs, ten, nguoi_chon, nhan):
    assert mplis.form.chuyen_phan_cong(ten, nguoi_chon) == nhan and hs["can_bo"] == nhan


@pytest.mark.parametrize("nguoi_chon", ["", "c.tnmt"])
def test_van_trung_ten_thi_khong_chuyen(mplis, hs, nguoi_chon):
    with pytest.raises(RuntimeError, match="2 người khớp"):
        mplis.form.chuyen_phan_cong("Thử", nguoi_chon)
    assert "can_bo" not in hs
