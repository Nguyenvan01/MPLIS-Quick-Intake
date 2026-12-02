"""Câu báo lỗi cho người dùng: một dòng tiếng Việt, không tên lớp Python. Chi tiết kỹ thuật vẫn nằm trong log và trace."""
from __future__ import annotations

import re


def ly_do_loi(e: BaseException) -> str:
    chu = str(e)
    dong = chu.splitlines()[0][:200] if chu else ""
    if isinstance(e, RuntimeError) and dong:  # lời tool / MPLIS viết sẵn
        return dong
    m = re.search(r"[Tt]imeout (\d+)ms", chu)
    cho = f"{int(m.group(1)) // 1000} giây" if m else "quá lâu"
    if type(e).__name__ == "TimeoutError":  # Playwright (và TimeoutError có sẵn của Python)
        if 'waiting for event "response"' in chu:
            return f"MPLIS không trả lời sau {cho} (mạng chậm hoặc MPLIS đang quá tải)"
        return f"MPLIS tải chậm: chờ {cho} chưa thấy ô hoặc nút cần thao tác"
    if isinstance(e, AssertionError) and chu.startswith("Locator expected"):  # expect(...) của Playwright hết giờ
        if "to have count '0'" in chu or "to be hidden" in chu:
            return f'MPLIS vẫn hiện "Đang xử lý..." hoặc còn hộp thông báo chưa đóng sau {cho}'
        return f"MPLIS không hiện màn hình cần thao tác sau {cho}"
    if "has been closed" in chu or "Target closed" in chu:
        return "Cửa sổ trình duyệt bị đóng giữa chừng"
    if "net::ERR_" in chu:
        return "Mất kết nối tới MPLIS, kiểm tra mạng rồi chạy lại"
    return "Lỗi chưa rõ nguyên nhân (chi tiết trong nhật ký)" + (f": {dong}" if dong else "")
