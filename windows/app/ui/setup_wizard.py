"""Setup Wizard 6 bước lần đầu chạy và các hộp thoại hướng dẫn/nhập cấu hình Firebase V7.0 Full Edition."""

from __future__ import annotations

import json
import os
import subprocess
import webbrowser
from typing import Any, Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.config.settings import (
    APP_DISPLAY_TITLE,
    DEFAULT_GEMINI_MODEL,
    MAX_DAILY_AI_LIMIT,
    operating_mode_label,
)
from app.services.app_context import AppContext
from app.services.firebase_service import parse_firebase_config_input
from app.services.ocr_service import OcrService
from app.services.security_service import SecurityStorageError


class FirebaseConfigImportDialog(QDialog):
    """Hộp thoại dán cấu hình `const firebaseConfig = { ... };` hoặc JSON (không dùng eval)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Nhập cấu hình Firebase JSON / JS")
        self.resize(560, 380)
        self.parsed_config: dict[str, str] | None = None

        lay = QVBoxLayout(self)
        hint = QLabel(
            "Dán đoạn mã `firebaseConfig` từ Firebase Console -> Project Settings -> Your apps (Web App `</>`)\n"
            "hoặc dán tệp JSON chứa `projectId`, `apiKey`, `appId`, `authDomain`."
        )
        hint.setWordWrap(True)
        hint.setObjectName("MutedText")
        lay.addWidget(hint)

        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText(
            'const firebaseConfig = {\n'
            '  apiKey: "AIzaSy...",\n'
            '  authDomain: "your-project.firebaseapp.com",\n'
            '  projectId: "your-project",\n'
            '  appId: "1:123456789:web:abcdef"\n'
            '};'
        )
        lay.addWidget(self.editor, 1)

        btns = QHBoxLayout()
        btn_file = QPushButton("Chọn tệp .json...")
        btn_file.setObjectName("SecondaryBtn")
        btn_file.clicked.connect(self._pick_json_file)
        btn_cancel = QPushButton("Hủy")
        btn_cancel.setObjectName("SecondaryBtn")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("Phân tích & Điền tự động")
        btn_ok.setObjectName("PrimaryBtn")
        btn_ok.clicked.connect(self._apply)
        btns.addWidget(btn_file)
        btns.addStretch(1)
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_ok)
        lay.addLayout(btns)

    def _pick_json_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Chọn tệp cấu hình Firebase (.json/.js)", "", "Config Files (*.json *.js *.txt);;All (*.*)")
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as fh:
                self.editor.setPlainText(fh.read())
        except Exception as exc:
            QMessageBox.warning(self, "Không thể đọc tệp", str(exc))

    def _apply(self) -> None:
        try:
            self.parsed_config = parse_firebase_config_input(self.editor.toPlainText())
            self.accept()
        except Exception as exc:
            QMessageBox.warning(self, "Không thể phân tích cấu hình", str(exc))


class FirebaseGuideDialog(QDialog):
    """Hướng dẫn cấu hình Firebase Spark (Miễn phí) ngay trong ứng dụng."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Hướng dẫn cấu hình Firebase Spark (Miễn phí 0đ)")
        self.resize(620, 480)
        lay = QVBoxLayout(self)

        guide = QPlainTextEdit()
        guide.setReadOnly(True)
        guide.setPlainText(
            "CÁC BƯỚC CẤU HÌNH FIREBASE SPARK MIỄN PHÍ (KHÔNG CẦN THẺ THANH TOÁN)\n"
            "========================================================================\n\n"
            "1. Tạo Project gói Spark tại: https://console.firebase.google.com/\n"
            "   (Không nâng cấp lên gói Blaze nếu bạn chỉ muốn miễn phí).\n\n"
            "2. Bật đăng nhập Email/Password:\n"
            "   - Vào Authentication -> Get started -> Sign-in method.\n"
            "   - Chọn Email/Password -> Bật Enable -> Save.\n\n"
            "3. Tạo Cloud Firestore Database:\n"
            "   - Vào Firestore Database -> Create database.\n"
            "   - Chọn Start in production mode -> chọn khu vực asia-southeast1 (Singapore).\n\n"
            "4. Dán Security Rules:\n"
            "   - Mở tab Rules trong Firestore Database.\n"
            "   - Dán nội dung tệp firebase/firestore.rules từ thư mục dự án và bấm Publish.\n\n"
            "5. Lấy cấu hình Web App:\n"
            "   - Vào biểu tượng bánh răng -> Project settings -> Your apps -> Add app (Web `</>`).\n"
            "   - Sao chép toàn bộ đoạn `const firebaseConfig = { ... };`.\n"
            "   - Quay lại app bấm nút 'Nhập cấu hình Firebase JSON' để điền tự động.\n\n"
            "PHÂN BIỆT QUAN TRỌNG:\n"
            "- Firebase Web API Key (dán trong mục Firebase): chỉ dùng để định danh Project Firebase.\n"
            "- Gemini API Key (dán trong mục Gemini AI): lấy từ https://aistudio.google.com/apikey.\n"
            "  Hai khóa này hoàn toàn khác nhau."
        )
        lay.addWidget(guide, 1)

        btns = QHBoxLayout()
        btn_open = QPushButton("Mở Firebase Console")
        btn_open.setObjectName("SecondaryBtn")
        btn_open.clicked.connect(lambda: webbrowser.open("https://console.firebase.google.com/"))
        btn_close = QPushButton("Đóng")
        btn_close.setObjectName("PrimaryBtn")
        btn_close.clicked.connect(self.accept)
        btns.addWidget(btn_open)
        btns.addStretch(1)
        btns.addWidget(btn_close)
        lay.addLayout(btns)


def prompt_install_tesseract_with_winget(parent: QWidget) -> None:
    """Hỏi xác nhận rõ ràng trước khi chạy winget cài Tesseract OCR (tuyệt đối không tự ý sửa PATH/Registry)."""
    reply = QMessageBox.question(
        parent,
        "Xác nhận cài đặt Tesseract OCR",
        "Ứng dụng sẽ chạy lệnh chính thức sau qua Windows Package Manager (winget):\n\n"
        "winget install --id UB-Mannheim.TesseractOCR -e\n\n"
        "Quá trình này có thể mở cửa sổ dòng lệnh xác nhận quyền của bộ cài Tesseract. "
        "Ứng dụng không tự ý chỉnh sửa biến môi trường PATH hay Registry.\n\n"
        "Bạn có đồng ý tiếp tục không?",
    )
    if reply != QMessageBox.Yes:
        return
    if os.name != "nt":
        QMessageBox.information(parent, "Thông báo", "Lệnh winget chỉ chạy trên Windows 10/11.")
        return
    try:
        subprocess.Popen(
            ["cmd", "/c", "start", "cmd", "/k", "winget install --id UB-Mannheim.TesseractOCR -e"],
            creationflags=0x00000010,
        )
    except Exception as exc:
        QMessageBox.warning(
            parent,
            "Không thể khởi chạy winget",
            f"Bạn có thể mở Command Prompt và chạy thủ công:\nwinget install --id UB-Mannheim.TesseractOCR -e\n\nChi tiết: {exc}",
        )


class SetupWizardDialog(QDialog):
    """Setup Wizard 6 bước cho lần đầu sử dụng Smart Voucher AI V6.1."""

    STEP_TITLES = [
        "1. Chào mừng",
        "2. Kiểm tra môi trường",
        "3. Cấu hình Gemini API",
        "4. Cấu hình Firebase",
        "5. Quyền thông báo Zalo",
        "6. Hoàn tất",
    ]

    def __init__(
        self,
        parent: QWidget,
        ctx: AppContext,
        run_bg: Callable[[Callable[[], Any], Callable[[Any], None], Callable[[Exception], None] | None], None],
        on_completed: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self._run_bg = run_bg
        self._on_completed = on_completed
        self.setWindowTitle(f"Thiết lập ban đầu – {APP_DISPLAY_TITLE}")
        self.resize(840, 620)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        # Thanh 6 bước trực quan & thanh tiến trình
        self.step_buttons: list[QPushButton] = []
        step_rail = QHBoxLayout()
        step_rail.setSpacing(6)
        for idx, title in enumerate(self.STEP_TITLES):
            sb = QPushButton(title)
            sb.setObjectName("StepBadge")
            sb.setCursor(Qt.PointingHandCursor)
            sb.clicked.connect(lambda _=False, target=idx: self._jump_to_step(target))
            step_rail.addWidget(sb, 1)
            self.step_buttons.append(sb)
        lay.addLayout(step_rail)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(1, 6)
        self.progress_bar.setValue(1)
        self.progress_bar.setTextVisible(False)
        lay.addWidget(self.progress_bar)

        self.step_header = QLabel()
        self.step_header.setObjectName("PageTitle")
        self.step_sub = QLabel()
        self.step_sub.setObjectName("MutedText")
        self.step_sub.setWordWrap(True)
        lay.addWidget(self.step_header)
        lay.addWidget(self.step_sub)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_step1_welcome())
        self.stack.addWidget(self._build_step2_environment())
        self.stack.addWidget(self._build_step3_gemini())
        self.stack.addWidget(self._build_step4_firebase())
        self.stack.addWidget(self._build_step5_permissions())
        self.stack.addWidget(self._build_step6_finish())
        lay.addWidget(self.stack, 1)

        nav = QHBoxLayout()
        self.btn_back = QPushButton("Quay lại")
        self.btn_back.setObjectName("SecondaryBtn")
        self.btn_back.clicked.connect(self._prev_step)

        self.btn_skip_all = QPushButton("Bỏ qua & Dùng Offline Mode")
        self.btn_skip_all.setObjectName("SecondaryBtn")
        self.btn_skip_all.clicked.connect(self._skip_to_offline)

        self.btn_skip_step = QPushButton("Bỏ qua bước này")
        self.btn_skip_step.setObjectName("SecondaryBtn")
        self.btn_skip_step.clicked.connect(self._skip_current_step)

        self.btn_next = QPushButton("Tiếp tục")
        self.btn_next.setObjectName("PrimaryBtn")
        self.btn_next.clicked.connect(self._next_step)

        nav.addWidget(self.btn_back)
        nav.addWidget(self.btn_skip_all)
        nav.addStretch(1)
        nav.addWidget(self.btn_skip_step)
        nav.addWidget(self.btn_next)
        lay.addLayout(nav)

        self._load_existing_values()
        self._go_to_step(0)

    def _card(self) -> QFrame:
        f = QFrame()
        f.setObjectName("Card")
        return f

    # -------- Step 1 --------
    def _build_step1_welcome(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        card = self._card()
        cl = QVBoxLayout(card)
        intro = QLabel(
            "Chào mừng bạn đến với Smart Voucher AI V6.1 – Free Edition!\n\n"
            "Ứng dụng hỗ trợ 4 chế độ vận hành linh hoạt:\n"
            "• Offline Mode: Chạy ngay lập tức, lọc thông báo Zalo bằng từ khóa, giá trần và % giảm mà không cần Internet.\n"
            "• Gemini Mode: Bổ sung phân tích ngữ nghĩa bằng Gemini AI Free Tier (khuyến nghị Flash-Lite).\n"
            "• Firebase Mode: Đồng bộ nhóm, nhu cầu và voucher giữa Windows và Android qua Firebase Spark (0đ).\n"
            "• Full Mode: Kết hợp đầy đủ Offline + Gemini AI + Firebase Sync.\n\n"
            "Cả Gemini API và Firebase đều TÙY CHỌN — bạn có thể bỏ qua và cấu hình sau bất kỳ lúc nào."
        )
        intro.setWordWrap(True)
        cl.addWidget(intro)
        lay.addWidget(card)
        lay.addStretch(1)
        return w

    # -------- Step 2 --------
    def _build_step2_environment(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.env_report_box = QPlainTextEdit()
        self.env_report_box.setReadOnly(True)
        lay.addWidget(self.env_report_box, 1)

        row = QHBoxLayout()
        btn_recheck = QPushButton("Kiểm tra lại môi trường")
        btn_recheck.setObjectName("SecondaryBtn")
        btn_recheck.clicked.connect(self._refresh_env_step)
        btn_tess_browse = QPushButton("Chọn tesseract.exe...")
        btn_tess_browse.setObjectName("SecondaryBtn")
        btn_tess_browse.clicked.connect(self._pick_tesseract_exe)
        btn_tess_winget = QPushButton("Cài Tesseract OCR (winget)")
        btn_tess_winget.setObjectName("SecondaryBtn")
        btn_tess_winget.clicked.connect(lambda: prompt_install_tesseract_with_winget(self))
        row.addWidget(btn_recheck)
        row.addWidget(btn_tess_browse)
        row.addWidget(btn_tess_winget)
        row.addStretch(1)
        lay.addLayout(row)
        return w

    def _refresh_env_step(self) -> None:
        self.env_report_box.setPlainText("Đang kiểm tra môi trường Python 3.12, thư viện, SQLite, Tesseract OCR và mạng...")
        self._run_bg(
            lambda: self.ctx.env.collect_status_snapshot(check_network=True),
            self._render_env_snapshot,
            lambda exc: self.env_report_box.setPlainText(f"Không thể kiểm tra môi trường: {exc}"),
        )

    def _render_env_snapshot(self, snap: dict[str, Any]) -> None:
        rt = snap["runtime"]
        deps = snap["dependencies"]
        ocr = snap["ocr"]
        sql = snap["sqlite"]
        net = snap["network"]
        lines = [
            f"Hệ điều hành     : {rt['os']} ({rt['arch_bits']}-bit)",
            f"Python đang chạy : {rt['python_version']} ({'ĐẠT Python 3.12' if rt['is_python_312'] else 'Lưu ý: khuyến nghị chạy bằng .venv Python 3.12'})",
            f"Môi trường ảo    : {'Đang chạy trong .venv' if rt['in_venv'] else 'Chưa chạy trong .venv'}",
            f"Thư viện cốt lõi : {'ĐẠT' if deps['core_ok'] else 'THIẾU: ' + ', '.join(deps['missing_core'])}",
            f"Thư viện WinRT   : {'ĐẠT' if deps['winrt_ok'] else 'THIẾU: ' + ', '.join(deps['missing_winrt'])}",
            f"Cơ sở dữ liệu    : {sql['message']}",
            f"Tesseract OCR    : {ocr['summary']}",
            f"Internet         : {net['message']}",
            f"Thư mục dữ liệu  : {snap['storage']['data_dir']} (Còn trống {snap['storage']['free_mb']} MB)",
        ]
        self.env_report_box.setPlainText("\n".join(lines))

    def _pick_tesseract_exe(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Chọn tệp tesseract.exe", r"C:\Program Files\Tesseract-OCR", "Executable (tesseract.exe);;All (*.*)")
        if p:
            self.ctx.settings_repo.set_many({"tesseract_path": p})
            self.ctx.sync_config_file()
            self._refresh_env_step()

    # -------- Step 3 --------
    def _build_step3_gemini(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        card = self._card()
        form = QFormLayout(card)

        self.wiz_gem_enabled = QCheckBox("Bật Gemini AI (bỏ chọn hoặc để trống key để chạy Offline Mode)")
        key_row = QHBoxLayout()
        self.wiz_gem_key = QLineEdit()
        self.wiz_gem_key.setEchoMode(QLineEdit.Password)
        self.wiz_gem_key.setPlaceholderText("Dán Gemini API Key (AIza...) nếu bạn muốn dùng AI")
        self.wiz_gem_show = QPushButton("Hiện")
        self.wiz_gem_show.setObjectName("SecondaryBtn")
        self.wiz_gem_show.setCheckable(True)
        self.wiz_gem_show.toggled.connect(
            lambda checked: (
                self.wiz_gem_key.setEchoMode(QLineEdit.Normal if checked else QLineEdit.Password),
                self.wiz_gem_show.setText("Ẩn" if checked else "Hiện"),
            )
        )
        key_row.addWidget(self.wiz_gem_key, 1)
        key_row.addWidget(self.wiz_gem_show)

        self.wiz_gem_model = QComboBox()
        self.wiz_gem_model.setEditable(True)
        self.wiz_gem_model.addItem(DEFAULT_GEMINI_MODEL)

        self.wiz_gem_limit = QSpinBox()
        self.wiz_gem_limit.setRange(0, MAX_DAILY_AI_LIMIT)
        self.wiz_gem_limit.setValue(30)

        form.addRow("Kích hoạt AI:", self.wiz_gem_enabled)
        form.addRow("Gemini API Key:", key_row)
        form.addRow("Mô hình (ưu tiên Flash-Lite):", self.wiz_gem_model)
        form.addRow("Giới hạn nội bộ/ngày (0–100):", self.wiz_gem_limit)
        lay.addWidget(card)

        btns = QHBoxLayout()
        b_open = QPushButton("Mở trang tạo API Key")
        b_open.setObjectName("SecondaryBtn")
        b_open.clicked.connect(lambda: webbrowser.open("https://aistudio.google.com/apikey"))

        b_net = QPushButton("Kiểm tra mạng")
        b_net.setObjectName("SecondaryBtn")
        b_net.clicked.connect(self._wiz_check_network)

        b_verify = QPushButton("Xác thực API Key")
        b_verify.setObjectName("SecondaryBtn")
        b_verify.clicked.connect(self._wiz_verify_gemini_key)

        b_models = QPushButton("Tải danh sách mô hình")
        b_models.setObjectName("SecondaryBtn")
        b_models.clicked.connect(self._wiz_load_models)

        b_test = QPushButton("Kiểm tra & Phân tích mẫu")
        b_test.setObjectName("PrimaryBtn")
        b_test.clicked.connect(self._wiz_test_gemini)

        btns.addWidget(b_open)
        btns.addWidget(b_net)
        btns.addWidget(b_verify)
        btns.addWidget(b_models)
        btns.addWidget(b_test)
        btns.addStretch(1)
        lay.addLayout(btns)

        self.wiz_gem_result = QPlainTextEdit()
        self.wiz_gem_result.setReadOnly(True)
        self.wiz_gem_result.setPlaceholderText("Kết quả kiểm tra mạng, xác thực API Key và JSON phân tích mẫu sẽ hiển thị tại đây...")
        lay.addWidget(self.wiz_gem_result, 1)
        return w

    def _wiz_check_network(self) -> None:
        self.wiz_gem_result.setPlainText("Đang kiểm tra kết nối mạng tới generativelanguage.googleapis.com:443...")
        self._run_bg(
            self.ctx.env.check_internet,
            lambda res: self.wiz_gem_result.setPlainText(
                f"Kết nối mạng: {'ĐẠT' if res[0] else 'CHƯA ĐẠT'}\nChi tiết: {res[1]}"
            ),
            lambda exc: self.wiz_gem_result.setPlainText(f"Lỗi kiểm tra mạng: {exc}"),
        )

    def _wiz_verify_gemini_key(self) -> None:
        key = self.wiz_gem_key.text().strip()
        self.wiz_gem_result.setPlainText("Đang xác thực API Key trực tiếp với Gemini (không tiêu tốn lượt generateContent)...")
        self._run_bg(
            lambda: self.ctx.gemini.verify_api_key(key),
            self._on_wiz_verify_key,
            lambda exc: self.wiz_gem_result.setPlainText(f"Lỗi xác thực API Key: {exc}"),
        )

    def _on_wiz_verify_key(self, res: dict[str, Any]) -> None:
        models = res.get("models") or []
        if models:
            cur = self.wiz_gem_model.currentText()
            self.wiz_gem_model.clear()
            self.wiz_gem_model.addItems(models)
            if cur in models:
                self.wiz_gem_model.setCurrentText(cur)
        self.wiz_gem_result.setPlainText(
            f"Xác thực Key : {'HỢP LỆ' if res.get('ok') else 'CHƯA HỢP LỆ'} ({res.get('code')})\n"
            f"Thông báo    : {res.get('message')}\n"
            f"Độ trễ       : {res.get('latency_ms')} ms"
        )

    def _wiz_load_models(self) -> None:
        key = self.wiz_gem_key.text().strip()
        self._run_bg(
            lambda: self.ctx.gemini.list_available_models(key),
            self._on_wiz_models,
            lambda exc: self.wiz_gem_result.setPlainText(f"Lỗi tải model: {exc}"),
        )

    def _on_wiz_models(self, models: list[str]) -> None:
        if models:
            cur = self.wiz_gem_model.currentText()
            self.wiz_gem_model.clear()
            self.wiz_gem_model.addItems(models)
            if cur in models:
                self.wiz_gem_model.setCurrentText(cur)
        self.wiz_gem_result.setPlainText(f"Đã tải {len(models)} mô hình khả dụng: {', '.join(models[:8])}")

    def _wiz_test_gemini(self) -> None:
        key = self.wiz_gem_key.text().strip()
        model = self.wiz_gem_model.currentText().strip()
        self.wiz_gem_result.setPlainText("Đang kiểm tra kết nối Gemini và phân tích câu mẫu...")
        self._run_bg(
            lambda: self.ctx.gemini.test_connection_detailed(key, model_override=model),
            self._on_wiz_test_gemini,
            lambda exc: self.wiz_gem_result.setPlainText(f"Lỗi kiểm tra Gemini: {exc}"),
        )

    def _on_wiz_test_gemini(self, res: dict[str, Any]) -> None:
        models = res.get("models") or []
        if models:
            cur = self.wiz_gem_model.currentText()
            self.wiz_gem_model.clear()
            self.wiz_gem_model.addItems(models)
            chosen = res.get("model") or cur
            if chosen in models:
                self.wiz_gem_model.setCurrentText(chosen)
        lines = [
            f"Trạng thái: {'THÀNH CÔNG' if res.get('ok') else 'THẤT BẠI'} ({res.get('code')})",
            f"Thông báo : {res.get('message')}",
            f"Độ trễ    : {res.get('latency_ms')} ms",
        ]
        if res.get("parsed_json"):
            lines.append("JSON mẫu  :\n" + json.dumps(res["parsed_json"], ensure_ascii=False, indent=2))
        self.wiz_gem_result.setPlainText("\n".join(lines))

    # -------- Step 4 --------
    def _build_step4_firebase(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)

        note = QLabel(
            "Tùy chọn đồng bộ đa thiết bị qua gói Firebase Spark miễn phí (0đ/tháng, chỉ dùng Auth + Cloud Firestore). "
            "Lưu ý: Firebase Web API Key KHÁC với Gemini API Key."
        )
        note.setWordWrap(True)
        note.setObjectName("MutedText")
        lay.addWidget(note)

        card = self._card()
        form = QFormLayout(card)
        self.wiz_fb_enabled = QCheckBox("Bật đồng bộ Firebase giữa Windows và Android")
        self.wiz_fb_auto = QCheckBox("Tự động đẩy thay đổi vào hàng đợi Offline Sync")
        self.wiz_fb_project = QLineEdit()
        self.wiz_fb_project.setPlaceholderText("Ví dụ: smart-voucher-spark")
        self.wiz_fb_web_key = QLineEdit()
        self.wiz_fb_web_key.setPlaceholderText("Web API Key từ Project Settings -> Your apps")
        self.wiz_fb_app_id = QLineEdit()
        self.wiz_fb_app_id.setPlaceholderText("1:123456789:web:abcdef (tùy chọn)")
        self.wiz_fb_auth_domain = QLineEdit()
        self.wiz_fb_auth_domain.setPlaceholderText("project-id.firebaseapp.com")
        self.wiz_fb_email = QLineEdit()
        self.wiz_fb_email.setPlaceholderText("email@example.com")

        pw_row = QHBoxLayout()
        self.wiz_fb_pass = QLineEdit()
        self.wiz_fb_pass.setEchoMode(QLineEdit.Password)
        self.wiz_fb_pass.setPlaceholderText("Tối thiểu 6 ký tự (chỉ dùng để lấy token, không lưu lại)")
        self.wiz_fb_show_pw = QPushButton("Hiện")
        self.wiz_fb_show_pw.setObjectName("SecondaryBtn")
        self.wiz_fb_show_pw.setCheckable(True)
        self.wiz_fb_show_pw.toggled.connect(
            lambda checked: (
                self.wiz_fb_pass.setEchoMode(QLineEdit.Normal if checked else QLineEdit.Password),
                self.wiz_fb_show_pw.setText("Ẩn" if checked else "Hiện"),
            )
        )
        pw_row.addWidget(self.wiz_fb_pass, 1)
        pw_row.addWidget(self.wiz_fb_show_pw)

        form.addRow("Kích hoạt:", self.wiz_fb_enabled)
        form.addRow("Hàng đợi Offline:", self.wiz_fb_auto)
        form.addRow("Project ID:", self.wiz_fb_project)
        form.addRow("Web API Key:", self.wiz_fb_web_key)
        form.addRow("App ID (tùy chọn):", self.wiz_fb_app_id)
        form.addRow("Auth Domain:", self.wiz_fb_auth_domain)
        form.addRow("Email tài khoản:", self.wiz_fb_email)
        form.addRow("Mật khẩu (không lưu sau khi đăng nhập):", pw_row)
        lay.addWidget(card)

        row1 = QHBoxLayout()
        b_import = QPushButton("Nhập cấu hình Firebase JSON")
        b_import.setObjectName("SecondaryBtn")
        b_import.clicked.connect(self._wiz_import_fb_json)
        b_validate = QPushButton("Xác thực cấu hình")
        b_validate.setObjectName("SecondaryBtn")
        b_validate.clicked.connect(self._wiz_validate_fb_cfg)
        b_guide = QPushButton("Hướng dẫn cấu hình")
        b_guide.setObjectName("SecondaryBtn")
        b_guide.clicked.connect(lambda: FirebaseGuideDialog(self).exec())
        for b in (b_import, b_validate, b_guide):
            row1.addWidget(b)
        row1.addStretch(1)
        lay.addLayout(row1)

        row2 = QHBoxLayout()
        b_login = QPushButton("Đăng nhập")
        b_login.setObjectName("PrimaryBtn")
        b_login.clicked.connect(lambda: self._wiz_fb_auth(signup=False))
        b_signup = QPushButton("Đăng ký tài khoản mới")
        b_signup.setObjectName("SecondaryBtn")
        b_signup.clicked.connect(lambda: self._wiz_fb_auth(signup=True))
        b_test = QPushButton("Kiểm tra Firestore")
        b_test.setObjectName("SecondaryBtn")
        b_test.clicked.connect(self._wiz_fb_test)
        b_logout = QPushButton("Đăng xuất")
        b_logout.setObjectName("SecondaryBtn")
        b_logout.clicked.connect(self._wiz_fb_sign_out)
        for b in (b_login, b_signup, b_test, b_logout):
            row2.addWidget(b)
        row2.addStretch(1)
        lay.addLayout(row2)

        self.wiz_fb_status = QLabel("Trạng thái: Chưa cấu hình (có thể bỏ qua để dùng cục bộ).")
        self.wiz_fb_status.setWordWrap(True)
        lay.addWidget(self.wiz_fb_status)
        lay.addStretch(1)
        return w

    def _wiz_import_fb_json(self) -> None:
        dlg = FirebaseConfigImportDialog(self)
        if dlg.exec() == QDialog.Accepted and dlg.parsed_config:
            cfg = dlg.parsed_config
            self.wiz_fb_project.setText(cfg.get("firebase_project_id", ""))
            self.wiz_fb_web_key.setText(cfg.get("firebase_web_api_key", ""))
            self.wiz_fb_app_id.setText(cfg.get("firebase_app_id", ""))
            self.wiz_fb_auth_domain.setText(cfg.get("firebase_auth_domain", ""))
            self.wiz_fb_enabled.setChecked(True)
            self._save_wizard_firebase_fields()
            self.wiz_fb_status.setText("Đã nhập và lưu cấu hình Firebase Project. Tiếp theo hãy Đăng nhập hoặc Đăng ký.")

    def _wiz_validate_fb_cfg(self) -> None:
        ok, msg = self.ctx.firebase.validate_config(
            project_id=self.wiz_fb_project.text().strip(),
            web_api_key=self.wiz_fb_web_key.text().strip(),
            app_id=self.wiz_fb_app_id.text().strip(),
            auth_domain=self.wiz_fb_auth_domain.text().strip(),
        )
        if ok:
            self._save_wizard_firebase_fields()
        self.wiz_fb_status.setText(f"{'Cấu hình hợp lệ' if ok else 'Cấu hình chưa hợp lệ'}: {msg}")

    def _save_wizard_firebase_fields(self) -> None:
        self.ctx.settings_repo.set_many({
            "firebase_enabled": self.wiz_fb_enabled.isChecked(),
            "firebase_auto_sync": self.wiz_fb_auto.isChecked(),
            "firebase_project_id": self.wiz_fb_project.text().strip(),
            "firebase_web_api_key": self.wiz_fb_web_key.text().strip(),
            "firebase_app_id": self.wiz_fb_app_id.text().strip(),
            "firebase_auth_domain": self.wiz_fb_auth_domain.text().strip(),
        })
        self.ctx.sync_config_file()

    def _wiz_fb_auth(self, signup: bool) -> None:
        self._save_wizard_firebase_fields()
        email = self.wiz_fb_email.text().strip()
        pw = self.wiz_fb_pass.text()
        if not email or not pw:
            QMessageBox.warning(self, "Thiếu thông tin", "Vui lòng nhập Email và Mật khẩu.")
            return
        fn = self.ctx.firebase.sign_up if signup else self.ctx.firebase.sign_in
        self.wiz_fb_status.setText("Đang xác thực với Firebase Auth...")
        self._run_bg(
            lambda: fn(email, pw),
            lambda _: (
                self.wiz_fb_pass.clear(),
                self.wiz_fb_enabled.setChecked(True),
                self.ctx.sync_config_file(),
                self.wiz_fb_status.setText(
                    f"Đã {'đăng ký & đăng nhập' if signup else 'đăng nhập'} thành công ({email}). "
                    "Mật khẩu không được lưu lại; chỉ lưu token làm mới trong DPAPI/Credential Manager."
                ),
            ),
            lambda exc: self.wiz_fb_status.setText(
                f"Lỗi {'lưu token bảo mật' if isinstance(exc, SecurityStorageError) else 'xác thực'}: {exc}"
            ),
        )

    def _wiz_fb_sign_out(self) -> None:
        try:
            self.ctx.firebase.sign_out()
        except SecurityStorageError as exc:
            QMessageBox.warning(self, "Lỗi xóa phiên bảo mật", str(exc))
            return
        self.wiz_fb_enabled.setChecked(False)
        self.ctx.sync_config_file()
        self.wiz_fb_status.setText("Đã đăng xuất khỏi Firebase trên thiết bị này.")

    def _wiz_fb_test(self) -> None:
        self._save_wizard_firebase_fields()
        self.wiz_fb_status.setText("Đang kiểm tra ghi/đọc/xóa thử trên Firestore...")
        self._run_bg(
            self.ctx.firebase.test_firestore_connection,
            lambda res: self.wiz_fb_status.setText(f"[{res.get('category')}] {res.get('message')}"),
            lambda exc: self.wiz_fb_status.setText(f"Lỗi kiểm tra Firestore: {exc}"),
        )

    # -------- Step 5 --------
    def _build_step5_permissions(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        card = self._card()
        cl = QVBoxLayout(card)
        guide = QLabel(
            "QUYỀN ĐỌC THÔNG BÁO ZALO TRÊN WINDOWS 10/11\n\n"
            "1. Smart Voucher AI đọc thông báo Zalo thông qua Windows UserNotificationListener API chính thức "
            "(không đăng nhập Zalo, không can thiệp tệp nội bộ Zalo).\n"
            "2. Trên Windows 10/11, API này yêu cầu ứng dụng có Package Identity (MSIX) hoặc được cấp quyền "
            "trong Settings -> Privacy & security -> Notifications.\n"
            "3. Để tránh nhận 2 thông báo giống nhau mà KHÔNG mất dữ liệu: tắt âm thanh riêng cho nhóm săn sale trong Zalo "
            "(vẫn giữ thông báo đẩy bật), và có thể bật tùy chọn ẩn thông báo Zalo gốc bên dưới."
        )
        guide.setWordWrap(True)
        cl.addWidget(guide)

        self.wiz_suppress_zalo = QCheckBox(
            "Ẩn thông báo Zalo gốc sau khi đã đọc xong dữ liệu (chỉ áp dụng cho nhóm đang theo dõi)"
        )
        cl.addWidget(self.wiz_suppress_zalo)
        lay.addWidget(card)

        row = QHBoxLayout()
        b_perm = QPushButton("Kiểm tra & Yêu cầu quyền thông báo")
        b_perm.setObjectName("PrimaryBtn")
        b_perm.clicked.connect(self._wiz_check_perm)

        b_zalo = QPushButton("Kiểm tra Zalo Desktop")
        b_zalo.setObjectName("SecondaryBtn")
        b_zalo.clicked.connect(self._wiz_check_zalo)

        b_win_set = QPushButton("Mở Cài đặt Thông báo Windows")
        b_win_set.setObjectName("SecondaryBtn")
        b_win_set.clicked.connect(lambda: webbrowser.open("ms-settings:notifications"))

        b_start = QPushButton("Bật theo dõi ngay")
        b_start.setObjectName("SecondaryBtn")
        b_start.clicked.connect(self._wiz_start_listener)

        for b in (b_perm, b_zalo, b_win_set, b_start):
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)

        self.wiz_perm_status = QPlainTextEdit()
        self.wiz_perm_status.setReadOnly(True)
        lay.addWidget(self.wiz_perm_status, 1)
        return w

    def _refresh_permission_step(self) -> None:
        from app.services.windows_listener import check_zalo_desktop_running

        deps = self.ctx.env.check_python_dependencies()
        zalo_ok, zalo_msg = check_zalo_desktop_running()
        winrt_state = "Đầy đủ thư viện WinRT" if deps["winrt_ok"] else "Thiếu: " + ", ".join(deps["missing_winrt"])
        listener_state = "Đang chạy" if self.ctx.listener.is_running else "Đang dừng"
        self.wiz_perm_status.setPlainText(
            f"• Thư viện WinRT : {winrt_state}\n"
            f"• Quyền Windows  : {self.ctx.listener.last_access_status}\n"
            f"• Zalo Desktop   : {zalo_msg} ({'ĐANG CHẠY' if zalo_ok else 'CHƯA CHẠY / KHÔNG PHẢI WINDOWS'})\n"
            f"• Trình lắng nghe: {listener_state}\n\n"
            "Bấm 'Kiểm tra & Yêu cầu quyền thông báo' để Windows xác nhận quyền UserNotificationListener."
        )

    def _wiz_check_perm(self) -> None:
        self.wiz_perm_status.setPlainText("Đang kiểm tra và yêu cầu quyền Windows UserNotificationListener...")
        self._run_bg(
            self.ctx.listener.check_permission_sync,
            lambda res: self._on_wiz_perm_checked(res),
            lambda exc: self.wiz_perm_status.setPlainText(f"Lỗi kiểm tra quyền: {exc}"),
        )

    def _on_wiz_perm_checked(self, res: tuple[bool, str]) -> None:
        from app.services.windows_listener import check_zalo_desktop_running

        ok, msg = res
        zalo_ok, zalo_msg = check_zalo_desktop_running()
        self.wiz_perm_status.setPlainText(
            f"• Quyền WinRT Listener : {'ĐÃ CẤP QUYỀN' if ok else 'CHƯA ĐƯỢC CẤP'} — {msg}\n"
            f"• Zalo Desktop         : {zalo_msg}\n"
            f"• Trình lắng nghe      : {'Đang chạy' if self.ctx.listener.is_running else 'Chưa bật'}"
        )

    def _wiz_check_zalo(self) -> None:
        from app.services.windows_listener import check_zalo_desktop_running

        ok, msg = check_zalo_desktop_running()
        self.wiz_perm_status.setPlainText(
            f"• Zalo Desktop    : {msg} ({'ĐANG CHẠY' if ok else 'CHƯA THẤY TIẾN TRÌNH'})\n"
            f"• Quyền WinRT     : {self.ctx.listener.last_access_status}"
        )

    def _wiz_start_listener(self) -> None:
        self._persist_wizard_step(4)
        ok, msg = self.ctx.listener.start()
        self.wiz_perm_status.setPlainText(
            f"• Khởi động trình lắng nghe : {'THÀNH CÔNG' if ok else 'KHÔNG THỂ BẬT'} — {msg}\n"
            f"• Quyền WinRT               : {self.ctx.listener.last_access_status}"
        )

    # -------- Step 6 --------
    def _build_step6_finish(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        card = self._card()
        cl = QVBoxLayout(card)
        self.wiz_summary_lbl = QLabel("")
        self.wiz_summary_lbl.setWordWrap(True)
        cl.addWidget(self.wiz_summary_lbl)
        lay.addWidget(card)
        lay.addStretch(1)
        return w

    def _load_existing_values(self) -> None:
        s = self.ctx.settings_repo.get_all()
        self.wiz_gem_enabled.setChecked(bool(s.get("ai_enabled", True)))
        self.wiz_gem_key.setText(self.ctx.security.get_secret("gemini_api_key"))
        model = str(s.get("gemini_model") or DEFAULT_GEMINI_MODEL)
        if self.wiz_gem_model.findText(model) == -1:
            self.wiz_gem_model.addItem(model)
        self.wiz_gem_model.setCurrentText(model)
        self.wiz_gem_limit.setValue(int(s.get("daily_ai_limit", 30)))

        self.wiz_fb_enabled.setChecked(bool(s.get("firebase_enabled", False)))
        self.wiz_fb_auto.setChecked(bool(s.get("firebase_auto_sync", True)))
        self.wiz_fb_project.setText(str(s.get("firebase_project_id") or ""))
        self.wiz_fb_web_key.setText(str(s.get("firebase_web_api_key") or ""))
        self.wiz_fb_app_id.setText(str(s.get("firebase_app_id") or ""))
        self.wiz_fb_auth_domain.setText(str(s.get("firebase_auth_domain") or ""))
        self.wiz_fb_email.setText(str(s.get("firebase_email") or ""))
        if self.ctx.firebase.is_signed_in():
            self.wiz_fb_status.setText(f"Đã đăng nhập: {s.get('firebase_email') or '(đã xác thực)'}")

        self.wiz_suppress_zalo.setChecked(bool(s.get("suppress_native_zalo_toast", False)))

    def _persist_wizard_step(self, step_idx: int) -> bool:
        if step_idx == 2:
            try:
                self.ctx.security.set_secret("gemini_api_key", self.wiz_gem_key.text().strip())
            except SecurityStorageError as exc:
                QMessageBox.warning(self, "Không thể lưu API Key bảo mật", str(exc))
                return False
            self.ctx.settings_repo.set_many({
                "ai_enabled": self.wiz_gem_enabled.isChecked(),
                "gemini_model": self.wiz_gem_model.currentText().strip() or DEFAULT_GEMINI_MODEL,
                "daily_ai_limit": int(self.wiz_gem_limit.value()),
            })
            self.ctx.sync_config_file()
        elif step_idx == 3:
            self._save_wizard_firebase_fields()
        elif step_idx == 4:
            self.ctx.settings_repo.set_many({
                "suppress_native_zalo_toast": self.wiz_suppress_zalo.isChecked(),
            })
            self.ctx.sync_config_file()
        return True

    def _go_to_step(self, idx: int) -> None:
        self.stack.setCurrentIndex(idx)
        self.progress_bar.setValue(idx + 1)
        for i, sb in enumerate(self.step_buttons):
            state = "active" if i == idx else ("done" if i < idx else "pending")
            sb.setProperty("stepState", state)
            sb.style().unpolish(sb)
            sb.style().polish(sb)

        self.step_header.setText(f"Setup Wizard – Bước {idx + 1}/6: {self.STEP_TITLES[idx]}")
        subs = [
            "Giới thiệu tổng quan và các chế độ hoạt động miễn phí.",
            "Kiểm tra tự động Python 3.12, dependencies, SQLite, OCR và mạng.",
            "Thiết lập tùy chọn Gemini API Free Tier (có thể bỏ qua).",
            "Thiết lập tùy chọn đồng bộ Firebase Spark miễn phí (có thể bỏ qua).",
            "Hướng dẫn và kiểm tra quyền đọc thông báo Zalo trên Windows.",
            "Xác nhận chế độ hoạt động và bắt đầu sử dụng ngay.",
        ]
        self.step_sub.setText(subs[idx])
        self.btn_back.setEnabled(idx > 0)
        self.btn_skip_all.setVisible(idx < 5)
        self.btn_skip_step.setVisible(idx in (2, 3))
        self.btn_next.setText("Hoàn tất & Mở ứng dụng" if idx == 5 else "Tiếp tục")

        if idx == 1:
            self._refresh_env_step()
        elif idx == 4:
            self._refresh_permission_step()
        elif idx == 5:
            from app.services.windows_listener import check_zalo_desktop_running

            mode = self.ctx.get_operating_mode()
            ocr_ok, ocr_msg = OcrService.check_status(str(self.ctx.settings_repo.get("tesseract_path") or ""))
            zalo_ok, zalo_msg = check_zalo_desktop_running()
            self.wiz_summary_lbl.setText(
                f"Chế độ hoạt động hiện tại: {operating_mode_label(mode)}\n\n"
                f"• Gemini AI       : {'Đã bật và có API Key' if self.ctx.security.has_gemini_key() and self.ctx.settings_repo.get('ai_enabled', True) else 'Chưa bật / Dùng lọc Offline'}\n"
                f"• Firebase Spark  : {'Đã đăng nhập đồng bộ' if self.ctx.firebase.is_signed_in() else 'Chưa bật / Lưu cục bộ SQLite'}\n"
                f"• Quyền thông báo : {self.ctx.listener.last_access_status}\n"
                f"• Zalo Desktop    : {zalo_msg if zalo_ok else 'Chưa phát hiện đang chạy (' + zalo_msg + ')'}\n"
                f"• OCR ảnh         : {ocr_msg if ocr_ok else 'Chưa cài Tesseract (không ảnh hưởng lọc chữ)'}\n\n"
                "Bạn có thể thay đổi toàn bộ cấu hình này bất cứ lúc nào tại mục Gemini AI, Firebase, Cài đặt hoặc Trạng thái hệ thống."
            )

    def _jump_to_step(self, target_idx: int) -> None:
        cur = self.stack.currentIndex()
        if target_idx == cur:
            return
        if not self._persist_wizard_step(cur):
            return
        self._go_to_step(target_idx)

    def _skip_current_step(self) -> None:
        cur = self.stack.currentIndex()
        if cur < 5:
            self._go_to_step(cur + 1)

    def _prev_step(self) -> None:
        cur = self.stack.currentIndex()
        if not self._persist_wizard_step(cur):
            return
        if cur > 0:
            self._go_to_step(cur - 1)

    def _next_step(self) -> None:
        cur = self.stack.currentIndex()
        if not self._persist_wizard_step(cur):
            return
        if cur < 5:
            self._go_to_step(cur + 1)
        else:
            self._finish_wizard()

    def _skip_to_offline(self) -> None:
        self.ctx.settings_repo.set_many({"setup_completed": True})
        self.ctx.sync_config_file()
        self._on_completed()
        self.accept()

    def _finish_wizard(self) -> None:
        if not self._persist_wizard_step(self.stack.currentIndex()):
            return
        self.ctx.settings_repo.set_many({"setup_completed": True})
        self.ctx.sync_config_file()
        self._on_completed()
        self.accept()
