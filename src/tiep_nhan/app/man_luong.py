"""Màn "Tiếp nhận hồ sơ": 3 tab Nhà ở liền kề / Chung cư / Đất nông nghiệp. Chung cư và Đất nông nghiệp chạy theo
config/luong/<mã>.toml: chọn file Excel, xem lỗi từng dòng, chạy thử (điền phần tiếp nhận, không Lưu) hoặc chạy thật tới
"Cập nhật phiếu chuyển". Nhà ở liền kề (luồng cũ, mẫu Vinhomes) ở app/tab_lien_ke.py."""
from __future__ import annotations

import html
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QMenu, QProgressBar, QStackedWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..core.batch import LoLuong, nap_lo_luong
from ..core.state import TrangThai
from ..domain.chuan_hoa import chuan_ma_phat_hanh, so_phat_hanh_hop_le
from ..domain.luong import THU_TU, CauHinhLuong
from ..infra.config import config_file, doc_luong
from ..infra.excel_kiem import co_the_ghi, file_kiem
from ..infra.excel_luong import ghi_file_mau
from ..infra.excel_out import KetQuaDong, ghi_ket_qua
from ..infra.logging import che_so_trong_chu
from .giao_dien import (CHU, CHU_LOI, NEN_KEO, NHAN, VIEN_KEO, ChipLoc, DelegateTrangThai, NhanTrangThai, NutChinh, NutChu, NutPhu,
                        O_TimKiem, The, bo_dau, dat_thuoc_tinh, dat_tien_do, hang_nut, hop_nhap, hop_thong_bao, hop_xac_nhan, mau_nhan, nhan_icon, ve_icon)
from .screens import (KHOA, TRANG_THAI_THEO_ENUM, ManHinh, Phien, _bang, _chu_phu, _ghi_chu_the, _mo, _nhom_phan, _o_ma, _o_ghi_chu, _o_nhan,
                      _trang_thai_trong, _xoa_hang)
from .worker import KiemWorker, LuongWorker

COT_TRANG_THAI, COT_MA, COT_GHI_CHU = 2, 3, 4
THU_TU_CHIP = ("Lỗi", "Cần kiểm tra", "Chờ", "Đang chạy", "Chạy thử", "Thành công", "Bỏ qua")  # chip lọc: việc cần làm lên trước


GHI_XONG_TAY = "Người dùng đánh dấu đã xong (làm tay trên MPLIS)"

class TabLuong(QWidget):
    CO_KIEM = True  # nút Kiểm trên MPLIS
    NHAN_CAN_BO = "Người nhận bước Thụ lý (Chuyển phân công)"

    def __init__(self, p: Phien, ma: str, doi: Callable[[], None]):
        super().__init__()
        self.p, self.ma, self.doi = p, ma, doi
        self.lo: LoLuong | None = None
        self.worker: LuongWorker | None = None
        self.kiem: KiemWorker | None = None
        self.hang: dict[str, int] = {}
        self.tich: set[str] = set()  # khoá các dòng đang tích để chạy
        self.nham_tab: Callable[[TabLuong, Path], bool] | None = None  # ManLuong gán: file đúng mẫu tab khác thì hỏi chuyển
        self.chay_keys: list[str] = []
        self.da_xong: set[str] = set()
        self.loi_chung = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(12)
        try:
            self.cfg: CauHinhLuong | None = CauHinhLuong.tu_dict(ma, doc_luong(ma))
        except Exception as e:  # noqa: BLE001 — cấu hình người dùng sửa hỏng thì báo ngay trên tab
            self.cfg = None
            lay.addWidget(_ghi_chu_the("loi", f"Không đọc được config/luong/{ma}.toml: {e}"))
            lay.addStretch(1)
            return
        self.setAcceptDrops(True)
        self.nut_cfg = nut_cfg = NutChu("Mở file cấu hình", ve_icon("thu_muc", NHAN))
        nut_cfg.setToolTip(str(config_file(f"luong/{ma}.toml")))
        nut_cfg.clicked.connect(lambda: _mo(config_file(f"luong/{ma}.toml")))
        if not self._dung_duoc():
            lay.addWidget(The(_trang_thai_trong("dong_ho", f"Luồng {self.cfg.ten} chưa có các bước nên chưa chạy được.", nut_cfg)), 1)
        ten = self.cfg.ten.lower()

        # 1. Khung file: kéo thả hoặc chọn
        self.nut_file = NutChinh("Chọn file Excel…")
        self.nut_khac = NutPhu("Chọn file khác…")
        self.nut_kiem = NutPhu("Kiểm trên MPLIS")
        self.nut_kiem.setToolTip("Chỉ đọc MPLIS: sửa lệch nhỏ theo MPLIS, đánh dấu lệch lớn, ghi file <tên>_da_kiem.xlsx cạnh file gốc")
        self.nut_kiem.clicked.connect(self.kiem_mplis)
        for b in (self.nut_file, self.nut_khac):
            b.clicked.connect(self._chon)
        chua = QWidget()
        h = QHBoxLayout(chua)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(14)
        h.addWidget(nhan_icon("excel", NHAN, 32))
        keo = QLabel(f"Kéo thả file Excel {ten} (.xlsx) vào đây")
        keo.setObjectName("tieuDeThe")
        h.addWidget(keo)
        h.addWidget(_chu_phu("hoặc"))
        h.addWidget(self.nut_file)
        h.addStretch(1)
        h.addWidget(self._nut_trong())
        co = QWidget()
        h = QHBoxLayout(co)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(14)
        h.addWidget(nhan_icon("excel", NHAN, 32))
        cot = QVBoxLayout()
        cot.setSpacing(0)
        self.ten_file = QLabel("Chưa chọn file")
        self.ten_file.setObjectName("tieuDeThe")
        self.nhan_file = NhanTrangThai("Đọc được")
        hang = QHBoxLayout()
        hang.setSpacing(10)
        hang.addWidget(self.ten_file)
        hang.addWidget(self.nhan_file)
        hang.addStretch(1)
        self.phu_file = _chu_phu()
        cot.addLayout(hang)
        cot.addWidget(self.phu_file)
        h.addLayout(cot, 1)
        h.addWidget(self.nut_kiem)
        self.nut_kiem.setVisible(self.CO_KIEM)
        h.addWidget(self.nut_khac)
        self.trang_file = QStackedWidget()
        self.trang_file.addWidget(chua)
        self.trang_file.addWidget(co)
        self.trang_file.setFixedHeight(48)
        self.vung = The(self.trang_file, dem=14, nen=NEN_KEO, vien=VIEN_KEO, day=2, dut=True)

        # 2. Thiết lập chạy
        self.can_bo = QComboBox()
        self.can_bo.setEditable(True)
        # sau Chuyển phân công, tài khoản đăng nhập phải là người Thụ lý mới mở lại được hồ sơ để làm tiếp
        self.can_bo.addItems([x for x in dict.fromkeys([p.settings.username, str(self.cfg.hang_so.get("can_bo", "")), *p.settings.ds_can_bo]) if x])
        luoi = QHBoxLayout()
        luoi.addLayout(_o_nhan(self.NHAN_CAN_BO, self.can_bo), 2)
        luoi.addStretch(3)
        self.the_lap = The(luoi, dem=14)

        # 3. Tiến độ (chỉ hiện khi đang chạy)
        self.tien_do = QProgressBar()
        self.tien_do.setFormat("%v/%m dòng")
        self.tien_do.setAccessibleName("Tiến độ chạy")
        self.tien_do.hide()

        # 4. Lọc + bảng
        self.hang_chip = QHBoxLayout()
        self.hang_chip.setSpacing(8)
        self.nhom_chip = QButtonGroup(self)
        self.chips: dict[str, ChipLoc] = {}
        self.chip_chon = "Tất cả"
        self.tim = O_TimKiem("Dòng, căn hộ, tờ/thửa, họ tên, mã hồ sơ")
        self.tim.setMaximumWidth(300)
        self.tim.textChanged.connect(lambda _t: self._ap_loc())
        self.chon_tat_ca = QCheckBox("Chọn tất cả")
        self.chon_tat_ca.clicked.connect(self._tich_het)
        self.chon_loi = NutChu("Chỉ chọn dòng lỗi")
        self.chon_loi.setToolTip("Tích các dòng Lỗi và Cần kiểm tra để chạy lại / chạy tiếp; bỏ tích các dòng khác")
        self.chon_loi.clicked.connect(self._tich_loi)
        self.dem_chon = _chu_phu()
        loc = QHBoxLayout()
        loc.setSpacing(12)
        for x in (self.chon_tat_ca, self.chon_loi, self.dem_chon):
            loc.addWidget(x)
        loc.addSpacing(8)
        loc.addLayout(self.hang_chip)
        loc.addStretch(1)
        loc.addWidget(self.tim)
        self.bang = _bang("Dòng", "Hồ sơ", "Trạng thái", "Mã hồ sơ", "Ghi chú")
        self.bang.setWordWrap(True)
        self.bang.setItemDelegateForColumn(COT_TRANG_THAI, DelegateTrangThai(self.bang))
        self.bang.horizontalHeader().sectionResized.connect(lambda *_: self.bang.resizeRowsToContents())
        self.bang.itemChanged.connect(self._doi_tich)
        self.bang.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.bang.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.bang.customContextMenuRequested.connect(self._menu)
        self.rong = _trang_thai_trong("excel", f"Chưa có dữ liệu. Chọn hoặc kéo thả file Excel {ten} ở khung trên.")
        self.rong_loc = _chu_phu("Không có dòng nào khớp bộ lọc.")
        self.rong_loc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.trang_bang = QStackedWidget()
        for w in (self.rong, self.bang, self.rong_loc):
            self.trang_bang.addWidget(w)
        self.the_bang = The(loc, self.trang_bang, dem=12)

        # 5. Hàng nút
        self.nut_thu = NutPhu("Chạy thử")
        self.nut_thu.setAccessibleDescription("Điền phần tiếp nhận rồi dừng, không Lưu lên MPLIS")
        self.nut_thu.clicked.connect(lambda: self.bat_dau(that=False))
        self.nut_that = NutChinh("Chạy thật")
        self.nut_that.dat_chay_that(True)
        self.nut_that.setAccessibleDescription("Lưu hồ sơ lên MPLIS; hỏi xác nhận trước")
        self.nut_that.clicked.connect(lambda: self.bat_dau(that=True))
        self.dung = NutPhu("Dừng sau dòng này")
        self.dung.hide()
        self.dung.clicked.connect(self._dung)
        self.nut_xuat = NutPhu("Xuất Excel kết quả", ve_icon("tai_xuong", NHAN))
        self.nut_xuat.hide()
        self.nut_xuat.clicked.connect(self.xuat)
        self.tom_tat = _chu_phu("", xuong_dong=True)
        self.tom_tat.setTextFormat(Qt.TextFormat.PlainText)  # lỗi cấp file hiện nguyên văn, kể cả khi có dấu <

        if self._dung_duoc():
            lay.addWidget(self.vung)
            lay.addWidget(self.the_lap)
            lay.addWidget(self.tien_do)
            lay.addWidget(self.the_bang, 1)
            hang_nut(lay, self.nut_xuat, self.dung, self.nut_thu, self.nut_that, trai=(self.tom_tat,))
            lay.itemAt(lay.count() - 1).layout().setStretchFactor(self.tom_tat, 1)  # tóm tắt dài chiếm chỗ trống, không xuống dòng sớm
        else:
            for w in (self.vung, self.the_lap, self.tien_do, self.the_bang, self.nut_thu, self.nut_that, self.dung, self.nut_xuat, self.tom_tat):
                w.setParent(self)
                w.hide()
        self._lam_chip()
        self._cap_nhat_nut()

    def hien(self) -> None:
        self._cap_nhat_nut()

    # ----- chỗ lớp con thay -----
    def _dung_duoc(self) -> bool:
        return self.cfg.san_sang

    def _nut_trong(self) -> QWidget:
        """Nút bên phải khung file khi chưa có file."""
        w = QWidget()
        if self.cfg.san_sang:
            self.nut_mau = self._tao_nut_mau()
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(8)
            h.addWidget(self.nut_mau)
            h.addWidget(self.nut_cfg)
        return w

    def _tao_nut_mau(self) -> NutChu:
        b = NutChu("Tải file mẫu", ve_icon("tai_xuong", NHAN))
        b.setToolTip("File Excel đúng các cột tool đọc; rê chuột vào tên cột để xem ví dụ")
        b.clicked.connect(self._tai_mau)
        return b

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
                                               f"ví dụ; cột ghi \"Bắt buộc\" không được để trống. Xong thì thả file này vào tab {cfg.ten}.")

    def _ly_do_khoa(self) -> str:
        """Lý do chưa chạy được (hiện ở tooltip hai nút chạy); rỗng = chạy được."""
        if self.p.dang_chay:
            return "Tool đang chạy, chờ xong rồi chạy"
        return "" if self.lo and self.lo.dong else "Chọn file có dòng chạy được trước"

    def _hien_nut_chay(self, hien: bool) -> None:
        self.nut_thu.setVisible(hien)
        self.nut_that.setVisible(hien)

    def _khoa_khi_chay(self, that: bool, n: int) -> None:
        """Giao diện đầu một lượt chạy: khoá mọi tab (p.dang_chay), hiện Dừng và thanh tiến độ."""
        self.p.dang_chay, self.p.tien_do = True, (0, n)  # chặn đóng cửa sổ và chặn chạy song song ở tab khác
        self.p.che_do_chay = "that" if that else "thu"
        self.loi_chung = ""
        self.da_xong = set()
        for k in self.chay_keys:
            self.bang.item(self.hang[k], COT_TRANG_THAI).setText("Chờ")
        self._lam_chip()
        self._hien_nut_chay(False)
        self.nut_xuat.hide()
        self.dung.show()
        self.dung.setEnabled(True)
        dat_thuoc_tinh(self.tien_do, "cheDo", "that" if that else "thu")
        self.tien_do.setRange(0, n)
        self.tien_do.setValue(0)
        self.tien_do.show()
        self.doi()

    # ----- kéo thả -----
    def _hop_le(self, e) -> list[Path]:
        return [Path(u.toLocalFile()) for u in e.mimeData().urls() if u.toLocalFile().lower().endswith((".xlsx", ".xlsm"))]

    def dragEnterEvent(self, e) -> None:
        if self._dung_duoc() and not self.p.dang_chay and self._hop_le(e):
            e.acceptProposedAction()
            self.vung.dat(vien=CHU, dut=False)

    def dragLeaveEvent(self, e) -> None:
        self.vung.dat(vien=VIEN_KEO, dut=True)

    def dropEvent(self, e) -> None:
        self.vung.dat(vien=VIEN_KEO, dut=True)
        if (f := self._hop_le(e)) and not self.p.dang_chay:
            self.mo_file(f[0])

    # ----- lọc -----
    def _trang_thai_dong(self) -> list[str]:
        return [self.bang.item(i, COT_TRANG_THAI).text() for i in range(self.bang.rowCount())]

    def _lam_chip(self) -> None:
        _xoa_hang(self.hang_chip)
        for b in self.nhom_chip.buttons():
            self.nhom_chip.removeButton(b)
        dem = Counter(self._trang_thai_dong())
        ds = [("Tất cả", self.bang.rowCount(), None)] + [(st, dem[st], mau_nhan(st)[2]) for st in THU_TU_CHIP if dem[st]]
        ds += [(st, n, mau_nhan(st)[2]) for st, n in dem.items() if st not in THU_TU_CHIP]
        self.chips = {}
        for ten, so, cham in ds:
            b = ChipLoc(ten, so, cham)
            b.clicked.connect(lambda _c=False, t=ten: self._chon_chip(t))
            self.nhom_chip.addButton(b)
            self.hang_chip.addWidget(b)
            self.chips[ten] = b
        if self.chip_chon not in self.chips:
            self.chip_chon = "Tất cả"
        self.chips[self.chip_chon].setChecked(True)
        self._ap_loc()

    def _chon_chip(self, ten: str) -> None:
        self.chip_chon = ten
        self._ap_loc()

    def _ap_loc(self) -> None:
        tu = bo_dau(self.tim.text().strip().lower())
        hien = 0
        for i in range(self.bang.rowCount()):
            st = self.bang.item(i, COT_TRANG_THAI).text()
            chu = " ".join(self.bang.item(i, c).text() for c in (0, 1, COT_MA)) + " " + str(self.bang.item(i, COT_GHI_CHU).data(KHOA) or "")
            ok = (self.chip_chon in ("Tất cả", st)) and (not tu or tu in bo_dau(chu.lower()))
            self.bang.setRowHidden(i, not ok)
            hien += ok
        self.trang_bang.setCurrentWidget(self.rong if not self.bang.rowCount() else self.bang if hien else self.rong_loc)
        co = self.bang.rowCount() > 0
        for x in (self.tim, self.chon_tat_ca, self.chon_loi, self.dem_chon):
            x.setVisible(co)
        for b in self.chips.values():
            b.setVisible(co)

    # ----- file -----
    def _chon(self) -> None:
        if self.p.dang_chay:  # đổi file giữa lúc chạy là thay lô giữa chừng
            return
        cu = QSettings("NhapPhieuMPLIS", "giao_dien")
        f, _ = QFileDialog.getOpenFileName(self, f"Chọn file Excel — {self.cfg.ten}", str(cu.value("thu_muc_mo", "")), "Excel (*.xlsx *.xlsm)")
        if f:
            cu.setValue("thu_muc_mo", str(Path(f).parent))
            self.mo_file(Path(f))

    def mo_file(self, f: Path) -> None:
        self.lo = lo = nap_lo_luong(f, self.cfg)
        self.tich = self._mac_dinh()
        self.ten_file.setText(f.name)
        self.trang_file.setCurrentIndex(1)
        self.nut_xuat.hide()
        loi_dong: dict[int, list[str]] = {}
        for v in lo.van_de:
            loi_dong.setdefault(v.excel_row, []).append(f"{'Lỗi' if v.muc == 'loi' else 'Cảnh báo'} {v.ma}: {v.noi_dung}")
        tot = {d.excel_row for d in lo.dong}
        dong = [(d.excel_row, d.key, d.mo_ta) for d in lo.dong] + [(r, "", f"Dòng {r}") for r in sorted(loi_dong) if r and r not in tot]
        dong.sort()
        self.hang = {}
        self.bang.setRowCount(len(dong))
        for i, (r, key, mo_ta) in enumerate(dong):
            bg = self.p.store.get(key) if key else None
            st = "Lỗi" if not key else TRANG_THAI_THEO_ENUM.get(bg.trang_thai, "Chờ")
            note = "; ".join(loi_dong.get(r, [])) or (bg.ghi_chu if bg and bg.trang_thai is not TrangThai.CHO else "")
            self._dat(i, r, mo_ta, st, bg.ma_ho_so if bg else "", note, key)
            if key:
                self.hang[key] = i
        self.bang.resizeRowsToContents()
        so_loi = sum(1 for r in loi_dong if r and r not in tot)
        chung = [che_so_trong_chu(x) for x in loi_dong.get(0, [])]
        self.tom_tat.setText(" · ".join([f"{len(lo.dong)} dòng chạy được", f"{so_loi} dòng bị chặn"] + chung))
        self.nhan_file.dat(*(("File chưa dùng được", "Lỗi") if chung else (f"{so_loi} dòng bị chặn", "Cần kiểm tra") if so_loi else ("Đọc được",)))
        self.phu_file.setText(" · ".join(x for x in (f"Sheet {self.cfg.sheet}" if self.cfg.sheet else "", f"{len(dong)} dòng dữ liệu",
                                                      f"{len(lo.dong)} chạy được") if x))
        self.chip_chon = "Tất cả"
        self._lam_chip()
        if chung and not (self.nham_tab and self.nham_tab(self, f)):
            hop_thong_bao(self, "File chưa dùng được", "\n".join(chung), "loi")
        self._cap_nhat_nut()

    def khop(self, f: Path) -> bool:
        """File đúng mẫu của tab này (đọc được tiêu đề, không lỗi cấp file)."""
        return bool(self.cfg and self._dung_duoc()) and not any(v.excel_row == 0 and v.muc == "loi" for v in nap_lo_luong(f, self.cfg).van_de)

    def _dat(self, i: int, r: int, mo_ta: str, st: str, ma: str, note: str, key: str = "") -> None:
        o = QTableWidgetItem(str(r))
        if key:  # dòng bị chặn (không khoá) không có ô tích
            o.setData(KHOA, key)
            o.setCheckState(Qt.CheckState.Checked if key in self.tich else Qt.CheckState.Unchecked)
        self.bang.setItem(i, 0, o)
        bo = f"Dòng {r}"
        self.bang.setItem(i, 1, QTableWidgetItem(mo_ta.removeprefix(bo).removeprefix(" · ") or "Dòng bị chặn"))
        self.bang.setItem(i, COT_TRANG_THAI, QTableWidgetItem(st))
        self.bang.setItem(i, COT_MA, _o_ma(ma))
        self.bang.setItem(i, COT_GHI_CHU, _o_ghi_chu(che_so_trong_chu(note)))

    # ----- menu chuột phải: đánh dấu dòng đã làm tay xong trên MPLIS -----
    def _menu(self, vi_tri) -> None:
        t = self.bang
        r = t.rowAt(vi_tri.y())
        if r < 0:
            return
        if not t.item(r, 0).isSelected():
            t.selectRow(r)
        m = QMenu(self)
        self._them_danh_dau(m, [t.item(i.row(), 0).data(KHOA) for i in t.selectionModel().selectedRows() if not t.isRowHidden(i.row())])
        m.exec(t.viewport().mapToGlobal(vi_tri))

    def _them_danh_dau(self, m: QMenu, keys: list[str]) -> None:
        xong = [k for k in keys if k and not self.p.store.get(k).trang_thai.ket_thuc]
        m.addAction(f"Đánh dấu {len(xong)} dòng đã xong (đã làm tay trên MPLIS)",
                    lambda: self.danh_dau_xong(xong)).setEnabled(bool(xong) and not self.p.dang_chay)

    def danh_dau_xong(self, keys: list[str]) -> None:
        """Dòng người dùng đã làm tay xong trên MPLIS: ghi Thành công để tool không chạy lại và thôi báo lỗi cũ."""
        p = self.p
        if p.dang_chay or not keys or not hop_xac_nhan(
                self, f"Đánh dấu {len(keys)} dòng đã xong?", "Chỉ làm khi đã hoàn tất các hồ sơ này trên MPLIS. "
                "Tool sẽ không chạy lại và không báo lỗi cũ cho các dòng này nữa.", [], "Đánh dấu đã xong"):
            return
        for k in keys:
            p.store.mark(k, TrangThai.THANH_CONG, GHI_XONG_TAY)
            self.tich.discard(k)
        self._da_danh_dau(keys)

    def _da_danh_dau(self, keys: list[str]) -> None:
        for k in keys:
            if k in self.hang:
                self.bang.item(self.hang[k], COT_TRANG_THAI).setText("Thành công")
                self.bang.setItem(self.hang[k], COT_GHI_CHU, _o_ghi_chu(GHI_XONG_TAY))
        self._ve_tich()
        self._lam_chip()

    # ----- tích chọn dòng để chạy -----
    def _mac_dinh(self) -> set[str]:
        """Dòng tích sẵn: chưa chạy hoặc Lỗi lần trước (Runner chạy lại được). Dòng đã xong, đã Lưu dở thì không tích."""
        return {d.key for d in (self.lo.dong if self.lo else []) if self.p.store.get(d.key).trang_thai in (TrangThai.CHO, TrangThai.LOI)}

    def _ve_tich(self) -> None:
        for k, i in self.hang.items():
            self.bang.item(i, 0).setCheckState(Qt.CheckState.Checked if k in self.tich else Qt.CheckState.Unchecked)
        self._cap_nhat_nut()

    def _doi_tich(self, o: QTableWidgetItem) -> None:
        k = o.data(KHOA) if o.column() == 0 else None
        if k:
            (self.tich.add if o.checkState() == Qt.CheckState.Checked else self.tich.discard)(k)
            self._cap_nhat_nut()

    def _tich_het(self, on: bool) -> None:
        self.tich = set(self.hang) if on else set()
        self._ve_tich()

    def _tich_loi(self) -> None:
        self.tich = {k for k, i in self.hang.items() if self.bang.item(i, COT_TRANG_THAI).text() in ("Lỗi", "Cần kiểm tra")}
        self._ve_tich()

    # ----- chạy -----
    def _cap_nhat_nut(self) -> None:
        ly_do = self._ly_do_khoa()
        n, tong = len(self.tich & set(self.hang)), len(self.hang)
        chay = ly_do or ("" if n else "Chưa chọn dòng nào: tích ô ở cột Dòng")
        self.nut_file.setEnabled(not self.p.dang_chay)
        self.nut_khac.setEnabled(not self.p.dang_chay)
        self.nut_kiem.setEnabled(not ly_do)
        for b in (self.nut_thu, self.nut_that):
            b.setEnabled(not chay)
            b.setToolTip(chay)
        self.dem_chon.setText(f"Đã chọn {n}/{tong}")
        self.chon_tat_ca.setCheckState(Qt.CheckState.Checked if n and n == tong else Qt.CheckState.PartiallyChecked if n
                                       else Qt.CheckState.Unchecked)
        self.chon_loi.setEnabled(any(self.bang.item(i, COT_TRANG_THAI).text() in ("Lỗi", "Cần kiểm tra") for i in self.hang.values()))

    def bat_dau(self, that: bool = False) -> None:
        if self.p.dang_chay:
            hop_thong_bao(self, "Đang chạy", "Tool đang chạy một lô khác. Chờ xong rồi chạy.", "canh_bao")
            return
        dong = [d for d in self.lo.dong if d.key in self.tich]
        if not dong:
            return
        can_bo = self.can_bo.currentText().strip()
        s = self.p.settings
        tk = s.username.strip()
        if that and tk and can_bo.split("—")[0].strip().lower() != tk.lower():
            hop_thong_bao(self, "Người nhận Thụ lý khác tài khoản đăng nhập",
                          f"Tool đăng nhập MPLIS bằng {tk} nhưng sẽ chuyển Thụ lý cho {can_bo or '(trống)'}. Sau khi chuyển, {tk} không "
                          "còn quyền mở hồ sơ để làm tiếp (MPLIS báo \"Hồ sơ không tồn tại hoặc bạn không có quyền\").\n\n"
                          f"Chọn {tk} ở ô Người nhận bước Thụ lý, hoặc đăng nhập bằng tài khoản Thụ lý trong Cài đặt.", "canh_bao")
            return
        # dòng CHO/LOI: tạo mới; dòng đã Lưu mà dừng giữa chừng: chạy tiếp từ bước dở; dòng đã xong: Runner bỏ qua
        trang_thai = [self.p.store.get(d.key).trang_thai for d in dong]
        con = sum(1 for t in trang_thai if t in (TrangThai.CHO, TrangThai.LOI))
        tiep = sum(1 for t in trang_thai if t not in (TrangThai.CHO, TrangThai.LOI) and not t.ket_thuc)
        if that and not hop_xac_nhan(self, f"Chạy thật {con + tiep} dòng {self.cfg.ten}?",
                                     "Tool sẽ Lưu hồ sơ lên MPLIS và làm tiếp tới Cập nhật phiếu chuyển. Hồ sơ đã lưu không xóa được từ tool."
                                     + (f"\n\n{tiep} dòng đã Lưu sẽ chạy tiếp từ bước dở, không tạo hồ sơ mới. Kiểm tra các hồ sơ này "
                                        "trên MPLIS trước khi chạy." if tiep else ""),
                                     [("Luồng", self.cfg.ten), ("File", self.lo.file.name), ("Hệ thống", urlsplit(s.mplis_url).netloc),
                                      ("Tài khoản", s.username or "Chưa khai"), ("Người nhận Thụ lý", can_bo or "Chưa chọn")],
                                     f"Chạy thật {con + tiep} dòng", kieu="chay_that"):
            return
        self.worker = LuongWorker(self.cfg, dong, self.p.store, self.p.tao_port, dry_run=not that, can_bo=can_bo)
        self.worker.event.connect(self._su_kien)
        self.worker.hoi_so.connect(self._hoi_so)
        self.worker.finished.connect(self._xong)
        self.chay_keys = [d.key for d in dong]
        self._khoa_khi_chay(that, len(dong))
        self.worker.start()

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
        (self.kiem if self.kiem and self.kiem.isRunning() else self.worker).stop()
        self.dung.setEnabled(False)

    def _su_kien(self, k: str, st: str, note: str, ma: str) -> None:
        if k not in self.hang:
            if st == "Lỗi":
                self.loi_chung = che_so_trong_chu(note)
                self.tom_tat.setText(self.loi_chung)
            return
        if st == "Bỏ qua":  # Runner không làm dòng này: hiện trạng thái thật (Thành công, Cần kiểm tra…), không phải "Bỏ qua"
            st = TRANG_THAI_THEO_ENUM.get(self.p.store.get(k).trang_thai, st)
        i = self.hang[k]
        self.bang.item(i, COT_TRANG_THAI).setText(st)
        if ma:
            self.bang.setItem(i, COT_MA, _o_ma(ma))
        self.bang.setItem(i, COT_GHI_CHU, _o_ghi_chu(che_so_trong_chu(note)))
        self.bang.resizeRowToContents(i)
        if st != "Đang chạy":
            self.da_xong.add(k)
        n, xong = len(self.chay_keys), len(self.da_xong)  # tiến độ chỉ tính dòng của lượt này
        self.p.tien_do = (min(xong + 1, n), n)
        dat_tien_do(self.tien_do, min(xong, self.tien_do.maximum()))
        if st != "Đang chạy":
            self._lam_chip()

    # ----- Kiểm trên MPLIS (chỉ đọc) -----
    def kiem_mplis(self) -> None:
        if self.p.dang_chay or not (self.lo and self.lo.dong):
            return
        dich = file_kiem(self.lo.file)
        if not co_the_ghi(dich):  # biết ngay, khỏi tra MPLIS cả lượt rồi mới hỏng ở bước ghi
            hop_thong_bao(self, "Không ghi được file kết quả", f"Hãy đóng file {dich.name} trong Excel rồi bấm lại.", "canh_bao")
            return
        if dich.exists() and dich != self.lo.file and not hop_xac_nhan(
                self, f"Ghi đè {dich.name}?", "File đã kiểm lần trước sẽ bị thay; chỗ bạn sửa tay trong file đó sẽ mất.",
                [("File", str(dich))], "Ghi đè", kieu="canh_bao", nut_huy="Thôi"):
            return
        self.kiem = KiemWorker(self.lo, self.p.store, self.p.tao_port)
        self.kiem.tien_do.connect(self._kiem_tien_do)
        self.kiem.xong.connect(self._kiem_xong)
        self.kiem.loi.connect(lambda chu: hop_thong_bao(self, "Không kiểm được trên MPLIS", chu, "loi"))
        self.kiem.finished.connect(self._kiem_het)
        self.p.dang_chay = True  # khoá chạy/chọn file ở mọi tab và màn khác trong lúc kiểm
        dat_thuoc_tinh(self.tien_do, "cheDo", "thu")
        self.tien_do.setRange(0, len(self.lo.dong))
        self.tien_do.setValue(0)
        self.tien_do.show()
        self.p.tien_do = (0, len(self.lo.dong))
        self._hien_nut_chay(False)
        self.dung.show()
        self.dung.setEnabled(True)
        self.doi()
        self.kiem.start()

    def _kiem_tien_do(self, i: int, n: int) -> None:
        self.tien_do.setMaximum(n)
        dat_tien_do(self.tien_do, i)
        self.p.tien_do = (i, n)

    def _kiem_xong(self, duong_dan: str, dem: dict) -> None:
        f = Path(duong_dan)
        tom = f"{dem.get('khớp', 0)} khớp · {dem.get('đã sửa', 0)} đã sửa · {dem.get('cần xem', 0)} cần xem"
        if dem.get("đã chạy"):
            tom += f" · {dem['đã chạy']} đã chạy"
        if dem.get("bị chặn"):
            tom += f" · {dem['bị chặn']} bị chặn"
        if hop_xac_nhan(self, "Đã kiểm trên MPLIS", tom, [("File", f.name)], "Nạp file đã kiểm", nut_huy="Mở thư mục"):
            self.mo_file(f)
        else:
            _mo(f.parent)

    def _kiem_het(self) -> None:
        self.p.dang_chay, self.p.tien_do = False, None
        self.tien_do.hide()
        self.dung.hide()
        self._hien_nut_chay(True)
        self.doi()

    def _xong(self) -> None:
        if self.p.che_do_chay == "that":  # chạy thử chỉ để soát: giữ dòng đã tích cho lần chạy thật
            self.tich = self._mac_dinh()
            self._ve_tich()
        self.p.dang_chay, self.p.che_do_chay, self.p.tien_do = False, None, None
        self.dung.hide()
        self.tien_do.hide()
        self._hien_nut_chay(True)
        self.nut_xuat.setVisible(self.bang.rowCount() > 0)
        self._lam_chip()
        dem = Counter(self.bang.item(i, COT_TRANG_THAI).text() for i in range(self.bang.rowCount()))
        xong = "Xong: " + " · ".join(f"{n} {st}" for st, n in dem.most_common())
        self.tom_tat.setText(f"{self.loi_chung} · {xong}" if self.loi_chung else xong)
        self._cap_nhat_nut()
        self.doi()
        if self.loi_chung:
            hop_thong_bao(self, "Dừng do lỗi chung", self.loi_chung, "loi")

    def xuat(self) -> None:
        """Ghi `<file>_ket_qua.xlsx` cạnh file gốc. Không ghi Lịch sử: Lịch sử chỉ giữ lô Nhà ở liền kề."""
        b = self.bang
        dong = [KetQuaDong(int(b.item(i, 0).text()), "" if b.item(i, COT_MA).text() == "—" else b.item(i, COT_MA).text(),
                           b.item(i, COT_TRANG_THAI).text(), che_so_trong_chu(b.item(i, COT_GHI_CHU).data(KHOA)))
                for i in range(b.rowCount())]
        try:
            d = ghi_ket_qua(self.lo.file, self.cfg.so_dong_tieu_de, dong, sheet=self.cfg.sheet)
        except PermissionError:
            hop_thong_bao(self, "Không ghi được", "Hãy đóng file kết quả trong Excel rồi bấm lại.", "canh_bao")
            return
        if hop_xac_nhan(self, "Đã xuất kết quả", str(d), [], "Mở thư mục"):
            _mo(d.parent)


class ManLuong(ManHinh):
    TIEU_DE, MO_TA = "Tiếp nhận hồ sơ", "Chọn loại hồ sơ, thả file Excel vào rồi bấm Chạy thử hoặc Chạy thật."

    def __init__(self, p: Phien, di_toi: Callable[[int], None]):
        super().__init__(p, di_toi)
        from .tab_lien_ke import TabLienKe  # tab_lien_ke kế thừa TabLuong ở file này
        self.tabs = {ma: TabLienKe(p, self._doi) if ma == "lien_ke" else TabLuong(p, ma, self._doi) for ma in THU_TU}
        for t in self.tabs.values():
            t.nham_tab = self._nham_tab
        khung, self.nut_tab = _nhom_phan(*(t.cfg.ten if t.cfg else ma for ma, t in self.tabs.items()))
        self.trang = QStackedWidget()
        for (ma, t), b in zip(self.tabs.items(), self.nut_tab):
            self.trang.addWidget(t)
            b.clicked.connect(lambda _c=False, t=t: self.trang.setCurrentWidget(t))
        hang = QHBoxLayout()
        hang.setContentsMargins(0, 4, 0, 0)
        hang.addWidget(khung)
        hang.addStretch(1)
        self.goc.addLayout(hang)
        self.goc.addWidget(self.trang, 1)

    def mo_tab(self, ma: str) -> TabLuong:
        t = self.tabs[ma]
        self.trang.setCurrentWidget(t)
        self.nut_tab[list(self.tabs).index(ma)].setChecked(True)
        return t

    def _nham_tab(self, tu: TabLuong, f: Path) -> bool:
        """File không đúng mẫu tab đang mở mà đúng mẫu tab khác: hỏi mở ở tab đó. True = đã hỏi, không báo lỗi file nữa."""
        ma = next((m for m, t in self.tabs.items() if t is not tu and t.khop(f)), None)
        if ma is None:
            return False
        ten = self.tabs[ma].cfg.ten
        if hop_xac_nhan(tu, f"File này là mẫu {ten}", f"{f.name} đúng mẫu {ten}, không phải mẫu {tu.cfg.ten}.", [],
                        f"Mở ở tab {ten}", nut_huy="Thôi"):
            self.mo_tab(ma).mo_file(f)
        return True

    def _doi(self) -> None:
        self.hien()  # một tab chạy thì khoá nút chọn file/chạy của mọi tab
        self.doi.emit()

    def hien(self) -> None:
        for t in self.tabs.values():
            if t.cfg:
                t.hien()
