"""MPLIS giả cho test e2e: phục vụ các trang HTML/JS tự viết (tests/e2e/trang) qua context.route, không ra mạng.

Chỉ tái tạo DOM, chữ và lệnh mà config/locators.toml và src/tiep_nhan/mplis/pages/*.py dựa vào. Lệnh nào code chờ phản
hồi (expect_response) thì mang đúng tên lệnh MPLIS; lệnh ghi khác đi qua /dc/__gia__/ghi kèm "hanh_dong". Mọi lệnh nhận
được nằm trong `nhan`; lệnh ghi thành công nằm trong `ho_so[i]["ghi"][hanh_dong]` (danh sách thân lệnh) để test đối chiếu.
Dữ liệu đều là giả.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import Route

from ..test_luong import CHONG, VO

TRANG = Path(__file__).parent / "trang"
HOST = "hye.mplis.gov.vn"
LOAI = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}

# Thửa đất nông nghiệp: chủ GCN cũ khớp cột B của DONG_NN; hai GCN để kiểm việc chọn đúng số phát hành cột L.
_THUA_NN = {"soHieuToBanDo": 57, "dienTich": 696, "diaChi": "Thửa 1075, tờ 57, xã Mễ Sở, tỉnh Hưng Yên",
            "chuSuDung": ["Lê Văn Bán", "Phạm Thị Bán"], "cccdChu": [CHONG, VO], "mucDich": "CLN",
            "gcn": [{"soPhatHanh": "BC 000009", "soVaoSo": "CH 00009", "chu": "Lê Văn Bán"},   # MPLIS tích sẵn GCN đầu
                    {"soPhatHanh": "BC 000001", "soVaoSo": "CH 00001", "chu": "Lê Văn Bán"}]}
THUA = {(1075, 57): dict(_THUA_NN, soThuTuThua=1075, thuaDatId=901075),  # thuaDatId như bản ghi thật
        (1076, 57): dict(_THUA_NN, soThuTuThua=1076, thuaDatId=901076, gcn=[{"soPhatHanh": "BC 000002", "soVaoSo": "CH 00002", "chu": "Lê Văn Bán"}])}
for _so_thua, _mdsd in ((1077, [["LUC", 45], ["LUC", 651]]), (1078, [["LUC", 45], ["CLN", 651]])):  # phiếu chuyển có 2 dòng mục đích
    THUA[(_so_thua, 57)] = dict(_THUA_NN, soThuTuThua=_so_thua, thuaDatId=900000 + _so_thua, mdsd=_mdsd,
                                gcn=[{"soPhatHanh": f"BC 00{_so_thua}", "soVaoSo": "CH 00003", "chu": "Lê Văn Bán"}])
# GCN hai thửa (Đất NN nhiều thửa): thửa đầu 849/5 tìm ở tiếp nhận; phiếu chuyển có cả 825/5; mỗi thửa 2 dòng LUC.
THUA[(849, 5)] = dict(_THUA_NN, soThuTuThua=849, soHieuToBanDo=5, dienTich=193, thuaDatId=900849, mucDich="LUC", mdsd=[["LUC", 93], ["LUC", 100]],
                      gcn=[{"soPhatHanh": "BC 000849", "soVaoSo": "CH 00849", "chu": "Lê Văn Bán"}],
                      thua_gcn=[(5, 849, 193), (5, 825, 523)], pc_them=[(825, 5, 523, [["LUC", 23], ["LUC", 500]])])
# Một phần giấy: GCN có 824/5 (chuyển) và 722/5 (còn lại của chủ cũ), như video 23/12/2026.
THUA[(824, 5)] = dict(_THUA_NN, soThuTuThua=824, soHieuToBanDo=5, dienTich=214, thuaDatId=900824, mucDich="LUC",
                      gcn=[{"soPhatHanh": "BC 000824", "soVaoSo": "CH 00824", "chu": "Lê Văn Bán"}], thua_gcn=[(5, 824, 214), (5, 722, 700)])
TEN_XA_NN = "Xã Mễ Sở (huyện Văn Giang cũ)"
THUA_CC = {"soThuTuThua": 999, "soHieuToBanDo": 99, "dienTich": 1200, "mucDich": "ODT"}  # thửa có sẵn ở phiếu chuyển chung cư

# Tra cứu tổ chức: một tên gần giống, một dòng khác số giấy tờ, rồi nhiều dòng giống hệt (video: 66 dòng) → tool lấy dòng đầu.
_TC = {"ten": "CÔNG TY THỬ", "maSoThue": "0000000002", "soGiayTo": "0000000002", "maDinhDanh": "", "diaChi": "Xã A, tỉnh B"}
TO_CHUC = ([dict(_TC, id="tc-0", ten="CÔNG TY THỬ NGHIỆM"), dict(_TC, id="tc-1", soGiayTo="0000000003")]
           + [dict(_TC, id=f"tc-{i}") for i in range(2, 8)])
TO_CHUC_DUNG = "tc-2"

CAN_BO = [{"UserName": "lhp.tnmt", "FullName": "Lê Hữu Phúc"}, {"UserName": "ndanh.tnmt", "FullName": "Nguyễn Danh Anh"},
          {"UserName": "ttbinh.vpdk", "FullName": "Trần Thị Bình"}]


def _so(v: Any) -> int | None:
    try:
        return int(str(v).strip())
    except ValueError:
        return None


class MplisGia:
    def __init__(self) -> None:
        self.nhan: list[tuple[str, dict]] = []
        self.ho_so: list[dict] = []
        self.hop_ngoai_y: dict[tuple[int, str], str] = {}  # (thứ tự hồ sơ từ 1, hanh_dong) -> lời MPLIS hiện trong hộp jconfirm
        self.hop_trong: set[tuple[int, str]] = set()        # làm xong hành động này thì hiện thêm hộp THÔNG BÁO trống (☹ + Đồng ý)
        self.ds_can_bo_rong: int = 0                       # số lần đầu MPLIS trả danh sách người xử lý rỗng (phải Tải lại)
        self.so_phieu_da_dung: set[str] = set()             # số phiếu chuyển đã có trên MPLIS: Cập nhật phiếu bị từ chối
        self.loi_lay_so: str | None = None                  # MPLIS từ chối "Lấy số phiếu chuyển" với lời này
        self.ca_nhan_co_san: set[str] = {VO}                # số giấy tờ đã có trong danh bạ: hỏi "Giấy tờ tùy thân đã tồn tại"
        self.bi_chan: list[str] = []                        # URL ngoài MPLIS giả đã bị chặn
        self.loi_js: list[str] = []
        self.nhan_form: list[tuple[str, str]] = []           # form tải file (Xuất phiếu chuyển Word): (đường dẫn, phoGiamDoc=…)
        self.tncn_san: bool = False                         # phiếu chuyển mở ra đã tích "Thuế thu nhập cá nhân"
        self.cay_khoa: list[str] = []                       # "tờ|thửa" trong cây GCN bấm không bỏ tích được (thử kiểm tài sản)
        self.don_tre: bool = False                          # Bước 3 một phần: đơn công ty đứng đầu, khung chủ/tài sản vẽ trễ

    # ----- tiện ích cho test -----
    def da_goi(self, ten: str) -> list[dict]:
        return [t for p, t in self.nhan if p.rsplit("/", 1)[-1] == ten]

    @staticmethod
    def ghi(hs: dict, hanh_dong: str) -> dict:
        return hs["ghi"][hanh_dong][-1]

    # ----- route -----
    def xu_ly(self, route: Route) -> None:
        req = route.request
        u = urlparse(req.url)
        if u.scheme != "https" or u.hostname != HOST:
            self.bi_chan.append(req.url)
            route.abort()
            return
        if req.method == "POST":
            if u.path.endswith("/PhieuChuyen/DownloadPhieuChuyen"):  # form multipart, trả file Word như MPLIS
                v = re.search(r'name="phoGiamDoc"\r\n\r\n([^\r]*)', req.post_data or "")
                self.nhan_form.append((u.path, f"phoGiamDoc={v.group(1) if v else ''}"))
                route.fulfill(body=b"docx gia", content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                              headers={"Content-Disposition": 'attachment; filename="PhieuChuyen1158.docx"'})
                return
            than = req.post_data_json or {}
            self.nhan.append((u.path, than))
            route.fulfill(json=self._lenh(u.path, than))
            return
        html = self._trang(u.path, parse_qs(u.query))
        if html is None:
            route.fulfill(status=404, body="Không có trang")
        elif isinstance(html, bytes):
            route.fulfill(body=html, content_type=LOAI[Path(u.path).suffix])
        else:
            route.fulfill(body=html, content_type=LOAI[".html"])

    def _trang(self, duong_dan: str, q: dict[str, list[str]]) -> str | bytes | None:
        if duong_dan.startswith("/dc/__gia__/"):
            f = TRANG / duong_dan.removeprefix("/dc/__gia__/")
            return f.read_bytes() if f.parent == TRANG and f.suffix in (".js", ".css") and f.is_file() else None
        if duong_dan == "/dc/TiepNhanHoSo":
            return (TRANG / "tiep_nhan.html").read_text(encoding="utf-8")
        if duong_dan == "/dc/TiepNhanHoSo/CapNhatHoSo":
            hs = self._hs((q.get("id") or [""])[0])
            if hs is None:
                return None
            du_lieu = json.dumps(self._du_lieu_trang(hs), ensure_ascii=False).replace("</", "<\\/")
            return (TRANG / "ho_so.html").read_text(encoding="utf-8").replace("<!--HS-->", f"<script>window.HS = {du_lieu};</script>")
        if duong_dan in ("/", "/dc", "/dc/"):
            return "<!doctype html><meta charset=utf-8><title>MPLIS giả</title><p>Trang chủ MPLIS giả</p>"
        return None

    def _hs(self, id_: str | None) -> dict | None:
        return next((h for h in self.ho_so if h["Id"] == id_), None)

    def _du_lieu_trang(self, hs: dict) -> dict:
        """Những gì trang hồ sơ hiện ra từ các bước đã ghi trước đó (người mua, người bán, GCN của phiếu chuyển)."""
        g = {k: v[-1] for k, v in hs["ghi"].items()}
        if hs["luong"] == "dat_nong_nghiep":
            t = hs["thua"]
            tc = next((x for x in TO_CHUC if x["id"] == g.get("chuyen_quyen_buoc_1", {}).get("toChucId")), None)
            mua = [{"hoTen": tc["ten"]}] if tc else []
            ban = [{"hoTen": ten, "loaiGiayTo": "Căn cước công dân", "soGiayTo": so, "maSoThue": "", "diaChi": t["diaChi"]}
                   for ten, so in zip(t["chuSuDung"], t["cccdChu"])]
            gcn = [{"soPhatHanh": "(GCN mới)", "chu": tc["ten"]}] if tc and "chuyen_quyen_buoc_4" in g else []
            nha = ""
            tg = t.get("thua_gcn") or [(t["soHieuToBanDo"], t["soThuTuThua"], t["dienTich"])]
            chon = {tuple(x) for x in g.get("chuyen_quyen_buoc_1", {}).get("thua") or []}
            if chon and len(chon) < len(tg):  # một phần giấy: phiếu sinh người mua là các chủ cũ, thửa là thửa còn lại (video)
                mua = [dict(x) for x in ban]
                phieu = [{"tenXa": TEN_XA_NN, "soThuTuThua": str(so), "soHieuToBanDo": str(to), "dienTich": str(dt), "mdsd": [["LUC", dt]]}
                         for to, so, dt in tg if (to, so) not in chon]
            else:
                phieu = [{"tenXa": TEN_XA_NN, "soThuTuThua": str(t["soThuTuThua"]), "soHieuToBanDo": str(t["soHieuToBanDo"]),
                          "dienTich": str(t["dienTich"]), "mdsd": t.get("mdsd") or [[t["mucDich"], t["dienTich"]]]}]
                phieu += [{"tenXa": TEN_XA_NN, "soThuTuThua": str(so), "soHieuToBanDo": str(to), "dienTich": str(dt), "mdsd": md}
                          for so, to, dt, md in t.get("pc_them") or []]
            thua_gcn = [{"to": to, "so": so, "dt": dt} for to, so, dt in tg]
        elif hs["luong"] == "lien_ke":  # hồ sơ lần 1 (luồng cũ) đã xong: có GCN, người mua, chủ đầu tư là người bán, nhà
            t = THUA_CC
            mua = [{"hoTen": "Nguyễn Văn Thử", "loaiGiayTo": "Căn cước công dân", "soGiayTo": CHONG, "diaChi": "Xã A, tỉnh B"}]
            ban = [{"hoTen": "CÔNG TY THỬ", "loaiGiayTo": "", "soGiayTo": "", "maSoThue": "", "diaChi": "Xã A, tỉnh B"}]
            gcn = [{"soPhatHanh": "AA 00000009", "chu": "Nguyễn Văn Thử"}]
            nha = "Nhà ở riêng lẻ"
            phieu, thua_gcn = None, []
        else:
            t = THUA_CC
            vc = g.get("vo_chong")
            mua = [{"hoTen": vc[k]["hoTen"], "loaiGiayTo": vc[k]["loaiGiayToTuyThanId"], "soGiayTo": vc[k]["soGiayTo"],
                    "diaChi": vc[k]["diaChiChiTiet"]} for k in ("chong", "vo")] if vc else []
            ban = []
            gcn = [{"soPhatHanh": g["gcn"]["soPhatHanh"], "chu": " & ".join(m["hoTen"] for m in mua)}] if "gcn" in g else []
            nha = f"Căn hộ {g['can_ho']['soHieuCanHo']}" if "can_ho" in g else ""
            phieu, thua_gcn = None, []
        return {"id": hs["Id"], "soBienNhan": hs["soBienNhan"], "luong": hs["luong"], "daChuyen": "can_bo" in hs,
                "nguoiMua": mua, "nguoiBan": ban, "gcn": gcn, "nha": nha, "maVach": "AB1234567", "soGcn": "CS 00123",
                "thua": {**{k: str(t[k]) for k in ("soThuTuThua", "soHieuToBanDo", "dienTich", "mucDich")},
                         "mdsd": t.get("mdsd") or [[t["mucDich"], t["dienTich"]]]},
                "tncn": self.tncn_san, "thuaGcn": thua_gcn, "cayKhoa": self.cay_khoa, "donTre": self.don_tre,
                "thuaPhieu": phieu or [{"tenXa": TEN_XA_NN, **{k: str(t[k]) for k in ("soThuTuThua", "soHieuToBanDo", "dienTich")},
                                        "mdsd": t.get("mdsd") or [[t["mucDich"], t["dienTich"]]]}]}

    # ----- lệnh -----
    def _lenh(self, duong_dan: str, than: dict) -> dict:
        ten = duong_dan.rsplit("/", 1)[-1]
        if ten == "TiepNhanHoSo":
            return self._tao_ho_so(than)
        if ten in ("AdvancedSearchThuaDat", "AdvancedSearchGiayChungNhan"):  # trang gửi JSON; API (_goi_form) gửi model[...]
            t = THUA.get((_so(than.get("soThuTuThua") or than.get("model[soThuTuThua]")),
                          _so(than.get("soHieuToBanDo") or than.get("model[soHieuToBanDo]"))))
            if ten == "AdvancedSearchThuaDat":
                return {"success": True, "data": [t] if t else []}
            # MPLIS thật (01/12/2026): hoTenChu và ChuSoHuu của kết quả tra GCN luôn trống; GCN đầu là GCN hiện hành
            ds = [dict(g, giayChungNhanId=t["thuaDatId"] * 10 + i, isLastest=i == 0, hoTenChu=None, ChuSoHuu=None)
                  for i, g in enumerate(t["gcn"])] if t else []
            return {"data": ds, "recordsTotal": len(ds), "recordsFiltered": len(ds)}
        if ten == "GetGiayChungNhanById":  # thửa của GCN: mặc định chỉ thửa mang GCN đó (trọn giấy); "thua_gcn" để thử một phần giấy
            t = next((x for x in THUA.values() if x["thuaDatId"] == (_so(than.get("giayChungNhanId")) or 0) // 10), None)
            ds = [{"typeItem": 6, "ThuaDat": {"soHieuToBanDo": to, "soThuTuThua": so, "dienTich": dt, "isLastest": True}}
                  for to, so, dt in (t.get("thua_gcn") or [(t["soHieuToBanDo"], t["soThuTuThua"], t["dienTich"])])] if t else []
            return {"success": t is not None, "Value": {"ListDangKyQuyen": ds} if t else None}
        if ten == "KiemTraNganChanThua":  # chủ GCN chỉ có ở đây: người đại diện (MPLIS tự điền làm người nộp)
            vao = (than.get("kiemTraNganChanThuaInputs") or [{}])[0]
            t = THUA.get((_so(vao.get("soThua")), _so(vao.get("soTo"))))
            return {"success": True, "value": {"coNganChan": False, "ListVanBanNganChan": [], "Detail": []},
                    "thongTinNguoiDaiDien": {"hoTen": t["chuSuDung"][0]} if t else None, "listThuaDangThuLy": []}
        if ten == "AdvancedSearchHoSoTiepNhan":  # hồ sơ giả tạo ra đều chưa trả kết quả; lọc theo quy trình hoặc thửa
            qt, k = than.get("model[quytrinh]"), (_so(than.get("model[soThua]")), _so(than.get("model[soTo]")))
            ds = [{"Id": h["Id"], "soBienNhan": h["soBienNhan"], "MaQuyTrinh": h["MaQuyTrinh"], "StateName": "ThuLyHoSo", "daTra": False,
                   "thuaDat": [{"soThua": str(h["thua"]["soThuTuThua"]), "soTo": str(h["thua"]["soHieuToBanDo"])}] if h["thua"] else []}
                  for h in self.ho_so
                  if (h["MaQuyTrinh"] == qt if qt else h["thua"] and (h["thua"]["soThuTuThua"], h["thua"]["soHieuToBanDo"]) == k)]
            return {"data": ds, "recordsTotal": len(ds), "recordsFiltered": len(ds)}
        if ten == "GetSettingsPhieuChuyenThue":
            h = self._hs(than.get("hoSoTiepNhanId"))
            pc = [{"soBienNhanHoSo": x["maHoSo"], "daHuyPhieuChuyen": False} for x in (h or {}).get("ghi", {}).get("phieu_chuyen", [])[-1:]]
            return {"success": h is not None, "value": {"JsonSettings": {"DanhSachPhieuChuyen": pc}}}
        if ten == "tra_cuu_to_chuc":
            tu = str(than.get("tuKhoa") or "").casefold()
            return {"success": True, "data": [x for x in TO_CHUC if tu and tu in x["ten"].casefold()]}
        if ten == "CheckExistThongTinGiayChungNhan":
            so = "".join(str(than.get("soPhatHanh") or "").split()).upper()
            da = {"".join(str(g.get("soPhatHanh") or "").split()).upper() for h in self.ho_so for g in h["ghi"].get("gcn", [])}
            return {"success": True, "isExistSoPhatHanh": bool(so) and so in da}
        if ten == "GetUserInOuHasPermissionOnActivity":
            if self.ds_can_bo_rong:
                self.ds_can_bo_rong -= 1
                return {"success": True, "value": []}
            return {"success": True, "value": CAN_BO}
        hs = self._hs(than.get("id"))
        if hs is None:
            return {"success": False, "message": "Không tìm thấy hồ sơ"}
        hd = f"da_xu_ly:{than.get('actionCode')}" if ten == "UpdateTacVuDaXuLy" else str(than.get("hanh_dong") or ten)
        loi = self.hop_ngoai_y.get((hs["stt"], hd))
        if loi:
            return {"success": False, "message": loi}
        if ten == "LaySoPhieuChuyen":
            if self.loi_lay_so:
                return {"success": False, "Error": self.loi_lay_so}
            return {"success": True, "value": next(str(i) for i in range(900, 10_000) if str(i) not in self.so_phieu_da_dung)}
        if hd == "phieu_chuyen" and str(than.get("soPhieuChuyen")) in self.so_phieu_da_dung:  # lời nguyên văn MPLIS 01/12/2026
            return {"success": False, "message": "Số phiếu chuyển ĐÃ TỒN TẠI trong hệ thống! Vui lòng thực hiện lấy số phiếu chuyển"}
        if ten == "CheckCaNhanIsExist":
            return {"success": True, "Value": {"IsExist": than.get("soGiayTo") in self.ca_nhan_co_san}}
        if ten == "executeCommand":
            if "da_xu_ly:XuLyHoSo" not in hs["ghi"]:
                return {"success": False, "message": "Tác vụ Xử lý hồ sơ chưa được đánh dấu đã xử lý"}
            hs["can_bo"] = than.get("userName")
        if ten == "ChuyenQuyenTronGiayBuoc1" and not (than.get("toChucId") and than.get("kieuChuyenQuyen")):
            return {"success": False, "Error": "Chưa chọn chủ sử dụng mới hoặc kiểu chuyển quyền"}
        hs["ghi"].setdefault(hd, []).append(than)
        return {"success": True, "value": True, **({"hop_trong": True} if (hs["stt"], hd) in self.hop_trong else {})}

    def them_ho_so_lien_ke(self) -> dict:
        """Hồ sơ Nhà ở liền kề lần 1 (luồng cũ) đã tạo xong, chờ lần 2 Chuyển thuế."""
        n = len(self.ho_so) + 1
        hs = {"stt": n, "Id": f"9e0c0000-0000-4000-8000-{n:012d}", "soBienNhan": f"12103120260{n:05d}", "processId": f"proc-{n}",
              "luong": "lien_ke", "MaQuyTrinh": "QD_1_012787_2", "tiep_nhan": {}, "thua": None, "ghi": {},
              "can_bo": "ndanh.tnmt"}
        self.ho_so.append(hs)
        return hs

    def _tao_ho_so(self, than: dict) -> dict:
        n = len(self.ho_so) + 1
        t = than.get("thua") or {}
        thua = THUA.get((_so(t.get("soThuTuThua")), _so(t.get("soHieuToBanDo"))))
        hs = {"stt": n, "Id": f"9e0c0000-0000-4000-8000-{n:012d}", "soBienNhan": f"12103120260{n:05d}", "processId": f"proc-{n}",
              "luong": "dat_nong_nghiep" if str(than.get("quytrinh", "")).startswith("1.012765") else "chung_cu",
              "MaQuyTrinh": "QD_1_012765_1" if str(than.get("quytrinh", "")).startswith("1.012765") else "QD_1_012787_1",
              "tiep_nhan": than, "thua": thua, "ghi": {}}
        self.ho_so.append(hs)
        return {"success": True, "value": {"soBienNhan": hs["soBienNhan"], "Id": hs["Id"], "processId": hs["processId"]},
                "listGiayChungNhan": thua["gcn"] if thua else []}
