"""Loại "Nhà ở liền kề" (mẫu Vinhomes) trong khung bốn bước của TabLuong: đọc file bằng Phien.nap (nap_lo), chạy thử và chạy thật
bằng Worker (Runner). Bước Chuyển thuế đọc nhóm cột Thuế theo config/luong/lien_ke.toml."""
from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path
from zipfile import BadZipFile

from loguru import logger
from openpyxl.utils.exceptions import InvalidFileException
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QMenu, QWidget

from ..core.batch import LoLuong, nap_lo_luong, xuat_ket_qua
from ..core.runner import MOC_SAU_LUU, THU_LY_CHUA_RO, RunOptions, con_lam_tiep, mo_lai_doi_so
from ..core.state import TrangThai
from ..domain.gom_ho_so import CheDoGom
from ..domain.luong import DongLuong, so_chu
from ..domain.models import HoSo
from ..infra.config import assets_dir
from ..infra.excel_in import read_phieu, ten_sheet
from ..infra.excel_luong import cot_theo_tieu_de
from ..infra.logging import che_so_trong_chu
from .giao_dien import NEN_XU_LY_TAY, TRANG_THAI, VIEN_XU_LY_TAY, NutPhu, The, bo_dau, hop_thong_bao, hop_xac_nhan, nhan_icon, ten_ho_so, tep_trong_ghi_chu
from .man_luong import COT_CHU, COT_GHI_CHU, COT_MA, COT_TRANG_THAI, DongBang, TabLuong, _to_thua
from .screens import CAN_XU_LY, KHOA, TEN_BANG, HopAnhXa, Phien, _mo
from .worker import Worker


def doc_che_do(gt: str) -> CheDoGom:
    try:
        return CheDoGom(gt)
    except ValueError:  # settings.json sửa tay sai giá trị
        return CheDoGom.MOI_DONG


def _dai(chu: QLabel, nut: QWidget) -> The:
    chu.setWordWrap(True)
    hang = QHBoxLayout()
    hang.setSpacing(12)
    hang.addWidget(nhan_icon("canh_bao", TRANG_THAI["Cần kiểm tra"][0], 20))
    hang.addWidget(chu, 1)
    hang.addWidget(nut)
    d = The(hang, dem=8, nen=NEN_XU_LY_TAY, vien=VIEN_XU_LY_TAY)
    d.hide()
    return d


def _chua_anh_xa(v) -> bool:
    return v.ma == "BR-05" and "chưa ánh xạ" in v.noi_dung


class TabLienKe(TabLuong):
    CO_KIEM = False

    def __init__(self, p: Phien, doi):
        self.dai_anh_xa_chu, self.dai_chay_lai_chu = QLabel(), QLabel()
        self.lo_thue: LoLuong | None = None  # các dòng có đủ nhóm cột Thuế
        self.loi_cot_thue = ""
        super().__init__(p, "lien_ke", doi)
        if not self.cfg:  # lien_ke.toml người dùng sửa hỏng: TabLuong đã báo trên màn
            return
        self.can_bo.lineEdit().setPlaceholderText("Theo cột Cán bộ trong Excel")

    def _trang_bang_ho_so(self) -> QWidget:
        trang = super()._trang_bang_ho_so()
        nut = NutPhu("Ánh xạ…")
        nut.clicked.connect(self.anh_xa)
        self.dai_anh_xa = _dai(self.dai_anh_xa_chu, nut)
        bo = NutPhu("Bỏ")
        bo.setToolTip("Lượt chạy tới tính cả file")
        bo.clicked.connect(self.bo_chay_lai)
        self.dai_chay_lai = _dai(self.dai_chay_lai_chu, bo)
        self.lay_bang.insertWidget(0, self.dai_anh_xa)
        self.lay_bang.insertWidget(1, self.dai_chay_lai)
        return trang

    # ----- chỗ thay của TabLuong -----
    def _dung_duoc(self) -> bool:
        return True

    def _ly_do_khoa(self) -> str:
        p = self.p
        if ly_do := super()._ly_do_khoa():
            return ly_do
        if p.lo and not p.settings.cho_chay_khi_canh_bao and any(v.muc == "canh_bao" for v in p.lo.van_de):
            return "File còn cảnh báo và Cài đặt đang không cho chạy khi có cảnh báo."
        return ""

    def _mac_dinh(self) -> set[str]:
        """Vừa "Chạy lại" thì tích đúng các hồ sơ đã đặt lại."""
        if self.p.can_chay is not None:
            return {h.key for h in self.p.can_chay} & set(self.hang)
        return super()._mac_dinh()

    def _ho_so(self, k: str) -> HoSo | None:
        return next((h for h in self.p.lo.ho_so if h.key == k), None)

    def _tiep_duoc(self, k: str) -> bool:
        bg = self.p.store.get(k)
        return bg.trang_thai in (TrangThai.DANG_TAO, *MOC_SAU_LUU) or con_lam_tiep(bg, self.p.settings.username, chua_biet_thi_cho=True)

    def _dong_thue(self, k: str) -> DongLuong | None:
        hs = self._ho_so(k)
        if hs is None or self.lo_thue is None or len(hs.excel_rows) > 1:
            return None
        return next((d for d in self.lo_thue.dong if d.excel_row == hs.excel_rows[0]), None)

    def _khong_thue(self) -> str:
        return self.loi_cot_thue

    def _vi_sao_khong_thue(self, k: str) -> str:
        """Hồ sơ Đã tạo mà bước Chuyển thuế không làm được: lý do ghi ngay trên dòng."""
        hs = self._ho_so(k)
        if hs is None or self.loi_cot_thue or self._thue_duoc(k):
            return ""
        if len(hs.excel_rows) > 1:
            return "Hồ sơ gộp nhiều dòng: lập phiếu chuyển thuế tay trên MPLIS"
        if not self.p.store.get(k).duong_dan:
            return "Tool không có địa chỉ hồ sơ: lập phiếu chuyển thuế tay trên MPLIS"
        loi = [v.noi_dung for v in self.lo_thue.van_de if v.muc == "loi" and v.excel_row == hs.excel_rows[0]]
        return "Chưa chuyển thuế được: " + (che_so_trong_chu("; ".join(loi)) or "nhóm cột Thuế trống")

    def _giao_cho(self) -> str:
        return super()._giao_cho() if self._tai_khoan() else "giao theo cột Cán bộ trong Excel"

    def _chuan_bi(self) -> bool:
        p, tk = self.p, self._tai_khoan()
        if tk != p.can_bo:  # người xử lý chỉ vào hồ sơ lúc nạp file (ô Cán bộ trống trong Excel): đổi thì nạp lại
            chon = None if p.can_chay is None else {h.key for h in p.can_chay}
            p.can_bo = tk
            p.nap()
            if chon is not None:
                p.can_chay = [h for h in p.lo.ho_so if h.key in chon]
            self.hien_lo()
        return True

    def _tao_worker(self, keys: list[str], that: bool, viec: str):
        p, s = self.p, self.p.settings
        # đã đặt lại hoặc chạy lại sau lỗi thì buộc tra trùng
        opts = RunOptions(dry_run=not that, tai_khoan=s.username, nguoi_chon=self._tai_khoan(),
                          tim_trung_truoc=s.tim_trung_truoc or p.da_reset or viec == "lai",
                          tao_moi_da_tra=frozenset(p.tao_moi_da_tra & set(keys)))
        w = Worker([h for h in p.lo.ho_so if h.key in keys], p.store, p.tao_port, opts)
        w.danh_ba.connect(self._luu_danh_ba)
        return w

    def _thong_tin_lo(self) -> dict[str, str]:
        return {"che_do_gom": self.p.che_do.value, "sheet": self.p.sheet or ""}

    def mo_lai(self, x: dict) -> None:
        self.mo_file(Path(x["file"]), sheet=x["sheet"] or None, che_do=doc_che_do(x["che_do_gom"]) if x["che_do_gom"] else None)

    def _ghi_ket_qua(self) -> Path:
        nhan = {d.key: self.bang.item(i, COT_TRANG_THAI).text() for i, d in enumerate(self.dong_bang) if d.key}
        return xuat_ket_qua(self.p.lo, {k: (nhan.get(k, st), note, ma) for k, (st, note, ma) in self.p.ket_qua.items()})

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
                                               "rồi thả file này vào Nhà ở liền kề.")

    def _bo_file(self, bao: str = "") -> None:
        super()._bo_file(bao)
        p = self.p
        p.file, p.lo, p.can_chay, p.da_reset = None, None, None, False
        self.lo_thue, self.loi_cot_thue = None, ""
        self.dai_anh_xa.hide()
        self.dai_chay_lai.hide()

    def mo_file(self, f: Path, sheet: str | None = None, che_do: CheDoGom | None = None) -> None:
        p = self.p
        if p.dang_chay:  # đổi file giữa lúc chạy làm lịch sử ghi nhầm tên lô và mất kết quả
            return
        self._bo_file()
        try:
            ds = ten_sheet(f)
        except (OSError, BadZipFile, InvalidFileException, KeyError) as e:
            logger.info(f"Không đọc được file Excel: {type(e).__name__}")
            self.bao_file.setText(f"Không đọc được {f.name}: {str(e)[:120]}")
            self.bao_file.show()
            self._ve_bang([])
            return
        tu_chon = next((x for x in ds if bo_dau(x).startswith("phieu chuyen")), ds[0])
        cu = next((x for x in p.store.ds_lo() if x["file"] == str(f)), None)  # ds_lo: mới nhất trước
        if sheet is None:  # file đã chạy: cùng sheet và chế độ gộp thì khoá hồ sơ khớp với trạng thái đã lưu
            sheet = cu["sheet"] if cu and cu["sheet"] in ds else tu_chon
        if che_do is None:
            che_do = doc_che_do(cu["che_do_gom"] if cu and cu["che_do_gom"] else p.settings.che_do_gom)
        p.file, p.sheet, p.che_do = f, sheet, che_do
        p.can_bo = self._tai_khoan()
        p.nap()
        chung = [che_so_trong_chu(v.noi_dung) for v in p.lo.van_de if v.excel_row == 0 and v.muc == "loi"]
        if chung:
            self._bo_file()
            self._file_hong(f, chung)
            return
        self.file = f
        self._doc_cot_thue()
        if doi_so := mo_lai_doi_so(p.lo.ho_so, p.store):
            p.da_reset = True  # buộc tra trùng trên MPLIS trước khi tạo, như nút Chạy lại
            logger.info(f"Mở lại {len(doi_so)} hồ sơ có số phát hành mới trong Excel")
        self._nap_ket_qua(h.key for h in p.lo.ho_so)
        self.hien_lo(tich_mac_dinh=True)
        self.doi()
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

    def _doc_cot_thue(self) -> None:
        """Nhóm cột Thuế tìm theo tiêu đề từ "Mã đầu vào" sang phải; file không có nhóm này thì không có bước Chuyển thuế."""
        p = self.p
        try:
            cfg = replace(self.cfg, sheet=p.sheet or "", cot=cot_theo_tieu_de(p.file, p.sheet or "", self.cfg.so_dong_tieu_de, self.cfg.cot))
            lo = nap_lo_luong(p.file, cfg)
        except Exception as e:  # noqa: BLE001 — chỉ mất bước thuế, vẫn tạo được hồ sơ
            logger.warning(f"Không đọc được nhóm cột Thuế: {type(e).__name__}")
            self.loi_cot_thue = "Không đọc được nhóm cột Thuế trong file nên chưa chuyển thuế được."
            return
        self.cfg_thue, self.lo_thue = cfg.tach_thue()[1], lo
        if any(v.excel_row == 0 and v.muc == "loi" for v in lo.van_de):
            can = ", ".join(c["tieu_de"] for c in cfg.cot.values() if c.get("tieu_de"))
            self.lo_thue = None
            self.loi_cot_thue = "File không có đủ nhóm cột Thuế nên chưa chuyển thuế được."
            self.canh_bao_file.append(f"Nhóm cột Thuế cần các cột tiêu đề (dòng {cfg.so_dong_tieu_de}) theo thứ tự: {can}")

    def hien_lo(self, tich_mac_dinh: bool = False) -> None:
        """Dựng bảng và dải ánh xạ từ p.lo, p.ket_qua."""
        p, lo = self.p, self.p.lo
        thieu = p.dm.chua_anh_xa(lo.ho_so)
        loi, canh_bao = {}, {}  # vấn đề theo dòng Excel, trừ "chưa ánh xạ" (chỉ gắn dòng đầu; ghi riêng từng hồ sơ bên dưới)
        for v in lo.van_de:
            if not _chua_anh_xa(v):
                (loi if v.muc == "loi" else canh_bao).setdefault(v.excel_row, []).append(f"{v.ma}: {v.noi_dung}")
        self.canh_bao_file = [x for x in self.canh_bao_file if x.startswith("Nhóm cột Thuế")] + [che_so_trong_chu(x) for x in canh_bao.get(0, [])]
        tho = {r.excel_row: r.values for r in lo.doc.rows} if lo.doc else {}
        thuoc, dong = set(), []
        for hs in lo.ho_so:
            thuoc |= set(hs.excel_rows)
            ly_do = [x for r in hs.excel_rows for x in loi.get(r, [])]
            chua = [f"{TEN_BANG.get(b, b)} '{gv}'" for (b, gv), ds in thieu.items() if set(ds) & set(hs.excel_rows)]
            if chua:
                ly_do.append("BR-05: chưa ánh xạ danh mục MPLIS: " + ", ".join(chua))
            if p.store.get(hs.key).trang_thai.ket_thuc:
                ly_do = []  # đã tạo rồi thì lỗi của dữ liệu tạo hồ sơ không còn chặn bước thuế
            dong.append((hs.excel_rows[0], DongBang(
                ", ".join(map(str, hs.excel_rows)), hs.key, hs.dau.ten_chu.replace(" & ", ", "),
                ", ".join(_to_thua(d.thua.so_to, d.thua.so_thua) for d in hs.dong), hs.dau.so_nha, "; ".join(ly_do),
                "; ".join(x for r in hs.excel_rows for x in canh_bao.get(r, [])))))
        for r in sorted({*loi, *canh_bao} - {0} - thuoc):
            v = tho.get(r, {})
            dong.append((r, DongBang(str(r), "", ", ".join(so_chu(v[t]) for t in ("ong_ho_ten", "ba_ho_ten") if v.get(t)),
                                     _to_thua(v.get("so_to"), v.get("so_thua")), so_chu(v.get("dia_chi_thua")).split(",")[0],
                                     "; ".join(loi.get(r, []) or canh_bao[r]))))
        dong.sort(key=lambda x: x[0])
        self.dai_anh_xa_chu.setText(f"{len(thieu)} giá trị trong Excel chưa ánh xạ danh mục MPLIS. Hồ sơ dùng các giá trị này chưa chạy được.")
        self.dai_anh_xa.setVisible(bool(thieu))
        self._ve_bang([d for _, d in dong], tich_mac_dinh)

    def anh_xa(self) -> None:
        if self.p.dang_chay or not self.p.lo:
            return
        truoc = set(self.hang)
        h = HopAnhXa(self.p, self)
        h.exec()
        h.deleteLater()
        self.hien_lo()
        self.tich |= self._mac_dinh() - truoc  # hồ sơ vừa hết lỗi ánh xạ thì chạy được
        self._ve_tich()

    def _luu_danh_ba(self, ds: dict) -> None:
        self.p.settings.danh_ba_can_bo.update(ds)
        self.p.settings.save()

    def _xong(self) -> None:
        p = self.p
        if p.che_do_chay == "that":  # chạy thử chỉ để soát: danh sách chạy lại giữ cho lần chạy thật
            p.can_chay, p.da_reset = None, False
            p.tao_moi_da_tra.clear()
            self.dai_chay_lai.hide()
        super()._xong()

    # ----- menu chuột phải, chạy lại -----
    def _them_viec_menu(self, m: QMenu, r: int, keys: list[str]) -> None:
        t, p = self.bang, self.p
        khoa, ma = t.item(r, COT_CHU).data(KHOA), t.item(r, COT_MA).text()
        anh, trace = tep_trong_ghi_chu(t.item(r, COT_GHI_CHU).data(KHOA) or "")
        lai = [k for k in keys if k and p.ket_qua.get(k, ("",))[0] in CAN_XU_LY]
        chep = QGuiApplication.clipboard().setText
        m.addAction("Chép mã hồ sơ", lambda: chep(ma)).setEnabled(bool(ma))
        m.addAction("Chép Tờ/thửa", lambda: chep(ten_ho_so(khoa))).setEnabled(bool(khoa))
        m.addAction("Mở ảnh form", lambda: _mo(anh)).setEnabled(bool(anh))
        m.addAction("Mở bản ghi thao tác", lambda: _mo(trace)).setEnabled(bool(trace))
        m.addSeparator()
        m.addAction(f"Chạy lại {len(lai)} hồ sơ đã chọn", lambda: self.chay_lai(lai)).setEnabled(bool(lai) and not p.dang_chay)
        da_tra = self.ho_so_da_tra(keys)
        m.addAction(f"Tạo mới cho {len(da_tra)} hồ sơ đã trả", lambda: self.tao_moi_da_tra(da_tra)).setEnabled(bool(da_tra) and not p.dang_chay)
        super()._them_viec_menu(m, r, keys)

    def chay_lai(self, keys: list[str]) -> None:
        """Đặt lại các hồ sơ Lỗi/Cần kiểm tra đã chọn để lượt chạy tới chỉ chạy chúng, có tra trùng trước."""
        p = self.p
        if p.dang_chay:  # reset store giữa lúc đang chạy làm hỏng trạng thái chống tạo trùng
            hop_thong_bao(self, "Đang chạy", "Tool đang chạy. Chờ xong rồi chạy lại.", "canh_bao")
            return
        loi = [k for k in keys if p.ket_qua.get(k, ("",))[0] in CAN_XU_LY]
        # đã ở Thụ lý, tool không biết wizard nhập dở chưa: chỉ người dùng biết, hỏi rồi mới làm tiếp chuyển quyền
        thu_ly = [k for k in loi if p.store.get(k).ghi_chu == THU_LY_CHUA_RO and p.store.get(k).ma_ho_so]
        loi = [k for k in loi if k not in thu_ly]
        if thu_ly and hop_xac_nhan(self, "Làm tiếp chuyển quyền", f"{len(thu_ly)} hồ sơ đã ở Thụ lý. Tool sẽ làm Chuyển quyền trọn giấy từ Bước 1. "
                                   "Chỉ đồng ý khi CHƯA AI bấm \"Bước sau\" trong Chuyển quyền trọn giấy của các hồ sơ này: "
                                   "nếu đã nhập dở, tool có thể nhập trùng.", [], f"Làm tiếp {len(thu_ly)} hồ sơ", "canh_bao"):
            for k in thu_ly:
                p.store.mark(k, TrangThai.DA_CHUYEN_XU_LY, "Người dùng xác nhận chưa nhập chuyển quyền", p.store.get(k).ma_ho_so)
        elif thu_ly:  # người dùng chưa chắc: giữ Cần kiểm tra
            if not loi:
                return
            thu_ly = []
        # DANG_TAO có thể đã tạo trên MPLIS: giữ nguyên trạng thái để Runner bắt buộc tra trùng, không xoá về CHO
        dang_tao = [k for k in loi if p.store.get(k).trang_thai is TrangThai.DANG_TAO]
        chon = [k for k in loi if not p.store.get(k).ma_ho_so and k not in dang_tao]  # có mã: tra trùng gặp chính nó, che mất phần dở
        if len(chon) + len(dang_tao) < len(loi):
            hop_thong_bao(self, "Chạy lại", f"{len(loi) - len(chon) - len(dang_tao)} hồ sơ đã có mã trên MPLIS, không làm lại từ đầu được. "
                                            "Hãy xử lý tiếp các hồ sơ này trên MPLIS.", "canh_bao")
        if not loi and not thu_ly:
            hop_thong_bao(self, "Chạy lại", "Chọn ít nhất một hồ sơ lỗi hoặc cần kiểm tra.")
        tat_ca = chon + dang_tao
        if not tat_ca and not thu_ly:
            return
        if tat_ca and not hop_xac_nhan(self, "Chạy lại", f"Đặt lại {len(tat_ca)} hồ sơ đã chọn? Lượt chạy tới chỉ chạy các hồ sơ này, "
                                              "tool tra trùng trên MPLIS trước.", [], f"Đặt lại {len(tat_ca)} hồ sơ"):
            return
        for k in chon:
            p.store.reset(k)
            self.loi_that.discard(k)
        tat_ca += thu_ly
        for k in tat_ca:
            p.ket_qua.pop(k, None)
        p.can_chay, p.da_reset = [hs for hs in p.lo.ho_so if hs.key in tat_ca], True
        self.hien_lo(tich_mac_dinh=True)
        self.dai_chay_lai_chu.setText(f"Lượt chạy tới chỉ chạy lại {len(p.can_chay)} hồ sơ")
        self.dai_chay_lai.show()

    def ho_so_da_tra(self, keys: list[str]) -> list[str]:
        """Hồ sơ Đã có sẵn, mọi ghi chú, kể cả do chạy thử báo (chạy thử không ghi trạng thái, đợt 26). Ghi chú lưu từ lượt trước
        có thể có trước khi hồ sơ cũ bị trả ("đã chuyển quyền"). An toàn vì lượt tạo mới tra lại MPLIS và chỉ bỏ qua hồ sơ đã trả;
        gặp hồ sơ chưa trả thì vẫn báo Đã có sẵn, không tạo."""
        return [k for k in keys if k and (self.p.store.get(k).trang_thai is TrangThai.DA_CO_SAN or k in self.co_san)]

    def tao_moi_da_tra(self, keys: list[str]) -> None:
        """Hồ sơ cũ đã trả lại để làm lại: người dùng xác nhận thì lượt chạy tới tạo hồ sơ mới trên MPLIS."""
        p = self.p
        da_tra = self.ho_so_da_tra(keys)
        if p.dang_chay or not da_tra:
            return
        if not hop_xac_nhan(self, "Tạo mới cho hồ sơ đã trả", f"Tool sẽ tạo {len(da_tra)} hồ sơ MỚI trên MPLIS ở lượt chạy thật tới, "
                            "dù MPLIS đã có hồ sơ cũ của cùng thửa và người nộp. Tool tra lại trước: hồ sơ cũ nào chưa trả thì vẫn không tạo. "
                            "Chỉ đồng ý khi hồ sơ cũ đã được trả lại để làm lại.",
                            [], f"Tạo mới {len(da_tra)} hồ sơ", "canh_bao"):
            return
        for k in da_tra:
            p.store.reset(k)
            p.ket_qua.pop(k, None)
            self.co_san.discard(k)
        p.tao_moi_da_tra |= set(da_tra)
        p.can_chay, p.da_reset = [hs for hs in p.lo.ho_so if hs.key in p.tao_moi_da_tra], True
        self.hien_lo(tich_mac_dinh=True)
        self.dai_chay_lai_chu.setText(f"Chạy thử rồi Chạy thật để tạo mới {len(p.can_chay)} hồ sơ đã trả")
        self.dai_chay_lai.show()

    def bo_chay_lai(self) -> None:
        self.p.can_chay = None  # da_reset giữ tới hết lượt chạy kế tiếp: hồ sơ đã đặt lại vẫn được tra trùng
        self.dai_chay_lai.hide()
        self.tich = self._mac_dinh()
        self._ve_tich()
