"""Phần dùng chung của các màn, màn Lịch sử và Cài đặt, hộp Ánh xạ danh mục. Màn Tiếp nhận hồ sơ (3 tab) ở man_luong.py."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import ContextManager

from loguru import logger
from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont, QIntValidator, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QCompleter, QDialog, QFrame,
                               QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu, QProgressBar, QProgressDialog, QPushButton, QScrollArea, QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget)

from .. import __version__
from ..core.batch import Lo, nap_lo
from ..core.state import StateStore, TrangThai
from ..domain.danh_muc import DanhMuc
from ..domain.gom_ho_so import CheDoGom
from ..domain.models import HoSo
from ..infra.cap_nhat import tai_ve, tra_ban_moi
from ..domain.luong import THU_TU
from ..infra.config import LOG_DIR, STATE_DB, Settings, app_dir, config_file, doc_luong, resource_dir
from ..mplis.locators import Locators
from ..mplis.port import MplisPort
from ..mplis.trinh_duyet import TrinhDuyet, tren_luong_trinh_duyet
from ..mplis.ui_adapter import PlaywrightMplis
from .giao_dien import (CHU_LOI, CHU_MO, CHU_PHU, CO_NHAN, TRANG_THAI, VAI_MAU, DelegateO, DelegateTrangThai, NutChinh,
                        NutNguyHiem, NutPhu, O_TimKiem, The, _font, dat_thuoc_tinh, doan_ket_qua, hang_nut, hop_thong_bao,
                        hop_xac_nhan, khop_tim, khung_man, nhan_icon, ten_ho_so, ve_icon)
from .worker import CAN_DANG_NHAP

LUONG, LICH_SU, CAI_DAT = range(3)
TACH_TEN = " — "  # ô Người xử lý hiện "tài khoản — họ tên"

KHOA = Qt.ItemDataRole.UserRole
VAI_CHI_SO = Qt.ItemDataRole.UserRole + 2
TRANG_THAI_THEO_ENUM = {TrangThai.THANH_CONG: "Thành công", TrangThai.DA_CO_SAN: "Đã có sẵn", TrangThai.CAN_KIEM_TRA: "Cần kiểm tra",
                        TrangThai.LOI: "Lỗi", TrangThai.DA_CHUYEN_NGUOI_KHAC: "Đã chuyển",
                        # dừng giữa chừng sau khi bấm Lưu: cần người xử lý tay, ghi chú trong store giữ lý do
                        **dict.fromkeys((TrangThai.DANG_TAO, TrangThai.DA_LUU, TrangThai.DA_CHON_GCN, TrangThai.DA_CHUYEN_XU_LY,
                                         TrangThai.DANG_HOAN_TAT), "Cần kiểm tra")}
TEN_BANG = {"loai_nha": "Loại nhà", "cap_nha": "Cấp nhà", "ket_cau": "Kết cấu", "thoi_han": "Thời hạn", "xa": "Xã"}
CAN_XU_LY = ("Lỗi", "Cần kiểm tra")


def ten_loai(ma: str) -> str:
    try:
        return doc_luong(ma)["ten"]
    except Exception:  # noqa: BLE001 — cấu hình người dùng sửa hỏng: màn loại đó báo lỗi, ở đây chỉ cần có tên
        return ma


@dataclass
class Phien:
    """Dữ liệu dùng chung giữa các màn hình trong một lần mở ứng dụng."""
    settings: Settings
    store: StateStore
    dm: DanhMuc
    tao_port: Callable[[], ContextManager[MplisPort]]
    dm_path: Path = field(default_factory=lambda: app_dir() / "danh_muc.toml")
    file: Path | None = None
    sheet: str | None = None
    che_do: CheDoGom = CheDoGom.MOI_DONG
    can_bo: str = ""
    lo: Lo | None = None
    ket_qua: dict[str, tuple[str, str, str]] = field(default_factory=dict)  # key -> (trạng thái, ghi chú, mã)
    can_chay: list[HoSo] | None = None  # None = cả lô
    da_reset: bool = False
    tao_moi_da_tra: set[str] = field(default_factory=set)  # hồ sơ người dùng chọn tạo mới dù MPLIS có hồ sơ cũ đã trả
    dang_chay: bool = False
    che_do_chay: str | None = None      # "thu" | "that" | "thue" trong lúc đang chạy
    tien_do: tuple[int, int] | None = None  # (hồ sơ đang làm, tổng) trong lúc đang chạy
    trinh_duyet: TrinhDuyet | None = None   # None khi chạy test với MPLIS giả
    dang_nhap: str = ""                     # trạng thái của DangNhapWorker; "" = chưa kiểm tra
    cho_dang_nhap: bool = False             # đang mở cửa sổ cho người dùng đăng nhập

    def nap(self) -> None:
        mac_dinh = {"can_bo": self.can_bo, "thoi_han": self.settings.thoi_han_mac_dinh}
        self.lo = nap_lo(self.file, self.dm, self.che_do, mac_dinh, sheet=self.sheet)


def phien_mac_dinh() -> Phien:
    s = Settings.load()
    L = Locators.doc(resource_dir() / "locators.toml", config_file("locators.toml"))
    dm = DanhMuc.doc(config_file("danh_muc.toml"), resource_dir() / "danh_muc.toml")
    td = TrinhDuyet(s)
    return Phien(settings=s, store=StateStore(STATE_DB), dm=dm, tao_port=lambda: PlaywrightMplis(s, L, dm, td), trinh_duyet=td)


# ----- Bảng và ô dùng chung -----
def _bang(*cot: str, rong: int | None = None) -> QTableWidget:
    t = QTableWidget(0, len(cot))
    t.setHorizontalHeaderLabels(cot)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(44)
    t.setShowGrid(False)
    tieu_de = t.horizontalHeader()
    tieu_de.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    tieu_de.setHighlightSections(False)
    tieu_de.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    tieu_de.setSectionResizeMode(len(cot) - 1 if rong is None else rong, QHeaderView.ResizeMode.Stretch)
    return t


def _mo(p: str | Path) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))


def _o_nhan(nhan: str, w: QWidget, phu: QWidget | str = "") -> QVBoxLayout:
    """Ô nhập có nhãn nằm trên."""
    lay = QVBoxLayout()
    lay.setSpacing(6)
    t = QLabel(nhan)
    t.setObjectName("nhanO")
    lay.addWidget(t)
    lay.addWidget(w)
    if phu:
        if isinstance(phu, str):
            phu = _chu_phu(phu, xuong_dong=True)
        lay.addSpacing(4)  # ghi chú cách ô ít nhất 8px, không chui dưới ô
        lay.addWidget(phu)
    return lay


def _chu_phu(chu: str = "", xuong_dong: bool = False) -> QLabel:
    o = QLabel(chu)
    o.setObjectName("phu")
    o.setWordWrap(xuong_dong)
    return o


def _tieu_de_the(chu: str) -> QLabel:
    o = QLabel(chu)
    o.setObjectName("tieuDeThe")
    return o


def _ghi_chu_the(ten_icon: str, chu: str) -> The:
    """Hộp ghi chú nền xám, không bóng."""
    hang = QHBoxLayout()
    hang.setSpacing(10)
    hang.addWidget(nhan_icon(ten_icon, CHU_PHU), 0, Qt.AlignmentFlag.AlignTop)
    o = _chu_phu(chu, xuong_dong=True)
    hang.addWidget(o, 1)
    return The(hang, dem=16)


def _nhom_phan(*ten: str) -> tuple[QFrame, list[QPushButton]]:
    """Nhóm nút phân đoạn; nút đang chọn nền trắng."""
    khung = QFrame()
    khung.setObjectName("nhomPhan")
    lay = QHBoxLayout(khung)
    lay.setContentsMargins(3, 3, 3, 3)
    lay.setSpacing(2)
    nhom = QButtonGroup(khung)
    nut = []
    for t in ten:
        b = QPushButton(t)
        b.setObjectName("phan")
        b.setCheckable(True)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        nhom.addButton(b)
        lay.addWidget(b)
        nut.append(b)
    nut[0].setChecked(True)
    return khung, nut


def _trang_thai_trong(ten_icon: str, chu: str, *nut: QWidget) -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lay.setSpacing(12)
    icon = nhan_icon(ten_icon, CHU_MO, 40)
    lay.addWidget(icon, 0, Qt.AlignmentFlag.AlignHCenter)
    w.chu = _chu_phu(chu)
    w.chu.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lay.addWidget(w.chu)
    for b in nut:
        lay.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
    return w


DANG_CHAY_KHONG_XOA = "Đang chạy, chờ chạy xong rồi mới xoá được lịch sử."


def _nut_xoa(bam: Callable[[], None], khoa: bool) -> QToolButton:
    b = QToolButton()
    b.setObjectName("tep")
    b.setIcon(ve_icon("xoa", CHU_PHU, 16))
    b.setFixedSize(30, 30)
    b.setAccessibleName("Xoá khỏi lịch sử")
    b.setToolTip(DANG_CHAY_KHONG_XOA if khoa else "Xoá khỏi lịch sử")
    b.setEnabled(not khoa)
    b.clicked.connect(bam)
    return b


def _xoa_lich_su(man: "ManHinh", ds: list[dict], tat_ca: bool = False) -> bool:
    """Xoá bản ghi lịch sử sau khi người dùng xác nhận. Không đụng MPLIS, file Excel hay trạng thái hồ sơ."""
    p = man.p
    if p.dang_chay or not ds:
        return False
    ten = f"{len(ds)} lượt" if tat_ca else Path(ds[0]["file"]).name
    if not hop_xac_nhan(man, "Bạn có đồng ý xoá toàn bộ lịch sử?" if tat_ca else "Bạn có đồng ý xoá lượt chạy này?", "", [],
                        "Xoá", kieu="nguy_hiem", nut_huy="Huỷ"):
        return False
    if tat_ca:
        p.store.xoa_het_lo()
    else:
        for x in ds:
            p.store.xoa_lo(x["id"])
    logger.info(f"Xoá lịch sử: {ten} ({len(ds)} lần chạy)")
    man.doi.emit()
    return True


class ManHinh(QWidget):
    TIEU_DE, MO_TA = "", ""
    doi = Signal()  # dữ liệu đổi: cửa sổ chính vẽ lại thanh điều hướng

    def __init__(self, p: Phien, di_toi: Callable[[int], None]):
        super().__init__()
        self.p, self.di_toi = p, di_toi
        self.goc = khung_man(self, self.TIEU_DE, self.MO_TA)

    def phim(self, phim: str, ham: Callable[[], None], cho: QWidget | None = None) -> None:
        """Phím tắt chỉ có tác dụng khi màn này đang hiện."""
        s = QShortcut(QKeySequence(phim), cho or self)
        if cho:
            s.setContext(Qt.ShortcutContext.WidgetShortcut)
        s.activated.connect(ham)

    def hien(self) -> None: ...


class HopAnhXa(QDialog):
    """Gán giá trị MPLIS cho chữ Excel chưa có trong danh mục; lưu vào danh_muc.toml và nạp lại lô. Hết thiếu thì tự đóng."""

    def __init__(self, p: Phien, parent: QWidget | None = None):
        super().__init__(parent)
        self.p = p
        self.setWindowTitle("Ánh xạ danh mục")
        self.resize(900, 560)
        self.nhan = QLabel()
        self.nhan.setObjectName("tieuDeThe")
        self.so_cho = _chu_phu()
        self.tien_do = QProgressBar()
        self.tien_do.setObjectName("manh")
        dau = QHBoxLayout()
        dau.setSpacing(12)
        dau.addWidget(self.nhan)
        dau.addWidget(self.so_cho, 1)
        self.bang = _bang("Trường", "Chữ trong Excel", "Số hồ sơ", "Giá trị trên MPLIS")
        self.bang.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.bang.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for c, rong in ((0, 180), (1, 200), (2, 90)):
            self.bang.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeMode.Fixed)
            self.bang.setColumnWidth(c, rong)
        self.bang.verticalHeader().setDefaultSectionSize(56)
        self.bang.setItemDelegateForColumn(1, DelegateO(self.bang))
        self.goi_y = _chu_phu()
        dong = NutPhu("Đóng")
        dong.clicked.connect(self.reject)
        self.nut_luu = NutChinh("Lưu")
        self.nut_luu.clicked.connect(self.luu)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 20, 20, 16)
        lay.setSpacing(12)
        lay.addWidget(_chu_phu("Chọn giá trị trên MPLIS tương ứng với chữ trong Excel. Lựa chọn được lưu và dùng lại cho các file sau.",
                               xuong_dong=True))
        lay.addLayout(dau)
        lay.addWidget(self.tien_do)
        lay.addWidget(self.bang, 1)
        hang_nut(lay, self.goi_y, dong, self.nut_luu)
        QShortcut(QKeySequence("Ctrl+S"), self, self.luu)
        self._dung()

    def _dung(self) -> None:
        thieu = self.p.dm.chua_anh_xa(self.p.lo.ho_so) if self.p.lo else {}
        self.dong, self.dong_excel = list(thieu), thieu
        self.bang.setRowCount(len(self.dong))
        for r, (b, gv) in enumerate(self.dong):
            ten = QTableWidgetItem(TEN_BANG.get(b, b))
            f = ten.font()
            f.setBold(True)
            ten.setFont(f)
            self.bang.setItem(r, 0, ten)
            self.bang.setItem(r, 1, QTableWidgetItem(gv))
            so = QTableWidgetItem(str(len(thieu[(b, gv)])))
            so.setToolTip("; ".join(dict.fromkeys(f"Tờ {hs.dau.thua.so_to}, thửa {hs.dau.thua.so_thua}" for hs in self.p.lo.ho_so
                                                  if set(hs.excel_rows) & set(thieu[(b, gv)]))))
            self.bang.setItem(r, 2, so)
            self.bang.setCellWidget(r, 3, self._combo(self.p.dm.bang(b)))
        self._cap_nhat_dem()

    def _combo(self, ds: list[str]) -> QComboBox:
        o = QComboBox()
        o.setEditable(True)
        o.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        o.addItems(ds)
        o.setCurrentIndex(-1)  # không để mục đầu tiên trông như đã chọn
        o.lineEdit().setPlaceholderText("Gõ để tìm trong danh mục MPLIS…")
        goi_y = QCompleter(ds, o)
        goi_y.setFilterMode(Qt.MatchFlag.MatchContains)
        goi_y.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        o.setCompleter(goi_y)
        o.currentTextChanged.connect(lambda _t: self._cap_nhat_dem())
        return o

    def _da_chon(self, r: int) -> bool:
        return bool(self.bang.cellWidget(r, 3).currentText().strip())

    def _cap_nhat_dem(self) -> None:
        n = len(self.dong)
        x = sum(self._da_chon(r) for r in range(n))
        ho_so = len({d for r in range(n) if not self._da_chon(r) for d in self.dong_excel[self.dong[r]]})
        self.nhan.setText(f"Đã ánh xạ {x} / {n} giá trị")
        self.so_cho.setText(f"{ho_so} hồ sơ đang chờ")
        self.tien_do.setRange(0, max(n, 1))
        self.tien_do.setValue(x)
        self.goi_y.setText(f"Chọn đủ {n} giá trị để chạy được mọi hồ sơ" if x < n else "")

    def luu(self) -> None:
        if self.p.dang_chay:
            return
        them = [(b, gv, self.bang.cellWidget(r, 3).currentText().strip()) for r, (b, gv) in enumerate(self.dong)]
        them = [x for x in them if x[2] and x[2] != "TODO"]
        if not them:
            return
        for x in them:
            self.p.dm.them(*x)
        self.p.dm.luu(self.p.dm_path)
        self.p.nap()
        self._dung()
        if not self.dong:
            self.accept()


class _OSapXep(QTableWidgetItem):
    """Sắp theo giá trị gốc thay vì chữ đang hiện."""

    def __lt__(self, khac: QTableWidgetItem) -> bool:
        return self.data(KHOA) < khac.data(KHOA)


def _ket_qua_lo(x: dict) -> tuple[str, str]:
    """(chữ trên nhãn, trạng thái để lấy màu): "12/12 xong", "18/20, lỗi 2", "9/9 đạt"."""
    dem = {ten: n for n, ten in doan_ket_qua(x["tom_tat"])}
    thu = x["che_do"] == "Chạy thử"
    xong = dem.get("Chạy thử", 0) if thu else dem.get("Thành công", 0) + dem.get("Đã chuyển", 0)
    loi = sum(dem.get(t, 0) for t in CAN_XU_LY)
    if loi:
        return f"{xong}/{x['so_ho_so']}, lỗi {loi}", "Lỗi"
    return f"{xong}/{x['so_ho_so']} {'đạt' if thu else 'xong'}", "Thành công" if xong == x["so_ho_so"] and not thu else "Chờ"


class ManLichSu(ManHinh):
    """Các lượt đã chạy; tìm theo tên file hoặc tờ/thửa. Mở lại = nạp file vào đúng loại hồ sơ, kèm trạng thái đã lưu."""
    TIEU_DE = "Lịch sử"
    mo_lo = Signal(object)  # dict lượt chạy từ StateStore.ds_lo(), hoặc None = về màn Tiếp nhận hồ sơ

    def __init__(self, p: Phien, di_toi: Callable[[int], None]):
        super().__init__(p, di_toi)
        self.ds: list[dict] = []
        self.ten_loai = {ma: ten_loai(ma) for ma in THU_TU}
        self.tim = O_TimKiem("Tìm theo tên file hoặc tờ/thửa, ví dụ: thửa 3938")
        self.tim.textChanged.connect(lambda _: self.hien())
        self.loc_buoc = ("Tất cả", "Chạy thử", "Chạy thật", "Chuyển thuế")
        khung, self.nut_loc = _nhom_phan(*self.loc_buoc)
        for b in self.nut_loc:
            b.clicked.connect(lambda _c=False: self.hien())
        cong_cu = QHBoxLayout()
        cong_cu.setContentsMargins(10, 10, 10, 4)
        cong_cu.setSpacing(12)
        cong_cu.addWidget(self.tim, 1)
        cong_cu.addWidget(khung)
        self.bang = _bang("Thời gian", "File Excel", "Loại hồ sơ", "Đã đến bước", "Kết quả", "Người xử lý", "", rong=1)
        self.bang.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.Fixed)
        self.bang.setColumnWidth(6, 56)
        self.bang.setItemDelegateForColumn(4, DelegateTrangThai(self.bang))
        self.bang.verticalHeader().setDefaultSectionSize(54)
        self.bang.itemSelectionChanged.connect(self._cap_nhat_nut)
        self.bang.itemActivated.connect(lambda _o: self.mo())
        self.bang.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.bang.customContextMenuRequested.connect(self._menu)
        moi = NutChinh("Tiếp nhận hồ sơ")
        moi.clicked.connect(lambda: self.mo_lo.emit(None))
        xoa = NutPhu("Xóa tìm kiếm")
        xoa.clicked.connect(self.tim.clear)
        self.rong = _trang_thai_trong("dong_ho", "Chưa chạy file nào.", moi, xoa)
        self.nut_moi, self.nut_xoa = moi, xoa
        self.nut_xoa_het = NutNguyHiem("Xoá toàn bộ lịch sử", ve_icon("xoa", CHU_PHU))
        self.nut_xoa_het.clicked.connect(self.xoa_het)
        self.nut_mo = NutChinh("Mở lại file")
        self.nut_mo.setToolTip("Nạp lại file kèm trạng thái các hồ sơ đã chạy")
        self.nut_mo.clicked.connect(lambda: self.mo())
        lay = self.goc
        lay.addLayout(cong_cu)
        the = The(self.bang, self.rong, dem=1)
        lay.addWidget(the, 1)
        hang_nut(lay, self.nut_mo, trai=(self.nut_xoa_het, _chu_phu("Bấm đúp một dòng để mở lại file")))
        self.phim("Ctrl+F", self.tim.setFocus)
        self.phim("Esc", self.tim.clear, self.tim)

    def hien(self) -> None:
        q = self.tim.text().strip()
        buoc = next(t for t, b in zip(self.loc_buoc, self.nut_loc) if b.isChecked())
        self.ds = [x for x in self.p.store.ds_lo() if buoc in ("Tất cả", x["che_do"])
                   and khop_tim(q, Path(x["file"]).name, *x["keys"], *map(ten_ho_so, x["keys"]))]
        t = self.bang
        t.setSortingEnabled(False)
        t.setRowCount(len(self.ds))
        nam = datetime.now().year
        for r, x in enumerate(self.ds):
            tg = datetime.fromisoformat(x["thoi_gian"])
            o = _OSapXep(f"{tg:%d/%m, %H:%M}" if tg.year == nam else f"{tg:%d/%m/%Y, %H:%M}")
            o.setData(KHOA, x["thoi_gian"])
            o.setData(VAI_CHI_SO, r)
            t.setItem(r, 0, o)
            ten = QTableWidgetItem(Path(x["file"]).name)
            ten.setToolTip(x["file"])
            ten.setFont(_font(CO_NHAN, QFont.Weight.DemiBold))
            t.setItem(r, 1, ten)
            chu, mau = _ket_qua_lo(x)
            kq = QTableWidgetItem(chu)
            kq.setData(VAI_MAU, mau)
            kq.setToolTip(x["tom_tat"])
            for c, o in ((2, QTableWidgetItem(self.ten_loai.get(x["loai"], x["loai"]))), (3, QTableWidgetItem(x["che_do"])), (4, kq),
                         (5, QTableWidgetItem(x["nguoi_xu_ly"] or "—"))):
                t.setItem(r, c, o)
            o_xoa = QWidget()
            hang_xoa = QHBoxLayout(o_xoa)
            hang_xoa.setContentsMargins(4, 0, 12, 0)
            hang_xoa.addWidget(_nut_xoa(lambda _c=False, id_=x["id"]: self._xoa_id(id_), self.p.dang_chay))
            t.setCellWidget(r, 6, o_xoa)
        t.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        t.setSortingEnabled(True)
        co = bool(self.ds)
        t.setVisible(co)
        self.rong.setVisible(not co)
        co_lo = bool(self.p.store.ds_lo())
        self.nut_moi.setVisible(not co_lo)
        self.nut_xoa.setVisible(co_lo and bool(q))
        self.rong.chu.setText(f'Không có file nào khớp với "{q}".' if co_lo and q else "Không có lượt chạy nào ở bước này." if co_lo else "Chưa chạy file nào.")
        self.nut_xoa_het.setEnabled(co_lo and not self.p.dang_chay)
        self.nut_xoa_het.setToolTip(DANG_CHAY_KHONG_XOA if self.p.dang_chay else "")
        self._cap_nhat_nut()

    def _xoa_id(self, id_: int) -> None:
        x = next((r for r in self.ds if r["id"] == id_), None)
        if x and _xoa_lich_su(self, [x]):
            self.hien()

    def xoa_dong(self, r: int) -> None:
        if 0 <= r < self.bang.rowCount():
            self._xoa_id(self.ds[self.bang.item(r, 0).data(VAI_CHI_SO)]["id"])

    def xoa_het(self) -> None:
        if _xoa_lich_su(self, self.p.store.ds_lo(), tat_ca=True):
            self.hien()

    def _dong(self) -> dict | None:
        r = self.bang.currentRow()
        return self.ds[self.bang.item(r, 0).data(VAI_CHI_SO)] if r >= 0 and not self.bang.isRowHidden(r) and self.bang.selectedItems() else None

    def _cap_nhat_nut(self) -> None:
        self.nut_mo.setEnabled(bool(self._dong()) and not self.p.dang_chay)

    def _menu(self, vi_tri) -> None:
        if self.bang.rowAt(vi_tri.y()) < 0:
            return
        self.bang.selectRow(self.bang.rowAt(vi_tri.y()))
        x = self._dong()
        m = QMenu(self)
        m.addAction("Mở lại file", lambda: self.mo()).setEnabled(not self.p.dang_chay)
        m.addAction("Mở file Excel gốc", lambda: _mo(x["file"])).setEnabled(Path(x["file"]).exists())
        m.addAction("Mở thư mục nhật ký", lambda: _mo(LOG_DIR))
        m.addSeparator()
        m.addAction(ve_icon("xoa", CHU_PHU), "Xoá", lambda: self._xoa_id(x["id"])).setEnabled(not self.p.dang_chay)
        m.exec(self.bang.viewport().mapToGlobal(vi_tri))

    def mo(self) -> None:
        x = self._dong()
        if not x or self.p.dang_chay:
            return
        if not Path(x["file"]).exists():
            hop_thong_bao(self, "Không thấy file", x["file"], "canh_bao")
            return
        self.mo_lo.emit(x)


class ManCaiDat(ManHinh):
    """M8: các trường của Settings, tự lưu khi đổi."""
    TIEU_DE, MO_TA = "Cài đặt", "Thay đổi được lưu ngay khi bạn rời khỏi ô."

    def __init__(self, p: Phien, di_toi: Callable[[int], None]):
        super().__init__(p, di_toi)
        s = p.settings
        self.trang_thai_luu = QLabel()
        self.o_goc.addWidget(self.trang_thai_luu)
        self.chu: dict[str, QLineEdit] = {}
        for ten in ("mplis_url", "username", "nguoi_ky", "thoi_han_mac_dinh"):
            o = QLineEdit(getattr(s, ten))
            o.editingFinished.connect(self._luu)
            self.chu[ten] = o
        self.so: dict[str, QLineEdit] = {}
        self.quy_doi: dict[str, QLabel] = {}
        for ten, hi in (("timeout_ms", 600_000), ("slow_mo_ms", 10_000)):
            o = QLineEdit(str(getattr(s, ten)))
            o.setValidator(QIntValidator(0, hi, o))
            o.editingFinished.connect(self._luu)
            o.textChanged.connect(lambda _t, t=ten: self._quy_doi(t))
            self.so[ten] = o
            self.quy_doi[ten] = _chu_phu()
        self.che_do_gom = QComboBox()
        self.che_do_gom.addItem("Mỗi dòng một hồ sơ", CheDoGom.MOI_DONG.value)
        self.che_do_gom.addItem("Gộp các dòng cùng Mã đầu vào", CheDoGom.THEO_MA_DAU_VAO.value)
        self.quy_trinh = QComboBox()
        self.quy_trinh.addItem("Chủ đầu tư nộp nhiều hồ sơ (từ 30 hồ sơ trở lên)", "2")
        self.quy_trinh.addItem("Cấp đơn lẻ (dưới 30 hồ sơ)", "1")
        for o, gt in ((self.che_do_gom, s.che_do_gom), (self.quy_trinh, s.quy_trinh)):
            o.setCurrentIndex(max(o.findData(gt), 0))
            o.currentIndexChanged.connect(lambda _i: self._luu())
        self.tich: dict[str, QCheckBox] = {}
        for ten, nhan in (("cho_chay_khi_canh_bao", "Cho chạy khi còn cảnh báo"), ("tim_trung_truoc", "Tra trùng trước khi tạo"),
                          ("chay_giao_dien", "Chạy hoàn toàn trên giao diện"), ("headless", "Hiện trình duyệt khi chạy")):
            o = QCheckBox(nhan)
            o.setStyleSheet("QCheckBox { font-weight: 600; }")
            o.setChecked(getattr(s, ten) != (ten == "headless"))  # ô "Hiện trình duyệt" ngược nghĩa với headless
            o.toggled.connect(lambda _=False: self._luu())
            self.tich[ten] = o

        self.nguoi: dict[str, QComboBox] = {}
        cot_nguoi = QVBoxLayout()
        cot_nguoi.setSpacing(16)
        cot_nguoi.addWidget(_tieu_de_the("Người xử lý mặc định"))
        for ma in THU_TU:
            o = QComboBox()
            o.setEditable(True)
            o.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            o.addItems([x for x in dict.fromkeys([*s.ds_can_bo, s.username, *s.danh_ba_can_bo]) if x])
            o.setCurrentText(s.nguoi_xu_ly.get(ma, ""))
            o.lineEdit().setPlaceholderText("Theo Tài khoản của tôi")
            o.setAccessibleName(f"Người xử lý mặc định, {ten_loai(ma)}")
            o.textActivated.connect(lambda _t: self._luu())
            o.lineEdit().editingFinished.connect(self._luu)
            self.nguoi[ma] = o
            cot_nguoi.addLayout(_o_nhan(ten_loai(ma), o))
        cot_nguoi.addWidget(_chu_phu("Chung cư và Đất nông nghiệp phải là tài khoản đang đăng nhập thì tool mới làm tiếp được hồ sơ.", xuong_dong=True))
        the_nguoi = The(cot_nguoi)

        mo_url = NutPhu("Mở")
        mo_url.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self.chu["mplis_url"].text().strip())))
        hang_url = QHBoxLayout()
        hang_url.setSpacing(8)
        hang_url.addWidget(self.chu["mplis_url"], 1)
        hang_url.addWidget(mo_url)
        nhan_url = QLabel("Địa chỉ MPLIS")
        nhan_url.setObjectName("nhanO")
        the_ket_noi = The(_tieu_de_the("Kết nối MPLIS"), nhan_url, hang_url,
                          _o_nhan("Tài khoản của tôi", self.chu["username"], "Mật khẩu MPLIS không lưu trong tool; bạn đăng nhập trong cửa sổ trình duyệt."))
        the_mac_dinh = The(_tieu_de_the("Giá trị mặc định của hồ sơ"), _o_nhan("Người ký", self.chu["nguoi_ky"]),
                           _o_nhan("Thời hạn mặc định", self.chu["thoi_han_mac_dinh"]),
                           _o_nhan("Chế độ gộp", self.che_do_gom, "Dùng cho file Nhà ở liền kề mới; file đã chạy giữ chế độ của lần chạy trước."),
                           _o_nhan("Quy trình 1.012787", self.quy_trinh))
        giai_thich = {"cho_chay_khi_canh_bao": "Lỗi chặn vẫn luôn chặn, dù bật hay tắt.", "tim_trung_truoc": "Thửa đã có hồ sơ trên MPLIS sẽ ghi là Đã có sẵn.",
                      "headless": "Tắt: tool chạy ngầm, không thấy form đang điền; hộp hỏi số phát hành vẫn hiện. Không đổi được khi đang chạy.",
                      "chay_giao_dien": "Tắt: tra cứu và quét trước bằng API, nhanh hơn. Bật: không gọi API, bỏ qua bước quét trước. "
                                        "Tạo hồ sơ luôn chạy trên giao diện."}

        def tich_co_mo_ta(ten: str) -> QVBoxLayout:
            lay = QVBoxLayout()
            lay.setSpacing(0)
            lay.addWidget(self.tich[ten])
            phu = _chu_phu(giai_thich[ten], xuong_dong=True)
            phu.setIndent(32)
            lay.addWidget(phu)
            return lay

        the_quy_tac = The(_tieu_de_the("Quy tắc khi chạy"), tich_co_mo_ta("cho_chay_khi_canh_bao"), tich_co_mo_ta("tim_trung_truoc"),
                          tich_co_mo_ta("chay_giao_dien"))
        luoi_so = QHBoxLayout()
        luoi_so.setSpacing(16)
        for ten, nhan in (("timeout_ms", "Thời gian chờ"), ("slow_mo_ms", "Làm chậm")):
            hang = QHBoxLayout()
            hang.setSpacing(6)
            hang.addWidget(self.so[ten], 1)
            hang.addWidget(_chu_phu("ms"))
            cot = QVBoxLayout()
            cot.setSpacing(6)
            t = QLabel(nhan)
            t.setObjectName("nhanO")
            cot.addWidget(t)
            cot.addLayout(hang)
            cot.addWidget(self.quy_doi[ten])
            luoi_so.addLayout(cot, 1)
        the_trinh = The(_tieu_de_the("Trình duyệt và tốc độ"), luoi_so, tich_co_mo_ta("headless"))
        self.nut_xoa = NutNguyHiem("Xóa phiên đăng nhập…")
        self.nut_xoa.clicked.connect(self._xoa_phien)
        tm = NutPhu("Mở thư mục dữ liệu", ve_icon("thu_muc", CHU_PHU))
        tm.clicked.connect(lambda: _mo(app_dir()))
        cot_bt = QVBoxLayout()
        cot_bt.setSpacing(2)
        cot_bt.addWidget(_tieu_de_the("Bảo trì"))
        cot_bt.addWidget(_chu_phu(f"Phiên bản {__version__}"))
        bt = QHBoxLayout()
        bt.setSpacing(12)
        bt.addLayout(cot_bt, 1)
        cn = NutPhu("Kiểm tra bản mới")
        cn.clicked.connect(self._cap_nhat)
        bt.addWidget(cn)
        bt.addWidget(tm)
        bt.addWidget(self.nut_xoa)
        the_bt = The(bt, dem=14, bong=False)
        for the in (the_nguoi, the_ket_noi, the_mac_dinh, the_quy_tac, the_trinh):
            the.layout().addStretch(1)
        luoi = QGridLayout()
        luoi.setContentsMargins(0, 0, 0, 0)
        luoi.setSpacing(0)
        luoi.addWidget(the_nguoi, 0, 0)
        luoi.addWidget(the_trinh, 0, 1)
        luoi.addWidget(the_ket_noi, 1, 0)
        luoi.addWidget(the_mac_dinh, 1, 1, 2, 1)
        luoi.addWidget(the_quy_tac, 2, 0)
        luoi.addWidget(the_bt, 3, 0, 1, 2)
        luoi.setRowStretch(4, 1)
        luoi.setColumnStretch(0, 1)
        luoi.setColumnStretch(1, 1)
        than = QWidget()
        than.setLayout(luoi)
        cuon = QScrollArea()
        cuon.setWidgetResizable(True)
        cuon.setFrameShape(QFrame.Shape.NoFrame)
        cuon.setWidget(than)
        self.goc.addWidget(cuon, 1)
        for ten in self.so:
            self._quy_doi(ten)

    def _quy_doi(self, ten: str) -> None:
        o = self.so[ten]
        if not o.hasAcceptableInput():
            self.quy_doi[ten].setText("")
            return
        ms = int(o.text())
        if ten == "slow_mo_ms" and ms == 0:
            self.quy_doi[ten].setText("0 = không làm chậm")
        else:
            self.quy_doi[ten].setText(f"= {ms / 1000:g} giây")

    def hien(self) -> None:
        self.nut_xoa.setEnabled(not self.p.dang_chay)
        self.nut_xoa.setToolTip("Không xóa được khi đang chạy" if self.p.dang_chay else "")
        self.tich["headless"].setEnabled(not self.p.dang_chay)

    def _luu(self) -> None:
        if self.p.dang_chay:  # Settings đang được lượt chạy dùng chung
            self.trang_thai_luu.setStyleSheet(f"color: {CHU_LOI}; font-weight: 600;")
            self.trang_thai_luu.setText("Chưa lưu: tool đang chạy, chờ xong rồi sửa cài đặt")
            return
        s = self.p.settings
        loi: list[str] = []
        for ten, o in self.chu.items():
            gt = o.text().strip()
            sai = ten == "mplis_url" and not gt.startswith("https://")
            dat_thuoc_tinh(o, "loi", "true" if sai else "false")
            if sai:
                loi.append("Địa chỉ MPLIS phải bắt đầu bằng https://")
            else:
                setattr(s, ten, gt)
        for ten, o in self.so.items():
            dung = o.hasAcceptableInput()
            dat_thuoc_tinh(o, "loi", "false" if dung else "true")
            if dung:
                setattr(s, ten, int(o.text()))
            else:
                loi.append(("Thời gian chờ" if ten == "timeout_ms" else "Làm chậm") + " phải là số")
        for ten, o in self.tich.items():
            setattr(s, ten, o.isChecked() != (ten == "headless"))
        s.nguoi_xu_ly = {ma: t for ma, o in self.nguoi.items() if (t := o.currentText().strip())}
        s.che_do_gom, s.quy_trinh = self.che_do_gom.currentData(), self.quy_trinh.currentData()
        s.save()
        if loi:
            self.trang_thai_luu.setStyleSheet(f"color: {CHU_LOI}; font-weight: 600;")
            self.trang_thai_luu.setText("Chưa lưu: " + "; ".join(loi))
        else:
            self.trang_thai_luu.setStyleSheet(f"color: {TRANG_THAI['Thành công'][0]}; font-weight: 600;")
            self.trang_thai_luu.setText(f"✓ Đã lưu lúc {datetime.now():%H:%M}")

    def _xoa_phien(self) -> None:
        p = self.p
        if p.dang_chay or p.cho_dang_nhap:
            return
        if hop_xac_nhan(self, "Xóa phiên đăng nhập?", "Bạn phải đăng nhập MPLIS lại trước lần chạy sau. Hồ sơ đã chạy và lịch sử không bị ảnh hưởng.", [],
                        "Xóa phiên", kieu="nguy_hiem"):
            if p.trinh_duyet:
                tren_luong_trinh_duyet(p.trinh_duyet.xoa_phien)
            shutil.rmtree(app_dir() / "chromium-profile", ignore_errors=True)  # phiên của bản 0.6.7 trở về trước
            p.dang_nhap = CAN_DANG_NHAP
            self.doi.emit()

    def _cap_nhat(self) -> None:
        """Tải bộ cài bản mới nhất trên GitHub rồi cài đè (Inno Setup chạy im lặng, cài xong tự mở lại phần mềm)."""
        if self.p.dang_chay:
            hop_thong_bao(self, "Đang chạy", "Chờ chạy xong rồi mới cập nhật.", "canh_bao")
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            moi = tra_ban_moi(__version__)
        except Exception as e:  # noqa: BLE001 — mất mạng, GitHub chặn: chỉ báo, không ảnh hưởng gì
            logger.warning(f"Kiểm tra bản mới: {type(e).__name__}: {str(e)[:150]}")
            hop_thong_bao(self, "Không kiểm tra được bản mới", "Không kết nối được GitHub. Kiểm tra mạng rồi thử lại.", "loi")
            return
        finally:
            QApplication.restoreOverrideCursor()
        if not moi:
            hop_thong_bao(self, "Đang dùng bản mới nhất", f"Phiên bản {__version__} là bản mới nhất.")
            return
        so, url, co = moi
        if not hop_xac_nhan(self, f"Cập nhật lên bản {so}?", f"Tải bộ cài (khoảng {co >> 20} MB) rồi cài đè. Phần mềm sẽ tự đóng, "
                            "cài xong tự mở lại. Trạng thái các dòng đã chạy và cài đặt được giữ nguyên.", [], "Tải và cài"):
            return
        dich = Path(tempfile.gettempdir()) / url.rsplit("/", 1)[-1]
        hop = QProgressDialog(f"Đang tải bản {so}…", "Hủy", 0, max(co, 1), self)
        hop.setWindowTitle("Cập nhật")
        hop.setWindowModality(Qt.WindowModality.WindowModal)
        hop.setMinimumDuration(0)

        def tien_do(da: int) -> bool:
            hop.setValue(min(da, max(co, 1)))
            QApplication.processEvents()
            return not hop.wasCanceled()
        try:
            xong = tai_ve(url, dich, tien_do)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Tải bản mới: {type(e).__name__}: {str(e)[:150]}")
            hop_thong_bao(self, "Tải bản mới không được", "Mạng bị ngắt giữa chừng. Thử lại sau.", "loi")
            return
        finally:
            hop.close()
        if xong:
            subprocess.Popen([str(dich), "/SILENT", "/SUPPRESSMSGBOXES", "/CLOSEAPPLICATIONS", "/NORESTART", "/MOLAI=1"])
            QApplication.quit()


from .man_luong import ManLuong  # noqa: E402 — man_luong dùng lại các lớp ở trên

MAN_HINH = [("Tiếp nhận hồ sơ", ManLuong), ("Lịch sử", ManLichSu), ("Cài đặt", ManCaiDat)]
