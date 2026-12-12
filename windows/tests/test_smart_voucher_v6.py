"""Bộ kiểm thử Unit Test và Integration Test cho Smart Voucher AI V6 (Windows Core Engine)."""

from __future__ import annotations

import json
import logging
import sqlite3
from contextlib import closing
import sys
import tempfile
import unittest
import urllib.error
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

WINDOWS_DIR = Path(__file__).resolve().parents[1]
if str(WINDOWS_DIR) not in sys.path:
    sys.path.insert(0, str(WINDOWS_DIR))

from app.models.entities import ShoppingPreference, ZaloGroup
from app.services.app_context import AppContext
from app.services.gemini_service import GeminiError
from app.utils.text_utils import (
    extract_discount_percent,
    extract_prices,
    extract_urls,
    extract_voucher_codes,
    norm_vi,
    parse_natural_preference,
    redact_pii,
)


class SmartVoucherV6Tests(unittest.TestCase):
    def setUp(self) -> None:
        # Không khởi chạy Windows Toast thật trong bộ kiểm thử lõi.
        for target in ("dispatch_windows_toast", "_dispatch_windows_alert_toast"):
            mock_toast = patch(f"app.services.app_context.{target}")
            mock_toast.start()
            self.addCleanup(mock_toast.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmp.name) / "data"
        self.ctx = AppContext(data_dir=self.data_dir)
        # Thêm 1 nhóm mẫu đang theo dõi
        self.group = self.ctx.group_repo.upsert(
            ZaloGroup(
                id="grp-test-1",
                zalo_name="Săn Sale Đồ Thể Thao",
                display_name="Săn Sale Đồ Thể Thao",
                enabled=True,
                use_global_preferences=True,
                exclude_keywords=["hàng giả", "rep 1:1"],
            )
        )
        # Thêm nhu cầu mẫu bằng ngôn ngữ tự nhiên
        prefs = parse_natural_preference(
            "Tôi muốn mua giày sneaker nam dưới 1 triệu đồng, dầu gội Clear dưới 150 nghìn đồng và áo thun nam giảm giá từ 30% trở lên."
        )
        for p in prefs:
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

    def test_01_group_recognition_and_untracked_group(self) -> None:
        # Nhóm được theo dõi
        matched = self.ctx.group_repo.match_group_from_title("Săn Sale Đồ Thể Thao: Admin", "Săn Sale Đồ Thể Thao: Admin")
        self.assertIsNotNone(matched)
        self.assertEqual(matched.id, "grp-test-1")

        # Nhóm không được theo dõi phải bị bỏ qua và ghi vào discovered_groups
        status, voucher, _ = self.ctx.pipeline.process_incoming_notification(
            source_app="Zalo",
            title="Nhóm Gia Đình",
            content="Giày sneaker giảm 50% còn 500k",
        )
        self.assertEqual(status, "IGNORED_UNTRACKED")
        self.assertIsNone(voucher)
        discovered = [d["zalo_name"] for d in self.ctx.group_repo.list_discovered_groups()]
        self.assertIn("Nhóm Gia Đình", discovered)

    def test_rc2_multiple_groups_and_filtered_logs(self):
        second = self.ctx.group_repo.upsert(ZaloGroup(id="grp-second", zalo_name="Săn Sale Đồ Thể Thao VIP", display_name="VIP", enabled=True))
        self.assertEqual(len(self.ctx.group_repo.list_all()), 2)
        self.assertEqual(self.ctx.group_repo.match_group_from_title("Săn Sale Đồ Thể Thao VIP: Admin", "").id, second.id)
        self.ctx.pipeline.process_incoming_notification(source_app="Zalo", title="Nhóm khác", content="Tin thử")
        self.assertEqual(len(self.ctx.notif_repo.list_recent(status_filter="ignored")), 1)
        self.assertEqual(len(self.ctx.notif_repo.list_recent(status_filter="processed")), 0)

    def test_02_product_price_code_discount_and_url_extraction(self) -> None:
        msg = "Giày sneaker Adidas giảm 42% giá gốc 1.200.000đ chỉ còn 699k mã SHOE50 https://shopee.vn/giay-adidas"
        self.assertEqual(extract_prices(msg), [1200000, 699000])
        self.assertEqual(extract_discount_percent(msg), 42)
        self.assertIn("SHOE50", extract_voucher_codes(msg))
        self.assertEqual(extract_urls(msg), ["https://shopee.vn/giay-adidas"])

    def test_03_vietnamese_no_diacritics_and_synonyms(self) -> None:
        # Tin nhắn tiếng Việt không dấu dùng từ đồng nghĩa ("chăm sóc tóc", "dầu gội", "sneaker")
        self.ctx.settings_repo.set_many({"ai_enabled": False})
        status, voucher, res = self.ctx.pipeline.process_incoming_notification(
            source_app="Zalo",
            title="Săn Sale Đồ Thể Thao",
            content="Flash sale dau goi Clear bac ha 630ml chi con 129k giam 35% ma CLEAR129 https://lazada.vn/clear",
        )
        self.assertEqual(status, "PROCESSED")
        self.assertIsNotNone(voucher)
        assert voucher is not None
        self.assertEqual(voucher.sale_price, 129000)
        self.assertEqual(voucher.voucher_code, "CLEAR129")
        self.assertEqual(voucher.platform, "Lazada")
        self.assertTrue(res.is_relevant)

    def test_04_duplicate_notification_suppression(self) -> None:
        self.ctx.settings_repo.set_many({"ai_enabled": False})
        msg = "Áo thun nam Coolmate giảm 40% còn 149k mã TEE40"
        s1, v1, _ = self.ctx.pipeline.process_incoming_notification("Zalo", "Săn Sale Đồ Thể Thao", msg)
        s2, v2, _ = self.ctx.pipeline.process_incoming_notification("Zalo", "Săn Sale Đồ Thể Thao", msg)
        self.assertEqual(s1, "PROCESSED")
        self.assertIsNotNone(v1)
        self.assertEqual(s2, "IGNORED_DUPLICATE")
        self.assertIsNone(v2)

    def test_05_exclude_keywords_block_match(self) -> None:
        self.ctx.settings_repo.set_many({"ai_enabled": False})
        status, voucher, res = self.ctx.pipeline.process_incoming_notification(
            source_app="Zalo",
            title="Săn Sale Đồ Thể Thao",
            content="Giày sneaker rep 1:1 giảm 50% chỉ còn 499k mã FAKE50",
        )
        self.assertEqual(status, "IGNORED_NO_MATCH")
        self.assertIsNone(voucher)
        self.assertFalse(res.is_relevant)

    def test_06_gemini_invalid_json_quota_key_network_fallback(self) -> None:
        self.ctx.settings_repo.set_many({"ai_enabled": True, "daily_ai_limit": 5, "ai_enrich_matches": True})
        self.ctx.security.set_secret("gemini_api_key", "fake-test-key-123456")

        # 1) V6.1 cộng lượt gọi TRƯỚC khi gửi request HTTP để chống race condition -> JSON sai vẫn fallback Offline
        with patch.object(self.ctx.gemini, "_http_json", return_value={"candidates": [{"content": {"parts": [{"text": "NOT JSON"}]}}]}):
            status, voucher, res = self.ctx.pipeline.process_incoming_notification(
                "Zalo",
                "Săn Sale Đồ Thể Thao",
                "Giày sneaker Nike giảm 40% còn 850k mã NIKE40",
            )
            self.assertEqual(status, "PROCESSED")
            self.assertIn("OFFLINE_FALLBACK", res.analysis_method)
            self.assertEqual(self.ctx.usage_repo.get_today_usage()["call_count"], 1)

        # 2) Gemini lỗi 429 hoặc API Key không hợp lệ -> Fallback Offline
        with patch.object(self.ctx.gemini, "_http_json", side_effect=GeminiError("RATE_LIMIT", "HTTP 429")):
            status, voucher, res = self.ctx.pipeline.process_incoming_notification(
                "Zalo",
                "Săn Sale Đồ Thể Thao",
                "Áo thun nam Uniqlo giảm 35% còn 199k mã UNI35",
            )
            self.assertEqual(status, "PROCESSED")
            self.assertIn("RATE_LIMIT", res.analysis_method)
            self.assertEqual(self.ctx.usage_repo.get_today_usage()["call_count"], 2)

        # Đặt lại cooldown sau khi kiểm thử 429 để kiểm tra luồng JSON hợp lệ & cache
        self.ctx.gemini._cooldown_until = 0.0

        # 3) Gemini trả JSON hợp lệ -> Cache và cache hit KHÔNG tốn thêm lượt
        valid_ai_payload = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": json.dumps(
                                    {
                                        "isRelevant": True,
                                        "isVoucher": True,
                                        "confidence": 0.96,
                                        "productName": "Giày sneaker nam Adidas",
                                        "category": "Giày dép",
                                        "brand": "Adidas",
                                        "originalPrice": 1200000,
                                        "salePrice": 699000,
                                        "discountPercent": 42,
                                        "voucherCode": "SHOE50",
                                        "platform": "Shopee",
                                        "expiryDate": None,
                                        "productUrl": None,
                                        "priority": "HIGH",
                                        "reason": "Phù hợp nhu cầu giày sneaker dưới 1 triệu.",
                                    }
                                )
                            }
                        ]
                    }
                }
            ]
        }
        msg_ai = "Adidas sneaker đang sale lớn 699k từ 1.2tr mã SHOE50"
        with patch.object(self.ctx.gemini, "_http_json", return_value=valid_ai_payload) as mock_http:
            s1, v1, _ = self.ctx.pipeline.process_incoming_notification("Zalo", "Săn Sale Đồ Thể Thao", msg_ai)
            self.assertEqual(s1, "PROCESSED")
            self.assertEqual(v1.analysis_method, "AI")
            self.assertEqual(self.ctx.usage_repo.get_today_usage()["call_count"], 3)

            # Gọi trực tiếp lần 2 với cùng nội dung và cùng nhu cầu -> phải trúng cache, không gọi HTTP thêm
            needs_str = self.ctx.pipeline._build_needs_summary(self.group, self.ctx.pref_repo.list_for_group(self.group.id))
            res2 = self.ctx.gemini.analyze_message(msg_ai, needs_str, self.ctx.offline_filter.analyze(msg_ai, self.group, [])[0])
            self.assertEqual(res2.analysis_method, "CACHE")
            self.assertEqual(mock_http.call_count, 1)
            self.assertEqual(self.ctx.usage_repo.get_today_usage()["call_count"], 3)

    def test_07_firebase_offline_queue_and_retry_when_online(self) -> None:
        self.ctx.settings_repo.set_many(
            {
                "ai_enabled": False,
                "firebase_enabled": True,
                "firebase_auto_sync": True,
                "firebase_project_id": "demo-project",
                "firebase_web_api_key": "demo-web-key",
                "firebase_email": "user@example.com",
            }
        )
        self.ctx.security.set_secret("firebase_password", "demo-pass-123")
        status, voucher, _ = self.ctx.pipeline.process_incoming_notification(
            "Zalo",
            "Săn Sale Đồ Thể Thao",
            "Dầu gội Clear nam 900g giảm 35% còn 139k mã CLEAR900",
        )
        self.assertEqual(status, "PROCESSED")
        self.assertEqual(self.ctx.sync_queue_repo.pending_count(), 1)

        # Giả lập mất mạng khi flush queue -> mục vẫn ở lại hàng đợi với attempts=1
        with patch.object(self.ctx.firebase, "ensure_session", side_effect=urllib.error.URLError("offline")):
            with self.assertRaises(urllib.error.URLError):
                self.ctx.firebase.flush_sync_queue()
        self.assertEqual(self.ctx.sync_queue_repo.pending_count(), 1)

        # Có mạng trở lại -> đồng bộ thành công và xóa khỏi hàng đợi
        with patch.object(self.ctx.firebase, "ensure_session", return_value=("demo-project", "uid-1", "tok-1")), patch.object(
            self.ctx.firebase, "_upsert_doc"
        ) as mock_upsert:
            ok, fail = self.ctx.firebase.flush_sync_queue()
            self.assertEqual((ok, fail), (1, 0))
            self.assertEqual(mock_upsert.call_count, 1)
        self.assertEqual(self.ctx.sync_queue_repo.pending_count(), 0)

    def test_08_pii_redaction_and_secret_masking(self) -> None:
        raw = "Liên hệ 0912345678 hoặc test.user@gmail.com để nhận mã GIAM50"
        redacted = redact_pii(raw)
        self.assertNotIn("0912345678", redacted)
        self.assertNotIn("test.user@gmail.com", redacted)
        self.assertIn("GIAM50", redacted)

        # Đảm bảo mật khẩu và API key không nằm trong file settings hay backup JSON
        self.ctx.security.set_secret("gemini_api_key", "AIzaSecretTestKey12345")
        backup_path = Path(self.tmp.name) / "backup.json"
        self.ctx.db.export_backup_json(backup_path)
        self.assertNotIn("AIzaSecretTestKey12345", backup_path.read_text(encoding="utf-8"))

    def test_09_v5_migration_preserves_user_data(self) -> None:
        legacy_dir = Path(self.tmp.name) / "legacy_v5"
        legacy_dir.mkdir()
        (legacy_dir / "config.json").write_text(
            json.dumps(
                {
                    "needs": "Giày chạy bộ dưới 1 triệu",
                    "keywords": ["giày", "sneaker"],
                    "api_key": "legacy-secret-key",
                    "model": "gemini-2.5-flash-lite",
                    "daily_limit": 25,
                    "groups": [{"name": "Nhóm V5 Cũ", "needs": "", "enabled": True}],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        with closing(sqlite3.connect(legacy_dir / "history.db")) as hdb, hdb:
            hdb.execute("CREATE TABLE deals (id TEXT PRIMARY KEY, time REAL, message TEXT, result TEXT)")
            hdb.execute(
                "INSERT INTO deals VALUES ('d1', 1700000000, 'Nhóm V5 Cũ | Giày sneaker 799k', '{\"match\":true,\"product\":\"Giày sneaker\",\"voucher\":\"RUN20\"}')"
            )
        with closing(sqlite3.connect(legacy_dir / "quota.db")) as qdb, qdb:
            qdb.execute("CREATE TABLE quota (day TEXT PRIMARY KEY, n INTEGER)")
            qdb.execute("INSERT INTO quota VALUES ('2026-12-10', 7)")

        migrated_ctx = AppContext(data_dir=Path(self.tmp.name) / "migrated_v6", legacy_dir=legacy_dir)
        self.assertEqual(migrated_ctx.security.get_secret("gemini_api_key"), "legacy-secret-key")
        groups = [g.zalo_name for g in migrated_ctx.group_repo.list_all()]
        self.assertIn("Nhóm V5 Cũ", groups)
        vouchers = migrated_ctx.voucher_repo.query(limit=20)
        self.assertTrue(any(v.voucher_code == "RUN20" for v in vouchers))

    def test_10_ocr_mock_image_pipeline(self) -> None:
        from app.services.ocr_service import OcrService

        # Kiểm thử luồng OCR bằng dữ liệu mẫu giả lập kết quả pytesseract
        with patch.object(OcrService, "extract_from_file", return_value="Áo khoác nam Routine giảm 45% còn 329k mã KHOAC45"):
            extracted = OcrService.extract_from_file(Path("sample_voucher.png"))
        self.ctx.settings_repo.set_many({"ai_enabled": False})
        status, voucher, _ = self.ctx.pipeline.process_incoming_notification(
            source_app="OCR-Manual",
            title="Ảnh OCR",
            content=extracted,
            bypass_group_check=True,
        )
        self.assertEqual(status, "PROCESSED")
        self.assertIsNotNone(voucher)
        assert voucher is not None
        self.assertEqual(voucher.voucher_code, "KHOAC45")
        self.assertEqual(voucher.sale_price, 329000)

    def test_11_voucher_code_ending_with_k_and_gemini_cooldown(self) -> None:
        # Mã NIKE45K không được tách nhầm thành giá 45.000đ
        msg = "Giày sneaker Nike giảm 40% còn 850k mã NIKE45K"
        self.assertEqual(extract_prices(msg), [850000])
        self.assertIn("NIKE45K", extract_voucher_codes(msg))

        # Lỗi 429 kích hoạt cooldown 60s để không spam Gemini Free Tier
        self.ctx.settings_repo.set_many({"ai_enabled": True, "daily_ai_limit": 10, "ai_enrich_matches": True})
        self.ctx.security.set_secret("gemini_api_key", "fake-test-key-123456")
        with patch.object(self.ctx.gemini, "_http_json", side_effect=GeminiError("RATE_LIMIT", "HTTP 429")) as mock_http:
            _, _, r1 = self.ctx.pipeline.process_incoming_notification(
                "Zalo", "Săn Sale Đồ Thể Thao", "Áo thun nam Adidas 199k mã TEE199K"
            )
            _, _, r2 = self.ctx.pipeline.process_incoming_notification(
                "Zalo", "Săn Sale Đồ Thể Thao", "Áo thun nam Puma 219k mã PUMA219K"
            )
            self.assertIn("RATE_LIMIT", r1.analysis_method)
            self.assertEqual(r2.analysis_method, "OFFLINE_COOLDOWN")
            self.assertEqual(mock_http.call_count, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
