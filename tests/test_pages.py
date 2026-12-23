"""Hàm thuần của lớp web (mplis/pages), không mở trình duyệt."""
import pytest

from tiep_nhan.mplis.pages.luong import doc_so


@pytest.mark.parametrize("chu, so", [
    ("25,000,000 đ", 25_000_000), ("65.09 m²", 65.09), ("23,994 m²", 23_994), ("25000000", 25_000_000), ("65.09", 65.09),
    ("6509", 6509), ("", None), ("đ", None),
])
def test_doc_so_hien_thi_mplis(chu, so):
    assert doc_so(chu) == so


def test_so_bi_mat_dau_cham_thi_khac():
    assert doc_so("6,509 m²") != doc_so("65.09")


# ----- Đất NN một phần giấy: bảng trên phiếu chuyển sinh sai (chủ cũ, thửa còn lại) -----
from tiep_nhan.mplis.pages.luong import chenh_lech, thua_trong_chu  # noqa: E402


def test_chenh_lech():
    assert chenh_lech(["Chủ A", "Chủ B"], ["CÔNG TY THỬ"]) == ([0, 1], ["CÔNG TY THỬ"])


def test_chenh_lech_chay_lai_khong_thua():
    assert chenh_lech(["Công ty thử"], ["CÔNG TY THỬ"]) == ([], [])
    assert chenh_lech(["5|722", "5|824"], ["5|824"], khop=str.__eq__) == ([0], [])


def test_chenh_lech_dong_trung_thi_xoa_dong_thua():
    assert chenh_lech(["CÔNG TY THỬ", "CÔNG TY THỬ"], ["CÔNG TY THỬ"]) == ([1], [])


def test_thua_trong_chu():
    assert thua_trong_chu("Thửa đất 1158131_0 824(5) - Diện tích: 214 m² - Địa chỉ: Thôn A") == (5, 824)
    assert thua_trong_chu("Thửa đất 729821_11 3390 (3) - Diện tích: 167.38 m² - Địa chỉ: Khu đô thị") == (3, 3390)  # MPLIS thật 23/12
    assert thua_trong_chu("LUC - Số thứ tự 1 - Diện tích 214 m²") is None


def test_khop_xa_thua_theo_ten_xa_khong_tien_to():
    from tiep_nhan.mplis.pages.dat_nong_nghiep import khop_xa_thua

    assert khop_xa_thua("Xã Mễ Sở (huyện Văn Giang cũ)", "Mễ Sở")
    assert khop_xa_thua("xã Như Quỳnh (xã Đình Dù - huyện Văn Lâm cũ)", "Như Quỳnh")
    assert not khop_xa_thua("Xã Mễ Sở Mới (xã Thử - huyện Văn Giang cũ)", "Mễ Sở")
    assert not khop_xa_thua("Xã Đình Dù (huyện Văn Lâm cũ)", "Mễ Sở")
