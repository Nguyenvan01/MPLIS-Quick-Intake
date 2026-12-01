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
