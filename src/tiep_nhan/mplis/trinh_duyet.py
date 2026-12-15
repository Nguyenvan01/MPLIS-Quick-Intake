"""Trình duyệt của tool: Chrome cài trên máy, hồ sơ (profile) riêng của tool, không đụng hồ sơ Chrome người dùng.

Đăng nhập bằng cửa sổ hiện, xong thì đóng hẳn và kiểm tra phiên bằng trình duyệt ẩn trên cùng hồ sơ. MPLIS mà làm mất phiên khi
đóng trình duyệt thì giữ cửa sổ đã đăng nhập, để ngoài màn hình, và mọi lượt chạy dùng chung cửa sổ đó.
Máy không có Chrome thì dùng Edge với hồ sơ khác, nên phải đăng nhập lại.

Playwright chỉ dùng được trên luồng đã mở nó: mọi việc chạm trình duyệt đi qua `tren_luong_trinh_duyet`.
"""
from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import urljoin

from loguru import logger
from playwright.sync_api import BrowserContext, Error, Page, TimeoutError as HetGio, sync_playwright

from ..infra.config import Settings, profile_dir
from .pages.tiep_nhan import da_dang_nhap

KENH: tuple[tuple[str, str], ...] = (("chrome", "chrome-profile"), ("msedge", "edge-profile"))  # (channel, thư mục hồ sơ)
NGOAI_MAN = -32000
_luong = ThreadPoolExecutor(1, thread_name_prefix="trinh-duyet")


def tren_luong_trinh_duyet[T](ham: Callable[[], T]) -> T:
    return _luong.submit(ham).result()


class KhongCoTrinhDuyet(RuntimeError):
    def __init__(self) -> None:
        super().__init__("Máy không có Google Chrome và Microsoft Edge. Cài Chrome rồi mở lại phần mềm.")


class TrinhDuyet:
    def __init__(self, settings: Settings, cac_kenh: tuple[tuple[str, str], ...] = KENH):
        self.s, self.cac_kenh = settings, cac_kenh
        self.kenh: str | None = None            # channel mở được gần nhất
        self._pw: Any = None
        self._giu: BrowserContext | None = None  # cửa sổ đã đăng nhập đang giữ ngoài màn hình
        self._phai_giu = False                   # phiên mất khi đóng và không khôi phục được: lần đăng nhập sau không đóng nữa

    # ----- mở, đóng -----
    def _mo(self, hien: bool, ngoai_man: bool = False) -> BrowserContext:
        if self._pw is None:
            if getattr(sys, "frozen", False):
                os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "0"
            self._pw = sync_playwright().start()
        args = ([f"--window-position={NGOAI_MAN},{NGOAI_MAN}", "--window-size=1366,900"] if ngoai_man
                else ["--start-maximized"] if hien else ["--window-size=1366,900"])
        for kenh, thu_muc in self.cac_kenh:
            try:
                ctx = self._pw.chromium.launch_persistent_context(
                    user_data_dir=str(profile_dir(thu_muc)), channel=kenh, headless=not hien, slow_mo=self.s.slow_mo_ms,
                    no_viewport=True, args=args)
            except Error as e:
                if "is not found at" in str(e):  # máy không cài trình duyệt này: thử cái sau
                    continue
                raise
            self.kenh = kenh
            ctx.set_default_timeout(self.s.timeout_ms)
            return ctx
        raise KhongCoTrinhDuyet

    def muon(self, hien: bool) -> BrowserContext:
        """Trình duyệt cho một lượt chạy; xong phải gọi `tra`."""
        if self._giu is not None:
            try:
                self._giu.cookies()  # cửa sổ giữ có thể đã bị người dùng đóng
            except Error:
                self._giu = None
        if self._giu is None:
            return self._mo(hien)
        if hien:
            self._dat_cua_so(self._giu, 40, 40)
        return self._giu

    def tra(self, ctx: BrowserContext) -> None:
        if ctx is self._giu:
            self._dat_cua_so(ctx, NGOAI_MAN, NGOAI_MAN)
        else:
            ctx.close()

    def _dat_cua_so(self, ctx: BrowserContext, trai: int, tren: int) -> None:
        try:
            cdp = ctx.new_cdp_session(_trang(ctx))
            id_ = cdp.send("Browser.getWindowForTarget")["windowId"]
            cdp.send("Browser.setWindowBounds", {"windowId": id_, "bounds": {"windowState": "normal"}})
            cdp.send("Browser.setWindowBounds", {"windowId": id_, "bounds": {"left": trai, "top": tren, "width": 1366, "height": 900}})
            cdp.detach()
        except Error as e:  # không dời được cửa sổ thì vẫn chạy được, chỉ là nhìn thấy nó
            logger.warning(f"Không dời được cửa sổ trình duyệt: {str(e)[:150]}")

    def dong(self) -> None:
        try:
            if self._giu is not None:
                self._giu.close()
        except Error:
            pass  # cửa sổ đã bị đóng từ trước
        finally:
            self._giu = None
            if self._pw is not None:
                self._pw.stop()
                self._pw = None

    def xoa_phien(self) -> None:
        self.dong()
        for _, thu_muc in KENH:
            shutil.rmtree(profile_dir(thu_muc), ignore_errors=True)

    # ----- phiên đăng nhập -----
    def _con_phien(self, ctx: BrowserContext) -> bool:
        trang = _trang(ctx)
        tra = trang.goto(urljoin(self.s.mplis_url, "/dc/"))
        if tra is not None and tra.status >= 500:
            raise RuntimeError(f"MPLIS không phản hồi (lỗi {tra.status}), thử lại sau ít phút")
        return da_dang_nhap(trang.url, self.s.mplis_url)

    def kiem_phien(self) -> bool:
        """Phiên còn hạn không; xem bằng trình duyệt ẩn (hoặc cửa sổ đang giữ)."""
        ctx = self.muon(hien=False)
        try:
            return self._con_phien(ctx)
        finally:
            if ctx is not self._giu:
                ctx.close()

    def dang_nhap(self, dung: Callable[[], bool] = lambda: False) -> bool:
        """Mở cửa sổ cho người dùng tự đăng nhập. False: người dùng đóng cửa sổ, bấm dừng, hoặc phải đăng nhập thêm lần nữa."""
        if self._giu is not None:
            self._giu.close()
            self._giu = None
        ctx = self._mo(hien=True)
        try:
            trang = _trang(ctx)
            trang.goto(urljoin(self.s.mplis_url, "/dc/"))
            while not da_dang_nhap(trang.url, self.s.mplis_url):
                if dung():
                    ctx.close()
                    return False
                try:
                    trang.wait_for_url(lambda u: da_dang_nhap(u, self.s.mplis_url), timeout=1000)
                except HetGio:
                    pass
            trang.wait_for_load_state()
            cookie = ctx.cookies()
        except Error as e:
            logger.info(f"Cửa sổ đăng nhập đóng trước khi vào được MPLIS: {type(e).__name__}")
            try:
                ctx.close()
            except Error:
                pass
            return False
        if self._phai_giu:
            self._giu = ctx
            self._dat_cua_so(ctx, NGOAI_MAN, NGOAI_MAN)
            return True
        ctx.close()
        if self.kiem_phien():
            return True
        logger.info("Phiên MPLIS mất khi đóng trình duyệt: giữ cửa sổ ngoài màn hình")
        ctx = self._mo(hien=True, ngoai_man=True)
        ctx.add_cookies(cookie)  # chỉ nằm trong bộ nhớ: người dùng khỏi đăng nhập hai lần
        self._dat_cua_so(ctx, NGOAI_MAN, NGOAI_MAN)  # macOS bỏ qua --window-position lúc mở
        if self._con_phien(ctx):
            self._giu = ctx
            return True
        ctx.close()
        self._phai_giu = True
        return False


def _trang(ctx: BrowserContext) -> Page:
    return ctx.pages[0] if ctx.pages else ctx.new_page()
