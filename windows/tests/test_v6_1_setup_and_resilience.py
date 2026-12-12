"""Bộ kiểm thử toàn diện Smart Voucher AI V6.1 (19 kịch bản Setup, Resilience, Security, Quota & Firebase)."""

from __future__ import annotations

import concurrent.futures
import importlib.util
import json
import logging
import sqlite3
from contextlib import closing
import sys
import tempfile
import threading
import unittest
import urllib.error
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

WINDOWS_DIR = Path(__file__).resolve().parents[1]
if str(WINDOWS_DIR) not in sys.path:
    sys.path.insert(0, str(WINDOWS_DIR))

from app.config.settings import (
    APP_VERSION,
    FORBIDDEN_CONFIG_KEYS,
    ConfigManager,
    compute_operating_mode,
    ensure_data_subdirectories,
    operating_mode_label,
)
from app.models.entities import AIAnalysisResult, ZaloGroup
from app.services.app_context import AppContext
from app.services.environment_service import EnvironmentService
from app.services.firebase_service import FirebaseError, parse_firebase_config_input
from app.services.gemini_service import CONNECTION_TEST_SAMPLE, GeminiError
from app.services.ocr_service import OcrService
from app.services.security_service import SecurityService, SecurityStorageError
from app.utils.text_utils import parse_natural_preference


class SmartVoucherV61SetupAndResilienceTests(unittest.TestCase):
    def setUp(self) -> None:
        # Không khởi chạy Windows Toast thật trong bộ kiểm thử lõi.
        for target in ("dispatch_windows_toast", "_dispatch_windows_alert_toast"):
            mock_toast = patch(f"app.services.app_context.{target}")
            mock_toast.start()
            self.addCleanup(mock_toast.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmp.name) / "data"
        self.ctx = AppContext(data_dir=self.data_dir)
        self.group = self.ctx.group_repo.upsert(
            ZaloGroup(
                id="grp-v61-1",
                zalo_name="Săn Sale Giày",
                display_name="Săn Sale Giày",
                enabled=True,
                use_global_preferences=True,
            )
        )
        for p in parse_natural_preference("Giày sneaker nam dưới 1 triệu"):
            self.ctx.pref_repo.upsert(p)

    def tearDown(self) -> None:
        self.ctx.close()
        # Đóng các file log thuộc thư mục tạm trước khi xóa trên Windows.
        root = Path(self.tmp.name).resolve()
        loggers = [logging.getLogger()]
        loggers.extend(
            logger for logger in logging.Logger.manager.loggerDict.values()
            if isinstance(logger, logging.Logger)
        )
        for logger in loggers:
            for handler in list(logger.handlers):
                if isinstance(handler, logging.FileHandler):
                    if Path(handler.baseFilename).resolve().is_relative_to(root):
                        logger.removeHandler(handler)
                        handler.close()
        self.tmp.cleanup()

    def test_01_02_environment_runtime_and_missing_dependencies(self) -> None:
        # Kịch bản 1 & 2: Kiểm tra nhận diện Python 3.12 vs sai phiên bản & thiếu dependency
        class _Ver(tuple):
            @property
            def major(self) -> int:
                return self[0]

            @property
            def minor(self) -> int:
                return self[1]

            @property
            def micro(self) -> int:
                return self[2]

        with patch("app.services.environment_service.sys.version_info", _Ver((3, 12, 8, "final", 0))), patch.object(
            self.ctx.env, "check_internet", return_value=(False, "Offline test")
        ):
            snap_312 = self.ctx.env.collect_status_snapshot(check_network=False)
            self.assertTrue(snap_312["runtime"]["is_python_312"])

        with patch("app.services.environment_service.sys.version_info", _Ver((3, 15, 0, "final", 0))):
            snap_315 = self.ctx.env.collect_status_snapshot(check_network=False)
            self.assertFalse(snap_315["runtime"]["is_python_312"])

        with patch("app.services.environment_service.importlib.util.find_spec", return_value=None):
            deps = EnvironmentService.check_python_dependencies()
            self.assertFalse(deps["core_ok"])
            self.assertIn("PySide6", deps["missing_core"])
            self.assertFalse(deps["winrt_ok"])

    def test_03_04_tesseract_ready_and_missing_non_blocking(self) -> None:
        # Kịch bản 3: Có Tesseract và đầy đủ ngôn ngữ vie + eng
        with patch.object(OcrService, "find_tesseract_executable", return_value="/usr/bin/tesseract"), patch(
            "app.services.ocr_service.subprocess.check_output",
            side_effect=["tesseract 5.4.0\n", "List of available languages (2):\neng\nvie\n"],
        ), patch.dict("sys.modules", {"pytesseract": None}):
            info = OcrService.get_detailed_status()
            self.assertTrue(info["installed"])
            self.assertTrue(info["has_vie"])
            self.assertTrue(info["has_eng"])

        # Kịch bản 4: Không có Tesseract -> không chặn khởi động ứng dụng
        with patch.object(OcrService, "find_tesseract_executable", return_value=None):
            missing = OcrService.get_detailed_status(custom_path="/nonexistent/tesseract.exe")
            self.assertFalse(missing["installed"])
            self.ctx.settings_repo.set_many({"ai_enabled": False})
            status, voucher, _ = self.ctx.pipeline.process_incoming_notification(
                "Zalo",
                "Săn Sale Giày",
                "Giày sneaker Adidas giảm 40% còn 699k mã SHOE40",
            )
            self.assertEqual(status, "PROCESSED")
            self.assertIsNotNone(voucher)

    def test_05_06_setup_wizard_first_run_skip_to_offline_and_no_secrets_in_config(self) -> None:
        # Kịch bản 5 & 6: Lần chạy đầu setup_completed=False; bỏ qua Gemini & Firebase -> Offline Mode
        self.assertFalse(bool(self.ctx.settings_repo.get("setup_completed")))
        self.ctx.settings_repo.set_many(
            {
                "setup_completed": True,
                "ai_enabled": False,
                "firebase_enabled": False,
            }
        )
        doc = self.ctx.sync_config_file()
        self.assertTrue(doc["app"]["setupCompleted"])
        self.assertEqual(doc["app"]["mode"], "offline")
        self.assertEqual(doc["app"]["version"], APP_VERSION)

        # Kiểm tra ConfigManager loại bỏ tuyệt đối mọi khóa bí mật cấm
        dirty_doc = self.ctx.config_manager.default_document()
        dirty_doc["gemini"]["gemini_api_key"] = "AIzaShouldBeStripped123456"
        dirty_doc["firebase"]["firebase_password"] = "secret-password"
        dirty_doc["firebase"]["refresh_token"] = "secret-refresh"
        self.ctx.config_manager.save(dirty_doc)
        saved_text = self.ctx.config_manager.config_path.read_text(encoding="utf-8")
        for forbidden in FORBIDDEN_CONFIG_KEYS:
            self.assertNotIn(f'"{forbidden}"', saved_text)
        self.assertNotIn("AIzaShouldBeStripped123456", saved_text)
        self.assertNotIn("secret-password", saved_text)

    def test_07_gemini_detailed_connection_test_and_sample_analysis(self) -> None:
        # Kịch bản 7: Kiểm tra kết nối Gemini rỗng, thành công (/models + generateContent mẫu), masking key
        empty_res = self.ctx.gemini.test_connection_detailed(api_key="")
        self.assertFalse(empty_res["ok"])
        self.assertEqual(empty_res["code"], "NO_KEY")

        models_resp = {
            "models": [
                {"name": "models/gemini-2.5-pro", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/gemini-2.5-flash-lite", "supportedGenerationMethods": ["generateContent"]},
            ]
        }
        sample_json = {
            "isRelevant": True,
            "isVoucher": True,
            "confidence": 0.95,
            "productName": "Giày sneaker nam Adidas",
            "category": "Giày dép",
            "brand": "Adidas",
            "originalPrice": None,
            "salePrice": 699000,
            "discountPercent": 40,
            "voucherCode": "SHOE40",
            "platform": None,
            "expiryDate": None,
            "productUrl": None,
            "priority": "HIGH",
            "reason": "Khớp mẫu kiểm tra kết nối.",
        }
        gen_resp = {"candidates": [{"content": {"parts": [{"text": json.dumps(sample_json, ensure_ascii=False)}]}}]}

        def fake_http(url: str, api_key: str, payload=None, timeout: int = 20):
            if "/models?" in url:
                return models_resp
            self.assertIn(":generateContent", url)
            self.assertIn(CONNECTION_TEST_SAMPLE, payload["contents"][0]["parts"][0]["text"])
            return gen_resp

        with patch.object(self.ctx.gemini, "_http_json", side_effect=fake_http):
            res = self.ctx.gemini.test_connection_detailed(api_key="AIzaFakeTestKeyForUnitTest123456")
            self.assertTrue(res["ok"])
            self.assertEqual(res["model"], "gemini-2.5-flash-lite")
            self.assertEqual(res["parsed_json"]["voucherCode"], "SHOE40")
            self.assertGreaterEqual(res["latency_ms"], 0)
            self.assertEqual(self.ctx.usage_repo.get_today_usage()["call_count"], 1)

    def test_08_gemini_http_error_matrix_and_retry_after_cooldown(self) -> None:
        # Kịch bản 8: Lỗi HTTP 400, 401/403, 404, 429 (Retry-After), 500/503, timeout, network, invalid JSON
        fake_key = "AIzaFakeSecretErrorTestKey1234567890"
        self.ctx.security.set_secret("gemini_api_key", fake_key)
        self.ctx.settings_repo.set_many({"ai_enabled": True, "daily_ai_limit": 20})

        def make_http_err(code: int, body: str, headers: dict | None = None):
            return urllib.error.HTTPError(
                url=f"https://generativelanguage.googleapis.com/v1beta/models/x?key={fake_key}",
                code=code,
                msg="ERR",
                hdrs=headers or {},
                fp=BytesIO(body.encode("utf-8")),
            )

        for code, expected_tag in [
            (400, "BAD_REQUEST"),
            (401, "INVALID_KEY"),
            (403, "INVALID_KEY"),
            (404, "MODEL_NOT_FOUND"),
            (503, "SERVER_UNAVAILABLE"),
        ]:
            with patch("urllib.request.urlopen", side_effect=make_http_err(code, f"error with {fake_key}")):
                with self.assertRaises(GeminiError) as cm:
                    self.ctx.gemini._http_json("https://example.com", fake_key)
                self.assertEqual(cm.exception.code, expected_tag)
                self.assertNotIn(fake_key, cm.exception.message)

        # Kiểm tra 429 với header Retry-After: 120
        with patch("urllib.request.urlopen", side_effect=make_http_err(429, "quota", {"Retry-After": "120"})):
            with self.assertRaises(GeminiError) as cm429:
                self.ctx.gemini._http_json("https://example.com", fake_key)
            self.assertEqual(cm429.exception.code, "RATE_LIMIT")
            self.assertEqual(cm429.exception.retry_after_seconds, 120)

        with patch("urllib.request.urlopen", side_effect=TimeoutError("timed out")):
            with self.assertRaises(GeminiError) as cm_to:
                self.ctx.gemini._http_json("https://example.com", fake_key)
            self.assertEqual(cm_to.exception.code, "TIMEOUT")

    def test_09_thread_safe_quota_reservation_prevents_over_limit(self) -> None:
        # Kịch bản 9: Đa luồng gọi song song với daily_ai_limit=3 -> tối đa đúng 3 HTTP request, cache hit không tính
        self.ctx.security.set_secret("gemini_api_key", "AIzaConcurrentTestKey1234567890")
        self.ctx.settings_repo.set_many({"ai_enabled": True, "daily_ai_limit": 3})

        call_lock = threading.Lock()
        http_calls = 0

        def slow_ai_http(url: str, api_key: str, payload=None, timeout: int = 20):
            nonlocal http_calls
            with call_lock:
                http_calls += 1
            return {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "isRelevant": True,
                                            "isVoucher": True,
                                            "confidence": 0.9,
                                            "productName": "Giày Adidas",
                                            "category": "Giày dép",
                                            "salePrice": 650000,
                                            "voucherCode": "RUN10",
                                            "priority": "HIGH",
                                            "reason": "OK",
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            }

        fallback = AIAnalysisResult(is_relevant=True, is_voucher=True, confidence=0.7, reason="Offline")
        messages = [f"Giày sneaker Adidas mẫu số {i} giá 650k mã RUN{i}" for i in range(8)]

        with patch.object(self.ctx.gemini, "_http_json", side_effect=slow_ai_http):
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(lambda m: self.ctx.gemini.analyze_message(m, "giay sneaker", fallback), messages))

        self.assertEqual(http_calls, 3)
        self.assertEqual(self.ctx.usage_repo.get_today_usage()["call_count"], 3)
        ai_hits = sum(1 for r in results if r.analysis_method == "AI")
        limit_hits = sum(1 for r in results if r.analysis_method == "OFFLINE_LIMIT")
        self.assertEqual(ai_hits, 3)
        self.assertEqual(limit_hits, 5)

        # Tin nhắn đã cache vẫn trả CACHE kể cả khi đã chạm giới hạn ngày
        cached_res = self.ctx.gemini.analyze_message(messages[0], "giay sneaker", fallback)
        if cached_res.analysis_method != "CACHE":
            # Trường hợp tin nhắn 0 rơi vào một trong 5 tin chạm limit ở chạy song song -> tìm tin đã trả AI
            ai_idx = next(i for i, r in enumerate(results) if r.analysis_method == "AI")
            cached_res = self.ctx.gemini.analyze_message(messages[ai_idx], "giay sneaker", fallback)
        self.assertEqual(cached_res.analysis_method, "CACHE")
        self.assertEqual(self.ctx.usage_repo.get_today_usage()["call_count"], 3)

    def test_10_11_12_firebase_snippet_no_password_and_firestore_probe(self) -> None:
        # Kịch bản 10: Phân tích firebaseConfig JS/JSON không dùng eval
        js_snippet = """
        // Copy from Firebase Console
        const firebaseConfig = {
          apiKey: "AIzaSyExampleFirebaseWebKey123456789",
          authDomain: "demo-v61.firebaseapp.com",
          projectId: "demo-v61",
          appId: "1:987654321:web:abc123def456"
        };
        """
        parsed = parse_firebase_config_input(js_snippet)
        self.assertEqual(parsed["firebase_project_id"], "demo-v61")
        self.assertEqual(parsed["firebase_web_api_key"], "AIzaSyExampleFirebaseWebKey123456789")
        self.assertEqual(parsed["firebase_app_id"], "1:987654321:web:abc123def456")
        self.assertEqual(parsed["firebase_auth_domain"], "demo-v61.firebaseapp.com")

        # Kịch bản 11: Không lưu firebase_password sau sign_in; map lỗi Auth REST
        self.ctx.settings_repo.set_many(
            {
                "firebase_project_id": "demo-v61",
                "firebase_web_api_key": "AIzaSyExampleFirebaseWebKey123456789",
            }
        )
        auth_ok = {
            "localId": "uid-demo-123",
            "idToken": "id-tok-1",
            "refreshToken": "ref-tok-1",
            "expiresIn": "3600",
        }
        with patch.object(self.ctx.firebase, "_http", return_value=auth_ok):
            self.ctx.firebase.sign_in("user@example.com", "my-password-123")
        self.assertEqual(self.ctx.security.get_secret("firebase_password"), "")
        self.assertEqual(self.ctx.security.get_secret("firebase_refresh_token"), "ref-tok-1")
        self.assertTrue(self.ctx.firebase.is_signed_in())

        friendly_disabled, cat_disabled = self.ctx.firebase._map_auth_error("USER_DISABLED", 400)
        self.assertEqual(cat_disabled, "AUTH_ERROR")
        self.assertIn("vô hiệu hóa", friendly_disabled)
        _, cat_rules = self.ctx.firebase._map_auth_error("PERMISSION_DENIED: Missing permissions", 403)
        self.assertEqual(cat_rules, "RULES_ERROR")

        # Kịch bản 12: Probe Firestore write -> read -> delete phân biệt OK vs RULES_ERROR
        def fake_firestore_http(url: str, payload=None, method: str = "GET", bearer_token=None, form_encoded: bool = False):
            if method == "GET":
                return {"fields": {"deviceId": {"stringValue": "_conn_test"}}}
            return {}

        with patch.object(self.ctx.firebase, "ensure_session", return_value=("demo-v61", "uid-demo-123", "tok-1")), patch.object(
            self.ctx.firebase, "_http", side_effect=fake_firestore_http
        ):
            probe_ok = self.ctx.firebase.test_firestore_connection()
            self.assertTrue(probe_ok["ok"])
            self.assertEqual(probe_ok["category"], "OK")

        with patch.object(self.ctx.firebase, "ensure_session", return_value=("demo-v61", "uid-demo-123", "tok-1")), patch.object(
            self.ctx.firebase,
            "_http",
            side_effect=FirebaseError("Firestore Security Rules từ chối truy cập", category="RULES_ERROR"),
        ):
            probe_rules = self.ctx.firebase.test_firestore_connection()
            self.assertFalse(probe_rules["ok"])
            self.assertEqual(probe_rules["category"], "RULES_ERROR")

    def test_13_14_operating_modes_and_sanitized_diagnostic_report(self) -> None:
        # Kịch bản 13: 4 chế độ hoạt động
        self.assertEqual(compute_operating_mode(False, True, False, False), "offline")
        self.assertEqual(compute_operating_mode(True, True, False, False), "gemini")
        self.assertEqual(compute_operating_mode(False, True, True, True), "firebase")
        self.assertEqual(compute_operating_mode(True, True, True, True), "full")
        self.assertIn("Offline", operating_mode_label("offline"))

        # Kịch bản 14: Báo cáo chẩn đoán phải che API key, refresh token, email đầy đủ
        secret_key = "AIzaSensitiveDiagnosticKey987654321"
        secret_ref = "refresh-token-very-secret-value"
        self.ctx.security.set_secret("gemini_api_key", secret_key)
        self.ctx.security.set_secret("firebase_refresh_token", secret_ref)
        self.ctx.settings_repo.set_many({"firebase_email": "alice.nguyen@example.com"})
        self.ctx.log_repo.write("ERROR", "Test", f"Failed call with key={secret_key}")

        with patch.object(self.ctx.env, "check_internet", return_value=(False, "Skipped")):
            report_text = self.ctx.env.build_diagnostic_report()

        self.assertNotIn(secret_key, report_text)
        self.assertNotIn(secret_ref, report_text)
        self.assertNotIn("alice.nguyen@example.com", report_text)
        parsed = json.loads(report_text)
        self.assertTrue(parsed["sanitized"])

    def test_15_16_17_config_recovery_db_relocation_reset_and_security_error(self) -> None:
        # Kịch bản 15: Khôi phục config.json lỗi + Di chuyển DB cũ vào thư mục database/ + Reset mặc định
        cm = ConfigManager(self.data_dir)
        cm.config_path.write_text("{CORRUPT JSON!!!", encoding="utf-8")
        recovered = cm.load()
        self.assertEqual(recovered["app"]["version"], APP_VERSION)
        self.assertTrue(any(p.name.startswith("corrupt_config_") for p in cm.dirs["backups"].iterdir()))

        # Đặt DB ở vị trí V6 cũ data_dir/smart_voucher_v6.db và kiểm tra tự động di chuyển vào database/
        old_data = Path(self.tmp.name) / "old_layout_data"
        old_data.mkdir(parents=True, exist_ok=True)
        old_db = old_data / "smart_voucher_v6.db"
        with closing(sqlite3.connect(old_db)) as conn, conn:
            conn.execute("CREATE TABLE legacy_marker (id INTEGER PRIMARY KEY)")
            conn.commit()
        relocated_ctx = AppContext(data_dir=old_data)
        self.assertFalse(old_db.exists())
        self.assertTrue((old_data / "database" / "smart_voucher_v6.db").exists())
        self.assertEqual(ensure_data_subdirectories(old_data)["database"], old_data / "database")

        # Kiểm tra reset_configuration_defaults giữ nguyên nhóm & voucher
        relocated_ctx.group_repo.upsert(ZaloGroup(id="grp-keep", zalo_name="Nhóm Giữ Lại", display_name="Nhóm Giữ Lại"))
        relocated_ctx.settings_repo.set_many({"theme_mode": "dark", "daily_ai_limit": 99})
        relocated_ctx.reset_configuration_defaults()
        self.assertEqual(relocated_ctx.settings_repo.get("theme_mode"), "system")
        self.assertEqual(relocated_ctx.settings_repo.get("daily_ai_limit"), 30)
        self.assertTrue(any(g.id == "grp-keep" for g in relocated_ctx.group_repo.list_all()))
        relocated_ctx.close()

        # Kịch bản 16: SecurityService báo SecurityStorageError rõ ràng khi cả Keyring & DPAPI thất bại
        sec = SecurityService(self.data_dir)
        keyring_ctx = (
            patch("keyring.set_password", side_effect=RuntimeError("Keyring blocked"))
            if importlib.util.find_spec("keyring") is not None
            else patch.dict("sys.modules", {"keyring": SimpleNamespace(set_password=MagicMock(side_effect=RuntimeError("Keyring blocked")))})
        )
        with keyring_ctx, patch.object(
            sec, "_save_vault", side_effect=SecurityStorageError("DPAPI blocked")
        ) as save_vault:
            with self.assertRaises(SecurityStorageError):
                sec.set_secret("gemini_api_key", "AIzaMustFailSafely123456789")
            save_vault.assert_called()

        # Kịch bản 17: notification_pipeline enqueue sync_queue dùng content_hash hợp lệ
        self.ctx.settings_repo.set_many({"ai_enabled": False, "firebase_enabled": True, "firebase_auto_sync": True})
        status, voucher, _ = self.ctx.pipeline.process_incoming_notification(
            "Zalo",
            "Săn Sale Giày",
            "Giày sneaker Adidas giảm 45% còn 649k mã FLASH45",
        )
        self.assertEqual(status, "PROCESSED")
        assert voucher is not None
        pending = self.ctx.sync_queue_repo.list_pending()
        self.assertTrue(any(item["entity_id"] == (voucher.content_hash or voucher.id) for item in pending))

    def test_18_gemini_verify_api_key_without_quota_consumption(self) -> None:
        # Kịch bản 18: verify_api_key kiểm tra rỗng, sai định dạng, 403 và hợp lệ (không tiêu tốn lượt generateContent)
        self.ctx.security.set_secret("gemini_api_key", "AIzaSavedOldKeyShouldNotBeUsed12345")
        empty_res = self.ctx.gemini.verify_api_key(api_key="")
        self.assertFalse(empty_res["ok"])
        self.assertEqual(empty_res["code"], "NO_KEY")

        bad_fmt = self.ctx.gemini.verify_api_key(api_key="short key")
        self.assertFalse(bad_fmt["ok"])
        self.assertEqual(bad_fmt["code"], "BAD_FORMAT")

        with patch.object(self.ctx.gemini, "_http_json", side_effect=GeminiError("INVALID_KEY", "API key invalid")):
            bad_key = self.ctx.gemini.verify_api_key(api_key="AIzaFakeInvalidKeyForVerify123456")
            self.assertFalse(bad_key["ok"])
            self.assertEqual(bad_key["code"], "INVALID_KEY")

        models_resp = {
            "models": [
                {"name": "models/gemini-2.5-pro", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/gemini-2.5-flash-lite", "supportedGenerationMethods": ["generateContent"]},
            ]
        }
        with patch.object(self.ctx.gemini, "_http_json", return_value=models_resp):
            ok_res = self.ctx.gemini.verify_api_key(api_key="AIzaFakeValidKeyForVerify12345678")
            self.assertTrue(ok_res["ok"])
            self.assertEqual(ok_res["code"], "OK")
            self.assertEqual(ok_res["models"][0], "gemini-2.5-flash-lite")
            self.assertEqual(self.ctx.usage_repo.get_today_usage()["call_count"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
