"""Vòng lặp xử lý hồ sơ. Chỉ biết MplisPort, không biết Playwright → test được bằng FakeMplis."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from time import perf_counter

from loguru import logger

from ..domain.chuan_hoa import chuan_ma_phat_hanh
from ..domain.models import HoSo
from ..infra.logging import che_so_trong_chu
from ..mplis.port import BuocHoSo, HetPhien, KhongDungApi, MplisPort, SoPhatHanhTrung, so_sanh
from .loi import ly_do_loi
from .state import BanGhi, StateStore, TrangThai

# on_event(key, trang_thai, ghi_chu, ma_ho_so)
EventFn = Callable[[str, str, str, str], None]


@dataclass
class RunOptions:
    dry_run: bool = True
    chay_lai_loi: bool = True
    tim_trung_truoc: bool = True
    tai_khoan: str = ""  # tài khoản đang đăng nhập; chuyển cho người khác thì không làm wizard
    nguoi_chon: str = ""  # người xử lý chọn trên màn hình; chỉ dùng khi Cán bộ XL trong Excel khớp nhiều người
    tao_moi_da_tra: frozenset[str] = frozenset()  # hồ sơ người dùng chọn tạo mới dù MPLIS có hồ sơ cũ đã trả


MOC_SAU_LUU = (TrangThai.DA_LUU, TrangThai.DA_CHON_GCN, TrangThai.DA_CHUYEN_XU_LY, TrangThai.DANG_HOAN_TAT)

CO_SAN_CHUA_RO = "Đã có trên MPLIS, không tạo mới"  # bản cũ ghi vậy cho mọi hồ sơ có sẵn, không xem nó đang ở bước nào
DA_TRA_CO_SAN = f"Đã có trên MPLIS, {BuocHoSo.DA_TRA}"  # người dùng chọn "Tạo mới cho hồ sơ đã trả" mới tạo
THU_LY_CHUA_RO = f"Hồ sơ {BuocHoSo.THU_LY}, tool không rõ đã nhập dở chưa: làm tiếp chuyển quyền trên MPLIS"
MOC_THEO_BUOC = {BuocHoSo.CHUA_GAN_GCN: TrangThai.DA_LUU, BuocHoSo.DA_GAN_GCN: TrangThai.DA_CHON_GCN}


def con_lam_tiep(bg: BanGhi, tai_khoan: str, chua_biet_thi_cho: bool = False) -> bool:
    """Hồ sơ từng ghi là xong nhưng có thể còn bước: "Đã có sẵn" chưa xem bước, hoặc đã chuyển cho chính tài khoản nay đang dùng.
    `chua_biet_thi_cho`: màn hình chưa biết tài khoản (đăng nhập trong trình duyệt) thì cho chọn chạy lại, runner hỏi MPLIS."""
    if not bg.ma_ho_so:
        return False
    if bg.trang_thai is TrangThai.DA_CO_SAN:
        return bg.ghi_chu == CO_SAN_CHUA_RO
    if bg.trang_thai is not TrangThai.DA_CHUYEN_NGUOI_KHAC or not bg.ghi_chu.startswith("Đã chuyển cho "):
        return False
    tk = tai_khoan.strip()
    if not tk:
        return chua_biet_thi_cho
    return bg.ghi_chu.split(";")[0].removeprefix("Đã chuyển cho ").strip().casefold() == tk.casefold()


def _doi_so_phat_hanh(hs: HoSo, so: str) -> HoSo:
    d = hs.dong[0]
    thua = d.thua.model_copy(update={"ma_phat_hanh": so})
    return hs.model_copy(update={"dong": (d.model_copy(update={"thua": thua}),) + hs.dong[1:]})


def _ghi_chu_trung_so(so: object) -> str:
    return f'Cần kiểm tra lại số phát hành "{so}"'


def mo_lai_doi_so(ho_so: list[HoSo], store: StateStore) -> list[str]:
    """Hồ sơ từng dừng vì trùng số phát hành mà Excel nay ghi số khác thì đưa về Chờ để chạy bằng số mới. Trả về các key đã mở lại.
    Chỉ mở khi chưa có mã hồ sơ: đã có mã thì chạy lại sẽ tạo trùng."""
    ra = []
    for hs in ho_so:
        bg, so = store.get(hs.key), chuan_ma_phat_hanh(hs.dau.thua.ma_phat_hanh)
        if (so and bg.trang_thai is TrangThai.CAN_KIEM_TRA and not bg.ma_ho_so
                and bg.ghi_chu.startswith(_ghi_chu_trung_so("")[:-1]) and bg.ghi_chu != _ghi_chu_trung_so(so)):
            store.mark(hs.key, TrangThai.CHO, f'Excel đã đổi sang số phát hành "{so}"')
            ra.append(hs.key)
    return ra


class _DoGio:
    """Bọc port để cộng dồn thời gian các bước gọi lên MPLIS (task 3.5)."""
    BUOC = ("tim_trung", "buoc_hien_tai", "mo_form", "dien", "luu", "chon_gcn", "chuyen_xu_ly", "dien_chuyen_quyen", "hoan_tat", "mo_du_thao", "luu_du_thao", "doc")
    NHAN = {"tim_trung": "Đang tra trùng trên MPLIS…", "buoc_hien_tai": "Đang xem hồ sơ ở bước nào…",
            "dien": "Đang kiểm tra trước khi lưu…", "luu": "Đang lưu hồ sơ…",
            "chon_gcn": "Đang gắn GCN…", "chuyen_xu_ly": "Đang chuyển Thụ lý…", "dien_chuyen_quyen": "Đang điền wizard chuyển quyền…",
            "hoan_tat": "Đang hoàn tất…", "mo_du_thao": "Đang mở Dự thảo GCN…", "luu_du_thao": "Đang tạo QR và lưu dự thảo…",
            "doc": "Đang tra cứu lại để đối chiếu…"}

    def __init__(self, port: MplisPort, bao: Callable[[str], None] = lambda _: None):
        self._port = port
        self.bao = bao  # phần API chạy ngầm không hiện gì trên Chromium: báo bước để người dùng biết tool không đứng
        self.giay: dict[str, float] = {}

    def __getattr__(self, ten: str):
        ham = getattr(self._port, ten)
        if ten not in self.BUOC:
            return ham

        def do(*a, **k):
            if ten in self.NHAN:
                self.bao(self.NHAN[ten])
            dau = perf_counter()
            try:
                return ham(*a, **k)
            finally:
                self.giay[ten] = self.giay.get(ten, 0) + perf_counter() - dau
        return do


class Runner:
    def __init__(self, ho_so: list[HoSo], port: MplisPort, store: StateStore, opts: RunOptions,
                 on_event: EventFn | None = None, should_stop: Callable[[], bool] = lambda: False):
        self.ho_so, self.store, self.opts = list(ho_so), store, opts  # bản sao: quét số có thể thay hồ sơ bằng bản đã đổi số
        self.emit = on_event or (lambda *a: None)
        self._dang = ""  # key hồ sơ đang chạy, để báo bước đúng dòng
        self.port = _DoGio(port, lambda nhan: self._dang and self.emit(self._dang, "Đang chạy", nhan, ""))
        self.should_stop = should_stop
        self._dang_nhap: str | None = None  # tài khoản MPLIS đang đăng nhập, hỏi một lần khi cần

    def _tai_khoan(self) -> str:
        """Tài khoản thật đang đăng nhập MPLIS (người dùng đăng nhập trong trình duyệt); không đọc được thì theo Cài đặt."""
        if self._dang_nhap is None:
            try:
                self._dang_nhap = (self.port.tai_khoan_dang_nhap() or "").strip()
            except HetPhien:
                raise
            except Exception:  # noqa: BLE001
                self._dang_nhap = ""
        return self._dang_nhap or self.opts.tai_khoan.strip()

    def run(self) -> None:
        if not self.opts.dry_run:
            self._quet_thua()
            self._quet_so_phat_hanh()
        for hs in self.ho_so:
            if self.should_stop():
                logger.warning("Dừng theo yêu cầu người dùng")
                break
            self.port.giay.clear()
            self.mot_ho_so(hs)
            if self.port.giay:
                logger.info(f"Thời gian {hs.key}: " + ", ".join(f"{k} {v:.1f}s" for k, v in self.port.giay.items()))

    def _so_da_cap(self, ds: list[str]) -> set[str]:
        try:
            return self.port.so_da_cap(ds)
        except Exception as e:  # noqa: BLE001 — không quét được thì wizard vẫn tự báo khi trùng số
            logger.warning(f"Không kiểm tra được số phát hành trên MPLIS: {type(e).__name__}: {str(e)[:150]}")
            return set()

    def _quet_thua(self) -> None:
        """Đối chiếu thửa và diện tích trên MPLIS cho cả lô trước khi tạo hồ sơ nào; sai thì báo Lỗi, không tạo."""
        bo_qua: set[str] = set()
        for hs in self.ho_so:
            if self.should_stop():
                break
            if self.store.get(hs.key).trang_thai not in (TrangThai.CHO, TrangThai.LOI):
                continue
            try:
                van_de = self.port.kiem_thua(hs)
            except Exception as e:  # noqa: BLE001 — không quét được thì vẫn chạy như cũ, bước điền form tự kiểm diện tích
                logger.warning(f"Không quét được thửa trên MPLIS: {type(e).__name__}: {str(e)[:150]}")
                break  # dừng quét nhưng vẫn bỏ các hồ sơ đã thấy lệch thửa
            if van_de:
                self.store.mark(hs.key, TrangThai.LOI, van_de)
                self.emit(hs.key, "Lỗi", van_de, "")
                bo_qua.add(hs.key)
        self.ho_so = [hs for hs in self.ho_so if hs.key not in bo_qua]

    def _quet_so_phat_hanh(self) -> None:
        """Số phát hành đã cấp thì hỏi số mới trước khi tạo hồ sơ, để wizard không kẹt ở bước GCN với hồ sơ đã lưu."""
        chua_tao = [i for i, hs in enumerate(self.ho_so)
                    if hs.dau.thua.ma_phat_hanh and self.store.get(hs.key).trang_thai in (TrangThai.CHO, TrangThai.LOI)]
        if not chua_tao:
            return
        da_cap = self._so_da_cap([self.ho_so[i].dau.thua.ma_phat_hanh for i in chua_tao])
        bo_qua: set[str] = set()
        for i in chua_tao:
            if self.should_stop():
                break
            hs = self.ho_so[i]
            so = hs.dau.thua.ma_phat_hanh
            trung = so in da_cap
            while trung:
                moi = self.port.hoi_so_moi(f"tờ {hs.dau.thua.so_to}, thửa {hs.dau.thua.so_thua}", so) if self.port.hoi_so_moi else None
                if not moi:
                    note = _ghi_chu_trung_so(so)
                    self.store.mark(hs.key, TrangThai.CAN_KIEM_TRA, note)
                    self.emit(hs.key, "Cần kiểm tra", note, "")
                    bo_qua.add(hs.key)
                    break
                so = chuan_ma_phat_hanh(moi)
                # số đã định cho hồ sơ khác trong lô cũng coi là trùng: không thì hồ sơ sau vỡ ở wizard sau khi đã Lưu
                khac = {chuan_ma_phat_hanh(h.dau.thua.ma_phat_hanh) for j, h in enumerate(self.ho_so) if j != i}
                trung = so in khac or so in self._so_da_cap([so])
            if not trung and so != hs.dau.thua.ma_phat_hanh:
                self.ho_so[i] = _doi_so_phat_hanh(hs, so)
        self.ho_so = [hs for hs in self.ho_so if hs.key not in bo_qua]  # đã báo Cần kiểm tra, không báo thêm "Bỏ qua"

    def mot_ho_so(self, hs: HoSo) -> None:
        self._dang = hs.key
        bg = self.store.get(hs.key)
        lam_tiep = con_lam_tiep(bg, self._tai_khoan() if bg.trang_thai is TrangThai.DA_CHUYEN_NGUOI_KHAC else self.opts.tai_khoan)
        if bg.trang_thai.ket_thuc and not lam_tiep:
            self.emit(hs.key, "Bỏ qua", "Đã xong ở lần chạy trước", bg.ma_ho_so)
            return
        if bg.trang_thai is TrangThai.CAN_KIEM_TRA:
            ly_do = f": {bg.ghi_chu}" if bg.ghi_chu else ""
            # có mã thì nút Chạy lại không làm lại được (tra trùng gặp chính nó): chỉ đúng việc cần làm
            viec = f"Hồ sơ đã có trên MPLIS ({bg.ma_ho_so}): xử lý tiếp trên MPLIS" if bg.ma_ho_so else "Bấm Chạy lại để làm lại"
            self.emit(hs.key, "Bỏ qua", f"Cần người kiểm tra{ly_do}. {viec}", bg.ma_ho_so)
            return
        if bg.trang_thai is TrangThai.LOI and not self.opts.chay_lai_loi:
            self.emit(hs.key, "Bỏ qua", "Lỗi lần trước", "")
            return

        dang_do = bg.trang_thai in MOC_SAU_LUU
        if self.opts.dry_run and (dang_do or bg.trang_thai is TrangThai.DANG_TAO):  # DANG_TAO có thể đã có trên MPLIS
            self.emit(hs.key, "Bỏ qua", "Hồ sơ đã lưu dở trên MPLIS, chạy thử không đụng tới", bg.ma_ho_so)
            return
        thieu = [ten for ten, v in (("Số phát hành", hs.dau.thua.ma_phat_hanh), ("Diện tích xây dựng", hs.dau.nha.dt_xay_dung),
                                    ("Diện tích sàn", hs.dau.nha.dt_san)) if not v]
        if thieu and not self.opts.dry_run and (lam_tiep or bg.trang_thai in (TrangThai.CHO, TrangThai.LOI)):
            note = f"Thiếu {', '.join(thieu)}: wizard bắt buộc có nên không tạo hồ sơ"
            self.store.mark(hs.key, TrangThai.LOI, note)
            self.emit(hs.key, "Lỗi", note, "")
            return

        self.emit(hs.key, "Đang chạy", "", "")
        self.port.trace_start(hs.key)
        try:
            if dang_do:  # đã có mã hồ sơ: đi tiếp từ mốc còn dở, tuyệt đối không tạo mới
                self.port.mo_ho_so(bg.duong_dan)  # kể cả trống: xoá địa chỉ hồ sơ chạy trước, không thì wizard ghi nhầm vào hồ sơ đó
                if bg.trang_thai is TrangThai.DANG_HOAN_TAT:
                    self._sau_luu(hs, bg.ma_ho_so, "")
                else:
                    self._lam_tiep(hs, bg.ma_ho_so, chua_vao_wizard=True)
                self.port.trace_stop(hs.key, keep=False)
                return

            if lam_tiep:
                self._lam_tiep(hs, bg.ma_ho_so, chua_vao_wizard=bg.trang_thai is TrangThai.DA_CHUYEN_NGUOI_KHAC)
                self.port.trace_stop(hs.key, keep=False)
                return

            # 1. Tìm trùng — bắt buộc khi lần trước bị ngắt sau khi bấm Lưu (DANG_TAO)
            if self.opts.tim_trung_truoc or bg.trang_thai is TrangThai.DANG_TAO:
                ma = self.port.tim_trung(hs, hs.key in self.opts.tao_moi_da_tra)
                if ma:
                    if bg.trang_thai is TrangThai.DANG_TAO:  # chính lần trước đã tạo xong
                        self.store.mark(hs.key, TrangThai.DA_LUU, "Tìm lại được sau lần chạy bị ngắt", ma)
                        self._sau_luu(hs, ma, "Xác nhận sau lần chạy bị ngắt")
                    else:
                        self._lam_tiep(hs, ma)
                    self.port.trace_stop(hs.key, keep=False)
                    return

            # 2. Điền form
            self.port.mo_form()
            self.port.dien(hs)

            if self.opts.dry_run:
                anh = self.port.chup(hs.key)
                self.port.huy()
                self.emit(hs.key, "Chạy thử", f"Điền xong, không lưu. Ảnh: {anh}", "")
                self.port.trace_stop(hs.key, keep=False)
                return

            # 3. Lưu → xác nhận
            self.store.mark(hs.key, TrangThai.DANG_TAO, "Đã bấm Lưu, chưa xác nhận")
            ma = self.port.luu()
            if not ma:  # giữ DANG_TAO: lần sau buộc tra trùng trước, không tạo lại
                raise RuntimeError("MPLIS không trả mã hồ sơ sau khi Lưu: kiểm tra trên MPLIS trước khi chạy lại")
            self.store.mark(hs.key, TrangThai.DA_LUU, "Đã lưu, chưa chọn GCN", ma, duong_dan=self.port.dia_chi_ho_so())
            self._sau_luu(hs, ma, "Đã tạo và tra cứu lại khớp")
            self.port.trace_stop(hs.key, keep=False)
        except Exception as e:  # noqa: BLE001 — một hồ sơ lỗi không làm dừng cả lô
            try:
                trace = self.port.trace_stop(hs.key, keep=True)
            except Exception:  # noqa: BLE001 — Chromium đã đóng: vẫn ghi lỗi và chạy tiếp lô
                trace = None
            msg = che_so_trong_chu(ly_do_loi(e))
            # chỉ ghi Lỗi khi chưa bấm Lưu: không đè DANG_TAO, mốc sau Lưu hay trạng thái đã xong
            if not self.opts.dry_run and self.store.get(hs.key).trang_thai in (TrangThai.CHO, TrangThai.LOI):
                self.store.mark(hs.key, TrangThai.LOI, msg)
            logger.exception(f"{hs.key}: lỗi (trace: {trace})")  # không ghi họ tên ra log
            bg = self.store.get(hs.key)  # đã Lưu thì báo kèm mã để file kết quả không mất mã hồ sơ trên MPLIS
            nhan = "Cần kiểm tra" if bg.trang_thai is TrangThai.CAN_KIEM_TRA else "Lỗi"
            self.emit(hs.key, nhan, f"{msg}" + (f" · trace: {trace}" if trace else ""), bg.ma_ho_so)
            try:
                self.port.ve_trang_dau()
            except Exception:  # noqa: BLE001
                pass

    def _lam_tiep(self, hs: HoSo, ma: str, chua_vao_wizard: bool = False) -> None:
        """Hồ sơ đã có trên MPLIS: xem nó đang ở bước nào rồi làm tiếp từ đó, không tạo mới. Chạy thử chỉ báo, không ghi gì."""
        try:
            buoc = self.port.buoc_hien_tai(hs, ma)
        except KhongDungApi:
            buoc = None
            if self.store.get(hs.key).trang_thai in MOC_SAU_LUU:  # không hỏi được MPLIS: theo mốc đã lưu
                self._sau_luu(hs, ma, "Hoàn tất phần còn dở")
                return
        moc = MOC_THEO_BUOC.get(buoc)
        if buoc is BuocHoSo.THU_LY and chua_vao_wizard and self._tai_khoan():
            moc = TrangThai.DA_CHUYEN_XU_LY
        if moc and self.opts.dry_run:
            self.emit(hs.key, "Chạy thử", f"Hồ sơ {ma} {buoc}. Chạy thật sẽ làm tiếp, không tạo mới", ma)
        elif moc:
            self.store.mark(hs.key, moc, f"Làm tiếp hồ sơ {buoc}", ma, duong_dan=self.port.dia_chi_ho_so())
            self._sau_luu(hs, ma, f"Làm tiếp hồ sơ đã có ({buoc})")
        elif buoc is BuocHoSo.THU_LY:
            # ponytail: không biết wizard đã nhập dở chưa (có thể do máy khác) nên chưa tự làm; bỏ chặn khi đã xem MPLIS hiện gì ở wizard dở
            note = THU_LY_CHUA_RO
            if not self.opts.dry_run:
                self.store.mark(hs.key, TrangThai.CAN_KIEM_TRA, note, ma)
            self.emit(hs.key, "Cần kiểm tra", note, ma)
        else:
            note = f"Đã có trên MPLIS, {buoc}" if buoc else CO_SAN_CHUA_RO
            if not self.opts.dry_run:
                self.store.mark(hs.key, TrangThai.DA_CO_SAN, note, ma)
            self.emit(hs.key, "Đã có sẵn", note, ma)

    def _sau_luu(self, hs: HoSo, ma: str, note_ok: str) -> None:
        if self.store.get(hs.key).trang_thai is TrangThai.DA_LUU:
            self.port.chon_gcn(hs, ma)
            self.store.mark(hs.key, TrangThai.DA_CHON_GCN, "Đã chọn GCN, chưa chuyển xử lý", ma)
        if self.store.get(hs.key).trang_thai is TrangThai.DA_CHON_GCN:
            nhan = self.port.chuyen_xu_ly(hs, ma)
            tk = self._tai_khoan()
            if not tk or (nhan or "").strip().casefold() != tk.casefold():
                note = f"Đã chuyển cho {nhan}" + ("" if tk else "; chưa biết tài khoản đăng nhập nên không làm wizard: "
                                                             "khai ở Cài đặt → Tài khoản của tôi")
                self.store.mark(hs.key, TrangThai.DA_CHUYEN_NGUOI_KHAC, note, ma)
                self.emit(hs.key, "Đã chuyển", note, ma)
                return
            self.store.mark(hs.key, TrangThai.DA_CHUYEN_XU_LY, "Đã chuyển Thụ lý, chưa làm wizard", ma)
        if self.store.get(hs.key).trang_thai is TrangThai.DANG_HOAN_TAT:
            note = "Bị ngắt lúc Hoàn tất: kiểm tra tay trên MPLIS, không tự bấm lại"
            self.store.mark(hs.key, TrangThai.CAN_KIEM_TRA, note, ma)
            self.emit(hs.key, "Cần kiểm tra", note, ma)
            return
        try:
            # ghi mốc trước khi vào wizard: bị tắt ngang thì lần sau chuyển người kiểm tra, không làm lại wizard từ đầu
            self.store.mark(hs.key, TrangThai.DANG_HOAN_TAT, "Đang làm wizard, chưa Hoàn tất", ma)
            self.port.dien_chuyen_quyen(hs, ma)
            self.store.mark(hs.key, TrangThai.DANG_HOAN_TAT, "Đã điền wizard, sắp Hoàn tất", ma)
            self.port.hoan_tat(hs, ma)
        except SoPhatHanhTrung as e:
            note = _ghi_chu_trung_so(e)
            self.store.mark(hs.key, TrangThai.CAN_KIEM_TRA, note, ma)
            self.emit(hs.key, "Cần kiểm tra", note, ma)
            return
        except Exception as e:
            if not self.port.wizard_da_ghi():  # Bước 1 chưa gửi đi: trên MPLIS wizard vẫn trống, chạy lại làm từ đầu wizard được
                self.store.mark(hs.key, TrangThai.DA_CHUYEN_XU_LY, "Wizard lỗi khi chưa ghi gì, chạy lại sẽ làm tiếp", ma)
                raise
            # wizard ghi dần lên máy chủ nên chạy lại có thể ghi lặp: để người kiểm tra
            self.store.mark(hs.key, TrangThai.CAN_KIEM_TRA, che_so_trong_chu(f"Wizard dở: {str(e).splitlines()[0][:150]}"), ma)
            raise
        try:
            self.port.mo_du_thao(hs, ma)
        except Exception as e:
            # đã Hoàn tất trên MPLIS rồi: không mở được dự thảo thì chỉ ghi chú, người dùng mở tay
            note_ok = f"{note_ok}; chưa mở được Dự thảo GCN: {che_so_trong_chu(str(e).splitlines()[0][:100])}"
        else:
            try:
                self.port.luu_du_thao(hs, ma)
            except Exception as e:
                note_ok = f"{note_ok}; chưa tạo QR/Lưu dự thảo: {che_so_trong_chu(str(e).splitlines()[0][:100])}"
        self._xac_nhan(hs, ma, note_ok)

    def _xac_nhan(self, hs: HoSo, ma: str, note_ok: str) -> None:
        lech = so_sanh(hs, self.port.doc(hs, ma))
        if lech:
            note = che_so_trong_chu("; ".join(f"{k}: web='{w}' excel='{x}'" for k, (w, x) in lech.items()))
            self.store.mark(hs.key, TrangThai.CAN_KIEM_TRA, note, ma)
            self.emit(hs.key, "Cần kiểm tra", note, ma)
        else:
            self.store.mark(hs.key, TrangThai.THANH_CONG, note_ok, ma)
            self.emit(hs.key, "Thành công", note_ok, ma)
