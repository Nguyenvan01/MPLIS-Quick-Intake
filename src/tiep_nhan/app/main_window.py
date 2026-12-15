"""Cửa sổ chính: thanh điều hướng, trạng thái đăng nhập MPLIS và các màn hình trong app/screens.py."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from loguru import logger
from PySide6.QtCore import QEasingCurve, QLockFile, QPointF, QRect, QRectF, QSize, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QCloseEvent, QColor, QFont, QFontInfo, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow, QStackedWidget, QStyle,
                               QStyledItemDelegate, QVBoxLayout, QWidget)

from .. import __version__
from ..infra.config import Settings, app_dir
from ..infra.logging import che_so_trong_chu
from ..mplis.trinh_duyet import KENH, TrinhDuyet, tren_luong_trinh_duyet
from . import screens as S
from .giao_dien import (CO_CHU, NAV_CHON, TRANG, TY_LE, VONG_FOCUS, NhanTrangThai, NutPhu, _font, ap_giao_dien,
                        chuyen_canh, co_hieu_ung, hop_thong_bao, nap_font, ve_anh)
from .screens import MAN_HINH, Phien, phien_mac_dinh
from .worker import CAN_DANG_NHAP, DA_DANG_NHAP, DangNhapWorker

ICON_MUC = ("excel", "dong_ho", "cai_dat")  # Tiếp nhận hồ sơ, Lịch sử, Cài đặt
TIEU_DE = f"Thêm mới nhanh hồ sơ tiếp nhận MPLIS — v{__version__}"
DAU_CHAY_THAT = "● CHẠY THẬT – "


class _DelegateNav(QStyledItemDelegate):
    """Vẽ icon, chữ và huy hiệu của từng mục."""
    CAO = 50  # ô chọn cao 46, hai mục cách nhau 4

    def __init__(self, cua_so: "MainWindow"):
        super().__init__(cua_so)
        self.w = cua_so

    def sizeHint(self, o, i) -> QSize:
        return QSize(0, self.CAO)

    def paint(self, p: QPainter, o, i) -> None:
        r, g = i.row(), o.rect
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        khung = QRectF(g).adjusted(0, 0, 0, -4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(NAV_CHON))
        if self.w.y_truot is not None:  # đang trượt: mỗi dòng vẽ phần ô chọn đi qua mình, viewport cắt theo dòng
            p.setClipRect(g)
            p.drawRoundedRect(QRectF(khung.x(), self.w.y_truot, khung.width(), khung.height()), 8, 8)
            p.setClipping(False)
        elif o.state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver):
            p.setOpacity(1 if o.state & QStyle.StateFlag.State_Selected else .5)
            p.drawRoundedRect(khung, 8, 8)
            p.setOpacity(1)
        if o.state & QStyle.StateFlag.State_HasFocus and o.state & QStyle.StateFlag.State_KeyboardFocusChange:
            p.setPen(QPen(QColor(VONG_FOCUS), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(khung.adjusted(1, 1, -1, -1), 8, 8)
        tam = QPointF(khung.x() + 22, khung.center().y())
        p.drawPixmap(QRectF(tam.x() - 10, tam.y() - 10, 20, 20), ve_anh(ICON_MUC[r], TRANG, 20), QRectF(0, 0, 40, 40))
        phai = khung.right() - 10
        if r in self.w.dang_chay:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(TRANG))
            p.drawEllipse(QPointF(phai - 4, khung.center().y()), 4, 4)
            phai -= 14
        p.setFont(_font(CO_CHU, QFont.Weight.DemiBold))
        p.setPen(QColor(TRANG))
        chu = QRect(int(khung.x()) + 44, g.y(), int(phai - khung.x()) - 44, int(khung.height()))
        p.drawText(chu, Qt.AlignmentFlag.AlignVCenter, p.fontMetrics().elidedText(i.data(), Qt.TextElideMode.ElideRight, chu.width()))
        p.restore()


class MainWindow(QMainWindow):
    def __init__(self, phien: Phien | None = None) -> None:
        super().__init__()
        self.setWindowTitle(TIEU_DE)
        self.setMinimumSize(1080, 660)
        cho = self.screen().availableGeometry()
        self.resize(min(1440, int(cho.width() * .96)), min(900, int(cho.height() * .94)))
        self.phien = phien or phien_mac_dinh()
        self.dang_chay: set[int] = set()  # mục có chấm trắng "đang chạy"
        self.dn: DangNhapWorker | None = None
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setItemDelegate(_DelegateNav(self))
        self.nav.setMouseTracking(True)
        self.nav.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.stack = QStackedWidget()
        self.man = [lop(self.phien, self.di_toi) for _, lop in MAN_HINH]
        for (ten, _), m in zip(MAN_HINH, self.man):
            self.nav.addItem(QListWidgetItem(ten))
            self.stack.addWidget(m)
            m.doi.connect(self._lam_moi)
        self.man[S.LICH_SU].mo_lo.connect(self._mo_lo)
        self.nav.currentRowChanged.connect(self._doi_man)
        self.y_truot: float | None = None  # vị trí ô chọn trên thanh trái trong lúc trượt; None khi đứng yên
        self.dong_nav = QVariantAnimation(self, duration=180, easingCurve=QEasingCurve.Type.OutCubic)
        self.dong_nav.valueChanged.connect(self._truot)
        self.dong_nav.finished.connect(lambda: self._truot(None))
        root = QWidget()
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._thanh_trai())
        lay.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.nav.setCurrentRow(0)
        for i in range(len(self.man)):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self).activated.connect(lambda i=i: self.di_toi(i))
        QShortcut(QKeySequence("Ctrl+,"), self).activated.connect(lambda: self.di_toi(S.CAI_DAT))
        self._lam_moi()

    def _thanh_trai(self) -> QWidget:
        khung = QWidget()
        khung.setObjectName("khungNav")
        khung.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        khung.setFixedWidth(224)
        ten, phu, ban = QLabel("Phòng Cấp giấy"), QLabel("Thủ tục hành chính"), QLabel(f"Phiên bản {__version__}")
        ten.setFont(_font(18, QFont.Weight.Bold))
        self.nhan_dn, self.phu_dn = NhanTrangThai(), QLabel()
        for o in (phu, ban, self.phu_dn):
            o.setObjectName("navPhu")
        self.phu_dn.setWordWrap(True)
        self.nut_dn = NutPhu("Đăng nhập")
        self.nut_dn.clicked.connect(self._bam_dang_nhap)
        dau, cuoi = QVBoxLayout(), QVBoxLayout()
        dau.setContentsMargins(10, 0, 10, 0)
        dau.setSpacing(2)
        dau.addWidget(ten)
        dau.addWidget(phu)
        cuoi.setContentsMargins(10, 0, 10, 0)
        cuoi.setSpacing(10)
        for w in (self.nhan_dn, self.phu_dn, self.nut_dn, ban):
            cuoi.addWidget(w)
        lay = QVBoxLayout(khung)
        lay.setContentsMargins(14, 24, 14, 24)
        lay.setSpacing(28)
        lay.addLayout(dau)
        lay.addWidget(self.nav, 1)
        lay.addLayout(cuoi)
        return khung

    # ----- đăng nhập MPLIS -----
    def kiem_dang_nhap(self, mo: bool = False) -> None:
        """Kiểm tra phiên bằng trình duyệt ẩn; mo=True: mở cửa sổ cho người dùng đăng nhập."""
        p = self.phien
        if p.trinh_duyet is None or self.dn is not None or (mo and p.dang_chay):
            return
        self.dn = DangNhapWorker(p.trinh_duyet, mo)
        self.dn.xong.connect(self._dang_nhap_xong)
        self.dn.finished.connect(self._dang_nhap_het)
        p.cho_dang_nhap = mo
        self.phu_dn.setText("")
        self.man[S.LUONG].hien()
        self._lam_moi()
        self.dn.start()

    def _bam_dang_nhap(self) -> None:
        if self.phien.cho_dang_nhap:
            self.dn.stop()
            self.nut_dn.setEnabled(False)
        else:
            self.kiem_dang_nhap(mo=True)

    def _dang_nhap_xong(self, trang_thai: str, ghi_chu: str) -> None:
        self.phien.dang_nhap = trang_thai
        self.phu_dn.setText(ghi_chu)

    def _dang_nhap_het(self) -> None:
        mo, self.dn = self.phien.cho_dang_nhap, None
        self.phien.cho_dang_nhap = False
        self.man[S.LUONG].hien()
        self._lam_moi()
        if mo:
            self.raise_()
            self.activateWindow()

    def dong_trinh_duyet(self) -> None:
        """Lúc thoát: dừng việc đăng nhập đang chờ, đóng cửa sổ trình duyệt đang giữ ngoài màn hình."""
        if self.dn is not None:
            self.dn.stop()
            self.dn.wait()
        if self.phien.trinh_duyet is not None:
            tren_luong_trinh_duyet(self.phien.trinh_duyet.dong)

    def _lam_moi(self) -> None:
        """Vẽ lại phần phụ thuộc trạng thái chạy: chấm "đang chạy", trạng thái đăng nhập, tiêu đề cửa sổ."""
        p = self.phien
        self.dang_chay = {S.LUONG} if p.dang_chay else set()
        self.nav.viewport().update()
        self.man[S.CAI_DAT].hien()
        self.setWindowTitle((DAU_CHAY_THAT if p.che_do_chay in ("that", "thue") else "") + TIEU_DE)
        dang_kiem = self.dn is not None and not p.cho_dang_nhap
        chu, mau = (("Chờ bạn đăng nhập…", "Cần kiểm tra") if p.cho_dang_nhap else ("Đang kiểm tra phiên…", "Chờ") if dang_kiem
                    else ("Đã đăng nhập MPLIS", "Thành công") if p.dang_nhap == DA_DANG_NHAP
                    else ("Cần đăng nhập", "Cần kiểm tra") if p.dang_nhap == CAN_DANG_NHAP else ("Chưa rõ phiên đăng nhập", "Chờ"))
        self.nhan_dn.dat(chu, mau)
        self.nhan_dn.setVisible(p.trinh_duyet is not None)
        self.phu_dn.setVisible(bool(self.phu_dn.text()))
        self.nut_dn.setText("Thôi" if p.cho_dang_nhap else "Đăng nhập")
        self.nut_dn.setVisible(p.trinh_duyet is not None and not dang_kiem and p.dang_nhap != DA_DANG_NHAP or p.cho_dang_nhap)
        self.nut_dn.setEnabled(not p.dang_chay)

    def _mo_lo(self, x: dict | None) -> None:
        """Lịch sử → mở lại file ở đúng loại hồ sơ (None: chỉ về màn Tiếp nhận hồ sơ)."""
        if self.phien.dang_chay:
            return
        self.di_toi(S.LUONG)
        if x:
            self.man[S.LUONG].mo_tab(x["loai"]).mo_lai(x)

    def di_toi(self, i: int) -> None:
        self.nav.setCurrentRow(i)
        self.man[i].hien()  # gọi lại cả khi đang ở sẵn màn đó, vì dữ liệu lô đã đổi
        self._lam_moi()

    def _y_muc(self, i: int) -> float:
        return self.nav.visualItemRect(self.nav.item(i)).y()

    def _truot(self, y: float | None) -> None:
        self.y_truot = y
        self.nav.viewport().update()

    def _doi_man(self, i: int) -> None:
        cu = self.stack.currentIndex()
        hieu_ung = self.isVisible() and cu != i and co_hieu_ung()
        anh_cu = self.stack.currentWidget().grab() if hieu_ung else None
        self.stack.setCurrentIndex(i)
        self.man[i].hien()
        self._lam_moi()
        if hieu_ung:
            chuyen_canh(self.stack, anh_cu)
            self.dong_nav.stop()
            self.dong_nav.setStartValue(float(self._y_muc(cu)))
            self.dong_nav.setEndValue(float(self._y_muc(i)))
            self.dong_nav.start()

    def closeEvent(self, e: QCloseEvent) -> None:
        if self.phien.dang_chay:  # đóng QThread đang chạy làm hỏng ứng dụng và có thể ngắt giữa lúc ghi
            x, y = self.phien.tien_do or (0, 0)
            hop_thong_bao(self, "Đang chạy", f"Tool đang chạy hồ sơ {x}/{y}. Bấm Dừng lại và chờ xong rồi đóng.", "canh_bao")
            e.ignore()
        else:
            e.accept()


def _mo_chromium_an() -> str:
    """Mở Chromium đi kèm bản cài ở chế độ ẩn rồi đóng: xác nhận không phải cài thêm trình duyệt."""
    if getattr(sys, "frozen", False):
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "0"
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True)
        trang = b.new_page()
        trang.set_content("<p>ok</p>")
        chu = trang.inner_text("p")
        b.close()
    return chu


def _mo_trinh_duyet_may(s: Settings) -> dict[str, str]:
    """Mở ẩn từng trình duyệt tool dùng để chạy (Chrome, Edge) trên hồ sơ riêng rồi đóng."""
    kq = {}
    for kenh in KENH:
        td = TrinhDuyet(s, (kenh,))
        try:
            td.muon(hien=False).close()
            kq[kenh[0]] = "ok"
        except Exception as e:  # noqa: BLE001 — ghi lỗi ra file thay vì làm app sập
            kq[kenh[0]] = f"{type(e).__name__}: {e}"[:300]
        finally:
            td.dong()
    return kq


def tu_kiem(w: MainWindow, ra: Path) -> bool:
    """Chế độ tự kiểm sau khi cài (biến môi trường NHAP_PHIEU_KIEM_CAI): ghi kết quả ra file để máy kiểm tra đọc."""
    try:
        chromium = _mo_chromium_an()
    except Exception as e:  # noqa: BLE001 — ghi lỗi ra file thay vì làm app sập
        chromium = f"{type(e).__name__}: {e}"[:300]
    nap_font()
    kq = {"phien_ban": __version__, "cua_so": w.isVisible(), "font": QFontInfo(_font(14)).family(), "chromium": chromium,
          "trinh_duyet": _mo_trinh_duyet_may(w.phien.settings)}
    ra.write_text(json.dumps(kq, ensure_ascii=False), encoding="utf-8")
    return chromium == "ok"


def bao_loi_chua_bat(loai: type[BaseException], e: BaseException, tb) -> None:
    """sys.excepthook: bản --windowed không có console nên lỗi trong slot Qt bị nuốt im lặng nếu không ghi log và báo."""
    logger.opt(exception=(loai, e, tb)).error("Lỗi chưa bắt trong giao diện")
    hop_thong_bao(QApplication.activeWindow(), "Lỗi không mong muốn", che_so_trong_chu(f"{loai.__name__}: {e}")[:500]
                  + "\nChi tiết đã ghi vào log. Thao tác vừa rồi có thể chưa xong.", "loi")


def khoa_mot_ban(thu_muc: Path) -> QLockFile:
    """Khoá chỉ cho một bản app. Bản trước bị tắt ngang thì Qt thấy tiến trình đã chết và cho lấy lại khoá."""
    khoa = QLockFile(str(thu_muc / "dang_mo.lock"))
    khoa.setStaleLockTime(0)  # không hết hạn theo giờ: app mở cả ngày vẫn giữ khoá
    return khoa


def main() -> int:
    sys.excepthook = bao_loi_chua_bat
    os.environ["QT_SCALE_FACTOR"] = str(TY_LE)  # phải đặt trước khi tạo QApplication
    app = QApplication.instance() or QApplication(sys.argv)
    ap_giao_dien(app)
    duong = os.environ.get("NHAP_PHIEU_KIEM_CAI")
    khoa = khoa_mot_ban(app_dir())
    if not khoa.tryLock(0) and not duong:
        hop_thong_bao(None, "Phần mềm đang mở", "Mỗi máy chỉ mở một cửa sổ để hai bản không cùng ghi lên MPLIS. Hãy dùng cửa sổ đang mở.")
        return 0
    w = MainWindow()
    w.show()
    app.aboutToQuit.connect(w.dong_trinh_duyet)
    if duong:
        QTimer.singleShot(1500, lambda: app.exit(0 if tu_kiem(w, Path(duong)) else 1))
    else:
        w.kiem_dang_nhap()
    return app.exec()
