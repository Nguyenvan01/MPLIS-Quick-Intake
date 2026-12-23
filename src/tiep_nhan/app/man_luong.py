"""Màn "Tiếp nhận hồ sơ": ba loại hồ sơ, mỗi loại bốn bước Nạp file → Chạy thử → Chạy thật → Chuyển thuế. Nút chính luôn là
đúng một việc tiếp theo. Chung cư và Đất nông nghiệp chạy theo config/luong/<mã>.toml; Nhà ở liền kề (mẫu Vinhomes) thay cách
đọc file và tạo hồ sơ ở app/tab_lien_ke.py."""
from __future__ import annotations

import html
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from PySide6.QtCore import QEvent, QSettings, Qt
from PySide6.QtGui import QColor, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QCompleter, QFileDialog, QFrame, QHBoxLayout,
                               QHeaderView, QLabel, QMenu, QProgressBar, QStackedWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..core.batch import LoLuong, nap_lo_luong
from ..core.chuyen_thue import THUE, can_chuyen_thue, da_chuyen_thue
from ..mplis.pages.lien_ke import THU_MUC_PHIEU
from ..core.luong_runner import buoc_lam_tiep
from ..core.state import TrangThai
from ..domain.chuan_hoa import chuan_ma_phat_hanh, so_phat_hanh_hop_le
from ..domain.luong import THU_TU, CauHinhLuong, DongLuong, so_chu, tach_nguoi
from ..infra.config import config_file, doc_luong
from ..infra.excel_kiem import co_the_ghi, file_kiem
from ..infra.excel_luong import ghi_file_mau, sheet_dung_mau
from ..infra.excel_out import KetQuaDong, ghi_ket_qua
from ..infra.logging import che_so_trong_chu
from .giao_dien import (BONG, CO_NHAN, CO_TIEU_DE_HOP, CHU_LOI, CHU_PHU, NEN_DANG_CHAY, NHAN, NUT_CHINH, VAI_MAU, VIEN_DAM, ChipLoc, DelegateDong, DelegateTrangThai,
                        NhanRutGon, NutChinh, NutChu, NutPhu, O_TimKiem, ThanhBuoc, The, TheLoai, _font, bo_dau, dat_tien_do, hop_nhap,
                        hop_thong_bao, hop_xac_nhan, rut_gon_ghi_chu, ve_icon, nhan_icon)
from .screens import KHOA, TACH_TEN, TRANG_THAI_THEO_ENUM, ManHinh, Phien, _bang, _chu_phu, _ghi_chu_the, _mo, _o_nhan, _tieu_de_the
from .worker import CAN_DANG_NHAP, KiemWorker, LuongWorker

COT_DONG, COT_CHU, COT_THUA, COT_VI_TRI, COT_TRANG_THAI, COT_GHI_CHU, COT_MA = range(7)
CHIA_COT = {COT_CHU: .36, COT_VI_TRI: .24}  # phần bề rộng còn lại; cột lý do lấy phần cuối
GHI_XONG_TAY = "Người dùng đánh dấu đã xong (làm tay trên MPLIS)"
CAN_SUA = ("Cần sửa", "Chạy thử lỗi", "Chưa tạo được", "Chưa chuyển thuế", "Cần kiểm tra")  # nút lọc "Cần xử lý"
CHUA_TAO = (TrangThai.CHO, TrangThai.LOI)

VIEC = ("thu", "that", "thue", "lai", "thu_lai")  # thứ tự chọn việc tiếp theo cho nút chính
BUOC = {"thu": 1, "thu_lai": 1, "that": 2, "lai": 2, "thue": 3}
NUT = {"thu": "Chạy thử {} hồ sơ", "thu_lai": "Chạy thử lại {} hồ sơ lỗi", "that": "Chạy thật {} hồ sơ",
       "lai": "Chạy lại {} hồ sơ chưa tạo được", "thue": "Chuyển thuế {} hồ sơ"}
DANG = {"thu": ("Đang chạy thử", "Đang thử trên dữ liệu trong file, không ghi lên MPLIS."),
        "that": ("Đang chạy thật", "Hồ sơ đã tạo vẫn được giữ nếu bạn dừng giữa chừng."),
        "lai": ("Đang chạy lại", "Chỉ chạy lại những hồ sơ chưa tạo được."),
        "thue": ("Đang chuyển thuế", "Đang lập phiếu chuyển thuế cho các hồ sơ đã tạo. Không Trình ký, không Chuyển."),
        "kiem": ("Đang kiểm trên MPLIS", "Chỉ đọc MPLIS, không ghi gì.")}
DANG["thu_lai"] = DANG["thu"]
TEN_CHE_DO = {"thu": "Chạy thử", "that": "Chạy thật", "thue": "Chuyển thuế"}


@dataclass(frozen=True)
class DongBang:
    """Một dòng của bảng hồ sơ. `loi`: lý do "Cần sửa", dòng đó bị bỏ qua ở mọi bước sau."""
    dong: str
    key: str = ""
    chu: str = ""
    to_thua: str = ""
    vi_tri: str = ""
    loi: str = ""
    canh_bao: str = ""


def _to_thua(to: object, thua: object) -> str:
    return f"{so_chu(to) or '(trống)'} / {so_chu(thua) or '(trống)'}" if to or thua else ""


class TabLuong(QWidget):
    CO_KIEM = True  # có việc "Kiểm trên MPLIS"

    def __init__(self, p: Phien, ma: str, doi: Callable[[], None]):
        super().__init__()
        self.p, self.ma, self.doi = p, ma, doi
        self.lo: LoLuong | None = None
        self.file: Path | None = None
        self.worker: LuongWorker | None = None
        self.kiem: KiemWorker | None = None
        self.dong_bang: list[DongBang] = []
        self.hang: dict[str, int] = {}  # khoá hồ sơ chạy được -> hàng trên bảng
        self.tich: set[str] = set()     # khoá các dòng đang tích để chạy
        self.nguoi_thu: str | None = None  # người xử lý của lần chạy thử; đổi người thì phải chạy thử lại
        self.dat_thu: set[str] = set()
        self.loi_thu: set[str] = set()
        self.co_san: set[str] = set()   # chạy thử thấy MPLIS đã có hồ sơ: bỏ tích
        self.loi_that: set[str] = set()
        self.nham_tab: Callable[[TabLuong, Path], bool] | None = None  # ManLuong gán: file đúng mẫu loại khác thì hỏi chuyển
        self.chon_loai: Callable[[str], None] = lambda _ma: None
        self.dang_lam = ""  # việc tab này đang chạy: một trong VIEC, hoặc "kiem"
        self.chay_keys: list[str] = []
        self.da_xong: dict[str, str] = {}  # khoá -> trạng thái của lượt này
        self.loi_chung = ""
        self.canh_bao_file: list[str] = []
        self._nguoi_mac_dinh = ""
        self._cung_truoc = True  # kết quả chạy thử đang hiện trên bảng có còn giá trị không
        try:
            self.cfg: CauHinhLuong | None = CauHinhLuong.tu_dict(ma, doc_luong(ma))
        except Exception as e:  # noqa: BLE001 — cấu hình người dùng sửa hỏng thì báo ngay trên màn
            self.cfg = None
            self._bao_hong(f"Không đọc được config/luong/{ma}.toml: {e}")
            return
        if not self._dung_duoc():
            self._bao_hong(f"Luồng {self.cfg.ten} chưa có các bước nên chưa chạy được.")
            return
        self.setAcceptDrops(True)
        self.cfg_tao, self.cfg_thue = self.cfg.tach_thue()

        self.thanh_buoc = ThanhBuoc()
        self.trang = QStackedWidget()
        self.trang.addWidget(self._trang_chon_file())
        self.trang.addWidget(self._trang_bang_ho_so())
        duoi = QHBoxLayout()
        duoi.setSpacing(0)
        duoi.addWidget(self.trang, 1)
        duoi.addWidget(self._khung_phai())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 10, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(self.thanh_buoc)
        lay.addLayout(duoi, 1)
        self._nap_can_bo()
        self._ve_bang([])

    # ----- dựng giao diện -----
    def _bao_hong(self, chu: str) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 10, 0, 0)
        lay.addWidget(self._hang_loai())
        lay.addWidget(_ghi_chu_the("loi", chu))
        lay.addStretch(1)

    def _hang_loai(self) -> QWidget:
        """Ba thẻ chọn loại hồ sơ."""
        from .screens import ten_loai
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(BONG, BONG, BONG, 0)
        lay.setSpacing(10)
        lay.addWidget(_tieu_de_the("Loại hồ sơ"))
        hang = QHBoxLayout()
        hang.setSpacing(12)
        nhom = QButtonGroup(w)
        self.the_loai: dict[str, TheLoai] = {}
        for ma in THU_TU:
            b = TheLoai(ma, ten_loai(ma))
            nhom.addButton(b)
            b.clicked.connect(lambda _c=False, m=ma: self.chon_loai(m))
            hang.addWidget(b, 1)
            self.the_loai[ma] = b
        self.the_loai[self.ma].setChecked(True)
        lay.addLayout(hang)
        return w

    def _trang_chon_file(self) -> QWidget:
        ten = self.cfg.ten.lower()
        self.nut_file = NutChinh("Chọn file Excel (.xlsx)")
        self.nut_file.clicked.connect(self._chon)
        self.nut_mau = NutChu(f"Tải file mẫu {ten}")
        self.nut_mau.setToolTip("File Excel đúng các cột tool đọc; rê chuột vào tên cột để xem ví dụ")
        self.nut_mau.clicked.connect(self._tai_mau)
        keo = QLabel(f"Kéo thả file Excel {ten} vào đây")
        keo.setFont(_font(CO_TIEU_DE_HOP, QFont.Weight.DemiBold))
        keo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        keo.setWordWrap(True)
        self.bao_file = QLabel()  # file vừa thả không dùng được: lý do ngay tại chỗ thả
        self.bao_file.setTextFormat(Qt.TextFormat.PlainText)
        self.bao_file.setStyleSheet(f"color: {CHU_LOI}; font-weight: 600;")
        self.bao_file.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.bao_file.setWordWrap(True)
        self.bao_file.hide()
        giua = QVBoxLayout()
        giua.setSpacing(14)
        giua.addStretch(1)
        giua.addWidget(nhan_icon("excel", NHAN, 52), 0, Qt.AlignmentFlag.AlignHCenter)
        giua.addWidget(keo)
        giua.addWidget(self.bao_file)
        for b in (self.nut_file, self.nut_mau):
            giua.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
        giua.addStretch(1)
        self.vung = The(giua, dem=24, vien=VIEN_DAM, day=2, dut=True)
        trang = QWidget()
        lay = QVBoxLayout(trang)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._hang_loai())
        lay.addWidget(self.vung, 1)
        return trang

    def _trang_bang_ho_so(self) -> QWidget:
        self.chips = {ten: ChipLoc(ten) for ten in ("Tất cả", "Cần xử lý")}
        nhom = QButtonGroup(self)
        self.dem_chon = _chu_phu()
        dau = QHBoxLayout()
        dau.setContentsMargins(18, 12, 18, 12)
        dau.setSpacing(8)
        self.ten_bang = _tieu_de_the("Hồ sơ trong file")
        dau.addWidget(self.ten_bang)
        dau.addSpacing(4)
        dau.addWidget(self.dem_chon)
        dau.addStretch(1)
        for b in self.chips.values():
            nhom.addButton(b)
            b.clicked.connect(lambda _c=False: self._ap_loc())
            dau.addWidget(b)
        self.chips["Tất cả"].setChecked(True)
        them = NutPhu("Thêm", ve_icon("xuong", CHU_PHU))
        them.setLayoutDirection(Qt.LayoutDirection.RightToLeft)  # mũi tên đứng sau chữ
        them.setAccessibleName("Thêm việc khác")
        m = QMenu(them)
        self.viec_chon_loi = m.addAction("Chỉ chọn dòng lỗi", self._tich_loi)
        m.addAction("Tìm trong bảng", self._mo_tim)
        m.addSeparator()
        self.viec_kiem = m.addAction("Kiểm trên MPLIS", self.kiem_mplis)
        self.viec_kiem.setToolTip("Chỉ đọc MPLIS: sửa lệch nhỏ theo MPLIS, đánh dấu lệch lớn, ghi file <tên>_da_kiem.xlsx cạnh file gốc")
        self.viec_kiem.setVisible(self.CO_KIEM)
        self.viec_xuat = m.addAction("Xuất Excel kết quả", self.xuat)
        m.addSeparator()
        m.addAction("Mở file cấu hình", lambda: _mo(config_file(f"luong/{self.ma}.toml")))
        m.setToolTipsVisible(True)
        them.setMenu(m)
        dau.addWidget(them)
        self.tim = O_TimKiem("Dòng, tên, tờ / thửa, vị trí, mã hồ sơ")
        self.tim.textChanged.connect(lambda _t: self._ap_loc())
        self.khung_tim = QWidget()
        h = QHBoxLayout(self.khung_tim)
        h.setContentsMargins(18, 0, 18, 12)
        h.addWidget(self.tim)
        self.khung_tim.hide()
        for phim, ham, cho in (("Ctrl+F", self._mo_tim, self), ("Esc", self._dong_tim, self.tim)):
            QShortcut(QKeySequence(phim), cho, ham, context=Qt.ShortcutContext.WidgetWithChildrenShortcut)

        self.bang = b = _bang("", "Chủ sử dụng", "Tờ / thửa", "Vị trí", "Kết quả", "", "Mã hồ sơ")
        b.setColumnHidden(COT_MA, True)
        b.setWordWrap(True)
        b.setItemDelegate(DelegateDong(b))
        b.setItemDelegateForColumn(COT_TRANG_THAI, DelegateTrangThai(b))
        for c in range(COT_MA):
            b.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeMode.Fixed)
        b.horizontalHeader().setMinimumSectionSize(40)
        b.horizontalHeader().setFixedHeight(42)
        b.itemChanged.connect(self._doi_tich)
        b.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        b.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        b.customContextMenuRequested.connect(self._menu)
        b.viewport().installEventFilter(self)  # chia lại bề rộng cột khi bảng đổi cỡ
        self.chon_tat_ca = QCheckBox("Dòng", b.horizontalHeader())
        self.chon_tat_ca.setObjectName("tichHet")
        self.chon_tat_ca.setAccessibleName("Chọn tất cả hồ sơ chạy được")
        self.chon_tat_ca.setToolTip("Chọn tất cả hồ sơ chạy được")
        self.chon_tat_ca.setGeometry(6, 5, 82, 32)
        self.chon_tat_ca.clicked.connect(self._tich_het)
        self.rong_loc = _chu_phu("Không có hồ sơ nào cần xử lý.")
        self.rong_loc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.trang_bang = QStackedWidget()
        self.trang_bang.addWidget(b)
        self.trang_bang.addWidget(self.rong_loc)
        trong = QVBoxLayout()
        trong.setContentsMargins(1, 1, 1, 1)
        trong.setSpacing(0)
        trong.addLayout(dau)
        trong.addWidget(self.khung_tim)
        trong.addWidget(self.trang_bang, 1)
        trang = QWidget()
        self.lay_bang = QVBoxLayout(trang)
        self.lay_bang.setContentsMargins(0, 0, 0, 0)
        self.lay_bang.setSpacing(0)
        self.lay_bang.addWidget(The(trong, dem=0), 1)
        return trang

    def _khung_phai(self) -> QWidget:
        self.ten_file = NhanRutGon("Chưa chọn")
        self.ten_file.setObjectName("giaTri")
        loai = QLabel(self.cfg.ten)
        loai.setObjectName("giaTri")
        cot = QVBoxLayout()
        cot.setSpacing(18)
        cot.addWidget(_tieu_de_the("Lần chạy này"))
        for nhan, gia_tri in (("Loại hồ sơ", loai), ("File Excel", self.ten_file)):
            o = QVBoxLayout()
            o.setSpacing(0)
            t = QLabel(nhan)
            t.setObjectName("nhanNho")
            o.addWidget(t)
            o.addWidget(gia_tri)
            cot.addLayout(o)
        self.chon_sheet = QComboBox()  # file nhiều sheet cùng mẫu (Đất NN): người dùng chọn sheet để chạy
        self.chon_sheet.setAccessibleName("Sheet")
        self.chon_sheet.currentTextChanged.connect(self._doi_sheet)
        self.o_sheet = QWidget()
        lay = QVBoxLayout(self.o_sheet)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(_o_nhan("Sheet", self.chon_sheet))
        self.o_sheet.hide()
        cot.addWidget(self.o_sheet)
        self.nut_khac = NutPhu("Đổi loại hoặc file")
        self.nut_khac.clicked.connect(self.dat_lai)
        cot.addWidget(self.nut_khac, 0, Qt.AlignmentFlag.AlignLeft)
        self.can_bo = QComboBox()
        self.can_bo.setEditable(True)
        self.can_bo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.can_bo.setAccessibleName("Người xử lý tác vụ tiếp theo")
        self.can_bo.currentTextChanged.connect(lambda _t: self._doi_nguoi())
        cot.addLayout(_o_nhan("Người xử lý tác vụ tiếp theo", self.can_bo))
        cot.addStretch(1)
        ke = QFrame()
        ke.setObjectName("keNgang")
        ke.setFixedHeight(1)
        cot.addWidget(ke)

        self.ten_viec, self.dem_viec = QLabel(), QLabel()
        for o in (self.ten_viec, self.dem_viec):
            o.setObjectName("giaTri")
        self.tien_do = QProgressBar()
        self.tien_do.setAccessibleName("Tiến độ chạy")
        self.khung_chay = QWidget()
        chay = QVBoxLayout(self.khung_chay)
        chay.setContentsMargins(0, 0, 0, 0)
        chay.setSpacing(12)
        hang = QHBoxLayout()
        hang.addWidget(self.ten_viec)
        hang.addStretch(1)
        hang.addWidget(self.dem_viec)
        chay.addLayout(hang)
        chay.addWidget(self.tien_do)
        self.tom_tat = _chu_phu("", xuong_dong=True)
        self.tom_tat.setTextFormat(Qt.TextFormat.PlainText)  # lỗi hiện nguyên văn, kể cả khi có dấu <
        self.dung = NutPhu("Dừng lại")
        self.dung.setObjectName("dung")
        self.dung.setToolTip("Làm xong hồ sơ đang chạy rồi dừng")
        self.dung.clicked.connect(self._dung)
        self.nut_chinh = NutChinh("Chạy thử")
        self.nut_chinh.setProperty("lon", "true")
        self.nut_chinh.clicked.connect(lambda: self._lam(self.viec_chinh))
        self.nut_hai = NutPhu("")
        self.nut_hai.clicked.connect(lambda: self._lam(self.viec_hai))
        cuoi = QVBoxLayout()
        cuoi.setSpacing(12)
        for w in (self.khung_chay, self.tom_tat, self.dung, self.nut_chinh, self.nut_hai):
            cuoi.addWidget(w)
        cot.addLayout(cuoi)
        khung = The(cot, dem=20)
        khung.setFixedWidth(320 + 2 * BONG)
        return khung

    def eventFilter(self, o, e) -> bool:
        if e.type() == QEvent.Type.Resize and o is self.bang.viewport():
            self._chia_cot()
        return False

    def _chia_cot(self) -> None:
        h = self.bang.horizontalHeader()
        co_dinh = {COT_DONG: 84, COT_THUA: 100, COT_TRANG_THAI: 144}
        for c, rong in co_dinh.items():
            h.resizeSection(c, rong)
        con = max(self.bang.viewport().width() - sum(co_dinh.values()), 340)  # hẹp hơn 668 thì bảng cuộn ngang
        self.ten_bang.setVisible(self.bang.width() >= 620)  # cửa sổ hẹp: nhường chỗ cho nút lọc
        self.dem_chon.setVisible(self.bang.width() >= 620)
        for c, phan in CHIA_COT.items():
            h.resizeSection(c, int(con * phan))
        h.resizeSection(COT_GHI_CHU, con - sum(int(con * x) for x in CHIA_COT.values()))
        self.bang.resizeRowsToContents()

    # ----- chỗ lớp con thay -----
    def _dung_duoc(self) -> bool:
        return self.cfg.san_sang

    def _tai_mau(self) -> None:
        cfg = self.cfg
        f, _ = QFileDialog.getSaveFileName(self, "Lưu file mẫu", str(Path.home() / "Downloads" / f"mau_{cfg.ma}.xlsx"), "Excel (*.xlsx)")
        if not f:
            return
        try:
            ghi_file_mau(f, cfg.sheet, cfg.so_dong_tieu_de, cfg.cot, cfg.bat_buoc)
        except PermissionError:
            hop_thong_bao(self, "Không lưu được", "Hãy đóng file đó trong Excel rồi lưu lại.", "canh_bao")
            return
        hop_thong_bao(self, "Đã lưu file mẫu", f"{f}\n\nNhập mỗi hồ sơ một dòng, từ dòng {cfg.so_dong_tieu_de + 1}. Rê chuột vào tên cột để xem "
                                               f"ví dụ; cột ghi \"Bắt buộc\" không được để trống. Xong thì thả file này vào {cfg.ten}.")

    def _ly_do_khoa(self) -> str:
        """Lý do chưa chạy được; rỗng = chạy được."""
        p = self.p
        if p.dang_chay:
            return "Tool đang chạy, chờ xong rồi chạy."
        if p.cho_dang_nhap:
            return "Đăng nhập xong trong cửa sổ trình duyệt rồi chạy."
        if p.dang_nhap == CAN_DANG_NHAP:
            return "Bấm Đăng nhập ở góc dưới bên trái trước khi chạy."
        return ""

    def _kiem_nguoi(self) -> bool:
        """Sau Chuyển phân công, tài khoản đăng nhập phải là người Thụ lý mới mở lại được hồ sơ để làm tiếp."""
        tk, nguoi = self.p.settings.username.strip(), self._tai_khoan()
        if not tk or nguoi.lower() == tk.lower():
            return True
        hop_thong_bao(self, "Người xử lý khác tài khoản đăng nhập",
                      f"Tool đăng nhập MPLIS bằng {tk} nhưng sẽ chuyển Thụ lý cho {nguoi or '(trống)'}. Sau khi chuyển, {tk} không "
                      "còn quyền mở hồ sơ để làm tiếp (MPLIS báo \"Hồ sơ không tồn tại hoặc bạn không có quyền\").\n\n"
                      f"Chọn {tk} ở ô Người xử lý, hoặc đăng nhập bằng tài khoản Thụ lý trong Cài đặt.", "canh_bao")
        return False

    def _chuan_bi(self) -> bool:
        """Việc cần làm trước khi chạy thử, chạy thật; False = thôi."""
        return self._kiem_nguoi()

    def _tao_worker(self, keys: list[str], that: bool, viec: str):
        dong = [d for d in self.lo.dong if d.key in keys]
        return LuongWorker(self.cfg_tao, dong, self.p.store, self.p.tao_port, dry_run=not that, can_bo=self._tai_khoan())

    def _tiep_duoc(self, k: str) -> bool:
        """Hồ sơ đã Lưu mà dừng giữa chừng, tool làm tiếp được."""
        bg = self.p.store.get(k)
        return not bg.trang_thai.ket_thuc and buoc_lam_tiep(self.cfg_tao, bg) is not None

    def _dong_thue(self, k: str) -> DongLuong | None:
        """Dòng dữ liệu để lập phiếu chuyển thuế cho hồ sơ này."""
        return next((d for d in self.lo.dong if d.key == k), None)

    def _giao_cho(self) -> str:
        return f"giao cho <b>{html.escape(self._tai_khoan())}</b> xử lý tiếp"

    def _khong_thue(self) -> str:
        """Lý do file này không có bước Chuyển thuế; rỗng = có."""
        return ""

    def mo_lai(self, x: dict) -> None:
        """Mở lại file từ Lịch sử."""
        self.mo_file(Path(x["file"]))

    # ----- người xử lý -----
    def _tai_khoan(self) -> str:
        return self.can_bo.currentText().split(TACH_TEN)[0].strip()  # chỉ tài khoản; họ tên chỉ để dễ tìm

    def _nap_can_bo(self) -> None:
        """Danh sách người xử lý; chưa có file thì theo người mặc định trong Cài đặt."""
        s = self.p.settings
        mac_dinh = s.nguoi_xu_ly.get(self.ma) or s.username or str(self.cfg.hang_so.get("can_bo", "")) or next(iter(s.ds_can_bo), "")
        hien_tai = self.can_bo.currentText()
        if mac_dinh != self._nguoi_mac_dinh and not self.file:
            hien_tai, self._nguoi_mac_dinh = mac_dinh, mac_dinh
        ten = s.danh_ba_can_bo
        gan_day = [x for x in dict.fromkeys([*s.ds_can_bo, mac_dinh]) if x]  # dùng gần đây lên đầu, sau đó danh sách lấy từ MPLIS
        ds = gan_day + sorted((u for u in ten if u not in gan_day), key=lambda u: bo_dau(ten[u] or u))
        self.can_bo.blockSignals(True)
        self.can_bo.clear()
        self.can_bo.addItems([f"{u}{TACH_TEN}{ten[u]}" if ten.get(u) else u for u in ds])
        goi_y = QCompleter(self.can_bo.model(), self.can_bo)
        goi_y.setFilterMode(Qt.MatchFlag.MatchContains)
        goi_y.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.can_bo.setCompleter(goi_y)
        self.can_bo.setCurrentText(hien_tai)
        self.can_bo.blockSignals(False)

    def _cung_nguoi(self) -> bool:
        return self.nguoi_thu == self._tai_khoan()

    def _doi_nguoi(self) -> None:
        if self.nguoi_thu is not None and self._cung_nguoi() != self._cung_truoc and not self.p.dang_chay:
            self._cung_truoc = self._cung_nguoi()
            self._ve_ket_qua()
        self._cap_nhat_nut()

    def hien(self) -> None:
        if not self.p.dang_chay:
            self._nap_can_bo()
        self._cap_nhat_nut()

    # ----- kéo thả, chọn file -----
    def _hop_le(self, e) -> list[Path]:
        return [Path(u.toLocalFile()) for u in e.mimeData().urls() if u.toLocalFile().lower().endswith((".xlsx", ".xlsm"))]

    def dragEnterEvent(self, e) -> None:
        if not self.p.dang_chay and self._hop_le(e):
            e.acceptProposedAction()
            self.vung.dat(vien=NUT_CHINH, dut=False)

    def dragLeaveEvent(self, e) -> None:
        self.vung.dat(vien=VIEN_DAM, dut=True)

    def dropEvent(self, e) -> None:
        self.vung.dat(vien=VIEN_DAM, dut=True)
        if (f := self._hop_le(e)) and not self.p.dang_chay:
            self.mo_file(f[0])

    def _chon(self) -> None:
        if self.p.dang_chay:  # đổi file giữa lúc chạy là thay lô giữa chừng
            return
        cu = QSettings("NhapPhieuMPLIS", "giao_dien")
        f, _ = QFileDialog.getOpenFileName(self, f"Chọn file Excel — {self.cfg.ten}", str(cu.value("thu_muc_mo", "")), "Excel (*.xlsx *.xlsm)")
        if f:
            cu.setValue("thu_muc_mo", str(Path(f).parent))
            self.mo_file(Path(f))

    def dat_lai(self) -> None:
        """Về bước 1: bỏ file đang mở. Trạng thái hồ sơ đã chạy vẫn nằm trong store."""
        if self.p.dang_chay or not self.file:
            return
        self._bo_file()
        self._ve_bang([])
        self._nap_can_bo()
        self.doi()

    def _bo_file(self, bao: str = "") -> None:
        self.lo, self.file = None, None
        self.p.ket_qua = {}
        self.tich, self.canh_bao_file, self.loi_chung = set(), [], ""
        self._xoa_lan_thu()
        self.bao_file.setText(bao)
        self.bao_file.setVisible(bool(bao))
        self._dat_sheet([], "")

    def _xoa_lan_thu(self) -> None:
        self.nguoi_thu, self._cung_truoc = None, True
        self.dat_thu, self.loi_thu, self.co_san, self.loi_that = set(), set(), set(), set()

    def mo_file(self, f: Path, sheet: str | None = None) -> None:
        if self.p.dang_chay:
            return
        try:
            ds = sheet_dung_mau(f, self.cfg.so_dong_tieu_de, self.cfg.cot) if "stt" in self.cfg.cot else []
        except Exception:  # noqa: BLE001 — file hỏng: nap_lo_luong báo lỗi cấp file
            ds = []
        lo = nap_lo_luong(f, self.cfg, sheet if sheet in ds else (ds[0] if len(ds) > 1 else None))
        self._bo_file()
        self._dat_sheet(ds if len(ds) > 1 else [], lo.cfg.sheet)
        chung = [che_so_trong_chu(f"{v.ma}: {v.noi_dung}") for v in lo.van_de if v.excel_row == 0 and v.muc == "loi"]
        if chung:
            self._file_hong(f, chung)
            return
        self.lo, self.file = lo, f
        loi, canh_bao = {}, {}
        for v in lo.van_de:
            (loi if v.muc == "loi" else canh_bao).setdefault(v.excel_row, []).append(f"{v.ma}: {v.noi_dung}")
        self.canh_bao_file = [che_so_trong_chu(x) for x in canh_bao.get(0, [])]
        co = {d.excel_row: d.key for d in lo.dong}
        thua = {d.excel_row: d.thua for d in lo.dong if len(d.thua) > 1}  # hồ sơ nhiều thửa: một dòng bảng, ghi mọi thửa
        dong = []
        for r in sorted({*co, *loi} - {0}):
            v = lo.tho.get(r, {})
            if self.ma == "dat_nong_nghiep":
                chu, vi_tri = ", ".join(n.ten for n in tach_nguoi(v.get("ben_chuyen"))), so_chu(v.get("dia_chi_ben_chuyen"))
            else:
                chu, vi_tri = ", ".join(so_chu(v[t]) for t in ("ong_ho_ten", "ba_ho_ten") if v.get(t)), so_chu(v.get("ma_can_ho"))
            to_thua = ", ".join(_to_thua(t.so_to, t.so_thua) for t in thua[r]) if r in thua else _to_thua(v.get("so_to"), v.get("so_thua"))
            dong.append(DongBang(str(r), co.get(r, ""), chu, to_thua, vi_tri,
                                 "" if r in co else "; ".join(loi[r]), "; ".join(canh_bao.get(r, []))))
        self._nap_ket_qua(d.key for d in dong if d.key)
        self._ve_bang(dong, tich_mac_dinh=True)
        self.doi()

    def _dat_sheet(self, ds: list[str], hien: str) -> None:
        self.chon_sheet.blockSignals(True)
        self.chon_sheet.clear()
        self.chon_sheet.addItems(ds)
        self.chon_sheet.setCurrentText(hien)
        self.chon_sheet.blockSignals(False)
        self.o_sheet.setVisible(bool(ds))

    def _doi_sheet(self, ten: str) -> None:
        if self.file and self.lo and ten and ten != self.lo.cfg.sheet:
            self.mo_file(self.file, sheet=ten)

    def _file_hong(self, f: Path, ly_do: list[str]) -> None:
        self.bao_file.setText(f"{f.name} chưa dùng được.\n" + "\n".join(ly_do[:3]))
        self.bao_file.show()
        self._ve_bang([])
        self.doi()
        if not (self.nham_tab and self.nham_tab(self, f)):
            hop_thong_bao(self, "File chưa dùng được", "\n".join(ly_do), "loi")

    def khop(self, f: Path) -> bool:
        """File đúng mẫu của loại này (đọc được tiêu đề, không lỗi cấp file)."""
        return bool(self.cfg and self._dung_duoc()) and not any(v.excel_row == 0 and v.muc == "loi" for v in nap_lo_luong(f, self.cfg).van_de)

    # ----- bảng hồ sơ -----
    def _tu_store(self, k: str) -> tuple[str, str, str] | None:
        """(trạng thái, ghi chú, mã) đã lưu từ các lần chạy trước; None = chưa chạy."""
        bg, bt = self.p.store.get(k), self.p.store.get(THUE + k)
        if bt.trang_thai is not TrangThai.CHO:
            return TRANG_THAI_THEO_ENUM[bt.trang_thai], f"Chuyển thuế: {bt.ghi_chu}", bt.ma_ho_so or bg.ma_ho_so
        if bg.trang_thai is TrangThai.CHO:
            return None
        truoc = "Chuyển thuế: " if da_chuyen_thue(self.cfg, self.p.store, k) else ""
        return TRANG_THAI_THEO_ENUM[bg.trang_thai], truoc + bg.ghi_chu, bg.ma_ho_so

    def _nap_ket_qua(self, keys) -> None:
        self.p.ket_qua = {k: kq for k in keys if (kq := self._tu_store(k))}

    def _ket_qua(self, d: DongBang) -> tuple[str, str, str]:
        if d.loi:
            return "Lỗi", d.loi, ""
        kq = self.p.ket_qua.get(d.key)
        if kq and (d.key in self.dat_thu or d.key in self.loi_thu) and not self._cung_nguoi():  # đổi người xử lý: lần chạy thử cũ hết giá trị
            kq = self._tu_store(d.key)
        return kq or ("Chờ", d.canh_bao, "")

    def _nhan(self, d: DongBang, st: str, note: str) -> str:
        thue = note.startswith("Chuyển thuế")
        if d.loi:
            return "Cần sửa"
        if st == "Lỗi":
            return "Chưa chuyển thuế" if thue else "Chạy thử lỗi" if d.key in self.loi_thu and self._cung_nguoi() else "Chưa tạo được"
        return {"Chờ": "Hợp lệ", "Đang chạy": "Đang xử lý", "Chạy thử": "Chạy thử đạt",
                "Thành công": "Đã chuyển thuế" if thue else "Đã tạo"}.get(st, st)

    def _ve_bang(self, dong: list[DongBang], tich_mac_dinh: bool = False) -> None:
        self.dong_bang = dong
        self.hang = {d.key: i for i, d in enumerate(dong) if d.key and not d.loi}
        self.tich = self._mac_dinh() if tich_mac_dinh else self.tich & set(self.hang)
        b = self.bang
        b.blockSignals(True)
        b.setRowCount(len(dong))
        for i, d in enumerate(dong):
            o = QTableWidgetItem(d.dong)
            if d.key and not d.loi:  # dòng Cần sửa không có ô tích
                o.setData(KHOA, d.key)
                o.setCheckState(Qt.CheckState.Checked if d.key in self.tich else Qt.CheckState.Unchecked)
            o.setForeground(QColor(CHU_PHU))
            b.setItem(i, COT_DONG, o)
            for c, chu in ((COT_CHU, d.chu), (COT_THUA, d.to_thua), (COT_VI_TRI, d.vi_tri)):
                b.setItem(i, c, QTableWidgetItem(chu))
            b.item(i, COT_CHU).setFont(_font(CO_NHAN, QFont.Weight.DemiBold))
            b.item(i, COT_CHU).setData(KHOA, d.key)
        b.blockSignals(False)
        self.ten_file.dat(self.file.name if self.file else "Chưa chọn")
        self.trang.setCurrentIndex(1 if self.file else 0)
        if self.file:
            self.setFocus()  # nút vừa bấm đã ẩn: đừng để tiêu điểm nhảy sang nút lọc
        self.chips["Tất cả"].setChecked(True)
        self._ve_ket_qua()
        self._cap_nhat_nut()

    def _ve_ket_qua(self) -> None:
        for i, d in enumerate(self.dong_bang):
            self._dat_ket_qua(i, *self._ket_qua(d))
        self.bang.resizeRowsToContents()
        self._ap_loc()

    def _dat_ket_qua(self, i: int, st: str, note: str, ma: str, nhan: str = "") -> None:
        d, b = self.dong_bang[i], self.bang
        nhan = nhan or self._nhan(d, st, note)
        note = che_so_trong_chu(note)
        ngan, day = rut_gon_ghi_chu(note)
        if st == "Chạy thử":
            ngan = ""
        elif st in ("Thành công", "Đã chuyển", "Đã có sẵn") and ma:
            phu = ngan.partition("; ")[2] or (self._vi_sao_khong_thue(d.key) if nhan == "Đã tạo" else "")  # phần chưa làm được, nếu có
            ngan = f"Mã {ma}" + (f" · {phu}" if phu else "")
        elif ma and st != "Đang chạy":
            ngan = f"Mã {ma}" + (f" · {ngan}" if ngan else "")
        o = QTableWidgetItem(nhan)
        o.setData(KHOA, st)
        o.setData(VAI_MAU, nhan)
        g = QTableWidgetItem(ngan)
        g.setToolTip(f"<qt>{html.escape(day)}</qt>" if day else "")  # dạng rich text thì tooltip dài mới tự xuống dòng
        g.setData(KHOA, note)  # bản gốc để lấy đường dẫn ảnh, trace
        g.setForeground(QColor(CHU_PHU))
        b.blockSignals(True)
        b.setItem(i, COT_TRANG_THAI, o)
        b.setItem(i, COT_GHI_CHU, g)
        b.setItem(i, COT_MA, QTableWidgetItem(ma))
        for c in range(COT_MA):
            b.item(i, c).setData(Qt.ItemDataRole.BackgroundRole, QColor(NEN_DANG_CHAY) if st == "Đang chạy" else None)
        b.blockSignals(False)

    def _vi_sao_khong_thue(self, k: str) -> str:
        return ""

    def _ap_loc(self) -> None:
        """Nút lọc, ô tìm, số đếm trên nút lọc."""
        b = self.bang
        can = [b.item(i, COT_TRANG_THAI).text() in CAN_SUA for i in range(b.rowCount())]
        self.chips["Tất cả"].dat_so(len(can))
        self.chips["Cần xử lý"].dat_so(sum(can))
        loc, tu, hien = self.chips["Cần xử lý"].isChecked(), bo_dau(self.tim.text().strip()), 0
        for i, c in enumerate(can):
            chu = " ".join(b.item(i, x).text() for x in (COT_DONG, COT_CHU, COT_THUA, COT_VI_TRI, COT_MA)) + " " + str(b.item(i, COT_GHI_CHU).data(KHOA))
            ok = (c or not loc) and (not tu or tu in bo_dau(chu))
            b.setRowHidden(i, not ok)
            hien += ok
        self.rong_loc.setText("Không có hồ sơ nào khớp từ cần tìm." if tu else "Không có hồ sơ nào cần xử lý.")
        self.trang_bang.setCurrentWidget(b if hien else self.rong_loc)

    def _mo_tim(self) -> None:
        if self.file:
            self.khung_tim.show()
            self.tim.setFocus()

    def _dong_tim(self) -> None:
        self.tim.clear()
        self.khung_tim.hide()

    # ----- menu chuột phải: đánh dấu dòng đã làm tay xong trên MPLIS -----
    def _menu(self, vi_tri) -> None:
        t = self.bang
        r = t.rowAt(vi_tri.y())
        if r < 0:
            return
        if not t.item(r, 0).isSelected():
            t.selectRow(r)
        m = QMenu(self)
        self._them_viec_menu(m, r, [t.item(i.row(), COT_CHU).data(KHOA) for i in t.selectionModel().selectedRows() if not t.isRowHidden(i.row())])
        m.exec(t.viewport().mapToGlobal(vi_tri))

    def _them_viec_menu(self, m: QMenu, r: int, keys: list[str]) -> None:
        xong = [k for k in keys if k in self.hang and self._chua_xong(k)]
        m.addAction(f"Đánh dấu {len(xong)} hồ sơ đã xong (đã làm tay trên MPLIS)",
                    lambda: self.danh_dau_xong(xong)).setEnabled(bool(xong) and not self.p.dang_chay)

    def _chua_xong(self, k: str) -> bool:
        t = self.p.store.get(k).trang_thai
        return not t.ket_thuc or (t is TrangThai.THANH_CONG and not da_chuyen_thue(self.cfg, self.p.store, k))

    def danh_dau_xong(self, keys: list[str]) -> None:
        """Hồ sơ người dùng đã làm tay xong trên MPLIS: hồ sơ chưa tạo xong thành Đã tạo, hồ sơ đã tạo thành Đã chuyển thuế."""
        p = self.p
        if p.dang_chay or not keys or not hop_xac_nhan(
                self, f"Đánh dấu {len(keys)} hồ sơ đã xong?", "Chỉ làm khi đã hoàn tất việc này trên MPLIS. Hồ sơ chưa tạo xong được ghi là Đã tạo, "
                "hồ sơ đã tạo được ghi là Đã chuyển thuế. Tool không làm lại bước đó nữa.", [], "Đánh dấu đã xong"):
            return
        for k in keys:
            bg = p.store.get(k)
            if bg.trang_thai is TrangThai.THANH_CONG:
                p.store.mark(THUE + k, TrangThai.THANH_CONG, GHI_XONG_TAY, bg.ma_ho_so)
            else:
                p.store.mark(k, TrangThai.THANH_CONG, GHI_XONG_TAY)
            self.tich.discard(k)
            p.ket_qua[k] = self._tu_store(k)
        self._ve_ket_qua()
        self._ve_tich()

    # ----- tích chọn hồ sơ để chạy -----
    def _mac_dinh(self) -> set[str]:
        """Hồ sơ tích sẵn: chưa tạo, hoặc đã tạo mà chưa chuyển thuế. Đã xong, dừng giữa chừng, đánh dấu tay thì không tích."""
        ra = set()
        for k in self.hang:
            bg = self.p.store.get(k)
            if (bg.trang_thai in CHUA_TAO or (bg.ghi_chu != GHI_XONG_TAY and self._thue_duoc(k))) and k not in self.co_san:
                ra.add(k)
        return ra

    def _ve_tich(self) -> None:
        self.bang.blockSignals(True)
        for k, i in self.hang.items():
            self.bang.item(i, COT_DONG).setCheckState(Qt.CheckState.Checked if k in self.tich else Qt.CheckState.Unchecked)
        self.bang.blockSignals(False)
        self.bang.viewport().update()
        self._cap_nhat_nut()

    def _doi_tich(self, o: QTableWidgetItem) -> None:
        k = o.data(KHOA) if o.column() == COT_DONG else None
        if k:
            (self.tich.add if o.checkState() == Qt.CheckState.Checked else self.tich.discard)(k)
            self._cap_nhat_nut()

    def _tich_het(self, on: bool) -> None:
        self.tich = set(self.hang) if on else set()
        self._ve_tich()

    def _tich_loi(self) -> None:
        self.tich = {k for k, i in self.hang.items() if self.bang.item(i, COT_TRANG_THAI).text() in CAN_SUA}
        self._ve_tich()

    # ----- việc tiếp theo -----
    def _thue_duoc(self, k: str) -> bool:
        return can_chuyen_thue(self.cfg, self.p.store, k) and self._dong_thue(k) is not None

    def _viec(self, k: str) -> str:
        """Việc tiếp theo của một hồ sơ; rỗng = tool không còn việc gì với nó."""
        t = self.p.store.get(k).trang_thai
        if t not in CHUA_TAO:
            return "thue" if self._thue_duoc(k) else "that" if self._tiep_duoc(k) else ""
        if self._cung_nguoi():
            if k in self.dat_thu:
                return "lai" if k in self.loi_that else "that"
            if k in self.loi_thu:
                return "thu_lai"
        return "thu"

    def _nhom(self, keys: set[str] | None = None) -> dict[str, list[str]]:
        """Các hồ sơ đang tích, chia theo việc tiếp theo."""
        ra: dict[str, list[str]] = {v: [] for v in VIEC}
        keys = self.tich if keys is None else keys
        for k in self.hang:
            if k in keys and (v := self._viec(k)):
                ra[v].append(k)
        return ra

    def _cap_nhat_nut(self) -> None:
        p, chay = self.p, bool(self.dang_lam)
        self.nut_file.setEnabled(not p.dang_chay)
        for b in self.the_loai.values():
            b.setEnabled(not p.dang_chay)
        self.can_bo.setEnabled(not p.dang_chay)
        self.nut_khac.setVisible(bool(self.file) and not p.dang_chay)
        self.khung_chay.setVisible(chay)
        self.dung.setVisible(chay)
        self.viec_kiem.setEnabled(bool(self.hang) and not self._ly_do_khoa())
        self.viec_xuat.setEnabled(bool(p.ket_qua) and not p.dang_chay)
        n, tong = len(self.tich & set(self.hang)), len(self.hang)
        self.dem_chon.setText(f"Đã chọn {n}/{tong}" if tong else "")
        self.chon_tat_ca.setCheckState(Qt.CheckState.Checked if n and n == tong else Qt.CheckState.PartiallyChecked if n
                                       else Qt.CheckState.Unchecked)
        self.chon_tat_ca.setEnabled(bool(tong) and not p.dang_chay)
        self.viec_chon_loi.setEnabled(not p.dang_chay and any(self.bang.item(i, COT_TRANG_THAI).text() in CAN_SUA for i in self.hang.values()))

        nhom = self._nhom()
        self.viec_chinh = next((v for v in VIEC if nhom[v]), "")
        self.viec_hai = next((v for v in ("lai", "thu_lai") if nhom[v] and v != self.viec_chinh), "")
        con = self.viec_chinh or next((v for v, ds in self._nhom(self._mac_dinh()).items() if ds), "")  # còn việc nhưng chưa tích
        ly_do = self._ly_do_khoa()
        if not self.hang:
            chu, bat = "Chạy thử", False
        elif not con:
            chu, bat, ly_do = "Nhập file tiếp theo", not p.dang_chay, ""
        else:
            chu = NUT[self.viec_chinh].format(len(nhom[self.viec_chinh])) if self.viec_chinh else NUT[con].split(" {}")[0]
            bat = bool(self.viec_chinh) and not ly_do
        self.nut_chinh.setText(chu)
        self.nut_chinh.setEnabled(bat)
        self.nut_chinh.setVisible(not chay)
        self.nut_hai.setText(NUT[self.viec_hai].format(len(nhom[self.viec_hai])) if self.viec_hai else "")
        self.nut_hai.setVisible(bool(self.viec_hai) and not chay)
        self.nut_hai.setEnabled(not ly_do)

        dem = Counter(self.bang.item(i, COT_TRANG_THAI).text() for i in range(self.bang.rowCount()))
        loi = sum(1 for d in self.dong_bang if d.loi)
        tao = sum(1 for k in self.hang if (bg := p.store.get(k)).trang_thai in (TrangThai.THANH_CONG, TrangThai.DA_CHUYEN_NGUOI_KHAC)
                  or (bg.ma_ho_so and can_chuyen_thue(self.cfg, p.store, k)))
        thue = sum(1 for k in self.hang if da_chuyen_thue(self.cfg, p.store, k))
        if chay:
            dang = BUOC.get(self.dang_lam, 0)
        else:
            dang = 0 if not self.hang else BUOC[con] if con else 4 if thue else 3
        dat = len(self.dat_thu)
        self.thanh_buoc.dat([
            ("Nạp file Excel", f"{len(self.dong_bang)} dòng, {loi} cần sửa" if self.file else "Chọn loại và file"),
            ("Chạy thử", f"{dat}/{dat + len(self.loi_thu)} đạt" if dang > 1 and dat else "Không ghi lên MPLIS"),
            ("Chạy thật", f"{tao}/{tong} đã tạo" if dang > 2 else "Tạo hồ sơ trên MPLIS"),
            ("Chuyển thuế", f"{thue} hồ sơ đã chuyển" if dang > 3 else "Gửi hồ sơ đã tạo")], dang)
        self.tom_tat.setText(self._cau_ghi_chu(con, nhom, ly_do, loi, tao, thue, dem))
        self.tom_tat.setToolTip("\n".join(self.canh_bao_file))

    def _cau_ghi_chu(self, con: str, nhom: dict[str, list[str]], ly_do: str, loi: int, tao: int, thue: int, dem: Counter) -> str:
        if self.dang_lam:
            return DANG[self.dang_lam][1]
        if not self.file:
            return "Cần có file Excel trước khi chạy thử."
        if not self.hang:
            return "Không có dòng nào chạy được. Sửa trong Excel rồi chọn lại file."
        if self.loi_chung:
            return self.loi_chung
        v = self.viec_chinh
        if con and not v:
            return "Chưa chọn hồ sơ nào: tích ô ở cột Dòng."
        cau = []
        if v == "thu":
            cau = [f"{loi} dòng cần sửa sẽ được bỏ qua." if loi else "", "Chạy thử không ghi gì lên MPLIS."]
        elif v == "that":
            dat, tiep = [k for k in nhom[v] if k in self.dat_thu], [k for k in nhom[v] if k not in self.dat_thu]
            cau = [f"{'Cả ' if len(dat) == len(self.hang) and len(dat) > 1 else ''}{len(dat)} hồ sơ đạt khi chạy thử." if dat else "",
                   f"{len(tiep)} hồ sơ đã lưu dở sẽ làm tiếp, không tạo mới." if tiep else "", "Bước tiếp theo sẽ ghi hồ sơ lên MPLIS."]
        elif v in ("thue", "lai"):
            cau = [f"Đã tạo {tao}/{len(self.hang)} hồ sơ trên MPLIS.",
                   "Có thể chạy lại phần còn thiếu trước khi chuyển thuế." if v == "thue" and nhom["lai"] else ""]
        elif v == "thu_lai":
            cau = [f"{len(nhom[v])} hồ sơ lỗi khi chạy thử, lý do ghi trong bảng."]
        else:
            cau = [f"Đã chuyển thuế {thue} hồ sơ." if thue else f"Đã tạo {tao}/{len(self.hang)} hồ sơ trên MPLIS.",
                   self._khong_thue() if tao > thue else "",
                   f"Còn {dem['Cần kiểm tra']} hồ sơ cần kiểm tra trên MPLIS." if dem["Cần kiểm tra"] else ""]
        if self.canh_bao_file:
            cau.append(f"File có {len(self.canh_bao_file)} cảnh báo, rê chuột vào đây để xem.")
        return " ".join(x for x in [*cau, ly_do] if x)

    def _lam(self, viec: str) -> None:
        if viec == "thue":
            self.chuyen_thue()
        elif viec:
            self.bat_dau(that=viec in ("that", "lai"), viec=viec)
        elif self.hang:
            self.dat_lai()

    # ----- chạy -----
    def bat_dau(self, that: bool = False, viec: str = "") -> None:
        """Chạy thử hoặc chạy thật các hồ sơ đang tích. Chạy thật chỉ nhận hồ sơ đã đạt chạy thử, hoặc đã Lưu dở cần làm tiếp."""
        if self.p.dang_chay:
            hop_thong_bao(self, "Đang chạy", "Tool đang chạy một lượt khác. Chờ xong rồi chạy.", "canh_bao")
            return
        if not self.file or self._ly_do_khoa() or not self._chuan_bi():
            return
        viec = viec or ("that" if that else "thu")
        keys = self._nhom()[viec]
        if not keys:
            return
        nguoi, s = self._tai_khoan(), self.p.settings
        if that and not self._xac_nhan_tao(keys):
            return
        if nguoi:
            s.ds_can_bo = [nguoi] + [x for x in s.ds_can_bo if x != nguoi]
            s.save()
        if not that and not self._cung_nguoi():
            cu = self.dat_thu | self.loi_thu | self.co_san
            self._xoa_lan_thu()
            self.nguoi_thu = nguoi
            self.p.ket_qua = {k: kq for k, v in self.p.ket_qua.items() if (kq := self._tu_store(k) if k in cu else v)}
        self._chay(self._tao_worker(keys, that, viec), keys, viec)

    def _xac_nhan_tao(self, keys: list[str]) -> bool:
        n, tiep = len(keys), sum(1 for k in keys if self.p.store.get(k).trang_thai not in CHUA_TAO)
        return hop_xac_nhan(self, f"Tạo {n} hồ sơ thật trên MPLIS?",
                            f"Hồ sơ {self.cfg.ten.lower()} trong {html.escape(self.file.name)} sẽ được ghi lên MPLIS và {self._giao_cho()}."
                            " Hồ sơ đã tạo không xóa được từ tool."
                            + (f"<br><br>{tiep} hồ sơ đã lưu dở sẽ chạy tiếp từ bước dở, không tạo mới. Kiểm tra các hồ sơ này trên MPLIS "
                               "trước khi chạy." if tiep else ""), [], f"Tạo {n} hồ sơ", nut_huy="Xem lại")

    def chuyen_thue(self) -> None:
        """Bước 4: mở lại từng hồ sơ Đã tạo, lập và điền phiếu chuyển thuế. Không Trình ký, không Chuyển."""
        p = self.p
        if p.dang_chay or not self.file or self._ly_do_khoa():
            return
        keys = self._nhom()["thue"]
        if not keys or not hop_xac_nhan(
                self, f"Chuyển thuế {len(keys)} hồ sơ?", f"Tool mở lại từng hồ sơ đã tạo từ {self.file.name}, lập phiếu chuyển thuế, điền phiếu "
                "rồi bấm Cập nhật phiếu chuyển" + (f", xuất phiếu Word vào {THU_MUC_PHIEU}" if "xuat_phieu_word" in self.cfg.buoc else "")
                + ". Không Trình ký, không Chuyển.", [], f"Chuyển thuế {len(keys)} hồ sơ", nut_huy="Xem lại"):
            return
        viec = []
        for k in keys:
            bg = p.store.get(k)
            viec.append((replace(self._dong_thue(k), key=THUE + k), bg.duong_dan, bg.ma_ho_so))
        self._chay(LuongWorker(self.cfg_thue, [d for d, _, _ in viec], p.store, p.tao_port, dry_run=False, can_bo=self._tai_khoan(), co_san=viec),
                   keys, "thue")

    def _chay(self, worker, keys: list[str], viec: str) -> None:
        self.worker = worker
        worker.event.connect(self._su_kien)
        worker.hoi_so.connect(self._hoi_so)
        worker.finished.connect(self._xong)
        self.chay_keys, self.da_xong, self.loi_chung = keys, {}, ""
        self.chips["Tất cả"].setChecked(True)
        for k in keys:
            self._dat_ket_qua(self.hang[k], "Chờ", "", self.p.store.get(k).ma_ho_so, nhan="Đang chờ")
        self._ap_loc()
        self._vao_chay(viec, len(keys))
        self.p.che_do_chay = {"lai": "that", "thu_lai": "thu"}.get(viec, viec)
        self.setFocus()
        self.doi()
        worker.start()

    def _vao_chay(self, viec: str, n: int) -> None:
        """Khoá mọi loại hồ sơ (p.dang_chay), hiện tiến độ và nút Dừng lại."""
        self.dang_lam = viec
        self.p.dang_chay, self.p.tien_do = True, (0, n)  # chặn đóng cửa sổ và chặn chạy song song
        self.ten_viec.setText(DANG[viec][0])
        self.dem_viec.setText(f"0/{n}")
        self.tien_do.setRange(0, n)
        self.tien_do.setValue(0)
        self.dung.setEnabled(True)
        self.dung.setText("Dừng lại")

    def _dat_tien_do(self, i: int, n: int) -> None:
        self.dem_viec.setText(f"{i}/{n}")
        self.tien_do.setMaximum(n)
        dat_tien_do(self.tien_do, min(i, n))

    def _hoi_so(self, mo_ta: str, so: str) -> None:
        """MPLIS báo trùng số phát hành: hỏi số mới ngay. Bỏ qua thì dòng thành Cần kiểm tra."""
        cua_so = self.window()
        cua_so.raise_()
        cua_so.activateWindow()
        QApplication.alert(cua_so)
        moi = None
        try:
            moi = hop_nhap(self, "MPLIS báo trùng số phát hành",
                           f'<b>{html.escape(mo_ta[:1].upper() + mo_ta[1:])}</b><br>Số đang dùng: '
                           f'<span style="color:{CHU_LOI};text-decoration:line-through">{html.escape(so)}</span>',
                           "Số phát hành mới", goi_y="Bỏ qua thì dòng này được ghi là Cần kiểm tra, tool chạy tiếp dòng sau.",
                           nut_dong_y="Dùng số mới", nut_bo_qua="Bỏ qua dòng này", hop_le=so_phat_hanh_hop_le,
                           bao_sai="Số phát hành gồm 2 chữ cái và 8 chữ số, ví dụ AA 12345678.")
            moi = chuan_ma_phat_hanh(moi) if moi and so_phat_hanh_hop_le(moi) else None  # số sai dạng không bao giờ được gửi đi
        finally:  # luôn trả lời, kể cả khi hộp lỗi: luồng chạy đang chờ
            self.worker.tra_loi(moi or "")

    def _dung(self) -> None:
        (self.kiem if self.dang_lam == "kiem" else self.worker).stop()
        self.dung.setEnabled(False)
        self.dung.setText("Đang dừng…")

    def _su_kien(self, khoa: str, st: str, note: str, ma: str) -> None:
        k = khoa.removeprefix(THUE)
        if k not in self.hang:
            if st == "Lỗi":
                self.loi_chung = che_so_trong_chu(note)
            return
        if st == "Bỏ qua":  # Runner không làm hồ sơ này: hiện trạng thái thật đã lưu, không phải "Bỏ qua"
            st, note, ma = self._tu_store(k) or ("Chờ", note, ma)
        elif khoa != k:
            note = f"Chuyển thuế: {note}" if note else "Chuyển thuế"
        if st != "Đang chạy":
            self.p.ket_qua[k] = (st, note, ma)
            self.da_xong[k] = st
            if self.p.che_do_chay == "thu":
                for ds, dung in ((self.dat_thu, st == "Chạy thử"), (self.loi_thu, st == "Lỗi"), (self.co_san, st == "Đã có sẵn")):
                    (ds.add if dung else ds.discard)(k)
                self.loi_that.discard(k)
            elif self.p.che_do_chay == "that":
                (self.loi_that.add if st == "Lỗi" else self.loi_that.discard)(k)
        self._dat_ket_qua(self.hang[k], st, note, ma)
        self.bang.resizeRowToContents(self.hang[k])
        n, xong = len(self.chay_keys), len(self.da_xong)
        self.p.tien_do = (min(xong + 1, n), n)
        self._dat_tien_do(xong, n)
        if st != "Đang chạy":
            self._ap_loc()

    def _xong(self) -> None:
        p = self.p
        if self.da_xong:
            tom_tat = " · ".join(f"{n} {st}" for st, n in Counter(self.da_xong.values()).most_common())
            p.store.ghi_lo(str(self.file), TEN_CHE_DO[p.che_do_chay], len(self.chay_keys), tom_tat, self.chay_keys, loai=self.ma,
                           nguoi_xu_ly=self._tai_khoan(), **self._thong_tin_lo())
        if self.worker.het_phien:
            p.dang_nhap = CAN_DANG_NHAP
        self._het_chay()
        self.tich &= self._mac_dinh()  # giữ lựa chọn của người dùng, bỏ hồ sơ không còn việc gì
        self._ve_ket_qua()  # dừng giữa chừng hay lỗi chung: hồ sơ chưa chạy tới trở lại trạng thái đã lưu, không kẹt ở "Đang chờ"
        self._ve_tich()
        self.doi()
        if not self.window().isActiveWindow():
            QApplication.alert(self.window())
        if self.loi_chung:
            hop_thong_bao(self, "Dừng do lỗi chung", self.loi_chung, "loi")

    def _thong_tin_lo(self) -> dict[str, str]:
        """Thông tin thêm ghi vào Lịch sử để mở lại đúng hồ sơ."""
        return {}

    def _het_chay(self) -> None:
        self.p.dang_chay, self.p.che_do_chay, self.p.tien_do, self.dang_lam = False, None, None, ""

    # ----- Kiểm trên MPLIS (chỉ đọc) -----
    def kiem_mplis(self) -> None:
        if not (self.lo and self.lo.dong) or self._ly_do_khoa():
            return
        dich = file_kiem(self.lo.file)
        if not co_the_ghi(dich):  # biết ngay, khỏi tra MPLIS cả lượt rồi mới hỏng ở bước ghi
            hop_thong_bao(self, "Không ghi được file kết quả", f"Hãy đóng file {dich.name} trong Excel rồi bấm lại.", "canh_bao")
            return
        if dich.exists() and dich != self.lo.file and not hop_xac_nhan(
                self, f"Ghi đè {dich.name}?", "File đã kiểm lần trước sẽ bị thay; chỗ bạn sửa tay trong file đó sẽ mất.",
                [("File", str(dich))], "Ghi đè", nut_huy="Thôi"):
            return
        self.kiem = KiemWorker(self.lo, self.p.store, self.p.tao_port)
        self.kiem.tien_do.connect(self._kiem_tien_do)
        self.kiem.xong.connect(self._kiem_xong)
        self.kiem.loi.connect(lambda chu: hop_thong_bao(self, "Không kiểm được trên MPLIS", chu, "loi"))
        self.kiem.finished.connect(self._kiem_het)
        self._vao_chay("kiem", len(self.lo.dong))
        self.doi()
        self.kiem.start()

    def _kiem_tien_do(self, i: int, n: int) -> None:
        self._dat_tien_do(i, n)
        self.p.tien_do = (i, n)

    def _kiem_xong(self, duong_dan: str, dem: dict) -> None:
        f = Path(duong_dan)
        tom = f"{dem.get('khớp', 0)} khớp · {dem.get('đã sửa', 0)} đã sửa · {dem.get('cần xem', 0)} cần xem"
        if dem.get("đã chạy"):
            tom += f" · {dem['đã chạy']} đã chạy"
        if dem.get("bị chặn"):
            tom += f" · {dem['bị chặn']} bị chặn"
        if hop_xac_nhan(self, "Đã kiểm trên MPLIS", tom, [("File", f.name)], "Nạp file đã kiểm", nut_huy="Mở thư mục"):
            self._het_chay()  # luồng kiểm đã ghi xong file, chỉ còn chờ kết thúc
            self.mo_file(f, sheet=self.lo.cfg.sheet if self.lo else None)
        else:
            _mo(f.parent)

    def _kiem_het(self) -> None:
        if self.kiem.het_phien:
            self.p.dang_nhap = CAN_DANG_NHAP
        if self.dang_lam == "kiem":
            self._het_chay()
        self._cap_nhat_nut()
        self.doi()

    def xuat(self) -> None:
        """Ghi `<file>_ket_qua.xlsx` cạnh file gốc."""
        if not self.file or self.p.dang_chay:
            return
        try:
            d = self._ghi_ket_qua()
        except PermissionError:
            hop_thong_bao(self, "Không ghi được", "Hãy đóng file kết quả trong Excel rồi bấm lại.", "canh_bao")
            return
        if hop_xac_nhan(self, "Đã xuất kết quả", str(d), [], "Mở thư mục"):
            _mo(d.parent)

    def _ghi_ket_qua(self) -> Path:
        b = self.bang
        phu = {d.excel_row: d.cac_dong[1:] for d in self.lo.dong} if self.lo else {}  # dòng tiếp theo của hồ sơ nhiều thửa
        dong = [KetQuaDong(r, b.item(i, COT_MA).text(), b.item(i, COT_TRANG_THAI).text(), b.item(i, COT_GHI_CHU).data(KHOA))
                for i, d in enumerate(self.dong_bang) for r in (int(d.dong), *phu.get(int(d.dong), ()))]
        return ghi_ket_qua(self.file, self.cfg.so_dong_tieu_de, dong, sheet=self.lo.cfg.sheet if self.lo else self.cfg.sheet)


class ManLuong(ManHinh):
    """Một loại hồ sơ, một file tại một thời điểm."""
    TIEU_DE = "Tiếp nhận hồ sơ"

    def __init__(self, p: Phien, di_toi: Callable[[int], None]):
        super().__init__(p, di_toi)
        from .tab_lien_ke import TabLienKe  # tab_lien_ke kế thừa TabLuong ở file này
        self.tabs = {ma: TabLienKe(p, self._doi) if ma == "lien_ke" else TabLuong(p, ma, self._doi) for ma in THU_TU}
        self.trang = QStackedWidget()
        for t in self.tabs.values():
            t.nham_tab, t.chon_loai = self._nham_tab, self._chon_loai
            self.trang.addWidget(t)
        self.goc.addWidget(self.trang, 1)

    def mo_tab(self, ma: str) -> TabLuong:
        """Đổi loại hồ sơ. Loại đang mở file thì bỏ file đó ra."""
        t = self.tabs[ma]
        if not self.p.dang_chay:
            for khac in self.tabs.values():
                if khac is not t and khac.file:
                    khac.dat_lai()
            self.trang.setCurrentWidget(t)
        return t

    def _chon_loai(self, ma: str) -> None:
        cu = self.trang.currentWidget()
        cu.the_loai[cu.ma].setChecked(True)  # mỗi loại có hàng thẻ riêng, luôn tích thẻ của chính nó
        t = self.mo_tab(ma)
        t.the_loai[ma].setFocus()

    def _nham_tab(self, tu: TabLuong, f: Path) -> bool:
        """File không đúng mẫu loại đang chọn mà đúng mẫu loại khác: hỏi đổi loại. True = đã hỏi, không báo lỗi file nữa."""
        ma = next((m for m, t in self.tabs.items() if t is not tu and t.khop(f)), None)
        if ma is None:
            return False
        ten = self.tabs[ma].cfg.ten
        if hop_xac_nhan(tu, f"File này là mẫu {ten}", f"{f.name} đúng mẫu {ten}, không phải mẫu {tu.cfg.ten}.", [],
                        f"Mở ở {ten}", nut_huy="Thôi"):
            tu.bao_file.hide()
            self.mo_tab(ma).mo_file(f)
        return True

    def _doi(self) -> None:
        self.hien()  # một loại chạy thì khoá nút của mọi loại
        self.doi.emit()

    def hien(self) -> None:
        for t in self.tabs.values():
            if t.cfg and t._dung_duoc():
                t.hien()
