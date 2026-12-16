"""Chạy Runner trong QThread, để giao diện không bị treo."""
from __future__ import annotations

import threading
from collections.abc import Callable
from typing import ContextManager

from loguru import logger
from PySide6.QtCore import QThread, Signal

from pathlib import Path

from ..core.batch import LoLuong
from ..core.kiem_mplis import kiem_lo
from ..core.loi import ly_do_loi
from ..core.luong_runner import LuongRunner
from ..core.runner import Runner, RunOptions
from ..core.state import StateStore
from ..domain.luong import CauHinhLuong, DongLuong
from ..domain.models import HoSo
from ..infra.excel_kiem import file_kiem
from ..infra.logging import che_so_trong_chu
from ..mplis.port import HetPhien, KhongDungApi, LuongPort, MplisPort
from ..mplis.trinh_duyet import TrinhDuyet, tren_luong_trinh_duyet

DA_DANG_NHAP, CAN_DANG_NHAP, LOI_DANG_NHAP = "da", "can", "loi"


class DangNhapWorker(QThread):
    """Kiểm tra phiên MPLIS (mở=False) hoặc mở cửa sổ cho người dùng đăng nhập (mở=True)."""
    xong = Signal(str, str)  # DA_DANG_NHAP | CAN_DANG_NHAP | LOI_DANG_NHAP, ghi chú

    def __init__(self, trinh_duyet: TrinhDuyet, mo: bool):
        super().__init__()
        self.td, self.mo, self._stop = trinh_duyet, mo, False

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        td = self.td
        try:
            co = tren_luong_trinh_duyet((lambda: td.dang_nhap(lambda: self._stop)) if self.mo else td.kiem_phien)
        except Exception as e:  # noqa: BLE001 — mất mạng, thiếu trình duyệt: báo ở thanh bên, không chặn việc khác
            logger.warning(f"Không kiểm tra được phiên MPLIS: {type(e).__name__}: {str(e)[:200]}")
            self.xong.emit(LOI_DANG_NHAP, ly_do_loi(e))
            return
        ghi_chu = "Máy không có Chrome nên tool dùng Microsoft Edge, cần đăng nhập riêng" if td.kenh == "msedge" and not co else ""
        self.xong.emit(DA_DANG_NHAP if co else CAN_DANG_NHAP, ghi_chu)


class Worker(QThread):
    event = Signal(str, str, str, str)  # key, trạng thái, ghi chú, mã hồ sơ
    hoi_so = Signal(str, str)           # mô tả thửa, số phát hành bị trùng
    danh_ba = Signal(dict)              # tài khoản -> họ tên người xử lý lấy từ MPLIS

    def __init__(self, ho_so: list[HoSo], store: StateStore, tao_port: Callable[[], ContextManager[MplisPort]],
                 opts: RunOptions):
        super().__init__()
        self._stop = False
        self.het_phien = False  # dừng vì phiên MPLIS hết hạn: giao diện chuyển sang Cần đăng nhập
        self._co_tra_loi = threading.Event()
        self._so_moi = ""
        self.ho_so, self.store, self.tao_port, self.opts = ho_so, store, tao_port, opts

    def stop(self) -> None:
        self._stop = True

    def tra_loi(self, so: str) -> None:
        self._so_moi = so
        self._co_tra_loi.set()

    def _hoi_so(self, mo_ta: str, so: str) -> str | None:
        """Chạy trong luồng này; chờ người dùng trả lời trên giao diện."""
        self._co_tra_loi.clear()
        self.hoi_so.emit(mo_ta, so)
        while not self._co_tra_loi.wait(1):  # bấm Dừng thì thôi chờ, không treo luồng chạy
            if self._stop:
                return None
        return self._so_moi or None

    def _lay_danh_ba(self, m: MplisPort) -> None:
        """Làm mới danh sách người xử lý cho ô Người xử lý ở tab Nhà ở liền kề; lỗi thì bỏ qua, không ảnh hưởng lượt chạy."""
        try:
            ds = m.ds_nguoi_xu_ly()
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Không lấy được danh sách người xử lý: {type(e).__name__}: {str(e)[:150]}")
            return
        if ds:
            self.danh_ba.emit(ds)

    def run(self) -> None:
        tren_luong_trinh_duyet(self._lam)

    def _lam(self) -> None:
        try:
            with self.tao_port() as m:
                m.hoi_so_moi = self._hoi_so
                m.ghi_api = not self.opts.dry_run  # chạy thử luôn điền trên giao diện để chụp ảnh
                m.nguoi_chon = self.opts.nguoi_chon
                m.cho_dang_nhap()
                self._lay_danh_ba(m)
                Runner(self.ho_so, m, self.store, self.opts, on_event=self.event.emit,
                       should_stop=lambda: self._stop).run()
        except Exception as e:  # noqa: BLE001
            logger.exception("Dừng do lỗi chung")
            self.het_phien = isinstance(e, HetPhien)
            self.event.emit("", "Lỗi", f"Dừng do lỗi chung: {ly_do_loi(e)}", "")


class LuongWorker(QThread):
    """Chạy LuongRunner (các luồng mới) trong QThread."""
    event = Signal(str, str, str, str)  # key, trạng thái, ghi chú, mã hồ sơ
    hoi_so = Signal(str, str)           # mô tả, số phát hành MPLIS báo trùng

    def __init__(self, cfg: CauHinhLuong, dong: list[DongLuong], store: StateStore, tao_port: Callable[[], ContextManager[LuongPort]],
                 dry_run: bool, can_bo: str, co_san: list[tuple[DongLuong, str, str]] | None = None):
        """co_san: chạy trên hồ sơ đã tạo (Liền kề → Chuyển thuế), mỗi việc là (dòng, địa chỉ hồ sơ, số biên nhận)."""
        super().__init__()
        self._stop = False
        self.het_phien = False  # dừng vì phiên MPLIS hết hạn: giao diện chuyển sang Cần đăng nhập
        self._co_tra_loi = threading.Event()
        self._so_moi = ""
        self.cfg, self.dong, self.store, self.tao_port, self.dry_run, self.can_bo = cfg, dong, store, tao_port, dry_run, can_bo
        self.co_san = co_san

    def stop(self) -> None:
        self._stop = True

    def tra_loi(self, so: str) -> None:
        self._so_moi = so
        self._co_tra_loi.set()

    def _hoi_so(self, mo_ta: str, so: str) -> str | None:
        self._co_tra_loi.clear()
        self.hoi_so.emit(mo_ta, so)
        while not self._co_tra_loi.wait(1):  # bấm Dừng thì thôi chờ, không treo luồng chạy
            if self._stop:
                return None
        return self._so_moi or None

    def run(self) -> None:
        tren_luong_trinh_duyet(self._lam)

    def _lam(self) -> None:
        try:
            with self.tao_port() as m:
                m.hoi_so_moi = self._hoi_so  # MPLIS báo trùng số phát hành: hỏi số mới, hộp GCN vẫn mở
                m.cho_dang_nhap()
                r = LuongRunner(self.cfg, self.dong, m, self.store, dry_run=self.dry_run, can_bo=self.can_bo,
                                on_event=self.event.emit, should_stop=lambda: self._stop)
                if self.co_san is not None:
                    r.chay_ho_so_co_san(self.co_san)
                else:
                    r.run()
        except Exception as e:  # noqa: BLE001
            logger.exception("Dừng do lỗi chung")
            self.het_phien = isinstance(e, HetPhien)
            self.event.emit("", "Lỗi", f"Dừng do lỗi chung: {ly_do_loi(e)}", "")


class KiemWorker(QThread):
    """"Kiểm trên MPLIS" (chỉ đọc) cho một file của luồng mới, trong QThread."""
    tien_do = Signal(int, int)  # đã kiểm, tổng số dòng
    xong = Signal(str, dict)    # đường dẫn file _da_kiem.xlsx, số dòng theo nhóm
    loi = Signal(str)

    def __init__(self, lo: LoLuong, store: StateStore, tao_port: Callable[[], ContextManager[LuongPort]]):
        super().__init__()
        self.lo, self.store, self.tao_port = lo, store, tao_port
        self._stop = False
        self.het_phien = False

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        tren_luong_trinh_duyet(self._lam)

    def _lam(self) -> None:
        dich = file_kiem(self.lo.file)
        try:
            with self.tao_port() as m:
                m.cho_dang_nhap()
                f, dem = kiem_lo(self.lo, m, self.store, tien_do=self.tien_do.emit, should_stop=lambda: self._stop)
            self.xong.emit(str(f), dict(dem))
        except HetPhien:
            self.het_phien = True
            self.loi.emit("Phiên đăng nhập MPLIS đã hết: đăng nhập lại rồi bấm Kiểm trên MPLIS lại.")
        except KhongDungApi:
            self.loi.emit("Đang bật \"Chạy hoàn toàn trên giao diện\" trong Cài đặt: tắt đi để kiểm trên MPLIS.")
        except PermissionError as e:
            if e.filename and Path(e.filename) == dich:
                self.loi.emit(f"Hãy đóng file {dich.name} trong Excel rồi bấm lại.")
            else:
                self.loi.emit(f"Không có quyền truy cập {e.filename or 'file'}: {e.strerror or e}")
        except Exception as e:  # noqa: BLE001 — báo trên giao diện, không làm sập app
            logger.exception("Kiểm trên MPLIS dừng")
            self.loi.emit(che_so_trong_chu(f"{type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}")[:300])
