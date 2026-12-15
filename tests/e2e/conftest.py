"""Fixture e2e: Chromium headless thật + MPLIS giả (mplis_gia.py) qua context.route; mọi URL khác bị chặn."""
from __future__ import annotations

import pytest
from playwright.sync_api import expect, sync_playwright

from tiep_nhan.core.state import StateStore
from tiep_nhan.domain.danh_muc import DanhMuc
from tiep_nhan.infra.config import Settings
from tiep_nhan.mplis.locators import Locators
from tiep_nhan.mplis.pages.tiep_nhan import TiepNhanPage
from tiep_nhan.mplis.ui_adapter import PlaywrightMplis

from ..conftest import CONFIG
from .mplis_gia import MplisGia

CHO_MS = 5000  # thời gian chờ ngắn để test nhanh; code đặt riêng timeout dài hơn ở vài chỗ (chỉ tốn khi lỗi)


@pytest.fixture(scope="session")
def chromium():
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True)
        yield b
        b.close()


@pytest.fixture
def gia() -> MplisGia:
    return MplisGia()


@pytest.fixture
def store(tmp_path) -> StateStore:
    return StateStore(tmp_path / "s.sqlite3")


@pytest.fixture
def mplis(chromium, gia, tmp_path, monkeypatch):
    """PlaywrightMplis dựng không qua __enter__ (không mở profile Chromium của người dùng, không trace, không chụp ảnh)."""
    monkeypatch.setenv("APPDATA", str(tmp_path))  # config_file không lấy bản luong/*.toml người dùng đã sửa
    ctx = chromium.new_context(viewport={"width": 1366, "height": 900}, locale="vi-VN")
    ctx.route("**/*", gia.xu_ly)
    page = ctx.new_page()
    page.on("pageerror", lambda e: gia.loi_js.append(str(e)))
    page.set_default_timeout(CHO_MS)
    expect.set_options(timeout=CHO_MS)
    s = Settings()
    m = PlaywrightMplis(s, Locators.doc(CONFIG / "locators.toml"), DanhMuc.doc(CONFIG / "danh_muc.toml"))
    m.page, m.ctx = page, ctx
    m.form = TiepNhanPage(page, m.L, s.mplis_url)
    m.form.dm = m.dm
    m.trace_start = lambda k: None
    m.trace_stop = lambda k, keep: None
    m.chup = lambda k: ""
    yield m
    ctx.close()
    assert not gia.loi_js, f"Lỗi JS trong MPLIS giả: {gia.loi_js}"
    assert not gia.bi_chan, f"Có request ra ngoài MPLIS giả: {gia.bi_chan}"
