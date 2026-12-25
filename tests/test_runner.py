"""Runner với MPLIS giả: chống trùng, bị ngắt sau Lưu, lệch khi tra cứu lại, chạy thử."""
import pytest
from loguru import logger

from tiep_nhan.core.runner import DA_TRA_CO_SAN, Runner, RunOptions, con_lam_tiep, mo_lai_doi_so
from tiep_nhan.core.state import StateStore, TrangThai
from tiep_nhan.domain.gom_ho_so import gom
from tiep_nhan.domain.rules import kiem_tra_file
from tiep_nhan.infra.excel_in import read_phieu
from tiep_nhan.mplis.fake import FakeMplis
from tiep_nhan.mplis.port import BuocHoSo, KhongDungApi


@pytest.fixture
def ho_so(mau):
    rows, _ = kiem_tra_file(read_phieu(mau))
    # chạy thật bắt buộc có số phát hành (wizard cần); file mẫu cố ý để trống ở vài dòng
    return [h if h.dau.thua.ma_phat_hanh else _voi_so(h, f"AA {i:08d}") for i, h in enumerate(gom(rows), 1)]


@pytest.fixture
def store(tmp_path):
    return StateStore(tmp_path / "s.sqlite3")


def run(ho_so, port, store, dry=False):
    events = []
    Runner(ho_so, port, store, RunOptions(dry_run=dry, tai_khoan="toi"), on_event=lambda *e: events.append(e)).run()
    return events


def test_chay_that_thanh_cong(ho_so, store):
    port = FakeMplis()
    run(ho_so, port, store)
    assert port.so_lan_luu == 3
    assert all(store.get(h.key).trang_thai is TrangThai.THANH_CONG for h in ho_so)
    assert all(store.get(h.key).ma_ho_so for h in ho_so)


def test_chay_lai_khong_tao_trung(ho_so, store):
    port = FakeMplis()
    run(ho_so, port, store)
    run(ho_so, port, store)
    assert port.so_lan_luu == 3


def test_chay_thu_khong_luu(ho_so, store):
    port = FakeMplis()
    ev = run(ho_so, port, store, dry=True)
    assert port.so_lan_luu == 0
    assert [e[1] for e in ev if e[1] != "Đang chạy"] == ["Chạy thử"] * 3
    assert all(store.get(h.key).trang_thai is TrangThai.CHO for h in ho_so)


def test_da_co_san_tren_mplis(ho_so, store):
    port = FakeMplis()
    run(ho_so[:1], port, store)
    store.reset(ho_so[0].key)              # máy khác / mất file trạng thái
    run(ho_so[:1], port, store)
    assert port.so_lan_luu == 1
    assert store.get(ho_so[0].key).trang_thai is TrangThai.DA_CO_SAN


def test_ngat_sau_khi_luu_roi_chay_lai(ho_so, store):
    port = FakeMplis(ngat_sau_luu={ho_so[0].key})
    run(ho_so[:1], port, store)
    assert store.get(ho_so[0].key).trang_thai is TrangThai.DANG_TAO
    run(ho_so[:1], port, store)
    assert port.so_lan_luu == 1             # KHÔNG tạo lần hai
    assert store.get(ho_so[0].key).trang_thai is TrangThai.THANH_CONG


def test_lech_khi_tra_cuu_lai(ho_so, store):
    port = FakeMplis(lech_khi_doc={ho_so[0].key})
    run(ho_so[:1], port, store)
    bg = store.get(ho_so[0].key)
    assert bg.trang_thai is TrangThai.CAN_KIEM_TRA and "dien_tich" in bg.ghi_chu
    run(ho_so[:1], port, store)
    assert port.so_lan_luu == 1             # Cần kiểm tra thì không tự chạy lại


def test_sau_luu_chon_gcn_roi_chuyen_xu_ly(ho_so, store):
    port = FakeMplis()
    run(ho_so[:1], port, store)
    assert port.goi == ["luu", "chon_gcn", "chuyen_xu_ly", "dien_chuyen_quyen", "hoan_tat", "mo_du_thao", "luu_du_thao"]
    assert store.get(ho_so[0].key).trang_thai is TrangThai.THANH_CONG


def test_chay_thu_khong_chon_gcn(ho_so, store):
    port = FakeMplis()
    run(ho_so[:1], port, store, dry=True)
    assert port.goi == []


def test_ngat_sau_luu_van_chon_gcn_mot_lan(ho_so, store):
    port = FakeMplis(ngat_sau_luu={ho_so[0].key})
    run(ho_so[:1], port, store)
    run(ho_so[:1], port, store)
    assert port.goi == ["luu", "chon_gcn", "chuyen_xu_ly", "dien_chuyen_quyen", "hoan_tat", "mo_du_thao", "luu_du_thao"]


def test_loi_khi_chon_gcn_chay_lai_khong_tao_ho_so_moi(ho_so, store):
    port = FakeMplis(loi_chon_gcn={ho_so[0].key})
    run(ho_so[:1], port, store)
    bg = store.get(ho_so[0].key)
    assert bg.trang_thai is TrangThai.DA_LUU and bg.ma_ho_so
    run(ho_so[:1], port, store)
    assert port.goi == ["luu", "chon_gcn", "chon_gcn", "chuyen_xu_ly", "dien_chuyen_quyen", "hoan_tat", "mo_du_thao", "luu_du_thao"]
    assert store.get(ho_so[0].key).trang_thai is TrangThai.THANH_CONG


def test_loi_khi_chuyen_khong_chon_gcn_lan_hai(ho_so, store):
    port = FakeMplis(loi_chuyen={ho_so[0].key})
    run(ho_so[:1], port, store)
    assert store.get(ho_so[0].key).trang_thai is TrangThai.DA_CHON_GCN
    run(ho_so[:1], port, store)
    assert port.goi == ["luu", "chon_gcn", "chuyen_xu_ly", "chuyen_xu_ly", "dien_chuyen_quyen", "hoan_tat", "mo_du_thao", "luu_du_thao"]
    assert store.get(ho_so[0].key).trang_thai is TrangThai.THANH_CONG


def test_chay_thu_bo_qua_ho_so_dang_do(ho_so, store):
    port = FakeMplis(loi_chon_gcn={ho_so[0].key})
    run(ho_so[:1], port, store)
    ev = run(ho_so[:1], port, store, dry=True)
    assert port.goi == ["luu", "chon_gcn"]
    assert ev[-1][1] == "Bỏ qua"


def test_loi_trong_wizard_can_nguoi_kiem_tra_khong_chay_lai(ho_so, store):
    port = FakeMplis(loi_chuyen_quyen={ho_so[0].key})
    run(ho_so[:1], port, store)
    assert store.get(ho_so[0].key).trang_thai is TrangThai.CAN_KIEM_TRA
    run(ho_so[:1], port, store)
    assert port.goi == ["luu", "chon_gcn", "chuyen_xu_ly", "dien_chuyen_quyen"]


def test_loi_khi_hoan_tat_khong_bam_lai(ho_so, store):
    port = FakeMplis(loi_hoan_tat={ho_so[0].key})
    run(ho_so[:1], port, store)
    assert store.get(ho_so[0].key).trang_thai is TrangThai.CAN_KIEM_TRA
    run(ho_so[:1], port, store)
    assert port.goi.count("hoan_tat") == 1


def test_loi_khi_mo_du_thao_van_thanh_cong_co_ghi_chu(ho_so, store):
    port = FakeMplis(loi_du_thao={ho_so[0].key})
    run(ho_so[:1], port, store)
    bg = store.get(ho_so[0].key)
    assert bg.trang_thai is TrangThai.THANH_CONG and "Dự thảo" in bg.ghi_chu


def test_loi_khi_mo_du_thao_thi_khong_luu_du_thao(ho_so, store):
    port = FakeMplis(loi_du_thao={ho_so[0].key})
    run(ho_so[:1], port, store)
    assert "luu_du_thao" not in port.goi


def test_loi_khi_luu_du_thao_van_thanh_cong_co_ghi_chu(ho_so, store):
    port = FakeMplis(loi_luu_du_thao={ho_so[0].key})
    run(ho_so[:1], port, store)
    bg = store.get(ho_so[0].key)
    assert bg.trang_thai is TrangThai.THANH_CONG and "Lưu dự thảo" in bg.ghi_chu


def test_loi_hoan_tat_khong_mo_du_thao(ho_so, store):
    port = FakeMplis(loi_hoan_tat={ho_so[0].key})
    run(ho_so[:1], port, store)
    assert "mo_du_thao" not in port.goi


def test_ngat_giua_hoan_tat_chuyen_can_kiem_tra(ho_so, store):
    store.mark(ho_so[0].key, TrangThai.DANG_HOAN_TAT, "giả lập tắt máy", "HS-9")
    port = FakeMplis()
    run(ho_so[:1], port, store)
    assert port.goi == []
    assert store.get(ho_so[0].key).trang_thai is TrangThai.CAN_KIEM_TRA


def test_chuyen_xong_chay_lai_chi_lam_wizard(ho_so, store):
    store.mark(ho_so[0].key, TrangThai.DA_CHUYEN_XU_LY, "giả lập", "HS-9")
    port = FakeMplis(da_co={"HS-9": {}}, buoc=BuocHoSo.THU_LY)
    port.doc = lambda hs, ma: __import__("tiep_nhan.mplis.port", fromlist=["gia_tri_so_khop"]).gia_tri_so_khop(hs)
    run(ho_so[:1], port, store)
    assert port.goi == ["dien_chuyen_quyen", "hoan_tat", "mo_du_thao", "luu_du_thao"]
    assert store.get(ho_so[0].key).trang_thai is TrangThai.THANH_CONG


def test_luu_ghi_nho_dia_chi_ho_so(ho_so, store):
    port = FakeMplis(loi_chon_gcn={ho_so[0].key})
    run(ho_so[:1], port, store)
    assert store.get(ho_so[0].key).duong_dan == "fake://HS-0001"


def test_chay_lai_mo_dung_ho_so_truoc_khi_di_tiep(ho_so, store):
    port = FakeMplis(loi_chon_gcn={ho_so[0].key})
    run(ho_so[:1], port, store)
    assert port.mo_lai == []
    run(ho_so[:1], port, store)
    assert port.mo_lai == ["fake://HS-0001"]


def test_du_lieu_trang_thai_cu_van_doc_duoc(tmp_path):
    import sqlite3
    f = tmp_path / "cu.sqlite3"
    db = sqlite3.connect(f)
    db.execute("CREATE TABLE ho_so (key TEXT PRIMARY KEY, trang_thai TEXT NOT NULL, ma_ho_so TEXT NOT NULL DEFAULT '', ghi_chu TEXT NOT NULL DEFAULT '', so_lan INTEGER NOT NULL DEFAULT 0, cap_nhat TEXT NOT NULL)")
    db.execute("INSERT INTO ho_so VALUES ('k', 'da_luu', 'HS-1', '', 1, 'x')")
    db.commit(); db.close()
    s = StateStore(f)
    assert s.get("k").duong_dan == ""
    s.mark("k", TrangThai.DA_LUU, "", "HS-1", duong_dan="url")
    s.mark("k", TrangThai.DA_CHON_GCN, "", "HS-1")
    assert s.get("k").duong_dan == "url"


def test_chuyen_cho_nguoi_khac_thi_dung_va_khong_lam_lai(ho_so, store):
    port = FakeMplis(tai_khoan_chuyen="ndanh.tnmt")
    ev = run(ho_so[:1], port, store)
    assert store.get(ho_so[0].key).trang_thai is TrangThai.DA_CHUYEN_NGUOI_KHAC
    assert "dien_chuyen_quyen" not in port.goi
    assert ev[-1][1:3] == ("Đã chuyển", "Đã chuyển cho ndanh.tnmt")
    assert run(ho_so[:1], port, store)[-1][1] == "Bỏ qua"
    assert port.so_lan_luu == 1 and port.goi.count("chuyen_xu_ly") == 1


def test_chua_khai_tai_khoan_thi_khong_tu_lam_wizard(ho_so, store):
    port = FakeMplis()
    Runner(ho_so[:1], port, store, RunOptions(dry_run=False)).run()
    assert store.get(ho_so[0].key).trang_thai is TrangThai.DA_CHUYEN_NGUOI_KHAC
    assert "dien_chuyen_quyen" not in port.goi


def test_lich_su_lo_moi_nhat_truoc(store):
    store.ghi_lo("a.xlsx", "Chạy thử", 3, "3 Chạy thử", ["k1|to3|thua1"])
    store.ghi_lo("b.xlsx", "Chạy thật", 1, "1 Lỗi", ["k2"])
    ds = store.ds_lo()
    assert [x["file"] for x in ds] == ["b.xlsx", "a.xlsx"] and ds[1]["keys"] == ["k1|to3|thua1"]


def test_trung_so_phat_hanh_bao_can_kiem_tra_va_khong_bam_lai(ho_so, store):
    port = FakeMplis(so_phat_hanh_trung={ho_so[0].key})
    ev = run(ho_so[:1], port, store)
    bg = store.get(ho_so[0].key)
    assert bg.trang_thai is TrangThai.CAN_KIEM_TRA and bg.ghi_chu == "Cần kiểm tra lại số phát hành \"AA 1\""
    assert ev[-1][1:3] == ("Cần kiểm tra", "Cần kiểm tra lại số phát hành \"AA 1\"")
    assert "hoan_tat" not in port.goi
    run(ho_so[:1], port, store)
    assert port.goi.count("dien_chuyen_quyen") == 1 and port.so_lan_luu == 1


def test_ghi_thoi_gian_tung_buoc(ho_so, store):
    dong: list[str] = []
    h = logger.add(lambda m: dong.append(str(m)), format="{message}")
    run(ho_so[:1], FakeMplis(), store)
    logger.remove(h)
    tg = [x for x in dong if x.startswith("Thời gian")]
    assert len(tg) == 1 and ho_so[0].key in tg[0]
    assert all(b in tg[0] for b in ("mo_form", "dien", "luu", "chon_gcn", "chuyen_xu_ly", "dien_chuyen_quyen", "hoan_tat", "mo_du_thao", "luu_du_thao", "doc"))


def _voi_so(hs, so):
    d = hs.dong[0]
    return hs.model_copy(update={"dong": (d.model_copy(update={"thua": d.thua.model_copy(update={"ma_phat_hanh": so})}),) + hs.dong[1:]})


def _mo_ta(hs):
    return f"tờ {hs.dau.thua.so_to}, thửa {hs.dau.thua.so_thua}"


def test_so_da_cap_thi_hoi_so_moi_truoc_khi_tao_va_wizard_dung_so_moi(ho_so, store):
    ds = [_voi_so(ho_so[0], "AA 1"), _voi_so(ho_so[1], "AA 2"), ho_so[2]]
    hoi = []
    port = FakeMplis(so_da_cap_san={"AA 1"}, hoi_so_moi=lambda mo_ta, so: hoi.append((mo_ta, so)) or "ab 9")
    run(ds, port, store)
    assert hoi == [(_mo_ta(ds[0]), "AA 1")]
    assert port.so_da_quet == ["AA 1", "AA 2", ho_so[2].dau.thua.ma_phat_hanh, "AB 9"]  # quét cả lô trước, rồi kiểm số mới
    assert port.so_dung == {ds[0].key: "AB 9", ds[1].key: "AA 2", ds[2].key: ho_so[2].dau.thua.ma_phat_hanh}
    assert all(store.get(h.key).trang_thai is TrangThai.THANH_CONG for h in ds)


def test_so_da_cap_ma_bo_qua_thi_khong_tao_gi(ho_so, store):
    ds = [_voi_so(ho_so[0], "AA 1")]
    port = FakeMplis(so_da_cap_san={"AA 1"}, hoi_so_moi=lambda *_: None)
    ev = run(ds, port, store)
    bg = store.get(ds[0].key)
    assert bg.trang_thai is TrangThai.CAN_KIEM_TRA and bg.ghi_chu == 'Cần kiểm tra lại số phát hành "AA 1"' and not bg.ma_ho_so
    assert port.so_lan_luu == 0 and [e[1] for e in ev] == ["Cần kiểm tra"]


def test_so_moi_cung_da_cap_thi_hoi_lai(ho_so, store):
    ds = [_voi_so(ho_so[0], "AA 1")]
    tra_loi = iter(["AB 1", "AB 2"])
    port = FakeMplis(so_da_cap_san={"AA 1", "AB 1"}, hoi_so_moi=lambda *_: next(tra_loi))
    run(ds, port, store)
    assert port.so_dung[ds[0].key] == "AB 2" and store.get(ds[0].key).trang_thai is TrangThai.THANH_CONG


def test_chay_thu_khong_quet_so_phat_hanh(ho_so, store):
    port = FakeMplis(so_da_cap_san={"AA 1"})
    run([_voi_so(ho_so[0], "AA 1")], port, store, dry=True)
    assert port.so_da_quet == []


def test_khong_quet_duoc_van_chay_tiep(ho_so, store):
    ds = [_voi_so(ho_so[0], "AA 1")]
    port = FakeMplis(loi_quet=True)
    run(ds, port, store)
    assert store.get(ds[0].key).trang_thai is TrangThai.THANH_CONG


def test_ho_so_da_co_ma_khong_quet_lai(ho_so, store):
    ds = [_voi_so(ho_so[0], "AA 1")]
    store.mark(ds[0].key, TrangThai.DA_CHUYEN_XU_LY, "dở", "HS-X")
    port = FakeMplis(so_da_cap_san={"AA 1"})
    run(ds, port, store)
    assert port.so_da_quet == []


def test_xoa_lich_su_lo_khong_xoa_trang_thai_ho_so(store):
    store.ghi_lo("a.xlsx", "Chạy thử", 1, "1 Chạy thử", ["k1"])
    store.ghi_lo("b.xlsx", "Chạy thật", 1, "1 Thành công", ["k2"])
    store.mark("k2", TrangThai.THANH_CONG, "xong", "HS-1")
    cu = store.ds_lo()
    store.xoa_lo(next(x["id"] for x in cu if x["file"] == "b.xlsx"))
    assert [x["file"] for x in store.ds_lo()] == ["a.xlsx"]
    assert store.get("k2").trang_thai is TrangThai.THANH_CONG  # trạng thái giữ lại để không tạo trùng
    store.xoa_het_lo()
    assert store.ds_lo() == [] and store.get("k2").ma_ho_so == "HS-1"



class _FakeGhiMoc(FakeMplis):
    """Ghi lại trạng thái trong store ngay lúc wizard bắt đầu."""
    store = None
    moc: list = []

    def dien_chuyen_quyen(self, hs, ma_ho_so):
        self.moc.append(self.store.get(hs.key).trang_thai)
        super().dien_chuyen_quyen(hs, ma_ho_so)


def test_chay_thu_khong_dong_toi_ho_so_dang_tao(ho_so, store):
    port = FakeMplis(ngat_sau_luu={ho_so[0].key})
    run(ho_so[:1], port, store)
    assert store.get(ho_so[0].key).trang_thai is TrangThai.DANG_TAO
    port.goi.clear()
    ev = run(ho_so[:1], port, store, dry=True)
    assert port.goi == [] and store.get(ho_so[0].key).trang_thai is TrangThai.DANG_TAO
    assert ev[-1][1] == "Bỏ qua"


def test_chay_thu_thay_trung_khong_ghi_trang_thai(ho_so, store):
    port = FakeMplis()
    run(ho_so[:1], port, store)
    store.reset(ho_so[0].key)
    ev = run(ho_so[:1], port, store, dry=True)
    assert ev[-1][1] == "Đã có sẵn" and store.get(ho_so[0].key).trang_thai is TrangThai.CHO


def test_bat_dau_wizard_da_ghi_moc_de_bi_ngat_khong_lam_lai(ho_so, store):
    port = _FakeGhiMoc()
    port.store, port.moc = store, []
    run(ho_so[:1], port, store)
    assert port.moc == [TrangThai.DANG_HOAN_TAT]


def test_thieu_truong_wizard_bat_buoc_thi_khong_tao(ho_so, store):
    d = ho_so[0].dong[0]
    thieu = ho_so[0].model_copy(update={"dong": (d.model_copy(update={"nha": d.nha.model_copy(update={"dt_xay_dung": None})}),)})
    port = FakeMplis()
    ev = run([thieu], port, store)
    bg = store.get(thieu.key)
    assert port.so_lan_luu == 0 and bg.trang_thai is TrangThai.LOI and "Diện tích xây dựng" in bg.ghi_chu
    assert ev[-1][1] == "Lỗi"


class _FakeDocLech(FakeMplis):
    def doc(self, hs, ma_ho_so):
        return dict(super().doc(hs, ma_ho_so), cccd_nop="001234567890")


def test_ghi_chu_lech_khong_luu_cccd_day_du(ho_so, store):
    port = _FakeDocLech()
    run(ho_so[:1], port, store)
    bg = store.get(ho_so[0].key)
    assert bg.trang_thai is TrangThai.CAN_KIEM_TRA and "001234567890" not in bg.ghi_chu and "0012•••890" in bg.ghi_chu


def test_tai_khoan_khac_chu_hoa_van_la_cua_minh(ho_so, store):
    port = FakeMplis(tai_khoan_chuyen="LtMung.NNMT")
    Runner(ho_so[:1], port, store, RunOptions(dry_run=False, tai_khoan=" ltmung.nnmt ")).run()
    assert "dien_chuyen_quyen" in port.goi and store.get(ho_so[0].key).trang_thai is TrangThai.THANH_CONG


def test_quet_thua_truoc_khi_tao_thua_sai_thi_khong_tao(ho_so, store):
    port = FakeMplis(loi_thua={ho_so[0].key: "Diện tích trên MPLIS (107,5) khác Excel (84)"})
    ev = run(ho_so, port, store)
    bg = store.get(ho_so[0].key)
    assert bg.trang_thai is TrangThai.LOI and "107,5" in bg.ghi_chu and port.so_lan_luu == 2
    assert [e[1] for e in ev if e[0] == ho_so[0].key] == ["Lỗi"]
    assert all(store.get(h.key).trang_thai is TrangThai.THANH_CONG for h in ho_so[1:])


def test_khong_quet_duoc_thua_van_chay_nhu_cu(ho_so, store):
    port = FakeMplis(loi_kiem_thua=True)
    run(ho_so, port, store)
    assert port.so_lan_luu == 3


def test_chay_thu_khong_quet_thua(ho_so, store):
    port = FakeMplis(loi_thua={ho_so[0].key: "Không thấy thửa"})
    run(ho_so, port, store, dry=True)
    assert store.get(ho_so[0].key).trang_thai is TrangThai.CHO


def test_lich_su_luu_che_do_gom_va_sheet(store):
    store.ghi_lo("a.xlsx", "Chạy thử", 1, "1 Chạy thử", ["k1"], che_do_gom="theo_ma_dau_vao", sheet="Phieu chuyen")
    x = store.ds_lo()[0]
    assert x["che_do_gom"] == "theo_ma_dau_vao" and x["sheet"] == "Phieu chuyen"


def test_file_trang_thai_cu_chua_co_cot_che_do_gom_van_doc_duoc(tmp_path):
    import sqlite3
    db = tmp_path / "cu.sqlite3"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE lo (id INTEGER PRIMARY KEY AUTOINCREMENT, thoi_gian TEXT NOT NULL, file TEXT NOT NULL, che_do TEXT NOT NULL,"
              " so_ho_so INTEGER NOT NULL, tom_tat TEXT NOT NULL, keys TEXT NOT NULL)")
    c.execute("INSERT INTO lo(thoi_gian, file, che_do, so_ho_so, tom_tat, keys) VALUES ('2026-11-01T08:00:00','b.xlsx','Chạy thật',2,'2 Thành công','[]')")
    c.commit()
    c.close()
    x = StateStore(db).ds_lo()[0]
    assert x["file"] == "b.xlsx" and x["che_do_gom"] == "" and x["sheet"] == ""


def test_log_loi_khong_ghi_ho_ten(ho_so, store):
    dong = []
    sink = logger.add(dong.append, format="{message}")
    try:
        run(ho_so[:1], FakeMplis(loi_chuyen_quyen={ho_so[0].key}), store)
    finally:
        logger.remove(sink)
    assert dong and not any(n.ho_ten in m for m in dong for n in ho_so[0].dau.nguoi)


def test_ghi_chu_loi_khong_kem_ten_lop_loi(ho_so, store):
    ev = []
    Runner(ho_so[:1], FakeMplis(loi_chon_gcn={ho_so[0].key}), store, RunOptions(dry_run=False), on_event=lambda *a: ev.append(a)).run()
    loi = [a[2] for a in ev if a[1] == "Lỗi"]
    assert loi and loi[0].startswith("lỗi giả lập khi chọn GCN")


def test_bao_buoc_dang_lam_len_giao_dien(ho_so, store):
    ev = run(ho_so[:1], FakeMplis(), store)
    buoc = [e[2] for e in ev if e[1] == "Đang chạy" and e[2]]
    assert "Đang lưu hồ sơ…" in buoc and "Đang chuyển Thụ lý…" in buoc and buoc.index("Đang lưu hồ sơ…") < buoc.index("Đang chuyển Thụ lý…")


def test_bo_qua_can_kiem_tra_hien_ly_do_goc(ho_so, store):
    store.mark(ho_so[0].key, TrangThai.CAN_KIEM_TRA, 'Cần kiểm tra lại số phát hành "AA 1"')
    ev = run(ho_so[:1], FakeMplis(), store)
    note = next(e[2] for e in ev if e[1] == "Bỏ qua")
    assert 'số phát hành "AA 1"' in note and "Chạy lại" in note


def test_bo_qua_can_kiem_tra_da_co_ma_thi_chi_xu_ly_tren_mplis(ho_so, store):
    store.mark(ho_so[0].key, TrangThai.CAN_KIEM_TRA, "Wizard dở", "120311")
    note = next(e[2] for e in run(ho_so[:1], FakeMplis(), store) if e[1] == "Bỏ qua")
    assert "Wizard dở" in note and "120311" in note and "Chạy lại" not in note


def test_doi_so_phat_hanh_trong_excel_thi_chay_lai_bang_so_moi(ho_so, store):
    cu, moi = _voi_so(ho_so[0], "AA 1"), _voi_so(ho_so[0], "AB 9")
    port = FakeMplis(so_da_cap_san={"AA 1"})
    run([cu], port, store)
    assert mo_lai_doi_so([cu], store) == []  # Excel vẫn ghi số cũ: giữ Cần kiểm tra
    assert store.get(cu.key).trang_thai is TrangThai.CAN_KIEM_TRA
    assert mo_lai_doi_so([moi], store) == [moi.key]
    run([moi], port, store)
    assert store.get(moi.key).trang_thai is TrangThai.THANH_CONG and port.so_dung[moi.key] == "AB 9" and port.so_lan_luu == 1


@pytest.mark.parametrize(("tt", "ghi_chu", "ma"), [
    (TrangThai.CAN_KIEM_TRA, 'Cần kiểm tra lại số phát hành "AA 1"', "120311"),  # đã có hồ sơ trên MPLIS
    (TrangThai.CAN_KIEM_TRA, "Wizard dở", ""),
    (TrangThai.DA_CHON_GCN, "Đã chọn GCN, chưa chuyển xử lý", "120311"),
    (TrangThai.DANG_TAO, "Đã bấm Lưu, chưa xác nhận", "")])
def test_doi_so_khong_mo_lai_ho_so_co_the_da_tao(ho_so, store, tt, ghi_chu, ma):
    hs = _voi_so(ho_so[0], "AB 9")
    store.mark(hs.key, tt, ghi_chu, ma)
    assert mo_lai_doi_so([hs], store) == [] and store.get(hs.key).trang_thai is tt


def test_xoa_trong_so_phat_hanh_thi_khong_mo_lai(ho_so, store):
    hs = _voi_so(ho_so[0], None)
    store.mark(hs.key, TrangThai.CAN_KIEM_TRA, 'Cần kiểm tra lại số phát hành "AA 1"')
    assert mo_lai_doi_so([hs], store) == []


class _FakeQuet(FakeMplis):
    """kiem_thua ném lỗi với các key chỉ định; ghi lại key đã quét."""
    def __init__(self, loi_key=(), **k):
        super().__init__(**k)
        self.loi_key, self.da_kiem = set(loi_key), []

    def kiem_thua(self, hs):
        self.da_kiem.append(hs.key)
        if hs.key in self.loi_key:
            raise RuntimeError("lỗi giả lập khi tìm thửa")
        return super().kiem_thua(hs)


def test_quet_thua_loi_giua_chung_van_bo_ho_so_lech_thua(ho_so, store):
    port = _FakeQuet(loi_key={ho_so[1].key}, loi_thua={ho_so[0].key: "Không thấy thửa"})
    run(ho_so, port, store)
    assert store.get(ho_so[0].key).trang_thai is TrangThai.LOI and port.so_lan_luu == 2


class _FakeTraceLoi(FakeMplis):
    def trace_stop(self, key, keep):
        raise RuntimeError("Chromium đã đóng")


def test_trace_stop_loi_sau_thanh_cong_khong_de_trang_thai(ho_so, store):
    port = _FakeTraceLoi()
    ev = run(ho_so[:2], port, store)
    assert all(store.get(h.key).trang_thai is TrangThai.THANH_CONG for h in ho_so[:2])
    assert port.so_lan_luu == 2 and [e[0] for e in ev if e[1] == "Lỗi"] == [h.key for h in ho_so[:2]]  # không dừng cả lô


def test_loi_sau_luu_bao_kem_ma_ho_so(ho_so, store):
    ev = run(ho_so[:1], FakeMplis(loi_chon_gcn={ho_so[0].key}), store)
    assert ev[-1][1] == "Lỗi" and ev[-1][3] == store.get(ho_so[0].key).ma_ho_so == "HS-0001"


def test_loi_wizard_bao_can_kiem_tra_kem_ma(ho_so, store):
    ev = run(ho_so[:1], FakeMplis(loi_chuyen_quyen={ho_so[0].key}), store)
    assert ev[-1][1] == "Cần kiểm tra" and ev[-1][3] == "HS-0001"


class _FakeMaRong(FakeMplis):
    def luu(self):
        super().luu()
        return ""


def test_luu_khong_tra_ma_thi_giu_dang_tao(ho_so, store):
    port = _FakeMaRong()
    run(ho_so[:1], port, store)
    assert store.get(ho_so[0].key).trang_thai is TrangThai.DANG_TAO and "chon_gcn" not in port.goi


def test_so_moi_trung_so_ho_so_khac_trong_lo_thi_hoi_lai(ho_so, store):
    ds = [_voi_so(ho_so[0], "AA 1"), _voi_so(ho_so[1], "AA 2")]
    tra_loi = iter(["aa 2", "AB 9"])
    port = FakeMplis(so_da_cap_san={"AA 1"}, hoi_so_moi=lambda *_: next(tra_loi))
    run(ds, port, store)
    assert port.so_dung == {ds[0].key: "AB 9", ds[1].key: "AA 2"}


def test_bam_dung_khi_dang_quet_thi_khong_quet_tiep(ho_so, store):
    hoi = []
    port = _FakeQuet(so_da_cap_san={"AA 1"}, hoi_so_moi=lambda *a: hoi.append(a) or "AB 9")
    Runner([_voi_so(ho_so[0], "AA 1")] + ho_so[1:], port, store, RunOptions(dry_run=False), should_stop=lambda: True).run()
    assert port.da_kiem == [] and hoi == [] and port.so_lan_luu == 0


# ----- câu lỗi cho người dùng -----
def test_ly_do_loi_doi_loi_ky_thuat_sang_loi_de_hieu():
    from playwright.sync_api import TimeoutError as PwTimeout
    from tiep_nhan.core.loi import ly_do_loi
    assert ly_do_loi(PwTimeout('Timeout 30000ms exceeded while waiting for event "response"\n=== logs ===')) == \
        "MPLIS không trả lời sau 30 giây (mạng chậm hoặc MPLIS đang quá tải)"
    assert ly_do_loi(PwTimeout("Locator.click: Timeout 30000ms exceeded.\nCall log:\n  - waiting for locator(...)")) == \
        "MPLIS tải chậm: chờ 30 giây chưa thấy ô hoặc nút cần thao tác"
    assert ly_do_loi(AssertionError("Locator expected to have count '0'\nActual value: 1 \nCall log:\n"
                                    '  - Expect "to_have_count" with timeout 30000ms')) == \
        'MPLIS vẫn hiện "Đang xử lý..." hoặc còn hộp thông báo chưa đóng sau 30 giây'
    assert ly_do_loi(AssertionError("Locator expected to be visible\nCall log:\n  - Expect \"to_be_visible\" with timeout 5000ms")) == \
        "MPLIS không hiện màn hình cần thao tác sau 5 giây"
    assert ly_do_loi(RuntimeError("Không chọn được quy trình\nchi tiết")) == "Không chọn được quy trình"
    assert ly_do_loi(ValueError("x")) == "Lỗi chưa rõ nguyên nhân (chi tiết trong nhật ký): x"
    assert ly_do_loi(AssertionError("Locator expected to be visible\nCall log:\n  - with timeout 5000ms")) == \
        "MPLIS không hiện màn hình cần thao tác sau 5 giây"
    from playwright.sync_api import Error as PwError
    assert ly_do_loi(PwError("Page.goto: net::ERR_INTERNET_DISCONNECTED at https://x")) == "Mất kết nối tới MPLIS, kiểm tra mạng rồi chạy lại"
    assert ly_do_loi(PwError("Target page, context or browser has been closed")) == "Cửa sổ trình duyệt bị đóng giữa chừng"


class _FakeCham(FakeMplis):
    def dien(self, hs):
        from playwright.sync_api import TimeoutError as PwTimeout
        raise PwTimeout('Timeout 30000ms exceeded while waiting for event "response"')


def test_runner_ghi_loi_de_hieu(ho_so, store):
    ev = run(ho_so[:1], _FakeCham(), store)
    assert ev[-1][1] == "Lỗi" and ev[-1][2].startswith("MPLIS không trả lời sau 30 giây")
    assert "TimeoutError" not in store.get(ho_so[0].key).ghi_chu


# ----- hồ sơ đã có trên MPLIS: xem đang ở bước nào rồi làm tiếp -----
def _co_san(ho_so, buoc, **k):
    """MPLIS đã có hồ sơ của dòng đầu, tool không có mốc nào (máy khác tạo hoặc mất file trạng thái)."""
    from tiep_nhan.mplis.port import gia_tri_so_khop
    return FakeMplis(da_co={"HS-9": dict(gia_tri_so_khop(ho_so[0]), _key=ho_so[0].key)}, buoc=buoc, **k)


@pytest.mark.parametrize(("buoc", "goi"), [
    (BuocHoSo.CHUA_GAN_GCN, ["chon_gcn", "chuyen_xu_ly", "dien_chuyen_quyen", "hoan_tat", "mo_du_thao", "luu_du_thao"]),
    (BuocHoSo.DA_GAN_GCN, ["chuyen_xu_ly", "dien_chuyen_quyen", "hoan_tat", "mo_du_thao", "luu_du_thao"])])
def test_ho_so_co_san_lam_tiep_dung_buoc(ho_so, store, buoc, goi):
    port = _co_san(ho_so, buoc)
    run(ho_so[:1], port, store)
    bg = store.get(ho_so[0].key)
    assert port.goi == goi and port.so_lan_luu == 0
    assert bg.trang_thai is TrangThai.THANH_CONG and bg.ma_ho_so == "HS-9" and bg.duong_dan


@pytest.mark.parametrize(("buoc", "tt"), [(BuocHoSo.DA_CHUYEN_QUYEN, TrangThai.DA_CO_SAN), (BuocHoSo.KHAC, TrangThai.DA_CO_SAN),
                                          (BuocHoSo.THU_LY, TrangThai.CAN_KIEM_TRA)])
def test_ho_so_co_san_khong_con_viec_hoac_khong_ro_thi_khong_ghi(ho_so, store, buoc, tt):
    port = _co_san(ho_so, buoc)
    run(ho_so[:1], port, store)
    bg = store.get(ho_so[0].key)
    assert port.goi == [] and bg.trang_thai is tt and buoc in bg.ghi_chu and not con_lam_tiep(bg, "toi")


def _da_tra(ho_so):
    from tiep_nhan.mplis.port import gia_tri_so_khop
    return FakeMplis(da_co={"HS-9": dict(gia_tri_so_khop(ho_so[0]), _key=ho_so[0].key, _da_tra=True)}, buoc=BuocHoSo.DA_TRA)


def test_ho_so_da_tra_mac_dinh_la_co_san_va_ghi_ro_da_tra(ho_so, store):
    port = _da_tra(ho_so)
    run(ho_so[:1], port, store)
    bg = store.get(ho_so[0].key)
    assert port.so_lan_luu == 0 and bg.trang_thai is TrangThai.DA_CO_SAN and bg.ghi_chu == DA_TRA_CO_SAN and bg.ma_ho_so == "HS-9"


def test_nguoi_dung_chon_tao_moi_cho_ho_so_da_tra_thi_tao_ho_so_moi(ho_so, store):
    port = _da_tra(ho_so)
    port.buoc = None
    Runner(ho_so[:2], port, store, RunOptions(dry_run=False, tai_khoan="toi", tao_moi_da_tra=frozenset({ho_so[0].key}))).run()
    bg = store.get(ho_so[0].key)
    assert port.so_lan_luu == 2 and bg.trang_thai is TrangThai.THANH_CONG and bg.ma_ho_so != "HS-9"
    # chạy lại vẫn cho tạo mới: gặp hồ sơ vừa tạo (chưa trả) là trùng, không tạo lần hai
    store.reset(ho_so[0].key)
    Runner(ho_so[:1], port, store, RunOptions(dry_run=False, tai_khoan="toi", tao_moi_da_tra=frozenset({ho_so[0].key}))).run()
    assert port.so_lan_luu == 2 and store.get(ho_so[0].key).ma_ho_so == bg.ma_ho_so


def test_chay_thu_ho_so_da_tra_duoc_chon_tao_moi_thi_dat_khong_luu(ho_so, store):
    port = _da_tra(ho_so)
    ev: list = []
    Runner(ho_so[:1], port, store, RunOptions(dry_run=True, tao_moi_da_tra=frozenset({ho_so[0].key})), on_event=lambda *a: ev.append(a)).run()
    assert ev[-1][1] == "Chạy thử" and port.so_lan_luu == 0 and store.get(ho_so[0].key).trang_thai is TrangThai.CHO


def test_chay_thu_ho_so_co_san_chi_bao_buoc(ho_so, store):
    port = _co_san(ho_so, BuocHoSo.DA_GAN_GCN)
    ev = run(ho_so[:1], port, store, dry=True)
    assert ev[-1][1] == "Chạy thử" and "làm tiếp" in ev[-1][2] and port.goi == []
    assert store.get(ho_so[0].key).trang_thai is TrangThai.CHO


def test_khong_doc_duoc_buoc_thi_loi_va_khong_tao_moi(ho_so, store):
    port = _co_san(ho_so, BuocHoSo.DA_GAN_GCN, loi_buoc=RuntimeError("không đọc được"))
    run(ho_so[:1], port, store)
    assert port.goi == [] and store.get(ho_so[0].key).trang_thai is TrangThai.LOI


def test_chay_giao_dien_khong_doc_buoc_thi_giu_da_co_san_va_xem_lai_duoc(ho_so, store):
    port = _co_san(ho_so, BuocHoSo.DA_GAN_GCN, loi_buoc=KhongDungApi("x"))
    run(ho_so[:1], port, store)
    assert port.goi == [] and store.get(ho_so[0].key).trang_thai is TrangThai.DA_CO_SAN
    port.loi_buoc = None  # tắt "Chạy hoàn toàn trên giao diện" rồi chạy lại
    run(ho_so[:1], port, store)
    assert store.get(ho_so[0].key).trang_thai is TrangThai.THANH_CONG and port.so_lan_luu == 0


def test_da_chuyen_cho_minh_truoc_khi_khai_tai_khoan_thi_lam_tiep_wizard(ho_so, store):
    port = FakeMplis(tai_khoan_chuyen="Toi")
    Runner(ho_so[:1], port, store, RunOptions(dry_run=False)).run()  # chưa khai "Tài khoản của tôi"
    assert store.get(ho_so[0].key).trang_thai is TrangThai.DA_CHUYEN_NGUOI_KHAC
    port.goi.clear()
    port.buoc = BuocHoSo.THU_LY
    run(ho_so[:1], port, store)
    assert port.goi == ["dien_chuyen_quyen", "hoan_tat", "mo_du_thao", "luu_du_thao"]
    assert store.get(ho_so[0].key).trang_thai is TrangThai.THANH_CONG


def test_wizard_loi_khi_chua_ghi_gi_thi_chay_lai_lam_tiep(ho_so, store):
    port = FakeMplis(loi_dau_wizard={ho_so[0].key})
    ev = run(ho_so[:1], port, store)
    assert store.get(ho_so[0].key).trang_thai is TrangThai.DA_CHUYEN_XU_LY and ev[-1][1] == "Lỗi"
    port.goi.clear()
    run(ho_so[:1], port, store)
    assert port.goi == ["dien_chuyen_quyen", "hoan_tat", "mo_du_thao", "luu_du_thao"] and port.so_lan_luu == 1


def test_chay_thu_ho_so_dang_thu_ly_khong_ghi_trang_thai(ho_so, store):
    run(ho_so[:1], _co_san(ho_so, BuocHoSo.THU_LY), store, dry=True)
    assert store.get(ho_so[0].key).trang_thai is TrangThai.CHO


def test_da_chuyen_thu_ly_ma_bo_trong_tai_khoan_thi_khong_vao_wizard(ho_so, store):
    store.mark(ho_so[0].key, TrangThai.DA_CHON_GCN, "Đã chọn GCN, chưa chuyển xử lý", "HS-9")  # MPLIS đã chuyển, mất phản hồi
    port = _co_san(ho_so, BuocHoSo.THU_LY)
    Runner(ho_so[:1], port, store, RunOptions(dry_run=False)).run()
    assert port.goi == [] and store.get(ho_so[0].key).trang_thai is TrangThai.CAN_KIEM_TRA


def test_lam_tiep_ho_so_co_san_ma_excel_thieu_so_phat_hanh_thi_khong_ghi(ho_so, store):
    hs = _voi_so(ho_so[0], None)
    store.mark(hs.key, TrangThai.DA_CO_SAN, "Đã có trên MPLIS, không tạo mới", "HS-9")
    port = _co_san([hs], BuocHoSo.DA_GAN_GCN)
    run([hs], port, store)
    bg = store.get(hs.key)
    assert port.goi == [] and bg.trang_thai is TrangThai.LOI and "Số phát hành" in bg.ghi_chu and bg.ma_ho_so == "HS-9"


def test_chay_giao_dien_khong_hoi_duoc_buoc_thi_theo_moc_da_luu(ho_so, store):
    store.mark(ho_so[0].key, TrangThai.DA_CHON_GCN, "Đã chọn GCN, chưa chuyển xử lý", "HS-9", duong_dan="fake://HS-9")
    port = _co_san(ho_so, None, loi_buoc=KhongDungApi("x"))
    run(ho_so[:1], port, store)
    assert port.goi[0] == "chuyen_xu_ly" and store.get(ho_so[0].key).trang_thai is TrangThai.THANH_CONG


def test_chua_khai_tai_khoan_nhung_doc_duoc_tai_khoan_dang_nhap_thi_lam_wizard(ho_so, store):
    """Người dùng đăng nhập trong cửa sổ trình duyệt, Cài đặt để trống "Tài khoản của tôi" (23/12/2026: Liền kề "Đã chuyển",
    wizard trống): tool hỏi MPLIS ai đang đăng nhập; người nhận Thụ lý là chính mình thì làm wizard."""
    port = FakeMplis(tai_khoan_chuyen="ltphuong.tnmt", dang_nhap="LTPhuong.tnmt")
    Runner(ho_so[:1], port, store, RunOptions(dry_run=False)).run()
    assert "dien_chuyen_quyen" in port.goi and store.get(ho_so[0].key).trang_thai is TrangThai.THANH_CONG


def test_tai_khoan_dang_nhap_that_khac_cai_dat_thi_theo_dang_nhap(ho_so, store):
    port = FakeMplis(tai_khoan_chuyen="toi", dang_nhap="nguoi.khac")
    ev = run(ho_so[:1], port, store)  # Cài đặt ghi "toi" nhưng MPLIS đang đăng nhập nguoi.khac: sau chuyển không mở lại được
    assert "dien_chuyen_quyen" not in port.goi and ev[-1][1] == "Đã chuyển"


def test_khong_biet_tai_khoan_dang_nhap_thi_ghi_chu_huong_dan(ho_so, store):
    port = FakeMplis()
    ev = []
    Runner(ho_so[:1], port, store, RunOptions(dry_run=False), on_event=lambda *e: ev.append(e)).run()
    assert "Tài khoản của tôi" in ev[-1][2]


def test_ho_so_da_chuyen_cho_minh_chay_lai_khi_cai_dat_trong_thi_lam_wizard(ho_so, store):
    """3 hồ sơ Liền kề 23/12/2026: đã ghi "Đã chuyển cho ltphuong.tnmt", Cài đặt trống. Chạy lại: MPLIS báo đang đăng nhập
    ltphuong.tnmt → làm tiếp wizard, không tạo mới."""
    from tiep_nhan.core.runner import con_lam_tiep
    store.mark(ho_so[0].key, TrangThai.DA_CHUYEN_NGUOI_KHAC, "Đã chuyển cho ltphuong.tnmt", "HS-9")
    assert con_lam_tiep(store.get(ho_so[0].key), "", chua_biet_thi_cho=True)  # màn hình cho chọn chạy lại
    port = _co_san(ho_so, BuocHoSo.THU_LY, tai_khoan_chuyen="ltphuong.tnmt", dang_nhap="ltphuong.tnmt")
    Runner(ho_so[:1], port, store, RunOptions(dry_run=False)).run()
    assert port.goi == ["dien_chuyen_quyen", "hoan_tat", "mo_du_thao", "luu_du_thao"] and port.so_lan_luu == 0
    assert store.get(ho_so[0].key).trang_thai is TrangThai.THANH_CONG


def test_ho_so_da_chuyen_khong_biet_tai_khoan_thi_van_bo_qua(ho_so, store):
    store.mark(ho_so[0].key, TrangThai.DA_CHUYEN_NGUOI_KHAC, "Đã chuyển cho ltphuong.tnmt", "HS-9")
    port = FakeMplis()
    ev = []
    Runner(ho_so[:1], port, store, RunOptions(dry_run=False), on_event=lambda *e: ev.append(e)).run()
    assert port.goi == [] and ev[-1][1] == "Bỏ qua"
