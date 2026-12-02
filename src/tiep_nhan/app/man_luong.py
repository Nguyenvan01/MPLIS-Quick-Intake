"""Màn "Luồng chuyển nhượng": 3 tab Chung cư / Liền kề / Đất nông nghiệp. Mỗi tab một luồng theo config/luong/<mã>.toml:
chọn file Excel, xem lỗi từng dòng, chạy thử (điền phần tiếp nhận, không Lưu) hoặc chạy thật tới "Cập nhật phiếu chuyển".
Luồng cũ (mẫu Vinhomes) vẫn ở các màn Lô mới → Kết quả."""
from __future__ import annotations

import html
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QRadioButton,
                               QStackedWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..core.batch import LoLuong, nap_lo_luong
from ..core.state import TrangThai
from ..domain.chuan_hoa import chuan_ma_phat_hanh, so_phat_hanh_hop_le
from ..domain.luong import THU_TU, CauHinhLuong
from ..infra.config import config_file, doc_luong
from ..infra.excel_kiem import co_the_ghi, file_kiem
from ..infra.excel_out import KetQuaDong, ghi_ket_qua
from ..infra.logging import che_so_trong_chu
from .giao_dien import (CHU, CHU_LOI, NEN_KEO, NHAN, VIEN_KEO, ChipLoc, DelegateTrangThai, NhanTrangThai, NutChinh, NutChu, NutPhu,
                        O_TimKiem, The, bo_dau, dat_thuoc_tinh, dat_tien_do, hang_nut, hop_nhap, hop_thong_bao, hop_xac_nhan, mau_nhan, nhan_icon, ve_icon)
from .screens import (KHOA, LO_MOI, TRANG_THAI_THEO_ENUM, ManHinh, Phien, _bang, _chu_phu, _ghi_chu_the, _mo, _nhom_phan, _o_ma, _o_ghi_chu, _o_nhan,
                      _tieu_de_the, _trang_thai_trong, _xoa_hang)
from .worker import KiemWorker, LuongWorker

COT_TRANG_THAI, COT_MA, COT_GHI_CHU = 2, 3, 4
THU_TU_CHIP = ("Lỗi", "Cần kiểm tra", "Chờ", "Đang chạy", "Chạy thử", "Thành công", "Bỏ qua")  # chip lọc: việc cần làm lên trước


class TabLuong(QWidget):
    def __init__(self, p: Phien, ma: str, doi: Callable[[], None], di_toi: Callable[[int], None] = lambda _i: None):
        super().__init__()
        self.p, self.ma, self.doi = p, ma, doi
        self.lo: LoLuong | None = None
        self.worker: LuongWorker | None = None
        self.kiem: KiemWorker | None = None
        self.hang: dict[str, int] = {}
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
        nut_cfg = NutChu("Mở file cấu hình", ve_icon("thu_muc", NHAN))
        nut_cfg.setToolTip(str(config_file(f"luong/{ma}.toml")))
        nut_cfg.clicked.connect(lambda: _mo(config_file(f"luong/{ma}.toml")))
        if self.cfg.trang_thai == "luong_cu":  # Liền kề: chỉ thẻ dẫn sang luồng cũ; các nút vẫn tạo (ẩn) để mọi tab cùng một kiểu
            self.nut_sang = sang = NutChinh("Mở Lô mới →")
            sang.clicked.connect(lambda: di_toi(LO_MOI))
            lay.addWidget(The(_trang_thai_trong(
                "excel", "Nhà ở liền kề dùng luồng có sẵn ở thanh bên trái:\n"
                         "Lô mới → Kiểm tra dữ liệu → Ánh xạ danh mục → Chạy → Kết quả.", sang)), 1)
        elif not self.cfg.san_sang:
            lay.addWidget(The(_trang_thai_trong("dong_ho", f"Luồng {self.cfg.ten} chưa có các bước nên chưa chạy được.", nut_cfg)), 1)
        ten = self.cfg.ten.lower()

        # 1. Khung file: kéo thả hoặc chọn, giống màn Lô mới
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
        h.addWidget(nut_cfg if self.cfg.san_sang else QWidget())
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
        h.addWidget(self.nut_khac)
        self.trang_file = QStackedWidget()
        self.trang_file.addWidget(chua)
        self.trang_file.addWidget(co)
        self.trang_file.setFixedHeight(48)
        self.vung = The(self.trang_file, dem=14, nen=NEN_KEO, vien=VIEN_KEO, day=2, dut=True)

        # 2. Thiết lập chạy
        self.can_bo = QComboBox()
        self.can_bo.setEditable(True)
        self.can_bo.addItems([x for x in dict.fromkeys([str(self.cfg.hang_so.get("can_bo", "")), *p.settings.ds_can_bo]) if x])
        self.r_thu = QRadioButton("Chạy thử: điền phần tiếp nhận rồi dừng, không Lưu")
        self.r_that = QRadioButton("Chạy thật: Lưu lên MPLIS, làm tới Cập nhật phiếu chuyển")
        self.r_thu.setChecked(True)
        self.r_that.toggled.connect(lambda _c: self._cap_nhat_nut())
        nhom = QButtonGroup(self)
        nhom.addButton(self.r_thu)
        nhom.addButton(self.r_that)
        che_do = QVBoxLayout()
        che_do.setSpacing(6)
        nhan_cd = QLabel("Chế độ")
        nhan_cd.setObjectName("nhanO")
        che_do.addWidget(nhan_cd)
        che_do.addWidget(self.r_thu)
        che_do.addWidget(self.r_that)
        luoi = QGridLayout()
        luoi.setHorizontalSpacing(24)
        luoi.addLayout(_o_nhan("Người nhận bước Thụ lý (Chuyển phân công)", self.can_bo), 0, 0)
        luoi.addLayout(che_do, 0, 1)
        luoi.setColumnStretch(0, 2)
        luoi.setColumnStretch(1, 3)
        self.the_lap = The(_tieu_de_the("Thiết lập chạy"), luoi, dem=16)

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
        loc = QHBoxLayout()
        loc.setSpacing(12)
        loc.addLayout(self.hang_chip)
        loc.addStretch(1)
        loc.addWidget(self.tim)
        self.bang = _bang("Dòng", "Hồ sơ", "Trạng thái", "Mã hồ sơ", "Ghi chú")
        self.bang.setWordWrap(True)
        self.bang.setItemDelegateForColumn(COT_TRANG_THAI, DelegateTrangThai(self.bang))
        self.bang.horizontalHeader().sectionResized.connect(lambda *_: self.bang.resizeRowsToContents())
        self.rong = _trang_thai_trong("excel", f"Chưa có dữ liệu. Chọn hoặc kéo thả file Excel {ten} ở khung trên.")
        self.rong_loc = _chu_phu("Không có dòng nào khớp bộ lọc.")
        self.rong_loc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.trang_bang = QStackedWidget()
        for w in (self.rong, self.bang, self.rong_loc):
            self.trang_bang.addWidget(w)
        self.the_bang = The(loc, self.trang_bang, dem=12)

        # 5. Hàng nút
        self.chay = NutChinh("Bắt đầu")
        self.chay.clicked.connect(self.bat_dau)
        self.dung = NutPhu("Dừng sau dòng này")
        self.dung.hide()
        self.dung.clicked.connect(self._dung)
        self.nut_xuat = NutPhu("Xuất Excel kết quả", ve_icon("tai_xuong", NHAN))
        self.nut_xuat.hide()
        self.nut_xuat.clicked.connect(self.xuat)
        self.tom_tat = _chu_phu("", xuong_dong=True)
        self.tom_tat.setTextFormat(Qt.TextFormat.PlainText)  # lỗi cấp file hiện nguyên văn, kể cả khi có dấu <

        if self.cfg.san_sang:
            lay.addWidget(self.vung)
            lay.addWidget(self.the_lap)
            lay.addWidget(self.tien_do)
            lay.addWidget(self.the_bang, 1)
            hang_nut(lay, self.nut_xuat, self.dung, self.chay, trai=(self.tom_tat,))
            lay.itemAt(lay.count() - 1).layout().setStretchFactor(self.tom_tat, 1)  # tóm tắt dài chiếm chỗ trống, không xuống dòng sớm
        else:
            for w in (self.vung, self.the_lap, self.tien_do, self.the_bang, self.chay, self.dung, self.nut_xuat, self.tom_tat):
                w.setParent(self)
                w.hide()
        self._lam_chip()
        self._cap_nhat_nut()

    # ----- kéo thả -----
    def _hop_le(self, e) -> list[Path]:
        return [Path(u.toLocalFile()) for u in e.mimeData().urls() if u.toLocalFile().lower().endswith((".xlsx", ".xlsm"))]

    def dragEnterEvent(self, e) -> None:
        if self.cfg.san_sang and not self.p.dang_chay and self._hop_le(e):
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
        self.tim.setVisible(co)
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
            self._dat(i, r, mo_ta, st, bg.ma_ho_so if bg else "", note)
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
        if chung:
            hop_thong_bao(self, "File chưa dùng được", "\n".join(chung), "loi")
        self._cap_nhat_nut()

    def _dat(self, i: int, r: int, mo_ta: str, st: str, ma: str, note: str) -> None:
        self.bang.setItem(i, 0, QTableWidgetItem(str(r)))
        bo = f"Dòng {r}"
        self.bang.setItem(i, 1, QTableWidgetItem(mo_ta.removeprefix(bo).removeprefix(" · ") or "Dòng bị chặn"))
        self.bang.setItem(i, COT_TRANG_THAI, QTableWidgetItem(st))
        self.bang.setItem(i, COT_MA, _o_ma(ma))
        self.bang.setItem(i, COT_GHI_CHU, _o_ghi_chu(che_so_trong_chu(note)))

    # ----- chạy -----
    def _cap_nhat_nut(self) -> None:
        ok = bool(self.cfg and self.cfg.san_sang and self.lo and self.lo.dong) and not self.p.dang_chay
        self.nut_file.setEnabled(not self.p.dang_chay)
        self.nut_khac.setEnabled(not self.p.dang_chay)
        self.nut_kiem.setEnabled(ok)
        self.chay.setEnabled(ok)
        self.chay.dat_chay_that(self.r_that.isChecked())
        self.chay.setToolTip("" if ok else "Luồng này chạy ở màn Lô mới" if not self.cfg.san_sang else "Chọn file có dòng chạy được trước")
        self.chay.setText("Bắt đầu chạy thật" if self.r_that.isChecked() else "Bắt đầu chạy thử")

    def bat_dau(self) -> None:
        if self.p.dang_chay:
            hop_thong_bao(self, "Đang chạy", "Tool đang chạy một lô khác. Chờ xong rồi chạy.", "canh_bao")
            return
        that = self.r_that.isChecked()
        dong = self.lo.dong
        can_bo = self.can_bo.currentText().strip()
        s = self.p.settings
        # chỉ dòng CHO/LOI mới được Lưu; dòng đã xong, Cần kiểm tra hay dở dang thì Runner bỏ qua hoặc ghi Cần kiểm tra
        con = sum(1 for d in dong if self.p.store.get(d.key).trang_thai in (TrangThai.CHO, TrangThai.LOI))
        if that and not hop_xac_nhan(self, f"Chạy thật {con} dòng {self.cfg.ten}?",
                                     "Tool sẽ Lưu hồ sơ lên MPLIS và làm tiếp tới Cập nhật phiếu chuyển. Hồ sơ đã lưu không xóa được từ tool.",
                                     [("Luồng", self.cfg.ten), ("File", self.lo.file.name), ("Hệ thống", urlsplit(s.mplis_url).netloc),
                                      ("Tài khoản", s.username or "Chưa khai"), ("Người nhận Thụ lý", can_bo or "Chưa chọn")],
                                     f"Chạy thật {con} dòng", kieu="chay_that"):
            return
        self.worker = LuongWorker(self.cfg, dong, self.p.store, self.p.tao_port, dry_run=not that, can_bo=can_bo)
        self.worker.event.connect(self._su_kien)
        self.worker.hoi_so.connect(self._hoi_so)
        self.worker.finished.connect(self._xong)
        self.p.dang_chay, self.p.tien_do = True, (0, len(dong))  # chặn đóng cửa sổ và chặn chạy song song luồng cũ
        self.p.che_do_chay = "that" if that else "thu"
        self.loi_chung = ""
        self.chay.hide()
        self.nut_xuat.hide()
        self.dung.show()
        self.dung.setEnabled(True)
        dat_thuoc_tinh(self.tien_do, "cheDo", "that" if that else "thu")
        self.tien_do.setRange(0, len(dong))
        self.tien_do.setValue(0)
        self.tien_do.show()
        self.doi()
        self.worker.start()

    def _hoi_so(self, mo_ta: str, so: str) -> None:
        """MPLIS báo trùng số phát hành: hỏi số mới ngay (giống màn Chạy). Bỏ qua thì dòng thành Cần kiểm tra."""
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
        i = self.hang[k]
        self.bang.item(i, COT_TRANG_THAI).setText(st)
        if ma:
            self.bang.setItem(i, COT_MA, _o_ma(ma))
        self.bang.setItem(i, COT_GHI_CHU, _o_ghi_chu(che_so_trong_chu(note)))
        self.bang.resizeRowToContents(i)
        xong = sum(1 for j in self.hang.values() if self.bang.item(j, COT_TRANG_THAI).text() not in ("Chờ", "Đang chạy"))
        self.p.tien_do = (min(xong + 1, len(self.hang)), len(self.hang))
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
        self.chay.hide()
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
        self.chay.show()
        self.doi()

    def _xong(self) -> None:
        self.p.dang_chay, self.p.che_do_chay, self.p.tien_do = False, None, None
        self.dung.hide()
        self.tien_do.hide()
        self.chay.show()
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
        """Ghi `<file>_ket_qua.xlsx` cạnh file gốc. Không ghi Lịch sử: Lịch sử mở lại theo luồng cũ."""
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
    TIEU_DE, MO_TA = "Luồng chuyển nhượng", "Chọn luồng, nạp file Excel, chạy thử để soát phần tiếp nhận rồi chạy thật tới Cập nhật phiếu chuyển."

    def __init__(self, p: Phien, di_toi: Callable[[int], None]):
        super().__init__(p, di_toi)
        self.tabs = {ma: TabLuong(p, ma, self._doi, di_toi) for ma in THU_TU}
        khung, self.nut_tab = _nhom_phan(*(t.cfg.ten if t.cfg else ma for ma, t in self.tabs.items()))
        self.trang = QStackedWidget()
        for (ma, t), b in zip(self.tabs.items(), self.nut_tab):
            self.trang.addWidget(t)
            b.clicked.connect(lambda _c=False, t=t: self.trang.setCurrentWidget(t))
            if t.cfg and t.cfg.trang_thai == "luong_cu":
                b.setToolTip("Chạy ở màn Lô mới (luồng cũ)")
        hang = QHBoxLayout()
        hang.setContentsMargins(0, 4, 0, 0)
        hang.addWidget(khung)
        hang.addStretch(1)
        self.goc.addLayout(hang)
        self.goc.addWidget(self.trang, 1)

    def _doi(self) -> None:
        self.hien()  # một tab chạy thì khoá nút chọn file/chạy của mọi tab
        self.doi.emit()

    def hien(self) -> None:
        for t in self.tabs.values():
            if t.cfg:
                t._cap_nhat_nut()
