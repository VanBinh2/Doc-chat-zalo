"""Các trang giao diện PySide6 cho bộ tính năng Smart Voucher AI V7.0 Full Edition."""

from __future__ import annotations

import os
import webbrowser
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPalette
from PySide6.QtWidgets import (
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
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.config.settings import APP_VERSION, DEFAULT_CATEGORIES, GITHUB_REPO_SLUG
from app.models.entities import (
    BudgetEntry,
    ReminderItem,
    UpdateReleaseInfo,
    VoucherItem,
    WishlistItem,
)
from app.services.app_context import AppContext
from app.services.reminder_service import LEAD_MINUTE_PRESETS


def _v7_card() -> QFrame:
    f = QFrame()
    f.setObjectName("Card")
    return f


def _fmt_vnd(val: int | None) -> str:
    return f"{val:,} đ".replace(",", ".") if val is not None else "—"


def _wrap_scroll(w: QWidget) -> QScrollArea:
    sc = QScrollArea()
    sc.setWidgetResizable(True)
    sc.setFrameShape(QFrame.NoFrame)
    sc.setWidget(w)
    return sc


class PriceChartWidget(QWidget):
    """Biểu đồ đường lịch sử giá thực tế (QPainter, nhẹ, không cần matplotlib)."""

    def __init__(self) -> None:
        super().__init__()
        self.points: list[tuple[str, int]] = []
        self.setMinimumHeight(210)

    def set_points(self, points: list[tuple[str, int]]) -> None:
        self.points = points[-30:]
        self.update()

    def paintEvent(self, event: Any) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        painter.setPen(self.palette().color(QPalette.ColorRole.PlaceholderText))
        painter.drawText(12, 20, "Biểu đồ biến động giá theo thời gian")

        if not self.points:
            painter.drawText(12, h // 2, "Chọn sản phẩm có dữ liệu giá để xem biểu đồ lịch sử giá")
            return

        vals = [p[1] for p in self.points]
        vmin, vmax = min(vals), max(vals)
        span = max(1, vmax - vmin)
        left, right, top, bottom = 78, w - 24, 34, h - 30
        usable_w = max(40, right - left)
        usable_h = max(30, bottom - top)

        painter.setPen(self.palette().color(QPalette.ColorRole.Mid))
        painter.drawText(8, top + 6, _fmt_vnd(vmax))
        painter.drawText(8, bottom, _fmt_vnd(vmin))

        coords: list[tuple[int, int, str, int]] = []
        n = len(self.points)
        for i, (dt_label, price) in enumerate(self.points):
            x = left if n == 1 else int(left + (i / (n - 1)) * usable_w)
            norm = 0.5 if vmax == vmin else (price - vmin) / span
            y = int(bottom - norm * usable_h)
            coords.append((x, y, dt_label, price))

        pen = QPen(self.palette().color(QPalette.ColorRole.Highlight), 2)
        painter.setPen(pen)
        for i in range(len(coords) - 1):
            painter.drawLine(coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1])

        painter.setBrush(self.palette().color(QPalette.ColorRole.Highlight))
        for idx, (x, y, dt_label, price) in enumerate(coords):
            painter.drawEllipse(x - 4, y - 4, 8, 8)
            if idx == 0 or idx == len(coords) - 1 or len(coords) <= 6:
                painter.setPen(self.palette().color(QPalette.ColorRole.Text))
                painter.drawText(max(4, x - 24), h - 8, dt_label[:10])
                painter.setPen(pen)


class PriceTrackerPage(QWidget):
    """Màn hình Price Tracker: theo dõi lịch sử giá thực tế & so sánh giá giữa các sàn."""

    def __init__(self, ctx: AppContext, on_global_refresh: Callable[[], None]) -> None:
        super().__init__()
        self.ctx = ctx
        self.on_global_refresh = on_global_refresh
        self._selected_key = ""

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        hdr = QHBoxLayout()
        t = QLabel("Price Tracker – Lịch sử giá & So sánh sàn")
        t.setObjectName("PageTitle")
        hdr.addWidget(t)
        hdr.addStretch(1)
        b_sync_existing = QPushButton("Tổng hợp giá từ voucher hiện có")
        b_sync_existing.setObjectName("SecondaryBtn")
        b_sync_existing.clicked.connect(self._backfill_from_vouchers)
        hdr.addWidget(b_sync_existing)
        lay.addLayout(hdr)

        bar = QHBoxLayout()
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("Tìm tên sản phẩm, thương hiệu, dung tích/size...")
        self.search_box.textChanged.connect(self.refresh)
        b_ref = QPushButton("Làm mới")
        b_ref.setObjectName("SecondaryBtn")
        b_ref.clicked.connect(self.refresh)
        bar.addWidget(self.search_box, 1)
        bar.addWidget(b_ref)
        lay.addLayout(bar)

        self.prod_table = QTableWidget(0, 8)
        self.prod_table.setHorizontalHeaderLabels([
            "Sản phẩm", "Thương hiệu", "Biến thể", "Số lần", "Thấp nhất", "Trung bình", "Cao nhất", "Ghi nhận cuối"
        ])
        self.prod_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.prod_table.cellClicked.connect(self._on_select_product)
        lay.addWidget(self.prod_table, 1)

        detail_row = QHBoxLayout()
        chart_card = _v7_card()
        cl = QVBoxLayout(chart_card)
        self.lbl_detail_summary = QLabel("Chọn một sản phẩm ở bảng trên để xem phân tích chi tiết.")
        self.lbl_detail_summary.setWordWrap(True)
        self.chart = PriceChartWidget()
        cl.addWidget(self.lbl_detail_summary)
        cl.addWidget(self.chart)

        plat_card = _v7_card()
        pl = QVBoxLayout(plat_card)
        pl.addWidget(QLabel("So sánh ưu đãi theo sàn TMĐT:"))
        self.plat_table = QTableWidget(0, 4)
        self.plat_table.setHorizontalHeaderLabels(["Sàn", "Giá thấp nhất", "Giá TB", "Số mẫu"])
        self.plat_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        pl.addWidget(self.plat_table)

        detail_row.addWidget(chart_card, 3)
        detail_row.addWidget(plat_card, 2)
        lay.addLayout(detail_row, 1)

    def _backfill_from_vouchers(self) -> None:
        vouchers = self.ctx.voucher_repo.query(limit=500)
        existing_vids = {e.voucher_id for e in self.ctx.price_repo.list_all(limit=1000) if e.voucher_id}
        added = 0
        for v in vouchers:
            if v.id not in existing_vids and v.sale_price and v.sale_price > 0:
                res = self.ctx.price_tracker.record_from_voucher(v)
                if res.get("entry"):
                    added += 1
        self.refresh()
        QMessageBox.information(self, "Price Tracker", f"Đã bổ sung {added} bản ghi giá thực tế từ kho voucher.")

    def _on_select_product(self, row: int, _col: int) -> None:
        rows = getattr(self.prod_table, "_summary_rows", [])
        if 0 <= row < len(rows):
            self._selected_key = rows[row]["canonical_key"]
            self._load_detail(self._selected_key)

    def _load_detail(self, canonical_key: str) -> None:
        info = self.ctx.price_tracker.analyze_product(canonical_key)
        if not info.get("samples"):
            self.lbl_detail_summary.setText("Chưa có mẫu giá hợp lệ.")
            self.chart.set_points([])
            self.plat_table.setRowCount(0)
            return
        self.lbl_detail_summary.setText(
            f"{info['product_name']}  •  Thấp nhất: {_fmt_vnd(info['min_price'])}  |  "
            f"Trung bình: {_fmt_vnd(info['avg_price'])}  |  Cao nhất: {_fmt_vnd(info['max_price'])}  "
            f"({info['samples']} lần ghi nhận)"
        )
        entries = info["entries"]
        pts = [(e.recorded_at[:10], int(e.sale_price)) for e in entries if e.sale_price and e.sale_price > 0]
        self.chart.set_points(pts)

        comp = info["platform_comparison"]
        self.plat_table.setRowCount(len(comp))
        for r, c in enumerate(comp):
            self.plat_table.setItem(r, 0, QTableWidgetItem(str(c["platform"])))
            self.plat_table.setItem(r, 1, QTableWidgetItem(_fmt_vnd(c["min_price"])))
            self.plat_table.setItem(r, 2, QTableWidgetItem(_fmt_vnd(c["avg_price"])))
            self.plat_table.setItem(r, 3, QTableWidgetItem(str(c["samples"])))

    def refresh(self) -> None:
        rows = self.ctx.price_repo.list_products_summary(self.search_box.text())
        self.prod_table.setRowCount(len(rows))
        self.prod_table._summary_rows = rows  # type: ignore[attr-defined]
        for r, it in enumerate(rows):
            self.prod_table.setItem(r, 0, QTableWidgetItem(str(it["product_name"])))
            self.prod_table.setItem(r, 1, QTableWidgetItem(str(it["brand"] or "—")))
            self.prod_table.setItem(r, 2, QTableWidgetItem(str(it["variant_size"] or "—")))
            self.prod_table.setItem(r, 3, QTableWidgetItem(str(it["samples"])))
            self.prod_table.setItem(r, 4, QTableWidgetItem(_fmt_vnd(it["min_price"])))
            self.prod_table.setItem(r, 5, QTableWidgetItem(_fmt_vnd(it["avg_price"])))
            self.prod_table.setItem(r, 6, QTableWidgetItem(_fmt_vnd(it["max_price"])))
            self.prod_table.setItem(r, 7, QTableWidgetItem(str(it["last_recorded_at"])[:19]))
        if rows and (not self._selected_key or all(x["canonical_key"] != self._selected_key for x in rows)):
            self._selected_key = rows[0]["canonical_key"]
        if self._selected_key:
            self._load_detail(self._selected_key)


class WishlistAndBudgetPage(QWidget):
    """Màn hình Wishlist & Ngân sách mua sắm tháng."""

    def __init__(self, ctx: AppContext, on_global_refresh: Callable[[], None]) -> None:
        super().__init__()
        self.ctx = ctx
        self.on_global_refresh = on_global_refresh

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        t = QLabel("Wishlist Sản phẩm & Quản lý Ngân sách")
        t.setObjectName("PageTitle")
        lay.addWidget(t)

        tabs = QTabWidget()
        tabs.addTab(self._build_wishlist_tab(), "Danh sách Wishlist")
        tabs.addTab(self._build_budget_tab(), "Ngân sách mua sắm tháng")
        lay.addWidget(tabs, 1)

    def _build_wishlist_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        bar = QHBoxLayout()
        self.wish_search = QLineEdit()
        self.wish_search.setPlaceholderText("Tìm sản phẩm Wishlist...")
        self.wish_search.textChanged.connect(self.refresh)
        b_add = QPushButton("Thêm vào Wishlist")
        b_add.setObjectName("PrimaryBtn")
        b_add.clicked.connect(lambda: self._open_wish_dialog(None))
        b_scan = QPushButton("Kiểm tra deal khớp Wishlist")
        b_scan.setObjectName("SecondaryBtn")
        b_scan.clicked.connect(self._scan_wishlist_matches)
        bar.addWidget(self.wish_search, 1)
        bar.addWidget(b_add)
        bar.addWidget(b_scan)
        lay.addLayout(bar)

        self.wish_table = QTableWidget(0, 7)
        self.wish_table.setHorizontalHeaderLabels([
            "Trạng thái", "Tên sản phẩm", "Thương hiệu", "Danh mục", "Giá mục tiêu", "Ngân sách tối đa", "Ưu tiên"
        ])
        self.wish_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.wish_table.cellDoubleClicked.connect(self._edit_wish)
        lay.addWidget(self.wish_table, 1)

        act = QHBoxLayout()
        for lbl, fn in [
            ("Sửa", self._edit_wish),
            ("Bật / Tắt", self._toggle_wish),
            ("Xóa", self._delete_wish),
        ]:
            b = QPushButton(lbl)
            b.setObjectName("DangerBtn" if lbl == "Xóa" else "SecondaryBtn")
            b.clicked.connect(fn)
            act.addWidget(b)
        act.addStretch(1)
        lay.addLayout(act)
        return w

    def _build_budget_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        bar = QHBoxLayout()
        self.lbl_period = QLabel(f"Kỳ ngân sách: {self.ctx.budget_repo.current_period()}")
        b_add = QPushButton("Đặt hạn mức danh mục")
        b_add.setObjectName("PrimaryBtn")
        b_add.clicked.connect(self._add_or_update_budget)
        b_del = QPushButton("Xóa hạn mức chọn")
        b_del.setObjectName("DangerBtn")
        b_del.clicked.connect(self._delete_budget)
        bar.addWidget(self.lbl_period)
        bar.addStretch(1)
        bar.addWidget(b_add)
        bar.addWidget(b_del)
        lay.addLayout(bar)

        self.budget_table = QTableWidget(0, 5)
        self.budget_table.setHorizontalHeaderLabels(["Danh mục", "Hạn mức tháng", "Đã chi (từ Đã mua)", "Tỷ lệ sử dụng", "Cảnh báo"])
        self.budget_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        lay.addWidget(self.budget_table, 1)
        return w

    def _open_wish_dialog(self, item: WishlistItem | None) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("Thêm / Sửa Wishlist")
        dlg.resize(440, 380)
        form = QFormLayout(dlg)
        ed_name = QLineEdit(item.name if item else "")
        ed_brand = QLineEdit(item.brand if item else "")
        cb_cat = QComboBox()
        cb_cat.addItems(DEFAULT_CATEGORIES)
        if item and item.category:
            cb_cat.setCurrentText(item.category)
        ed_kw = QLineEdit(", ".join(item.keywords) if item else "")
        ed_target = QLineEdit(str(item.target_price) if (item and item.target_price) else "")
        ed_budget = QLineEdit(str(item.max_budget) if (item and item.max_budget) else "")
        cb_prio = QComboBox()
        cb_prio.addItems(["HIGH", "MEDIUM", "LOW"])
        if item:
            cb_prio.setCurrentText(item.priority_level)
        chk_en = QCheckBox("Đang theo dõi")
        chk_en.setChecked(item.enabled if item else True)

        form.addRow("Tên sản phẩm mong muốn:", ed_name)
        form.addRow("Thương hiệu:", ed_brand)
        form.addRow("Danh mục:", cb_cat)
        form.addRow("Từ khóa (dấu phẩy):", ed_kw)
        form.addRow("Giá mục tiêu (VND):", ed_target)
        form.addRow("Ngân sách tối đa (VND):", ed_budget)
        form.addRow("Ưu tiên:", cb_prio)
        form.addRow(chk_en)

        btn = QPushButton("Lưu Wishlist")
        btn.setObjectName("PrimaryBtn")
        btn.clicked.connect(dlg.accept)
        form.addRow(btn)

        if dlg.exec() == QDialog.Accepted and ed_name.text().strip():
            w = WishlistItem(
                id=item.id if item else "",
                name=ed_name.text().strip(),
                brand=ed_brand.text().strip(),
                category=cb_cat.currentText(),
                keywords=[x.strip() for x in ed_kw.text().split(",") if x.strip()],
                target_price=int(ed_target.text()) if ed_target.text().strip().isdigit() else None,
                max_budget=int(ed_budget.text()) if ed_budget.text().strip().isdigit() else None,
                priority_level=cb_prio.currentText(),
                enabled=chk_en.isChecked(),
                created_at=item.created_at if item else "",
            )
            self.ctx.wishlist_repo.upsert(w)
            self.refresh()
            self.on_global_refresh()

    def _selected_wish(self) -> WishlistItem | None:
        r = self.wish_table.currentRow()
        items = getattr(self.wish_table, "_items", [])
        return items[r] if 0 <= r < len(items) else None

    def _edit_wish(self) -> None:
        w = self._selected_wish()
        if w:
            self._open_wish_dialog(w)

    def _toggle_wish(self) -> None:
        w = self._selected_wish()
        if w:
            w.enabled = not w.enabled
            self.ctx.wishlist_repo.upsert(w)
            self.refresh()

    def _delete_wish(self) -> None:
        w = self._selected_wish()
        if w:
            self.ctx.delete_wishlist_with_sync(w.id)
            self.refresh()
            self.on_global_refresh()

    def _scan_wishlist_matches(self) -> None:
        from app.services.price_tracker_service import voucher_matches_wishlist

        wishes = self.ctx.wishlist_repo.list_enabled()
        vouchers = self.ctx.voucher_repo.query(limit=200)
        hits: list[str] = []
        for w in wishes:
            for v in vouchers:
                ok, reasons = voucher_matches_wishlist(v, w)
                if ok:
                    hits.append(f"• {w.name} -> {v.product_name} ({_fmt_vnd(v.sale_price)}): {', '.join(reasons)}")
                    break
        if not hits:
            QMessageBox.information(self, "Quét Wishlist", "Hiện chưa có voucher nào trong kho khớp với Wishlist đang bật.")
        else:
            QMessageBox.information(self, "Deal khớp Wishlist", "\n".join(hits[:12]))

    def _add_or_update_budget(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("Đặt hạn mức ngân sách tháng")
        form = QFormLayout(dlg)
        cb_cat = QComboBox()
        cb_cat.addItems(DEFAULT_CATEGORIES)
        ed_limit = QSpinBox()
        ed_limit.setRange(0, 200_000_000)
        ed_limit.setSingleStep(100_000)
        ed_limit.setValue(1_000_000)
        form.addRow("Danh mục:", cb_cat)
        form.addRow("Hạn mức tháng (VND):", ed_limit)
        btn = QPushButton("Lưu ngân sách")
        btn.setObjectName("PrimaryBtn")
        btn.clicked.connect(dlg.accept)
        form.addRow(btn)
        if dlg.exec() == QDialog.Accepted:
            ym = self.ctx.budget_repo.current_period()
            existing = [b for b in self.ctx.budget_repo.list_by_period(ym) if b.category == cb_cat.currentText()]
            entry = existing[0] if existing else BudgetEntry(id="", category=cb_cat.currentText(), monthly_limit=0, spent_amount=0, period_ym=ym)
            entry.monthly_limit = int(ed_limit.value())
            self.ctx.budget_repo.upsert(entry)
            self.refresh()

    def _delete_budget(self) -> None:
        r = self.budget_table.currentRow()
        items = getattr(self.budget_table, "_items", [])
        if 0 <= r < len(items):
            self.ctx.delete_budget_with_sync(items[r].id)
            self.refresh()

    def refresh(self) -> None:
        wishes = self.ctx.wishlist_repo.list_all(self.wish_search.text())
        self.wish_table.setRowCount(len(wishes))
        self.wish_table._items = wishes  # type: ignore[attr-defined]
        for r, w in enumerate(wishes):
            self.wish_table.setItem(r, 0, QTableWidgetItem("Theo dõi" if w.enabled else "Tạm tắt"))
            self.wish_table.setItem(r, 1, QTableWidgetItem(w.name))
            self.wish_table.setItem(r, 2, QTableWidgetItem(w.brand or "—"))
            self.wish_table.setItem(r, 3, QTableWidgetItem(w.category))
            self.wish_table.setItem(r, 4, QTableWidgetItem(_fmt_vnd(w.target_price)))
            self.wish_table.setItem(r, 5, QTableWidgetItem(_fmt_vnd(w.max_budget)))
            self.wish_table.setItem(r, 6, QTableWidgetItem(w.priority_level))

        budgets = self.ctx.budget_repo.list_by_period()
        self.budget_table.setRowCount(len(budgets))
        self.budget_table._items = budgets  # type: ignore[attr-defined]
        for r, b in enumerate(budgets):
            pct = (b.spent_amount / b.monthly_limit * 100.0) if b.monthly_limit > 0 else 0.0
            warn = "Vượt hạn mức!" if (b.monthly_limit > 0 and b.spent_amount > b.monthly_limit) else (
                "Gần chạm hạn mức (>=80%)" if pct >= 80 else "Ổn định"
            )
            self.budget_table.setItem(r, 0, QTableWidgetItem(b.category))
            self.budget_table.setItem(r, 1, QTableWidgetItem(_fmt_vnd(b.monthly_limit)))
            self.budget_table.setItem(r, 2, QTableWidgetItem(_fmt_vnd(b.spent_amount)))
            self.budget_table.setItem(r, 3, QTableWidgetItem(f"{pct:.0f}%" if b.monthly_limit > 0 else "Chưa đặt"))
            self.budget_table.setItem(r, 4, QTableWidgetItem(warn))


class RemindersPage(QWidget):
    """Màn hình Quản lý Lịch nhắc (Expiry / Sale Start / Custom + Khôi phục sau restart)."""

    def __init__(self, ctx: AppContext, on_global_refresh: Callable[[], None]) -> None:
        super().__init__()
        self.ctx = ctx
        self.on_global_refresh = on_global_refresh

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)

        t = QLabel("Quản lý Nhắc lịch Voucher & Săn Sale")
        t.setObjectName("PageTitle")
        lay.addWidget(t)

        note = QLabel(self.ctx.reminder_service.OS_TOLERANCE_NOTE)
        note.setWordWrap(True)
        note.setObjectName("MutedText")
        lay.addWidget(note)

        bar = QHBoxLayout()
        b_add = QPushButton("Tạo lịch nhắc mới")
        b_add.setObjectName("PrimaryBtn")
        b_add.clicked.connect(lambda: self._open_dialog(None))
        b_poll = QPushButton("Kiểm tra lịch đến hạn ngay")
        b_poll.setObjectName("SecondaryBtn")
        b_poll.clicked.connect(self._poll_now)
        bar.addWidget(b_add)
        bar.addWidget(b_poll)
        bar.addStretch(1)
        lay.addLayout(bar)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Tiêu đề", "Loại", "Nhắc trước (phút)", "Thời gian kích hoạt (UTC)", "Trạng thái", "Mã khóa"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.cellDoubleClicked.connect(self._edit_selected)
        lay.addWidget(self.table, 1)

        act = QHBoxLayout()
        for lbl, fn in [
            ("Sửa lịch nhắc", self._edit_selected),
            ("Hủy lịch nhắc", self._cancel_selected),
            ("Xóa hẳn", self._delete_selected),
        ]:
            b = QPushButton(lbl)
            b.setObjectName("DangerBtn" if "Xóa" in lbl else "SecondaryBtn")
            b.clicked.connect(fn)
            act.addWidget(b)
        act.addStretch(1)
        lay.addLayout(act)

    def _open_dialog(self, rem: ReminderItem | None) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("Tạo / Sửa lịch nhắc")
        dlg.resize(460, 300)
        form = QFormLayout(dlg)
        ed_title = QLineEdit(rem.title if rem else "")
        ed_title.setPlaceholderText("Ví dụ: Săn Flash Sale Giày Nike 12:00")
        cb_type = QComboBox()
        cb_type.addItems(["CUSTOM", "EXPIRY", "SALE_START"])
        if rem:
            cb_type.setCurrentText(rem.reminder_type)
        cb_lead = QComboBox()
        for m in LEAD_MINUTE_PRESETS:
            cb_lead.addItem(f"{m} phút" if m < 60 else ("1 giờ" if m == 60 else "1 ngày (1440 phút)"), m)
        if rem:
            idx = cb_lead.findData(rem.lead_minutes)
            if idx >= 0:
                cb_lead.setCurrentIndex(idx)
        ed_when = QLineEdit(rem.trigger_at if rem else "2026-12-31 20:00")
        ed_when.setPlaceholderText("YYYY-MM-DD HH:MM hoặc ISO-8601")

        form.addRow("Nội dung nhắc:", ed_title)
        form.addRow("Loại nhắc:", cb_type)
        form.addRow("Nhắc trước:", cb_lead)
        form.addRow("Thời gian nhắc (UTC):", ed_when)
        btn = QPushButton("Lưu lịch nhắc")
        btn.setObjectName("PrimaryBtn")
        btn.clicked.connect(dlg.accept)
        form.addRow(btn)

        if dlg.exec() == QDialog.Accepted and ed_title.text().strip():
            try:
                lead = int(cb_lead.currentData())
                if rem:
                    self.ctx.reminder_service.update_reminder(rem.id, ed_title.text().strip(), ed_when.text().strip(), lead)
                else:
                    self.ctx.reminder_service.create_reminder(
                        title=ed_title.text().strip(),
                        trigger_at_iso=ed_when.text().strip(),
                        reminder_type=cb_type.currentText(),
                        lead_minutes=lead,
                    )
                self.refresh()
                self.on_global_refresh()
            except ValueError as exc:
                QMessageBox.warning(self, "Lỗi thời gian nhắc", str(exc))

    def _selected(self) -> ReminderItem | None:
        r = self.table.currentRow()
        items = getattr(self.table, "_items", [])
        return items[r] if 0 <= r < len(items) else None

    def _edit_selected(self) -> None:
        r = self._selected()
        if r:
            self._open_dialog(r)

    def _cancel_selected(self) -> None:
        r = self._selected()
        if r:
            self.ctx.reminder_service.cancel_reminder(r.id)
            self.refresh()

    def _delete_selected(self) -> None:
        r = self._selected()
        if r:
            self.ctx.delete_reminder_with_sync(r.id)
            self.refresh()

    def _poll_now(self) -> None:
        due = self.ctx.reminder_service.poll_due_reminders()
        self.refresh()
        if due:
            QMessageBox.information(self, "Lịch nhắc đến hạn", "\n".join(f"• {d.title}" for d in due))
        else:
            QMessageBox.information(self, "Lịch nhắc", "Chưa có lịch nhắc nào đến hạn tại thời điểm này.")

    def refresh(self) -> None:
        items = self.ctx.reminder_repo.list_all(include_cancelled=True)
        self.table.setRowCount(len(items))
        self.table._items = items  # type: ignore[attr-defined]
        for r, it in enumerate(items):
            state = "Đã hủy" if it.cancelled else ("Đã phát" if it.triggered else "Đang chờ")
            self.table.setItem(r, 0, QTableWidgetItem(it.title))
            self.table.setItem(r, 1, QTableWidgetItem(it.reminder_type))
            self.table.setItem(r, 2, QTableWidgetItem(str(it.lead_minutes)))
            self.table.setItem(r, 3, QTableWidgetItem(it.trigger_at[:19]))
            self.table.setItem(r, 4, QTableWidgetItem(state))
            self.table.setItem(r, 5, QTableWidgetItem(it.notification_key[:28]))


class AiLearningAndRecommendPage(QWidget):
    """Màn hình Đề xuất cá nhân hóa & Cài đặt AI Learning cục bộ."""

    def __init__(self, ctx: AppContext, on_open_voucher: Callable[[VoucherItem], None], on_global_refresh: Callable[[], None]) -> None:
        super().__init__()
        self.ctx = ctx
        self.on_open_voucher = on_open_voucher
        self.on_global_refresh = on_global_refresh

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        t = QLabel("Đề xuất Deal Cá nhân hóa & AI Learning Cục bộ")
        t.setObjectName("PageTitle")
        lay.addWidget(t)

        # Thẻ cấu hình trọng số + bật/tắt cá nhân hóa
        cfg_card = _v7_card()
        cf = QVBoxLayout(cfg_card)
        top_row = QHBoxLayout()
        self.chk_learning = QCheckBox("Bật AI Learning cục bộ (học từ Yêu thích / Đã mua / Không quan tâm / Bỏ qua)")
        b_save_w = QPushButton("Lưu trọng số")
        b_save_w.setObjectName("PrimaryBtn")
        b_save_w.clicked.connect(self._save_weights)
        b_clear_hist = QPushButton("Xóa lịch sử học")
        b_clear_hist.setObjectName("DangerBtn")
        b_clear_hist.clicked.connect(self._clear_history)
        top_row.addWidget(self.chk_learning, 1)
        top_row.addWidget(b_save_w)
        top_row.addWidget(b_clear_hist)
        cf.addLayout(top_row)

        sliders_grid = QGridLayout()
        self.sl_brand = QSlider(Qt.Horizontal)
        self.sl_cat = QSlider(Qt.Horizontal)
        self.sl_price = QSlider(Qt.Horizontal)
        self.sl_fb = QSlider(Qt.Horizontal)
        for idx, (lbl, sl) in enumerate([
            ("Trọng số thương hiệu:", self.sl_brand),
            ("Trọng số danh mục:", self.sl_cat),
            ("Trọng số mức giá:", self.sl_price),
            ("Trọng số phản hồi:", self.sl_fb),
        ]):
            sl.setRange(0, 100)
            sliders_grid.addWidget(QLabel(lbl), idx // 2, (idx % 2) * 2)
            sliders_grid.addWidget(sl, idx // 2, (idx % 2) * 2 + 1)
        cf.addLayout(sliders_grid)

        self.lbl_profile = QLabel("Hồ sơ AI Learning: Chưa có dữ liệu phản hồi.")
        self.lbl_profile.setWordWrap(True)
        self.lbl_profile.setObjectName("MutedText")
        cf.addWidget(self.lbl_profile)
        lay.addWidget(cfg_card)

        lay.addWidget(QLabel("Bảng đề xuất ưu tiên kèm 'Lý do đề xuất' (nhấp đúp để mở chi tiết voucher):"))
        self.rec_table = QTableWidget(0, 6)
        self.rec_table.setHorizontalHeaderLabels(["Sản phẩm", "Giá giảm", "Mã", "Điểm đề xuất", "Wishlist", "Lý do đề xuất"])
        self.rec_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.rec_table.cellDoubleClicked.connect(self._open_selected)
        lay.addWidget(self.rec_table, 1)

    def _save_weights(self) -> None:
        self.ctx.settings_repo.set_many({
            "ai_learning_enabled": self.chk_learning.isChecked(),
            "weight_brand": round(self.sl_brand.value() / 100.0, 2),
            "weight_category": round(self.sl_cat.value() / 100.0, 2),
            "weight_price": round(self.sl_price.value() / 100.0, 2),
            "weight_feedback": round(self.sl_fb.value() / 100.0, 2),
        })
        self.refresh()
        QMessageBox.information(self, "AI Learning", "Đã cập nhật cấu hình trọng số cá nhân hóa.")

    def _clear_history(self) -> None:
        if QMessageBox.question(self, "Xóa lịch sử AI Learning", "Xóa toàn bộ lịch sử phản hồi học sở thích?") == QMessageBox.Yes:
            self.ctx.ai_learning.clear_history()
            self.refresh()

    def _open_selected(self, row: int, _col: int) -> None:
        items = getattr(self.rec_table, "_recs", [])
        if 0 <= row < len(items):
            self.on_open_voucher(items[row].voucher)

    def refresh(self) -> None:
        s = self.ctx.settings_repo.get_all()
        self.chk_learning.setChecked(bool(s.get("ai_learning_enabled", True)))
        self.sl_brand.setValue(int(float(s.get("weight_brand", 0.30)) * 100))
        self.sl_cat.setValue(int(float(s.get("weight_category", 0.25)) * 100))
        self.sl_price.setValue(int(float(s.get("weight_price", 0.25)) * 100))
        self.sl_fb.setValue(int(float(s.get("weight_feedback", 0.20)) * 100))

        prof = self.ctx.ai_learning.get_profile_summary()
        fav_b = ", ".join(f"{k} ({v})" for k, v in prof["favorite_brands"]) or "Chưa có"
        fav_c = ", ".join(f"{k} ({v})" for k, v in prof["favorite_categories"]) or "Chưa có"
        p_avg = _fmt_vnd(prof["typical_price_avg"])
        self.lbl_profile.setText(
            f"Sự kiện đã học: {prof['total_events']}  •  Thương hiệu ưa thích: {fav_b}  •  "
            f"Danh mục ưa thích: {fav_c}  •  Mức giá TB hay chọn: {p_avg}"
        )

        vouchers = self.ctx.voucher_repo.query(limit=200)
        recs = self.ctx.ai_learning.recommend(vouchers, limit=40)
        self.rec_table.setRowCount(len(recs))
        self.rec_table._recs = recs  # type: ignore[attr-defined]
        for r, item in enumerate(recs):
            v = item.voucher
            self.rec_table.setItem(r, 0, QTableWidgetItem(v.product_name))
            self.rec_table.setItem(r, 1, QTableWidgetItem(_fmt_vnd(v.sale_price)))
            self.rec_table.setItem(r, 2, QTableWidgetItem(v.voucher_code or "—"))
            self.rec_table.setItem(r, 3, QTableWidgetItem(f"{item.score:.2f}"))
            self.rec_table.setItem(r, 4, QTableWidgetItem("Khớp Wishlist" if item.matches_wishlist else "—"))
            self.rec_table.setItem(r, 5, QTableWidgetItem("; ".join(item.reasons)))


class ShoppingAssistantPage(QWidget):
    """Màn hình Trợ lý Mua sắm AI (Offline SQLite hoặc Gemini Free Tier chia sẻ quota)."""

    def __init__(self, ctx: AppContext, run_bg: Callable[..., None]) -> None:
        super().__init__()
        self.ctx = ctx
        self.run_bg = run_bg

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)

        t = QLabel("Trợ lý Mua sắm AI (Dựa trên Dữ liệu Thực tế)")
        t.setObjectName("PageTitle")
        lay.addWidget(t)

        note = QLabel(
            "Chỉ truy vấn dữ liệu voucher, Wishlist và lịch sử giá đã lưu trong SQLite (không tự bịa sản phẩm/giá/mã và không gửi toàn bộ lịch sử chat Zalo)."
        )
        note.setWordWrap(True)
        note.setObjectName("MutedText")
        lay.addWidget(note)

        self.chk_use_ai = QCheckBox("Kết hợp Gemini Free Tier nếu đã cấu hình API Key (dùng chung giới hạn lượt/ngày)")
        self.chk_use_ai.setChecked(True)
        lay.addWidget(self.chk_use_ai)

        self.chat_log = QPlainTextEdit()
        self.chat_log.setReadOnly(True)
        self.chat_log.setPlaceholderText("Hỏi đáp săn deal cùng Trợ lý Mua sắm sẽ xuất hiện ở đây...")
        lay.addWidget(self.chat_log, 1)

        quick_row = QHBoxLayout()
        for q_sample in [
            "Có voucher giày sneaker dưới 1 triệu không?",
            "Tìm deal dầu gội Clear giá tốt nhất",
            "Deal nào trên Shopee đang giảm sâu nhất?",
        ]:
            b = QPushButton(q_sample)
            b.setObjectName("SecondaryBtn")
            b.clicked.connect(lambda _=False, text=q_sample: self._ask(text))
            quick_row.addWidget(b)
        lay.addLayout(quick_row)

        inp_row = QHBoxLayout()
        self.inp = QLineEdit()
        self.inp.setPlaceholderText("Nhập câu hỏi mua sắm của bạn...")
        self.inp.returnPressed.connect(lambda: self._ask(self.inp.text()))
        b_send = QPushButton("Hỏi trợ lý")
        b_send.setObjectName("PrimaryBtn")
        b_send.clicked.connect(lambda: self._ask(self.inp.text()))
        inp_row.addWidget(self.inp, 1)
        inp_row.addWidget(b_send)
        lay.addLayout(inp_row)

    def _ask(self, text: str) -> None:
        q = text.strip()
        if not q:
            return
        self.inp.clear()
        self.chat_log.appendPlainText(f"\nBạn: {q}\nĐang tra cứu dữ liệu thực tế...")
        use_ai = self.chk_use_ai.isChecked()
        self.run_bg(
            lambda: self.ctx.assistant.ask(q, use_ai=use_ai),
            lambda res: self.chat_log.appendPlainText(f"[{res['mode']}] Trợ lý:\n{res['answer']}\n" + "-" * 50),
        )


class SecurityAndBackupPage(QWidget):
    """Màn hình Kiểm tra Bảo mật Link/Lừa đảo & Sao lưu / Khôi phục / Import-Export V7.0."""

    def __init__(self, ctx: AppContext, on_global_refresh: Callable[[], None]) -> None:
        super().__init__()
        self.ctx = ctx
        self.on_global_refresh = on_global_refresh

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        t = QLabel("Bảo mật Liên kết & Sao lưu / Nhập xuất Dữ liệu")
        t.setObjectName("PageTitle")
        lay.addWidget(t)

        # Security Scanner Card
        sec_card = _v7_card()
        sl = QVBoxLayout(sec_card)
        sl.addWidget(QLabel("Security Scanner – Kiểm tra liên kết / tin nhắn nghi ngờ lừa đảo:"))
        self.chk_block_risky = QCheckBox("Chặn tự động mở trình duyệt với liên kết có mức rủi ro MEDIUM / HIGH")
        sl.addWidget(self.chk_block_risky)

        inp_row = QHBoxLayout()
        self.sec_input = QLineEdit()
        self.sec_input.setPlaceholderText("Dán URL hoặc tin nhắn chứa link cần kiểm tra...")
        b_scan = QPushButton("Quét rủi ro")
        b_scan.setObjectName("PrimaryBtn")
        b_scan.clicked.connect(self._scan_now)
        inp_row.addWidget(self.sec_input, 1)
        inp_row.addWidget(b_scan)
        sl.addLayout(inp_row)

        self.sec_result = QPlainTextEdit()
        self.sec_result.setReadOnly(True)
        self.sec_result.setMaximumHeight(130)
        sl.addWidget(self.sec_result)

        self.scan_table = QTableWidget(0, 4)
        self.scan_table.setHorizontalHeaderLabels(["Thời gian", "Mức rủi ro", "URL phát hiện", "Cảnh báo"])
        self.scan_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.scan_table.setMaximumHeight(160)
        sl.addWidget(self.scan_table)
        lay.addWidget(sec_card)

        # Backup / Restore / Import-Export Card
        bk_card = _v7_card()
        bl = QVBoxLayout(bk_card)
        bl.addWidget(QLabel("Sao lưu, Khôi phục & Nhập / Xuất (không chứa API Key, token hay mật khẩu):"))

        row1 = QHBoxLayout()
        for lbl, fn in [
            ("Sao lưu SQLite (.db)", self._backup_sqlite),
            ("Khôi phục SQLite (.db)", self._restore_sqlite),
            ("Xuất Backup JSON đầy đủ", self._export_full_json),
            ("Khôi phục từ Backup JSON", self._import_full_json),
        ]:
            b = QPushButton(lbl)
            b.setObjectName("PrimaryBtn" if "Xuất" in lbl else "SecondaryBtn")
            b.clicked.connect(fn)
            row1.addWidget(b)
        bl.addLayout(row1)

        row2 = QHBoxLayout()
        for lbl, fn in [
            ("Nhập danh sách Voucher (JSON)", lambda: self._import_vouchers("json")),
            ("Nhập danh sách Voucher (CSV)", lambda: self._import_vouchers("csv")),
            ("Lưu cài đặt chặn link", self._save_sec_toggle),
        ]:
            b = QPushButton(lbl)
            b.setObjectName("SecondaryBtn")
            b.clicked.connect(fn)
            row2.addWidget(b)
        row2.addStretch(1)
        bl.addLayout(row2)
        lay.addWidget(bk_card)
        lay.addStretch(1)

    def _save_sec_toggle(self) -> None:
        self.ctx.settings_repo.set_many({"security_block_suspicious_links": self.chk_block_risky.isChecked()})
        QMessageBox.information(self, "Bảo mật", "Đã lưu tùy chọn chặn mở link nghi ngờ.")

    def _scan_now(self) -> None:
        txt = self.sec_input.text().strip()
        if not txt:
            return
        rep = self.ctx.security_scanner.scan_text(txt, persist=True)
        lines = [
            f"Mức độ rủi ro : {rep.risk_level}",
            f"Tự động mở link: {'Cho phép' if rep.allow_auto_open else 'CHẶN (yêu cầu xác nhận)'}",
            f"URL phát hiện  : {', '.join(rep.urls) or 'Không có URL'}",
            "Cảnh báo:\n" + ("\n".join(f" - {w}" for w in rep.warnings) if rep.warnings else " - Không phát hiện dấu hiệu phổ biến."),
            f"\n{rep.disclaimer}",
        ]
        self.sec_result.setPlainText("\n".join(lines))
        self.refresh()

    def _backup_sqlite(self) -> None:
        p, _ = QFileDialog.getSaveFileName(self, "Sao lưu SQLite (.db)", "smart_voucher_v7_backup.db", "SQLite (*.db)")
        if p:
            self.ctx.db.backup_sqlite_consistent(Path(p))
            QMessageBox.information(self, "Sao lưu SQLite", f"Đã tạo bản sao lưu nhất quán tại:\n{p}")

    def _restore_sqlite(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Khôi phục SQLite (.db)", "", "SQLite (*.db)")
        if p:
            try:
                self.ctx.db.restore_sqlite_consistent(Path(p))
                self.on_global_refresh()
                QMessageBox.information(self, "Khôi phục SQLite", "Đã kiểm tra toàn vẹn & khôi phục dữ liệu thành công.")
            except Exception as exc:
                QMessageBox.warning(self, "Lỗi khôi phục", str(exc))

    def _export_full_json(self) -> None:
        p, _ = QFileDialog.getSaveFileName(self, "Xuất Backup JSON V7", "smart_voucher_v7_backup.json", "JSON (*.json)")
        if p:
            self.ctx.db.export_backup_json(Path(p))
            QMessageBox.information(self, "Backup JSON", "Đã xuất sao lưu đầy đủ (đã loại bỏ hoàn toàn API Key & token).")

    def _import_full_json(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Khôi phục Backup JSON V7", "", "JSON (*.json)")
        if p:
            try:
                cnt = self.ctx.db.import_backup_json(Path(p))
                self.on_global_refresh()
                QMessageBox.information(self, "Khôi phục JSON", f"Đã xác thực schema & khôi phục {cnt} bản ghi.")
            except Exception as exc:
                QMessageBox.warning(self, "Schema backup không hợp lệ", str(exc))

    def _import_vouchers(self, fmt: str) -> None:
        flt = "JSON (*.json)" if fmt == "json" else "CSV (*.csv)"
        p, _ = QFileDialog.getOpenFileName(self, f"Nhập Voucher {fmt.upper()}", "", flt)
        if not p:
            return
        try:
            cnt = self.ctx.voucher_repo.import_json(Path(p)) if fmt == "json" else self.ctx.voucher_repo.import_csv(Path(p))
            self.on_global_refresh()
            QMessageBox.information(self, "Nhập Voucher", f"Đã nhập {cnt} voucher (tự động chống trùng lặp).")
        except Exception as exc:
            QMessageBox.warning(self, "Lỗi nhập tệp", str(exc))

    def refresh(self) -> None:
        self.chk_block_risky.setChecked(bool(self.ctx.settings_repo.get("security_block_suspicious_links", True)))
        rows = self.ctx.security_scan_repo.list_recent(30)
        self.scan_table.setRowCount(len(rows))
        for r, d in enumerate(rows):
            self.scan_table.setItem(r, 0, QTableWidgetItem(str(d["scanned_at"])[:19]))
            self.scan_table.setItem(r, 1, QTableWidgetItem(str(d["risk_level"])))
            self.scan_table.setItem(r, 2, QTableWidgetItem(", ".join(d["urls"])[:60]))
            self.scan_table.setItem(r, 3, QTableWidgetItem(" | ".join(d["warnings"])[:100]))


class UpdateManagerPage(QWidget):
    """Màn hình Kiểm tra Cập nhật chính thức từ GitHub Releases & xác minh SHA-256."""

    def __init__(self, ctx: AppContext, run_bg: Callable[..., None]) -> None:
        super().__init__()
        self.ctx = ctx
        self.run_bg = run_bg
        self._last_info: UpdateReleaseInfo | None = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        t = QLabel("Update Manager – Cập nhật Chính thức từ GitHub Releases")
        t.setObjectName("PageTitle")
        lay.addWidget(t)

        card = _v7_card()
        form = QFormLayout(card)
        self.lbl_cur = QLabel(f"V{APP_VERSION} – Full Edition")
        self.ed_repo = QLineEdit(str(self.ctx.settings_repo.get("github_repo") or GITHUB_REPO_SLUG))
        self.lbl_latest = QLabel("Chưa kiểm tra")
        self.ed_sha = QLineEdit()
        self.ed_sha.setPlaceholderText("SHA-256 mong đợi (tự điền từ GitHub Release / SHA256SUMS.txt nếu có)")

        form.addRow("Phiên bản đang cài:", self.lbl_cur)
        form.addRow("Kho GitHub chính thức:", self.ed_repo)
        form.addRow("Phiên bản mới nhất:", self.lbl_latest)
        form.addRow("SHA-256 kiểm tra:", self.ed_sha)
        lay.addWidget(card)

        btns = QHBoxLayout()
        b_chk = QPushButton("Kiểm tra bản mới")
        b_chk.setObjectName("PrimaryBtn")
        b_chk.clicked.connect(self._check_updates)
        self.b_dl = QPushButton("Tải & Xác minh SHA-256")
        self.b_dl.setObjectName("SecondaryBtn")
        self.b_dl.setEnabled(False)
        self.b_dl.clicked.connect(self._download_verify)
        b_open = QPushButton("Mở trang GitHub Releases")
        b_open.setObjectName("SecondaryBtn")
        b_open.clicked.connect(lambda: webbrowser.open(f"https://github.com/{self.ed_repo.text().strip() or GITHUB_REPO_SLUG}/releases"))
        for b in (b_chk, self.b_dl, b_open):
            btns.addWidget(b)
        btns.addStretch(1)
        lay.addLayout(btns)

        self.changelog_box = QPlainTextEdit()
        self.changelog_box.setReadOnly(True)
        self.changelog_box.setPlaceholderText("Thông tin Release Notes / Changelog và kết quả kiểm tra checksum sẽ hiển thị tại đây...")
        lay.addWidget(self.changelog_box, 1)

    def _check_updates(self) -> None:
        repo = self.ed_repo.text().strip() or GITHUB_REPO_SLUG
        self.ctx.settings_repo.set_many({"github_repo": repo})
        self.changelog_box.setPlainText(f"Đang kiểm tra GitHub Releases cho {repo}...")
        self.run_bg(
            lambda: self.ctx.update_manager.check_for_updates(repo),
            self._on_checked,
            on_error=lambda exc: self.changelog_box.setPlainText(f"Không kiểm tra được cập nhật: {exc}"),
        )

    def _on_checked(self, info: UpdateReleaseInfo) -> None:
        self._last_info = info
        status = "Có bản mới!" if info.has_update else "Bạn đang dùng bản mới nhất"
        self.lbl_latest.setText(f"{info.latest_version} ({status})")
        if info.expected_sha256:
            self.ed_sha.setText(info.expected_sha256)
        self.b_dl.setEnabled(bool(info.asset_url))
        self.changelog_box.setPlainText(
            f"Release: {info.release_name} ({info.tag_name})\n"
            f"Ngày phát hành: {info.published_at}\n"
            f"Tệp gói cài đặt: {info.asset_name or 'Chưa có asset'}\n\n"
            f"--- Changelog ---\n{info.changelog}"
        )

    def _download_verify(self) -> None:
        if not self._last_info:
            return
        manual_sha = self.ed_sha.text().strip()
        info = self._last_info
        self.changelog_box.appendPlainText("\nĐang tải tệp cài đặt chính thức và kiểm tra SHA-256...")
        self.run_bg(
            lambda: self.ctx.update_manager.download_and_verify(info, manual_expected_sha256=manual_sha),
            self._on_downloaded,
            on_error=lambda exc: QMessageBox.critical(self, "Cảnh báo cập nhật", str(exc)),
        )

    def _on_downloaded(self, res: tuple[Path, bool, str]) -> None:
        path, verified, msg = res
        self.changelog_box.appendPlainText(f"\n{msg}\nĐường dẫn: {path}")
        if verified:
            if QMessageBox.question(self, "Đã xác minh bản cập nhật", f"{msg}\n\nBạn có muốn mở thư mục chứa tệp cài đặt không?") == QMessageBox.Yes:
                if os.name == "nt":
                    os.startfile(str(path.parent))  # type: ignore[attr-defined]
        else:
            QMessageBox.warning(self, "Chưa đủ điều kiện xác minh", msg)
