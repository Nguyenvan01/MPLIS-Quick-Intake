"""Tab "Nhà ở liền kề": luồng cũ (mẫu Vinhomes) trong khung của TabLuong. Thả file → bảng hồ sơ (lỗi ngay trong bảng) →
Chạy thử / Chạy thật. Đọc file bằng Phien.nap (nap_lo), chạy bằng Worker (Runner) như các màn Lô mới → Kết quả trước đây."""
from __future__ import annotations

import shutil
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import BadZipFile

from openpyxl.utils.exceptions import InvalidFileException
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QCompleter, QFileDialog, QHBoxLayout, QLabel, QMenu, QWidget

from ..core.batch import nap_lo_luong, xuat_ket_qua
from ..core.runner import RunOptions
from ..core.state import TrangThai
from ..domain.gom_ho_so import CheDoGom
from ..infra.config import assets_dir
from ..infra.excel_in import read_phieu, ten_sheet
from ..infra.excel_luong import cot_theo_tieu_de
from ..infra.logging import che_so_trong_chu
from .giao_dien import (NEN_XU_LY_TAY, VIEN_XU_LY_TAY, TRANG_THAI, NutPhu, The, bo_dau, hop_thong_bao,
                        hop_xac_nhan, nhan_icon, ten_ho_so, tep_trong_ghi_chu)
from .man_luong import COT_GHI_CHU, COT_MA, GHI_XONG_TAY, TabLuong
from .screens import CAN_XU_LY, KHOA, TACH_TEN, TEN_BANG, TRANG_THAI_THEO_ENUM, HopAnhXa, Phien, _mo
from .worker import LuongWorker, Worker

# hồ sơ ở các trạng thái này Runner bỏ qua: không tính vào số "sẽ Lưu" khi xác nhận chạy thật
BO_QUA = (TrangThai.CAN_KIEM_TRA, TrangThai.THANH_CONG, TrangThai.DA_CO_SAN, TrangThai.DA_CHUYEN_NGUOI_KHAC)

THUE = "thue|"  # khóa trạng thái lần 2 (Chuyển thuế) = THUE + khóa hồ sơ lần 1

TEN_CHE_DO = {CheDoGom.MOI_DONG: "mỗi dòng một hồ sơ", CheDoGom.THEO_MA_DAU_VAO: "gộp theo Mã đầu vào"}


def doc_che_do(gt: str) -> CheDoGom:
    try:
        return CheDoGom(gt)
    except ValueError:  # settings.json sửa tay sai giá trị
        return CheDoGom.MOI_DONG


def _dai(chu: QLabel, *nut: QWidget) -> The:
    hang = QHBoxLayout()
    hang.setSpacing(12)
    hang.addWidget(nhan_icon("canh_bao", TRANG_THAI["Cần kiểm tra"][0], 20))
    hang.addWidget(chu, 1)
    for b in nut:
        hang.addWidget(b)
    d = The(hang, dem=4, bong=False, nen=NEN_XU_LY_TAY, vien=VIEN_XU_LY_TAY)
    d.hide()
    return d


class TabLienKe(TabLuong):
    CO_KIEM = False
    NHAN_CAN_BO = "Người xử lý tác vụ tiếp theo"

    def __init__(self, p: Phien, doi: Callable[[], None]):
        super().__init__(p, "lien_ke", doi)
        if not self.cfg:  # lien_ke.toml người dùng sửa hỏng: TabLuong đã báo trên tab
            return
        self.dai_anh_xa_chu = QLabel()
        nut = NutPhu("Ánh xạ…")
        nut.clicked.connect(self.anh_xa)
        self.dai_anh_xa = _dai(self.dai_anh_xa_chu, nut)
        self.dai_chay_lai_chu = QLabel()
        bo = NutPhu("Bỏ")
        bo.setToolTip("Lần chạy tới chạy cả lô")
        bo.clicked.connect(self.bo_chay_lai)
        self.dai_chay_lai = _dai(self.dai_chay_lai_chu, bo)
        lay = self.layout()
        lay.insertWidget(lay.indexOf(self.the_lap), self.dai_anh_xa)
        lay.insertWidget(lay.indexOf(self.the_lap), self.dai_chay_lai)
        self.can_bo.lineEdit().setPlaceholderText("Để trống thì lấy theo cột Cán bộ trong Excel")
        self.nut_thue = NutPhu("Chuyển thuế")
        self.nut_thue.setAccessibleDescription("Lần 2: lập và điền phiếu chuyển thuế cho các hồ sơ đã chạy thật xong; hỏi xác nhận trước")
        self.nut_thue.clicked.connect(self.chuyen_thue)
        hang = lay.itemAt(lay.count() - 1).layout()  # hàng nút cuối do TabLuong dựng
        hang.insertWidget(hang.indexOf(self.nut_thu), self.nut_thue)
        self._nap_can_bo()
        self._cap_nhat_nut()

    # ----- chỗ thay của TabLuong -----
    def _dung_duoc(self) -> bool:
        return True

    def _nut_trong(self) -> QWidget:
        self.nut_mau = self._tao_nut_mau()
        self.nut_mau.setToolTip("File Excel đủ các cột tool đọc, kèm 1 dòng ví dụ; rê chuột vào tên cột để xem ghi chú")
        return self.nut_mau

    def _ly_do_khoa(self) -> str:
        p = self.p
        if p.dang_chay:
            return "Tool đang chạy, chờ xong rồi chạy"
        if not (p.lo and p.lo.ho_so):
            return "Chọn file đọc được trước"
        loi = [v for v in p.lo.van_de if v.muc == "loi"]
        if loi:
            chi_anh_xa = all(v.ma == "BR-05" and "chưa ánh xạ" in v.noi_dung for v in loi)
            return f"Lô còn {len(loi)} lỗi chặn. " + ("Bấm Ánh xạ… để chọn giá trị MPLIS" if chi_anh_xa else "Sửa trong Excel rồi thả lại file")
        if not p.settings.cho_chay_khi_canh_bao and p.lo.van_de:
            return "Lô còn cảnh báo và Cài đặt đang không cho chạy khi có cảnh báo"
        return ""

    def hien(self) -> None:
        self._nap_can_bo()
        self._cap_nhat_nut()

    def _cap_nhat_nut(self) -> None:
        super()._cap_nhat_nut()
        if hasattr(self, "nut_thue"):
            p = self.p
            ly_do = ("Tool đang chạy, chờ xong rồi chạy" if p.dang_chay else "Chọn file đọc được trước" if not (p.lo and p.lo.ho_so)
                     else "" if self.tich & set(self.hang) else "Chưa chọn dòng nào: tích ô ở cột Dòng")
            self.nut_thue.setEnabled(not ly_do)
            self.nut_thue.setToolTip(ly_do or "Lập phiếu chuyển thuế cho các dòng đã tích (hồ sơ đã chạy thật xong), theo nhóm cột Thuế")

    def _hien_nut_chay(self, hien: bool) -> None:
        super()._hien_nut_chay(hien)
        if hasattr(self, "nut_thue"):
            self.nut_thue.setVisible(hien)

    def _mac_dinh(self) -> set[str]:
        """Vừa "Chạy lại" thì tích đúng các hồ sơ đã đặt lại; không thì hồ sơ chưa chạy hoặc Lỗi lần trước."""
        p = self.p
        if p.can_chay is not None:
            return {h.key for h in p.can_chay}
        return {h.key for h in (p.lo.ho_so if p.lo else []) if p.store.get(h.key).trang_thai in (TrangThai.CHO, TrangThai.LOI)}

    # ----- người xử lý -----
    def _tai_khoan(self) -> str:
        return self.can_bo.currentText().split(TACH_TEN)[0].strip()  # chỉ tài khoản; họ tên chỉ để dễ tìm

    def _nap_can_bo(self) -> None:
        hien_tai = self.can_bo.currentText()
        self.can_bo.clear()
        danh_ba = self.p.settings.danh_ba_can_bo
        gan_day = self.p.settings.ds_can_bo  # dùng gần đây lên đầu, sau đó toàn bộ danh sách lấy từ MPLIS
        ds = gan_day + sorted((u for u in danh_ba if u not in gan_day), key=lambda u: bo_dau(danh_ba[u] or u))
        self.can_bo.addItems([f"{u}{TACH_TEN}{danh_ba[u]}" if danh_ba.get(u) else u for u in ds])
        goi_y = QCompleter(self.can_bo.model(), self.can_bo)
        goi_y.setFilterMode(Qt.MatchFlag.MatchContains)
        goi_y.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.can_bo.setCompleter(goi_y)
        self.can_bo.setCurrentText(hien_tai)

    # ----- file -----
    def _tai_mau(self) -> None:
        f, _ = QFileDialog.getSaveFileName(self, "Lưu file mẫu", str(Path.home() / "Downloads" / "phieu_chuyen_mau.xlsx"), "Excel (*.xlsx)")
        if not f:
            return
        try:
            shutil.copyfile(assets_dir() / "mau" / "phieu_chuyen_mau.xlsx", f)
        except PermissionError:
            hop_thong_bao(self, "Không lưu được", "Hãy đóng file đó trong Excel rồi lưu lại.", "canh_bao")
            return
        hop_thong_bao(self, "Đã lưu file mẫu", f"{f}\n\nThay dòng ví dụ (tờ 999) bằng dữ liệu thật, mỗi hồ sơ một dòng, "
                                               "rồi thả file này vào tab Nhà ở liền kề.")

    def mo_file(self, f: Path, sheet: str | None = None, che_do: CheDoGom | None = None) -> None:
        p = self.p
        if p.dang_chay:  # đổi file giữa lúc chạy làm lịch sử ghi nhầm tên lô và mất kết quả
            return
        try:
            ds = ten_sheet(f)
        except (OSError, BadZipFile, InvalidFileException, KeyError) as e:
            self._khong_doc_duoc(f, str(e))
            return
        tu_chon = next((x for x in ds if bo_dau(x).startswith("phieu chuyen")), ds[0])
        cu = next((x for x in p.store.ds_lo() if x["file"] == str(f)), None)  # ds_lo: mới nhất trước
        if sheet is None:  # file đã chạy: cùng sheet và chế độ gộp thì khoá hồ sơ khớp với trạng thái đã lưu
            sheet = cu["sheet"] if cu and cu["sheet"] in ds else tu_chon
        if che_do is None:
            che_do = doc_che_do(cu["che_do_gom"] if cu and cu["che_do_gom"] else p.settings.che_do_gom)
        p.file, p.sheet, p.che_do = f, sheet, che_do
        p.can_bo = self._tai_khoan()
        p.can_chay, p.da_reset = None, False
        self.dai_chay_lai.hide()
        p.nap()
        self.tich = self._mac_dinh()
        p.ket_qua = {}
        for hs in p.lo.ho_so:
            bg = p.store.get(hs.key)
            if bg.so_lan:
                p.ket_qua[hs.key] = (TRANG_THAI_THEO_ENUM.get(bg.trang_thai, bg.trang_thai.value), bg.ghi_chu, bg.ma_ho_so)
            bt = p.store.get(THUE + hs.key)  # lần 2 đã chạy: hiện kết quả Chuyển thuế
            if bt.so_lan:
                p.ket_qua[hs.key] = (TRANG_THAI_THEO_ENUM.get(bt.trang_thai, bt.trang_thai.value), f"Chuyển thuế: {bt.ghi_chu}",
                                     bt.ma_ho_so or bg.ma_ho_so)
        self.chip_chon = "Tất cả"
        self.nut_xuat.setVisible(bool(p.ket_qua))
        self.hien_lo()
        chung = [che_so_trong_chu(v.noi_dung) for v in p.lo.van_de if v.excel_row == 0 and v.muc == "loi"]
        if chung and not (self.nham_tab and self.nham_tab(self, f)):
            hop_thong_bao(self, "File chưa dùng được", "\n".join(chung), "loi")
        trung = [v for v in p.lo.van_de if v.ma == "BR-03" and v.muc == "canh_bao"]
        if trung:  # tờ + thửa là duy nhất: báo ngay những dòng đã bị loại khỏi lô
            hop_thong_bao(self, f"Đã loại {len(trung)} dòng trùng tờ/thửa",
                          "\n".join(f"dòng {v.excel_row}: {v.noi_dung}" for v in trung)
                          + "\n\nCác dòng này không được nhập. Kiểm tra lại file Excel nếu cần.", "canh_bao")

    def khop(self, f: Path) -> bool:
        try:
            ds = ten_sheet(f)
            read_phieu(f, next((x for x in ds if bo_dau(x).startswith("phieu chuyen")), ds[0]))
        except Exception:  # noqa: BLE001 — không đọc được theo mẫu liền kề là không khớp
            return False
        return True

    def _khong_doc_duoc(self, f: Path, ly_do: str) -> None:
        p = self.p
        p.file, p.lo, p.ket_qua, p.can_chay = None, None, {}, None
        self.trang_file.setCurrentIndex(1)
        self.ten_file.setText(f.name)
        self.nhan_file.dat("Không đọc được", "Lỗi")
        self.phu_file.setText(ly_do[:120] + ("…" if len(ly_do) > 120 else ""))
        self.phu_file.setToolTip(ly_do)
        self.hang, self.tich = {}, set()
        self.bang.setRowCount(0)
        self.dai_anh_xa.hide()
        self.nut_xuat.hide()
        self.tom_tat.setText("")
        self._lam_chip()
        self._cap_nhat_nut()

    def hien_lo(self) -> None:
        """Dựng khung file, bảng, dải ánh xạ, tóm tắt từ p.lo và p.ket_qua."""
        p, lo = self.p, self.p.lo
        thieu = p.dm.chua_anh_xa(lo.ho_so)
        loi_dong: dict[int, list[str]] = {}  # vấn đề theo dòng Excel, trừ "chưa ánh xạ" (MPLIS chỉ gắn dòng đầu; ghi riêng từng hồ sơ bên dưới)
        for v in lo.van_de:
            if not (v.ma == "BR-05" and "chưa ánh xạ" in v.noi_dung):
                loi_dong.setdefault(v.excel_row, []).append(f"{'Lỗi' if v.muc == 'loi' else 'Cảnh báo'} {v.ma}: {v.noi_dung}")
        dong_loi = {v.excel_row for v in lo.van_de if v.muc == "loi" and not (v.ma == "BR-05" and "chưa ánh xạ" in v.noi_dung)}
        thuoc = {r for hs in lo.ho_so for r in hs.excel_rows}
        dong: list[tuple[int, str, str, str, str, str, str]] = []
        for hs in lo.ho_so:
            vd = [x for r in hs.excel_rows for x in loi_dong.get(r, [])]
            chua = [f"{TEN_BANG.get(b, b)} '{gv}'" for (b, gv), ds in thieu.items() if set(ds) & set(hs.excel_rows)]
            if chua:
                vd.append("Lỗi BR-05: chưa ánh xạ danh mục MPLIS: " + ", ".join(chua))
            kq = p.ket_qua.get(hs.key)
            loi = bool(dong_loi & set(hs.excel_rows) or chua)
            st = "Lỗi" if loi else kq[0] if kq else "Chờ"
            note = "; ".join(vd) if loi or not kq else kq[1]
            ten = f"Tờ {hs.dau.thua.so_to}, thửa {hs.dau.thua.so_thua}" + (f" · {hs.dau.ten_chu}" if hs.dau.ten_chu else "")
            dong.append((hs.excel_rows[0], ", ".join(map(str, hs.excel_rows)), ten, st, kq[2] if kq else "", note, hs.key))
        dong += [(r, str(r), "Dòng bị chặn", "Lỗi", "", "; ".join(loi_dong[r]), "") for r in sorted(loi_dong) if r and r not in thuoc]
        dong.sort(key=lambda x: x[0])
        self.hang = {}
        self.bang.setRowCount(len(dong))
        for i, (_r, so_dong, ten, st, ma, note, key) in enumerate(dong):
            self._dat_lk(i, so_dong, ten, st, ma, note, key)
            if key:
                self.hang[key] = i
        self.bang.resizeRowsToContents()
        so_chan = sum(1 for x in dong if not x[6])
        so_loi = sum(v.muc == "loi" for v in lo.van_de)
        so_cb = len(lo.van_de) - so_loi
        chung = [che_so_trong_chu(v.noi_dung) for v in lo.van_de if v.excel_row == 0 and v.muc == "loi"]
        cb_file = [che_so_trong_chu(v.noi_dung) for v in lo.van_de if v.excel_row == 0 and v.muc != "loi"]
        self.trang_file.setCurrentIndex(1)
        self.ten_file.setText(p.file.name)
        self.nhan_file.dat(*(("File chưa dùng được", "Lỗi") if chung else (f"{so_loi} lỗi chặn", "Lỗi") if so_loi
                             else (f"{so_cb} cảnh báo", "Cần kiểm tra") if so_cb else ("Đọc được",)))
        self.phu_file.setText(" · ".join(x for x in (f"Sheet {p.sheet}" if p.sheet else "", TEN_CHE_DO[p.che_do].capitalize(),
                                                      f"{len(lo.doc.rows) if lo.doc else 0} dòng dữ liệu", f"{len(lo.ho_so)} hồ sơ") if x))
        self.phu_file.setToolTip("Đổi chế độ gộp mặc định ở Cài đặt")
        self.dai_anh_xa_chu.setText(f"{len(thieu)} giá trị trong Excel chưa ánh xạ danh mục MPLIS. Hồ sơ dùng các giá trị này chưa chạy được.")
        self.dai_anh_xa.setVisible(bool(thieu))
        self._lam_chip()
        self._cap_nhat_nut()
        ly_do = self._ly_do_khoa()
        self.tom_tat.setText(" · ".join([f"{len(lo.ho_so)} hồ sơ"] + ([f"{so_chan} dòng bị chặn"] if so_chan else [])
                                        + ([f"{len(cb_file)} cảnh báo cả file (rê chuột để xem)"] if cb_file else []) + chung
                                        + ([ly_do] if ly_do and not chung else [])))
        self.tom_tat.setToolTip("\n".join(cb_file))

    def _dat_lk(self, i: int, so_dong: str, ten: str, st: str, ma: str, note: str, key: str) -> None:
        self._dat(i, 0, "", st, ma, note, key)
        self.bang.item(i, 0).setText(so_dong)
        o = self.bang.item(i, 1)
        o.setText(ten)
        o.setData(KHOA, key)

    def anh_xa(self) -> None:
        if self.p.dang_chay or not self.p.lo:
            return
        h = HopAnhXa(self.p, self)
        h.exec()
        h.deleteLater()
        self.hien_lo()

    # ----- chạy -----
    def bat_dau(self, that: bool = False) -> None:
        p, s = self.p, self.p.settings
        if p.dang_chay:
            hop_thong_bao(self, "Đang chạy", "Tool đang chạy một lô khác. Chờ xong rồi chạy.", "canh_bao")
            return
        if self._ly_do_khoa():
            return
        tk = self._tai_khoan()
        if tk != p.can_bo:  # người xử lý chỉ vào hồ sơ lúc nạp lô (ô Cán bộ trống trong Excel): đổi thì nạp lại
            chon = None if p.can_chay is None else {h.key for h in p.can_chay}
            p.can_bo = tk
            p.nap()
            if chon is not None:
                p.can_chay = [h for h in p.lo.ho_so if h.key in chon]
            self.hien_lo()
            if self._ly_do_khoa():
                return
        ho_so = [hs for hs in p.lo.ho_so if hs.key in self.tich]
        if not ho_so:
            return
        if tk:
            s.ds_can_bo = [tk] + [x for x in s.ds_can_bo if x != tk]
            s.save()
        con = [hs for hs in ho_so if p.store.get(hs.key).trang_thai not in BO_QUA]
        if that and not hop_xac_nhan(self, f"Chạy thật {len(con)} hồ sơ?", f"Tool sẽ Lưu {len(con)} hồ sơ lên MPLIS. Hồ sơ đã lưu không xóa được từ tool.",
                                     [("File", p.file.name), ("Hệ thống", urlsplit(s.mplis_url).netloc), ("Tài khoản", s.username or "Chưa khai"),
                                      ("Người xử lý tiếp theo", p.can_bo or "Theo Excel"),
                                      ("Tra trùng", "Bật" if s.tim_trung_truoc or p.da_reset else "Tắt")],
                                     f"Chạy thật {len(con)} hồ sơ", kieu="chay_that"):
            return
        self.chay_keys = [hs.key for hs in ho_so]
        opts = RunOptions(dry_run=not that, tai_khoan=s.username, tim_trung_truoc=s.tim_trung_truoc or p.da_reset)  # đã đặt lại thì buộc tra trùng
        self.worker = Worker(ho_so, p.store, p.tao_port, opts)
        self.worker.event.connect(self._su_kien)
        self.worker.hoi_so.connect(self._hoi_so)
        self.worker.danh_ba.connect(self._luu_danh_ba)
        self.worker.finished.connect(self._xong)
        self._khoa_khi_chay(that, len(ho_so))
        self.worker.start()

    def chuyen_thue(self) -> None:
        """Lần 2: hồ sơ đã chạy thật Thành công ở lần 1 → mở lại, lập và điền phiếu chuyển thuế theo nhóm cột Thuế
        (config/luong/lien_ke.toml). Cột tìm theo tiêu đề từ "Mã đầu vào" sang phải."""
        p, s = self.p, self.p.settings
        if p.dang_chay or not (p.lo and p.file):
            return
        chon = [hs for hs in p.lo.ho_so if hs.key in self.tich]
        if not chon:
            return
        cfg = self.cfg
        try:
            cfg = replace(cfg, sheet=p.sheet or "", cot=cot_theo_tieu_de(p.file, p.sheet or "", cfg.so_dong_tieu_de, cfg.cot))
            lo = nap_lo_luong(p.file, cfg)
        except Exception as e:  # noqa: BLE001 — file đang mở trong Excel, sheet đổi tên…
            hop_thong_bao(self, "Không đọc được nhóm cột Thuế", str(e)[:300], "loi")
            return
        chung = [che_so_trong_chu(v.noi_dung) for v in lo.van_de if v.excel_row == 0 and v.muc == "loi"]
        if chung:
            can = ", ".join(c["tieu_de"] for c in cfg.cot.values() if c.get("tieu_de"))
            hop_thong_bao(self, "File chưa có đủ nhóm cột Thuế", f"Cần các cột tiêu đề (dòng {cfg.so_dong_tieu_de}) theo đúng thứ tự, "
                          f"bắt đầu từ cột Mã đầu vào:\n{can}\n\n" + "\n".join(chung[:5]), "loi")
            return
        dong = {d.excel_row: d for d in lo.dong}
        loi = {}
        for v in lo.van_de:
            if v.muc == "loi":
                loi.setdefault(v.excel_row, []).append(v.noi_dung)
        viec, bo = [], []
        for hs in chon:
            bg, r = p.store.get(hs.key), hs.excel_rows[0]
            if bg.trang_thai is not TrangThai.THANH_CONG:
                bo.append(f"Dòng {r}: lần 1 chưa chạy thật xong")
            elif not (bg.duong_dan and bg.ma_ho_so):
                bo.append(f"Dòng {r}: tool không có địa chỉ hồ sơ (đánh dấu xong bằng tay): lập phiếu tay trên MPLIS")
            elif len(hs.excel_rows) > 1:
                bo.append(f"Dòng {', '.join(map(str, hs.excel_rows))}: hồ sơ gộp nhiều dòng: lập phiếu tay trên MPLIS")
            elif r not in dong:
                bo.append(f"Dòng {r}: " + ("; ".join(loi.get(r, [])) or "nhóm cột Thuế trống"))
            else:
                viec.append((replace(dong[r], key=THUE + hs.key), bg.duong_dan, bg.ma_ho_so))
        ds_bo = "\n".join(che_so_trong_chu(x) for x in bo[:8]) + (f"\n… và {len(bo) - 8} dòng khác" if len(bo) > 8 else "")
        if not viec:
            hop_thong_bao(self, "Không có hồ sơ để chuyển thuế", ds_bo, "canh_bao")
            return
        if not hop_xac_nhan(self, f"Chuyển thuế {len(viec)} hồ sơ?",
                            "Tool mở lại từng hồ sơ đã tạo ở lần 1, lập phiếu chuyển thuế, điền theo nhóm cột Thuế rồi bấm Cập nhật "
                            "phiếu chuyển. Không Trình ký, không Chuyển." + (f"\n\nBỏ qua {len(bo)} dòng:\n{ds_bo}" if bo else ""),
                            [("File", p.file.name), ("Hệ thống", urlsplit(s.mplis_url).netloc), ("Tài khoản", s.username or "Chưa khai")],
                            f"Chuyển thuế {len(viec)} hồ sơ", kieu="chay_that"):
            return
        self.chay_keys = [d.key[len(THUE):] for d, _, _ in viec]
        self.worker = LuongWorker(cfg, [d for d, _, _ in viec], p.store, p.tao_port, dry_run=False, can_bo="", co_san=viec)
        self.worker.event.connect(self._su_kien)
        self.worker.hoi_so.connect(self._hoi_so)
        self.worker.finished.connect(self._xong)
        self._khoa_khi_chay(True, len(viec))
        self.worker.start()

    def _luu_danh_ba(self, ds: dict) -> None:
        self.p.settings.danh_ba_can_bo.update(ds)
        self.p.settings.save()

    def _su_kien(self, k: str, st: str, note: str, ma: str) -> None:
        if k.startswith(THUE):  # sự kiện lần 2: hiện trên dòng hồ sơ lần 1
            if st == "Bỏ qua":
                st = TRANG_THAI_THEO_ENUM.get(self.p.store.get(k).trang_thai, st)
            k, note = k[len(THUE):], f"Chuyển thuế: {note}" if note else "Chuyển thuế"
        if st == "Bỏ qua" and k in self.p.ket_qua:  # Runner không làm lại hồ sơ này: giữ trạng thái thật (Thành công, Cần kiểm tra…)
            st, note, ma = self.p.ket_qua[k][0], self.p.ket_qua[k][1], ma or self.p.ket_qua[k][2]
        if st != "Đang chạy" and k in self.hang:
            self.p.ket_qua[k] = (st, note, ma)
        super()._su_kien(k, st, note, ma)

    def _xong(self) -> None:
        p = self.p
        che_do = "Chạy thật" if p.che_do_chay == "that" else "Chạy thử"
        tom_tat = " · ".join(f"{n} {st}" for st, n in Counter(p.ket_qua[k][0] for k in self.chay_keys if k in self.da_xong).most_common())
        p.store.ghi_lo(str(p.file), che_do, len(self.chay_keys), tom_tat, self.chay_keys, che_do_gom=p.che_do.value, sheet=p.sheet or "")
        if p.che_do_chay == "that":  # chạy thử chỉ để soát: danh sách chạy lại giữ cho lần chạy thật
            p.can_chay, p.da_reset = None, False
            self.dai_chay_lai.hide()
        self.hien_lo()  # dừng giữa chừng hay lỗi chung: dòng chưa chạy tới trở lại trạng thái đã lưu, không kẹt ở "Chờ"
        if not self.window().isActiveWindow():
            QApplication.alert(self.window())
        super()._xong()

    def xuat(self) -> None:
        p = self.p
        if not (p.lo and p.ket_qua):
            return
        try:
            d = xuat_ket_qua(p.lo, p.ket_qua)
        except PermissionError:
            hop_thong_bao(self, "Không ghi được", "Hãy đóng file kết quả trong Excel rồi bấm lại.", "canh_bao")
            return
        if hop_xac_nhan(self, "Đã xuất kết quả", str(d), [], "Mở thư mục"):
            _mo(d.parent)

    # ----- menu chuột phải, chạy lại -----
    def _menu(self, vi_tri) -> None:
        t, p = self.bang, self.p
        r = t.rowAt(vi_tri.y())
        if r < 0:
            return
        if not t.item(r, 0).isSelected():
            t.selectRow(r)
        khoa, ma = t.item(r, 1).data(KHOA), t.item(r, COT_MA).text()
        anh, trace = tep_trong_ghi_chu(t.item(r, COT_GHI_CHU).data(KHOA) or "")
        chon = [t.item(i.row(), 1).data(KHOA) for i in t.selectionModel().selectedRows() if not t.isRowHidden(i.row())]
        lai = [k for k in chon if k and p.ket_qua.get(k, ("",))[0] in CAN_XU_LY]
        m = QMenu(self)
        chep = QGuiApplication.clipboard().setText
        m.addAction("Chép mã hồ sơ", lambda: chep(ma)).setEnabled(ma != "—")
        m.addAction("Chép Tờ/thửa", lambda: chep(ten_ho_so(khoa))).setEnabled(bool(khoa))
        m.addAction("Mở ảnh form", lambda: _mo(anh)).setEnabled(bool(anh))
        m.addAction("Mở bản ghi thao tác", lambda: _mo(trace)).setEnabled(bool(trace))
        m.addSeparator()
        m.addAction(f"Chạy lại {len(lai)} hồ sơ đã chọn", lambda: self.chay_lai(lai)).setEnabled(bool(lai) and not p.dang_chay)
        self._them_danh_dau(m, chon)
        m.exec(t.viewport().mapToGlobal(vi_tri))

    def _da_danh_dau(self, keys: list[str]) -> None:
        for k in keys:
            self.p.ket_qua[k] = ("Thành công", GHI_XONG_TAY, self.p.store.get(k).ma_ho_so)
        self.hien_lo()

    def chay_lai(self, keys: list[str]) -> None:
        """Đặt lại các hồ sơ Lỗi/Cần kiểm tra đã chọn để lần bấm chạy tới chỉ chạy chúng, có tra trùng trước."""
        p = self.p
        if p.dang_chay:  # reset store giữa lúc đang chạy làm hỏng trạng thái chống tạo trùng
            hop_thong_bao(self, "Đang chạy", "Tool đang chạy. Chờ xong rồi chạy lại.", "canh_bao")
            return
        loi = [k for k in keys if p.ket_qua.get(k, ("",))[0] in CAN_XU_LY]
        # DANG_TAO có thể đã tạo trên MPLIS: giữ nguyên trạng thái để Runner bắt buộc tra trùng, không xoá về CHO
        dang_tao = [k for k in loi if p.store.get(k).trang_thai is TrangThai.DANG_TAO]
        chon = [k for k in loi if not p.store.get(k).ma_ho_so and k not in dang_tao]  # có mã: tra trùng gặp chính nó, che mất phần dở
        if len(chon) + len(dang_tao) < len(loi):
            hop_thong_bao(self, "Chạy lại", f"{len(loi) - len(chon) - len(dang_tao)} hồ sơ đã có mã trên MPLIS, không làm lại từ đầu được. "
                                            "Hãy xử lý tiếp các hồ sơ này trên MPLIS.", "canh_bao")
        if not loi:
            hop_thong_bao(self, "Chạy lại", 'Chọn ít nhất một dòng "Lỗi" hoặc "Cần kiểm tra".')
        tat_ca = chon + dang_tao
        if not tat_ca:
            return
        if not hop_xac_nhan(self, "Chạy lại", f"Đặt lại {len(tat_ca)} hồ sơ đã chọn? Lần bấm Chạy tới chỉ chạy các hồ sơ này, "
                                              "tool tra trùng trên MPLIS trước.", [], f"Đặt lại {len(tat_ca)} hồ sơ"):
            return
        for k in chon:
            p.store.reset(k)
        for k in tat_ca:
            p.ket_qua.pop(k, None)
        p.can_chay, p.da_reset = [hs for hs in p.lo.ho_so if hs.key in tat_ca], True
        self.tich = self._mac_dinh()
        self.hien_lo()
        self.dai_chay_lai_chu.setText(f"Lần chạy tới chỉ chạy lại {len(p.can_chay)} hồ sơ")
        self.dai_chay_lai.show()

    def bo_chay_lai(self) -> None:
        self.p.can_chay = None  # da_reset giữ tới hết lượt chạy kế tiếp: hồ sơ đã đặt lại vẫn được tra trùng
        self.dai_chay_lai.hide()
        self.tich = self._mac_dinh()
        self._ve_tich()
