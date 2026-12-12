"""Các Repository V7.0 cho Price Tracker, Wishlist, Reminder, AI Learning, Budget, Security Scanner và Tombstone."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from app.database.db_manager import DatabaseManager
from app.models.entities import (
    AILearningEvent,
    BudgetEntry,
    PriceHistoryEntry,
    ReminderItem,
    SecurityScanReport,
    WishlistItem,
    utc_now_iso,
)
from app.utils.text_utils import norm_vi


class TombstoneRepository:
    """Lưu vết xóa để đồng bộ Firebase không làm dữ liệu đã xóa xuất hiện trở lại."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def record_delete(self, entity_type: str, entity_id: str) -> None:
        now = utc_now_iso()
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO tombstones(entity_type, entity_id, deleted_at, synced)
                VALUES (?, ?, ?, 0)
                ON CONFLICT(entity_type, entity_id) DO UPDATE SET
                    deleted_at=excluded.deleted_at,
                    synced=0
                """,
                (entity_type, entity_id, now),
            )

    def list_all(self, entity_type: str | None = None) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            if entity_type:
                rows = conn.execute(
                    "SELECT * FROM tombstones WHERE entity_type = ? ORDER BY deleted_at DESC",
                    (entity_type,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM tombstones ORDER BY deleted_at DESC").fetchall()
            return [dict(r) for r in rows]

    def deleted_map(self, entity_type: str) -> dict[str, str]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT entity_id, deleted_at FROM tombstones WHERE entity_type = ?",
                (entity_type,),
            ).fetchall()
            return {str(r["entity_id"]): str(r["deleted_at"]) for r in rows}

    def mark_synced(self, entity_type: str, entity_id: str) -> None:
        with self.db.connection() as conn:
            conn.execute(
                "UPDATE tombstones SET synced = 1 WHERE entity_type = ? AND entity_id = ?",
                (entity_type, entity_id),
            )


class PriceHistoryRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    @staticmethod
    def _row_to_entity(row: Any) -> PriceHistoryEntry:
        return PriceHistoryEntry(
            id=row["id"],
            canonical_key=row["canonical_key"],
            product_name=row["product_name"],
            brand=row["brand"],
            variant_size=row["variant_size"],
            platform=row["platform"],
            original_price=row["original_price"],
            sale_price=row["sale_price"],
            discount_percent=row["discount_percent"],
            voucher_id=row["voucher_id"],
            voucher_code=row["voucher_code"],
            recorded_at=row["recorded_at"],
            updated_at=row["updated_at"],
        )

    def upsert(self, entry: PriceHistoryEntry) -> PriceHistoryEntry:
        now = utc_now_iso()
        if not entry.id:
            entry.id = f"ph-{uuid.uuid4().hex[:10]}"
        if not entry.recorded_at:
            entry.recorded_at = now
        entry.updated_at = now
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO price_history(
                    id, canonical_key, product_name, brand, variant_size, platform,
                    original_price, sale_price, discount_percent, voucher_id, voucher_code,
                    recorded_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    canonical_key=excluded.canonical_key,
                    product_name=excluded.product_name,
                    brand=excluded.brand,
                    variant_size=excluded.variant_size,
                    platform=excluded.platform,
                    original_price=excluded.original_price,
                    sale_price=excluded.sale_price,
                    discount_percent=excluded.discount_percent,
                    voucher_id=excluded.voucher_id,
                    voucher_code=excluded.voucher_code,
                    recorded_at=excluded.recorded_at,
                    updated_at=excluded.updated_at
                """,
                (
                    entry.id,
                    entry.canonical_key,
                    entry.product_name,
                    entry.brand,
                    entry.variant_size,
                    entry.platform,
                    entry.original_price,
                    entry.sale_price,
                    entry.discount_percent,
                    entry.voucher_id,
                    entry.voucher_code,
                    entry.recorded_at,
                    entry.updated_at,
                ),
            )
        return entry

    def list_all(self, limit: int = 300) -> list[PriceHistoryEntry]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM price_history ORDER BY recorded_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [self._row_to_entity(r) for r in rows]

    def list_by_canonical_key(self, canonical_key: str) -> list[PriceHistoryEntry]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM price_history WHERE canonical_key = ? ORDER BY recorded_at ASC",
                (canonical_key,),
            ).fetchall()
            return [self._row_to_entity(r) for r in rows]

    def list_products_summary(self, search: str = "") -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            rows = conn.execute(
                """
                SELECT canonical_key,
                       MAX(product_name) AS product_name,
                       MAX(brand) AS brand,
                       MAX(variant_size) AS variant_size,
                       COUNT(*) AS samples,
                       MIN(sale_price) AS min_price,
                       MAX(sale_price) AS max_price,
                       CAST(ROUND(AVG(sale_price)) AS INTEGER) AS avg_price,
                       MAX(recorded_at) AS last_recorded_at
                FROM price_history
                WHERE sale_price IS NOT NULL AND sale_price > 0
                GROUP BY canonical_key
                ORDER BY last_recorded_at DESC
                """
            ).fetchall()
        items = [dict(r) for r in rows]
        if search.strip():
            q = norm_vi(search)
            items = [
                it for it in items
                if q in norm_vi(it["product_name"])
                or q in norm_vi(it["brand"])
                or q in norm_vi(it["variant_size"])
            ]
        return items


class WishlistRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    @staticmethod
    def _row_to_entity(row: Any) -> WishlistItem:
        return WishlistItem(
            id=row["id"],
            name=row["name"],
            brand=row["brand"],
            category=row["category"],
            keywords=json.loads(row["keywords"] or "[]"),
            target_price=row["target_price"],
            max_budget=row["max_budget"],
            priority_level=row["priority_level"],
            enabled=bool(row["enabled"]),
            notes=row["notes"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def list_all(self, search: str = "") -> list[WishlistItem]:
        with self.db.connection() as conn:
            rows = conn.execute("SELECT * FROM wishlist_items ORDER BY updated_at DESC").fetchall()
        items = [self._row_to_entity(r) for r in rows]
        if search.strip():
            q = norm_vi(search)
            items = [
                w for w in items
                if q in norm_vi(w.name) or q in norm_vi(w.brand) or q in norm_vi(w.category)
                or any(q in norm_vi(k) for k in w.keywords)
            ]
        return items

    def list_enabled(self) -> list[WishlistItem]:
        return [w for w in self.list_all() if w.enabled]

    def get_by_id(self, wid: str) -> WishlistItem | None:
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM wishlist_items WHERE id = ?", (wid,)).fetchone()
            return self._row_to_entity(row) if row else None

    def upsert(self, item: WishlistItem) -> WishlistItem:
        now = utc_now_iso()
        if not item.id:
            item.id = f"wish-{uuid.uuid4().hex[:10]}"
        if not item.created_at:
            item.created_at = now
        item.updated_at = now
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO wishlist_items(
                    id, name, brand, category, keywords, target_price, max_budget,
                    priority_level, enabled, notes, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name,
                    brand=excluded.brand,
                    category=excluded.category,
                    keywords=excluded.keywords,
                    target_price=excluded.target_price,
                    max_budget=excluded.max_budget,
                    priority_level=excluded.priority_level,
                    enabled=excluded.enabled,
                    notes=excluded.notes,
                    updated_at=excluded.updated_at
                """,
                (
                    item.id,
                    item.name.strip(),
                    item.brand.strip(),
                    item.category.strip() or "Khác",
                    json.dumps(item.keywords, ensure_ascii=False),
                    item.target_price,
                    item.max_budget,
                    item.priority_level,
                    1 if item.enabled else 0,
                    item.notes,
                    item.created_at,
                    item.updated_at,
                ),
            )
        return item

    def delete(self, wid: str) -> None:
        with self.db.connection() as conn:
            conn.execute("DELETE FROM wishlist_items WHERE id = ?", (wid,))


class ReminderRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    @staticmethod
    def _row_to_entity(row: Any) -> ReminderItem:
        return ReminderItem(
            id=row["id"],
            voucher_id=row["voucher_id"],
            title=row["title"],
            reminder_type=row["reminder_type"],
            lead_minutes=int(row["lead_minutes"]),
            trigger_at=row["trigger_at"],
            triggered=bool(row["triggered"]),
            cancelled=bool(row["cancelled"]),
            notification_key=row["notification_key"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def list_all(self, include_cancelled: bool = True) -> list[ReminderItem]:
        sql = "SELECT * FROM reminders" + ("" if include_cancelled else " WHERE cancelled = 0") + " ORDER BY trigger_at ASC"
        with self.db.connection() as conn:
            rows = conn.execute(sql).fetchall()
            return [self._row_to_entity(r) for r in rows]

    def list_due(self, now_iso: str | None = None) -> list[ReminderItem]:
        now_s = now_iso or utc_now_iso()
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM reminders WHERE cancelled = 0 AND triggered = 0 AND trigger_at <= ? ORDER BY trigger_at ASC",
                (now_s,),
            ).fetchall()
            return [self._row_to_entity(r) for r in rows]

    def get_by_id(self, rid: str) -> ReminderItem | None:
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM reminders WHERE id = ?", (rid,)).fetchone()
            return self._row_to_entity(row) if row else None

    def find_by_notification_key(self, nkey: str) -> ReminderItem | None:
        if not nkey:
            return None
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM reminders WHERE notification_key = ? LIMIT 1", (nkey,)).fetchone()
            return self._row_to_entity(row) if row else None

    def upsert(self, item: ReminderItem) -> ReminderItem:
        now = utc_now_iso()
        if not item.id:
            item.id = f"rem-{uuid.uuid4().hex[:10]}"
        if not item.created_at:
            item.created_at = now
        if not item.notification_key:
            item.notification_key = f"{item.voucher_id}:{item.reminder_type}:{item.lead_minutes}:{item.trigger_at}"
        item.updated_at = now
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO reminders(
                    id, voucher_id, title, reminder_type, lead_minutes, trigger_at,
                    triggered, cancelled, notification_key, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    voucher_id=excluded.voucher_id,
                    title=excluded.title,
                    reminder_type=excluded.reminder_type,
                    lead_minutes=excluded.lead_minutes,
                    trigger_at=excluded.trigger_at,
                    triggered=excluded.triggered,
                    cancelled=excluded.cancelled,
                    notification_key=excluded.notification_key,
                    updated_at=excluded.updated_at
                """,
                (
                    item.id,
                    item.voucher_id,
                    item.title.strip(),
                    item.reminder_type,
                    item.lead_minutes,
                    item.trigger_at,
                    1 if item.triggered else 0,
                    1 if item.cancelled else 0,
                    item.notification_key,
                    item.created_at,
                    item.updated_at,
                ),
            )
        return item

    def mark_triggered(self, rid: str) -> None:
        with self.db.connection() as conn:
            conn.execute(
                "UPDATE reminders SET triggered = 1, updated_at = ? WHERE id = ?",
                (utc_now_iso(), rid),
            )

    def cancel(self, rid: str) -> None:
        with self.db.connection() as conn:
            conn.execute(
                "UPDATE reminders SET cancelled = 1, updated_at = ? WHERE id = ?",
                (utc_now_iso(), rid),
            )

    def delete(self, rid: str) -> None:
        with self.db.connection() as conn:
            conn.execute("DELETE FROM reminders WHERE id = ?", (rid,))


class AILearningRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def record_event(self, ev: AILearningEvent) -> AILearningEvent:
        if not ev.id:
            ev.id = f"lrn-{uuid.uuid4().hex[:10]}"
        if not ev.created_at:
            ev.created_at = utc_now_iso()
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO ai_learning_events(
                    id, voucher_id, product_name, brand, category, sale_price, feedback_type, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ev.id,
                    ev.voucher_id,
                    ev.product_name,
                    ev.brand,
                    ev.category,
                    ev.sale_price,
                    ev.feedback_type,
                    ev.created_at,
                ),
            )
        return ev

    def list_events(self, limit: int = 300) -> list[AILearningEvent]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM ai_learning_events ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [
                AILearningEvent(
                    id=r["id"],
                    voucher_id=r["voucher_id"],
                    product_name=r["product_name"],
                    brand=r["brand"],
                    category=r["category"],
                    sale_price=r["sale_price"],
                    feedback_type=r["feedback_type"],
                    created_at=r["created_at"],
                )
                for r in rows
            ]

    def clear_all(self) -> None:
        with self.db.connection() as conn:
            conn.execute("DELETE FROM ai_learning_events")


class BudgetRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def current_period(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m")

    def list_by_period(self, period_ym: str | None = None) -> list[BudgetEntry]:
        ym = period_ym or self.current_period()
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM budgets WHERE period_ym = ? ORDER BY category ASC",
                (ym,),
            ).fetchall()
            return [
                BudgetEntry(
                    id=r["id"],
                    category=r["category"],
                    monthly_limit=int(r["monthly_limit"]),
                    spent_amount=int(r["spent_amount"]),
                    period_ym=r["period_ym"],
                    updated_at=r["updated_at"],
                )
                for r in rows
            ]

    def upsert(self, entry: BudgetEntry) -> BudgetEntry:
        if not entry.period_ym:
            entry.period_ym = self.current_period()
        if not entry.id:
            entry.id = f"bdg-{entry.period_ym}-{norm_vi(entry.category).replace(' ', '_')[:24]}"
        entry.updated_at = utc_now_iso()
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO budgets(id, category, monthly_limit, spent_amount, period_ym, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    category=excluded.category,
                    monthly_limit=excluded.monthly_limit,
                    spent_amount=excluded.spent_amount,
                    period_ym=excluded.period_ym,
                    updated_at=excluded.updated_at
                """,
                (entry.id, entry.category, int(entry.monthly_limit), int(entry.spent_amount), entry.period_ym, entry.updated_at),
            )
        return entry

    def add_spend(self, category: str, amount: int, period_ym: str | None = None) -> None:
        if amount <= 0:
            return
        ym = period_ym or self.current_period()
        existing = [b for b in self.list_by_period(ym) if norm_vi(b.category) == norm_vi(category)]
        if existing:
            b = existing[0]
            b.spent_amount += amount
            self.upsert(b)
        else:
            self.upsert(
                BudgetEntry(
                    id="",
                    category=category or "Khác",
                    monthly_limit=0,
                    spent_amount=amount,
                    period_ym=ym,
                )
            )

    def delete(self, bid: str) -> None:
        with self.db.connection() as conn:
            conn.execute("DELETE FROM budgets WHERE id = ?", (bid,))


class SecurityScanRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def save(self, voucher_id: str, input_text: str, report: SecurityScanReport) -> str:
        sid = f"sec-{uuid.uuid4().hex[:10]}"
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO security_scans(id, voucher_id, input_text, urls_json, risk_level, warnings_json, scanned_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sid,
                    voucher_id,
                    input_text[:500],
                    json.dumps(report.urls, ensure_ascii=False),
                    report.risk_level,
                    json.dumps(report.warnings, ensure_ascii=False),
                    utc_now_iso(),
                ),
            )
        return sid

    def list_recent(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            rows = conn.execute("SELECT * FROM security_scans ORDER BY scanned_at DESC LIMIT ?", (limit,)).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["urls"] = json.loads(d.pop("urls_json") or "[]")
                d["warnings"] = json.loads(d.pop("warnings_json") or "[]")
                out.append(d)
            return out
