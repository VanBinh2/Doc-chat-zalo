"""Hệ thống giao diện Fluent Design (Light Mode, Dark Mode, System Theme) cho PySide6."""

from __future__ import annotations

LIGHT_QSS = """
QMainWindow, QWidget#RootCanvas {
    background-color: #F3F6FB;
    color: #0F172A;
    font-family: "Segoe UI Variable Text", "Segoe UI", Arial, sans-serif;
    font-size: 13px;
}
QFrame#Sidebar {
    background-color: #FFFFFF;
    border-right: 1px solid #E2E8F0;
}
QPushButton#NavItem {
    text-align: left;
    padding: 9px 14px;
    border-radius: 8px;
    border: none;
    background-color: transparent;
    color: #334155;
    font-weight: 500;
}
QPushButton#NavItem:hover {
    background-color: #EFF6FF;
    color: #1D4ED8;
}
QPushButton#NavItem[active="true"] {
    background-color: #DBEAFE;
    color: #1D4ED8;
    font-weight: 600;
}
QFrame#Card {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
}
QLabel#PageTitle {
    font-size: 20px;
    font-weight: 700;
    color: #0F172A;
}
QLabel#SectionTitle {
    font-size: 15px;
    font-weight: 600;
    color: #1E293B;
}
QLabel#MutedText {
    color: #64748B;
    font-size: 12px;
}
QLabel#StatValue {
    font-size: 22px;
    font-weight: 700;
    color: #1D4ED8;
}
QPushButton#PrimaryBtn {
    background-color: #2563EB;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 8px 16px;
    font-weight: 600;
}
QPushButton#PrimaryBtn:hover { background-color: #1D4ED8; }
QPushButton#SecondaryBtn {
    background-color: #FFFFFF;
    color: #1E293B;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 7px 14px;
}
QPushButton#SecondaryBtn:hover { background-color: #F8FAFC; }
QPushButton#DangerBtn {
    background-color: #DC2626;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 600;
}
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 6px 10px;
}
QLineEdit:focus, QTextEdit:focus, QComboBox:focus {
    border: 1px solid #2563EB;
}
QTableWidget {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
    gridline-color: #F1F5F9;
    selection-background-color: #DBEAFE;
    selection-color: #0F172A;
}
QHeaderView::section {
    background-color: #F8FAFC;
    color: #475569;
    padding: 8px;
    border: none;
    border-bottom: 1px solid #E2E8F0;
    font-weight: 600;
}
QProgressBar {
    background-color: #E2E8F0;
    border: none;
    border-radius: 4px;
    min-height: 6px;
    max-height: 6px;
    text-align: center;
}
QProgressBar::chunk {
    background-color: #2563EB;
    border-radius: 4px;
}
QPushButton#StepBadge {
    background-color: #F8FAFC;
    color: #64748B;
    border: 1px solid #E2E8F0;
    border-radius: 8px;
    padding: 6px 8px;
    font-size: 11px;
    font-weight: 500;
}
QPushButton#StepBadge[stepState="done"] {
    background-color: #ECFDF5;
    color: #047857;
    border: 1px solid #A7F3D0;
    font-weight: 600;
}
QPushButton#StepBadge[stepState="active"] {
    background-color: #DBEAFE;
    color: #1D4ED8;
    border: 1px solid #93C5FD;
    font-weight: 700;
}
"""

DARK_QSS = """
QMainWindow, QWidget#RootCanvas {
    background-color: #0B1120;
    color: #F1F5F9;
    font-family: "Segoe UI Variable Text", "Segoe UI", Arial, sans-serif;
    font-size: 13px;
}
QFrame#Sidebar {
    background-color: #111827;
    border-right: 1px solid #1F2937;
}
QPushButton#NavItem {
    text-align: left;
    padding: 9px 14px;
    border-radius: 8px;
    border: none;
    background-color: transparent;
    color: #CBD5E1;
    font-weight: 500;
}
QPushButton#NavItem:hover {
    background-color: #1E293B;
    color: #60A5FA;
}
QPushButton#NavItem[active="true"] {
    background-color: #1E3A8A;
    color: #FFFFFF;
    font-weight: 600;
}
QFrame#Card {
    background-color: #111827;
    border: 1px solid #1F2937;
    border-radius: 12px;
}
QLabel#PageTitle {
    font-size: 20px;
    font-weight: 700;
    color: #F8FAFC;
}
QLabel#SectionTitle {
    font-size: 15px;
    font-weight: 600;
    color: #E2E8F0;
}
QLabel#MutedText {
    color: #94A3B8;
    font-size: 12px;
}
QLabel#StatValue {
    font-size: 22px;
    font-weight: 700;
    color: #60A5FA;
}
QPushButton#PrimaryBtn {
    background-color: #2563EB;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 8px 16px;
    font-weight: 600;
}
QPushButton#PrimaryBtn:hover { background-color: #3B82F6; }
QPushButton#SecondaryBtn {
    background-color: #1E293B;
    color: #E2E8F0;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 7px 14px;
}
QPushButton#SecondaryBtn:hover { background-color: #334155; }
QPushButton#DangerBtn {
    background-color: #DC2626;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 600;
}
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox {
    background-color: #0F172A;
    color: #F8FAFC;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 6px 10px;
}
QTableWidget {
    background-color: #111827;
    color: #F1F5F9;
    border: 1px solid #1F2937;
    border-radius: 10px;
    gridline-color: #1F2937;
    selection-background-color: #1E3A8A;
    selection-color: #FFFFFF;
}
QHeaderView::section {
    background-color: #0F172A;
    color: #94A3B8;
    padding: 8px;
    border: none;
    border-bottom: 1px solid #1F2937;
    font-weight: 600;
}
QProgressBar {
    background-color: #1F2937;
    border: none;
    border-radius: 4px;
    min-height: 6px;
    max-height: 6px;
    text-align: center;
}
QProgressBar::chunk {
    background-color: #3B82F6;
    border-radius: 4px;
}
QPushButton#StepBadge {
    background-color: #111827;
    color: #94A3B8;
    border: 1px solid #1F2937;
    border-radius: 8px;
    padding: 6px 8px;
    font-size: 11px;
    font-weight: 500;
}
QPushButton#StepBadge[stepState="done"] {
    background-color: #064E3B;
    color: #6EE7B7;
    border: 1px solid #065F46;
    font-weight: 600;
}
QPushButton#StepBadge[stepState="active"] {
    background-color: #1E3A8A;
    color: #FFFFFF;
    border: 1px solid #3B82F6;
    font-weight: 700;
}
"""


def detect_windows_dark_mode() -> bool:
    """Kiểm tra cài đặt Light/Dark Mode của Windows qua Registry."""
    try:
        import winreg
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return int(val) == 0
    except Exception:
        return False


def get_stylesheet(theme_mode: str) -> str:
    mode = (theme_mode or "system").lower()
    if mode == "dark":
        return DARK_QSS
    if mode == "light":
        return LIGHT_QSS
    return DARK_QSS if detect_windows_dark_mode() else LIGHT_QSS


def apply_application_theme(app, mode: str) -> None:
    """Đồng bộ palette Qt và QSS, kể cả widget không có objectName."""
    from PySide6.QtGui import QColor, QPalette
    dark = mode == "dark" or (mode not in ("light", "dark") and detect_windows_dark_mode())
    bg, surface, field, fg, muted, border, hover, selection = (
        ("#0B1120", "#151E2E", "#101827", "#F1F5F9", "#A8B6CA", "#344258", "#24344A", "#254675") if dark else
        ("#F3F6FB", "#FFFFFF", "#FFFFFF", "#0F172A", "#52647B", "#CBD5E1", "#EFF6FF", "#DBEAFE")
    )
    app.setStyle("Fusion")
    palette = QPalette()
    roles = {"Window": bg, "WindowText": fg, "Base": field, "AlternateBase": hover,
             "Text": fg, "Button": surface, "ButtonText": fg, "Highlight": selection,
             "HighlightedText": fg, "ToolTipBase": surface, "ToolTipText": fg,
             "PlaceholderText": muted, "Mid": border, "Link": "#60A5FA" if dark else "#1D4ED8"}
    for role, color in roles.items():
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(color))
    for role in ("Text", "WindowText", "ButtonText"):
        palette.setColor(QPalette.ColorGroup.Disabled, getattr(QPalette.ColorRole, role), QColor(muted))
    app.setPalette(palette)
    extra = f"""
    QWidget {{ color: {fg}; font-family: 'Segoe UI'; font-size: 13px; }}
    QDialog, QMessageBox, QMenu, QToolTip {{ background: {surface}; color: {fg}; }}
    QFrame#TopBar {{ background: {surface}; border-bottom: 1px solid {border}; }}
    QScrollArea, QScrollArea > QWidget > QWidget, QStackedWidget {{ background: {bg}; }}
    QFrame#Sidebar QScrollArea, QFrame#Sidebar QScrollArea > QWidget > QWidget {{ background: {surface}; }}
    QPushButton {{ background: {surface}; color: {fg}; border: 1px solid {border}; border-radius: 7px; padding: 7px 12px; }}
    QPushButton:hover {{ background: {hover}; }}
    QPushButton:disabled {{ color: {muted}; }}
    QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QDateTimeEdit, QTimeEdit {{ background: {field}; color: {fg}; selection-background-color: {selection}; selection-color: {fg}; border: 1px solid {border}; border-radius: 7px; padding: 6px; }}
    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QPushButton:focus {{ border: 1px solid #60A5FA; }}
    QAbstractItemView, QComboBox QAbstractItemView {{ background: {field}; color: {fg}; selection-background-color: {selection}; selection-color: {fg}; alternate-background-color: {hover}; }}
    QTableWidget::item {{ padding: 4px; }}
    QHeaderView::section {{ background: {hover}; color: {fg}; border-bottom: 1px solid {border}; }}
    QTableCornerButton::section {{ background: {hover}; border: none; }}
    QTabWidget::pane {{ border: 1px solid {border}; background: {surface}; }}
    QTabBar::tab {{ background: {surface}; color: {muted}; padding: 9px 14px; }}
    QTabBar::tab:selected {{ background: {selection}; color: {fg}; }}
    QMenu::item:selected {{ background: {selection}; }}
    QScrollBar:vertical {{ background: {bg}; width: 12px; margin: 0; }}
    QScrollBar:horizontal {{ background: {bg}; height: 12px; margin: 0; }}
    QScrollBar::handle {{ background: {border}; border-radius: 5px; min-height: 24px; min-width: 24px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    """
    sidebar_bg = "#111827" if dark else "#FFFFFF"
    good = "#6EE7B7" if dark else "#047857"
    stopped = "#FCA5A5" if dark else "#B91C1C"
    nav_extra = f"""
    QFrame#Sidebar QScrollArea#NavScroll, QWidget#NavContainer, QScrollArea#NavScroll > QWidget {{ background: {sidebar_bg}; border: none; }}
    QLabel#NavSection {{ color: {muted}; font-size: 10px; font-weight: 700; padding: 12px 8px 3px; }}
    QPushButton#NavItem {{ padding: 6px 9px; border-left: 3px solid transparent; font-size: 12px; }}
    QPushButton#NavItem[active="true"] {{ border-left: 3px solid #60A5FA; }}
    QPushButton#NavItem:focus {{ border-bottom: 1px solid #60A5FA; }}
    QScrollArea#NavScroll QScrollBar:vertical {{ width: 6px; background: {sidebar_bg}; }}
    QScrollArea#NavScroll QScrollBar::handle:vertical {{ border-radius: 3px; min-height: 30px; }}
    QFrame#NavFooter {{ background: {surface}; border: 1px solid {border}; border-radius: 10px; }}
    QLabel#ListenerBadge, QLabel#StatValue[running="false"] {{ color: {stopped}; }}
    QLabel#ListenerBadge[running="true"], QLabel#StatValue[running="true"] {{ color: {good}; }}
    QLabel#ListenerBadge {{ font-size: 12px; font-weight: 600; }}
    """
    app.setStyleSheet(extra + (DARK_QSS if dark else LIGHT_QSS) + nav_extra)
