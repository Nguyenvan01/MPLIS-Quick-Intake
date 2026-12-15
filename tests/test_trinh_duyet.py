"""Phiên đăng nhập của tool: chọn Chrome hay Edge, giữ cửa sổ khi phiên mất lúc đóng. Trình duyệt giả, không mở gì thật."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from playwright.sync_api import Error

from tiep_nhan.infra.config import Settings
from tiep_nhan.mplis import trinh_duyet as T

GOC = "https://hye.mplis.gov.vn"


class _May:
    """Máy giả: `co` là các trình duyệt đã cài; `phien_ben`: phiên còn sau khi đóng trình duyệt."""

    def __init__(self, co=("chrome",), phien_ben=True, nhan_cookie=True):
        self.co, self.phien_ben, self.nhan_cookie = co, phien_ben, nhan_cookie
        self.da_vao, self.mo = False, []  # mo: các trình duyệt đã mở
        self.chromium = self

    def launch_persistent_context(self, user_data_dir, channel, headless, **_k):
        if channel not in self.co:
            raise Error(f"Chromium distribution '{channel}' is not found at /x")
        ctx = _Ctx(self, user_data_dir, channel, headless)
        self.mo.append(ctx)
        return ctx

    def stop(self) -> None: ...


class _Ctx:
    def __init__(self, may, thu_muc, kenh, an):
        self.may, self.thu_muc, self.kenh, self.an, self.dong, self.vao = may, thu_muc, kenh, an, False, may.da_vao and may.phien_ben
        self.url = ""
        self.pages = [self]

    def set_default_timeout(self, _ms) -> None: ...
    def wait_for_load_state(self) -> None: ...

    def goto(self, url):
        self.url = url if self.vao else f"{GOC}/Account/Login"
        return SimpleNamespace(status=200)

    def wait_for_url(self, _u, timeout) -> None:  # người dùng đăng nhập xong
        self.vao = self.may.da_vao = True
        self.url = f"{GOC}/dc/"

    def cookies(self):
        return [{"name": "phien"}]

    def add_cookies(self, _ds) -> None:
        self.vao = self.may.nhan_cookie

    def new_cdp_session(self, _trang):
        return SimpleNamespace(send=lambda *_a: {"windowId": 1}, detach=lambda: None)

    def close(self) -> None:
        self.dong = True


@pytest.fixture
def mo(monkeypatch, tmp_path):
    monkeypatch.setattr(T, "profile_dir", lambda ten: tmp_path / ten)

    def _mo(**k):
        td, may = T.TrinhDuyet(Settings(mplis_url=GOC)), _May(**k)
        td._pw = may
        return td, may
    return _mo


def test_chua_dang_nhap_thi_kiem_bang_trinh_duyet_an_roi_dong(mo):
    td, may = mo()
    assert td.kiem_phien() is False and [(c.an, c.dong) for c in may.mo] == [(True, True)]


def test_dang_nhap_xong_dong_han_cua_so_roi_kiem_lai_bang_trinh_duyet_an(mo):
    td, may = mo()
    assert td.dang_nhap() is True
    assert [(c.an, c.dong) for c in may.mo] == [(False, True), (True, True)]
    assert len({c.thu_muc for c in may.mo}) == 1 and may.mo[0].thu_muc.endswith("chrome-profile")


def test_phien_mat_khi_dong_thi_giu_cua_so_va_luot_chay_dung_chung(mo):
    td, may = mo(phien_ben=False)
    assert td.dang_nhap() is True
    giu = may.mo[-1]
    assert not giu.an and not giu.dong
    ctx = td.muon(hien=False)
    td.tra(ctx)
    assert ctx is giu and not giu.dong and td.kiem_phien() is True  # chạy xong không đóng: đóng là mất phiên
    td.dong()
    assert giu.dong


def test_khong_khoi_phuc_duoc_phien_thi_lan_dang_nhap_sau_giu_luon_cua_so(mo):
    td, may = mo(phien_ben=False, nhan_cookie=False)
    assert td.dang_nhap() is False and all(c.dong for c in may.mo)
    assert td.dang_nhap() is True and not may.mo[-1].dong


def test_may_khong_co_chrome_thi_dung_edge_voi_thu_muc_rieng(mo):
    td, may = mo(co=("msedge",))
    td.kiem_phien()
    assert td.kenh == "msedge" and may.mo[0].thu_muc.endswith("edge-profile")


def test_may_khong_co_trinh_duyet_nao_thi_bao_ro(mo):
    td, _may = mo(co=())
    with pytest.raises(T.KhongCoTrinhDuyet, match="Cài Chrome"):
        td.kiem_phien()
