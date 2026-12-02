import gc
from pathlib import Path

import pytest

DATA = Path(__file__).parent / "data"
CONFIG = Path(__file__).parents[1] / "config"


@pytest.fixture
def mau() -> Path:
    """File phiếu chuyển ĐÃ ẨN DANH, giữ nguyên lỗi cấu trúc của file thật (ô gộp AA5:AC6, dòng 9 lạc)."""
    return DATA / "phieu_mau_an_danh.xlsx"


@pytest.fixture(autouse=True)
def _don_rac_o_luong_chinh(request):
    """Test giao diện: dọn rác vòng tham chiếu của cửa sổ test ở luồng chính. Để GC tự chạy trong QThread của test sau thì
    PySide huỷ widget ngoài luồng giao diện và có lúc văng Segmentation fault (gặp ở test Kiểm trên MPLIS)."""
    qt = "qtbot" in request.fixturenames
    if qt:
        gc.collect()
    yield
    if qt:
        gc.collect()
