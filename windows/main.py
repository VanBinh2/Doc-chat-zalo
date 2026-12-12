"""Điểm khởi chạy ứng dụng Smart Voucher AI V6 – Free Edition cho Windows 10/11."""

from __future__ import annotations

import sys
from pathlib import Path

# Đảm bảo import được gói `app` dù chạy từ thư mục gốc hay thư mục windows/
WINDOWS_DIR = Path(__file__).resolve().parent
if str(WINDOWS_DIR) not in sys.path:
    sys.path.insert(0, str(WINDOWS_DIR))

from app.services.app_context import AppContext


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--open-zalo":
        from app.services.zalo_open import open_zalo
        return 0 if open_zalo()[0] else 1
    ctx = AppContext()
    try:
        from PySide6.QtWidgets import QApplication
        from app.ui.main_window import MainWindow
    except ImportError as exc:
        print(
            "Thiếu thư viện PySide6 để mở giao diện Fluent Design.\n"
            "Vui lòng chạy install.bat hoặc: python -m pip install -r windows/requirements.txt\n"
            f"Chi tiết: {exc}"
        )
        return 1

    app = QApplication(sys.argv)
    app.setApplicationName("Smart Voucher AI V7.0.1")
    win = MainWindow(ctx)
    if "--background" not in sys.argv or not win.tray.isVisible():
        win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
