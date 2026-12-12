"""Quản lý cơ sở dữ liệu SQLite cục bộ, Migration từ V5, dọn dẹp tự động và sao lưu/khôi phục."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from app.config.settings import DEFAULT_KEYWORDS, DEFAULT_SETTINGS, ensure_device_id
from app.models.entities import utc_now_iso
from app.services.security_service import SecurityService
from app.utils.text_utils import content_hash

SCHEMA_VERSION = 7

BACKUP_TABLE_ORDER = (
    "groups",
    "preferences",
    "keywords",
    "vouchers",
    "favorites",
    "price_history",
    "wishlist_items",
    "reminders",
    "budgets",
    "ai_learning_events",
    "tombstones",
    "settings",
    "ai_usage",
)

IMPORTABLE_TABLES = (
    "groups",
    "preferences",
    "keywords",
    "vouchers",
    "favorites",
    "price_history",
    "wishlist_items",
    "reminders",
    "budgets",
    "ai_learning_events",
)

FORBIDDEN_BACKUP_SETTINGS = frozenset({
    "api_key",
    "gemini_api_key",
    "password",
    "firebase_password",
    "refresh_token",
    "firebase_refresh_token",
    "id_token",
    "firebase_id_token",
})


class DatabaseManager:
    """Lớp quản lý kết nối SQLite an toàn theo chuẩn transaction, migration bảo toàn dữ liệu và index tối ưu."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._pre_migration_backup_if_needed()
        self._init_schema()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _pre_migration_backup_if_needed(self) -> Path | None:
        """Tự động sao lưu SQLite nhất quán trước khi nâng cấp từ schema cũ hơn (bảo toàn 100% dữ liệu)."""
        if not self.db_path.exists():
            return None
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        try:
            ver = int(conn.execute("PRAGMA user_version").fetchone()[0])
            if 0 < ver < SCHEMA_VERSION:
                backup_dir = self.db_path.parent.parent / "backups"
                backup_dir.mkdir(parents=True, exist_ok=True)
                ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
                dst = backup_dir / f"pre_migration_v{ver}_to_v{SCHEMA_VERSION}_{ts}.db"
                dst_conn = sqlite3.connect(dst)
                try:
                    conn.backup(dst_conn)
                finally:
                    dst_conn.close()
                return dst
        except Exception:
            pass
        finally:
            conn.close()
        return None

    def _init_schema(self) -> None:
        with self.connection() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS groups (
                    id TEXT PRIMARY KEY,
                    zalo_name TEXT NOT NULL UNIQUE,
                    display_name TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    use_global_preferences INTEGER NOT NULL DEFAULT 1,
                    custom_needs TEXT NOT NULL DEFAULT '',
                    priority_keywords TEXT NOT NULL DEFAULT '[]',
                    exclude_keywords TEXT NOT NULL DEFAULT '[]',
                    categories TEXT NOT NULL DEFAULT '[]',
                    min_price INTEGER,
                    max_price INTEGER,
                    min_discount_percent INTEGER,
                    priority_level TEXT NOT NULL DEFAULT 'MEDIUM',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS preferences (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    natural_text TEXT NOT NULL DEFAULT '',
                    product_name TEXT NOT NULL DEFAULT '',
                    category TEXT NOT NULL DEFAULT '',
                    brand TEXT NOT NULL DEFAULT '',
                    min_price INTEGER,
                    max_price INTEGER,
                    min_discount_percent INTEGER,
                    platform TEXT NOT NULL DEFAULT '',
                    required_keywords TEXT NOT NULL DEFAULT '[]',
                    exclude_keywords TEXT NOT NULL DEFAULT '[]',
                    priority_level TEXT NOT NULL DEFAULT 'MEDIUM',
                    group_ids TEXT NOT NULL DEFAULT '[]',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS keywords (
                    id TEXT PRIMARY KEY,
                    word TEXT NOT NULL UNIQUE,
                    word_type TEXT NOT NULL DEFAULT 'PRIORITY', -- PRIORITY | EXCLUDE
                    category TEXT NOT NULL DEFAULT '',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS notifications (
                    id TEXT PRIMARY KEY,
                    source_app TEXT NOT NULL,
                    notification_key TEXT NOT NULL DEFAULT '',
                    group_name_raw TEXT NOT NULL DEFAULT '',
                    sender_name TEXT NOT NULL DEFAULT '',
                    title TEXT NOT NULL DEFAULT '',
                    content TEXT NOT NULL,
                    expanded_content TEXT NOT NULL DEFAULT '',
                    content_hash TEXT NOT NULL,
                    status TEXT NOT NULL,
                    matched_group_id TEXT,
                    voucher_id TEXT,
                    received_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS vouchers (
                    id TEXT PRIMARY KEY,
                    product_name TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'Khác',
                    brand TEXT,
                    original_price INTEGER,
                    sale_price INTEGER,
                    discount_percent INTEGER,
                    voucher_code TEXT,
                    platform TEXT,
                    product_url TEXT,
                    received_at TEXT NOT NULL,
                    expiry_date TEXT,
                    source_group_id TEXT NOT NULL DEFAULT '',
                    source_group_name TEXT NOT NULL DEFAULT '',
                    match_score REAL NOT NULL DEFAULT 0.0,
                    analysis_method TEXT NOT NULL DEFAULT 'OFFLINE',
                    confidence REAL NOT NULL DEFAULT 0.0,
                    reason TEXT NOT NULL DEFAULT '',
                    raw_message TEXT NOT NULL DEFAULT '',
                    content_hash TEXT NOT NULL UNIQUE,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS favorites (
                    voucher_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (voucher_id) REFERENCES vouchers(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ai_usage (
                    usage_date TEXT PRIMARY KEY,
                    call_count INTEGER NOT NULL DEFAULT 0,
                    cache_hits INTEGER NOT NULL DEFAULT 0,
                    offline_fallbacks INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ai_cache (
                    cache_key TEXT PRIMARY KEY,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sync_queue (
                    id TEXT PRIMARY KEY,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    operation TEXT NOT NULL, -- UPSERT | DELETE
                    payload_json TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS devices (
                    device_id TEXT PRIMARY KEY,
                    device_name TEXT NOT NULL,
                    platform TEXT NOT NULL DEFAULT 'Windows',
                    app_version TEXT NOT NULL DEFAULT '7.0.0',
                    last_seen_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    level TEXT NOT NULL,
                    component TEXT NOT NULL,
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS discovered_groups (
                    zalo_name TEXT PRIMARY KEY,
                    sample_title TEXT NOT NULL DEFAULT '',
                    seen_count INTEGER NOT NULL DEFAULT 1,
                    last_seen_at TEXT NOT NULL
                );

                -- V7.0 Full Edition tables
                CREATE TABLE IF NOT EXISTS price_history (
                    id TEXT PRIMARY KEY,
                    canonical_key TEXT NOT NULL,
                    product_name TEXT NOT NULL,
                    brand TEXT NOT NULL DEFAULT '',
                    variant_size TEXT NOT NULL DEFAULT '',
                    platform TEXT NOT NULL DEFAULT '',
                    original_price INTEGER,
                    sale_price INTEGER,
                    discount_percent INTEGER,
                    voucher_id TEXT NOT NULL DEFAULT '',
                    voucher_code TEXT NOT NULL DEFAULT '',
                    recorded_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS wishlist_items (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    brand TEXT NOT NULL DEFAULT '',
                    category TEXT NOT NULL DEFAULT 'Khác',
                    keywords TEXT NOT NULL DEFAULT '[]',
                    target_price INTEGER,
                    max_budget INTEGER,
                    priority_level TEXT NOT NULL DEFAULT 'MEDIUM',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS reminders (
                    id TEXT PRIMARY KEY,
                    voucher_id TEXT NOT NULL DEFAULT '',
                    title TEXT NOT NULL,
                    reminder_type TEXT NOT NULL DEFAULT 'EXPIRY',
                    lead_minutes INTEGER NOT NULL DEFAULT 15,
                    trigger_at TEXT NOT NULL,
                    triggered INTEGER NOT NULL DEFAULT 0,
                    cancelled INTEGER NOT NULL DEFAULT 0,
                    notification_key TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ai_learning_events (
                    id TEXT PRIMARY KEY,
                    voucher_id TEXT NOT NULL DEFAULT '',
                    product_name TEXT NOT NULL DEFAULT '',
                    brand TEXT NOT NULL DEFAULT '',
                    category TEXT NOT NULL DEFAULT 'Khác',
                    sale_price INTEGER,
                    feedback_type TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS budgets (
                    id TEXT PRIMARY KEY,
                    category TEXT NOT NULL,
                    monthly_limit INTEGER NOT NULL DEFAULT 0,
                    spent_amount INTEGER NOT NULL DEFAULT 0,
                    period_ym TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tombstones (
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    deleted_at TEXT NOT NULL,
                    synced INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (entity_type, entity_id)
                );

                CREATE TABLE IF NOT EXISTS security_scans (
                    id TEXT PRIMARY KEY,
                    voucher_id TEXT NOT NULL DEFAULT '',
                    input_text TEXT NOT NULL DEFAULT '',
                    urls_json TEXT NOT NULL DEFAULT '[]',
                    risk_level TEXT NOT NULL,
                    warnings_json TEXT NOT NULL DEFAULT '[]',
                    scanned_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_notifications_hash_time ON notifications(content_hash, received_at);
                CREATE INDEX IF NOT EXISTS idx_notifications_status ON notifications(status, received_at);
                CREATE INDEX IF NOT EXISTS idx_vouchers_received ON vouchers(received_at DESC);
                CREATE INDEX IF NOT EXISTS idx_vouchers_group ON vouchers(source_group_id);
                CREATE INDEX IF NOT EXISTS idx_vouchers_category ON vouchers(category);
                CREATE INDEX IF NOT EXISTS idx_sync_queue_created ON sync_queue(created_at ASC);
                CREATE INDEX IF NOT EXISTS idx_logs_created ON logs(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_price_history_key_time ON price_history(canonical_key, recorded_at DESC);
                CREATE INDEX IF NOT EXISTS idx_reminders_trigger ON reminders(cancelled, triggered, trigger_at);
                CREATE INDEX IF NOT EXISTS idx_learning_type ON ai_learning_events(feedback_type, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_budgets_period ON budgets(period_ym, category);
                """
            )
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            self._seed_defaults(conn)

    def _seed_defaults(self, conn: sqlite3.Connection) -> None:
        now = utc_now_iso()
        merged = dict(DEFAULT_SETTINGS)
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        existing_keys = {r["key"]: json.loads(r["value"]) for r in rows}
        merged.update(existing_keys)
        ensure_device_id(merged)
        for k, v in merged.items():
            if k not in existing_keys:
                conn.execute(
                    "INSERT INTO settings(key, value, updated_at) VALUES (?, ?, ?)",
                    (k, json.dumps(v, ensure_ascii=False), now),
                )
        # Nạp từ khóa mặc định nếu bảng keywords còn trống
        kw_count = conn.execute("SELECT COUNT(*) FROM keywords").fetchone()[0]
        if kw_count == 0:
            for kw in DEFAULT_KEYWORDS:
                conn.execute(
                    "INSERT OR IGNORE INTO keywords(id, word, word_type, category, enabled, created_at) VALUES (?, ?, 'PRIORITY', '', 1, ?)",
                    (f"kw-{uuid.uuid4().hex[:10]}", kw, now),
                )

    def migrate_from_v5(self, legacy_dir: Path, security: SecurityService) -> dict[str, int]:
        """Di trú dữ liệu từ phiên bản V5 (config.json, history.db, quota.db) sang V6 mà không mất dữ liệu."""
        stats = {"groups": 0, "vouchers": 0, "keywords": 0, "quota_days": 0}
        marker = self.db_path.parent / ".v5_migrated"
        if marker.exists():
            return stats

        now = utc_now_iso()
        config_file = legacy_dir / "config.json"
        history_db = legacy_dir / "history.db"
        quota_db = legacy_dir / "quota.db"

        with self.connection() as conn:
            if config_file.exists():
                try:
                    c = json.loads(config_file.read_text(encoding="utf-8"))
                    # Chuyển Gemini API Key sang Vault bảo mật (không lưu mật khẩu Firebase lâu dài)
                    if c.get("api_key"):
                        security.set_secret("gemini_api_key", str(c["api_key"]))
                    # Đảm bảo xóa mật khẩu cũ nếu từng tồn tại
                    security.delete_secret("firebase_password")
                    # Cập nhật cài đặt không nhạy cảm
                    mapping = {
                        "gemini_model": c.get("model") or DEFAULT_SETTINGS["gemini_model"],
                        "daily_ai_limit": int(c.get("daily_limit") or 30),
                        "firebase_project_id": c.get("firebase_project", ""),
                        "firebase_web_api_key": c.get("firebase_key", ""),
                        "firebase_email": c.get("firebase_email", ""),
                        "firebase_enabled": bool(c.get("firebase_project") and c.get("firebase_key")),
                    }
                    for k, v in mapping.items():
                        conn.execute(
                            "INSERT INTO settings(key, value, updated_at) VALUES (?, ?, ?) "
                            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                            (k, json.dumps(v, ensure_ascii=False), now),
                        )
                    # Di trú nhu cầu chung V5 thành 1 ShoppingPreference
                    if c.get("needs"):
                        conn.execute(
                            "INSERT OR IGNORE INTO preferences(id, name, natural_text, product_name, category, required_keywords, enabled, created_at, updated_at) "
                            "VALUES (?, ?, ?, ?, 'Khác', ?, 1, ?, ?)",
                            (
                                "pref-v5-migrated",
                                "Nhu cầu V5 đã di trú",
                                str(c["needs"]),
                                str(c["needs"])[:80],
                                json.dumps(c.get("keywords") or [], ensure_ascii=False),
                                now,
                                now,
                            ),
                        )
                    # Di trú từ khóa dự phòng V5
                    for kw in c.get("keywords") or []:
                        kw_s = str(kw).strip()
                        if kw_s:
                            conn.execute(
                                "INSERT OR IGNORE INTO keywords(id, word, word_type, category, enabled, created_at) VALUES (?, ?, 'PRIORITY', '', 1, ?)",
                                (f"kw-{uuid.uuid4().hex[:10]}", kw_s, now),
                            )
                            stats["keywords"] += 1
                    # Di trú danh sách nhóm V5
                    for g in c.get("groups") or []:
                        name = str(g.get("name", "")).strip()
                        if not name:
                            continue
                        custom_needs = str(g.get("needs") or "")
                        conn.execute(
                            "INSERT OR IGNORE INTO groups(id, zalo_name, display_name, enabled, use_global_preferences, custom_needs, created_at, updated_at) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            (
                                f"grp-{uuid.uuid4().hex[:10]}",
                                name,
                                name,
                                1 if g.get("enabled", True) else 0,
                                0 if custom_needs else 1,
                                custom_needs,
                                now,
                                now,
                            ),
                        )
                        stats["groups"] += 1
                except Exception:
                    pass

            if history_db.exists():
                try:
                    old_conn = sqlite3.connect(history_db)
                    for row in old_conn.execute("SELECT id, time, message, result FROM deals"):
                        raw_msg = str(row[2] or "")
                        grp_name = ""
                        msg_body = raw_msg
                        if " | " in raw_msg:
                            grp_name, msg_body = raw_msg.split(" | ", 1)
                        try:
                            res = json.loads(row[3] or "{}")
                        except Exception:
                            res = {}
                        ts_iso = datetime.fromtimestamp(float(row[1] or 0), tz=timezone.utc).replace(microsecond=0).isoformat()
                        chash = content_hash(msg_body)
                        conn.execute(
                            "INSERT OR IGNORE INTO vouchers(id, product_name, category, voucher_code, product_url, received_at, source_group_name, match_score, analysis_method, confidence, reason, raw_message, content_hash, updated_at) "
                            "VALUES (?, ?, 'Khác', ?, ?, ?, ?, 0.7, ?, 0.7, 'Di trú từ V5', ?, ?, ?)",
                            (
                                f"vch-{str(row[0])[:16]}",
                                str(res.get("product") or msg_body[:60] or "Sản phẩm V5"),
                                res.get("voucher") or None,
                                res.get("url") or None,
                                ts_iso,
                                grp_name,
                                str(res.get("mode") or "OFFLINE"),
                                msg_body,
                                chash,
                                now,
                            ),
                        )
                        stats["vouchers"] += 1
                    old_conn.close()
                except Exception:
                    pass

            if quota_db.exists():
                try:
                    q_conn = sqlite3.connect(quota_db)
                    for day_str, cnt in q_conn.execute("SELECT day, n FROM quota"):
                        conn.execute(
                            "INSERT OR IGNORE INTO ai_usage(usage_date, call_count, cache_hits, offline_fallbacks, updated_at) VALUES (?, ?, 0, 0, ?)",
                            (str(day_str), int(cnt), now),
                        )
                        stats["quota_days"] += 1
                    q_conn.close()
                except Exception:
                    pass

        marker.write_text(json.dumps({"migrated_at": now, **stats}, ensure_ascii=False), encoding="utf-8")
        return stats

    def cleanup_old_records(self, retention_days: int = 90) -> dict[str, int]:
        """Tự động dọn dẹp log, cache AI và thông báo đã bỏ qua quá hạn để tiết kiệm ổ cứng."""
        cutoff = (datetime.now(timezone.utc) - timedelta(days=max(7, retention_days))).replace(microsecond=0).isoformat()
        cache_cutoff = (datetime.now(timezone.utc) - timedelta(days=14)).replace(microsecond=0).isoformat()
        with self.connection() as conn:
            c1 = conn.execute("DELETE FROM notifications WHERE received_at < ?", (cutoff,)).rowcount
            c2 = conn.execute("DELETE FROM logs WHERE created_at < ?", (cutoff,)).rowcount
            c3 = conn.execute("DELETE FROM ai_cache WHERE created_at < ?", (cache_cutoff,)).rowcount
        return {"notifications": c1, "logs": c2, "ai_cache": c3}

    def backup_sqlite_consistent(self, output_path: Path) -> Path:
        """Tạo bản sao lưu SQLite nhất quán bằng SQLite Online Backup API (an toàn với WAL)."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        src = sqlite3.connect(self.db_path, timeout=15.0)
        dst = sqlite3.connect(output_path)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        return output_path

    def restore_sqlite_consistent(self, input_path: Path) -> None:
        """Kiểm tra tính toàn vẹn tệp SQLite sao lưu rồi khôi phục an toàn (sao lưu bản hiện tại trước)."""
        if not input_path.exists():
            raise FileNotFoundError(f"Không tìm thấy tệp sao lưu: {input_path}")
        probe = sqlite3.connect(input_path)
        try:
            chk = probe.execute("PRAGMA integrity_check").fetchone()
            if not chk or str(chk[0]).lower() != "ok":
                raise ValueError("Tệp SQLite sao lưu bị hỏng (integrity_check thất bại).")
            tables = {r[0] for r in probe.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            if "vouchers" not in tables or "groups" not in tables:
                raise ValueError("Tệp SQLite không đúng schema của Smart Voucher AI.")
        finally:
            probe.close()

        pre_dir = self.db_path.parent.parent / "backups"
        pre_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        self.backup_sqlite_consistent(pre_dir / f"pre_restore_{ts}.db")

        src = sqlite3.connect(input_path)
        dst = sqlite3.connect(self.db_path, timeout=15.0)
        try:
            src.backup(dst)
        finally:
            src.close()
            dst.close()
        self._init_schema()

    def export_backup_json(self, output_path: Path) -> None:
        """Sao lưu toàn bộ dữ liệu không nhạy cảm ra tệp JSON chuẩn V7 (tuyệt đối không chứa API Key/mật khẩu/token)."""
        backup: dict[str, Any] = {
            "app": "Smart Voucher AI",
            "version": SCHEMA_VERSION,
            "exported_at": utc_now_iso(),
            "tables": {},
        }
        with self.connection() as conn:
            for tbl in BACKUP_TABLE_ORDER:
                rows = [dict(r) for r in conn.execute(f"SELECT * FROM {tbl}").fetchall()]
                if tbl == "settings":
                    rows = [r for r in rows if str(r.get("key", "")).lower() not in FORBIDDEN_BACKUP_SETTINGS]
                backup["tables"][tbl] = rows
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(backup, ensure_ascii=False, indent=2), encoding="utf-8")

    @staticmethod
    def validate_backup_schema(data: Any) -> dict[str, list[dict[str, Any]]]:
        """Xác thực cấu trúc tệp JSON sao lưu trước khi nhập dữ liệu."""
        if not isinstance(data, dict):
            raise ValueError("Tệp JSON sao lưu phải là đối tượng JSON hợp lệ.")
        ver = data.get("version")
        if not isinstance(ver, int) or ver < 5 or ver > SCHEMA_VERSION:
            raise ValueError(f"Phiên bản schema backup không hợp lệ hoặc không được hỗ trợ: {ver}")
        tables = data.get("tables")
        if not isinstance(tables, dict):
            raise ValueError("Thiếu trường 'tables' đúng định dạng trong tệp backup.")
        cleaned: dict[str, list[dict[str, Any]]] = {}
        for tbl, rows in tables.items():
            if tbl not in BACKUP_TABLE_ORDER:
                continue
            if not isinstance(rows, list):
                raise ValueError(f"Bảng '{tbl}' trong tệp backup phải là danh sách.")
            valid_rows: list[dict[str, Any]] = []
            for r in rows:
                if not isinstance(r, dict):
                    raise ValueError(f"Bản ghi không hợp lệ trong bảng '{tbl}'.")
                if tbl == "settings" and str(r.get("key", "")).lower() in FORBIDDEN_BACKUP_SETTINGS:
                    continue
                valid_rows.append(r)
            cleaned[tbl] = valid_rows
        return cleaned

    def import_backup_json(self, input_path: Path) -> int:
        """Khôi phục dữ liệu từ bản sao lưu JSON sau khi kiểm tra schema & sao lưu trước khi ghi."""
        data = json.loads(input_path.read_text(encoding="utf-8"))
        tables = self.validate_backup_schema(data)

        pre_dir = self.db_path.parent.parent / "backups"
        pre_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        self.backup_sqlite_consistent(pre_dir / f"pre_import_json_{ts}.db")

        restored = 0
        with self.connection() as conn:
            for tbl in IMPORTABLE_TABLES:
                existing_cols = {r[1] for r in conn.execute(f"PRAGMA table_info({tbl})").fetchall()}
                for row in tables.get(tbl) or []:
                    cols = [c for c in row.keys() if c in existing_cols]
                    if not cols:
                        continue
                    placeholders = ",".join("?" for _ in cols)
                    col_list = ",".join(cols)
                    if tbl == "vouchers" and "content_hash" in row and row.get("content_hash"):
                        conn.execute(
                            f"INSERT OR IGNORE INTO {tbl} ({col_list}) VALUES ({placeholders})",
                            [row[c] for c in cols],
                        )
                    else:
                        conn.execute(
                            f"INSERT OR REPLACE INTO {tbl} ({col_list}) VALUES ({placeholders})",
                            [row[c] for c in cols],
                        )
                    restored += 1
        return restored
