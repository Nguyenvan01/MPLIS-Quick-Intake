"""Cập nhật bản mới từ trang Releases trên GitHub (repo công khai, không cần đăng nhập)."""
from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from urllib.request import Request, urlopen

URL_BAN_MOI_NHAT = "https://api.github.com/repos/Nguyenvan01/MPLIS-Quick-Intake/releases/latest"
_DAU = {"User-Agent": "NhapPhieuMPLIS"}  # GitHub từ chối yêu cầu không có User-Agent


def _so(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in v.lstrip("v").split("."))


def ban_moi(phat_hanh: dict, hien_tai: str) -> tuple[str, str, int] | None:
    """(số bản, link bộ cài .exe, dung lượng) nếu bản trên GitHub mới hơn bản đang dùng; không thì None."""
    v = str(phat_hanh.get("tag_name") or "").lstrip("v")
    exe = next((a for a in phat_hanh.get("assets") or [] if str(a.get("name", "")).endswith(".exe")), None)
    if not (v and exe and _so(v) > _so(hien_tai)):
        return None
    return v, exe["browser_download_url"], int(exe.get("size") or 0)


def tra_ban_moi(hien_tai: str) -> tuple[str, str, int] | None:
    with urlopen(Request(URL_BAN_MOI_NHAT, headers=_DAU), timeout=15) as r:
        return ban_moi(json.load(r), hien_tai)


def tai_ve(url: str, dich: Path, tien_do: Callable[[int], bool]) -> bool:
    """Tải về `dich`; tien_do(số byte đã tải) trả False là người dùng hủy (xóa file dở)."""
    with urlopen(Request(url, headers=_DAU), timeout=60) as r, open(dich, "wb") as f:
        da = 0
        while khuc := r.read(1 << 20):
            f.write(khuc)
            da += len(khuc)
            if not tien_do(da):
                break
        else:
            return True
    dich.unlink(missing_ok=True)
    return False
