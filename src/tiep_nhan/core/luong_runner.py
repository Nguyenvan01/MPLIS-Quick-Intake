"""Chạy các luồng mới (Chung cư, Đất nông nghiệp…): mỗi dòng Excel đi lần lượt các bước khai báo trong config/luong.

Quy tắc ghi: trước "luu_ho_so" ghi DANG_TAO; sau đó mỗi bước xong ghi mốc DA_LUU kèm tên bước. Lỗi trước khi Lưu là LOI
(chạy lại được); lỗi từ lúc bấm Lưu trở đi là CAN_KIEM_TRA kèm dòng Excel và bước bị lỗi, tool không tự làm lại vì các
bước sau Lưu đều ghi lên MPLIS. Chỉ biết LuongPort, không biết Playwright.

Chống tạo trùng: dòng có Mã phát hành (Chung cư) được tra số trên MPLIS trước bước đầu tiên; số đã cấp thì dừng dòng.
Hồ sơ chung cư trên MPLIS không ghi căn hộ cho tới bước Thêm GCN (không thửa, người nộp cố định; đã đối chiếu 30/11/2026), nên
căn hộ đã Lưu hồ sơ ở lần chạy trước dưới khóa khác (vd sửa Mã hồ sơ trong Excel) được chặn bằng trạng thái tool ghi; thêm vào
đó, mỗi lượt đọc phiếu chuyển của các hồ sơ chưa trả cùng quy trình trong xã (hằng số ma_quy_trinh): Mã hồ sơ đã có trên phiếu
thì dừng dòng. Hồ sơ dừng giữa Lưu và Lập phiếu mà mất file trạng thái thì vẫn không thấy được.
Luồng có tờ/thửa trong khóa (Đất nông nghiệp) tra hồ sơ trên thửa: còn hồ sơ chưa trả kết quả thì dừng dòng; không tra được
cũng dừng (MPLIS không phải lúc nào cũng tự chặn thửa đang thụ lý).
"""
from __future__ import annotations

import re
from collections.abc import Callable

from loguru import logger

from ..domain.chuan_hoa import chuan_ma_phat_hanh, to_int
from ..domain.luong import BUOC_CAP_NHAT_PHIEU, BUOC_LUU, BUOC_THUE, TEN_BUOC, CauHinhLuong, DongLuong, loai_chuyen_quyen, so_chu
from ..infra.logging import che_so_trong_chu
from ..mplis.port import LuongPort, SoPhatHanhTrung
from .loi import ly_do_loi
from .state import BanGhi, StateStore, TrangThai

EventFn = Callable[[str, str, str, str], None]  # (key, trạng thái, ghi chú, mã hồ sơ)


def ten_buoc(ten: str) -> str:
    return TEN_BUOC.get(ten, ten)


# Bước tự mở hồ sơ / tác vụ của nó nên làm lại riêng được. Bước khác cần hộp bước trước để mở (giữa wizard, giữa phiếu
# chuyển) hoặc chỉ hiện ngay sau Lưu (chọn GCN): dừng ở đó thì làm tay trên MPLIS.
LAM_TIEP_DUOC = ("chuyen_phan_cong", "cap_nhat_thanh_phan", "chuyen_quyen_buoc_1", "nhap_chu_su_dung", "lap_phieu_chuyen")


def buoc_lam_tiep(cfg: CauHinhLuong, bg: BanGhi) -> int | None:
    """Vị trí bước để chạy tiếp hồ sơ đã Lưu mà dừng giữa chừng; None = phải làm tay trên MPLIS.
    Đọc từ ghi chú: "bước 'X': lỗi" thì làm lại X; "Xong bước: X" (tool bị tắt) thì làm từ bước sau X."""
    if not (bg.ma_ho_so and bg.duong_dan):
        return None
    ma = {v: k for k, v in TEN_BUOC.items()}
    if m := re.search(r"bước '([^']+)'", bg.ghi_chu):
        i = cfg.buoc.index(ma[m[1]]) if ma.get(m[1]) in cfg.buoc else None
    elif m := re.search(r"Xong bước: ([^)]+)", bg.ghi_chu):
        b = ma.get(m[1].strip().rstrip("."))
        i = cfg.buoc.index(b) + 1 if b in cfg.buoc else None
    else:
        return None
    return i if i is not None and i < len(cfg.buoc) and cfg.buoc[i] in LAM_TIEP_DUOC else None


def chua_luu_phieu(cfg: CauHinhLuong, bg: BanGhi) -> bool:
    """Chuyển thuế dừng trước "Cập nhật phiếu chuyển": nút Lập phiếu chỉ mở hộp, MPLIS chưa có phiếu nào (nhật ký MPLIS thật
    24/12/2026: mở hộp rồi đóng, danh sách phiếu vẫn trống), nên làm lại từ đầu được. Bước Lập phiếu vẫn tra lại trước khi làm."""
    m = re.search(r"bước '([^']+)'", bg.ghi_chu)
    if bg.trang_thai is not TrangThai.CAN_KIEM_TRA or not m or BUOC_CAP_NHAT_PHIEU not in cfg.buoc:
        return False
    return m[1] in [ten_buoc(b) for b in cfg.buoc[cfg.buoc.index(BUOC_THUE):cfg.buoc.index(BUOC_CAP_NHAT_PHIEU)]]


class LuongRunner:
    def __init__(self, cfg: CauHinhLuong, dong: list[DongLuong], port: LuongPort, store: StateStore, *, dry_run: bool = True,
                 can_bo: str = "", on_event: EventFn | None = None, should_stop: Callable[[], bool] = lambda: False):
        if not cfg.buoc:
            raise ValueError(f"Luồng {cfg.ten} chưa có các bước")
        self.cfg, self.dong, self.port, self.store = cfg, list(dong), port, store
        self.dry_run, self.can_bo = dry_run, can_bo or str(cfg.hang_so.get("can_bo", ""))
        self.emit = on_event or (lambda *a: None)
        self.should_stop = should_stop

    def run(self) -> None:
        if not self.cfg.san_sang:
            raise ValueError(f"Luồng {self.cfg.ten} không chạy ở màn Luồng (trạng thái {self.cfg.trang_thai})")
        for d in self.dong:
            if self.should_stop():
                logger.warning("Dừng theo yêu cầu người dùng")
                break
            self.mot_dong(d)

    def _so_da_cap(self, ds: list[str]) -> set[str]:
        try:
            return self.port.so_da_cap(ds)
        except Exception as e:  # noqa: BLE001 — không tra được thì chạy như cũ, bước Thêm GCN vẫn tự báo khi trùng số
            logger.warning(f"Không kiểm tra được số phát hành trên MPLIS: {type(e).__name__}: {str(e)[:150]}")
            return set()

    def _can_da_lam(self, d: DongLuong) -> str | None:
        """Ghi chú chặn dòng nếu cùng căn hộ đã Lưu hồ sơ ở lần chạy trước dưới khóa khác; None là chạy được."""
        if "ma_can_ho" not in self.cfg.khoa:
            return None
        i, can = self.cfg.khoa.index("ma_can_ho") + 1, so_chu(d.gia_tri.get("ma_can_ho"))
        for bg in self.store.theo_tien_to(f"{self.cfg.ma}|"):
            p = bg.key.split("|")
            if bg.key != d.key and len(p) > i and p[i] == can and bg.trang_thai not in (TrangThai.CHO, TrangThai.LOI):
                return (f"Dòng {d.excel_row}: căn {can} đã có hồ sơ {bg.ma_ho_so or '(chưa rõ số biên nhận)'} từ lần chạy trước "
                        f"với Mã hồ sơ khác ({p[1] if len(p) > 1 else bg.key}); kiểm tra trên MPLIS trước khi chạy")
        return None

    def _thua_chua_tra(self, d: DongLuong) -> str | None:
        """Ghi chú chặn dòng nếu thửa đang có hồ sơ chưa trả trên MPLIS hoặc không tra được; None là chạy được."""
        if not {"so_to", "so_thua"} <= set(self.cfg.khoa):
            return None
        to, thua = d.gia_tri.get("so_to"), d.gia_tri.get("so_thua")
        try:
            to, thua = str(to_int(to)), str(to_int(thua))
            ds = self.port.ho_so_chua_tra(self.cfg.xa(d), to, thua)
        except Exception as e:  # noqa: BLE001 — không biết có trùng hay không thì không tạo
            return (f"Dòng {d.excel_row}: không tra được hồ sơ của tờ {to} thửa {thua} trên MPLIS "
                    f"({ly_do_loi(e)[:150]}); chạy lại sau")
        if ds:
            return f"Dòng {d.excel_row}: tờ {to} thửa {thua} đang có hồ sơ chưa trả kết quả trên MPLIS: {', '.join(ds)}; kiểm tra trước khi chạy"
        return None

    def mot_dong(self, d: DongLuong) -> None:
        bg = self.store.get(d.key)
        if bg.trang_thai.ket_thuc:
            self.emit(d.key, "Bỏ qua", "Đã xong ở lần chạy trước", bg.ma_ho_so)
            return
        if bg.trang_thai not in (TrangThai.CHO, TrangThai.LOI):  # đã bấm Lưu ở lần trước mà chưa xong
            if self.dry_run:
                self.emit(d.key, "Bỏ qua", f"Cần người kiểm tra: {bg.ghi_chu}" if bg.trang_thai is TrangThai.CAN_KIEM_TRA
                          else "Hồ sơ đã lưu dở trên MPLIS, chạy thử không đụng tới", bg.ma_ho_so)
                return
            tu = buoc_lam_tiep(self.cfg, bg)
            if tu is None:  # dừng ở Lưu / Chọn GCN hoặc không biết bước dở: không làm lại để khỏi tạo trùng
                note = bg.ghi_chu if bg.trang_thai is TrangThai.CAN_KIEM_TRA else f"Dòng {d.excel_row}: lần trước dừng giữa chừng ({bg.ghi_chu})"
                note += ". Không chạy tiếp được: làm tiếp tay trên MPLIS"
                self.store.mark(d.key, TrangThai.CAN_KIEM_TRA, bg.ghi_chu if bg.trang_thai is TrangThai.CAN_KIEM_TRA else note, bg.ma_ho_so)
                self.emit(d.key, "Cần kiểm tra", note, bg.ma_ho_so)
                return
            self.port.mo_ho_so(bg.duong_dan)
            self._chay_buoc(d, tu, bg.ma_ho_so)
            return

        note = self._can_da_lam(d)
        if note:
            if not self.dry_run:
                self.store.mark(d.key, TrangThai.LOI, note)
            self.emit(d.key, "Lỗi", note, "")
            return

        so = chuan_ma_phat_hanh(d.gia_tri.get("ma_phat_hanh"))
        if so and so in self._so_da_cap([so]):
            note = f'Dòng {d.excel_row}: Số phát hành "{so}" đã cấp trên MPLIS: có thể căn đã có hồ sơ, kiểm tra trước khi chạy'
            if not self.dry_run:
                self.store.mark(d.key, TrangThai.LOI, note)
            self.emit(d.key, "Lỗi", note, "")
            return

        note = self._thua_chua_tra(d)
        if note:
            if not self.dry_run:
                self.store.mark(d.key, TrangThai.LOI, note)
            self.emit(d.key, "Lỗi", note, "")
            return

        self._chay_buoc(d, 0, "")

    def chay_ho_so_co_san(self, viec: list[tuple[DongLuong, str, str]]) -> None:
        """Lần chạy thứ hai trên hồ sơ đã tạo ở lần trước (Liền kề → Chuyển thuế): mỗi việc là (dòng, địa chỉ hồ sơ, số biên nhận).
        Mở đúng hồ sơ rồi làm mọi bước của cfg, không có chạy thử. Lỗi trước "Cập nhật phiếu chuyển" thì chạy lại được
        (`chua_luu_phieu`; bước Lập phiếu tự dừng nếu hồ sơ đã có phiếu); lỗi từ bước đó trở đi là Cần kiểm tra, tool không làm lại."""
        if self.dry_run or BUOC_LUU in self.cfg.buoc:
            raise ValueError("Chạy trên hồ sơ có sẵn không có chạy thử và không có bước Lưu hồ sơ")
        for d, duong_dan, ma in viec:
            if self.should_stop():
                logger.warning("Dừng theo yêu cầu người dùng")
                break
            bg = self.store.get(d.key)
            if bg.trang_thai.ket_thuc:
                self.emit(d.key, "Bỏ qua", "Đã xong ở lần chạy trước", bg.ma_ho_so)
            elif bg.trang_thai not in (TrangThai.CHO, TrangThai.LOI) and not chua_luu_phieu(self.cfg, bg):
                note = bg.ghi_chu if bg.trang_thai is TrangThai.CAN_KIEM_TRA else f"Dòng {d.excel_row}: lần trước dừng giữa chừng ({bg.ghi_chu})"
                self.store.mark(d.key, TrangThai.CAN_KIEM_TRA, note, bg.ma_ho_so)
                self.emit(d.key, "Cần kiểm tra", f"{note}. Không chạy tiếp được: làm tiếp tay trên MPLIS", bg.ma_ho_so)
            else:
                if bg.trang_thai is TrangThai.CAN_KIEM_TRA:  # làm lại từ đầu: lỗi ở bước Lập phiếu phải ra Lỗi như lần đầu
                    self.store.mark(d.key, TrangThai.LOI, bg.ghi_chu)
                self.port.mo_ho_so(duong_dan)
                self._chay_buoc(d, 0, ma)

    def _chay_buoc(self, d: DongLuong, tu: int, ma: str) -> None:
        """Các bước từ vị trí `tu`; `ma` là số biên nhận khi chạy tiếp hồ sơ đã Lưu."""
        self.emit(d.key, "Đang chạy", "", ma)
        self.port.trace_start(d.key)
        buoc = ""
        ctx = {"can_bo": self.can_bo} | ({"ma_ho_so": ma} if ma else {})
        try:
            ctx["xa"] = self.cfg.xa(d)
            loai = ""
            if self.cfg.hang_so.get("tac_vu_mot_phan"):  # Đất NN: trọn giấy hay một phần giấy, quyết định trước mọi bước (chỉ đọc)
                buoc = "xac_dinh_loai"
                ctx["loai_chuyen_quyen"] = loai_chuyen_quyen(d.thua, self.port.thua_cua_gcn(ctx["xa"], d))
                loai = " · " + {"tron_giay": "Trọn giấy", "mot_phan_giay": "Một phần giấy"}[ctx["loai_chuyen_quyen"]]
            for buoc in self.cfg.buoc[tu:]:
                if buoc == BUOC_LUU and self.dry_run:
                    anh = self.port.chup(d.key)
                    self.port.huy()
                    self.emit(d.key, "Chạy thử", f"Điền xong phần tiếp nhận, không Lưu{loai}. Ảnh: {anh}", "")
                    self.port.trace_stop(d.key, keep=False)
                    return
                self.emit(d.key, "Đang chạy", f"Đang làm: {ten_buoc(buoc)}", ma)
                if buoc == BUOC_LUU:
                    self.store.mark(d.key, TrangThai.DANG_TAO, "Đã bấm Lưu hồ sơ, chưa có số biên nhận")
                    ma = self.port.buoc(self.cfg.ma, buoc, d, ctx) or ""
                    if not ma:
                        raise RuntimeError("MPLIS không trả số biên nhận sau khi Lưu")
                    ctx["ma_ho_so"] = ma
                    self.store.mark(d.key, TrangThai.DA_LUU, f"Xong bước: {ten_buoc(buoc)}", ma, duong_dan=self.port.dia_chi_ho_so())
                    continue
                self.port.buoc(self.cfg.ma, buoc, d, ctx)
                if ma:
                    self.store.mark(d.key, TrangThai.DA_LUU, f"Xong bước: {ten_buoc(buoc)}", ma)
            note = f"Xong đến bước {ten_buoc(self.cfg.buoc[-1])}"
            self.store.mark(d.key, TrangThai.THANH_CONG, note, ma)
            self.emit(d.key, "Thành công", note, ma)
            self.port.trace_stop(d.key, keep=False)
        except Exception as e:  # noqa: BLE001 — một dòng lỗi không dừng cả file
            try:
                trace = self.port.trace_stop(d.key, keep=True)
            except Exception:  # noqa: BLE001 — Chromium đã đóng thì vẫn phải ghi trạng thái
                trace = None
            ly_do = f'MPLIS báo số phát hành "{e}" đã cấp cho GCN khác' if isinstance(e, SoPhatHanhTrung) else ly_do_loi(e)
            note = che_so_trong_chu(f"Dòng {d.excel_row}, bước '{ten_buoc(buoc)}': {ly_do}")
            logger.exception(f"{d.key}: lỗi ở bước {buoc} (trace: {trace})")
            if self.dry_run:
                st = "Lỗi"  # chạy thử không ghi trạng thái
            elif self.store.get(d.key).trang_thai in (TrangThai.CHO, TrangThai.LOI):
                st = "Lỗi"
                self.store.mark(d.key, TrangThai.LOI, note)
            else:
                st = "Cần kiểm tra"
                self.store.mark(d.key, TrangThai.CAN_KIEM_TRA, note, ma)
            self.emit(d.key, st, note + (f" · trace: {trace}" if trace else ""), ma)
            try:
                self.port.ve_trang_dau()
            except Exception:  # noqa: BLE001
                pass
