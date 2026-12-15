"""Giao diện chạy không màn hình, MPLIS giả: không mở trình duyệt, không cần mạng."""
from __future__ import annotations

import os
from contextlib import nullcontext

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from openpyxl import load_workbook
from PySide6.QtCore import QAbstractAnimation, Qt
from PySide6.QtWidgets import QLabel

from tiep_nhan.app import screens as S
from tiep_nhan.app.main_window import MainWindow
from tiep_nhan.core.state import StateStore, TrangThai
from tiep_nhan.domain.danh_muc import DanhMuc
from tiep_nhan.domain.gom_ho_so import CheDoGom
from tiep_nhan.infra import config
from tiep_nhan.infra.config import Settings
from tiep_nhan.mplis.fake import FakeMplis


@pytest.fixture
def cua_so(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "settings.json")
    fake = FakeMplis()
    p = S.Phien(settings=Settings(username="toi"), store=StateStore(tmp_path / "s.sqlite3"), dm=DanhMuc({}),
                tao_port=lambda: nullcontext(fake), dm_path=tmp_path / "dm.toml")
    w = MainWindow(p)
    qtbot.addWidget(w)
    w.fake = fake
    return w


def _du_so(w):
    """Chạy thật bắt buộc có số phát hành; file mẫu cố ý để trống ở vài dòng nên điền bổ sung sau mỗi lần nạp lô."""
    w.phien.lo.ho_so = [h if h.dau.thua.ma_phat_hanh else _voi_so(h, f"AA {i:08d}") for i, h in enumerate(w.phien.lo.ho_so, 1)]


def _voi_so(hs, so):
    d = hs.dong[0]
    return hs.model_copy(update={"dong": (d.model_copy(update={"thua": d.thua.model_copy(update={"ma_phat_hanh": so})}),) + hs.dong[1:]})


def test_cai_dat_tu_luu(cua_so):
    m = cua_so.man[S.CAI_DAT]
    m.chu["username"].setText("ltmung.nnmt")
    m._luu()
    assert Settings.load().username == "ltmung.nnmt"


def test_cai_dat_o_so_giu_gia_tri_cu_khi_de_trong(cua_so):
    m = cua_so.man[S.CAI_DAT]
    m.so["timeout_ms"].setText("45000")
    m._luu()
    m.so["timeout_ms"].setText("")
    m._luu()
    assert Settings.load().timeout_ms == 45000


def test_cai_dat_gia_tri_sai_bao_chua_luu(cua_so):
    m = cua_so.man[S.CAI_DAT]
    m.so["timeout_ms"].setText("abc")
    m._luu()
    assert "Chưa lưu" in m.trang_thai_luu.text() and "Thời gian chờ" in m.trang_thai_luu.text()


def test_cai_dat_dia_chi_khong_phai_https_khong_luu(cua_so):
    m = cua_so.man[S.CAI_DAT]
    m.chu["mplis_url"].setText("hye.mplis.gov.vn")
    m._luu()
    assert "Chưa lưu" in m.trang_thai_luu.text() and cua_so.phien.settings.mplis_url.startswith("https://")


def test_doi_man_co_lop_chuyen_canh_roi_tu_don(cua_so, qtbot, monkeypatch):
    monkeypatch.setattr("tiep_nhan.app.main_window.co_hieu_ung", lambda: True)
    w = cua_so
    w.show()
    qtbot.waitExposed(w)
    w.di_toi(S.LICH_SU)
    assert w.stack.currentIndex() == S.LICH_SU and w.stack.findChildren(QLabel, "chuyenMan")
    assert w.dong_nav.state() == QAbstractAnimation.State.Running
    qtbot.waitUntil(lambda: not w.stack.findChildren(QLabel, "chuyenMan") and w.y_truot is None, timeout=3_000)


def test_tat_hieu_ung_he_thong_thi_khong_chuyen_canh(cua_so, qtbot, monkeypatch):
    monkeypatch.setattr("tiep_nhan.app.main_window.co_hieu_ung", lambda: False)
    w = cua_so
    w.show()
    qtbot.waitExposed(w)
    w.di_toi(S.LICH_SU)
    assert not w.stack.findChildren(QLabel, "chuyenMan")


def test_xoa_mot_lo_o_lich_su_phai_xac_nhan_va_cap_nhat_ngay(cua_so, mau, qtbot, monkeypatch):
    w = cua_so
    _co_lich_su(w, mau, qtbot, monkeypatch)
    m = w.man[S.LICH_SU]
    w.di_toi(S.LICH_SU)
    monkeypatch.setattr(S, "hop_xac_nhan", lambda *a, **k: False)
    m.xoa_dong(0)
    assert m.bang.rowCount() == 1
    goi = []
    monkeypatch.setattr(S, "hop_xac_nhan", lambda *a, **k: goi.append(k) or True)
    m.xoa_dong(0)
    assert goi[0]["kieu"] == "nguy_hiem" and goi[0]["nut_huy"] == "Huỷ"
    assert m.bang.rowCount() == 0 and w.phien.store.ds_lo() == []
    assert w.phien.file and _tab(w).bang.rowCount() == 3  # chỉ xoá lịch sử: file đang mở ở tab vẫn giữ


def test_xoa_toan_bo_lich_su(cua_so, mau, qtbot, monkeypatch):
    w = cua_so
    _co_lich_su(w, mau, qtbot, monkeypatch, so_lan=2)
    m = w.man[S.LICH_SU]
    w.di_toi(S.LICH_SU)
    assert m.bang.rowCount() == 2
    monkeypatch.setattr(S, "hop_xac_nhan", lambda *a, **k: True)
    m.xoa_het()
    assert m.bang.rowCount() == 0 and w.phien.store.ds_lo() == []


def test_dang_chay_thi_khong_xoa_duoc_lich_su(cua_so, mau, qtbot, monkeypatch):
    w = cua_so
    _co_lich_su(w, mau, qtbot, monkeypatch)
    w.phien.dang_chay = True
    try:
        m = w.man[S.LICH_SU]
        w.di_toi(S.LICH_SU)
        tat, goi_y = m.nut_xoa_het.isEnabled(), m.nut_xoa_het.toolTip()
        monkeypatch.setattr(S, "hop_xac_nhan", lambda *a, **k: True)
        m.xoa_het()
        con = len(w.phien.store.ds_lo())
    finally:
        w.phien.dang_chay = False  # cửa sổ đang chạy thì không cho đóng: phải trả cờ để dọn test
    assert not tat and "đang chạy" in goi_y.lower() and con == 1


def test_tu_kiem_sau_khi_cai_ghi_ket_qua(cua_so, tmp_path, monkeypatch):
    import json
    from tiep_nhan.app import main_window as M
    monkeypatch.setattr(M, "_mo_chromium_an", lambda: "ok")
    ra = tmp_path / "kiem_cai.json"
    kq = M.tu_kiem(cua_so, ra)
    du_lieu = json.loads(ra.read_text(encoding="utf-8"))
    assert kq is True and du_lieu["chromium"] == "ok" and du_lieu["phien_ban"] and du_lieu["font"] == "Be Vietnam Pro"


def test_tu_kiem_bao_loi_khi_chromium_khong_chay(cua_so, tmp_path, monkeypatch):
    import json
    from tiep_nhan.app import main_window as M

    def hong():
        raise RuntimeError("không tìm thấy Chromium")

    monkeypatch.setattr(M, "_mo_chromium_an", hong)
    ra = tmp_path / "kiem_cai.json"
    assert M.tu_kiem(cua_so, ra) is False
    assert "không tìm thấy Chromium" in json.loads(ra.read_text(encoding="utf-8"))["chromium"]


def test_cai_dat_tuy_chon_chay_tren_giao_dien(cua_so):
    m = cua_so.man[S.CAI_DAT]
    assert not m.tich["chay_giao_dien"].isChecked()  # mặc định dùng API để tra cứu
    m.tich["chay_giao_dien"].setChecked(True)
    assert Settings.load().chay_giao_dien is True


def test_man_luong_ba_tab_va_chay_thu(qtbot, tmp_path, monkeypatch):
    from tiep_nhan.mplis.fake import FakeLuong
    from .test_luong import DONG_CC, cau_hinh, tao_file

    monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "settings.json")
    fake = FakeLuong()
    p = S.Phien(settings=Settings(username="toi"), store=StateStore(tmp_path / "s.sqlite3"), dm=DanhMuc({}),
                tao_port=lambda: nullcontext(fake), dm_path=tmp_path / "dm.toml")
    w = MainWindow(p)
    qtbot.addWidget(w)
    w.di_toi(S.LUONG)
    m = w.man[S.LUONG]
    assert [b.text() for b in m.nut_tab] == ["Nhà ở liền kề", "Chung cư", "Đất nông nghiệp"]
    assert not m.tabs["lien_ke"].nut_thu.isEnabled()
    cc = m.tabs["chung_cu"]
    f = tao_file(tmp_path, cau_hinh("chung_cu"), [DONG_CC, dict(DONG_CC, ma_can_ho="T1-02", ma_phat_hanh=None)])
    cc.mo_file(f)
    assert cc.bang.rowCount() == 2 and cc.bang.item(1, 2).text() == "Lỗi" and "BR-10" in cc.bang.item(1, 4).data(S.KHOA)
    assert cc.nut_thu.isEnabled() and cc.nut_that.isEnabled()
    assert cc.nut_thu.text() == "Chạy thử" and cc.nut_that.text() == "Chạy thật"
    cc.bat_dau()
    qtbot.waitUntil(lambda: not p.dang_chay, timeout=5000)
    assert cc.bang.item(0, 2).text() == "Chạy thử" and fake.so_lan_luu == 0


@pytest.mark.parametrize("ma", ["chung_cu", "dat_nong_nghiep"])
def test_e2e_tab_chay_that_het_buoc_va_chay_lai_bo_qua(qtbot, tmp_path, monkeypatch, ma):
    """Đi đúng đường người dùng trên mỗi tab: chọn file → chạy thật (xác nhận) → mọi bước theo cấu hình, có mã hồ sơ;
    một dòng lỗi giữa chừng thành Cần kiểm tra mà dòng sau vẫn chạy; chạy lại thì bỏ qua, không Lưu lần hai."""
    from tiep_nhan.app import man_luong
    from tiep_nhan.mplis.fake import FakeLuong
    from .test_luong import DONG_CC, DONG_NN, cau_hinh, tao_file

    monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(man_luong, "hop_xac_nhan", lambda *a, **k: True)
    cfg = cau_hinh(ma)
    mau = DONG_CC if ma == "chung_cu" else DONG_NN
    dong = [dict(mau, ma_can_ho=f"T1-0{i}", ma_phat_hanh=f"TT 0000000{i}") if ma == "chung_cu" else dict(mau, so_thua=1000 + i, gcn_cu=f"Giấy chứng nhận mang số phát hành: BC 00000{i} được cấp")
            for i in range(3)]
    fake = FakeLuong(loi={(cfg.so_dong_tieu_de + 2, cfg.buoc[-2]): RuntimeError("MPLIS không nhận")})  # dòng giữa lỗi ở bước áp chót
    p = S.Phien(settings=Settings(username="toi"), store=StateStore(tmp_path / "s.sqlite3"), dm=DanhMuc({}),
                tao_port=lambda: nullcontext(fake), dm_path=tmp_path / "dm.toml")
    w = MainWindow(p)
    qtbot.addWidget(w)
    w.di_toi(S.LUONG)
    t = w.man[S.LUONG].tabs[ma]
    t.mo_file(tao_file(tmp_path, cfg, dong))
    assert t.can_bo.currentText() == "toi"  # mặc định người nhận Thụ lý là tài khoản đăng nhập
    t.bat_dau(that=True)
    qtbot.waitUntil(lambda: not p.dang_chay, timeout=5000)
    tt = [t.bang.item(i, 2).text() for i in range(3)]
    assert tt == ["Thành công", "Cần kiểm tra", "Thành công"]
    assert [t.bang.item(i, 3).text() for i in range(3)] == ["BN-0001", "BN-0002", "BN-0003"]
    assert f"bước '{cfg.buoc[-2]}'" not in t.bang.item(1, 4).data(S.KHOA)  # ghi tên bước tiếng Việt, không phải tên hàm
    assert f"Dòng {cfg.so_dong_tieu_de + 2}, bước" in t.bang.item(1, 4).data(S.KHOA)
    assert [b for r, b in fake.goi if r == cfg.so_dong_tieu_de + 1] == list(cfg.buoc)
    assert all(c["can_bo"] == "toi" for c in fake.ctx_nhan)
    assert not t.tich and not t.nut_that.isEnabled()  # dòng đã xong / Cần kiểm tra không tích sẵn
    t.chon_loi.click()  # chọn cả dòng Cần kiểm tra
    assert t.tich == {t.lo.dong[1].key}
    t.chon_tat_ca.click()
    da_goi = len(fake.goi)
    t.bat_dau(that=True)  # chạy lại cả file: dòng xong giữ Thành công; dòng dừng giữa phiếu chuyển không làm tiếp được
    qtbot.waitUntil(lambda: not p.dang_chay, timeout=5000)
    assert fake.so_lan_luu == 3 and [t.bang.item(i, 2).text() for i in range(3)] == ["Thành công", "Cần kiểm tra", "Thành công"]
    assert len(fake.goi) == da_goi and "làm tiếp tay trên MPLIS" in t.bang.item(1, 4).data(S.KHOA)


def test_tab_luong_tich_chon_dong_chay_lai_dong_loi(qtbot, tmp_path, monkeypatch):
    from tiep_nhan.mplis.fake import FakeLuong
    from .test_luong import DONG_CC, cau_hinh, tao_file

    cfg = cau_hinh("chung_cu")
    dau = cfg.so_dong_tieu_de + 1
    fake = FakeLuong(loi={(dau, cfg.buoc[0]): RuntimeError("MPLIS không nhận")})
    w, p = _man_luong(qtbot, tmp_path, monkeypatch, lambda: nullcontext(fake))
    t = w.man[S.LUONG].tabs["chung_cu"]
    t.mo_file(tao_file(tmp_path, cfg, [dict(DONG_CC, ma_can_ho=f"T1-0{i}", ma_phat_hanh=f"TT 0000000{i}") for i in range(3)]))
    o = lambda i: t.bang.item(i, 0)  # noqa: E731
    assert all(o(i).checkState() == Qt.CheckState.Checked for i in range(3)) and t.dem_chon.text() == "Đã chọn 3/3"
    o(1).setCheckState(Qt.CheckState.Unchecked)
    t.bat_dau()
    qtbot.waitUntil(lambda: not p.dang_chay, timeout=5000)
    assert sorted({r for r, _ in fake.goi}) == [dau, dau + 2]
    assert [t.bang.item(i, 2).text() for i in range(3)] == ["Lỗi", "Chờ", "Chạy thử"] and o(1).checkState() == Qt.CheckState.Unchecked
    t.chon_loi.click()
    assert [o(i).checkState() == Qt.CheckState.Checked for i in range(3)] == [True, False, False] and t.dem_chon.text() == "Đã chọn 1/3"
    t.chon_tat_ca.click()
    assert t.tich == {d.key for d in t.lo.dong}
    t.chon_tat_ca.click()
    assert not t.tich and not t.nut_thu.isEnabled() and t.nut_thu.toolTip().startswith("Chưa chọn")


def test_tab_luong_nguoi_nhan_thu_ly_khac_tai_khoan_thi_khong_chay_that(qtbot, tmp_path, monkeypatch):
    from tiep_nhan.app import man_luong
    from tiep_nhan.mplis.fake import FakeLuong
    from .test_luong import DONG_CC, cau_hinh, tao_file

    fake = FakeLuong()
    w, p = _man_luong(qtbot, tmp_path, monkeypatch, lambda: nullcontext(fake))
    bao = []
    monkeypatch.setattr(man_luong, "hop_thong_bao", lambda _w, td, nd, *a, **k: bao.append((td, nd)))
    monkeypatch.setattr(man_luong, "hop_xac_nhan", lambda *a, **k: True)
    t = w.man[S.LUONG].tabs["chung_cu"]
    t.mo_file(tao_file(tmp_path, cau_hinh("chung_cu"), [DONG_CC]))
    t.can_bo.setCurrentText("ndanh.tnmt")
    t.bat_dau(that=True)
    assert not p.dang_chay and fake.so_lan_luu == 0
    assert bao[0][0] == "Người nhận Thụ lý khác tài khoản đăng nhập" and "không có quyền" in bao[0][1]
    t.bat_dau()  # chạy thử không chuyển phân công: vẫn chạy được
    qtbot.waitUntil(lambda: not p.dang_chay, timeout=5000)
    assert t.bang.item(0, 2).text() == "Chạy thử"


def test_tab_luong_xac_nhan_ghi_so_dong_chay_tiep(qtbot, tmp_path, monkeypatch):
    from tiep_nhan.app import man_luong
    from .test_luong import DONG_CC, cau_hinh, tao_file

    w, p = _man_luong(qtbot, tmp_path, monkeypatch, nullcontext)
    hoi = []
    monkeypatch.setattr(man_luong, "hop_xac_nhan", lambda _w, td, nd, ct, *a, **k: hoi.append((td, nd)) and False)
    t = w.man[S.LUONG].tabs["chung_cu"]
    f = tao_file(tmp_path, cau_hinh("chung_cu"), [dict(DONG_CC, ma_can_ho=f"T1-0{i}", ma_phat_hanh=f"TT 0000000{i}") for i in range(2)])
    t.mo_file(f)
    p.store.mark(t.lo.dong[0].key, TrangThai.CAN_KIEM_TRA, "Dòng 4, bước 'Chuyển phân công': x", "BN-1", duong_dan="u")
    t.mo_file(f)
    t.chon_tat_ca.click()
    t.bat_dau(that=True)
    assert hoi[0][0] == "Chạy thật 2 dòng Chung cư?" and "1 dòng đã Lưu sẽ chạy tiếp từ bước dở" in hoi[0][1]


def _man_luong(qtbot, tmp_path, monkeypatch, tao_port):
    monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "settings.json")
    p = S.Phien(settings=Settings(username="toi", mplis_url="https://hye.mplis.gov.vn/x"), store=StateStore(tmp_path / "s.sqlite3"),
                dm=DanhMuc({}), tao_port=tao_port, dm_path=tmp_path / "dm.toml")
    w = MainWindow(p)
    qtbot.addWidget(w)
    w.di_toi(S.LUONG)
    return w, p


def test_tab_luong_chay_that_khoa_file_dem_dung_va_xuat_excel(qtbot, tmp_path, monkeypatch):
    from openpyxl import load_workbook
    from tiep_nhan.app import man_luong
    from tiep_nhan.app.main_window import DAU_CHAY_THAT
    from tiep_nhan.mplis.fake import FakeLuong
    from .test_luong import DONG_CC, cau_hinh, tao_file

    fake = FakeLuong()
    w, p = _man_luong(qtbot, tmp_path, monkeypatch, lambda: nullcontext(fake))
    hoi = []
    monkeypatch.setattr(man_luong, "hop_xac_nhan", lambda _w, td, _nd, ct, *a, **k: hoi.append((td, dict(ct))) or True)
    mo = []
    monkeypatch.setattr(man_luong, "_mo", mo.append)
    t, khac = w.man[S.LUONG].tabs["chung_cu"], w.man[S.LUONG].tabs["dat_nong_nghiep"]
    cfg = cau_hinh("chung_cu")
    f = tao_file(tmp_path, cfg, [dict(DONG_CC, ma_can_ho=f"T1-0{i}", ma_phat_hanh=f"TT 0000000{i}") for i in range(3)])
    t.mo_file(f)
    p.store.mark(t.lo.dong[0].key, TrangThai.THANH_CONG, "", "BN-9")
    p.store.mark(t.lo.dong[1].key, TrangThai.DA_LUU, "Xong bước: Lưu hồ sơ", "BN-8")
    t.mo_file(f)
    assert t.bang.item(1, 2).text() == "Cần kiểm tra" and "Xong bước" in t.bang.item(1, 4).data(S.KHOA)
    t.bat_dau(that=True)
    assert hoi[0][0].startswith("Chạy thật 1 dòng") and hoi[0][1]["Hệ thống"] == "hye.mplis.gov.vn" and hoi[0][1]["Tài khoản"] == "toi"
    assert p.che_do_chay == "that" and w.windowTitle().startswith(DAU_CHAY_THAT)
    assert not t.nut_file.isEnabled() and not khac.nut_file.isEnabled() and not khac.nut_that.isEnabled()
    qtbot.waitUntil(lambda: not p.dang_chay, timeout=5000)
    assert p.che_do_chay is None and t.nut_file.isEnabled() and khac.nut_file.isEnabled() and not t.nut_xuat.isHidden()
    t.xuat()
    ws = load_workbook(f.with_name(f"{f.stem}_ket_qua.xlsx"))[cfg.sheet]
    tt = [ws.cell(cfg.so_dong_tieu_de + 1 + i, ws.max_column - 1).value for i in range(3)]
    assert tt == ["Thành công", "Cần kiểm tra", "Thành công"]
    assert hoi[-1][0] == "Đã xuất kết quả" and mo == [f.parent]


def test_tab_luong_loi_chung_khong_bi_ghi_de(qtbot, tmp_path, monkeypatch):
    from tiep_nhan.app import man_luong
    from .test_luong import DONG_CC, cau_hinh, tao_file

    def hong():
        raise RuntimeError("không mở được trình duyệt 001234567890")

    w, p = _man_luong(qtbot, tmp_path, monkeypatch, hong)
    bao = []
    monkeypatch.setattr(man_luong, "hop_thong_bao", lambda _w, td, nd, *a: bao.append((td, nd)))
    t = w.man[S.LUONG].tabs["chung_cu"]
    t.mo_file(tao_file(tmp_path, cau_hinh("chung_cu"), [DONG_CC]))
    t.bat_dau()
    qtbot.waitUntil(lambda: not p.dang_chay, timeout=5000)
    assert "Dừng do lỗi chung" in t.tom_tat.text() and "Xong:" in t.tom_tat.text() and "001234567890" not in t.tom_tat.text()
    assert bao and "Dừng do lỗi chung" in bao[-1][1] and "001234567890" not in bao[-1][1]


def test_tab_luong_loi_cap_file_hien_nguyen_van_da_che_so(qtbot, tmp_path, monkeypatch):
    from tiep_nhan.app import man_luong
    from .test_luong import DONG_CC, cau_hinh, tao_file

    w, _p = _man_luong(qtbot, tmp_path, monkeypatch, nullcontext)
    bao = []
    monkeypatch.setattr(man_luong, "hop_thong_bao", lambda _w, td, nd, *a: bao.append(nd))
    t = w.man[S.LUONG].tabs["chung_cu"]
    t.mo_file(tao_file(tmp_path, cau_hinh("chung_cu"), [DONG_CC], sua_tieu_de={"ong_ho_ten": "<b>Tên 001234567890</b>"}))
    assert bao and "BR-10" in bao[0] and "<b>tên 0012" in bao[0] and "001234567890" not in bao[0]
    assert "<b>tên 0012" in t.tom_tat.text()


def test_hoi_so_loi_van_tra_loi_va_dung_thi_thoi_cho(qtbot, tmp_path, monkeypatch):
    from tiep_nhan.app import man_luong
    from tiep_nhan.app.worker import LuongWorker

    w, _p = _man_luong(qtbot, tmp_path, monkeypatch, nullcontext)
    t = w.man[S.LUONG].tabs["chung_cu"]
    tra = []
    t.worker = type("W", (), {"tra_loi": lambda _s, so: tra.append(so)})()
    monkeypatch.setattr(man_luong, "hop_nhap", lambda *a, **k: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        t._hoi_so("thửa 1", "AA 00000001")
    assert tra == [""]
    lw = LuongWorker(t.cfg, [], _p.store, nullcontext, dry_run=True, can_bo="")
    lw.stop()
    assert lw._hoi_so("thửa 1", "AA 00000001") is None  # không ai trả lời mà đã bấm Dừng: không treo


def test_dang_chay_khong_chay_lai_khong_luu_cai_dat(cua_so, monkeypatch):
    bao = []
    from tiep_nhan.app import tab_lien_ke
    monkeypatch.setattr(tab_lien_ke, "hop_thong_bao", lambda _w, td, *a: bao.append(td))
    cua_so.phien.dang_chay = True
    _tab(cua_so).chay_lai([])
    assert bao == ["Đang chạy"]
    m = cua_so.man[S.CAI_DAT]
    m.chu["username"].setText("nguoi_khac")
    m._luu()
    cua_so.phien.dang_chay = False  # để đóng cửa sổ lúc dọn test không hiện hộp "Đang chạy"
    assert cua_so.phien.settings.username == "toi" and "Chưa lưu" in m.trang_thai_luu.text()


def test_loi_chua_bat_ghi_log_va_bao_da_che_so(monkeypatch):
    from tiep_nhan.app import main_window

    bao = []
    monkeypatch.setattr(main_window, "hop_thong_bao", lambda _w, td, nd, *a: bao.append(nd))
    try:
        raise ValueError("sai 001234567890")
    except ValueError as e:
        main_window.bao_loi_chua_bat(type(e), e, e.__traceback__)
    assert "ValueError" in bao[0] and "001234567890" not in bao[0]


def test_tab_luong_loc_theo_trang_thai_va_tim(qtbot, tmp_path, monkeypatch):
    from .test_luong import DONG_CC, cau_hinh, tao_file

    w, _p = _man_luong(qtbot, tmp_path, monkeypatch, nullcontext)
    t = w.man[S.LUONG].tabs["chung_cu"]
    assert t.trang_bang.currentWidget() is t.rong and t.chips["Tất cả"].isHidden()
    t.mo_file(tao_file(tmp_path, cau_hinh("chung_cu"), [DONG_CC, dict(DONG_CC, ma_can_ho="T1-02", ma_phat_hanh=None)]))
    assert t.bang.item(0, 1).text().startswith("T1-01.01") and t.bang.item(1, 1).text() == "Dòng bị chặn"  # không lặp "Dòng N"
    assert {k: b.text() for k, b in t.chips.items()} == {"Tất cả": "Tất cả · 2", "Lỗi": "Lỗi · 1", "Chờ": "Chờ · 1"}
    t.chips["Lỗi"].click()
    assert [t.bang.isRowHidden(i) for i in range(2)] == [True, False]
    t.chips["Tất cả"].click()
    t.tim.setText("t1-01")  # không phân biệt hoa thường
    assert [t.bang.isRowHidden(i) for i in range(2)] == [False, True]
    t.tim.setText("không có")
    assert t.trang_bang.currentWidget() is t.rong_loc


def test_tab_luong_kiem_tren_mplis_nap_file_da_kiem(qtbot, tmp_path, monkeypatch):
    from tiep_nhan.app import man_luong
    from tiep_nhan.domain.kiem_mplis import TrenMplis
    from tiep_nhan.mplis.fake import FakeLuong
    from .test_luong import DONG_NN, cau_hinh, tao_file

    cfg = cau_hinh("dat_nong_nghiep")
    f = tao_file(tmp_path, cfg, [DONG_NN])
    r = cfg.so_dong_tieu_de + 1
    fake = FakeLuong(tren_mplis_san={r: TrenMplis(thua_co=True, dien_tich=700, so_gcn_hien_hanh=1, chu="Lê Văn Bán và Phạm Thị Bán",
                                                  so_phat_hanh_gcn="BC 000001")})
    w, p = _man_luong(qtbot, tmp_path, monkeypatch, lambda: nullcontext(fake))
    hoi = []
    monkeypatch.setattr(man_luong, "hop_xac_nhan", lambda _w, td, nd, *a, **k: hoi.append((td, nd)) or True)
    t = w.man[S.LUONG].tabs["dat_nong_nghiep"]
    assert not t.nut_kiem.isEnabled()
    t.mo_file(f)
    assert t.nut_kiem.isEnabled()
    t.kiem_mplis()
    assert p.dang_chay and not t.nut_kiem.isEnabled()
    qtbot.waitUntil(lambda: not p.dang_chay, timeout=5000)
    assert hoi == [("Đã kiểm trên MPLIS", "0 khớp · 1 đã sửa · 0 cần xem")]
    assert t.ten_file.text() == f"{f.stem}_da_kiem.xlsx" and t.lo.dong[0].gia_tri["dien_tich"] == 700  # đã nạp file đã kiểm


def test_tab_luong_kiem_tren_mplis_file_dang_mo_bao_dong_file(qtbot, tmp_path, monkeypatch):
    from tiep_nhan.app import man_luong
    from tiep_nhan.mplis.fake import FakeLuong
    from .test_luong import DONG_NN, cau_hinh, tao_file

    w, p = _man_luong(qtbot, tmp_path, monkeypatch, lambda: nullcontext(FakeLuong()))
    bao = []
    monkeypatch.setattr(man_luong, "hop_thong_bao", lambda _w, td, nd, *a: bao.append((td, nd)))

    def mo(lo, *_a, **_k):  # openpyxl ghi file kết quả đang bị Excel khoá: lỗi kèm đúng đường dẫn file đó
        raise PermissionError(13, "Permission denied", str(lo.file.with_name(f"{lo.file.stem}_da_kiem.xlsx")))
    monkeypatch.setattr("tiep_nhan.app.worker.kiem_lo", mo)
    t = w.man[S.LUONG].tabs["dat_nong_nghiep"]
    t.mo_file(tao_file(tmp_path, cau_hinh("dat_nong_nghiep"), [DONG_NN]))
    t.kiem_mplis()
    qtbot.waitUntil(lambda: not p.dang_chay, timeout=5000)
    assert bao and "đóng file" in bao[-1][1] and t.nut_kiem.isEnabled()


def test_tab_luong_kiem_lai_hoi_truoc_khi_ghi_de_file_da_kiem(qtbot, tmp_path, monkeypatch):
    from tiep_nhan.app import man_luong
    from tiep_nhan.mplis.fake import FakeLuong
    from .test_luong import DONG_NN, cau_hinh, tao_file

    w, p = _man_luong(qtbot, tmp_path, monkeypatch, lambda: nullcontext(FakeLuong()))
    hoi = []
    monkeypatch.setattr(man_luong, "hop_xac_nhan", lambda _w, td, *a, **k: hoi.append(td) or False)
    t = w.man[S.LUONG].tabs["dat_nong_nghiep"]
    f = tao_file(tmp_path, cau_hinh("dat_nong_nghiep"), [DONG_NN])
    da_kiem = f.with_name(f"{f.stem}_da_kiem.xlsx")
    da_kiem.write_bytes(b"ban nguoi dung da sua tay")
    t.mo_file(f)
    t.kiem_mplis()
    assert hoi and hoi[0].startswith("Ghi đè") and not p.dang_chay and da_kiem.read_bytes() == b"ban nguoi dung da sua tay"


def test_tab_luong_kiem_tren_mplis_het_phien_bao_de_hieu(qtbot, tmp_path, monkeypatch):
    from tiep_nhan.app import man_luong
    from tiep_nhan.mplis.fake import FakeLuong
    from tiep_nhan.mplis.port import HetPhien
    from .test_luong import DONG_NN, cau_hinh, tao_file

    w, p = _man_luong(qtbot, tmp_path, monkeypatch, lambda: nullcontext(FakeLuong()))
    bao = []
    monkeypatch.setattr(man_luong, "hop_thong_bao", lambda _w, td, nd, *a: bao.append(nd))

    def het(*_a, **_k):
        raise HetPhien("Phiên làm việc MPLIS đã hết, đăng nhập lại rồi chạy tiếp")
    monkeypatch.setattr("tiep_nhan.app.worker.kiem_lo", het)
    t = w.man[S.LUONG].tabs["dat_nong_nghiep"]
    t.mo_file(tao_file(tmp_path, cau_hinh("dat_nong_nghiep"), [DONG_NN]))
    t.kiem_mplis()
    qtbot.waitUntil(lambda: not p.dang_chay, timeout=5000)
    assert bao and "HetPhien" not in bao[-1] and "bấm Kiểm trên MPLIS lại" in bao[-1]


def test_tab_luong_kiem_tren_mplis_bao_so_dong_bi_chan(qtbot, tmp_path, monkeypatch):
    from tiep_nhan.app import man_luong
    from tiep_nhan.mplis.fake import FakeLuong
    from .test_luong import DONG_NN, cau_hinh, tao_file

    w, p = _man_luong(qtbot, tmp_path, monkeypatch, lambda: nullcontext(FakeLuong()))
    hoi = []
    monkeypatch.setattr(man_luong, "hop_xac_nhan", lambda _w, td, nd, *a, **k: hoi.append(nd) or False)
    monkeypatch.setattr(man_luong, "_mo", lambda _p: None)
    t = w.man[S.LUONG].tabs["dat_nong_nghiep"]
    t.mo_file(tao_file(tmp_path, cau_hinh("dat_nong_nghiep"), [DONG_NN, dict(DONG_NN, so_thua="3 + 4", gcn_cu="GCN số phát hành: BC 000002 cấp")]))
    t.kiem_mplis()
    qtbot.waitUntil(lambda: not p.dang_chay, timeout=5000)
    assert hoi and hoi[-1].endswith("· 1 bị chặn")


def test_tab_luong_dang_kiem_co_nut_dung(qtbot, tmp_path, monkeypatch):
    from tiep_nhan.app import man_luong
    from tiep_nhan.mplis.fake import FakeLuong
    from .test_luong import DONG_NN, cau_hinh, tao_file

    w, p = _man_luong(qtbot, tmp_path, monkeypatch, lambda: nullcontext(FakeLuong()))
    bao = []
    monkeypatch.setattr(man_luong, "hop_thong_bao", lambda _w, td, nd, *a: bao.append(nd))

    def cho_dung(_lo, _m, _store, tien_do=None, should_stop=lambda: False):
        import time
        tien_do(0, 1)
        het = time.monotonic() + 3  # không có nút Dừng thì vẫn thoát, test hỏng thay vì treo
        while not should_stop() and time.monotonic() < het:
            time.sleep(0.02)
        raise RuntimeError("Đã dừng, chưa ghi file" if should_stop() else "không ai bấm Dừng")
    monkeypatch.setattr("tiep_nhan.app.worker.kiem_lo", cho_dung)
    t = w.man[S.LUONG].tabs["dat_nong_nghiep"]
    t.mo_file(tao_file(tmp_path, cau_hinh("dat_nong_nghiep"), [DONG_NN]))
    t.kiem_mplis()
    assert not t.dung.isHidden() and t.dung.isEnabled() and p.tien_do is not None
    t.dung.click()
    qtbot.waitUntil(lambda: not p.dang_chay, timeout=5000)
    assert bao and "Đã dừng" in bao[-1] and t.dung.isHidden()


def test_tab_luong_file_da_kiem_dang_mo_thi_bao_truoc_khi_tra(qtbot, tmp_path, monkeypatch):
    from tiep_nhan.app import man_luong
    from tiep_nhan.mplis.fake import FakeLuong
    from .test_luong import DONG_NN, cau_hinh, tao_file

    w, p = _man_luong(qtbot, tmp_path, monkeypatch, lambda: nullcontext(FakeLuong()))
    bao = []
    monkeypatch.setattr(man_luong, "hop_thong_bao", lambda _w, td, nd, *a: bao.append(nd))
    monkeypatch.setattr(man_luong, "co_the_ghi", lambda _f: False)
    t = w.man[S.LUONG].tabs["dat_nong_nghiep"]
    t.mo_file(tao_file(tmp_path, cau_hinh("dat_nong_nghiep"), [DONG_NN]))
    t.kiem_mplis()
    assert bao and "đóng file" in bao[-1] and not p.dang_chay


def test_kiem_worker_loi_quyen_file_khac_khong_bao_dong_file(qtbot, tmp_path, monkeypatch):
    from tiep_nhan.app import man_luong
    from tiep_nhan.mplis.fake import FakeLuong
    from .test_luong import DONG_NN, cau_hinh, tao_file

    w, p = _man_luong(qtbot, tmp_path, monkeypatch, lambda: nullcontext(FakeLuong()))
    bao = []
    monkeypatch.setattr(man_luong, "hop_thong_bao", lambda _w, td, nd, *a: bao.append(nd))

    def khoa(*_a, **_k):
        raise PermissionError(13, "Permission denied", "/tmp/profile/SingletonLock")
    monkeypatch.setattr("tiep_nhan.app.worker.kiem_lo", khoa)
    t = w.man[S.LUONG].tabs["dat_nong_nghiep"]
    t.mo_file(tao_file(tmp_path, cau_hinh("dat_nong_nghiep"), [DONG_NN]))
    t.kiem_mplis()
    qtbot.waitUntil(lambda: not p.dang_chay, timeout=5000)
    assert bao and "đóng file" not in bao[-1] and "SingletonLock" in bao[-1]


def test_cai_dat_che_do_gom_va_quy_trinh_luu_ngay(cua_so):
    m = cua_so.man[S.CAI_DAT]
    m.che_do_gom.setCurrentIndex(m.che_do_gom.findData("ma_dau_vao"))
    m.quy_trinh.setCurrentIndex(m.quy_trinh.findData("1"))
    s = Settings.load()
    assert s.che_do_gom == "ma_dau_vao" and s.quy_trinh == "1"


def test_tab_luong_chua_co_file_hai_nut_khoa_co_ly_do(qtbot, tmp_path, monkeypatch):
    w, p = _man_luong(qtbot, tmp_path, monkeypatch, lambda: nullcontext(None))
    t = w.man[S.LUONG].tabs["chung_cu"]
    assert not t.nut_thu.isEnabled() and not t.nut_that.isEnabled()
    assert t.nut_that.toolTip() == "Chọn file có dòng chạy được trước"


# ----- Tab Nhà ở liền kề -----
def _tab(w):
    return w.man[S.LUONG].tabs["lien_ke"]


def _nap(w, f):
    t = _tab(w)
    t.can_bo.setCurrentText("ndanh.tnmt")
    t.mo_file(f)
    _du_so(w)


def _het_loi(w):
    h = S.HopAnhXa(w.phien, _tab(w))
    for r in range(h.bang.rowCount()):
        h.bang.cellWidget(r, 3).setCurrentText("Giá trị A")
    h.luu()
    h.deleteLater()
    _du_so(w)
    _tab(w).hien_lo()


def test_lien_ke_nap_file_hien_bang_va_dai_anh_xa(cua_so, mau):
    _nap(cua_so, mau)
    t = _tab(cua_so)
    assert t.bang.rowCount() == 3 and t.bang.item(0, 1).text().startswith("Tờ ") and "|" not in t.bang.item(0, 1).text()
    assert t.bang.item(0, 1).data(S.KHOA) == cua_so.phien.lo.ho_so[0].key
    assert not t.dai_anh_xa.isHidden() and "chưa ánh xạ" in t.dai_anh_xa_chu.text()
    assert not t.nut_thu.isEnabled() and not t.nut_that.isEnabled() and "lỗi chặn" in t.nut_that.toolTip()
    assert cua_so.phien.lo.ho_so[0].dau.can_bo == "ndanh.tnmt"


def test_lien_ke_anh_xa_xong_thi_mo_nut_va_luu_danh_muc(cua_so, mau):
    _nap(cua_so, mau)
    _het_loi(cua_so)
    t = _tab(cua_so)
    assert cua_so.phien.dm_path.exists() and t.dai_anh_xa.isHidden()
    assert t.nut_thu.isEnabled() and t.nut_that.isEnabled() and not t.nut_that.toolTip()


def test_lien_ke_file_moi_dung_mac_dinh_cai_dat(cua_so, mau):
    cua_so.phien.settings.che_do_gom = "ma_dau_vao"
    _tab(cua_so).mo_file(mau)
    assert cua_so.phien.che_do is CheDoGom.THEO_MA_DAU_VAO and cua_so.phien.sheet in load_workbook(mau).sheetnames


def test_lien_ke_file_da_chay_dung_lai_che_do_gom_va_sheet_cua_lich_su(cua_so, mau):
    p = cua_so.phien
    ten = load_workbook(mau).sheetnames[0]
    p.store.ghi_lo(str(mau), "Chạy thật", 3, "", [], che_do_gom="ma_dau_vao", sheet=ten)
    p.settings.che_do_gom = "moi_dong"
    _tab(cua_so).mo_file(mau)
    assert p.che_do is CheDoGom.THEO_MA_DAU_VAO and p.sheet == ten


def test_lien_ke_mo_lai_file_hien_trang_thai_da_chay(cua_so, mau):
    _nap(cua_so, mau)
    k = cua_so.phien.lo.ho_so[0].key
    cua_so.phien.store.mark(k, TrangThai.THANH_CONG, "xong", "HS-1")
    t = _tab(cua_so)
    t.mo_file(mau)
    assert t.bang.item(t.hang[k], 3).text() == "HS-1"
    assert cua_so.phien.ket_qua[k] == ("Thành công", "xong", "HS-1")


def test_lien_ke_file_khong_doc_duoc_bao_trong_khung(cua_so, tmp_path):
    hong = tmp_path / "hong.xlsx"
    hong.write_bytes(b"khong phai excel")
    t = _tab(cua_so)
    t.mo_file(hong)
    assert "Không đọc được" in t.nhan_file.text() and t.ten_file.text() == "hong.xlsx"
    assert not t.nut_thu.isEnabled() and t.nut_that.toolTip() == "Chọn file đọc được trước" and cua_so.phien.lo is None


def test_lien_ke_file_sai_mau_bao_loi_cap_file(cua_so, tmp_path, monkeypatch):
    from tiep_nhan.app import tab_lien_ke
    from .test_luong import DONG_CC, cau_hinh, tao_file
    from tiep_nhan.app import man_luong
    bao = []
    monkeypatch.setattr(tab_lien_ke, "hop_thong_bao", lambda _w, td, nd, *a, **k: bao.append(td))
    monkeypatch.setattr(man_luong, "hop_xac_nhan", lambda *a, **k: False)  # file Chung cư: hỏi chuyển tab, bấm Thôi
    t = _tab(cua_so)
    t.mo_file(tao_file(tmp_path, cau_hinh("chung_cu"), [DONG_CC]))
    assert not bao and "File chưa dùng được" in t.nhan_file.text() and not t.nut_that.isEnabled()


def test_lien_ke_ghi_chu_che_so_cccd(cua_so, mau):
    _nap(cua_so, mau)
    _het_loi(cua_so)
    k = cua_so.phien.lo.ho_so[0].key
    cua_so.phien.store.mark(k, TrangThai.LOI, "CCCD 001234567890 không khớp", "")
    t = _tab(cua_so)
    t.mo_file(mau)
    note = t.bang.item(t.hang[k], 4)
    assert "001234567890" not in note.text() and "001234567890" not in note.data(S.KHOA) and "0012•••890" in note.data(S.KHOA)


def test_lien_ke_nap_file_trung_to_thua_thi_bao_va_loai_dong_trung(cua_so, mau, tmp_path, monkeypatch):
    from tiep_nhan.app import tab_lien_ke
    wb = load_workbook(mau)
    ws = wb.active
    ws.cell(8, 14).value, ws.cell(8, 15).value = ws.cell(7, 14).value, ws.cell(7, 15).value  # dòng 8 trùng tờ/thửa dòng 7
    f = tmp_path / "trung.xlsx"
    wb.save(f)
    bao = []
    monkeypatch.setattr(tab_lien_ke, "hop_thong_bao", lambda _w, tieu_de, chu, *a, **k: bao.append((tieu_de, chu)))
    _tab(cua_so).mo_file(f)
    lo = cua_so.phien.lo
    assert [h.dau.excel_row for h in lo.ho_so] == [6, 7]
    assert len(bao) == 1 and "dòng 8" in bao[0][1] and "dòng 7" in bao[0][1]


def test_lien_ke_tai_file_mau(cua_so, tmp_path, monkeypatch):
    from tiep_nhan.app import tab_lien_ke
    from tiep_nhan.domain.rules import kiem_tra_file
    from tiep_nhan.infra.excel_in import read_phieu
    ra = tmp_path / "phieu_chuyen_mau.xlsx"
    monkeypatch.setattr(tab_lien_ke.QFileDialog, "getSaveFileName", lambda *a, **k: (str(ra), ""))
    monkeypatch.setattr(tab_lien_ke, "hop_thong_bao", lambda *a, **k: None)
    _tab(cua_so).nut_mau.click()
    rows, van_de = kiem_tra_file(read_phieu(ra))
    assert len(rows) == 1 and not [v for v in van_de if v.muc == "loi"]


def _chi_tich(t, keys) -> None:
    """Tích đúng các dòng này trên bảng, bỏ tích dòng khác (như người dùng bấm ô tích)."""
    for k, i in t.hang.items():
        t.bang.item(i, 0).setCheckState(Qt.CheckState.Checked if k in keys else Qt.CheckState.Unchecked)


def test_lien_ke_tich_chon_ho_so_de_chay_va_chay_thu_giu_lua_chon(cua_so, mau, qtbot, monkeypatch):
    _nap(cua_so, mau)
    _het_loi(cua_so)
    p, t = cua_so.phien, _tab(cua_so)
    keys = [h.key for h in p.lo.ho_so]
    assert t.tich == set(keys) and t.chon_tat_ca.checkState() == Qt.CheckState.Checked
    t.bang.item(t.hang[keys[0]], 0).setCheckState(Qt.CheckState.Unchecked)
    assert t.chon_tat_ca.checkState() == Qt.CheckState.PartiallyChecked and t.dem_chon.text() == "Đã chọn 2/3"
    _chay(cua_so, qtbot, monkeypatch)
    assert t.chay_keys == keys[1:] and t.bang.item(t.hang[keys[0]], 2).text() == "Chờ"
    assert t.tich == set(keys[1:])  # chạy thử để soát: lần chạy thật dùng đúng các dòng đã tích


def _chay(w, qtbot, monkeypatch, that: bool = False):
    from tiep_nhan.app import tab_lien_ke
    monkeypatch.setattr(tab_lien_ke, "hop_xac_nhan", lambda *a, **k: True)
    _tab(w).bat_dau(that=that)
    qtbot.waitUntil(lambda: not w.phien.dang_chay, timeout=30_000)


def _chay_that(w, qtbot, monkeypatch, tra_loi):
    from tiep_nhan.app import man_luong
    _het_loi(w)
    monkeypatch.setattr(man_luong, "hop_nhap", lambda *a, **k: tra_loi)
    w.fake.so_phat_hanh_trung = {w.phien.lo.ho_so[0].key}
    _chi_tich(_tab(w), [w.phien.lo.ho_so[0].key])
    _chay(w, qtbot, monkeypatch, that=True)
    return w.phien.store.get(_tab(w).chay_keys[0])


def test_lien_ke_chay_thu_khong_luu_co_ket_qua_va_lich_su(cua_so, mau, qtbot, monkeypatch):
    _nap(cua_so, mau)
    _het_loi(cua_so)
    _chay(cua_so, qtbot, monkeypatch)
    t = _tab(cua_so)
    assert cua_so.fake.so_lan_luu == 0 and [t.bang.item(r, 2).text() for r in range(3)] == ["Chạy thử"] * 3
    assert not t.nut_xuat.isHidden() and t.nut_thu.isVisible() is t.nut_that.isVisible()
    lo = cua_so.phien.store.ds_lo()
    assert len(lo) == 1 and lo[0]["che_do"] == "Chạy thử" and lo[0]["so_ho_so"] == 3 and lo[0]["sheet"] == cua_so.phien.sheet
    assert cua_so.phien.settings.ds_can_bo[0] == "ndanh.tnmt"


def test_lien_ke_chay_that_phai_xac_nhan_dung_so_ho_so(cua_so, mau, monkeypatch):
    from tiep_nhan.app import tab_lien_ke
    _nap(cua_so, mau)
    _het_loi(cua_so)
    goi = []
    monkeypatch.setattr(tab_lien_ke, "hop_xac_nhan", lambda *a, **k: goi.append((a, k)) or False)
    _tab(cua_so).bat_dau(that=True)
    a, k = goi[0]
    assert a[1] == "Chạy thật 3 hồ sơ?" and a[4] == "Chạy thật 3 hồ sơ" and k["kieu"] == "chay_that"
    assert dict(a[3])["Người xử lý tiếp theo"] == "ndanh.tnmt"
    assert _tab(cua_so).worker is None and not cua_so.phien.dang_chay and cua_so.fake.so_lan_luu == 0


def test_lien_ke_lo_con_loi_khong_chay(cua_so, mau):
    _nap(cua_so, mau)
    _tab(cua_so).bat_dau(that=False)
    assert _tab(cua_so).worker is None and not cua_so.phien.dang_chay


def test_lien_ke_doi_nguoi_xu_ly_sau_khi_nap_thi_chay_voi_nguoi_moi(cua_so, mau, qtbot, monkeypatch):
    _nap(cua_so, mau)
    _het_loi(cua_so)
    p, t = cua_so.phien, _tab(cua_so)
    k = p.lo.ho_so[1].key
    _chi_tich(t, [k])
    t.can_bo.setCurrentText("moi.tnmt — Nguyễn Văn Mới")
    _chay(cua_so, qtbot, monkeypatch)
    assert p.can_bo == "moi.tnmt" and p.lo.ho_so[0].dau.can_bo == "moi.tnmt"  # dòng 6 để trống cột Cán bộ trong Excel
    assert [x["keys"] for x in p.store.ds_lo()] == [[k]] and t.chay_keys == [k]
    assert p.settings.ds_can_bo[0] == "moi.tnmt"


def test_lien_ke_trung_so_thi_hoi_so_moi_va_di_tiep(cua_so, mau, qtbot, monkeypatch):
    _nap(cua_so, mau)
    bg = _chay_that(cua_so, qtbot, monkeypatch, "ab12345678")
    assert bg.trang_thai is TrangThai.THANH_CONG and cua_so.fake.so_moi_nhan == ["AB 12345678"]
    assert cua_so.fake.so_lan_luu == 1


def test_lien_ke_trung_so_ma_huy_thi_can_kiem_tra(cua_so, mau, qtbot, monkeypatch):
    _nap(cua_so, mau)
    bg = _chay_that(cua_so, qtbot, monkeypatch, None)
    assert bg.trang_thai is TrangThai.CAN_KIEM_TRA and "AA 1" in bg.ghi_chu
    t = _tab(cua_so)
    assert t.bang.item(t.hang[bg.key], 2).text() == "Cần kiểm tra"


def test_lien_ke_tra_loi_sai_dang_coi_nhu_bo_qua(cua_so, mau, qtbot, monkeypatch):
    _nap(cua_so, mau)
    bg = _chay_that(cua_so, qtbot, monkeypatch, "TEST0001")
    assert bg.trang_thai is TrangThai.CAN_KIEM_TRA and cua_so.fake.so_moi_nhan == []


def test_lien_ke_chay_lai_khong_xoa_ho_so_da_co_ma(cua_so, mau, qtbot, monkeypatch):
    from tiep_nhan.app import tab_lien_ke
    _nap(cua_so, mau)
    bg = _chay_that(cua_so, qtbot, monkeypatch, None)
    assert bg.ma_ho_so
    bao: list[str] = []
    monkeypatch.setattr(tab_lien_ke, "hop_thong_bao", lambda _w, _t, chu, *a, **k: bao.append(chu))
    _tab(cua_so).chay_lai([bg.key])
    sau = cua_so.phien.store.get(bg.key)
    assert sau.trang_thai is TrangThai.CAN_KIEM_TRA and sau.ma_ho_so == bg.ma_ho_so
    assert "đã có mã" in bao[0] and _tab(cua_so).dai_chay_lai.isHidden()


def test_lien_ke_chay_lai_ho_so_dang_tao_giu_trang_thai_de_bat_buoc_tra_trung(cua_so, mau, qtbot, monkeypatch):
    _nap(cua_so, mau)
    _het_loi(cua_so)
    _chay(cua_so, qtbot, monkeypatch)
    p = cua_so.phien
    k = p.lo.ho_so[0].key
    p.store.mark(k, TrangThai.DANG_TAO, "Đã bấm Lưu, chưa xác nhận")
    p.ket_qua[k] = ("Lỗi", "mất mạng", "")
    _tab(cua_so).chay_lai([k])
    assert p.store.get(k).trang_thai is TrangThai.DANG_TAO and [h.key for h in p.can_chay] == [k] and p.da_reset


def test_lien_ke_chay_lai_hien_dai_va_bo_duoc(cua_so, mau, qtbot, monkeypatch):
    _nap(cua_so, mau)
    _het_loi(cua_so)
    _chay(cua_so, qtbot, monkeypatch)
    p, t = cua_so.phien, _tab(cua_so)
    a, b = p.lo.ho_so[0].key, p.lo.ho_so[1].key
    for k in (a, b):
        p.store.mark(k, TrangThai.LOI, "mất mạng", "")
        p.ket_qua[k] = ("Lỗi", "mất mạng", "")
    t.chay_lai([a])
    assert not t.dai_chay_lai.isHidden() and t.dai_chay_lai_chu.text() == "Lần chạy tới chỉ chạy lại 1 hồ sơ"
    assert [h.key for h in p.can_chay] == [a] and p.da_reset and t.bang.item(t.hang[a], 2).text() == "Chờ"
    t.bo_chay_lai()
    assert p.can_chay is None and t.dai_chay_lai.isHidden() and p.da_reset  # hồ sơ đã đặt lại vẫn được tra trùng
    t.chay_lai([b])
    _chay(cua_so, qtbot, monkeypatch)  # chạy thử để soát: danh sách chạy lại vẫn giữ cho lần chạy thật
    assert t.chay_keys == [b] and not t.dai_chay_lai.isHidden() and [h.key for h in p.can_chay] == [b] and p.da_reset
    _chay(cua_so, qtbot, monkeypatch, that=True)
    assert t.chay_keys == [b] and t.dai_chay_lai.isHidden() and p.can_chay is None and not p.da_reset


def test_lien_ke_xuat_excel_ket_qua(cua_so, mau, qtbot, monkeypatch, tmp_path):
    import shutil
    from tiep_nhan.app import tab_lien_ke
    f = tmp_path / "lo.xlsx"
    shutil.copyfile(mau, f)
    _nap(cua_so, f)
    _het_loi(cua_so)
    _chay(cua_so, qtbot, monkeypatch)
    mo = []
    monkeypatch.setattr(tab_lien_ke, "_mo", mo.append)
    _tab(cua_so).xuat()
    assert (tmp_path / "lo_ket_qua.xlsx").exists() and mo == [tmp_path]


def test_lien_ke_danh_sach_nguoi_xu_ly_lay_tu_mplis_khi_chay_va_chon_theo_tai_khoan(cua_so, mau, qtbot, monkeypatch):
    w = cua_so
    w.fake.danh_ba = {"a.nguyen": "Nguyễn Văn A", "b.tran": "Trần Thị B"}
    _nap(w, mau)
    _het_loi(w)
    _chay(w, qtbot, monkeypatch)
    assert w.phien.settings.danh_ba_can_bo == {"a.nguyen": "Nguyễn Văn A", "b.tran": "Trần Thị B"}
    t = _tab(w)
    chu = [t.can_bo.itemText(i) for i in range(t.can_bo.count())]
    assert chu[0] == "ndanh.tnmt" and "a.nguyen — Nguyễn Văn A" in chu and "b.tran — Trần Thị B" in chu
    t.can_bo.setCurrentText("b.tran — Trần Thị B")
    assert t._tai_khoan() == "b.tran"  # chỉ dùng tài khoản để chọn người trên MPLIS


def test_lien_ke_dang_chay_khong_doi_duoc_file_hay_chay_chong(cua_so, mau, tmp_path, monkeypatch):
    from tiep_nhan.app import tab_lien_ke
    bao = []
    monkeypatch.setattr(tab_lien_ke, "hop_thong_bao", lambda _w, td, *a, **k: bao.append(td))
    _nap(cua_so, mau)
    p, t = cua_so.phien, _tab(cua_so)
    cu = p.file
    p.dang_chay = True
    try:
        t.mo_file(tmp_path / "khac.xlsx")
        t.bat_dau()
        file_sau, worker = p.file, t.worker
    finally:
        p.dang_chay = False
    assert file_sau == cu and worker is None and bao == ["Đang chạy"]


def _co_lich_su(w, mau, qtbot, monkeypatch, so_lan=1):
    _nap(w, mau)
    _het_loi(w)
    for _ in range(so_lan):
        _chay(w, qtbot, monkeypatch)


def test_thanh_ben_chi_con_ba_muc_va_mo_vao_tab_lien_ke(cua_so):
    assert [cua_so.nav.item(i).text() for i in range(cua_so.nav.count())] == ["Tiếp nhận hồ sơ", "Lịch sử", "Cài đặt"]
    m = cua_so.man[S.LUONG]
    assert cua_so.stack.currentIndex() == S.LUONG and m.trang.currentWidget() is m.tabs["lien_ke"] and m.nut_tab[0].isChecked()


def _mo_tu_lich_su(w):
    ls = w.man[S.LICH_SU]
    w.di_toi(S.LICH_SU)
    ls.bang.selectRow(0)
    ls.nut_mo.click()


def test_lich_su_mo_lo_vao_tab_lien_ke_dung_che_do_gom_va_sheet(cua_so, mau, qtbot, monkeypatch):
    w, p = cua_so, cua_so.phien
    p.settings.che_do_gom = "ma_dau_vao"
    _co_lich_su(w, mau, qtbot, monkeypatch)
    sheet = p.sheet
    p.settings.che_do_gom = "moi_dong"
    p.che_do, p.sheet = CheDoGom.MOI_DONG, None  # như lúc mở app lại
    w.man[S.LUONG].mo_tab("chung_cu")
    _mo_tu_lich_su(w)
    m = w.man[S.LUONG]
    assert w.stack.currentIndex() == S.LUONG and m.trang.currentWidget() is m.tabs["lien_ke"] and m.nut_tab[0].isChecked()
    assert p.che_do is CheDoGom.THEO_MA_DAU_VAO and p.sheet == sheet and _tab(w).bang.rowCount() == len(p.lo.ho_so) == 1


def test_lich_su_mo_lo_bo_danh_sach_chay_lai_cu(cua_so, mau, qtbot, monkeypatch):
    w, p = cua_so, cua_so.phien
    _co_lich_su(w, mau, qtbot, monkeypatch)
    p.can_chay, p.da_reset = p.lo.ho_so[:1], True
    _mo_tu_lich_su(w)
    assert p.can_chay is None and p.da_reset is False


def test_dang_chay_khong_mo_lo_tu_lich_su(cua_so, mau, qtbot, monkeypatch):
    w = cua_so
    _co_lich_su(w, mau, qtbot, monkeypatch)
    w.phien.dang_chay = True
    try:
        _mo_tu_lich_su(w)
        man = w.stack.currentIndex()
    finally:
        w.phien.dang_chay = False
    assert man == S.LICH_SU


def test_lich_su_tao_lo_moi_mo_tab_lien_ke(cua_so):
    w = cua_so
    w.man[S.LUONG].mo_tab("chung_cu")
    w.di_toi(S.LICH_SU)
    w.man[S.LICH_SU].nut_moi.click()
    m = w.man[S.LUONG]
    assert w.stack.currentIndex() == S.LUONG and m.trang.currentWidget() is m.tabs["lien_ke"]


def test_dai_che_do_chi_hien_khi_dang_chay(cua_so, mau, qtbot, monkeypatch):
    from tiep_nhan.app import tab_lien_ke
    from tiep_nhan.app.main_window import DAU_CHAY_THAT
    w = cua_so
    _nap(w, mau)
    _het_loi(w)
    assert w.dai.isHidden()
    monkeypatch.setattr(tab_lien_ke, "hop_xac_nhan", lambda *a, **k: True)
    _tab(w).bat_dau(that=True)
    assert not w.dai.isHidden() and "CHẠY THẬT" in w.dai.chu.text() and w.windowTitle().startswith(DAU_CHAY_THAT)
    assert w.huy_hieu.get(S.LUONG)
    qtbot.waitUntil(lambda: not w.phien.dang_chay, timeout=30_000)
    assert w.dai.isHidden() and not w.huy_hieu


def test_lien_ke_moi_ho_so_dung_gia_tri_chua_anh_xa_deu_hien_loi(cua_so, mau):
    _nap(cua_so, mau)
    t = _tab(cua_so)
    assert [t.bang.item(r, 2).text() for r in range(3)] == ["Lỗi"] * 3  # lỗi BR-05 chỉ gắn dòng đầu, nhưng cả 3 hồ sơ dùng giá trị đó
    note = t.bang.item(2, 4).data(S.KHOA)
    assert "chưa ánh xạ danh mục MPLIS: Loại nhà 'Liền kề'" in note and "(dòng 6, 7, 8)" not in note


def test_lien_ke_dung_do_loi_chung_giu_trang_thai_cu_cua_dong(cua_so, mau, qtbot, monkeypatch):
    from tiep_nhan.app import man_luong
    _nap(cua_so, mau)
    _het_loi(cua_so)
    p, t = cua_so.phien, _tab(cua_so)
    k = p.lo.ho_so[0].key
    p.store.mark(k, TrangThai.DANG_TAO, "Đã bấm Lưu, chưa xác nhận")
    t.mo_file(mau)
    _du_so(cua_so)

    def hong():
        raise RuntimeError("không mở được trình duyệt")
    p.tao_port = hong
    monkeypatch.setattr(man_luong, "hop_thong_bao", lambda *a, **k: None)
    _chay(cua_so, qtbot, monkeypatch)
    assert t.bang.item(t.hang[k], 2).text() == "Cần kiểm tra" and p.ket_qua[k][0] == "Cần kiểm tra"


def test_lien_ke_chay_lan_hai_khong_doi_trang_thai_thanh_bo_qua(cua_so, mau, qtbot, monkeypatch):
    _nap(cua_so, mau)
    _het_loi(cua_so)
    _chay(cua_so, qtbot, monkeypatch, that=True)
    p, t = cua_so.phien, _tab(cua_so)
    k = p.lo.ho_so[0].key
    assert p.ket_qua[k][0] == "Thành công" and not t.tich
    t.chon_tat_ca.click()
    _chay(cua_so, qtbot, monkeypatch)
    assert t.bang.item(t.hang[k], 2).text() == "Thành công" and p.ket_qua[k][0] == "Thành công" and p.ket_qua[k][2]


@pytest.mark.parametrize("ma", ["chung_cu", "dat_nong_nghiep"])
def test_tab_luong_tai_file_mau_dung_cot_cua_luong(qtbot, tmp_path, monkeypatch, ma):
    from tiep_nhan.app import man_luong
    from tiep_nhan.core.batch import nap_lo_luong
    w, p = _man_luong(qtbot, tmp_path, monkeypatch, lambda: nullcontext(None))
    ra = tmp_path / "mau.xlsx"
    monkeypatch.setattr(man_luong.QFileDialog, "getSaveFileName", lambda *a, **k: (str(ra), ""))
    bao = []
    monkeypatch.setattr(man_luong, "hop_thong_bao", lambda _w, td, *a, **k: bao.append(td))
    t = w.man[S.LUONG].tabs[ma]
    t.nut_mau.click()
    assert bao == ["Đã lưu file mẫu"] and nap_lo_luong(ra, t.cfg).van_de == []


# ----- thả nhầm tab (02/12/2026: khách thả file Chung cư vào tab Nhà ở liền kề) -----
def test_tha_file_chung_cu_vao_tab_lien_ke_thi_hoi_mo_o_tab_chung_cu(cua_so, tmp_path, monkeypatch):
    from tiep_nhan.app import man_luong, tab_lien_ke
    from .test_luong import DONG_CC, cau_hinh, tao_file
    hoi, bao = [], []
    monkeypatch.setattr(man_luong, "hop_xac_nhan", lambda _w, td, nd, ct, nut, **k: hoi.append((td, nut)) or True)
    monkeypatch.setattr(tab_lien_ke, "hop_thong_bao", lambda _w, td, *a, **k: bao.append(td))
    f = tao_file(tmp_path, cau_hinh("chung_cu"), [DONG_CC])
    _tab(cua_so).mo_file(f)
    m = cua_so.man[S.LUONG]
    assert hoi == [("File này là mẫu Chung cư", "Mở ở tab Chung cư")] and not bao
    assert m.trang.currentWidget() is m.tabs["chung_cu"] and m.tabs["chung_cu"].lo.file == f


def test_tha_file_lien_ke_vao_tab_chung_cu_thi_hoi_mo_o_tab_lien_ke(cua_so, mau, monkeypatch):
    from tiep_nhan.app import man_luong
    hoi = []
    monkeypatch.setattr(man_luong, "hop_xac_nhan", lambda _w, td, nd, ct, nut, **k: hoi.append(td) or False)
    cua_so.man[S.LUONG].tabs["chung_cu"].mo_file(mau)
    assert hoi == ["File này là mẫu Nhà ở liền kề"] and cua_so.phien.lo is None  # bấm Thôi: không nạp sang tab khác


def test_file_khong_dung_mau_nao_bao_ten_cot_excel(cua_so, tmp_path, monkeypatch):
    from openpyxl import Workbook
    from tiep_nhan.app import tab_lien_ke
    bao = []
    monkeypatch.setattr(tab_lien_ke, "hop_thong_bao", lambda _w, td, nd, *a, **k: bao.append(nd))
    f = tmp_path / "la.xlsx"
    wb = Workbook()
    wb.active.append(["STT", "Họ tên"])
    wb.save(f)
    _tab(cua_so).mo_file(f)
    assert bao and "Mã đầu vào" in bao[0] and "Số tờ" in bao[0] and "ma_dau_vao" not in bao[0]


def test_cap_nhat_tai_bo_cai_chay_im_lang_roi_dong(cua_so, monkeypatch, tmp_path):
    m, chay, thoat = cua_so.man[S.CAI_DAT], [], []
    monkeypatch.setattr(S, "tra_ban_moi", lambda v: ("9.9.9", "https://x/NhapPhieuMPLIS-Setup-9.9.9.exe", 3))
    monkeypatch.setattr(S, "hop_xac_nhan", lambda *a, **k: True)
    monkeypatch.setattr(S.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(S, "tai_ve", lambda url, dich, td: td(3) and dich.write_bytes(b"exe") > 0)
    monkeypatch.setattr(S.subprocess, "Popen", lambda a: chay.append(a))
    monkeypatch.setattr(S.QApplication, "quit", lambda: thoat.append(1))
    m._cap_nhat()
    assert chay == [[str(tmp_path / "NhapPhieuMPLIS-Setup-9.9.9.exe"), "/SILENT", "/SUPPRESSMSGBOXES", "/CLOSEAPPLICATIONS", "/NORESTART", "/MOLAI=1"]]
    assert thoat == [1]


def test_cap_nhat_khong_lam_khi_dang_chay_lo(cua_so, monkeypatch):
    m, bao = cua_so.man[S.CAI_DAT], []
    cua_so.phien.dang_chay = True
    monkeypatch.setattr(S, "tra_ban_moi", lambda v: pytest.fail("không được tra khi đang chạy"))
    monkeypatch.setattr(S, "hop_thong_bao", lambda *a, **k: bao.append(a[1]))
    m._cap_nhat()
    cua_so.phien.dang_chay = False  # để đóng cửa sổ cuối test không hiện hộp "Đang chạy"
    assert bao == ["Đang chạy lô"]


def test_tab_luong_danh_dau_da_xong_thi_thoi_bao_loi_cu_va_khong_chay_lai(qtbot, tmp_path, monkeypatch):
    from tiep_nhan.app import man_luong
    from tiep_nhan.mplis.fake import FakeLuong
    from .test_luong import DONG_CC, cau_hinh, tao_file

    fake = FakeLuong()
    w, p = _man_luong(qtbot, tmp_path, monkeypatch, lambda: nullcontext(fake))
    monkeypatch.setattr(man_luong, "hop_xac_nhan", lambda *a, **k: True)
    t = w.man[S.LUONG].tabs["chung_cu"]
    f = tao_file(tmp_path, cau_hinh("chung_cu"), [DONG_CC])
    t.mo_file(f)
    k = t.lo.dong[0].key
    p.store.mark(k, TrangThai.CAN_KIEM_TRA, "Dòng 4, bước 'Thêm GCN': lỗi cũ", "BN-1")
    t.mo_file(f)
    t.danh_dau_xong([k])
    assert p.store.get(k).trang_thai is TrangThai.THANH_CONG and p.store.get(k).ma_ho_so == "BN-1"
    assert t.bang.item(0, 2).text() == "Thành công" and "lỗi cũ" not in t.bang.item(0, 4).text() and k not in t.tich
    t.mo_file(f)  # mở lại file: vẫn Thành công, không tích để chạy
    assert t.bang.item(0, 2).text() == "Thành công" and k not in t.tich


def test_lien_ke_danh_dau_da_xong(cua_so, mau, monkeypatch):
    from tiep_nhan.app import man_luong
    _nap(cua_so, mau)
    _het_loi(cua_so)
    p, t = cua_so.phien, _tab(cua_so)
    k = p.lo.ho_so[0].key
    p.store.mark(k, TrangThai.CAN_KIEM_TRA, "lỗi cũ", "BN-2")
    monkeypatch.setattr(man_luong, "hop_xac_nhan", lambda *a, **k: True)
    t.danh_dau_xong([k])
    assert p.store.get(k).trang_thai is TrangThai.THANH_CONG and p.ket_qua[k][0] == "Thành công"
    assert t.bang.item(t.hang[k], 2).text() == "Thành công"


# ----- Nhà ở liền kề lần 2: Chuyển thuế -----
def _them_cot_thue(mau, tmp_path, bo_dong: int | None = None):
    """Bản sao file mẫu ẩn danh có nhóm cột Thuế nối sau cột cuối (vị trí khác file người dùng: tool tìm cột theo tiêu đề)."""
    import tomllib

    from openpyxl.utils import get_column_letter

    from tiep_nhan.domain.luong import CauHinhLuong
    from tiep_nhan.infra.config import config_file
    from .test_luong import DONG_LK_THUE
    cfg = CauHinhLuong.tu_dict("lien_ke", tomllib.loads(config_file("luong/lien_ke.toml").read_text(encoding="utf-8")))
    wb = load_workbook(mau)
    ws = wb[[x for x in wb.sheetnames if x.lower().startswith("phieu chuyen")][0]]
    dau = ws.max_column + 2
    dong = [r for r in range(cfg.so_dong_tieu_de + 1, ws.max_row + 1) if ws.cell(r, 14).value is not None]  # cột N Thửa đất
    for i, t in enumerate(cfg.cot):
        c = dau + i
        ws.cell(cfg.so_dong_tieu_de, c, cfg.cot[t]["tieu_de"])
        for r in dong:
            if r != bo_dong:
                ws.cell(r, c, DONG_LK_THUE[t])
    assert get_column_letter(dau) != cfg.cot["ma_ho_so"]["cot"]
    f = tmp_path / "lien_ke_thue.xlsx"
    wb.save(f)
    return f


def _chuyen_thue(w, qtbot, monkeypatch, port):
    from tiep_nhan.app import tab_lien_ke
    hoi = []
    monkeypatch.setattr(tab_lien_ke, "hop_xac_nhan", lambda *a, **k: hoi.append(a) or True)
    w.phien.tao_port = lambda: nullcontext(port)
    _tab(w).nut_thue.click()
    qtbot.waitUntil(lambda: not w.phien.dang_chay, timeout=30_000)
    return hoi


def test_lien_ke_chuyen_thue_chi_chay_ho_so_lan_1_da_thanh_cong(cua_so, mau, tmp_path, qtbot, monkeypatch):
    from tiep_nhan.mplis.fake import FakeLuong
    _nap(cua_so, _them_cot_thue(mau, tmp_path))
    _het_loi(cua_so)
    p, t = cua_so.phien, _tab(cua_so)
    a, b = p.lo.ho_so[0], p.lo.ho_so[1]
    p.store.mark(a.key, TrangThai.THANH_CONG, "Xong", "BN-1", duong_dan="https://x/CapNhatHoSo?id=1")
    _chi_tich(t, [a.key, b.key])
    port = FakeLuong()
    hoi = _chuyen_thue(cua_so, qtbot, monkeypatch, port)
    assert hoi[0][1] == "Chuyển thuế 1 hồ sơ?" and "chưa chạy thật xong" in hoi[0][2]
    assert port.mo == ["https://x/CapNhatHoSo?id=1"] and port.so_lan_luu == 0
    assert [x for _, x in port.goi][0] == "lap_phieu_chuyen" and port.goi[-1][1] == "cap_nhat_phieu_chuyen"
    assert {r for r, _ in port.goi} == {a.excel_rows[0]}
    assert p.store.get("thue|" + a.key).trang_thai is TrangThai.THANH_CONG
    assert p.store.get(a.key).trang_thai is TrangThai.THANH_CONG and p.store.get(b.key).trang_thai is TrangThai.CHO
    o = t.bang.item(t.hang[a.key], 4).data(S.KHOA) or t.bang.item(t.hang[a.key], 4).text()
    assert t.bang.item(t.hang[a.key], 2).text() == "Thành công" and "Chuyển thuế" in o


def test_lien_ke_chuyen_thue_mo_lai_file_hien_trang_thai_lan_2(cua_so, mau, tmp_path, qtbot, monkeypatch):
    from tiep_nhan.mplis.fake import FakeLuong
    f = _them_cot_thue(mau, tmp_path)
    _nap(cua_so, f)
    _het_loi(cua_so)
    p, t = cua_so.phien, _tab(cua_so)
    a = p.lo.ho_so[0]
    p.store.mark(a.key, TrangThai.THANH_CONG, "Xong", "BN-1", duong_dan="https://x/CapNhatHoSo?id=1")
    _chi_tich(t, [a.key])
    _chuyen_thue(cua_so, qtbot, monkeypatch, FakeLuong(loi={(a.excel_rows[0], "nha"): RuntimeError("MPLIS chậm")}))
    _nap(cua_so, f)
    assert p.ket_qua[a.key][0] == "Cần kiểm tra" and p.ket_qua[a.key][1].startswith("Chuyển thuế")


def test_lien_ke_chuyen_thue_file_khong_co_cot_thue_thi_bao(cua_so, mau, monkeypatch):
    from tiep_nhan.app import tab_lien_ke
    _nap(cua_so, mau)
    _het_loi(cua_so)
    p, t = cua_so.phien, _tab(cua_so)
    a = p.lo.ho_so[0]
    p.store.mark(a.key, TrangThai.THANH_CONG, "Xong", "BN-1", duong_dan="https://x/CapNhatHoSo?id=1")
    _chi_tich(t, [a.key])
    bao = []
    monkeypatch.setattr(tab_lien_ke, "hop_thong_bao", lambda *x, **k: bao.append(x))
    t.nut_thue.click()
    assert bao and "cột Thuế" in bao[0][1] and "Mã đầu vào" in bao[0][2]
    assert not p.dang_chay and t.worker is None
