"""Hệ giao diện: bảng màu, QSS, thành phần và hộp thoại dùng chung. Mọi màn hình chỉ lấy màu từ đây."""
from __future__ import annotations

import re
import struct
import sys
import unicodedata
from pathlib import Path
from collections.abc import Callable, Sequence

from PySide6.QtCore import QBuffer, QByteArray, QEasingCurve, QIODevice, QElapsedTimer, QEvent, QObject, QPointF, QPropertyAnimation, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetrics, QIcon, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QApplication, QDialog, QComboBox, QFrame, QGraphicsOpacityEffect, QGridLayout, QHBoxLayout,
                               QLabel, QLayout, QLineEdit, QProgressBar, QPushButton, QSizePolicy, QStyle, QStyledItemDelegate, QStyleOptionViewItem,
                               QVBoxLayout, QWidget)

from ..infra.config import assets_dir, sub_dir
from ..infra.logging import che_so_trong_chu
from .icon_lucide import ICON

# ===== Token của hệ thiết kế: mọi màn hình chỉ lấy màu, font từ đây =====
# Tông xanh lá đậm theo bản thiết kế người dùng duyệt 15/12/2026 (claude.ai/artifact/XS4NwX1ga4eBrLebeqKYLA).
NEN_APP, NEN_THE = "#F3F6F4", "#FFFFFF"                                         # nền trang, nền thẻ và ô nhập
VIEN, VIEN_DAM, VIEN_NUT, VIEN_O = "#CFDAD5", "#7FA598", "#9DB5AC", "#7F978D"   # viền thẻ, viền khi rê, viền nút phụ, viền ô nhập
CHU, CHU_PHU, CHU_NHAN = "#14241F", "#4B5D56", "#4B5D56"                        # chữ chính, phụ, gợi ý trong ô
TRANG = "#FFFFFF"
NUT_CHINH, NUT_CHINH_RE, NUT_CHINH_BAM = "#0B6B57", "#0A5F4E", "#084C3E"
NUT_TAT_NEN, NUT_TAT_CHU = "#DCE4E1", "#4B5D56"                                 # nút chính bị tắt: vẫn đọc được chữ
LIEN_KET, VONG_FOCUS = "#0B6B57", "#E39A2D"
NHAN, NHAN_DAM = "#0B6B57", NUT_CHINH_BAM                                       # mục đang chọn, icon nhấn
NEN_RE, NEN_CHON, CHON_THE = "#EDF6F3", "#E6F3EF", "#E6F3EF"                    # rê chuột, mục chọn, dòng chọn trong thẻ
NEN_PHAN_DOAN = "#DCE6E2"                                                       # rãnh nhóm phân đoạn, thanh tiến độ
KE_BANG, NEN_DANG_CHAY = "#E3EAE7", "#EDF6F3"
CHU_MO = "#7F978D"                                                              # icon trang trí ở trạng thái trống
NAV_NEN, NAV_CHON, NAV_CHU_PHU = "#0F3D34", "#22594D", "#B9D3CA"                # thanh bên
NUT_DUNG = "#A3261B"                                                            # nút Dừng lại
# Be Vietnam Pro (assets/fonts, giấy phép OFL): đủ chữ Việt. Host Grotesk, Instrument Sans trong prompt thiếu dấu tiếng Việt nên không dùng.
FONT_TIEU_DE = ["Be Vietnam Pro", "Segoe UI", ".AppleSystemUIFont", "Arial"]
FONT_NOI_DUNG = ["Be Vietnam Pro", "Segoe UI", ".AppleSystemUIFont", "Arial"]
CO_TIEU_DE_MAN, CO_TIEU_DE_HOP, CO_TIEU_DE_THE, CO_CHU, CO_NHAN, CO_NHO = 28, 21, 17, 15, 14, 13   # các cỡ chữ của bản thiết kế
TY_LE = 1.0  # phóng to / thu nhỏ cả phần mềm (QT_SCALE_FACTOR); 1.0 = đúng cỡ bản thiết kế

# trạng thái -> (chữ, nền, chấm); chữ trên nền đạt WCAG AA >= 4.5:1 (đo trong tests/test_giao_dien.py)
_DAT, _CHO, _XEM, _HONG = ("#084C3E", "#DDF0EA", "#0B6B57"), ("#33463F", "#E6EBE9", "#7F978D"), ("#7A3B00", "#FFE9CC", "#C96A00"), ("#8F1F15", "#FBE3E0", "#A3261B")
_DANG = (TRANG, NUT_CHINH, NUT_CHINH)
TRANG_THAI = {
    # trạng thái trong store và file Excel kết quả
    "Thành công": _DAT, "Đã có sẵn": _CHO, "Cần kiểm tra": _XEM, "Lỗi": _HONG, "Chạy thử": _DAT, "Đã chuyển": _CHO, "Đang chạy": _DANG, "Chờ": _CHO,
    # nhãn hiện trong bảng hồ sơ
    "Hợp lệ": _CHO, "Cần sửa": _XEM, "Đang chờ": _CHO, "Đang xử lý": _DANG, "Chạy thử đạt": _DAT, "Chạy thử lỗi": _HONG, "Đã tạo": _DAT,
    "Chưa tạo được": _HONG, "Đã chuyển thuế": _DAT, "Chưa chuyển thuế": _HONG,
}
CHU_LOI = TRANG_THAI["Lỗi"][0]
NEN_XU_LY_TAY, VIEN_XU_LY_TAY = TRANG_THAI["Cần kiểm tra"][1], TRANG_THAI["Cần kiểm tra"][1]
CAM = "#C96A00"                                                                 # viền ô chưa chọn ở màn Ánh xạ
BONG = 10         # khoảng chừa quanh thẻ: hai thẻ kề nhau cách nhau 20px
VAI_PHU = Qt.ItemDataRole.UserRole + 1  # dòng chữ thứ hai trong ô bảng
VAI_MAU = Qt.ItemDataRole.UserRole + 3  # trạng thái quyết định màu nhãn, khi chữ hiện không phải tên trạng thái


def _font(co: int, dam: QFont.Weight = QFont.Weight.Normal, gian: float = 0.0) -> QFont:
    f = QFont()
    f.setFamilies(FONT_NOI_DUNG)
    f.setPixelSize(co)
    f.setWeight(dam)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, gian)
    return f


def _font_tieu_de(co: int) -> QFont:
    f = _font(co, QFont.Weight.Bold)
    f.setFamilies(FONT_TIEU_DE)
    return f


def font_so(co: int = 13, dam: QFont.Weight = QFont.Weight.Normal) -> QFont:
    """Font đơn cách cho mã hồ sơ, số phát hành, giờ trong nhật ký."""
    f = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    f.setFamilies(["Consolas", "Menlo", f.family()])
    f.setPixelSize(co)
    f.setWeight(dam)
    return f


QSS = f"""
QWidget {{ color: {CHU}; }}
QLabel, QCheckBox, QRadioButton {{ background: transparent; }}
QDialog {{ background: {NEN_THE}; }}
QToolTip {{ background: {CHU}; color: {TRANG}; border: none; padding: 6px 10px; }}
QMenu {{ background: {NEN_THE}; border: 1px solid {VIEN}; padding: 6px; }}
QMenu::item {{ padding: 9px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {NEN_CHON}; }}
QMenu::item:disabled {{ color: {CHU_MO}; }}
QMenu::separator {{ height: 1px; background: {VIEN}; margin: 6px 4px; }}
QLabel#moTa {{ color: {CHU_PHU}; }}
QLabel#phu {{ color: {CHU_PHU}; font-size: {CO_NHAN}px; }}
QLabel#nhanNho {{ color: {CHU_PHU}; font-size: {CO_NHO}px; }}
QLabel#giaTri {{ font-weight: 600; }}
QLabel#nhanO {{ font-size: {CO_NHAN}px; font-weight: 600; color: {CHU}; }}
QLabel#tieuDeThe {{ font-size: {CO_TIEU_DE_THE}px; font-weight: 600; }}
QFrame#keNgang {{ background: {VIEN}; border: none; }}
QWidget#khungNav {{ background: {NAV_NEN}; }}
QWidget#khungNav QLabel {{ color: {TRANG}; }}
QWidget#khungNav QLabel#navPhu {{ color: {NAV_CHU_PHU}; font-size: {CO_NHO}px; }}
QWidget#khungNav QPushButton {{ background: transparent; color: {TRANG}; border-color: {NAV_CHU_PHU}; }}
QWidget#khungNav QPushButton:hover {{ background: {NAV_CHON}; }}
QListWidget#nav {{ background: transparent; border: none; outline: 0; }}
QLineEdit, QComboBox {{
    background: {NEN_THE}; border: 1px solid {VIEN_O}; border-radius: 8px; padding: 0 12px; min-height: 42px; color: {CHU};
    selection-background-color: {NEN_PHAN_DOAN}; selection-color: {CHU}; }}
QLineEdit:hover, QComboBox:hover {{ border-color: {NHAN}; }}
QLineEdit:focus, QComboBox:focus {{ border: 2px solid {VONG_FOCUS}; padding: 0 11px; min-height: 40px; }}
QLineEdit:disabled, QComboBox:disabled {{ background: {NEN_APP}; color: {CHU_PHU}; border-color: {VIEN}; }}
QLineEdit[loi="true"] {{ border: 2px solid {TRANG_THAI["Lỗi"][2]}; padding: 0 11px; min-height: 40px; }}
QComboBox[chuaChon="true"] {{ border: 2px solid {CAM}; padding: 0 11px; min-height: 40px; }}
QComboBox QLineEdit, QComboBox QLineEdit:focus {{ border: none; padding: 0; min-height: 0; background: transparent; }}
QComboBox {{ combobox-popup: 0; }}
QComboBox::drop-down {{ border: none; width: 30px; }}
QComboBox::down-arrow {{ image: url("MUI_TEN"); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {NEN_THE}; border: 1px solid {VIEN}; border-radius: 8px; padding: 4px; outline: 0;
    font-size: {CO_CHU}px; selection-background-color: {NEN_CHON}; selection-color: {CHU}; }}
QComboBox QAbstractItemView::item {{ min-height: 20px; padding: 8px 12px; border-radius: 6px; color: {CHU}; }}
QComboBox QAbstractItemView::item:hover {{ background: {NEN_RE}; }}
QComboBox QAbstractItemView::item:selected {{ background: {NEN_CHON}; color: {NHAN}; font-weight: 600; }}
QPushButton {{ background: {NEN_THE}; color: {CHU}; border: 1px solid {VIEN_NUT}; border-radius: 8px; padding: 0 16px;
    min-height: 42px; max-height: 42px; font-size: {CO_NHAN}px; font-weight: 600; }}
QPushButton:hover {{ background: {NEN_RE}; border-color: {VIEN_DAM}; }}
QPushButton:pressed {{ background: {NEN_CHON}; }}
QPushButton:focus {{ border: 2px solid {VONG_FOCUS}; padding: 0 15px; min-height: 40px; max-height: 40px; }}
QPushButton:disabled {{ color: {CHU_NHAN}; border-color: {VIEN}; background: {NEN_THE}; }}
QPushButton::menu-indicator {{ image: none; }}
QPushButton#chinh {{ background: {NUT_CHINH}; color: {TRANG}; border: 2px solid {NUT_CHINH}; padding: 0 20px; min-height: 44px; max-height: 44px;
    font-size: {CO_CHU}px; }}
QPushButton#chinh:hover {{ background: {NUT_CHINH_RE}; }}
QPushButton#chinh:pressed {{ background: {NUT_CHINH_BAM}; }}
QPushButton#chinh:focus {{ border: 2px solid {VONG_FOCUS}; }}
QPushButton#chinh:disabled {{ background: {NUT_TAT_NEN}; color: {NUT_TAT_CHU}; border-color: {NUT_TAT_NEN}; }}
QPushButton[lon="true"] {{ font-size: 16px; min-height: 46px; max-height: 46px; padding: 0 12px; }}
QPushButton#dung {{ color: {NUT_DUNG}; border: 1px solid {NUT_DUNG}; min-height: 48px; max-height: 48px; }}
QPushButton#dung:disabled {{ color: {CHU_PHU}; border-color: {VIEN}; }}
QPushButton#chu {{ background: transparent; border: 2px solid transparent; color: {LIEN_KET}; padding: 0 8px; min-height: 36px; max-height: 36px;
    font-size: {CO_CHU}px; font-weight: 500; text-decoration: underline; }}
QPushButton#chu:hover {{ color: {NHAN_DAM}; background: transparent; }}
QPushButton#chu:focus {{ border-color: {VONG_FOCUS}; }}
QPushButton#chip:checked {{ background: {CHU}; color: {TRANG}; border-color: {CHU}; }}
QPushButton#chip:checked:focus {{ border: 2px solid {VONG_FOCUS}; }}
QPushButton#phan {{ background: transparent; border: 2px solid transparent; border-radius: 6px; min-height: 32px; max-height: 32px;
    padding: 0 12px; color: {CHU_PHU}; }}
QPushButton#phan:focus {{ border-color: {VONG_FOCUS}; }}
QPushButton#phan:checked {{ background: {NEN_THE}; color: {NHAN}; }}
QFrame#nhomPhan {{ background: {NEN_PHAN_DOAN}; border-radius: 8px; }}
QToolButton#tep {{ background: transparent; border: 1px solid {VIEN_NUT}; border-radius: 8px; }}
QToolButton#tep:hover {{ background: {NEN_RE}; border-color: {VIEN_DAM}; }}
QToolButton#tep:focus {{ border: 2px solid {VONG_FOCUS}; }}
QToolButton#tep:disabled {{ border-color: {VIEN}; }}
QCheckBox, QRadioButton {{ spacing: 8px; border: 2px solid transparent; border-radius: 8px; padding: 2px; }}
QCheckBox:focus, QRadioButton:focus {{ border-color: {VONG_FOCUS}; }}
QCheckBox#tichHet {{ font-size: {CO_NHO}px; font-weight: 600; color: {CHU_PHU}; }}
QCheckBox::indicator, QRadioButton::indicator, QTableView::indicator {{ width: 20px; height: 20px; }}
QCheckBox::indicator:unchecked, QTableView::indicator:unchecked {{ image: url("O_TICH_TAT"); }}
QCheckBox::indicator:checked, QTableView::indicator:checked {{ image: url("O_TICH_BAT"); }}
QCheckBox::indicator:indeterminate {{ image: url("O_TICH_MOT_PHAN"); }}
QRadioButton::indicator:unchecked {{ image: url("O_TRON_TAT"); }}
QRadioButton::indicator:checked {{ image: url("O_TRON_BAT"); }}
QTableWidget, QTreeWidget {{ background: transparent; border: 2px solid transparent; outline: 0; font-size: {CO_NHAN}px; }}
QTableWidget:focus, QTreeWidget:focus {{ border-color: {VONG_FOCUS}; }}
QListWidget, QTextBrowser, QPlainTextEdit {{ background: transparent; border: none; outline: 0; }}
QTableWidget::item, QTreeWidget::item {{ border: none; border-bottom: 1px solid {KE_BANG}; padding: 6px 10px; }}
QTableWidget::item:selected, QTreeWidget::item:selected {{ background: {CHON_THE}; color: {CHU}; }}
QHeaderView, QHeaderView::section {{ background: {NEN_APP}; }}
QHeaderView::section {{ border: none; border-bottom: 1px solid {VIEN}; padding: 10px; font-size: {CO_NHO}px; font-weight: 600; color: {CHU_PHU}; }}
QProgressBar {{ border: none; background: {NEN_PHAN_DOAN}; border-radius: 5px; min-height: 10px; max-height: 10px; color: transparent; }}
QProgressBar::chunk {{ background: {NUT_CHINH}; border-radius: 5px; }}
QProgressBar#manh {{ min-height: 8px; max-height: 8px; border-radius: 4px; }}
QProgressBar#manh::chunk {{ border-radius: 4px; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ width: 8px; background: transparent; }}
QScrollBar:horizontal {{ height: 8px; background: transparent; }}
QScrollBar::handle {{ background: {VIEN_NUT}; border-radius: 4px; min-height: 28px; min-width: 28px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ width: 0; height: 0; background: none; }}
"""


def _mui_ten() -> str:
    """QSS chỉ nhận ảnh từ file: vẽ một lần vào thư mục dữ liệu, khỏi phải đóng gói thêm tài nguyên."""
    path = sub_dir("giao_dien") / "mui_ten.png"
    ve_anh("xuong", CHU_PHU, 24).save(str(path))
    return path.as_posix()


def _o_chon(tron: bool, bat: bool | None) -> str:
    """Ảnh ô tích và nút tròn: QSS đặt kích thước ::indicator thì Qt không còn tự vẽ ô. bat=None: ô tích "một phần" (gạch ngang)."""
    ten = f"{'tron' if tron else 'tich'}_{'mot_phan' if bat is None else 'bat' if bat else 'tat'}.png"
    path = sub_dir("giao_dien") / ten
    co, ti_le = 20, 2
    pm = QPixmap(co * ti_le, co * ti_le)
    pm.setDevicePixelRatio(ti_le)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r = QRectF(1, 1, 18, 18)
    if bat is None:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(NHAN))
        p.drawRoundedRect(r, 5, 5)
        but = QPen(QColor(TRANG), 2)
        but.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(but)
        p.drawLine(QPointF(6, 10), QPointF(14, 10))
    elif bat and not tron:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(NHAN))
        p.drawRoundedRect(r, 5, 5)
        p.drawPixmap(QRectF(3, 3, 14, 14), ve_anh("xong", TRANG, 14), QRectF(0, 0, 28, 28))
    else:
        p.setPen(QPen(QColor(NHAN if bat else VIEN_O), 1.5))
        p.setBrush(QColor(NEN_THE))
        p.drawEllipse(r) if tron else p.drawRoundedRect(r, 5, 5)
        if bat:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(NHAN))
            p.drawEllipse(QPointF(10, 10), 5, 5)
    p.end()
    pm.save(str(path))
    return path.as_posix()


class _ChinhCombo(QObject):
    """Áp cho mọi QComboBox: bộ vẽ mặc định của popup bỏ qua QSS ::item nên thay bằng QStyledItemDelegate;
    popup rộng ít nhất bằng ô và nở theo chữ dài nhất thay vì cắt chữ."""

    def __init__(self, app: QApplication):
        super().__init__(app)
        self._cua: dict[int, QComboBox] = {}

    def eventFilter(self, o: QObject, e: QEvent) -> bool:
        if e.type() == QEvent.Type.Polish and isinstance(o, QComboBox) and not o.property("daChinh"):
            o.setProperty("daChinh", True)
            o.setItemDelegate(QStyledItemDelegate(o))
            o.view().setTextElideMode(Qt.TextElideMode.ElideNone)
            self._cua[id(o.view())] = o
            o.view().installEventFilter(self)
            o.destroyed.connect(lambda _=None, k=id(o.view()): self._cua.pop(k, None))
        elif e.type() == QEvent.Type.Show and id(o) in self._cua:
            c, v = self._cua[id(o)], o
            rong = max(c.width(), v.sizeHintForColumn(0) + 24 + 8 + v.verticalScrollBar().sizeHint().width())
            if v.window().width() < rong:
                v.window().resize(rong, v.window().height())
        return False


def nap_font() -> list[str]:
    """Nạp font trong assets/fonts; trả về tên các họ font đã nạp."""
    ho: list[str] = []
    for f in sorted((assets_dir() / "fonts").glob("*.ttf")):
        ho += QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(str(f.resolve())))
    return sorted(set(ho))


CO_ICON = (16, 24, 32, 48, 64, 128, 256)


def ve_logo(co: int, ti_le: int = 2) -> QPixmap:
    """Logo của phần mềm: ô vuông bo góc màu nút chính, ba dòng phiếu và một chấm. Vẽ trên lưới 34 rồi co giãn."""
    pm = QPixmap(co * ti_le, co * ti_le)
    pm.setDevicePixelRatio(ti_le)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    k = co / 34
    p.scale(k, k)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(NUT_CHINH))
    p.drawRoundedRect(QRectF(0, 0, 34, 34), 10, 10)
    p.setPen(QPen(QColor(TRANG), max(2.4, 1.6 / k), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))  # cỡ nhỏ: nét không dưới 1,6 px
    for y, dai in ((11, 15), (17, 15), (23, 9)):
        p.drawLine(QPointF(9, y), QPointF(9 + dai, y))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(TRANG))
    p.drawEllipse(QPointF(24, 23), 3, 3)
    p.end()
    return pm


def bieu_tuong_app() -> QIcon:
    ic = QIcon()
    for co in CO_ICON:
        ic.addPixmap(ve_logo(co, ti_le=1))
    return ic


def luu_ico(duong_dan: Path) -> None:
    """Ghi file .ico nhiều cỡ (mỗi cỡ là một ảnh PNG, Windows Vista trở lên đọc được) cho exe và bộ cài."""
    anh = []
    for co in CO_ICON:
        mang = QByteArray()
        buf = QBuffer(mang)
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        ve_logo(co, ti_le=1).save(buf, "PNG")
        anh.append((co, bytes(mang)))
    dau = struct.pack("<HHH", 0, 1, len(anh))
    vi_tri = 6 + 16 * len(anh)
    muc = b""
    for co, b in anh:
        muc += struct.pack("<BBBBHHII", co % 256, co % 256, 0, 0, 1, 32, len(b), vi_tri)
        vi_tri += len(b)
    duong_dan.write_bytes(dau + muc + b"".join(b for _, b in anh))


def ap_giao_dien(app: QApplication) -> None:
    nap_font()
    app.setStyle("Fusion")
    app.setFont(_font(CO_CHU))
    pal = QPalette()
    for vai, mau in ((QPalette.ColorRole.Window, NEN_APP), (QPalette.ColorRole.Base, NEN_THE), (QPalette.ColorRole.Button, NEN_THE),
                     (QPalette.ColorRole.AlternateBase, NEN_THE), (QPalette.ColorRole.Text, CHU), (QPalette.ColorRole.WindowText, CHU),
                     (QPalette.ColorRole.ButtonText, CHU), (QPalette.ColorRole.Highlight, NHAN),
                     (QPalette.ColorRole.HighlightedText, "#FFFFFF"), (QPalette.ColorRole.PlaceholderText, CHU_NHAN),
                     (QPalette.ColorRole.ToolTipBase, CHU), (QPalette.ColorRole.ToolTipText, "#FFFFFF")):
        pal.setColor(vai, QColor(mau))
    app.setPalette(pal)
    qss = QSS.replace("MUI_TEN", _mui_ten())
    for ten, tron, bat in (("O_TICH_TAT", False, False), ("O_TICH_BAT", False, True), ("O_TRON_TAT", True, False), ("O_TRON_BAT", True, True),
                           ("O_TICH_MOT_PHAN", False, None)):
        qss = qss.replace(ten, _o_chon(tron, bat))
    app.setStyleSheet(qss)
    app.setWindowIcon(bieu_tuong_app())
    app.chinh_combo = _ChinhCombo(app)  # giữ tham chiếu để bộ lọc không bị thu hồi
    app.installEventFilter(app.chinh_combo)


# ----- Định dạng dữ liệu -----
_KHOA = re.compile(r"to\s*(\S+?)\|thua\s*(\S+)")
_SO_CCCD = re.compile(r"(?<!\d)\d{12}(?!\d)")
_ANH = re.compile(r"Ảnh:\s*(.+?\.(?:png|jpe?g))(?=\s*(?:·|$))", re.I)
_TRACE = re.compile(r"trace:\s*(.+?\.zip)(?=\s*(?:·|$))", re.I)
_DUONG_DAN = re.compile(r"(?<![\w/\\])(?:[A-Za-z]:[\\/]|/)[^\s·]+")


def ten_ho_so(khoa: str) -> str:
    m = _KHOA.search(khoa)
    return f"Tờ {m[1]}, thửa {m[2]}" if m else khoa


def che_so_giay_to(chu: str) -> str:
    """Nội dung lỗi có thể chứa nguyên số CCCD, nên phải che trước khi hiện ở bảng và tooltip."""
    return che_so_trong_chu(chu)


def rut_gon_ghi_chu(text: str) -> tuple[str, str]:
    """(bản ngắn để hiện trong bảng, bản đầy đủ để làm tooltip)."""
    day = che_so_giay_to(text or "")
    ngan = _TRACE.sub("Có bản ghi thao tác", _ANH.sub("Có ảnh form", day))
    return _DUONG_DAN.sub("", ngan).strip(), day


def tep_trong_ghi_chu(text: str) -> tuple[str | None, str | None]:
    """(đường dẫn ảnh form, đường dẫn trace) trong ghi chú gốc."""
    anh, trace = _ANH.search(text or ""), _TRACE.search(text or "")
    return anh[1] if anh else None, trace[1] if trace else None


def bo_dau(chu: str) -> str:
    bo = "".join(c for c in unicodedata.normalize("NFD", chu) if not unicodedata.combining(c))
    return bo.replace("đ", "d").replace("Đ", "D").casefold()


def khop_tim(tu_khoa: str, *truong: str) -> bool:
    """Gõ "3549", "thua3549" hay "thửa 3549" đều tìm ra."""
    q = re.sub(r"\s+", "", bo_dau(tu_khoa))
    return not q or any(q in re.sub(r"\s+", "", bo_dau(t)) for t in truong if t)


def mau_nhan(chu: str) -> tuple[str, str, str]:
    """Màu (chữ, nền, chấm) cho nội dung ô trạng thái; chữ luôn hiện, màu chỉ để nhìn nhanh."""
    if chu in TRANG_THAI:
        return TRANG_THAI[chu]
    if chu.startswith("Lỗi"):
        return TRANG_THAI["Lỗi"]
    if "cảnh báo" in chu.lower():
        return TRANG_THAI["Cần kiểm tra"]
    if chu == "Tốt":
        return TRANG_THAI["Thành công"]
    return TRANG_THAI["Chờ"]


def dat_thuoc_tinh(w: QWidget, ten: str, gia_tri: object) -> None:
    """Đổi thuộc tính động mà QSS đang chọn theo, rồi cho QSS áp lại."""
    w.setProperty(ten, gia_tri)
    w.style().unpolish(w)
    w.style().polish(w)


# ----- Icon -----
def ve_anh(ten: str, mau: str, co: int = 16) -> QPixmap:
    if ten not in ICON:
        raise ValueError(ten)
    ti_le = 2  # vẽ gấp đôi để không răng cưa trên màn hình độ phân giải cao
    pm = QPixmap(co * ti_le, co * ti_le)
    pm.setDevicePixelRatio(ti_le)
    pm.fill(Qt.GlobalColor.transparent)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{mau}" stroke-width="{1.8 * 24 / co:.3f}" '
           f'stroke-linecap="round" stroke-linejoin="round">{ICON[ten]}</svg>')  # nét 1.8px ở mọi cỡ
    p = QPainter(pm)
    QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(0, 0, co, co))
    p.end()
    return pm


def ve_icon(ten: str, mau: str, co: int = 16) -> QIcon:
    return QIcon(ve_anh(ten, mau, co))


def nhan_icon(ten: str, mau: str, co: int = 16) -> QLabel:
    o = QLabel()
    o.setPixmap(ve_anh(ten, mau, co))
    o.setFixedSize(co, co)
    return o


# ----- Chuyển động -----
def co_hieu_ung() -> bool:
    """Windows: theo thiết lập tắt hiệu ứng của hệ thống. Nền khác Qt luôn báo tắt nên coi như bật."""
    return sys.platform != "win32" or QApplication.isEffectEnabled(Qt.UIEffect.UI_General)


def chuyen_canh(khung: QWidget, anh_cu: QPixmap, ms: int = 180) -> None:
    """Ảnh màn cũ mờ dần phủ trên màn mới. Hiệu ứng nằm trên lớp ảnh nên không ảnh hưởng widget thật của màn."""
    o = QLabel(khung)
    o.setObjectName("chuyenMan")
    o.setPixmap(anh_cu)
    o.setGeometry(khung.rect())
    o.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    mo = QGraphicsOpacityEffect(o)
    o.setGraphicsEffect(mo)
    dong = QPropertyAnimation(mo, b"opacity", o, duration=ms, startValue=1.0, endValue=0.0, easingCurve=QEasingCurve.Type.OutCubic)
    dong.finished.connect(o.deleteLater)
    o.show()
    o.raise_()
    dong.start()


def dat_tien_do(thanh: QProgressBar, gia_tri: int) -> None:
    if not co_hieu_ung():
        thanh.setValue(gia_tri)
        return
    QPropertyAnimation(thanh, b"value", thanh, duration=320, endValue=gia_tri,
                       easingCurve=QEasingCurve.Type.OutCubic).start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)


# ----- Thẻ và nút -----
def _ve_the(p: QPainter, r: QRectF, nen: str, vien: str | None, day: float, dut: bool = False, bo: float = 12) -> None:
    """Thẻ nền phẳng, bo 12px, không bóng; chỉ có viền khi cần (khung kéo thả, đang chọn, focus)."""
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if vien:
        but = QPen(QColor(vien), day)
        if dut:
            but.setStyle(Qt.PenStyle.DashLine)
        p.setPen(but)
    else:
        p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(nen))
    nua = day / 2 if vien else 0
    p.drawRoundedRect(r.adjusted(nua, nua, -nua, -nua), bo, bo)


class The(QFrame):
    """Thẻ nội dung dạng inset. vien=None: không viền; bong giữ để gọi cũ không lỗi, hệ thiết kế không dùng bóng."""

    def __init__(self, *noi_dung: QWidget | QLayout, dem: int = 20, bong: bool = False, nen: str = NEN_THE, vien: str | None = VIEN,
                 day: float = 1, dut: bool = False):
        super().__init__()
        self._kieu = (nen, vien, day, dut)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(BONG + dem, BONG + dem, BONG + dem, BONG + dem)
        lay.setSpacing(10)
        for x in noi_dung:
            lay.addLayout(x) if isinstance(x, QLayout) else lay.addWidget(x)

    def dat(self, nen: str | None = None, vien: str | None = None, day: float | None = None, dut: bool | None = None) -> None:
        n, v, d, du = self._kieu
        self._kieu = (nen or n, vien or v, day or d, du if dut is None else dut)
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        r = QRectF(self.rect()).adjusted(BONG, BONG, -BONG, -BONG)
        _ve_the(p, r, *self._kieu)


class _NutCoIcon(QPushButton):
    def __init__(self, chu: str, icon: QIcon | None = None):
        super().__init__(chu)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if icon is not None:
            self.setIcon(icon)


class NutChinh(_NutCoIcon):
    """Nút hành động chính: nền xanh đậm."""

    def __init__(self, chu: str, icon: QIcon | None = None):
        super().__init__(chu, icon)
        self.setObjectName("chinh")


class NutPhu(_NutCoIcon):
    pass


class NutNguyHiem(_NutCoIcon):
    def __init__(self, chu: str, icon: QIcon | None = None):
        super().__init__(chu, icon)
        self.setObjectName("nguyHiem")


class NutChu(_NutCoIcon):
    """Nút dạng liên kết, cho thao tác phụ."""

    def __init__(self, chu: str, icon: QIcon | None = None):
        super().__init__(chu, icon)
        self.setObjectName("chu")


class NhanRutGon(QLabel):
    """Nhãn một dòng tự cắt bớt ở giữa theo bề rộng còn lại, tooltip là chữ đầy đủ; không đẩy widget bên cạnh."""

    def __init__(self, text: str = ""):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.dat(text)

    def dat(self, text: str) -> None:
        self._day = text
        self.setToolTip(text)
        self._cat()

    def text(self) -> str:
        return self._day  # không phải bản đã cắt đang hiện

    def _cat(self) -> None:
        super().setText(QFontMetrics(self.font()).elidedText(self._day, Qt.TextElideMode.ElideMiddle, max(self.width(), 40)))

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self._cat()

    def minimumSizeHint(self) -> QSize:
        return QSize(40, super().minimumSizeHint().height())


class NhanTrangThai(QLabel):
    """Nhãn trạng thái bo góc; màu theo chữ, chữ luôn hiện."""

    def __init__(self, text: str = ""):
        super().__init__()
        self.setFixedHeight(26)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.dat(text)

    def dat(self, text: str, mau_theo: str | None = None) -> None:
        chu, nen, _ = mau_nhan(mau_theo or text)
        self.setStyleSheet(f"color: {chu}; background: {nen}; border-radius: 6px; padding: 0 10px; font-size: {CO_NHO}px; font-weight: 600;")
        self.setText(text)


_LE_NHAN = 10  # khoảng trống hai bên chữ trong nhãn


def _rong_nhan(chu: str) -> int:
    return QFontMetrics(_font(CO_NHO, QFont.Weight.DemiBold)).horizontalAdvance(chu) + 2 * _LE_NHAN


def _ve_o_nhan(p: QPainter, r: QRect, chu: str, mau_theo: str) -> None:
    c, n, _ = mau_nhan(mau_theo)
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    f = _font(CO_NHO, QFont.Weight.DemiBold)
    p.setFont(f)
    o = QRectF(r.x() + 8, r.center().y() - 12, min(_rong_nhan(chu), r.width() - 10), 26)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(n))
    p.drawRoundedRect(o, 6, 6)
    p.setPen(QColor(c))
    p.drawText(o, Qt.AlignmentFlag.AlignCenter, QFontMetrics(f).elidedText(chu, Qt.TextElideMode.ElideRight, int(o.width()) - 8))
    p.restore()


def _to_nen_dong(p: QPainter, o: QStyleOptionViewItem, i) -> None:
    """QSS ::item làm mất BackgroundRole của ô, nên tô trực tiếp."""
    nen = i.data(Qt.ItemDataRole.BackgroundRole)
    if nen is not None:
        p.fillRect(o.rect, nen)


class DelegateDong(QStyledItemDelegate):
    """Ô chữ thường nhưng giữ được màu nền riêng của dòng."""

    def paint(self, p: QPainter, o: QStyleOptionViewItem, i) -> None:
        _to_nen_dong(p, o, i)
        super().paint(p, o, i)


class _DelegateNen(QStyledItemDelegate):
    """Vẽ nền, viền, dòng chọn theo QSS của bảng; lớp con chỉ vẽ phần chữ."""

    def _nen(self, p: QPainter, o: QStyleOptionViewItem, i) -> None:
        _to_nen_dong(p, o, i)
        opt = QStyleOptionViewItem(o)
        self.initStyleOption(opt, i)
        opt.text = ""
        w = opt.widget
        (w.style() if w else QApplication.style()).drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, p, w)


class DelegateTrangThai(_DelegateNen):
    """Vẽ nhãn màu theo chữ của ô; ô có VAI_MAU thì lấy màu theo trạng thái đó."""

    def paint(self, p: QPainter, o: QStyleOptionViewItem, i) -> None:
        self._nen(p, o, i)
        chu = str(i.data(Qt.ItemDataRole.DisplayRole) or "")
        if chu:
            _ve_o_nhan(p, o.rect, chu, i.data(VAI_MAU) or chu)

    def sizeHint(self, o: QStyleOptionViewItem, i) -> QSize:
        return QSize(_rong_nhan(str(i.data(Qt.ItemDataRole.DisplayRole) or "")) + 18, 46)


class DelegateO(_DelegateNen):
    """Giá trị gốc trong ô nền xám bo 8px, xuống dòng chứ không cắt chữ."""

    def paint(self, p: QPainter, o: QStyleOptionViewItem, i) -> None:
        self._nen(p, o, i)
        chu = str(i.data(Qt.ItemDataRole.DisplayRole) or "")
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        f = _font(14)
        p.setFont(f)
        ve_rong = o.rect.width() - 24
        kho = QFontMetrics(f).boundingRect(QRect(0, 0, ve_rong - 20, 100), Qt.TextFlag.TextWordWrap, chu)
        khung = QRect(o.rect.x() + 10, o.rect.center().y() - kho.height() // 2 - 5, min(kho.width() + 20, ve_rong), kho.height() + 10)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(NEN_APP))
        p.drawRoundedRect(QRectF(khung), 8, 8)
        p.setPen(QColor(CHU))
        p.drawText(khung.adjusted(10, 0, -10, 0), Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap, chu)
        p.restore()


def doan_ket_qua(tom_tat: str) -> list[tuple[int, str]]:
    """"20 Thành công · 2 Cần kiểm tra" -> [(20, "Thành công"), (2, "Cần kiểm tra")]."""
    return [(int(m[1]), m[2].strip()) for m in re.finditer(r"(\d+)\s+([^·]+)", tom_tat or "")]


class ChipLoc(QPushButton):
    """Nút lọc có số đếm."""

    def __init__(self, text: str):
        super().__init__()
        self.ten = text
        self.setObjectName("chip")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dat_so(0)

    def dat_so(self, so: int) -> None:
        self.setText(f"{self.ten} ({so})")


class ThanhBuoc(QWidget):
    """Thanh các bước: bước xong có dấu tích, bước đang làm tô xanh."""
    CAO = 74

    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(self.CAO)
        self.buoc: list[tuple[str, str]] = []
        self.dang = 0

    def dat(self, buoc: list[tuple[str, str]], dang: int) -> None:
        """buoc: (tên, ghi chú); dang: vị trí bước đang làm, bằng số bước khi đã xong hết."""
        self.buoc, self.dang = buoc, dang
        self.setAccessibleName("; ".join(f"Bước {i + 1} {ten}, {'đã xong' if i < dang else 'đang làm' if i == dang else 'chưa làm'}: {phu}"
                                         for i, (ten, phu) in enumerate(buoc)))
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        khung = QRectF(self.rect()).adjusted(BONG + .5, .5, -BONG - .5, -.5)
        _ve_the(p, khung, NEN_THE, VIEN, 1, bo=10)
        if not self.buoc:
            return
        vien = QPainterPath()
        vien.addRoundedRect(khung, 10, 10)
        rong = khung.width() / len(self.buoc)
        dam, nho = _font(CO_CHU, QFont.Weight.DemiBold), _font(CO_NHO)
        for i, (ten, phu) in enumerate(self.buoc):
            o = QRectF(khung.x() + i * rong, khung.y(), rong, khung.height())
            xong, dang = i < self.dang, i == self.dang
            if dang:
                p.save()
                p.setClipPath(vien)
                p.fillRect(o, QColor(NUT_CHINH))
                p.restore()
            tron = QRectF(o.x() + 18, o.center().y() - 16, 32, 32)
            p.setPen(QPen(QColor(TRANG if dang else NUT_CHINH if xong else VIEN_NUT), 2))
            p.setBrush(QColor(TRANG if not xong else TRANG_THAI["Thành công"][1]))
            p.drawEllipse(tron)
            if xong:
                p.drawPixmap(tron.adjusted(7, 7, -7, -7), ve_anh("xong", NUT_CHINH, 18), QRectF(0, 0, 36, 36))
            else:
                p.setFont(_font(CO_CHU, QFont.Weight.Bold))
                p.setPen(QColor(NUT_CHINH if dang else CHU_PHU))
                p.drawText(tron, Qt.AlignmentFlag.AlignCenter, str(i + 1))
            chu = QRectF(tron.right() + 14, o.y(), o.right() - tron.right() - 20, o.height())
            for f, mau, noi_dung, r in ((dam, TRANG if dang else CHU if xong else CHU_PHU, ten, chu.adjusted(0, 14, 0, -chu.height() / 2 + 1)),
                                        (nho, NEN_CHON if dang else CHU_PHU, phu, chu.adjusted(0, chu.height() / 2 + 1, 0, -12))):
                p.setFont(f)
                p.setPen(QColor(mau))
                p.drawText(r, Qt.AlignmentFlag.AlignVCenter, QFontMetrics(f).elidedText(noi_dung, Qt.TextElideMode.ElideRight, int(r.width())))


# hình nét của ba loại hồ sơ, lấy nguyên từ bản thiết kế (khung 68 × 52); "to" là phần tô đặc
HINH_LOAI = {
    "lien_ke": ('<path d="M2 8h64v30H2zM15 8v30M28 8v30M41 8v30M54 8v30M2 46h64"/>', "M28 8h13v30H28z"),
    "chung_cu": ('<path d="M14 2h40v48H14zM14 14h40M14 26h40M14 38h40M27 2v48M41 2v48"/>', "M41 14h13v12H41z"),
    "dat_nong_nghiep": ('<path d="M3 10L30 3l35 8-3 34-30 5L4 42zM30 3l-3 22 5 25M3.5 26L27 25l36.5 4M47 7l-2 20"/>', "M30 3l17 4-2 20-18-2z"),
}


class TheLoai(QPushButton):
    """Thẻ chọn loại hồ sơ: hình nét bên trái, tên bên phải."""

    def __init__(self, ma: str, ten: str):
        super().__init__(ten)
        self.setObjectName("theLoai")
        self.hinh = HINH_LOAI.get(ma, ("", ""))
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("min-height: 84px; max-height: 84px;")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        chon = self.isChecked()
        mau = NHAN_DAM if chon else TRANG_THAI["Chờ"][0]
        vien = VONG_FOCUS if self.hasFocus() else NUT_CHINH if chon or self.underMouse() else VIEN
        _ve_the(p, QRectF(self.rect()), NEN_CHON if chon else NEN_THE, vien, 2, bo=10)
        net, to = self.hinh
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 68 52" fill="none" stroke="{mau}" stroke-width="1.6" '
               f'stroke-linejoin="round">{net}<path d="{to}" fill="{mau}"/></svg>')
        QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(18, self.height() / 2 - 26, 68, 52))
        p.setFont(_font(16, QFont.Weight.DemiBold))
        p.setPen(QColor(mau))
        p.drawText(QRectF(self.rect()).adjusted(102, 0, -10, 0), Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap, self.text())


class O_TimKiem(QLineEdit):
    def __init__(self, goi_y: str = "") -> None:
        super().__init__()
        self.setPlaceholderText(goi_y)
        self.setClearButtonEnabled(True)
        self.addAction(ve_icon("tim", CHU_NHAN), QLineEdit.ActionPosition.LeadingPosition)


# ----- Khung màn hình -----
def khung_man(w: QWidget, tieu_de: str, mo_ta: str) -> QVBoxLayout:
    lay = QVBoxLayout(w)
    lay.setContentsMargins(32 - BONG, 26, 32 - BONG, 32 - BONG)  # lề trang của bản thiết kế
    lay.setSpacing(0)
    tren = QHBoxLayout()
    tren.setContentsMargins(BONG, 0, BONG, 10)
    t = QLabel(tieu_de)
    t.setFont(_font_tieu_de(CO_TIEU_DE_MAN))
    m = QLabel(mo_ta)
    m.setObjectName("moTa")
    m.setWordWrap(True)
    m.setVisible(bool(mo_ta))
    w.dong_mo_ta, w.hang_mo_ta, w.o_goc = m, QHBoxLayout(), QHBoxLayout()  # màn hình gắn thêm nhãn ở đây
    w.hang_mo_ta.setSpacing(8)
    w.hang_mo_ta.addWidget(m, 1)
    cot = QVBoxLayout()
    cot.setSpacing(2)
    t.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    cot.addWidget(t)
    cot.addLayout(w.hang_mo_ta)
    tren.addLayout(cot, 1)
    tren.addLayout(w.o_goc)
    w.o_goc.setAlignment(Qt.AlignmentFlag.AlignTop)
    lay.addLayout(tren)
    return lay


def hang_nut(lay: QVBoxLayout, *nut: QWidget, trai: Sequence[QWidget] = ()) -> None:
    """Hàng nút cuối màn hình: thao tác phụ bên trái, nút chính đứng cuối bên phải."""
    h = QHBoxLayout()
    h.setContentsMargins(BONG, 8, BONG, 0)
    h.setSpacing(12)
    for b in trai:
        h.addWidget(b)
    h.addStretch(1)
    for b in nut:
        h.addWidget(b)
    lay.addLayout(h)


# ----- Hộp thoại -----
_MAU_TIEU_DE = {"loi": CHU_LOI, "nguy_hiem": CHU_LOI}  # kiểu hộp khác: tiêu đề màu chữ thường


def _khung_hop(parent: QWidget | None, tieu_de: str, noi_dung: str, kieu: str, than: QLayout | None = None,
               mo_dan: bool = True) -> tuple[QDialog, QHBoxLayout]:
    """Tiêu đề, mô tả; trả về hộp và hàng nút để nơi gọi thêm nút."""
    d = QDialog(parent)
    d.setWindowTitle(tieu_de)
    d.setMinimumWidth(480)
    trong = QVBoxLayout(d)
    trong.setContentsMargins(28, 26, 28, 26)
    trong.setSpacing(16)
    t = QLabel(tieu_de)
    t.setFont(_font_tieu_de(CO_TIEU_DE_HOP))
    t.setStyleSheet(f"color: {_MAU_TIEU_DE.get(kieu, CHU)};")
    t.setWordWrap(True)
    trong.addWidget(t)
    if noi_dung:
        m = QLabel(noi_dung)
        m.setStyleSheet(f"color: {TRANG_THAI['Chờ'][0]};")
        m.setWordWrap(True)
        trong.addWidget(m)
    if than is not None:
        trong.addLayout(than)
    nut = QHBoxLayout()
    nut.setSpacing(10)
    nut.addStretch(1)
    trong.addLayout(nut)
    if mo_dan and co_hieu_ung():
        d.setWindowOpacity(0.0)
        hien = QPropertyAnimation(d, b"windowOpacity", d, duration=140, startValue=0.0, endValue=1.0, easingCurve=QEasingCurve.Type.OutCubic)
        QTimer.singleShot(0, d, hien.start)
    return d, nut


def hop_xac_nhan(parent: QWidget | None, tieu_de: str, noi_dung: str, chi_tiet: list[tuple[str, str]], nut_dong_y: str,
                 kieu: str = "thuong", nut_huy: str = "Quay lại") -> bool:
    """Nút mặc định và Esc đều là Quay lại: bấm Enter theo thói quen không làm gì nguy hiểm."""
    than = None
    if chi_tiet:
        than = QVBoxLayout()
        khoi = QFrame()
        khoi.setStyleSheet(f"QFrame {{ background: {NEN_APP}; border-radius: 10px; }}")
        luoi = QGridLayout(khoi)
        luoi.setContentsMargins(14, 12, 14, 12)
        luoi.setHorizontalSpacing(16)
        luoi.setVerticalSpacing(6)
        for r, (a, b) in enumerate(chi_tiet):
            nhan = QLabel(a)
            nhan.setObjectName("phu")
            gia_tri = QLabel(b)
            gia_tri.setWordWrap(True)
            luoi.addWidget(nhan, r, 0, Qt.AlignmentFlag.AlignTop)
            luoi.addWidget(gia_tri, r, 1)
        luoi.setColumnStretch(1, 1)
        than.addWidget(khoi)
    d, nut = _khung_hop(parent, tieu_de, noi_dung, kieu, than)
    quay = NutPhu(nut_huy)
    dong_y = NutChinh(nut_dong_y)
    dong_y.setAutoDefault(False)
    quay.setDefault(True)
    quay.clicked.connect(d.reject)
    dong_y.clicked.connect(d.accept)
    nut.addWidget(quay)
    nut.addWidget(dong_y)
    quay.setFocus()
    return d.exec() == QDialog.DialogCode.Accepted


def hop_thong_bao(parent: QWidget | None, tieu_de: str, noi_dung: str, kieu: str = "thuong") -> None:
    d, nut = _khung_hop(parent, tieu_de, noi_dung, kieu)
    ok = NutChinh("Đã hiểu")
    ok.setDefault(True)
    ok.clicked.connect(d.accept)
    nut.addWidget(ok)
    ok.setFocus()
    d.exec()


def hop_nhap(parent: QWidget | None, tieu_de: str, mo_ta: str, nhan_o: str, goi_y: str = "", nut_dong_y: str = "Đồng ý",
             nut_bo_qua: str = "Bỏ qua", hop_le: Callable[[str], bool] | None = None, bao_sai: str = "") -> str | None:
    """Hộp hỏi khi tool đang chờ người dùng; luôn nổi trên cửa sổ Chromium."""
    than = QVBoxLayout()
    than.setSpacing(6)
    cho = QLabel()
    mau_cho, nen_cho, _ = TRANG_THAI["Cần kiểm tra"]
    cho.setFixedHeight(26)
    cho.setStyleSheet(f"color: {mau_cho}; background: {nen_cho}; border-radius: 6px; padding: 0 10px; font-size: 13px; font-weight: 600;")
    than.addWidget(cho, 0, Qt.AlignmentFlag.AlignLeft)
    nhan = QLabel(nhan_o)
    nhan.setObjectName("nhanO")
    o = QLineEdit()
    o.setFont(font_so(CO_CHU))
    than.addWidget(nhan)
    than.addWidget(o)
    sai = QLabel(bao_sai)
    sai.setStyleSheet(f"color: {CHU_LOI}; font-size: 13px;")
    sai.hide()
    than.addWidget(sai)
    if goi_y:
        g = QLabel(goi_y)
        g.setObjectName("phu")
        g.setWordWrap(True)
        than.addWidget(g)
    d, nut = _khung_hop(parent, tieu_de, mo_ta, "canh_bao", than, mo_dan=False)  # hộp đang chờ người dùng phải thấy ngay
    d.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
    bo_qua, dong_y = NutPhu(nut_bo_qua), NutChinh(nut_dong_y)
    bo_qua.setAutoDefault(False)
    dong_y.setDefault(True)
    dong_y.setEnabled(False)
    def kiem(t: str) -> None:
        co = bool(t.strip())
        dung = co and (hop_le is None or hop_le(t))
        dong_y.setEnabled(dung)
        sai.setVisible(co and not dung and bool(bao_sai))

    o.textChanged.connect(kiem)
    bo_qua.clicked.connect(d.reject)
    dong_y.clicked.connect(d.accept)
    nut.addWidget(bo_qua)
    nut.addWidget(dong_y)
    dem = QElapsedTimer()
    dem.start()

    def cap_nhat() -> None:
        s = dem.elapsed() // 1000
        cho.setText(f"Tool đang chờ bạn · {s // 60:02d}:{s % 60:02d}")

    cap_nhat()
    gio = QTimer(d, interval=1000)
    gio.timeout.connect(cap_nhat)
    gio.start()
    o.setFocus()
    QTimer.singleShot(0, d, lambda: (d.raise_(), d.activateWindow()))  # gọi show() trước exec() sẽ làm hộp mất tính modal
    return o.text().strip() if d.exec() == QDialog.DialogCode.Accepted else None
