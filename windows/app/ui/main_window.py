"""Giao diện chính Smart Voucher AI V6 – Phong cách Fluent Design (PySide6, 15 màn hình)."""

from __future__ import annotations

import json
import os
import subprocess
import threading
import uuid
import webbrowser
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import Qt, QTimer, Signal, QObject
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent, QPainter, QPen, QPalette, QShortcut, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QStyle,
    QSystemTrayIcon,
    QMenu,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.config.settings import (
    APP_DISPLAY_TITLE,
    APP_VERSION,
    DEFAULT_CATEGORIES,
    DEFAULT_GEMINI_MODEL,
    DEFAULT_PLATFORMS,
    MAX_DAILY_AI_LIMIT,
    operating_mode_label,
)
from app.models.entities import ShoppingPreference, VoucherItem, ZaloGroup
from app.services.app_context import AppContext
from app.services.ocr_service import OcrService
from app.services.security_service import SecurityStorageError
from app.services.windows_listener import check_zalo_desktop_running
from app.services.zalo_open import open_zalo, register_toast_protocol
from app.ui.setup_wizard import (
    FirebaseConfigImportDialog,
    FirebaseGuideDialog,
    SetupWizardDialog,
    prompt_install_tesseract_with_winget,
)
from app.ui.theme import apply_application_theme
from app.ui.v7_pages import (
    AiLearningAndRecommendPage,
    PriceTrackerPage,
    RemindersPage,
    SecurityAndBackupPage,
    ShoppingAssistantPage,
    UpdateManagerPage,
    WishlistAndBudgetPage,
)
from app.utils.text_utils import parse_natural_preference


class _UiBridge(QObject):
    """Cầu nối tín hiệu an toàn từ luồng nền sang luồng giao diện Qt."""

    task_done = Signal(object)
    status_updated = Signal(str)
    voucher_arrived = Signal(object)


def _card() -> QFrame:
    f = QFrame()
    f.setObjectName("Card")
    return f


def _format_vnd(val: int | None) -> str:
    return f"{val:,} đ".replace(",", ".") if val is not None else "—"


class BarChartWidget(QWidget):
    """Biểu đồ cột đơn giản dùng QPainter hiển thị số liệu thực tế không cần thư viện nặng."""

    def __init__(self, title: str, bar_color: str = "#2563EB") -> None:
        super().__init__()
        self.title = title
        self.bar_color = QColor(bar_color)
        self.items: list[tuple[str, int]] = []
        self.setMinimumHeight(180)

    def set_data(self, items: list[tuple[str, int]]) -> None:
        self.items = items
        self.update()

    def paintEvent(self, event: Any) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        painter.setPen(self.palette().color(QPalette.ColorRole.PlaceholderText))
        painter.drawText(12, 22, self.title)

        if not self.items:
            painter.drawText(12, h // 2, "Chưa có dữ liệu thực tế để hiển thị")
            return

        max_val = max((v for _, v in self.items), default=1) or 1
        top_y = 36
        bottom_y = h - 28
        usable_h = max(20, bottom_y - top_y)
        n = len(self.items)
        col_w = max(24, (w - 24) // max(1, n))

        for idx, (label, val) in enumerate(self.items):
            bar_h = int((val / max_val) * usable_h)
            x = 16 + idx * col_w
            bw = max(14, col_w - 14)
            y = bottom_y - bar_h
            painter.fillRect(x, y, bw, bar_h, self.bar_color)
            painter.setPen(QPen(self.palette().color(QPalette.ColorRole.Text)))
            painter.drawText(x, y - 4, str(val))
            painter.drawText(x, h - 10, str(label)[-8:])


class OcrDropZone(QFrame):
    """Vùng kéo thả tệp ảnh voucher cho màn hình OCR."""

    file_dropped = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("Card")
        self.setAcceptDrops(True)
        self.setMinimumHeight(110)
        lay = QVBoxLayout(self)
        lbl = QLabel("Kéo và thả ảnh voucher vào đây (.png, .jpg, .webp)\nhoặc dùng nút Chọn ảnh / Dán từ Clipboard bên dưới")
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setObjectName("MutedText")
        lay.addWidget(lbl)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        for url in event.mimeData().urls():
            local = url.toLocalFile()
            if local:
                self.file_dropped.emit(local)
                break


class VoucherDetailDialog(QDialog):
    """Hộp thoại chi tiết voucher (Màn hình 6)."""

    def __init__(self, parent: QWidget, voucher: VoucherItem, ctx: AppContext, on_changed: Callable[[], None]) -> None:
        super().__init__(parent)
        self.voucher = voucher
        self.ctx = ctx
        self.on_changed = on_changed
        self.setWindowTitle(f"Chi tiết voucher – {voucher.product_name[:40]}")
        self.resize(620, 520)

        lay = QVBoxLayout(self)
        title = QLabel(voucher.product_name)
        title.setWordWrap(True)
        title.setObjectName("PageTitle")
        lay.addWidget(title)

        meta = QLabel(
            f"Nhóm nguồn: {voucher.source_group_name}  •  Danh mục: {voucher.category}  •  "
            f"Thương hiệu: {voucher.brand or 'Không rõ'}  •  Sàn: {voucher.platform or 'Không rõ'}"
        )
        meta.setWordWrap(True)
        meta.setObjectName("MutedText")
        lay.addWidget(meta)

        grid = QGridLayout()
        info_rows = [
            ("Giá gốc:", _format_vnd(voucher.original_price)),
            ("Giá giảm:", _format_vnd(voucher.sale_price)),
            ("Mức giảm:", f"{voucher.discount_percent}%" if voucher.discount_percent is not None else "—"),
            ("Mã voucher:", voucher.voucher_code or "Không có mã"),
            ("Hạn sử dụng:", voucher.expiry_date or "Chưa xác định"),
            ("Điểm phù hợp:", f"{voucher.match_score:.2f} (Độ tin cậy: {voucher.confidence:.2f})"),
            ("Phương thức:", voucher.analysis_method),
            ("Thời gian nhận:", voucher.received_at),
        ]
        for r, (k, v) in enumerate(info_rows):
            lk = QLabel(k)
            lk.setObjectName("MutedText")
            lv = QLabel(str(v))
            lv.setTextInteractionFlags(Qt.TextSelectableByMouse)
            grid.addWidget(lk, r, 0)
            grid.addWidget(lv, r, 1)
        lay.addLayout(grid)

        reason_lbl = QLabel(f"Lý do đánh giá: {voucher.reason}")
        reason_lbl.setWordWrap(True)
        lay.addWidget(reason_lbl)

        raw_box = QPlainTextEdit(voucher.raw_message)
        raw_box.setReadOnly(True)
        raw_box.setMaximumHeight(140)
        lay.addWidget(QLabel("Nội dung gốc đã tiếp nhận:"))
        lay.addWidget(raw_box)
        zalo_row = QHBoxLayout()
        for label, action in [("Mở Zalo Desktop", lambda: self._open_zalo()),
                              ("Sao chép tên nhóm", lambda: QApplication.clipboard().setText(voucher.source_group_name)),
                              ("Sao chép tin gốc", lambda: QApplication.clipboard().setText(voucher.raw_message))]:
            b = QPushButton(label)
            b.clicked.connect(action)
            zalo_row.addWidget(b)
        lay.addLayout(zalo_row)

        btns = QHBoxLayout()
        btn_copy = QPushButton("Sao chép mã voucher")
        btn_copy.setObjectName("PrimaryBtn")
        btn_copy.setEnabled(bool(voucher.voucher_code))
        btn_copy.clicked.connect(self._copy_code)

        btn_open = QPushButton("Mở liên kết (Quét an toàn)")
        btn_open.setObjectName("SecondaryBtn")
        btn_open.setEnabled(bool(voucher.product_url))
        btn_open.clicked.connect(self._open_url)

        self.btn_fav = QPushButton("Bỏ yêu thích" if voucher.is_favorite else "Lưu yêu thích")
        self.btn_fav.setObjectName("SecondaryBtn")
        self.btn_fav.clicked.connect(self._toggle_fav)

        btn_rem = QPushButton("Nhắc lịch")
        btn_rem.setObjectName("SecondaryBtn")
        btn_rem.clicked.connect(self._schedule_reminder)

        btn_del = QPushButton("Xóa voucher")
        btn_del.setObjectName("DangerBtn")
        btn_del.clicked.connect(self._delete)

        btns.addWidget(btn_copy)
        btns.addWidget(btn_open)
        btns.addWidget(self.btn_fav)
        btns.addWidget(btn_del)
        lay.addLayout(btns)

        fb_row = QHBoxLayout()
        fb_lbl = QLabel("Phản hồi cho AI Learning:")
        fb_lbl.setObjectName("MutedText")
        fb_row.addWidget(fb_lbl)
        for text, fb_code in [
            ("Đã mua", "PURCHASED"),
            ("Không quan tâm", "NOT_INTERESTED"),
            ("Bỏ qua", "SKIPPED"),
        ]:
            b = QPushButton(text)
            b.setObjectName("SecondaryBtn")
            b.clicked.connect(lambda _=False, c=fb_code, lbl=text: self._send_feedback(c, lbl))
            fb_row.addWidget(b)
        fb_row.addStretch(1)
        lay.addLayout(fb_row)

    def _open_zalo(self) -> None:
        QApplication.clipboard().setText(self.voucher.source_group_name)
        ok, msg = open_zalo()
        if not ok:
            QMessageBox.warning(self, "Zalo", msg)

    def _copy_code(self) -> None:
        if self.voucher.voucher_code:
            QApplication.clipboard().setText(self.voucher.voucher_code)
            QMessageBox.information(self, "Đã sao chép", f"Đã sao chép mã: {self.voucher.voucher_code}")

    def _open_url(self) -> None:
        if not self.voucher.product_url:
            return
        report = self.ctx.security_scanner.scan_text(
            self.voucher.raw_message,
            explicit_url=self.voucher.product_url,
            voucher_id=self.voucher.id,
            persist=True,
        )
        block_risky = bool(self.ctx.settings_repo.get("security_block_suspicious_links", True))
        if report.risk_level in ("MEDIUM", "HIGH") and block_risky:
            warns = "\n".join(f"• {w}" for w in report.warnings) or "• Liên kết có dấu hiệu rủi ro."
            msg = (
                f"Cảnh báo bảo mật mức {report.risk_level} đối với URL:\n{self.voucher.product_url}\n\n"
                f"{warns}\n\n{report.disclaimer}\n\n"
                "Bạn có chắc chắn vẫn muốn mở liên kết này bằng trình duyệt?"
            )
            if QMessageBox.warning(self, "Chặn mở liên kết nghi ngờ", msg, QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return
        webbrowser.open(self.voucher.product_url)

    def _toggle_fav(self) -> None:
        new_state = not self.voucher.is_favorite
        self.ctx.set_favorite_with_sync(self.voucher, new_state)
        if new_state:
            self.ctx.ai_learning.record_feedback(self.voucher, "FAVORITE")
        self.btn_fav.setText("Bỏ yêu thích" if self.voucher.is_favorite else "Lưu yêu thích")
        self.on_changed()

    def _send_feedback(self, fb_code: str, label: str) -> None:
        self.ctx.ai_learning.record_feedback(self.voucher, fb_code)
        self.on_changed()
        QMessageBox.information(self, "AI Learning", f"Đã ghi nhận phản hồi '{label}' để cải thiện đề xuất.")

    def _schedule_reminder(self) -> None:
        lead = int(self.ctx.settings_repo.get("reminder_default_lead_minutes", 15) or 15)
        try:
            rem = self.ctx.reminder_service.create_from_voucher_expiry(self.voucher, lead_minutes=lead)
            QMessageBox.information(self, "Đã đặt nhắc lịch", f"Đã tạo lịch nhắc: {rem.title}\nThời điểm (UTC): {rem.trigger_at}")
            self.on_changed()
        except ValueError:
            from datetime import datetime, timedelta, timezone
            default_when = (datetime.now(timezone.utc) + timedelta(minutes=lead)).replace(microsecond=0).isoformat()
            rem = self.ctx.reminder_service.create_reminder(
                title=f"Kiểm tra deal: {self.voucher.product_name}",
                trigger_at_iso=default_when,
                reminder_type="CUSTOM",
                lead_minutes=lead,
                voucher_id=self.voucher.id,
            )
            QMessageBox.information(
                self,
                "Đã đặt nhắc lịch tùy chỉnh",
                f"Voucher chưa có hạn sử dụng rõ ràng nên đã đặt nhắc sau {lead} phút ({rem.trigger_at}).\n"
                "Bạn có thể sửa thời gian chính xác trong mục Nhắc lịch.",
            )
            self.on_changed()

    def _delete(self) -> None:
        self.ctx.delete_voucher_with_sync(self.voucher)
        self.on_changed()
        self.accept()


class MainWindow(QMainWindow):
    """Cửa sổ chính chứa Sidebar điều hướng và đầy đủ 26 mô-đun chức năng Smart Voucher AI V7.0."""

    NAV_ITEMS = [
        ("dashboard", "1. Trang chính"),
        ("groups", "2. Nhóm Zalo"),
        ("preferences", "3. Nhu cầu mua sắm"),
        ("new_vouchers", "4. Voucher mới"),
        ("all_vouchers", "5. Tất cả voucher"),
        ("favorites", "6. Yêu thích"),
        ("price_tracker", "7. Lịch sử giá"),
        ("wishlist_budget", "8. Wishlist & Ngân sách"),
        ("reminders", "9. Nhắc lịch Voucher"),
        ("recommendations", "10. Đề xuất & AI Learning"),
        ("assistant", "11. Trợ lý Mua sắm AI"),
        ("ocr", "12. OCR hình ảnh"),
        ("security_backup", "13. Bảo mật & Sao lưu"),
        ("logs", "14. Nhật ký & Kiểm thử"),
        ("stats", "15. Thống kê"),
        ("gemini", "16. Gemini AI"),
        ("firebase", "17. Đồng bộ Firebase"),
        ("account", "18. Tài khoản"),
        ("settings", "19. Cài đặt"),
        ("updates", "20. Cập nhật ứng dụng"),
        ("system_status", "21. Trạng thái hệ thống"),
        ("about", "22. Giới thiệu"),
    ]

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.bridge = _UiBridge()
        self.bridge.task_done.connect(lambda fn: fn())
        self.bridge.status_updated.connect(self._on_listener_status)
        self.bridge.voucher_arrived.connect(lambda _: self.refresh_all_views())
        self.ctx.listener.on_status_change = self.bridge.status_updated.emit
        self.ctx.listener.on_voucher_found = self.bridge.voucher_arrived.emit

        self.setWindowTitle(APP_DISPLAY_TITLE)
        self.resize(1340, 860)

        root = QWidget()
        root.setObjectName("RootCanvas")
        self.setCentralWidget(root)
        main_layout = QHBoxLayout(root)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Sidebar
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(272)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(12, 16, 12, 16)
        sb_layout.setSpacing(6)

        brand = QLabel("Smart Voucher AI")
        brand.setObjectName("PageTitle")
        sub = QLabel(f"Phiên bản {APP_VERSION} • Full Edition")
        sub.setObjectName("MutedText")
        sb_layout.addWidget(brand)
        sb_layout.addWidget(sub)
        nav_search = QLineEdit()
        nav_search.setPlaceholderText("Tìm chức năng…")
        sb_layout.addWidget(nav_search)

        self.nav_buttons: dict[str, QPushButton] = {}
        self.pages: dict[str, QWidget] = {}
        self.stack = QStackedWidget()

        nav_container = QWidget()
        nav_container.setObjectName("NavContainer")
        nav_col = QVBoxLayout(nav_container)
        nav_col.setContentsMargins(0, 4, 4, 4)
        nav_col.setSpacing(3)
        sections = [
            ("TỔNG QUAN", ("dashboard", "groups", "preferences")),
            ("MUA SẮM", ("new_vouchers", "all_vouchers", "favorites", "price_tracker", "wishlist_budget")),
            ("TRỢ LÝ & AI", ("recommendations", "assistant", "ocr", "gemini")),
            ("QUẢN LÝ & HỆ THỐNG", ("stats", "logs", "security_backup", "firebase", "account", "settings", "updates", "system_status", "about")),
        ]
        icons = ["SP_DirHomeIcon", "SP_DirIcon", "SP_FileDialogDetailedView", "SP_FileIcon", "SP_FileDialogListView", "SP_DialogYesButton", "SP_BrowserReload", "SP_DriveHDIcon", "SP_MessageBoxInformation", "SP_ComputerIcon", "SP_FileDialogContentsView", "SP_FileDialogInfoView", "SP_DialogApplyButton", "SP_FileDialogDetailedView", "SP_FileDialogListView", "SP_ComputerIcon", "SP_DriveNetIcon", "SP_DirHomeIcon", "SP_FileDialogDetailedView", "SP_ArrowDown", "SP_DesktopIcon", "SP_MessageBoxInformation"]
        icon_map = dict(zip((k for k, _ in self.NAV_ITEMS), icons))
        labels = dict(self.NAV_ITEMS)
        for section, keys in sections:
            heading = QLabel(section)
            heading.setObjectName("NavSection")
            nav_col.addWidget(heading)
            for key in keys:
                label = labels[key].split(". ", 1)[-1]
                btn = QPushButton(label.replace("&", "&&"))
                btn.setObjectName("NavItem")
                btn.setMinimumHeight(34)
                btn.setToolTip(label)
                btn.setIcon(self.style().standardIcon(getattr(QStyle.StandardPixmap, icon_map[key])))
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.clicked.connect(lambda _=False, k=key: self.switch_page(k))
                nav_col.addWidget(btn)
                self.nav_buttons[key] = btn
        nav_col.addStretch(1)
        def filter_navigation(query):
            for key, button in self.nav_buttons.items():
                button.setVisible(query.casefold().strip() in labels[key].casefold())
        nav_search.textChanged.connect(filter_navigation)

        nav_scroll = QScrollArea()
        self.nav_scroll = nav_scroll
        nav_scroll.setObjectName("NavScroll")
        nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        nav_scroll.setWidgetResizable(True)
        nav_scroll.setFrameShape(QFrame.NoFrame)
        nav_scroll.setWidget(nav_container)
        sb_layout.addWidget(nav_scroll, 1)

        # Nút điều khiển nhanh Notification Listener ở cuối sidebar
        self.btn_toggle_listener = QPushButton("Bắt đầu theo dõi Zalo")
        self.btn_toggle_listener.setObjectName("PrimaryBtn")
        self.btn_toggle_listener.clicked.connect(self._toggle_listener)
        footer = QFrame()
        footer.setObjectName("NavFooter")
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(8, 10, 8, 8)
        footer_layout.setSpacing(6)
        footer_layout.addWidget(self.btn_toggle_listener)

        self.lbl_listener_badge = QLabel("Trạng thái: Đang dừng")
        self.lbl_listener_badge.setObjectName("ListenerBadge")
        self.lbl_listener_badge.setProperty("running", False)
        self.lbl_listener_badge.setWordWrap(True)
        footer_layout.addWidget(self.lbl_listener_badge)

        self.lbl_mode_badge = QLabel("Chế độ: Offline Mode")
        self.lbl_mode_badge.setObjectName("MutedText")
        self.lbl_mode_badge.setWordWrap(True)
        footer_layout.addWidget(self.lbl_mode_badge)
        sb_layout.addWidget(footer)

        main_layout.addWidget(sidebar)
        workspace = QWidget()
        workspace_layout = QVBoxLayout(workspace)
        workspace_layout.setContentsMargins(0, 0, 0, 0)
        workspace_layout.setSpacing(0)
        toolbar = QFrame()
        toolbar.setObjectName("TopBar")
        tools = QHBoxLayout(toolbar)
        tools.setContentsMargins(24, 10, 24, 10)
        self.home_button = QPushButton("← Trang chính")
        self.home_button.setObjectName("SecondaryBtn")
        self.home_button.setToolTip("Quay về trang chính (Alt+Home)")
        self.home_button.clicked.connect(lambda: self.switch_page("dashboard"))
        menu_toggle = QPushButton("☰")
        menu_toggle.setToolTip("Ẩn / hiện thanh menu")
        menu_toggle.setCheckable(True)
        menu_toggle.setChecked(True)
        menu_toggle.toggled.connect(sidebar.setVisible)
        tools.addWidget(menu_toggle)
        tools.addWidget(self.home_button)
        self.breadcrumb = QLabel("Trang chính")
        self.breadcrumb.setObjectName("SectionTitle")
        tools.addWidget(self.breadcrumb)
        tools.addStretch(1)
        self.quick_theme = QComboBox()
        for label, value in [("Theo hệ thống", "system"), ("Sáng", "light"), ("Tối", "dark")]:
            self.quick_theme.addItem(label, value)
        self.quick_theme.currentIndexChanged.connect(self._quick_theme_changed)
        tools.addWidget(self.quick_theme)
        workspace_layout.addWidget(toolbar)
        workspace_layout.addWidget(self.stack, 1)
        main_layout.addWidget(workspace, 1)
        self.home_shortcut = QShortcut(QKeySequence("Alt+Home"), self)
        self.home_shortcut.activated.connect(lambda: self.switch_page("dashboard"))

        self._build_all_pages()
        self.apply_theme()
        self.switch_page("dashboard")

        # Làm mới nhẹ Dashboard mỗi 15 giây & kiểm tra lịch nhắc mỗi 30 giây
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh_dashboard)
        self._timer.start(15000)

        self._reminder_timer = QTimer(self)
        self._reminder_timer.timeout.connect(self._poll_due_reminders)
        # RC5: không chạy lịch nhắc cũ.

        # Mở Setup Wizard 6 bước tự động nếu là lần chạy đầu tiên
        self._quitting = False
        self.tray = QSystemTrayIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon), self)
        self.tray.setToolTip("Smart Voucher AI")
        menu = QMenu(self)
        menu.addAction("Mở ứng dụng", self._show_from_tray)
        menu.addAction("Bật / dừng theo dõi", self._toggle_listener)
        menu.addAction("Thoát hoàn toàn", self._quit_app)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self._show_from_tray() if reason == QSystemTrayIcon.ActivationReason.DoubleClick else None)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        QTimer.singleShot(250, self._startup)

    def _startup(self):
        self._maybe_run_setup_wizard()
        if self.ctx.settings_repo.get("setup_completed", False) and self.ctx.settings_repo.get("auto_listener", True) and not self.ctx.listener.is_running:
            self._toggle_listener()

    def _show_from_tray(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _quit_app(self):
        self._quitting = True
        self.close()
        QApplication.instance().quit()


    def _maybe_run_setup_wizard(self) -> None:
        if not bool(self.ctx.settings_repo.get("setup_completed", False)):
            self._open_setup_wizard()

    def _open_setup_wizard(self) -> None:
        dlg = SetupWizardDialog(self, self.ctx, self._run_bg, self.refresh_all_views)
        dlg.exec()

    
    def apply_theme(self) -> None:
        theme = str(self.ctx.settings_repo.get("theme_mode", "system"))
        apply_application_theme(QApplication.instance(), theme)

        self.quick_theme.blockSignals(True)
        self.quick_theme.setCurrentIndex(
            max(0, self.quick_theme.findData(theme))
        )
        self.quick_theme.blockSignals(False)

        # Cập nhật giao diện an toàn
        for widget in self.findChildren(QWidget):
            QWidget.update(widget)


    def _quick_theme_changed(self, index: int) -> None:
        mode = self.quick_theme.itemData(index)
        if mode not in ("system", "light", "dark"):
            return
        self.ctx.settings_repo.set_many({"theme_mode": mode})
        self.set_theme.setCurrentText(mode)
        self.apply_theme()

    def _run_bg(self, work: Callable[[], Any], on_success: Callable[[Any], None], on_error: Callable[[Exception], None] | None = None) -> None:
        def runner() -> None:
            try:
                res = work()
                self.bridge.task_done.emit(lambda: on_success(res))
            except Exception as exc:
                if on_error:
                    self.bridge.task_done.emit(lambda: on_error(exc))
                else:
                    self.bridge.task_done.emit(lambda: QMessageBox.critical(self, "Lỗi", str(exc)))

        threading.Thread(target=runner, daemon=True).start()

    def switch_page(self, key: str) -> None:
        if key not in self.pages:
            return
        self.home_button.setVisible(key != "dashboard")
        name = dict(self.NAV_ITEMS)[key].split(". ", 1)[-1]
        self.breadcrumb.setText("Trang chính" if key == "dashboard" else "Trang chính  /  " + name)
        for k, btn in self.nav_buttons.items():
            btn.setProperty("active", k == key)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self.stack.setCurrentWidget(self.pages[key])
        if key in self.nav_buttons:
            self.nav_scroll.ensureWidgetVisible(self.nav_buttons[key], 0, 12)
        if key == "dashboard":
            self.pages[key].verticalScrollBar().setValue(0)
        self.refresh_all_views()

    def _on_listener_status(self, msg: str) -> None:
        self.lbl_listener_badge.setText(f"● {msg}")
        self.lbl_listener_badge.setProperty("running", bool(self.ctx.listener.is_running))
        self.lbl_listener_badge.style().unpolish(self.lbl_listener_badge)
        self.lbl_listener_badge.style().polish(self.lbl_listener_badge)
        self.btn_toggle_listener.setText("Dừng theo dõi Zalo" if self.ctx.listener.is_running else "Bắt đầu theo dõi Zalo")

    def _toggle_listener(self) -> None:
        if self.ctx.listener.is_running:
            self.ctx.listener.stop()
            self._on_listener_status("Đã dừng")
        else:
            ok, msg = self.ctx.listener.start()
            self._on_listener_status(msg)
            if not ok:
                QMessageBox.warning(self, "Thông báo Windows Listener", msg)

    def _wrap_scroll(self, content: QWidget) -> QScrollArea:
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setWidget(content)
        return sc

    def _poll_due_reminders(self) -> None:
        due = self.ctx.reminder_service.poll_due_reminders()
        if due:
            self.refresh_all_views()

    def _open_voucher_detail(self, voucher: VoucherItem) -> None:
        VoucherDetailDialog(self, voucher, self.ctx, self.refresh_all_views).exec()

    def _build_all_pages(self) -> None:
        self.price_tracker_page = PriceTrackerPage(self.ctx, self.refresh_all_views)
        self.wishlist_budget_page = WishlistAndBudgetPage(self.ctx, self.refresh_all_views)
        self.reminders_page = RemindersPage(self.ctx, self.refresh_all_views)
        self.recommendations_page = AiLearningAndRecommendPage(self.ctx, self._open_voucher_detail, self.refresh_all_views)
        self.assistant_page = ShoppingAssistantPage(self.ctx, self._run_bg)
        self.security_backup_page = SecurityAndBackupPage(self.ctx, self.refresh_all_views)
        self.updates_page = UpdateManagerPage(self.ctx, self._run_bg)

        builders: dict[str, Callable[[], QWidget]] = {
            "dashboard": self._build_dashboard_page,
            "groups": self._build_groups_page,
            "preferences": self._build_preferences_page,
            "new_vouchers": self._build_new_vouchers_page,
            "all_vouchers": self._build_all_vouchers_page,
            "favorites": self._build_favorites_page,
            "price_tracker": lambda: self.price_tracker_page,
            "wishlist_budget": lambda: self.wishlist_budget_page,
            "reminders": lambda: self.reminders_page,
            "recommendations": lambda: self.recommendations_page,
            "assistant": lambda: self.assistant_page,
            "ocr": self._build_ocr_page,
            "security_backup": lambda: self.security_backup_page,
            "logs": self._build_logs_page,
            "stats": self._build_stats_page,
            "gemini": self._build_gemini_page,
            "firebase": self._build_firebase_page,
            "account": self._build_account_page,
            "settings": self._build_settings_page,
            "updates": lambda: self.updates_page,
            "system_status": self._build_system_status_page,
            "about": self._build_about_page,
        }
        for key, fn in builders.items():
            page = fn()
            self.pages[key] = page
            self.stack.addWidget(page)

    # ---------------- 1. DASHBOARD ----------------
    def _build_dashboard_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(14)

        hdr = QHBoxLayout()
        t = QLabel("Tổng quan hoạt động thực tế")
        t.setObjectName("PageTitle")
        btn_ref = QPushButton("Làm mới")
        btn_ref.setObjectName("SecondaryBtn")
        btn_ref.clicked.connect(self.refresh_dashboard)
        hdr.addWidget(t)
        hdr.addStretch(1)
        hdr.addWidget(btn_ref)
        enable_zalo = QPushButton("Bật mở Zalo từ thông báo")
        def register():
            ok, msg = register_toast_protocol()
            QMessageBox.information(self, "Mở Zalo", msg)
        enable_zalo.clicked.connect(register)
        hdr.addWidget(enable_zalo)
        lay.addLayout(hdr)

        # Thẻ KPI thực tế
        kpi_grid = QGridLayout()
        self.kpi_labels: dict[str, QLabel] = {}
        kpi_defs = [
            ("tracked_groups", "Nhóm đang theo dõi"),
            ("vouchers_today", "Voucher phù hợp hôm nay"),
            ("vouchers_total", "Tổng voucher đã lưu"),
            ("favorites", "Voucher yêu thích"),
            ("processed", "Thông báo đã xử lý"),
            ("ignored", "Thông báo đã bỏ qua"),
            ("ai_quota", "Lượt gọi Gemini hôm nay"),
            ("listener_state", "Trạng thái Listener / Zalo"),
        ]
        for idx, (k, caption) in enumerate(kpi_defs):
            card = _card()
            cl = QVBoxLayout(card)
            cap = QLabel(caption)
            cap.setObjectName("MutedText")
            val = QLabel("0")
            val.setObjectName("StatValue")
            val.setWordWrap(True)
            cl.addWidget(cap)
            cl.addWidget(val)
            detail = QPushButton("Xem chi tiết →")
            detail.setObjectName("SecondaryBtn")
            detail.setCursor(Qt.CursorShape.PointingHandCursor)
            detail.clicked.connect(lambda _=False, key=k: self._dashboard_detail(key))
            cl.addWidget(detail)
            self.kpi_labels[k] = val
            kpi_grid.addWidget(card, idx // 4, idx % 4)
        lay.addLayout(kpi_grid)

        # Trạng thái kết nối thực tế
        status_card = _card()
        sl = QHBoxLayout(status_card)
        self.lbl_status_gemini = QLabel("Gemini: Chưa kiểm tra")
        self.lbl_status_firebase = QLabel("Firebase: Tắt")
        self.lbl_status_zalo = QLabel("Zalo Desktop: Đang kiểm tra...")
        sl.addWidget(self.lbl_status_gemini, 1)
        sl.addWidget(self.lbl_status_firebase, 1)
        sl.addWidget(self.lbl_status_zalo, 1)
        lay.addWidget(status_card)

        # Biểu đồ + Voucher mới nhất
        charts_row = QHBoxLayout()
        self.dash_chart_daily = BarChartWidget("Voucher phù hợp 7 ngày gần nhất", "#2563EB")
        self.dash_chart_cat = BarChartWidget("Phân bổ theo danh mục", "#16A34A")
        c1, c2 = _card(), _card()
        QVBoxLayout(c1).addWidget(self.dash_chart_daily)
        QVBoxLayout(c2).addWidget(self.dash_chart_cat)
        charts_row.addWidget(c1, 1)
        charts_row.addWidget(c2, 1)
        lay.addLayout(charts_row)

        latest_card = _card()
        ll = QVBoxLayout(latest_card)
        lt = QLabel("Voucher mới nhất")
        lt.setObjectName("SectionTitle")
        ll.addWidget(lt)
        self.dash_latest_table = QTableWidget(0, 5)
        self.dash_latest_table.setHorizontalHeaderLabels(["Sản phẩm", "Giá giảm", "Mã", "Nhóm", "Phương thức"])
        self.dash_latest_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.dash_latest_table.cellDoubleClicked.connect(lambda r, _: self._open_voucher_from_table(self.dash_latest_table, r))
        ll.addWidget(self.dash_latest_table)
        lay.addWidget(latest_card, 1)
        return self._wrap_scroll(w)

    # ---------------- 2. QUẢN LÝ NHÓM ZALO ----------------
    def _dashboard_detail(self, key: str) -> None:
        if key in ("processed", "ignored"):
            self.switch_page("logs")
            self.notif_filter.setCurrentIndex(1 if key == "processed" else 2)
        elif key == "vouchers_today":
            from datetime import datetime, timezone
            today = datetime.now(timezone.utc).date().isoformat()
            dlg = QDialog(self)
            dlg.setWindowTitle("Voucher hôm nay (UTC)")
            dlg.resize(900, 450)
            layout = QVBoxLayout(dlg)
            table = self._create_voucher_table()
            self._populate_voucher_table(table, self.ctx.voucher_repo.query(limit=10000, received_date=today))
            layout.addWidget(table)
            dlg.exec()
        elif key == "ai_quota":
            usage = self.ctx.usage_repo.get_today_usage()
            QMessageBox.information(self, "Gemini hôm nay", f"Lượt gọi: {usage['call_count']}\nCache: {usage['cache_hits']}\nOffline: {usage['offline_fallbacks']}")
        else:
            self.switch_page({"tracked_groups":"groups", "vouchers_total":"all_vouchers", "favorites":"favorites", "listener_state":"system_status"}[key])

    def _build_groups_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        t = QLabel("Quản lý nhóm Zalo theo dõi")
        t.setObjectName("PageTitle")
        lay.addWidget(t)

        toolbar = QHBoxLayout()
        self.grp_search = QLineEdit()
        self.grp_search.setPlaceholderText("Tìm theo tên nhóm hoặc nhu cầu riêng...")
        self.grp_search.textChanged.connect(self.refresh_groups)
        self.grp_sort = QComboBox()
        self.grp_sort.addItems(["updated_at", "name", "priority", "enabled"])
        self.grp_sort.currentIndexChanged.connect(self.refresh_groups)

        btn_add = QPushButton("Thêm nhóm")
        btn_add.setObjectName("PrimaryBtn")
        btn_add.clicked.connect(lambda: self._open_group_dialog(None))
        btn_clone = QPushButton("Sao chép cấu hình")
        btn_clone.setObjectName("SecondaryBtn")
        btn_clone.clicked.connect(self._clone_selected_group)
        btn_imp = QPushButton("Nhập JSON")
        btn_imp.setObjectName("SecondaryBtn")
        btn_imp.clicked.connect(self._import_groups)
        btn_exp = QPushButton("Xuất JSON")
        btn_exp.setObjectName("SecondaryBtn")
        btn_exp.clicked.connect(self._export_groups)

        for widget in (self.grp_search, self.grp_sort, btn_add, btn_clone, btn_imp, btn_exp):
            toolbar.addWidget(widget)
        lay.addLayout(toolbar)

        self.grp_table = QTableWidget(0, 6)
        self.grp_table.setHorizontalHeaderLabels(["Trạng thái", "Tên nhóm Zalo", "Tên hiển thị", "Chế độ nhu cầu", "Ưu tiên", "Cập nhật"])
        self.grp_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.grp_table.cellDoubleClicked.connect(self._edit_selected_group)
        lay.addWidget(self.grp_table, 1)

        actions = QHBoxLayout()
        for label, fn in [
            ("Sửa nhóm", self._edit_selected_group),
            ("Bật / Tắt theo dõi", self._toggle_selected_group),
            ("Xóa nhóm", self._delete_selected_group),
        ]:
            b = QPushButton(label)
            b.setObjectName("DangerBtn" if "Xóa" in label else "SecondaryBtn")
            b.clicked.connect(fn)
            actions.addWidget(b)
        actions.addStretch(1)
        lay.addLayout(actions)

        # Gợi ý nhóm tự động ghi nhận từ thông báo Zalo
        disc_card = _card()
        dl = QVBoxLayout(disc_card)
        dl.addWidget(QLabel("Nhóm Zalo vừa phát hiện từ thông báo (nhấp đúp để thêm nhanh):"))
        self.disc_list = QListWidget()
        self.disc_list.setMaximumHeight(110)
        self.disc_list.itemDoubleClicked.connect(self._quick_add_discovered)
        dl.addWidget(self.disc_list)
        lay.addWidget(disc_card)
        return w

    # ---------------- 3. NHU CẦU MUA SẮM ----------------
    def _build_preferences_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        t = QLabel("Quản lý nhu cầu mua sắm")
        t.setObjectName("PageTitle")
        lay.addWidget(t)

        nl_card = _card()
        nl_lay = QVBoxLayout(nl_card)
        nl_lay.addWidget(QLabel("Nhập nhanh bằng ngôn ngữ tự nhiên (tự động tách sản phẩm, mức giá, % giảm giá):"))
        self.nl_input = QLineEdit()
        self.nl_input.setPlaceholderText("Ví dụ: Tôi muốn mua giày sneaker nam dưới 1 triệu đồng, dầu gội Clear dưới 150 nghìn đồng và áo thun nam giảm giá từ 30% trở lên.")
        nl_row = QHBoxLayout()
        nl_row.addWidget(self.nl_input, 1)
        btn_parse = QPushButton("Phân tích & Thêm nhu cầu")
        btn_parse.setObjectName("PrimaryBtn")
        btn_parse.clicked.connect(self._parse_and_add_preferences)
        btn_add_manual = QPushButton("Thêm thủ công")
        btn_add_manual.setObjectName("SecondaryBtn")
        btn_add_manual.clicked.connect(lambda: self._open_pref_dialog(None))
        nl_row.addWidget(btn_parse)
        nl_row.addWidget(btn_add_manual)
        nl_lay.addLayout(nl_row)
        lay.addWidget(nl_card)

        self.pref_table = QTableWidget(0, 7)
        self.pref_table.setHorizontalHeaderLabels(["Trạng thái", "Tên nhu cầu", "Danh mục", "Thương hiệu", "Giá tối đa", "Giảm tối thiểu", "Ưu tiên"])
        self.pref_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.pref_table.cellDoubleClicked.connect(self._edit_selected_pref)
        lay.addWidget(self.pref_table, 1)

        act = QHBoxLayout()
        btn_edit = QPushButton("Sửa nhu cầu")
        btn_edit.setObjectName("SecondaryBtn")
        btn_edit.clicked.connect(self._edit_selected_pref)
        btn_del = QPushButton("Xóa nhu cầu")
        btn_del.setObjectName("DangerBtn")
        btn_del.clicked.connect(self._delete_selected_pref)
        act.addWidget(btn_edit)
        act.addWidget(btn_del)
        act.addStretch(1)
        lay.addLayout(act)
        return w

    # ---------------- 4, 5, 6. VOUCHER MỚI / TẤT CẢ / YÊU THÍCH ----------------
    def _build_new_vouchers_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 20, 24, 20)
        t = QLabel("Voucher mới phát hiện")
        t.setObjectName("PageTitle")
        lay.addWidget(t)
        self.new_vouchers_table = self._create_voucher_table()
        lay.addWidget(self.new_vouchers_table, 1)
        return w

    def _build_all_vouchers_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)

        t = QLabel("Tất cả voucher đã lưu")
        t.setObjectName("PageTitle")
        lay.addWidget(t)

        bar = QHBoxLayout()
        self.v_search = QLineEdit()
        self.v_search.setPlaceholderText("Tìm tên sản phẩm, mã voucher, nhóm...")
        self.v_search.textChanged.connect(self.refresh_vouchers)
        self.v_cat = QComboBox()
        self.v_cat.addItems(["Tất cả", *DEFAULT_CATEGORIES])
        self.v_cat.currentIndexChanged.connect(self.refresh_vouchers)
        self.v_sort = QComboBox()
        self.v_sort.addItems(["Mới nhất", "Độ phù hợp cao nhất"])
        self.v_sort.currentIndexChanged.connect(self.refresh_vouchers)
        btn_imp_csv = QPushButton("Nhập CSV")
        btn_imp_csv.setObjectName("SecondaryBtn")
        btn_imp_csv.clicked.connect(lambda: self._import_vouchers("csv"))
        btn_imp_json = QPushButton("Nhập JSON")
        btn_imp_json.setObjectName("SecondaryBtn")
        btn_imp_json.clicked.connect(lambda: self._import_vouchers("json"))
        btn_csv = QPushButton("Xuất CSV")
        btn_csv.setObjectName("SecondaryBtn")
        btn_csv.clicked.connect(lambda: self._export_vouchers("csv"))
        btn_json = QPushButton("Xuất JSON")
        btn_json.setObjectName("SecondaryBtn")
        btn_json.clicked.connect(lambda: self._export_vouchers("json"))
        for x in (self.v_search, self.v_cat, self.v_sort, btn_imp_csv, btn_imp_json, btn_csv, btn_json):
            bar.addWidget(x)
        lay.addLayout(bar)

        self.all_vouchers_table = self._create_voucher_table()
        lay.addWidget(self.all_vouchers_table, 1)
        return w

    def _build_favorites_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 20, 24, 20)
        t = QLabel("Voucher yêu thích")
        t.setObjectName("PageTitle")
        lay.addWidget(t)
        self.fav_vouchers_table = self._create_voucher_table()
        lay.addWidget(self.fav_vouchers_table, 1)
        return w

    def _create_voucher_table(self) -> QTableWidget:
        tbl = QTableWidget(0, 8)
        tbl.setHorizontalHeaderLabels(["Sản phẩm", "Danh mục", "Giá giảm", "Giảm %", "Mã voucher", "Nhóm nguồn", "Điểm / Nguồn", "Thời gian"])
        tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        tbl.cellDoubleClicked.connect(lambda r, _: self._open_voucher_from_table(tbl, r))
        return tbl

    # ---------------- 8. OCR HÌNH ẢNH ----------------
    def _build_ocr_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        t = QLabel("OCR Hình ảnh Voucher (Tesseract Tiếng Việt + Tiếng Anh)")
        t.setObjectName("PageTitle")
        lay.addWidget(t)

        ok, msg = OcrService.check_status()
        lbl_ocr = QLabel(f"Trạng thái Tesseract: {msg}")
        lbl_ocr.setObjectName("MutedText")
        lay.addWidget(lbl_ocr)

        drop = OcrDropZone()
        drop.file_dropped.connect(self._run_ocr_on_file)
        lay.addWidget(drop)

        bar = QHBoxLayout()
        b_pick = QPushButton("Chọn ảnh từ máy")
        b_pick.setObjectName("PrimaryBtn")
        b_pick.clicked.connect(self._pick_ocr_file)
        b_clip = QPushButton("Dán ảnh từ Clipboard")
        b_clip.setObjectName("SecondaryBtn")
        b_clip.clicked.connect(self._paste_ocr_clipboard)
        b_analyze = QPushButton("Phân tích & Lưu voucher")
        b_analyze.setObjectName("PrimaryBtn")
        b_analyze.clicked.connect(self._analyze_ocr_text)
        for b in (b_pick, b_clip, b_analyze):
            bar.addWidget(b)
        bar.addStretch(1)
        lay.addLayout(bar)

        self.ocr_text_edit = QPlainTextEdit()
        self.ocr_text_edit.setPlaceholderText("Văn bản trích xuất từ ảnh sẽ xuất hiện tại đây (có thể chỉnh sửa trước khi phân tích)...")
        self.ocr_result_edit = QPlainTextEdit()
        self.ocr_result_edit.setReadOnly(True)
        self.ocr_result_edit.setPlaceholderText("Kết quả trích xuất tên sản phẩm, giá, mã voucher, % giảm giá...")
        lay.addWidget(self.ocr_text_edit, 1)
        lay.addWidget(self.ocr_result_edit, 1)
        return w

    # ---------------- 9. NHẬT KÝ & KIỂM THỬ MẪU ----------------
    def _build_logs_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        t = QLabel("Nhật ký thông báo & Kiểm thử mẫu")
        t.setObjectName("PageTitle")
        lay.addWidget(t)

        sim_card = _card()
        sl = QVBoxLayout(sim_card)
        sl.addWidget(QLabel("Nhập thông báo mẫu để kiểm thử quy trình lọc (không giả lập thông báo hệ điều hành):"))
        row = QHBoxLayout()
        self.sim_group = QLineEdit()
        self.sim_group.setPlaceholderText("Tên nhóm Zalo (khớp với nhóm đã thêm)")
        self.sim_msg = QLineEdit()
        self.sim_msg.setPlaceholderText("Ví dụ: Giày sneaker Adidas giảm 42% còn 699k mã SHOE50 https://shopee.vn/demo")
        btn_sim = QPushButton("Chạy kiểm thử mẫu")
        btn_sim.setObjectName("PrimaryBtn")
        btn_sim.clicked.connect(self._run_sample_notification)
        row.addWidget(self.sim_group, 1)
        row.addWidget(self.sim_msg, 2)
        row.addWidget(btn_sim)
        sl.addLayout(row)
        lay.addWidget(sim_card)

        self.notif_filter = QComboBox()
        self.notif_filter.addItems(["Tất cả", "Đã xử lý", "Đã bỏ qua / lỗi"])
        self.notif_filter.currentIndexChanged.connect(self.refresh_logs)
        lay.addWidget(self.notif_filter)
        self.notif_table = QTableWidget(0, 5)
        self.notif_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.notif_table.cellDoubleClicked.connect(lambda row, _: self._notification_detail(row))
        self.notif_table.setHorizontalHeaderLabels(["Thời gian", "Nguồn", "Nhóm thô", "Trạng thái", "Nội dung"])
        self.notif_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        lay.addWidget(self.notif_table, 1)

        self.sys_log_box = QPlainTextEdit()
        self.sys_log_box.setReadOnly(True)
        self.sys_log_box.setMaximumHeight(160)
        lay.addWidget(QLabel("Nhật ký hệ thống & lỗi (đã che bí mật):"))
        lay.addWidget(self.sys_log_box)
        return w

    # ---------------- 10. THỐNG KÊ ----------------
    def _build_stats_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 20, 24, 20)
        t = QLabel("Thống kê lọc thông báo & sử dụng AI")
        t.setObjectName("PageTitle")
        lay.addWidget(t)
        self.stats_summary = QLabel("")
        self.stats_summary.setWordWrap(True)
        lay.addWidget(self.stats_summary)
        self.stats_chart_days = BarChartWidget("Voucher phù hợp theo ngày", "#2563EB")
        self.stats_chart_cats = BarChartWidget("Voucher theo danh mục sản phẩm", "#16A34A")
        lay.addWidget(self.stats_chart_days)
        lay.addWidget(self.stats_chart_cats)
        lay.addStretch(1)
        return w

    # ---------------- 10. QUẢN LÝ GEMINI API ----------------
    def _build_gemini_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        t = QLabel("Quản lý Gemini AI (Free Tier – Tùy chọn)")
        t.setObjectName("PageTitle")
        lay.addWidget(t)

        note = QLabel(
            "Lưu ý bảo mật & hạn mức: Gemini API Key (khác với Firebase Web API Key) được mã hóa bằng Windows DPAPI / Credential Manager "
            "và không bao giờ đồng bộ lên Firebase. Giới hạn 0–100 lượt/ngày (mặc định 30) là hạn mức nội bộ ứng dụng; "
            "hạn mức thực tế miễn phí phụ thuộc Google AI Studio Free Tier. Khi hết lượt hoặc mất mạng, ứng dụng tự dùng bộ lọc Offline."
        )
        note.setWordWrap(True)
        note.setObjectName("MutedText")
        lay.addWidget(note)

        card = _card()
        form = QFormLayout(card)
        self.gem_enabled = QCheckBox("Bật phân tích thông minh bằng Gemini AI")

        key_row = QHBoxLayout()
        self.gem_key = QLineEdit()
        self.gem_key.setEchoMode(QLineEdit.Password)
        self.gem_key.setPlaceholderText("Nhập Gemini API Key từ https://aistudio.google.com/apikey")
        self.gem_show_btn = QPushButton("Hiện")
        self.gem_show_btn.setObjectName("SecondaryBtn")
        self.gem_show_btn.setCheckable(True)
        self.gem_show_btn.toggled.connect(
            lambda checked: (
                self.gem_key.setEchoMode(QLineEdit.Normal if checked else QLineEdit.Password),
                self.gem_show_btn.setText("Ẩn" if checked else "Hiện"),
            )
        )
        b_open_aistudio = QPushButton("Mở AI Studio")
        b_open_aistudio.setObjectName("SecondaryBtn")
        b_open_aistudio.clicked.connect(lambda: webbrowser.open("https://aistudio.google.com/apikey"))
        key_row.addWidget(self.gem_key, 1)
        key_row.addWidget(self.gem_show_btn)
        key_row.addWidget(b_open_aistudio)

        self.gem_model = QComboBox()
        self.gem_model.setEditable(True)
        self.gem_model.addItem(DEFAULT_GEMINI_MODEL)
        self.gem_limit = QSpinBox()
        self.gem_limit.setRange(0, MAX_DAILY_AI_LIMIT)
        self.gem_usage_lbl = QLabel("0 / 30 lượt hôm nay (Còn lại: 30)")
        self.gem_storage_lbl = QLabel("Chưa lưu khóa")
        self.gem_net_status_lbl = QLabel("Chưa kiểm tra mạng")
        self.gem_net_status_lbl.setWordWrap(True)
        self.gem_conn_status_lbl = QLabel("Chưa kiểm tra kết nối")
        self.gem_conn_status_lbl.setWordWrap(True)

        form.addRow("Trạng thái AI:", self.gem_enabled)
        form.addRow("Gemini API Key:", key_row)
        form.addRow("Lưu trữ bảo mật:", self.gem_storage_lbl)
        form.addRow("Mô hình (ưu tiên Flash-Lite):", self.gem_model)
        form.addRow("Giới hạn nội bộ/ngày:", self.gem_limit)
        form.addRow("Sử dụng hôm nay:", self.gem_usage_lbl)
        form.addRow("Kết nối mạng:", self.gem_net_status_lbl)
        form.addRow("Xác thực & Độ trễ:", self.gem_conn_status_lbl)
        lay.addWidget(card)

        btns = QHBoxLayout()
        b_net = QPushButton("Kiểm tra mạng")
        b_net.setObjectName("SecondaryBtn")
        b_net.clicked.connect(self._check_gemini_network)
        b_verify = QPushButton("Xác thực API Key")
        b_verify.setObjectName("SecondaryBtn")
        b_verify.clicked.connect(self._verify_gemini_key)
        b_models = QPushButton("Tải danh sách mô hình")
        b_models.setObjectName("SecondaryBtn")
        b_models.clicked.connect(self._load_gemini_models)
        b_test = QPushButton("Kiểm tra kết nối & Phân tích mẫu")
        b_test.setObjectName("SecondaryBtn")
        b_test.clicked.connect(self._test_gemini)
        b_save = QPushButton("Lưu API Key & Cài đặt")
        b_save.setObjectName("PrimaryBtn")
        b_save.clicked.connect(self._save_gemini)
        b_del = QPushButton("Xóa API Key")
        b_del.setObjectName("DangerBtn")
        b_del.clicked.connect(self._delete_gemini_key)
        for b in (b_net, b_verify, b_models, b_test, b_save, b_del):
            btns.addWidget(b)
        btns.addStretch(1)
        lay.addLayout(btns)

        self.gem_test_output = QPlainTextEdit()
        self.gem_test_output.setReadOnly(True)
        self.gem_test_output.setPlaceholderText(
            "Kết quả kiểm tra câu mẫu ('Giày sneaker nam Adidas giảm 40%, giá 699.000 đồng, mã voucher SHOE40.') sẽ hiện tại đây..."
        )
        lay.addWidget(self.gem_test_output, 1)
        return w

    # ---------------- 11. ĐỒNG BỘ FIREBASE ----------------
    def _build_firebase_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        t = QLabel("Đồng bộ Firebase (Spark Miễn phí – Tùy chọn)")
        t.setObjectName("PageTitle")
        lay.addWidget(t)

        note = QLabel(
            "Ứng dụng chỉ dùng Firebase Auth + Cloud Firestore gói Spark (0đ/tháng). "
            "Lưu ý: Firebase Web API Key dùng để nhận diện dự án Firebase, hoàn toàn khác với Gemini API Key."
        )
        note.setWordWrap(True)
        note.setObjectName("MutedText")
        lay.addWidget(note)

        card = _card()
        form = QFormLayout(card)
        self.fb_enabled = QCheckBox("Bật đồng bộ Firebase (không bắt buộc nếu chỉ dùng cục bộ)")
        self.fb_auto = QCheckBox("Tự động đưa thay đổi vào hàng đợi đồng bộ")
        self.fb_project = QLineEdit()
        self.fb_project.setPlaceholderText("Ví dụ: smart-voucher-spark")
        self.fb_web_key = QLineEdit()
        self.fb_web_key.setPlaceholderText("Web API Key từ Project Settings -> Your apps")
        self.fb_app_id = QLineEdit()
        self.fb_app_id.setPlaceholderText("1:123456789:web:abcdef (tùy chọn)")
        self.fb_auth_domain = QLineEdit()
        self.fb_auth_domain.setPlaceholderText("project-id.firebaseapp.com")
        self.fb_device_name = QLineEdit()
        self.fb_last_sync = QLabel("Chưa đồng bộ")
        self.fb_queue_lbl = QLabel("0 mục đang chờ trong hàng đợi Offline")
        self.fb_conn_lbl = QLabel("Chưa kiểm tra Firestore")
        self.fb_conn_lbl.setWordWrap(True)

        form.addRow("Kích hoạt:", self.fb_enabled)
        form.addRow("Tự động đồng bộ:", self.fb_auto)
        form.addRow("Firebase Project ID:", self.fb_project)
        form.addRow("Firebase Web API Key:", self.fb_web_key)
        form.addRow("Firebase App ID:", self.fb_app_id)
        form.addRow("Auth Domain:", self.fb_auth_domain)
        form.addRow("Tên thiết bị:", self.fb_device_name)
        form.addRow("Lần đồng bộ cuối:", self.fb_last_sync)
        form.addRow("Hàng đợi Offline:", self.fb_queue_lbl)
        form.addRow("Trạng thái Firestore:", self.fb_conn_lbl)
        lay.addWidget(card)

        row1 = QHBoxLayout()
        b_console = QPushButton("Mở Firebase Console")
        b_console.setObjectName("SecondaryBtn")
        b_console.clicked.connect(lambda: webbrowser.open("https://console.firebase.google.com/"))
        b_guide = QPushButton("Hướng dẫn cấu hình")
        b_guide.setObjectName("SecondaryBtn")
        b_guide.clicked.connect(lambda: FirebaseGuideDialog(self).exec())
        b_import_json = QPushButton("Nhập cấu hình Firebase JSON")
        b_import_json.setObjectName("SecondaryBtn")
        b_import_json.clicked.connect(self._import_firebase_json)
        b_validate = QPushButton("Kiểm tra cấu hình")
        b_validate.setObjectName("SecondaryBtn")
        b_validate.clicked.connect(self._validate_firebase_cfg)
        for b in (b_console, b_guide, b_import_json, b_validate):
            row1.addWidget(b)
        row1.addStretch(1)
        lay.addLayout(row1)

        row2 = QHBoxLayout()
        b_save = QPushButton("Lưu cấu hình Firebase")
        b_save.setObjectName("SecondaryBtn")
        b_save.clicked.connect(self._save_firebase_cfg)
        b_test_fs = QPushButton("Kiểm tra Firestore")
        b_test_fs.setObjectName("SecondaryBtn")
        b_test_fs.clicked.connect(self._test_firestore)
        b_sync = QPushButton("Đồng bộ ngay")
        b_sync.setObjectName("PrimaryBtn")
        b_sync.clicked.connect(self._sync_now)
        b_clear = QPushButton("Xóa cấu hình cục bộ")
        b_clear.setObjectName("DangerBtn")
        b_clear.clicked.connect(self._clear_firebase_local)
        for b in (b_save, b_test_fs, b_sync, b_clear):
            row2.addWidget(b)
        row2.addStretch(1)
        lay.addLayout(row2)
        lay.addStretch(1)
        return w

    # ---------------- 12. QUẢN LÝ TÀI KHOẢN ----------------
    def _build_account_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        t = QLabel("Tài khoản Firebase & Quản lý thiết bị")
        t.setObjectName("PageTitle")
        lay.addWidget(t)

        sec_note = QLabel(
            "Bảo mật đăng nhập: Mật khẩu chỉ gửi một lần khi Đăng nhập/Đăng ký tới Firebase Authentication và KHÔNG lưu trên ổ đĩa. "
            "Ứng dụng dùng refresh token bảo mật trong Windows Credential Manager / DPAPI."
        )
        sec_note.setWordWrap(True)
        sec_note.setObjectName("MutedText")
        lay.addWidget(sec_note)

        card = _card()
        form = QFormLayout(card)
        self.acc_email = QLineEdit()
        self.acc_pass = QLineEdit()
        self.acc_pass.setEchoMode(QLineEdit.Password)
        self.acc_status = QLabel("Chưa đăng nhập")
        form.addRow("Email:", self.acc_email)
        form.addRow("Mật khẩu:", self.acc_pass)
        form.addRow("Trạng thái:", self.acc_status)
        lay.addWidget(card)

        btns = QHBoxLayout()
        for label, fn in [
            ("Đăng nhập", self._acc_login),
            ("Đăng ký", self._acc_signup),
            ("Quên mật khẩu", self._acc_reset),
            ("Đăng xuất", self._acc_logout),
            ("Tải danh sách thiết bị", self._load_devices),
        ]:
            b = QPushButton(label)
            b.setObjectName("PrimaryBtn" if label == "Đăng nhập" else "SecondaryBtn")
            b.clicked.connect(fn)
            btns.addWidget(b)
        btns.addStretch(1)
        lay.addLayout(btns)

        self.devices_list = QListWidget()
        lay.addWidget(QLabel("Các thiết bị đã liên kết cùng tài khoản:"))
        lay.addWidget(self.devices_list, 1)
        return w

    # ---------------- 13. CÀI ĐẶT ----------------
    def _build_settings_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        t = QLabel("Cài đặt chung, OCR, Thông báo & Quyền riêng tư")
        t.setObjectName("PageTitle")
        lay.addWidget(t)

        card = _card()
        form = QFormLayout(card)
        self.set_theme = QComboBox()
        self.set_theme.addItems(["system", "light", "dark"])
        self.set_windows_start = QCheckBox("Khởi động cùng Windows (chế độ nền)")
        self.set_ai_enrich = QCheckBox("Dùng Gemini để bổ sung thông tin voucher đã khớp")
        self.set_auto_listener = QCheckBox("Tự động theo dõi khi mở ứng dụng")
        self.set_tray = QCheckBox("Đóng cửa sổ để chạy nền trong khay hệ thống")
        self.set_sound = QCheckBox("Phát âm thanh khi có voucher phù hợp")
        self.set_suppress_zalo = QCheckBox("Ẩn thông báo Zalo gốc sau khi đã đọc (chỉ nhóm đang theo dõi)")
        self.set_dnd = QCheckBox("Bật chế độ Không làm phiền (DND)")
        self.set_dnd_start = QLineEdit()
        self.set_dnd_end = QLineEdit()
        self.set_dedup = QSpinBox()
        self.set_dedup.setRange(60, 86400)
        self.set_retention = QSpinBox()
        self.set_retention.setRange(7, 365)

        tess_row = QHBoxLayout()
        self.set_tess_path = QLineEdit()
        self.set_tess_path.setPlaceholderText(r"Tự động tìm hoặc chọn C:\Program Files\Tesseract-OCR\tesseract.exe")
        b_pick_tess = QPushButton("Chọn...")
        b_pick_tess.setObjectName("SecondaryBtn")
        b_pick_tess.clicked.connect(self._browse_tesseract_exe)
        b_chk_tess = QPushButton("Kiểm tra OCR")
        b_chk_tess.setObjectName("SecondaryBtn")
        b_chk_tess.clicked.connect(self._check_tesseract_btn)
        b_inst_tess = QPushButton("Cài Tesseract (winget)")
        b_inst_tess.setObjectName("SecondaryBtn")
        b_inst_tess.clicked.connect(lambda: prompt_install_tesseract_with_winget(self))
        tess_row.addWidget(self.set_tess_path, 1)
        tess_row.addWidget(b_pick_tess)
        tess_row.addWidget(b_chk_tess)
        tess_row.addWidget(b_inst_tess)

        form.addRow("Giao diện (Theme):", self.set_theme)
        form.addRow("Gemini:", self.set_ai_enrich)
        form.addRow("Khởi động:", self.set_auto_listener)
        form.addRow("Windows:", self.set_windows_start)
        form.addRow("Chạy nền:", self.set_tray)
        form.addRow("Âm thanh:", self.set_sound)
        form.addRow("Thông báo Zalo gốc:", self.set_suppress_zalo)
        form.addRow("Không làm phiền:", self.set_dnd)
        form.addRow("Bắt đầu DND (HH:MM):", self.set_dnd_start)
        form.addRow("Kết thúc DND (HH:MM):", self.set_dnd_end)
        form.addRow("Chống trùng lặp (giây):", self.set_dedup)
        form.addRow("Lưu nhật ký (ngày):", self.set_retention)
        form.addRow("Đường dẫn Tesseract OCR:", tess_row)
        lay.addWidget(card)

        lim_note = QLabel(
            "Giới hạn hệ điều hành Windows đối với thông báo Zalo gốc: Windows Notification Listener cho phép đọc thông báo "
            "khi ứng dụng có Package Identity (MSIX) và được cấp quyền. Bạn nên tắt âm thanh riêng của từng nhóm săn sale ngay trong Zalo "
            "(giữ thông báo đẩy bật) để tránh bị làm phiền kép."
        )
        lim_note.setWordWrap(True)
        lim_note.setObjectName("MutedText")
        lay.addWidget(lim_note)

        btns = QHBoxLayout()
        b_save = QPushButton("Lưu cài đặt")
        b_save.setObjectName("PrimaryBtn")
        b_save.clicked.connect(self._save_general_settings)
        b_wiz = QPushButton("Chạy lại Setup Wizard 6 bước")
        b_wiz.setObjectName("SecondaryBtn")
        b_wiz.clicked.connect(self._open_setup_wizard)
        b_perm = QPushButton("Kiểm tra quyền đọc thông báo Windows")
        b_perm.setObjectName("SecondaryBtn")
        b_perm.clicked.connect(self._check_win_perm)
        b_backup = QPushButton("Sao lưu dữ liệu (JSON)")
        b_backup.setObjectName("SecondaryBtn")
        b_backup.clicked.connect(self._backup_db)
        b_restore = QPushButton("Khôi phục sao lưu")
        b_restore.setObjectName("SecondaryBtn")
        b_restore.clicked.connect(self._restore_db)
        b_wipe = QPushButton("Xóa toàn bộ dữ liệu cá nhân")
        b_wipe.setObjectName("DangerBtn")
        b_wipe.clicked.connect(self._wipe_data)
        for b in (b_save, b_wiz, b_perm, b_backup, b_restore, b_wipe):
            btns.addWidget(b)
        lay.addLayout(btns)
        lay.addStretch(1)
        return w

    # ---------------- 14. TRẠNG THÁI HỆ THỐNG ----------------
    def _build_system_status_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        t = QLabel(f"Trạng thái hệ thống & Chẩn đoán tự động (V{APP_VERSION})")
        t.setObjectName("PageTitle")
        lay.addWidget(t)

        self.sys_status_mode_lbl = QLabel("")
        self.sys_status_mode_lbl.setWordWrap(True)
        lay.addWidget(self.sys_status_mode_lbl)

        self.sys_status_box = QPlainTextEdit()
        self.sys_status_box.setReadOnly(True)
        lay.addWidget(self.sys_status_box, 1)

        row1 = QHBoxLayout()
        b_check_all = QPushButton("Kiểm tra tất cả")
        b_check_all.setObjectName("PrimaryBtn")
        b_check_all.clicked.connect(self._refresh_system_status_live)
        b_wizard = QPushButton("Mở Setup Wizard")
        b_wizard.setObjectName("SecondaryBtn")
        b_wizard.clicked.connect(self._open_setup_wizard)
        b_repair = QPushButton("Sửa dependencies")
        b_repair.setObjectName("SecondaryBtn")
        b_repair.clicked.connect(self._launch_repair_deps)
        b_gem = QPushButton("Kiểm tra Gemini")
        b_gem.setObjectName("SecondaryBtn")
        b_gem.clicked.connect(self._test_gemini)
        b_fb = QPushButton("Kiểm tra Firebase")
        b_fb.setObjectName("SecondaryBtn")
        b_fb.clicked.connect(self._test_firestore)
        for b in (b_check_all, b_wizard, b_repair, b_gem, b_fb):
            row1.addWidget(b)
        row1.addStretch(1)
        lay.addLayout(row1)

        row2 = QHBoxLayout()
        b_logs = QPushButton("Mở thư mục log")
        b_logs.setObjectName("SecondaryBtn")
        b_logs.clicked.connect(self._open_logs_folder)
        b_diag = QPushButton("Xuất báo cáo chẩn đoán")
        b_diag.setObjectName("SecondaryBtn")
        b_diag.clicked.connect(self._export_diagnostic_report)
        b_reset = QPushButton("Khôi phục cấu hình")
        b_reset.setObjectName("DangerBtn")
        b_reset.clicked.connect(self._reset_config_defaults)
        for b in (b_logs, b_diag, b_reset):
            row2.addWidget(b)
        row2.addStretch(1)
        lay.addLayout(row2)
        return w

    # ---------------- GIỚI THIỆU ----------------
    def _build_about_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 20, 24, 20)
        t = QLabel(f"Giới thiệu {APP_DISPLAY_TITLE}")
        t.setObjectName("PageTitle")
        lay.addWidget(t)
        card = _card()
        cl = QVBoxLayout(card)
        txt = QLabel(
            f"Phiên bản: {APP_VERSION} – Full Edition (Price Tracker, Wishlist, Reminder, AI Learning, Trợ lý AI, Bảo mật Link, Update Manager)\n"
            f"Cơ chế bảo vệ bí mật: {self.ctx.security.backend_name}\n"
            f"Thư mục dữ liệu cục bộ: {self.ctx.data_dir}\n"
            f"Chế độ đang chạy: {operating_mode_label(self.ctx.get_operating_mode())}\n\n"
            "Smart Voucher AI V7.0 tiếp nhận thông báo Zalo do hệ điều hành cung cấp (không đăng nhập Zalo, không dùng API không chính thức), "
            "lọc thông minh bằng bộ lọc Offline kết hợp tùy chọn Gemini Free Tier và đồng bộ tùy chọn qua Firebase Spark miễn phí.\n"
            "Cam kết chi phí 0 đồng/tháng trong hạn mức miễn phí — không tự bật thanh toán."
        )
        txt.setWordWrap(True)
        cl.addWidget(txt)
        lay.addWidget(card)
        lay.addStretch(1)
        return w

    # ---------------- LÀM MỚI DỮ LIỆU ----------------
    def refresh_all_views(self) -> None:
        self.refresh_dashboard()
        self.refresh_groups()
        self.refresh_preferences()
        self.refresh_vouchers()
        self.refresh_logs()
        self.refresh_configs()
        self.price_tracker_page.refresh()
        self.wishlist_budget_page.refresh()
        self.reminders_page.refresh()
        self.recommendations_page.refresh()
        self.security_backup_page.refresh()
        self.refresh_system_status_panel(check_network=False)

    def refresh_dashboard(self) -> None:
        limit = int(self.ctx.settings_repo.get("daily_ai_limit", 30))
        stats = self.ctx.dashboard_repo.get_stats(limit)
        self.kpi_labels["tracked_groups"].setText(f"{stats.tracked_groups_count} / {stats.total_groups_count}")
        self.kpi_labels["vouchers_today"].setText(str(stats.vouchers_today))
        self.kpi_labels["vouchers_total"].setText(str(stats.vouchers_total))
        self.kpi_labels["favorites"].setText(str(stats.favorites_count))
        self.kpi_labels["processed"].setText(str(stats.notifications_processed))
        self.kpi_labels["ignored"].setText(str(stats.notifications_ignored))
        self.kpi_labels["ai_quota"].setText(f"{stats.ai_calls_today} / {stats.ai_daily_limit}")
        self.kpi_labels["listener_state"].setText("Đang chạy" if self.ctx.listener.is_running else "Đang dừng")
        state_label = self.kpi_labels["listener_state"]
        state_label.setProperty("running", bool(self.ctx.listener.is_running))
        state_label.style().unpolish(state_label)
        state_label.style().polish(state_label)

        has_key = self.ctx.security.has_gemini_key()
        ai_on = bool(self.ctx.settings_repo.get("ai_enabled", True))
        self.lbl_status_gemini.setText(f"Gemini: {'Sẵn sàng' if (has_key and ai_on) else ('Đang tắt' if not ai_on else 'Chưa nhập API Key')}")
        fb_on = bool(self.ctx.settings_repo.get("firebase_enabled", False))
        self.lbl_status_firebase.setText(f"Firebase: {'Đã bật' if fb_on else 'Chỉ dùng cục bộ'}")
        _, zalo_msg = check_zalo_desktop_running()
        self.lbl_status_zalo.setText(f"Zalo: {zalo_msg}")

        self.dash_chart_daily.set_data(stats.daily_voucher_series)
        self.dash_chart_cat.set_data(stats.category_distribution)
        self.stats_chart_days.set_data(stats.daily_voucher_series)
        self.stats_chart_cats.set_data(stats.category_distribution)
        total_notif = stats.notifications_processed + stats.notifications_ignored
        rate = (stats.notifications_processed / total_notif * 100) if total_notif else 0.0
        self.stats_summary.setText(
            f"Tổng thông báo đã tiếp nhận: {total_notif}  •  Phù hợp: {stats.notifications_processed} ({rate:.1f}%)  •  Đã bỏ qua: {stats.notifications_ignored}"
        )

        latest = self.ctx.voucher_repo.query(limit=8)
        self.dash_latest_table.setRowCount(len(latest))
        self.dash_latest_table._vouchers = latest  # type: ignore[attr-defined]
        for r, v in enumerate(latest):
            self.dash_latest_table.setItem(r, 0, QTableWidgetItem(v.product_name))
            self.dash_latest_table.setItem(r, 1, QTableWidgetItem(_format_vnd(v.sale_price)))
            self.dash_latest_table.setItem(r, 2, QTableWidgetItem(v.voucher_code or "—"))
            self.dash_latest_table.setItem(r, 3, QTableWidgetItem(v.source_group_name))
            self.dash_latest_table.setItem(r, 4, QTableWidgetItem(v.analysis_method))

    def refresh_groups(self) -> None:
        items = self.ctx.group_repo.list_all(self.grp_search.text(), self.grp_sort.currentText())
        self.grp_table.setRowCount(len(items))
        self.grp_table._groups = items  # type: ignore[attr-defined]
        for r, g in enumerate(items):
            self.grp_table.setItem(r, 0, QTableWidgetItem("Đang theo dõi" if g.enabled else "Tạm tắt"))
            self.grp_table.setItem(r, 1, QTableWidgetItem(g.zalo_name))
            self.grp_table.setItem(r, 2, QTableWidgetItem(g.display_name))
            self.grp_table.setItem(r, 3, QTableWidgetItem("Nhu cầu chung" if g.use_global_preferences else g.custom_needs[:40]))
            self.grp_table.setItem(r, 4, QTableWidgetItem(g.priority_level))
            self.grp_table.setItem(r, 5, QTableWidgetItem(g.updated_at[:19]))

        self.disc_list.clear()
        for d in self.ctx.group_repo.list_discovered_groups():
            it = QListWidgetItem(f"{d['zalo_name']} (thấy {d['seen_count']} lần)")
            it.setData(Qt.UserRole, d["zalo_name"])
            self.disc_list.addItem(it)

    def refresh_preferences(self) -> None:
        items = self.ctx.pref_repo.list_all()
        self.pref_table.setRowCount(len(items))
        self.pref_table._prefs = items  # type: ignore[attr-defined]
        for r, p in enumerate(items):
            self.pref_table.setItem(r, 0, QTableWidgetItem("Bật" if p.enabled else "Tắt"))
            self.pref_table.setItem(r, 1, QTableWidgetItem(p.name))
            self.pref_table.setItem(r, 2, QTableWidgetItem(p.category or "Khác"))
            self.pref_table.setItem(r, 3, QTableWidgetItem(p.brand or "Mọi hãng"))
            self.pref_table.setItem(r, 4, QTableWidgetItem(_format_vnd(p.max_price)))
            self.pref_table.setItem(r, 5, QTableWidgetItem(f"{p.min_discount_percent}%" if p.min_discount_percent else "—"))
            self.pref_table.setItem(r, 6, QTableWidgetItem(p.priority_level))

    def _populate_voucher_table(self, tbl: QTableWidget, items: list[VoucherItem]) -> None:
        tbl.setRowCount(len(items))
        tbl._vouchers = items  # type: ignore[attr-defined]
        for r, v in enumerate(items):
            fav_mark = "★ " if v.is_favorite else ""
            tbl.setItem(r, 0, QTableWidgetItem(fav_mark + v.product_name))
            tbl.setItem(r, 1, QTableWidgetItem(v.category))
            tbl.setItem(r, 2, QTableWidgetItem(_format_vnd(v.sale_price)))
            tbl.setItem(r, 3, QTableWidgetItem(f"-{v.discount_percent}%" if v.discount_percent else "—"))
            tbl.setItem(r, 4, QTableWidgetItem(v.voucher_code or "—"))
            tbl.setItem(r, 5, QTableWidgetItem(v.source_group_name))
            tbl.setItem(r, 6, QTableWidgetItem(f"{v.match_score:.2f} • {v.analysis_method}"))
            tbl.setItem(r, 7, QTableWidgetItem(v.received_at[:19]))

    def refresh_vouchers(self) -> None:
        new_items = self.ctx.voucher_repo.query(limit=30)
        self._populate_voucher_table(self.new_vouchers_table, new_items)

        sort_key = "score" if self.v_sort.currentIndex() == 1 else "time"
        all_items = self.ctx.voucher_repo.query(
            search=self.v_search.text(),
            category=self.v_cat.currentText(),
            sort_by=sort_key,
            limit=300,
        )
        self._populate_voucher_table(self.all_vouchers_table, all_items)

        fav_items = self.ctx.voucher_repo.query(favorites_only=True, limit=200)
        self._populate_voucher_table(self.fav_vouchers_table, fav_items)

    def refresh_logs(self) -> None:
        mode = self.notif_filter.currentIndex()
        notifs = self.ctx.notif_repo.list_recent(500, status_filter={1: "processed", 2: "ignored"}.get(mode, ""))
        self._notification_rows = notifs
        self.notif_table.setRowCount(len(notifs))
        for r, n in enumerate(notifs):
            self.notif_table.setItem(r, 0, QTableWidgetItem(str(n["received_at"])[:19]))
            self.notif_table.setItem(r, 1, QTableWidgetItem(str(n["source_app"])))
            self.notif_table.setItem(r, 2, QTableWidgetItem(str(n["group_name_raw"])))
            self.notif_table.setItem(r, 3, QTableWidgetItem(str(n["status"])))
            self.notif_table.setItem(r, 4, QTableWidgetItem(str(n["content"])[:100]))

        logs = self.ctx.log_repo.list_recent(80)
        self.sys_log_box.setPlainText(
            "\n".join(f"[{x['created_at'][:19]}] [{x['level']}] {x['component']}: {x['message']}" for x in logs)
        )

    def _notification_detail(self, row: int) -> None:
        if not 0 <= row < len(self._notification_rows):
            return
        n = self._notification_rows[row]
        dlg = QDialog(self)
        dlg.setWindowTitle("Chi tiết thông báo")
        dlg.resize(700, 450)
        layout = QVBoxLayout(dlg)
        reasons = {"PROCESSED":"Đã xử lý", "IGNORED_UNTRACKED":"Nhóm chưa được theo dõi", "IGNORED_DUPLICATE":"Thông báo trùng", "IGNORED_NO_MATCH":"Không phù hợp bộ lọc", "ERROR":"Lỗi xử lý"}
        info = QPlainTextEdit(f"Nhóm: {n['group_name_raw']}\nNgười gửi: {n['sender_name']}\nThời gian: {n['received_at']}\nTrạng thái: {reasons.get(n['status'], n['status'])}\n\n{n['expanded_content'] or n['content']}")
        info.setReadOnly(True)
        layout.addWidget(info)
        def launch():
            QApplication.clipboard().setText(n['group_name_raw'])
            ok, msg = open_zalo()
            if not ok: QMessageBox.warning(dlg, "Zalo", msg)
        for label, action in [("Mở Zalo (sao chép tên nhóm)", launch), ("Sao chép nội dung", lambda: QApplication.clipboard().setText(n['expanded_content'] or n['content']))]:
            b = QPushButton(label); b.clicked.connect(action); layout.addWidget(b)
        if n['status'] in ("IGNORED_NO_MATCH", "IGNORED_UNTRACKED"):
            retry = QPushButton("Phân tích lại theo bộ lọc hiện tại")
            def run_retry():
                retry.setEnabled(False)
                def done(result):
                    retry.setEnabled(True)
                    self.refresh_all_views()
                    QMessageBox.information(self, "Phân tích lại", result[0])
                def failed(exc):
                    retry.setEnabled(True)
                    QMessageBox.warning(self, "Phân tích lại", str(exc))
                self._run_bg(lambda: self.ctx.pipeline.process_incoming_notification(
                    source_app=n['source_app'], title=n['title'], content=n['content'],
                    expanded_content=n['expanded_content'], sub_text=n['group_name_raw'],
                    notification_key=n['notification_key'], retry_ignored=True), done, failed)
            retry.clicked.connect(run_retry)
            layout.addWidget(retry)
        dlg.exec()

    def refresh_configs(self) -> None:
        s = self.ctx.settings_repo.get_all()
        mode = self.ctx.get_operating_mode()
        self.lbl_mode_badge.setText(f"Chế độ: {mode.upper()} Mode")

        self.gem_enabled.setChecked(bool(s.get("ai_enabled", True)))
        stored_gem_key = self.ctx.security.get_secret("gemini_api_key")
        if not self.gem_key.hasFocus():
            self.gem_key.setText(stored_gem_key)
        self.gem_storage_lbl.setText(
            f"{self.ctx.security.mask_secret(stored_gem_key)} • {self.ctx.security.backend_name}"
        )
        model = str(s.get("gemini_model") or DEFAULT_GEMINI_MODEL)
        if self.gem_model.findText(model) == -1:
            self.gem_model.addItem(model)
        self.gem_model.setCurrentText(model)
        limit = int(s.get("daily_ai_limit", 30))
        self.gem_limit.setValue(limit)
        usage = self.ctx.usage_repo.get_today_usage()
        remaining = max(0, limit - int(usage["call_count"]))
        self.gem_usage_lbl.setText(
            f"{usage['call_count']} / {limit} lượt gọi hôm nay (Còn lại: {remaining} • Cache: {usage['cache_hits']} • Dự phòng Offline: {usage['offline_fallbacks']})"
        )
        g_status = str(s.get("gemini_last_status") or "not_tested")
        g_lat = int(s.get("gemini_last_latency_ms") or 0)
        g_err = str(s.get("gemini_last_error") or "")
        self.gem_conn_status_lbl.setText(
            f"Trạng thái: {g_status} • Độ trễ: {g_lat} ms" + (f" • Ghi chú: {g_err}" if g_err else "")
        )

        self.fb_enabled.setChecked(bool(s.get("firebase_enabled", False)))
        self.fb_auto.setChecked(bool(s.get("firebase_auto_sync", True)))
        self.fb_project.setText(str(s.get("firebase_project_id") or ""))
        self.fb_web_key.setText(str(s.get("firebase_web_api_key") or ""))
        self.fb_app_id.setText(str(s.get("firebase_app_id") or ""))
        self.fb_auth_domain.setText(str(s.get("firebase_auth_domain") or ""))
        self.fb_device_name.setText(str(s.get("device_name") or ""))
        self.fb_last_sync.setText(str(s.get("last_sync_at") or "Chưa đồng bộ"))
        self.fb_queue_lbl.setText(f"{self.ctx.sync_queue_repo.pending_count()} mục đang chờ đồng bộ")
        self.fb_conn_lbl.setText(f"Trạng thái: {s.get('firebase_last_status') or 'not_tested'}")

        email = str(s.get("firebase_email") or "")
        uid = str(s.get("firebase_uid") or "")
        self.acc_email.setText(email)
        self.acc_status.setText(f"Đã đăng nhập ({email})" if uid else "Chưa đăng nhập")

        self.set_theme.setCurrentText(str(s.get("theme_mode") or "system"))
        from app.services.autostart import enabled
        self.set_windows_start.setChecked(enabled())
        self.set_ai_enrich.setChecked(bool(s.get("ai_enrich_matches", False)))
        self.set_auto_listener.setChecked(bool(s.get("auto_listener", True)))
        self.set_tray.setChecked(bool(s.get("close_to_tray", True)))
        self.set_sound.setChecked(bool(s.get("notify_sound", True)))
        self.set_suppress_zalo.setChecked(bool(s.get("suppress_native_zalo_toast", False)))
        self.set_dnd.setChecked(bool(s.get("notify_dnd_enabled", False)))
        self.set_dnd_start.setText(str(s.get("notify_dnd_start") or "23:00"))
        self.set_dnd_end.setText(str(s.get("notify_dnd_end") or "07:00"))
        self.set_dedup.setValue(int(s.get("dedup_window_seconds") or 3600))
        self.set_retention.setValue(int(s.get("retention_days") or 90))
        self.set_tess_path.setText(str(s.get("tesseract_path") or ""))

    # ---------------- HÀNH ĐỘNG NHÓM & NHU CẦU ----------------
    def _open_group_dialog(self, group: ZaloGroup | None, preset_name: str = "") -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("Thêm / Sửa nhóm Zalo")
        dlg.resize(460, 420)
        form = QFormLayout(dlg)

        ed_zalo = QLineEdit(group.zalo_name if group else preset_name)
        ed_disp = QLineEdit(group.display_name if group else preset_name)
        chk_en = QCheckBox("Bật theo dõi nhóm này")
        chk_en.setChecked(group.enabled if group else True)
        chk_global = QCheckBox("Dùng nhu cầu mua sắm chung")
        chk_global.setChecked(group.use_global_preferences if group else True)
        ed_needs = QLineEdit(group.custom_needs if group else "")
        ed_prio_kw = QLineEdit(", ".join(group.priority_keywords) if group else "")
        ed_excl_kw = QLineEdit(", ".join(group.exclude_keywords) if group else "")
        ed_max_price = QLineEdit(str(group.max_price) if (group and group.max_price is not None) else "")
        ed_min_disc = QLineEdit(str(group.min_discount_percent) if (group and group.min_discount_percent is not None) else "")
        cb_prio = QComboBox()
        cb_prio.addItems(["HIGH", "MEDIUM", "LOW"])
        cb_prio.setCurrentText(group.priority_level if group else "MEDIUM")

        form.addRow("Tên chính xác trên thông báo Zalo:", ed_zalo)
        form.addRow("Tên hiển thị:", ed_disp)
        form.addRow(chk_en)
        form.addRow(chk_global)
        form.addRow("Nhu cầu riêng (nếu bỏ chọn chung):", ed_needs)
        form.addRow("Từ khóa ưu tiên (dấu phẩy):", ed_prio_kw)
        form.addRow("Từ khóa loại trừ (dấu phẩy):", ed_excl_kw)
        form.addRow("Giá tối đa (VND):", ed_max_price)
        form.addRow("Giảm tối thiểu (%):", ed_min_disc)
        form.addRow("Mức độ ưu tiên:", cb_prio)

        btn_save = QPushButton("Lưu nhóm")
        btn_save.setObjectName("PrimaryBtn")
        btn_save.clicked.connect(dlg.accept)
        form.addRow(btn_save)

        if dlg.exec() == QDialog.Accepted and ed_zalo.text().strip():
            item = ZaloGroup(
                id=group.id if group else f"grp-{uuid.uuid4().hex[:10]}",
                zalo_name=ed_zalo.text().strip(),
                display_name=ed_disp.text().strip() or ed_zalo.text().strip(),
                enabled=chk_en.isChecked(),
                use_global_preferences=chk_global.isChecked(),
                custom_needs=ed_needs.text().strip(),
                priority_keywords=[x.strip() for x in ed_prio_kw.text().split(",") if x.strip()],
                exclude_keywords=[x.strip() for x in ed_excl_kw.text().split(",") if x.strip()],
                max_price=int(ed_max_price.text()) if ed_max_price.text().strip().isdigit() else None,
                min_discount_percent=int(ed_min_disc.text()) if ed_min_disc.text().strip().isdigit() else None,
                priority_level=cb_prio.currentText(),
                created_at=group.created_at if group else "",
            )
            self.ctx.group_repo.upsert(item)
            self.refresh_all_views()

    def _get_selected_group(self) -> ZaloGroup | None:
        row = self.grp_table.currentRow()
        groups = getattr(self.grp_table, "_groups", [])
        return groups[row] if 0 <= row < len(groups) else None

    def _edit_selected_group(self) -> None:
        g = self._get_selected_group()
        if g:
            self._open_group_dialog(g)

    def _toggle_selected_group(self) -> None:
        g = self._get_selected_group()
        if g:
            self.ctx.group_repo.toggle_enabled(g.id)
            self.refresh_groups()

    def _delete_selected_group(self) -> None:
        g = self._get_selected_group()
        if g:
            self.ctx.delete_group_with_sync(g.id)
            self.refresh_groups()

    def _clone_selected_group(self) -> None:
        g = self._get_selected_group()
        if not g:
            return
        self.ctx.group_repo.clone_group(g.id, f"{g.zalo_name} (Bản sao)")
        self.refresh_groups()

    def _quick_add_discovered(self, item: QListWidgetItem) -> None:
        name = str(item.data(Qt.UserRole) or "").strip()
        if name:
            self._open_group_dialog(None, preset_name=name)

    def _import_groups(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Chọn tệp JSON danh sách nhóm", "", "JSON (*.json)")
        if p:
            count = self.ctx.group_repo.import_json(Path(p))
            QMessageBox.information(self, "Nhập nhóm", f"Đã nhập {count} nhóm Zalo.")
            self.refresh_groups()

    def _export_groups(self) -> None:
        p, _ = QFileDialog.getSaveFileName(self, "Xuất danh sách nhóm", "nhom_zalo.json", "JSON (*.json)")
        if p:
            self.ctx.group_repo.export_json(Path(p))
            QMessageBox.information(self, "Xuất nhóm", "Đã xuất danh sách nhóm thành công.")

    def _parse_and_add_preferences(self) -> None:
        text = self.nl_input.text().strip()
        if not text:
            return
        parsed = parse_natural_preference(text)
        for pref in parsed:
            self.ctx.pref_repo.upsert(pref)
        self.nl_input.clear()
        self.refresh_preferences()
        QMessageBox.information(self, "Nhu cầu mua sắm", f"Đã phân tích và thêm {len(parsed)} nhu cầu.")

    def _open_pref_dialog(self, pref: ShoppingPreference | None) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("Thêm / Sửa nhu cầu mua sắm")
        dlg.resize(460, 400)
        form = QFormLayout(dlg)
        ed_name = QLineEdit(pref.name if pref else "")
        cb_cat = QComboBox()
        cb_cat.addItems(DEFAULT_CATEGORIES)
        if pref and pref.category:
            cb_cat.setCurrentText(pref.category)
        ed_brand = QLineEdit(pref.brand if pref else "")
        ed_max = QLineEdit(str(pref.max_price) if (pref and pref.max_price) else "")
        ed_disc = QLineEdit(str(pref.min_discount_percent) if (pref and pref.min_discount_percent) else "")
        cb_plat = QComboBox()
        cb_plat.addItems(["", *DEFAULT_PLATFORMS])
        if pref and pref.platform:
            cb_plat.setCurrentText(pref.platform)
        ed_req = QLineEdit(", ".join(pref.required_keywords) if pref else "")
        ed_excl = QLineEdit(", ".join(pref.exclude_keywords) if pref else "")
        cb_prio = QComboBox()
        cb_prio.addItems(["HIGH", "MEDIUM", "LOW"])
        if pref:
            cb_prio.setCurrentText(pref.priority_level)

        form.addRow("Tên sản phẩm / Nhu cầu:", ed_name)
        form.addRow("Danh mục:", cb_cat)
        form.addRow("Thương hiệu:", ed_brand)
        form.addRow("Giá tối đa (VND):", ed_max)
        form.addRow("Giảm tối thiểu (%):", ed_disc)
        form.addRow("Sàn TMĐT:", cb_plat)
        form.addRow("Từ khóa bắt buộc:", ed_req)
        form.addRow("Từ khóa loại trừ:", ed_excl)
        form.addRow("Mức độ ưu tiên:", cb_prio)
        btn = QPushButton("Lưu nhu cầu")
        btn.setObjectName("PrimaryBtn")
        btn.clicked.connect(dlg.accept)
        form.addRow(btn)

        if dlg.exec() == QDialog.Accepted and ed_name.text().strip():
            item = ShoppingPreference(
                id=pref.id if pref else f"pref-{uuid.uuid4().hex[:10]}",
                name=ed_name.text().strip(),
                natural_text=pref.natural_text if pref else ed_name.text().strip(),
                product_name=ed_name.text().strip(),
                category=cb_cat.currentText(),
                brand=ed_brand.text().strip(),
                max_price=int(ed_max.text()) if ed_max.text().strip().isdigit() else None,
                min_discount_percent=int(ed_disc.text()) if ed_disc.text().strip().isdigit() else None,
                platform=cb_plat.currentText(),
                required_keywords=[x.strip() for x in ed_req.text().split(",") if x.strip()],
                exclude_keywords=[x.strip() for x in ed_excl.text().split(",") if x.strip()],
                priority_level=cb_prio.currentText(),
                created_at=pref.created_at if pref else "",
            )
            self.ctx.pref_repo.upsert(item)
            self.refresh_preferences()

    def _edit_selected_pref(self) -> None:
        row = self.pref_table.currentRow()
        prefs = getattr(self.pref_table, "_prefs", [])
        if 0 <= row < len(prefs):
            self._open_pref_dialog(prefs[row])

    def _delete_selected_pref(self) -> None:
        row = self.pref_table.currentRow()
        prefs = getattr(self.pref_table, "_prefs", [])
        if 0 <= row < len(prefs):
            self.ctx.delete_preference_with_sync(prefs[row].id)
            self.refresh_preferences()

    def _open_voucher_from_table(self, tbl: QTableWidget, row: int) -> None:
        vouchers = getattr(tbl, "_vouchers", [])
        if 0 <= row < len(vouchers):
            dlg = VoucherDetailDialog(self, vouchers[row], self.ctx, self.refresh_all_views)
            dlg.exec()

    def _import_vouchers(self, fmt: str) -> None:
        flt = "JSON (*.json)" if fmt == "json" else "CSV (*.csv)"
        p, _ = QFileDialog.getOpenFileName(self, f"Nhập danh sách voucher ({fmt.upper()})", "", flt)
        if not p:
            return
        try:
            cnt = self.ctx.voucher_repo.import_json(Path(p)) if fmt == "json" else self.ctx.voucher_repo.import_csv(Path(p))
            self.refresh_all_views()
            QMessageBox.information(self, "Nhập Voucher", f"Đã nhập {cnt} voucher (đã tự chống trùng lặp).")
        except Exception as exc:
            QMessageBox.warning(self, "Lỗi nhập dữ liệu", str(exc))

    def _export_vouchers(self, fmt: str) -> None:
        items = getattr(self.all_vouchers_table, "_vouchers", [])
        ext = "csv" if fmt == "csv" else "json"
        p, _ = QFileDialog.getSaveFileName(self, f"Xuất voucher {ext.upper()}", f"vouchers.{ext}", f"{ext.upper()} (*.{ext})")
        if not p:
            return
        if fmt == "csv":
            self.ctx.voucher_repo.export_csv(Path(p), items)
        else:
            self.ctx.voucher_repo.export_json(Path(p), items)
        QMessageBox.information(self, "Xuất dữ liệu", f"Đã xuất {len(items)} voucher ra {p}")

    # ---------------- OCR & KIỂM THỬ ----------------
    def _pick_ocr_file(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Chọn ảnh voucher", "", "Ảnh (*.png *.jpg *.jpeg *.webp *.bmp)")
        if p:
            self._run_ocr_on_file(p)

    def _run_ocr_on_file(self, path_str: str) -> None:
        custom_path = str(self.ctx.settings_repo.get("tesseract_path") or "")
        self._run_bg(
            lambda: OcrService.extract_from_file(Path(path_str), custom_path=custom_path),
            lambda txt: self.ocr_text_edit.setPlainText(txt or "(Không trích xuất được chữ từ ảnh)"),
        )

    def _paste_ocr_clipboard(self) -> None:
        custom_path = str(self.ctx.settings_repo.get("tesseract_path") or "")
        self._run_bg(
            lambda: OcrService.extract_from_clipboard(custom_path=custom_path),
            lambda txt: self.ocr_text_edit.setPlainText(txt or "(Clipboard không chứa ảnh)"),
        )

    def _analyze_ocr_text(self) -> None:
        txt = self.ocr_text_edit.toPlainText().strip()
        if not txt:
            return
        self._run_bg(
            lambda: self.ctx.pipeline.process_incoming_notification(
                source_app="OCR-Manual",
                title="Ảnh OCR thủ công",
                content=txt,
                bypass_group_check=True,
            ),
            lambda res: self._show_ocr_analysis(res),
        )

    def _show_ocr_analysis(self, res: tuple[str, VoucherItem | None, Any]) -> None:
        status, voucher, analysis = res
        import json
        if analysis:
            self.ocr_result_edit.setPlainText(json.dumps(analysis.to_schema_dict(), ensure_ascii=False, indent=2))
        if voucher:
            QMessageBox.information(self, "OCR thành công", f"Đã lưu voucher: {voucher.product_name}")
        self.refresh_all_views()

    def _run_sample_notification(self) -> None:
        grp = self.sim_group.text().strip()
        msg = self.sim_msg.text().strip()
        if not grp or not msg:
            QMessageBox.warning(self, "Thiếu thông tin", "Vui lòng nhập tên nhóm và nội dung mẫu.")
            return
        self._run_bg(
            lambda: self.ctx.listener.inject_test_notification(grp, msg),
            lambda res: (
                QMessageBox.information(self, "Kết quả kiểm thử mẫu", f"Trạng thái: {res[0]}"),
                self.refresh_all_views(),
            ),
        )

    # ---------------- GEMINI & FIREBASE & TÀI KHOẢN & CÀI ĐẶT & HỆ THỐNG ----------------
    def _check_gemini_network(self) -> None:
        self.gem_net_status_lbl.setText("Đang kiểm tra kết nối tới generativelanguage.googleapis.com:443...")
        self._run_bg(
            self.ctx.env.check_internet,
            self._on_gemini_network_checked,
        )

    def _on_gemini_network_checked(self, res: tuple[bool, str]) -> None:
        ok, msg = res
        self.gem_net_status_lbl.setText(f"{'Sẵn sàng' if ok else 'Mất kết nối'} • {msg}")
        self.gem_test_output.setPlainText(
            f"Kiểm tra mạng Google Gemini API: {'THÀNH CÔNG' if ok else 'THẤT BẠI'}\nChi tiết: {msg}"
        )

    def _verify_gemini_key(self) -> None:
        key = self.gem_key.text().strip()
        self.gem_test_output.setPlainText(
            "Đang kiểm tra mạng và xác thực API Key trực tiếp với Gemini (không tiêu tốn lượt gọi ngày)..."
        )
        self._run_bg(
            lambda: self._run_network_and_key_verify(key),
            self._on_gemini_key_verified,
        )

    def _run_network_and_key_verify(self, key: str) -> dict[str, Any]:
        net_ok, net_msg = self.ctx.env.check_internet()
        if not net_ok:
            return {
                "ok": False,
                "code": "NETWORK_ERROR",
                "message": net_msg,
                "models": [],
                "latency_ms": 0,
                "net_ok": False,
                "net_msg": net_msg,
            }
        res = self.ctx.gemini.verify_api_key(key)
        res["net_ok"] = True
        res["net_msg"] = net_msg
        return res

    def _on_gemini_key_verified(self, res: dict[str, Any]) -> None:
        net_ok = bool(res.get("net_ok", res.get("ok")))
        net_msg = str(res.get("net_msg") or "")
        self.gem_net_status_lbl.setText(f"{'Sẵn sàng' if net_ok else 'Mất kết nối'} • {net_msg}")

        models = res.get("models") or []
        if models:
            cur = self.gem_model.currentText()
            self.gem_model.clear()
            self.gem_model.addItems(models)
            if cur in models:
                self.gem_model.setCurrentText(cur)

        self.gem_test_output.setPlainText(
            f"Mạng         : {'ĐẠT' if net_ok else 'THẤT BẠI'} ({net_msg})\n"
            f"Xác thực Key : {'HỢP LỆ' if res.get('ok') else 'CHƯA HỢP LỆ'} ({res.get('code')})\n"
            f"Thông báo    : {res.get('message')}\n"
            f"Độ trễ       : {res.get('latency_ms')} ms"
        )
        self.ctx.sync_config_file()
        self.refresh_all_views()
        QMessageBox.information(
            self,
            "Xác thực Gemini API Key" if res.get("ok") else "API Key / Mạng chưa đạt",
            str(res.get("message")),
        )

    def _load_gemini_models(self) -> None:
        key = self.gem_key.text().strip()
        self._run_bg(
            lambda: self.ctx.gemini.list_available_models(key),
            lambda models: self._on_models_loaded(models),
        )

    def _on_models_loaded(self, models: list[str]) -> None:
        if models:
            cur = self.gem_model.currentText()
            self.gem_model.clear()
            self.gem_model.addItems(models)
            if cur in models:
                self.gem_model.setCurrentText(cur)
        QMessageBox.information(self, "Danh sách mô hình Gemini", f"Đã tải {len(models)} mô hình khả dụng (ưu tiên Flash-Lite).")

    def _test_gemini(self) -> None:
        key = self.gem_key.text().strip()
        model = self.gem_model.currentText().strip()
        self.gem_test_output.setPlainText("Đang kiểm tra kết nối Gemini và phân tích câu mẫu...")
        self._run_bg(
            lambda: self.ctx.gemini.test_connection_detailed(key, model_override=model),
            self._on_gemini_tested_detailed,
        )

    def _on_gemini_tested_detailed(self, res: dict[str, Any]) -> None:
        models = res.get("models") or []
        if models:
            cur = self.gem_model.currentText()
            self.gem_model.clear()
            self.gem_model.addItems(models)
            chosen = res.get("model") or cur
            if chosen in models:
                self.gem_model.setCurrentText(chosen)
        lines = [
            f"Kết quả: {'THÀNH CÔNG' if res.get('ok') else 'THẤT BẠI'} ({res.get('code')})",
            f"Thông báo: {res.get('message')}",
            f"Độ trễ: {res.get('latency_ms')} ms",
        ]
        if res.get("parsed_json"):
            lines.append("JSON trả về từ mẫu thử:\n" + json.dumps(res["parsed_json"], ensure_ascii=False, indent=2))
        self.gem_test_output.setPlainText("\n".join(lines))
        self.ctx.sync_config_file()
        self.refresh_all_views()
        QMessageBox.information(self, "Kiểm tra Gemini" if res.get("ok") else "Lỗi Gemini", str(res.get("message")))

    def _save_gemini(self) -> None:
        try:
            self.ctx.security.set_secret("gemini_api_key", self.gem_key.text().strip())
        except SecurityStorageError as exc:
            QMessageBox.warning(self, "Không thể lưu API Key bảo mật", str(exc))
            return
        self.ctx.settings_repo.set_many(
            {
                "ai_enabled": self.gem_enabled.isChecked(),
                "gemini_model": self.gem_model.currentText().strip() or DEFAULT_GEMINI_MODEL,
                "daily_ai_limit": int(self.gem_limit.value()),
            }
        )
        self.ctx.sync_config_file()
        self.refresh_all_views()
        QMessageBox.information(self, "Đã lưu", "Đã lưu cấu hình Gemini an toàn.")

    def _delete_gemini_key(self) -> None:
        if QMessageBox.question(self, "Xác nhận xóa Key", "Bạn có chắc chắn muốn xóa Gemini API Key khỏi thiết bị này?") == QMessageBox.Yes:
            try:
                self.ctx.security.delete_secret("gemini_api_key")
            except SecurityStorageError as exc:
                QMessageBox.warning(self, "Không thể xóa API Key", str(exc))
                return
            self.gem_key.clear()
            self.ctx.settings_repo.set_many({"gemini_last_status": "no_key", "gemini_last_error": ""})
            self.ctx.sync_config_file()
            self.refresh_all_views()
            QMessageBox.information(self, "Đã xóa", "Đã xóa Gemini API Key khỏi Vault bảo mật.")

    def _import_firebase_json(self) -> None:
        dlg = FirebaseConfigImportDialog(self)
        if dlg.exec() == QDialog.Accepted and dlg.parsed_config:
            cfg = dlg.parsed_config
            self.fb_project.setText(cfg.get("firebase_project_id", ""))
            self.fb_web_key.setText(cfg.get("firebase_web_api_key", ""))
            self.fb_app_id.setText(cfg.get("firebase_app_id", ""))
            self.fb_auth_domain.setText(cfg.get("firebase_auth_domain", ""))
            self._save_firebase_cfg()

    def _validate_firebase_cfg(self) -> None:
        ok, msg = self.ctx.firebase.validate_config(
            project_id=self.fb_project.text().strip(),
            web_api_key=self.fb_web_key.text().strip(),
            app_id=self.fb_app_id.text().strip(),
            auth_domain=self.fb_auth_domain.text().strip(),
        )
        QMessageBox.information(self, "Kiểm tra cấu hình Firebase" if ok else "Cấu hình chưa hợp lệ", msg)

    def _save_firebase_cfg(self) -> None:
        self.ctx.settings_repo.set_many(
            {
                "firebase_enabled": self.fb_enabled.isChecked(),
                "firebase_auto_sync": self.fb_auto.isChecked(),
                "firebase_project_id": self.fb_project.text().strip(),
                "firebase_web_api_key": self.fb_web_key.text().strip(),
                "firebase_app_id": self.fb_app_id.text().strip(),
                "firebase_auth_domain": self.fb_auth_domain.text().strip(),
                "device_name": self.fb_device_name.text().strip() or "Windows-PC",
            }
        )
        self.ctx.sync_config_file()
        self.refresh_all_views()
        QMessageBox.information(self, "Đã lưu", "Đã lưu cấu hình Firebase.")

    def _test_firestore(self) -> None:
        self.ctx.settings_repo.set_many({
            "firebase_project_id": self.fb_project.text().strip(),
            "firebase_web_api_key": self.fb_web_key.text().strip(),
            "firebase_app_id": self.fb_app_id.text().strip(),
            "firebase_auth_domain": self.fb_auth_domain.text().strip(),
        })
        self._run_bg(
            self.ctx.firebase.test_firestore_connection,
            lambda res: (
                self.ctx.sync_config_file(),
                self.refresh_all_views(),
                QMessageBox.information(
                    self,
                    "Kiểm tra Firestore" if res.get("ok") else f"Lỗi Firestore ({res.get('category')})",
                    str(res.get("message")),
                ),
            ),
        )

    def _clear_firebase_local(self) -> None:
        if QMessageBox.question(self, "Xóa cấu hình Firebase", "Xóa cấu hình Firebase và đăng xuất khỏi thiết bị này? (Dữ liệu voucher cục bộ vẫn được giữ nguyên)") == QMessageBox.Yes:
            self.ctx.firebase.clear_local_config()
            self.acc_pass.clear()
            self.ctx.sync_config_file()
            self.refresh_all_views()
            QMessageBox.information(self, "Hoàn tất", "Đã xóa cấu hình Firebase cục bộ.")

    def _sync_now(self) -> None:
        self._save_firebase_cfg()
        self._run_bg(
            self.ctx.firebase.sync_all,
            lambda res: (
                self.ctx.sync_config_file(),
                self.refresh_all_views(),
                QMessageBox.information(self, "Đồng bộ thành công", f"Đã đồng bộ xong lúc {res['last_sync_at']}"),
            ),
        )

    def _acc_login(self) -> None:
        email = self.acc_email.text().strip()
        pw = self.acc_pass.text()
        self._run_bg(
            lambda: self.ctx.firebase.sign_in(email, pw),
            lambda _: (
                self.acc_pass.clear(),
                self.ctx.sync_config_file(),
                self.refresh_all_views(),
                QMessageBox.information(self, "Thành công", "Đã đăng nhập Firebase (mật khẩu không được lưu lại)."),
            ),
        )

    def _acc_signup(self) -> None:
        email = self.acc_email.text().strip()
        pw = self.acc_pass.text()
        self._run_bg(
            lambda: self.ctx.firebase.sign_up(email, pw),
            lambda _: (
                self.acc_pass.clear(),
                self.ctx.sync_config_file(),
                self.refresh_all_views(),
                QMessageBox.information(self, "Thành công", "Đã tạo tài khoản Firebase."),
            ),
        )

    def _acc_reset(self) -> None:
        email = self.acc_email.text().strip()
        self._run_bg(
            lambda: self.ctx.firebase.send_password_reset(email),
            lambda _: QMessageBox.information(self, "Đã gửi", "Đã gửi email đặt lại mật khẩu."),
        )

    def _acc_logout(self) -> None:
        self.ctx.firebase.sign_out()
        self.acc_pass.clear()
        self.ctx.sync_config_file()
        self.refresh_all_views()

    def _load_devices(self) -> None:
        self._run_bg(
            self.ctx.firebase.list_devices,
            lambda devs: (
                self.devices_list.clear(),
                [self.devices_list.addItem(f"{d.get('deviceName')} ({d.get('platform')}) • {d.get('lastSeenAt')}") for d in devs],
            ),
        )

    def _browse_tesseract_exe(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Chọn tesseract.exe", r"C:\Program Files\Tesseract-OCR", "Executable (tesseract.exe);;All (*.*)")
        if p:
            self.set_tess_path.setText(p)

    def _check_tesseract_btn(self) -> None:
        info = OcrService.get_detailed_status(custom_path=self.set_tess_path.text().strip())
        QMessageBox.information(self, "Kiểm tra Tesseract OCR", str(info["summary"]))

    def _save_general_settings(self) -> None:
        from app.services.autostart import set_enabled
        try:
            set_enabled(self.set_windows_start.isChecked())
        except OSError as exc:
            QMessageBox.warning(self, "Khởi động Windows", str(exc))
            return
        self.ctx.settings_repo.set_many(
            {
                "theme_mode": self.set_theme.currentText(),
                "ai_enrich_matches": self.set_ai_enrich.isChecked(),
                "auto_listener": self.set_auto_listener.isChecked(),
                "close_to_tray": self.set_tray.isChecked(),
                "notify_sound": self.set_sound.isChecked(),
                "suppress_native_zalo_toast": self.set_suppress_zalo.isChecked(),
                "notify_dnd_enabled": self.set_dnd.isChecked(),
                "notify_dnd_start": self.set_dnd_start.text().strip(),
                "notify_dnd_end": self.set_dnd_end.text().strip(),
                "dedup_window_seconds": int(self.set_dedup.value()),
                "retention_days": int(self.set_retention.value()),
                "tesseract_path": self.set_tess_path.text().strip(),
            }
        )
        self.ctx.sync_config_file()
        self.apply_theme()
        self.refresh_all_views()
        QMessageBox.information(self, "Đã lưu", "Đã cập nhật cài đặt chung.")

    def refresh_system_status_panel(self, check_network: bool = False) -> None:
        snap = self.ctx.env.collect_status_snapshot(check_network=check_network)
        self.sys_status_mode_lbl.setText(f"Chế độ đang hoạt động: {snap['app']['operating_mode_label']}")
        rt = snap["runtime"]
        deps = snap["dependencies"]
        ocr = snap["ocr"]
        gem = snap["gemini"]
        fb = snap["firebase"]
        lines = [
            f"Phiên bản app      : {snap['app']['name']} {snap['app']['version']} ({snap['app']['edition']})",
            f"Python đang dùng   : {rt['python_version']} ({rt['arch_bits']}-bit) | .venv: {'Có' if rt['in_venv'] else 'Không'} | Đạt 3.12: {'Có' if rt['is_python_312'] else 'Không'}",
            f"Dependencies lõi   : {'Đầy đủ' if deps['core_ok'] else 'Thiếu: ' + ', '.join(deps['missing_core'])}",
            f"WinRT Packages     : {'Đầy đủ' if deps['winrt_ok'] else 'Thiếu: ' + ', '.join(deps['missing_winrt'])}",
            f"Tesseract OCR      : {ocr['summary']}",
            f"SQLite Database    : {snap['sqlite']['message']} ({snap['sqlite']['path']})",
            f"Notification Listen: {'Đang chạy' if snap['listener']['running'] else 'Đang dừng'} ({snap['listener']['access_status']})",
            f"Zalo Desktop       : {snap['listener']['zalo_message']}",
            f"Gemini AI          : {'Bật' if gem['enabled'] else 'Tắt'} | Key: {gem['key_masked']} | Model: {gem['model']} | Đã dùng: {gem['used_today']}/{gem['daily_limit']} (Còn {gem['remaining_today']}) | Độ trễ gần nhất: {gem['last_latency_ms']} ms",
            f"Firebase Spark     : {'Đã đăng nhập' if fb['signed_in'] else 'Chưa đăng nhập'} | Project: {fb['project_id'] or '(chưa cấu hình)'} | Lần đồng bộ cuối: {fb['last_sync_at'] or 'Chưa'} | Chờ: {fb['pending_queue']}",
            f"Internet           : {snap['network']['message']}",
            f"Log & Bộ nhớ       : {snap['logs']['recent_error_warning_count']} cảnh báo/lỗi gần đây | Trống {snap['storage']['free_mb']} MB tại {snap['storage']['data_dir']}",
        ]
        self.sys_status_box.setPlainText("\n".join(lines))

    def _refresh_system_status_live(self) -> None:
        self.sys_status_box.setPlainText("Đang kiểm tra toàn bộ hệ thống và kết nối Internet...")
        self._run_bg(
            lambda: self.ctx.env.collect_status_snapshot(check_network=True),
            lambda _: self.refresh_system_status_panel(check_network=True),
        )

    def _launch_repair_deps(self) -> None:
        bat = self.ctx.base_dir / "repair_dependencies.bat"
        if os.name == "nt" and bat.exists():
            subprocess.Popen(["cmd", "/c", "start", str(bat)], creationflags=0x00000010)
        else:
            QMessageBox.information(self, "Sửa dependencies", f"Hãy chạy tệp:\n{bat}")

    def _open_logs_folder(self) -> None:
        logs_dir = self.ctx.dirs["logs"]
        if os.name == "nt":
            os.startfile(str(logs_dir))  # type: ignore[attr-defined]
        else:
            QMessageBox.information(self, "Thư mục Log", str(logs_dir))

    def _export_diagnostic_report(self) -> None:
        p, _ = QFileDialog.getSaveFileName(self, "Xuất báo cáo chẩn đoán (đã che bí mật)", "smart_voucher_diagnostic.json", "JSON (*.json)")
        if p:
            report = self.ctx.env.build_diagnostic_report()
            Path(p).write_text(report, encoding="utf-8")
            QMessageBox.information(self, "Hoàn tất", f"Đã xuất báo cáo chẩn đoán an toàn (đã tự động ẩn API Key/Token) tới:\n{p}")

    def _reset_config_defaults(self) -> None:
        if QMessageBox.question(self, "Khôi phục cấu hình mặc định", "Khôi phục cấu hình Gemini/Firebase/Cài đặt về mặc định? (Nhóm Zalo & Voucher đã lưu vẫn được giữ lại)") == QMessageBox.Yes:
            self.ctx.reset_configuration_defaults()
            self.gem_key.clear()
            self.acc_pass.clear()
            self.refresh_all_views()
            QMessageBox.information(self, "Hoàn tất", "Đã khôi phục cấu hình mặc định (Offline Mode).")

    def _check_win_perm(self) -> None:
        self._run_bg(
            self.ctx.listener.check_permission_sync,
            lambda res: QMessageBox.information(self, "Quyền Notification Listener", res[1]),
        )

    def _backup_db(self) -> None:
        p, _ = QFileDialog.getSaveFileName(self, "Sao lưu dữ liệu", "smart_voucher_backup.json", "JSON (*.json)")
        if p:
            self.ctx.db.export_backup_json(Path(p))
            QMessageBox.information(self, "Sao lưu", "Đã sao lưu dữ liệu thành công (không chứa API Key hay mật khẩu).")

    def _restore_db(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Chọn tệp sao lưu", "", "JSON (*.json)")
        if p:
            cnt = self.ctx.db.import_backup_json(Path(p))
            self.refresh_all_views()
            QMessageBox.information(self, "Khôi phục", f"Đã khôi phục {cnt} bản ghi.")

    def _wipe_data(self) -> None:
        reply = QMessageBox.question(
            self,
            "Xác nhận xóa dữ liệu",
            "Bạn có chắc chắn muốn xóa toàn bộ nhóm, nhu cầu, voucher, API Key và thông tin đăng nhập trên máy này?",
        )
        if reply == QMessageBox.Yes:
            self.ctx.wipe_all_personal_data()
            self.gem_key.clear()
            self.acc_pass.clear()
            self.refresh_all_views()
            QMessageBox.information(self, "Hoàn tất", "Đã xóa sạch dữ liệu cá nhân.")

    def closeEvent(self, event: Any) -> None:
        if not self._quitting and self.tray.isVisible() and self.ctx.settings_repo.get("close_to_tray", True):
            self.hide()
            event.ignore()
            return
        self.tray.hide()
        self.ctx.close()
        super().closeEvent(event)
