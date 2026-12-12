"""Bộ kiểm thử toàn diện Smart Voucher AI V7.0 – Full Edition."""

from __future__ import annotations

import hashlib
import io
import json
import logging
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

WINDOWS_DIR = Path(__file__).resolve().parents[1]
if str(WINDOWS_DIR) not in sys.path:
    sys.path.insert(0, str(WINDOWS_DIR))

from app.database.db_manager import BACKUP_TABLE_ORDER, DatabaseManager, SCHEMA_VERSION
from app.models.entities import (
    BudgetEntry,
    ReminderItem,
    ShoppingPreference,
    VoucherItem,
    WishlistItem,
    ZaloGroup,
    utc_now_iso,
)
from app.services.app_context import AppContext
from app.services.price_tracker_service import canonicalize_product, extract_variant_size
from app.services.reminder_service import LEAD_MINUTE_PRESETS
from app.services.update_manager_service import is_newer_version, parse_semver


class _DummyHttpResp(io.BytesIO):
    def __enter__(self) -> "_DummyHttpResp":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


class SmartVoucherV7FullEditionTests(unittest.TestCase):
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
                id="grp-v7-1",
                zalo_name="Săn Sale Chính Hãng",
                display_name="Săn Sale Chính Hãng",
                enabled=True,
                use_global_preferences=True,
            )
        )
        self.ctx.pref_repo.upsert(
            ShoppingPreference(
                id="pref-v7-shoe",
                name="Giày Adidas / Nike dưới 1.5tr",
                natural_text="Giày sneaker Adidas Nike dưới 1.5 triệu",
                product_name="Giày sneaker",
                category="Giày dép",
                max_price=1_500_000,
                required_keywords=["giay", "sneaker", "adidas", "nike"],
                enabled=True,
            )
        )
        self.ctx.pref_repo.upsert(
            ShoppingPreference(
                id="pref-v7-shampoo",
                name="Dầu gội Clear",
                natural_text="Dầu gội Clear dưới 250k",
                product_name="Dầu gội Clear",
                category="Chăm sóc tóc",
                brand="Clear",
                max_price=250_000,
                required_keywords=["clear", "dau goi"],
                enabled=True,
            )
        )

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


    def test_01_v6_to_v7_migration_creates_backup_and_preserves_data(self) -> None:
        v6_dir = Path(self.tmp.name) / "v6_upgrade"
        db_file = v6_dir / "database" / "smart_voucher_v6.db"
        db_file.parent.mkdir(parents=True, exist_ok=True)
        now = utc_now_iso()

        # Tạo CSDL giả lập schema V6 (user_version = 6) trước khi nâng cấp
        conn = sqlite3.connect(db_file)
        conn.executescript(
            """
            CREATE TABLE groups (
                id TEXT PRIMARY KEY, zalo_name TEXT NOT NULL UNIQUE, display_name TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1, use_global_preferences INTEGER NOT NULL DEFAULT 1,
                custom_needs TEXT NOT NULL DEFAULT '', priority_keywords TEXT NOT NULL DEFAULT '[]',
                exclude_keywords TEXT NOT NULL DEFAULT '[]', categories TEXT NOT NULL DEFAULT '[]',
                min_price INTEGER, max_price INTEGER, min_discount_percent INTEGER,
                priority_level TEXT NOT NULL DEFAULT 'MEDIUM', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            CREATE TABLE vouchers (
                id TEXT PRIMARY KEY, product_name TEXT NOT NULL, category TEXT NOT NULL DEFAULT 'Khác',
                brand TEXT, original_price INTEGER, sale_price INTEGER, discount_percent INTEGER,
                voucher_code TEXT, platform TEXT, product_url TEXT, received_at TEXT NOT NULL,
                expiry_date TEXT, source_group_id TEXT NOT NULL DEFAULT '', source_group_name TEXT NOT NULL DEFAULT '',
                match_score REAL NOT NULL DEFAULT 0.0, analysis_method TEXT NOT NULL DEFAULT 'OFFLINE',
                confidence REAL NOT NULL DEFAULT 0.0, reason TEXT NOT NULL DEFAULT '',
                raw_message TEXT NOT NULL DEFAULT '', content_hash TEXT NOT NULL UNIQUE, updated_at TEXT NOT NULL
            );
            CREATE TABLE favorites (voucher_id TEXT PRIMARY KEY, created_at TEXT NOT NULL);
            """
        )
        conn.execute(
            "INSERT INTO groups VALUES ('g-old', 'Nhóm V6 Cũ', 'Nhóm V6 Cũ', 1, 1, '', '[]', '[]', '[]', NULL, NULL, NULL, 'HIGH', ?, ?)",
            (now, now),
        )
        conn.execute(
            "INSERT INTO vouchers VALUES ('v-old', 'Dầu gội Clear Men 630g', 'Chăm sóc tóc', 'Clear', 210000, 129000, 39, 'CLR630', 'Shopee', 'https://shopee.vn/clear', ?, NULL, 'g-old', 'Nhóm V6 Cũ', 0.9, 'OFFLINE', 0.9, 'V6', 'Clear Men 630g 129k', 'hash-v6-1', ?)",
            (now, now),
        )
        conn.execute("INSERT INTO favorites VALUES ('v-old', ?)", (now,))
        conn.execute("PRAGMA user_version = 6")
        conn.commit()
        conn.close()

        upgraded = AppContext(data_dir=v6_dir)
        with upgraded.db.connection() as c:
            ver = int(c.execute("PRAGMA user_version").fetchone()[0])
            self.assertEqual(ver, SCHEMA_VERSION)
            tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        for expected_tbl in ("price_history", "wishlist_items", "reminders", "ai_learning_events", "budgets", "tombstones", "security_scans"):
            self.assertIn(expected_tbl, tables)

        backups = list((v6_dir / "backups").glob("pre_migration_v6_to_v7_*.db"))
        self.assertTrue(len(backups) >= 1)
        self.assertTrue(any(g.id == "g-old" for g in upgraded.group_repo.list_all()))
        kept_vouchers = upgraded.voucher_repo.query()
        self.assertEqual(len(kept_vouchers), 1)
        self.assertTrue(kept_vouchers[0].is_favorite)

    def test_02_price_tracker_canonicalization_variants_platform_and_alerts(self) -> None:
        k1, b1, var1 = canonicalize_product("Flash sale Dầu gội Clear Men Bạc Hà 630g chỉ còn 119k", None)
        k2, b2, var2 = canonicalize_product("Dầu gội Clear Men Bạc Hà 900ml mã CLR90", None)
        self.assertEqual(b1, "Clear")
        self.assertEqual(b2, "Clear")
        self.assertEqual(var1, "630g")
        self.assertEqual(var2, "900ml")
        self.assertNotEqual(k1, k2)
        self.assertEqual(extract_variant_size("Giày Adidas Runfalcon size 42"), "size42")

        # Thêm wishlist với giá mục tiêu để kiểm tra khớp tự động qua pipeline
        self.ctx.wishlist_repo.upsert(
            WishlistItem(
                id="wish-1",
                name="Giày Adidas Runfalcon",
                brand="Adidas",
                category="Giày dép",
                keywords=["adidas", "runfalcon"],
                target_price=700_000,
                max_budget=950_000,
            )
        )
        self.ctx.settings_repo.set_many({"ai_enabled": False, "price_drop_alert_percent": 10})

        alerts_captured: list[tuple[str, str]] = []
        self.ctx.pipeline.alert_callback = lambda title, body: alerts_captured.append((title, body))

        s1, v1, _ = self.ctx.pipeline.process_incoming_notification(
            "Zalo", "Săn Sale Chính Hãng", "Giày sneaker Adidas Runfalcon giảm 20% còn 890k mã RUN890 https://shopee.vn/run1"
        )
        self.assertEqual(s1, "PROCESSED")
        self.assertIsNotNone(v1)

        s2, v2, _ = self.ctx.pipeline.process_incoming_notification(
            "Zalo", "Săn Sale Chính Hãng", "Giày sneaker Adidas Runfalcon giảm 45% còn 649k mã RUN649 https://lazada.vn/run2"
        )
        self.assertEqual(s2, "PROCESSED")
        self.assertIsNotNone(v2)

        assert v1 is not None and v2 is not None
        ckey, _, _ = canonicalize_product(v1.product_name, v1.brand)
        analysis = self.ctx.price_tracker.analyze_product(ckey)
        self.assertEqual(analysis["samples"], 2)
        self.assertEqual(analysis["min_price"], 649_000)
        self.assertEqual(analysis["max_price"], 890_000)
        self.assertEqual(analysis["avg_price"], 769_500)
        self.assertEqual(analysis["platform_comparison"][0]["platform"], "Lazada")
        self.assertTrue(any("thấp kỷ lục" in body.lower() or "mục tiêu" in body.lower() for _, body in alerts_captured))

    def test_03_wishlist_and_monthly_budget_overspend(self) -> None:
        ym = self.ctx.budget_repo.current_period()
        self.ctx.budget_repo.upsert(
            BudgetEntry(id="bdg-shoe", category="Giày dép", monthly_limit=1_000_000, spent_amount=0, period_ym=ym)
        )
        v = VoucherItem(
            id="v-buy-1",
            product_name="Giày sneaker Nike Air Zoom",
            category="Giày dép",
            brand="Nike",
            original_price=2_000_000,
            sale_price=1_150_000,
            discount_percent=42,
            voucher_code="NIKE42",
            platform="Shopee",
            product_url="https://shopee.vn/nike",
            received_at=utc_now_iso(),
            expiry_date=None,
            source_group_id=self.group.id,
            source_group_name=self.group.display_name,
            match_score=0.9,
            analysis_method="OFFLINE",
            confidence=0.9,
            reason="Test",
            raw_message="Giày Nike 1tr150",
            content_hash="hash-buy-1",
        )
        self.ctx.voucher_repo.save(v)
        self.ctx.ai_learning.record_feedback(v, "PURCHASED")
        budgets = self.ctx.budget_repo.list_by_period(ym)
        self.assertEqual(len(budgets), 1)
        self.assertEqual(budgets[0].spent_amount, 1_150_000)
        self.assertGreater(budgets[0].spent_amount, budgets[0].monthly_limit)

    def test_04_reminder_scheduler_presets_dedup_restore_and_single_fire(self) -> None:
        self.assertEqual(LEAD_MINUTE_PRESETS, (5, 15, 30, 60, 1440))
        v = VoucherItem(
            id="v-rem-1",
            product_name="Dầu gội Clear Men",
            category="Chăm sóc tóc",
            brand="Clear",
            original_price=180_000,
            sale_price=119_000,
            discount_percent=34,
            voucher_code="CLR119",
            platform="Shopee",
            product_url="https://shopee.vn/clr",
            received_at="2026-12-10T10:00:00+00:00",
            expiry_date="2026-12-11T12:00:00+00:00",
            source_group_id=self.group.id,
            source_group_name=self.group.display_name,
            match_score=0.85,
            analysis_method="OFFLINE",
            confidence=0.85,
            reason="Test",
            raw_message="Clear 119k",
            content_hash="hash-rem-1",
        )
        r1 = self.ctx.reminder_service.create_from_voucher_expiry(v, lead_minutes=30, reminder_type="EXPIRY")
        r1_dup = self.ctx.reminder_service.create_from_voucher_expiry(v, lead_minutes=30, reminder_type="EXPIRY")
        self.assertEqual(r1.id, r1_dup.id)
        self.assertEqual(r1.trigger_at, "2026-12-11T11:30:00+00:00")

        # Sửa lịch nhắc
        updated = self.ctx.reminder_service.update_reminder(r1.id, "Săn Clear gấp", "2026-12-11T11:45:00+00:00", 15)
        self.assertEqual(updated.title, "Săn Clear gấp")
        self.assertEqual(updated.lead_minutes, 15)

        # Khôi phục sau restart (tạo AppContext mới trên cùng data_dir)
        restarted = AppContext(data_dir=self.data_dir)
        try:
            self.assertEqual(restarted.reminder_service.restore_pending_count(), 1)
        finally:
            restarted.close()

        # Kiểm tra kích hoạt đúng 1 lần duy nhất
        fired: list[str] = []
        restarted.reminder_service.dispatch_callback = lambda item: fired.append(item.id)
        first_poll = restarted.reminder_service.poll_due_reminders("2026-12-11T11:50:00+00:00")
        second_poll = restarted.reminder_service.poll_due_reminders("2026-12-11T11:55:00+00:00")
        self.assertEqual(len(first_poll), 1)
        self.assertEqual(len(second_poll), 0)
        self.assertEqual(fired, [r1.id])

        # Hủy lịch nhắc custom
        r2 = restarted.reminder_service.create_reminder("Flash Sale 0h", "2026-12-12T00:00:00+00:00", "SALE_START", 5)
        restarted.reminder_service.cancel_reminder(r2.id)
        self.assertTrue(restarted.reminder_repo.get_by_id(r2.id).cancelled)

    def test_05_ai_learning_personalized_ranking_toggle_and_reset(self) -> None:
        v_adidas = VoucherItem(
            id="v-l1", product_name="Giày Adidas Galaxy", category="Giày dép", brand="Adidas",
            original_price=1_400_000, sale_price=699_000, discount_percent=50, voucher_code="ADI50",
            platform="Shopee", product_url=None, received_at=utc_now_iso(), expiry_date=None,
            source_group_id=self.group.id, source_group_name=self.group.display_name,
            match_score=0.70, analysis_method="OFFLINE", confidence=0.8, reason="Khớp cơ bản",
            raw_message="Adidas 699k", content_hash="hash-l1",
        )
        v_other = VoucherItem(
            id="v-l2", product_name="Áo thun Basic", category="Quần áo", brand="Routine",
            original_price=300_000, sale_price=199_000, discount_percent=33, voucher_code="AO33",
            platform="Lazada", product_url=None, received_at=utc_now_iso(), expiry_date=None,
            source_group_id=self.group.id, source_group_name=self.group.display_name,
            match_score=0.82, analysis_method="OFFLINE", confidence=0.8, reason="Khớp cơ bản",
            raw_message="Ao thun 199k", content_hash="hash-l2",
        )
        self.ctx.voucher_repo.save(v_adidas)
        self.ctx.voucher_repo.save(v_other)

        self.ctx.ai_learning.record_feedback(v_adidas, "PURCHASED")
        self.ctx.ai_learning.record_feedback(v_other, "NOT_INTERESTED")

        recs = self.ctx.ai_learning.recommend([v_adidas, v_other])
        self.assertEqual(recs[0].voucher.id, v_adidas.id)
        self.assertTrue(any("Adidas" in r for r in recs[0].reasons))

        # Tắt cá nhân hóa -> lý do phản ánh rõ ràng chế độ không cá nhân hóa
        self.ctx.settings_repo.set_many({"ai_learning_enabled": False})
        recs_off = self.ctx.ai_learning.recommend([v_adidas, v_other])
        self.assertTrue(any("Cá nhân hóa đang tắt" in r for r in recs_off[0].reasons))

        # Xóa toàn bộ lịch sử học tập
        self.ctx.ai_learning.clear_history()
        self.assertEqual(len(self.ctx.learning_repo.list_events()), 0)

    def test_06_shopping_assistant_offline_and_gemini_quota_shared(self) -> None:
        v = VoucherItem(
            id="v-ast-1", product_name="Giày sneaker Nike Court", category="Giày dép", brand="Nike",
            original_price=1_800_000, sale_price=890_000, discount_percent=50, voucher_code="NIKE890",
            platform="Shopee", product_url="https://shopee.vn/nike-court", received_at=utc_now_iso(),
            expiry_date=None, source_group_id=self.group.id, source_group_name=self.group.display_name,
            match_score=0.92, analysis_method="OFFLINE", confidence=0.9, reason="OK",
            raw_message="Nike Court 890k mã NIKE890", content_hash="hash-ast-1",
        )
        self.ctx.voucher_repo.save(v)

        res_off = self.ctx.assistant.ask("Tìm giày Nike dưới 1 triệu trên Shopee", use_ai=False)
        self.assertEqual(res_off["mode"], "OFFLINE")
        self.assertFalse(res_off["used_ai"])
        self.assertIn("NIKE890", res_off["answer"])
        self.assertIn("890,000đ", res_off["answer"])

        # Kiểm tra Gemini mode chia sẻ daily_ai_limit & prompt anti-hallucination
        self.ctx.security.set_secret("gemini_api_key", "AIzaFakeAssistantKey1234567890abcd")
        self.ctx.settings_repo.set_many({"ai_enabled": True, "daily_ai_limit": 1})

        captured_prompt: dict[str, str] = {}

        def fake_gemini(url: str, api_key: str, payload=None, timeout: int = 20):
            captured_prompt["sys"] = payload["systemInstruction"]["parts"][0]["text"]
            captured_prompt["usr"] = payload["contents"][0]["parts"][0]["text"]
            return {"candidates": [{"content": {"parts": [{"text": "Nên chọn Giày Nike Court 890.000đ dùng mã NIKE890 trên Shopee."}]}}]}

        with patch.object(self.ctx.gemini, "_http_json", side_effect=fake_gemini):
            res_ai = self.ctx.assistant.ask("Nên chọn mã Nike nào rẻ nhất?")
            self.assertEqual(res_ai["mode"], "GEMINI")
            self.assertTrue(res_ai["used_ai"])
            self.assertIn("NIKE890", res_ai["answer"])
            self.assertIn("TUYỆT ĐỐI KHÔNG tự bịa", captured_prompt["sys"])
            self.assertIn("NIKE890", captured_prompt["usr"])
            self.assertEqual(self.ctx.usage_repo.get_today_usage()["call_count"], 1)

            # Gọi tiếp vượt giới hạn 1 lượt -> tự chuyển sang Offline
            res_limit = self.ctx.assistant.ask("Còn mã Nike nào không?")
            self.assertEqual(res_limit["mode"], "OFFLINE_LIMIT")
            self.assertFalse(res_limit["used_ai"])

    def test_07_security_scanner_url_and_phishing_matrix(self) -> None:
        safe_rep = self.ctx.security_scanner.scan_text("Deal chính hãng https://shopee.vn/product/12345", persist=False)
        self.assertEqual(safe_rep.risk_level, "LOW")
        self.assertTrue(safe_rep.allow_auto_open)

        cases = [
            ("http://shopee.vn/deal", "MEDIUM", False),
            ("https://bit.ly/3xDealHot", "MEDIUM", False),
            ("hxxp://sh0pee.vn/claim", "HIGH", False),
            ("http://192.168.1.55/login", "HIGH", False),
            ("https://xn--shope-esa.vn/voucher", "HIGH", False),
            ("https://sh0pee.vn/giamgia", "HIGH", False),
            ("https://nhanqua.tk/trung-thuong?otp=1", "HIGH", False),
            ("Chuyển khoản xác nhận và nhập mã OTP ngay https://shopee.vn/help", "HIGH", False),
        ]
        for text, min_risk, expected_auto in cases:
            rep = self.ctx.security_scanner.scan_text(text, persist=False)
            self.assertEqual(rep.allow_auto_open, expected_auto, f"Case failed: {text}")
            if min_risk == "HIGH":
                self.assertEqual(rep.risk_level, "HIGH", f"Expected HIGH for: {text}")
            else:
                self.assertIn(rep.risk_level, ("MEDIUM", "HIGH"), f"Expected >=MEDIUM for: {text}")

        # Kiểm tra pipeline lưu kết quả quét bảo mật khi nhận voucher
        self.ctx.settings_repo.set_many({"ai_enabled": False})
        st, _, _ = self.ctx.pipeline.process_incoming_notification(
            "Zalo", "Săn Sale Chính Hãng", "Giày Adidas giảm còn 750k tại https://bit.ly/adidas750 mã ADI750"
        )
        self.assertEqual(st, "PROCESSED")
        scans = self.ctx.security_scan_repo.list_recent()
        self.assertTrue(any(s["risk_level"] in ("MEDIUM", "HIGH") for s in scans))

    def test_08_update_manager_semver_and_mandatory_sha256_verification(self) -> None:
        self.assertTrue(is_newer_version("7.0.1", "7.0.0"))
        self.assertFalse(is_newer_version("7.0.0", "7.0.0"))
        self.assertGreater(parse_semver("7.1.0"), parse_semver("7.1.0-beta.1"))

        good_bytes = b"SmartVoucherAI-V7.0.1-ValidBinary"
        good_sha = hashlib.sha256(good_bytes).hexdigest()
        release_payload = {
            "tag_name": "v7.0.1",
            "name": "Smart Voucher AI V7.0.1",
            "body": f"Update notes\n{good_sha}  SmartVoucherAI_V7.0.1_Windows.exe",
            "published_at": "2026-12-12T00:00:00Z",
            "html_url": "https://github.com/VanBinh2/Doc-chat-zalo/releases/tag/v7.0.1",
            "assets": [
                {
                    "name": "SmartVoucherAI_V7.0.1_Windows.exe",
                    "browser_download_url": "https://github.com/VanBinh2/Doc-chat-zalo/releases/download/v7.0.1/SmartVoucherAI_V7.0.1_Windows.exe",
                    "digest": f"sha256:{good_sha}",
                }
            ],
        }
        info = self.ctx.update_manager.parse_release_payload(release_payload, current_version="7.0.0")
        self.assertTrue(info.has_update)
        self.assertEqual(info.expected_sha256, good_sha)

        # Trường hợp 1: SHA-256 hợp lệ -> ok=True và giữ tệp
        with patch("urllib.request.urlopen", return_value=_DummyHttpResp(good_bytes)):
            target, ok, msg = self.ctx.update_manager.download_and_verify(info)
        self.assertTrue(ok)
        self.assertIn("Xác minh SHA-256 khớp", msg)
        self.assertTrue(target.exists())

        # Trường hợp 2: Tệp bị sửa đổi (SHA-256 sai) -> xóa tệp và báo lỗi bảo mật
        with patch("urllib.request.urlopen", return_value=_DummyHttpResp(b"TAMPERED_BINARY")):
            with self.assertRaises(RuntimeError) as cm:
                self.ctx.update_manager.download_and_verify(info)
        self.assertIn("CẢNH BÁO BẢO MẬT", str(cm.exception))
        self.assertFalse(target.exists())

        # Trường hợp 3: Thiếu checksum -> từ chối xác nhận chạy tự động (ok=False)
        info_no_sha = self.ctx.update_manager.parse_release_payload(
            {
                "tag_name": "v7.0.2",
                "assets": [{"name": "SmartVoucherAI_V7.0.2_Windows.exe", "browser_download_url": "https://github.com/VanBinh2/Doc-chat-zalo/releases/download/v7.0.2/SmartVoucherAI_V7.0.2_Windows.exe"}],
            },
            current_version="7.0.0",
        )
        with patch("urllib.request.urlopen", return_value=_DummyHttpResp(good_bytes)):
            _, ok_missing, msg_missing = self.ctx.update_manager.download_and_verify(info_no_sha)
        self.assertFalse(ok_missing)
        self.assertIn("từ chối chạy tự động", msg_missing)

    def test_09_consistent_backup_restore_and_csv_json_import_export(self) -> None:
        secret_key = "AIzaSecretShouldNeverExportInBackup12345"
        self.ctx.settings_repo.set_many({"gemini_api_key": secret_key})
        v = VoucherItem(
            id="v-bk-1", product_name="Giày Adidas Gazelle", category="Giày dép", brand="Adidas",
            original_price=2_200_000, sale_price=1_100_000, discount_percent=50, voucher_code="GAZ50",
            platform="Shopee", product_url="https://shopee.vn/gaz", received_at=utc_now_iso(),
            expiry_date=None, source_group_id=self.group.id, source_group_name=self.group.display_name,
            match_score=0.95, analysis_method="OFFLINE", confidence=0.9, reason="OK",
            raw_message="Gazelle 1100k", content_hash="hash-bk-1", is_favorite=True,
        )
        self.ctx.voucher_repo.save(v)

        bk_db = Path(self.tmp.name) / "snapshot.db"
        bk_json = Path(self.tmp.name) / "backup_v7.json"
        csv_file = Path(self.tmp.name) / "vouchers.csv"
        v_json = Path(self.tmp.name) / "vouchers.json"

        self.ctx.db.backup_sqlite_consistent(bk_db)
        self.ctx.db.export_backup_json(bk_json)
        self.ctx.voucher_repo.export_csv(csv_file, [v])
        self.ctx.voucher_repo.export_json(v_json, [v])

        bk_raw = bk_json.read_text(encoding="utf-8")
        self.assertNotIn(secret_key, bk_raw)
        parsed_bk = json.loads(bk_raw)
        for tbl in BACKUP_TABLE_ORDER:
            self.assertIn(tbl, parsed_bk["tables"])

        # Khôi phục vào DB mới sạch
        new_dir = Path(self.tmp.name) / "restored_ctx"
        ctx2 = AppContext(data_dir=new_dir)
        imported_cnt = ctx2.db.import_backup_json(bk_json)
        self.assertGreaterEqual(imported_cnt, 3)
        self.assertEqual(len(ctx2.voucher_repo.query()), 1)

        # Kiểm tra schema validation từ chối dữ liệu lỗi
        bad_json = Path(self.tmp.name) / "bad_bk.json"
        bad_json.write_text('{"version": 999, "tables": {}}', encoding="utf-8")
        with self.assertRaises(ValueError):
            ctx2.db.import_backup_json(bad_json)

        # Kiểm tra restore SQLite nhất quán
        ctx3 = AppContext(data_dir=Path(self.tmp.name) / "restored_sqlite")
        ctx3.db.restore_sqlite_consistent(bk_db)
        self.assertEqual(ctx3.voucher_repo.query()[0].voucher_code, "GAZ50")

        # Kiểm tra CSV/JSON import vào kho rỗng
        ctx4 = AppContext(data_dir=Path(self.tmp.name) / "csv_import")
        self.assertEqual(ctx4.voucher_repo.import_csv(csv_file), 1)
        self.assertEqual(ctx4.voucher_repo.import_json(v_json), 1)
        ctx2.close()
        ctx3.close()
        ctx4.close()

    def test_10_two_way_tombstone_sync_prevents_resurrection_and_bounded_retry(self) -> None:
        # Thiết lập môi trường Firebase mock trên 2 thiết bị A và B cùng UID
        for c in (self.ctx,):
            c.settings_repo.set_many({
                "firebase_project_id": "demo-v7",
                "firebase_web_api_key": "AIzaDemoFirebaseKey1234567890",
                "firebase_email": "demo@example.com",
                "firebase_uid": "uid-1",
                "firebase_enabled": True,
                "firebase_auto_sync": True,
            })
        ctx_b = AppContext(data_dir=Path(self.tmp.name) / "device_b")
        ctx_b.settings_repo.set_many({
            "firebase_project_id": "demo-v7",
            "firebase_web_api_key": "AIzaDemoFirebaseKey1234567890",
            "firebase_email": "demo@example.com",
            "firebase_uid": "uid-1",
            "firebase_enabled": True,
            "firebase_auto_sync": True,
        })

        # Tạo voucher trên A và sync lên cloud giả lập
        v = VoucherItem(
            id="v-tb-1", product_name="Giày Adidas Samba", category="Giày dép", brand="Adidas",
            original_price=2_500_000, sale_price=1_250_000, discount_percent=50, voucher_code="SAMBA50",
            platform="Shopee", product_url="https://shopee.vn/samba", received_at="2026-12-10T10:00:00+00:00",
            expiry_date=None, source_group_id=self.group.id, source_group_name=self.group.display_name,
            match_score=0.9, analysis_method="OFFLINE", confidence=0.9, reason="OK",
            raw_message="Samba 1250k", content_hash="hash-samba-1",
        )
        self.ctx.voucher_repo.save(v)
        ctx_b.group_repo.upsert(self.group)
        ctx_b.voucher_repo.save(v)

        cloud_store: dict[str, dict[str, dict]] = {}

        def make_fake_http(service):
            def _fake_http(url: str, payload=None, method: str = "GET", bearer_token=None, form_encoded: bool = False):
                prefix = "https://firestore.googleapis.com/v1/projects/demo-v7/databases/(default)/documents/users/uid-1"
                rel = url.split("?")[0][len(prefix):].lstrip("/")
                parts = [p for p in rel.split("/") if p]
                if len(parts) == 0:
                    return {}
                if len(parts) == 1:
                    col = parts[0]
                    docs = [
                        {"name": f"projects/demo-v7/databases/(default)/documents/users/uid-1/{col}/{did}", "fields": d}
                        for did, d in cloud_store.get(col, {}).items()
                    ]
                    return {"documents": docs}
                col, did = parts[0], parts[1]
                if method == "PATCH":
                    cloud_store.setdefault(col, {})[did] = (payload or {}).get("fields") or {}
                    return {}
                if method == "DELETE":
                    cloud_store.setdefault(col, {}).pop(did, None)
                    return {}
                return {"fields": cloud_store.get(col, {}).get(did, {})}
            return _fake_http

        # Thiết bị A xóa voucher -> tạo tombstone + DELETE queue
        self.ctx.delete_voucher_with_sync(v)
        with patch.object(self.ctx.firebase, "ensure_session", return_value=("demo-v7", "uid-1", "tok")), \
             patch.object(self.ctx.firebase, "_http", side_effect=make_fake_http(self.ctx.firebase)):
            self.ctx.firebase.sync_all()

        # Thiết bị B vẫn đang có bản voucher cũ -> sau khi sync_all phải xóa theo tombstone, KHÔNG hồi sinh lại!
        with patch.object(ctx_b.firebase, "ensure_session", return_value=("demo-v7", "uid-1", "tok")), \
             patch.object(ctx_b.firebase, "_http", side_effect=make_fake_http(ctx_b.firebase)):
            ctx_b.firebase.sync_all()

        self.assertEqual(len(ctx_b.voucher_repo.query()), 0)
        self.assertNotIn("hash-samba-1", cloud_store.get("vouchers", {}))
        ctx_b.close()

        # Kiểm tra giới hạn số lần retry cho sync_queue
        self.ctx.sync_queue_repo.enqueue("wishlist", "w-fail", "UPSERT", {"id": "w-fail"})
        pending = self.ctx.sync_queue_repo.list_pending(max_attempts=5)
        item_id = pending[0]["id"]
        for _ in range(5):
            self.ctx.sync_queue_repo.mark_failed(item_id, "Network timeout")
        self.assertEqual(len(self.ctx.sync_queue_repo.list_pending(max_attempts=5)), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
