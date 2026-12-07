from __future__ import annotations

from tiep_nhan.infra.cap_nhat import ban_moi


def _rel(tag: str, *ten: str) -> dict:
    return {"tag_name": tag, "assets": [{"name": t, "browser_download_url": f"https://x/{t}", "size": 3} for t in ten]}


def test_co_ban_moi_thi_tra_so_va_link_bo_cai():
    assert ban_moi(_rel("v0.6.10", "a.zip", "NhapPhieuMPLIS-Setup-0.6.10.exe"), "0.6.9") == (
        "0.6.10", "https://x/NhapPhieuMPLIS-Setup-0.6.10.exe", 3)  # so theo số, không theo chữ


def test_cung_ban_hoac_cu_hon_hoac_khong_co_bo_cai_thi_khong():
    assert ban_moi(_rel("v0.6.3", "NhapPhieuMPLIS-Setup-0.6.3.exe"), "0.6.3") is None
    assert ban_moi(_rel("v0.6.2", "NhapPhieuMPLIS-Setup-0.6.2.exe"), "0.6.3") is None
    assert ban_moi(_rel("v0.7.0"), "0.6.3") is None
