"""Tầng Repository truy xuất dữ liệu SQLite sạch sẽ, tách biệt với UI và dịch vụ."""

from __future__ import annotations

import csv
import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.config.settings import DEFAULT_SETTINGS
from app.database.db_manager import DatabaseManager
from app.models.entities import (
    DashboardStats,
    NotificationRecord,
    ShoppingPreference,
    VoucherItem,
    ZaloGroup,
    utc_now_iso,
)
from app.utils.text_utils import norm_vi


class SettingsRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def get_all(self) -> dict[str, Any]:
        result = dict(DEFAULT_SETTINGS)
        with self.db.connection() as conn:
            for row in conn.execute("SELECT key, value FROM settings").fetchall():
                try:
                    result[row["key"]] = json.loads(row["value"])
                except Exception:
                    result[row["key"]] = row["value"]
        return result

    def get(self, key: str, default: Any = None) -> Any:
        with self.db.connection() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            if not row:
                return default
            try:
                return json.loads(row["value"])
            except Exception:
                return row["value"]

    def set_many(self, values: dict[str, Any]) -> None:
        now = utc_now_iso()
        with self.db.connection() as conn:
            for k, v in values.items():
                conn.execute(
                    "INSERT INTO settings(key, value, updated_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                    (k, json.dumps(v, ensure_ascii=False), now),
                )


class GroupRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def _row_to_entity(self, row: Any) -> ZaloGroup:
        return ZaloGroup(
            id=row["id"],
            zalo_name=row["zalo_name"],
            display_name=row["display_name"],
            enabled=bool(row["enabled"]),
            use_global_preferences=bool(row["use_global_preferences"]),
            custom_needs=row["custom_needs"],
            priority_keywords=json.loads(row["priority_keywords"] or "[]"),
            exclude_keywords=json.loads(row["exclude_keywords"] or "[]"),
            categories=json.loads(row["categories"] or "[]"),
            min_price=row["min_price"],
            max_price=row["max_price"],
            min_discount_percent=row["min_discount_percent"],
            priority_level=row["priority_level"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def list_all(self, search: str = "", sort_by: str = "updated_at") -> list[ZaloGroup]:
        order_map = {
            "updated_at": "updated_at DESC",
            "name": "display_name ASC",
            "priority": "CASE priority_level WHEN 'HIGH' THEN 1 WHEN 'MEDIUM' THEN 2 ELSE 3 END, display_name ASC",
            "enabled": "enabled DESC, display_name ASC",
        }
        order_sql = order_map.get(sort_by, "updated_at DESC")
        with self.db.connection() as conn:
            rows = conn.execute(f"SELECT * FROM groups ORDER BY {order_sql}").fetchall()
        items = [self._row_to_entity(r) for r in rows]
        if search.strip():
            q = norm_vi(search)
            items = [
                g for g in items
                if q in norm_vi(g.zalo_name) or q in norm_vi(g.display_name) or q in norm_vi(g.custom_needs)
            ]
        return items

    def get_by_id(self, group_id: str) -> ZaloGroup | None:
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM groups WHERE id = ?", (group_id,)).fetchone()
            return self._row_to_entity(row) if row else None

    def upsert(self, group: ZaloGroup) -> ZaloGroup:
        now = utc_now_iso()
        if not group.id:
            group.id = f"grp-{uuid.uuid4().hex[:10]}"
        if not group.created_at:
            group.created_at = now
        group.updated_at = now
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO groups(
                    id, zalo_name, display_name, enabled, use_global_preferences,
                    custom_needs, priority_keywords, exclude_keywords, categories,
                    min_price, max_price, min_discount_percent, priority_level,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    zalo_name=excluded.zalo_name,
                    display_name=excluded.display_name,
                    enabled=excluded.enabled,
                    use_global_preferences=excluded.use_global_preferences,
                    custom_needs=excluded.custom_needs,
                    priority_keywords=excluded.priority_keywords,
                    exclude_keywords=excluded.exclude_keywords,
                    categories=excluded.categories,
                    min_price=excluded.min_price,
                    max_price=excluded.max_price,
                    min_discount_percent=excluded.min_discount_percent,
                    priority_level=excluded.priority_level,
                    updated_at=excluded.updated_at
                """,
                (
                    group.id,
                    group.zalo_name.strip(),
                    (group.display_name or group.zalo_name).strip(),
                    1 if group.enabled else 0,
                    1 if group.use_global_preferences else 0,
                    group.custom_needs,
                    json.dumps(group.priority_keywords, ensure_ascii=False),
                    json.dumps(group.exclude_keywords, ensure_ascii=False),
                    json.dumps(group.categories, ensure_ascii=False),
                    group.min_price,
                    group.max_price,
                    group.min_discount_percent,
                    group.priority_level,
                    group.created_at,
                    group.updated_at,
                ),
            )
        return group

    def clone_group(self, group_id: str, new_zalo_name: str) -> ZaloGroup | None:
        src = self.get_by_id(group_id)
        if not src:
            return None
        cloned = ZaloGroup(
            id=f"grp-{uuid.uuid4().hex[:10]}",
            zalo_name=new_zalo_name.strip(),
            display_name=new_zalo_name.strip(),
            enabled=src.enabled,
            use_global_preferences=src.use_global_preferences,
            custom_needs=src.custom_needs,
            priority_keywords=list(src.priority_keywords),
            exclude_keywords=list(src.exclude_keywords),
            categories=list(src.categories),
            min_price=src.min_price,
            max_price=src.max_price,
            min_discount_percent=src.min_discount_percent,
            priority_level=src.priority_level,
        )
        return self.upsert(cloned)

    def toggle_enabled(self, group_id: str) -> bool:
        grp = self.get_by_id(group_id)
        if not grp:
            return False
        grp.enabled = not grp.enabled
        self.upsert(grp)
        return grp.enabled

    def delete(self, group_id: str) -> None:
        with self.db.connection() as conn:
            conn.execute("DELETE FROM groups WHERE id = ?", (group_id,))

    def match_group_from_title(self, candidate_group: str, raw_title: str) -> ZaloGroup | None:
        """Tìm nhóm theo tên đã chuẩn hóa (linh hoạt theo tên thông báo Zalo cung cấp)."""
        c1 = norm_vi(candidate_group)
        c2 = norm_vi(raw_title)
        groups = [g for g in self.list_all() if g.enabled]
        # Ưu tiên khớp chính xác
        for g in groups:
            gn = norm_vi(g.zalo_name)
            if gn and (gn == c1 or gn == c2):
                return g
        # Khớp tiền tố/chuỗi con khi Zalo ghép thêm số tin chưa đọc hoặc tên người gửi
        for g in sorted(groups, key=lambda g: len(norm_vi(g.zalo_name)), reverse=True):
            gn = norm_vi(g.zalo_name)
            if len(gn) >= 3 and (gn in c1 or gn in c2):
                return g
        return None

    def record_discovered_group(self, group_name: str, sample_title: str = "") -> None:
        name = group_name.strip()
        if not name:
            return
        now = utc_now_iso()
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO discovered_groups(zalo_name, sample_title, seen_count, last_seen_at)
                VALUES (?, ?, 1, ?)
                ON CONFLICT(zalo_name) DO UPDATE SET
                    seen_count = seen_count + 1,
                    sample_title = excluded.sample_title,
                    last_seen_at = excluded.last_seen_at
                """,
                (name, sample_title[:160], now),
            )

    def list_discovered_groups(self) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            rows = conn.execute("SELECT * FROM discovered_groups ORDER BY last_seen_at DESC LIMIT 50").fetchall()
            return [dict(r) for r in rows]

    def export_json(self, path: Path) -> None:
        data = [g.to_dict() for g in self.list_all()]
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def import_json(self, path: Path) -> int:
        items = json.loads(path.read_text(encoding="utf-8"))
        count = 0
        for raw in items:
            g = ZaloGroup.from_dict(raw)
            if g.zalo_name.strip():
                self.upsert(g)
                count += 1
        return count


class PreferenceRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def _row_to_entity(self, row: Any) -> ShoppingPreference:
        return ShoppingPreference(
            id=row["id"],
            name=row["name"],
            natural_text=row["natural_text"],
            product_name=row["product_name"],
            category=row["category"],
            brand=row["brand"],
            min_price=row["min_price"],
            max_price=row["max_price"],
            min_discount_percent=row["min_discount_percent"],
            platform=row["platform"],
            required_keywords=json.loads(row["required_keywords"] or "[]"),
            exclude_keywords=json.loads(row["exclude_keywords"] or "[]"),
            priority_level=row["priority_level"],
            group_ids=json.loads(row["group_ids"] or "[]"),
            enabled=bool(row["enabled"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def list_all(self) -> list[ShoppingPreference]:
        with self.db.connection() as conn:
            rows = conn.execute("SELECT * FROM preferences ORDER BY updated_at DESC").fetchall()
            return [self._row_to_entity(r) for r in rows]

    def list_for_group(self, group_id: str) -> list[ShoppingPreference]:
        all_prefs = [p for p in self.list_all() if p.enabled]
        return [p for p in all_prefs if not p.group_ids or group_id in p.group_ids]

    def upsert(self, pref: ShoppingPreference) -> ShoppingPreference:
        now = utc_now_iso()
        if not pref.id:
            pref.id = f"pref-{uuid.uuid4().hex[:10]}"
        if not pref.created_at:
            pref.created_at = now
        pref.updated_at = now
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO preferences(
                    id, name, natural_text, product_name, category, brand,
                    min_price, max_price, min_discount_percent, platform,
                    required_keywords, exclude_keywords, priority_level, group_ids,
                    enabled, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name,
                    natural_text=excluded.natural_text,
                    product_name=excluded.product_name,
                    category=excluded.category,
                    brand=excluded.brand,
                    min_price=excluded.min_price,
                    max_price=excluded.max_price,
                    min_discount_percent=excluded.min_discount_percent,
                    platform=excluded.platform,
                    required_keywords=excluded.required_keywords,
                    exclude_keywords=excluded.exclude_keywords,
                    priority_level=excluded.priority_level,
                    group_ids=excluded.group_ids,
                    enabled=excluded.enabled,
                    updated_at=excluded.updated_at
                """,
                (
                    pref.id,
                    pref.name.strip(),
                    pref.natural_text,
                    pref.product_name,
                    pref.category,
                    pref.brand,
                    pref.min_price,
                    pref.max_price,
                    pref.min_discount_percent,
                    pref.platform,
                    json.dumps(pref.required_keywords, ensure_ascii=False),
                    json.dumps(pref.exclude_keywords, ensure_ascii=False),
                    pref.priority_level,
                    json.dumps(pref.group_ids, ensure_ascii=False),
                    1 if pref.enabled else 0,
                    pref.created_at,
                    pref.updated_at,
                ),
            )
        return pref

    def delete(self, pref_id: str) -> None:
        with self.db.connection() as conn:
            conn.execute("DELETE FROM preferences WHERE id = ?", (pref_id,))


class VoucherRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def _row_to_entity(self, row: Any) -> VoucherItem:
        return VoucherItem(
            id=row["id"],
            product_name=row["product_name"],
            category=row["category"],
            brand=row["brand"],
            original_price=row["original_price"],
            sale_price=row["sale_price"],
            discount_percent=row["discount_percent"],
            voucher_code=row["voucher_code"],
            platform=row["platform"],
            product_url=row["product_url"],
            received_at=row["received_at"],
            expiry_date=row["expiry_date"],
            source_group_id=row["source_group_id"],
            source_group_name=row["source_group_name"],
            match_score=float(row["match_score"]),
            analysis_method=row["analysis_method"],
            confidence=float(row["confidence"]),
            reason=row["reason"],
            raw_message=row["raw_message"],
            is_favorite=bool(row["is_fav"]),
            content_hash=row["content_hash"],
            updated_at=row["updated_at"],
        )

    def save(self, v: VoucherItem) -> VoucherItem:
        now = utc_now_iso()
        if not v.id:
            v.id = f"vch-{uuid.uuid4().hex[:10]}"
        v.updated_at = now
        with self.db.connection() as conn:
            existing = conn.execute("SELECT id FROM vouchers WHERE content_hash = ?", (v.content_hash,)).fetchone()
            if existing:
                v.id = existing["id"]
            else:
                id_conflict = conn.execute("SELECT id FROM vouchers WHERE id = ?", (v.id,)).fetchone()
                if id_conflict:
                    v.id = f"vch-{uuid.uuid4().hex[:10]}"
            conn.execute(
                """
                INSERT INTO vouchers(
                    id, product_name, category, brand, original_price, sale_price,
                    discount_percent, voucher_code, platform, product_url, received_at,
                    expiry_date, source_group_id, source_group_name, match_score,
                    analysis_method, confidence, reason, raw_message, content_hash, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(content_hash) DO UPDATE SET
                    product_name=excluded.product_name,
                    category=excluded.category,
                    brand=COALESCE(excluded.brand, vouchers.brand),
                    original_price=COALESCE(excluded.original_price, vouchers.original_price),
                    sale_price=COALESCE(excluded.sale_price, vouchers.sale_price),
                    discount_percent=COALESCE(excluded.discount_percent, vouchers.discount_percent),
                    voucher_code=COALESCE(excluded.voucher_code, vouchers.voucher_code),
                    platform=COALESCE(excluded.platform, vouchers.platform),
                    product_url=COALESCE(excluded.product_url, vouchers.product_url),
                    match_score=MAX(vouchers.match_score, excluded.match_score),
                    analysis_method=excluded.analysis_method,
                    confidence=excluded.confidence,
                    reason=excluded.reason,
                    updated_at=excluded.updated_at
                """,
                (
                    v.id,
                    v.product_name,
                    v.category or "Khác",
                    v.brand,
                    v.original_price,
                    v.sale_price,
                    v.discount_percent,
                    v.voucher_code,
                    v.platform,
                    v.product_url,
                    v.received_at,
                    v.expiry_date,
                    v.source_group_id,
                    v.source_group_name,
                    v.match_score,
                    v.analysis_method,
                    v.confidence,
                    v.reason,
                    v.raw_message,
                    v.content_hash,
                    v.updated_at,
                ),
            )
            if v.is_favorite:
                conn.execute(
                    "INSERT OR IGNORE INTO favorites(voucher_id, created_at) VALUES (?, ?)",
                    (v.id, now),
                )
        return v

    def query(
        self,
        search: str = "",
        group_id: str = "",
        category: str = "",
        max_price: int | None = None,
        min_discount: int | None = None,
        favorites_only: bool = False,
        sort_by: str = "time",
        limit: int = 200,
        offset: int = 0,
        received_date: str = "",
    ) -> list[VoucherItem]:
        order_sql = "v.received_at DESC" if sort_by != "score" else "v.match_score DESC, v.received_at DESC"
        sql = """
            SELECT v.*, CASE WHEN f.voucher_id IS NOT NULL THEN 1 ELSE 0 END AS is_fav
            FROM vouchers v
            LEFT JOIN favorites f ON f.voucher_id = v.id
            WHERE 1=1
        """
        params: list[Any] = []
        if received_date:
            sql += " AND substr(v.received_at, 1, 10) = ?"
            params.append(received_date)
        if group_id:
            sql += " AND v.source_group_id = ?"
            params.append(group_id)
        if category and category != "Tất cả":
            sql += " AND v.category = ?"
            params.append(category)
        if max_price is not None:
            sql += " AND (v.sale_price IS NULL OR v.sale_price <= ?)"
            params.append(max_price)
        if min_discount is not None:
            sql += " AND (v.discount_percent IS NOT NULL AND v.discount_percent >= ?)"
            params.append(min_discount)
        if favorites_only:
            sql += " AND f.voucher_id IS NOT NULL"
        sql += f" ORDER BY {order_sql} LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with self.db.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
        items = [self._row_to_entity(r) for r in rows]
        if search.strip():
            q = norm_vi(search)
            items = [
                v for v in items
                if q in norm_vi(v.product_name)
                or q in norm_vi(v.voucher_code or "")
                or q in norm_vi(v.source_group_name)
                or q in norm_vi(v.raw_message)
            ]
        return items

    def set_favorite(self, voucher_id: str, fav: bool) -> None:
        with self.db.connection() as conn:
            if fav:
                conn.execute(
                    "INSERT OR IGNORE INTO favorites(voucher_id, created_at) VALUES (?, ?)",
                    (voucher_id, utc_now_iso()),
                )
            else:
                conn.execute("DELETE FROM favorites WHERE voucher_id = ?", (voucher_id,))

    def delete(self, voucher_id: str) -> None:
        with self.db.connection() as conn:
            conn.execute("DELETE FROM vouchers WHERE id = ?", (voucher_id,))

    def export_csv(self, path: Path, items: list[VoucherItem]) -> None:
        headers = [
            "id", "product_name", "category", "brand", "original_price", "sale_price",
            "discount_percent", "voucher_code", "platform", "product_url",
            "received_at", "expiry_date", "source_group_name", "match_score",
            "analysis_method", "is_favorite",
        ]
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(headers)
            for v in items:
                writer.writerow([getattr(v, h) for h in headers])

    def export_json(self, path: Path, items: list[VoucherItem]) -> None:
        path.write_text(
            json.dumps([v.to_dict() for v in items], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def import_json(self, path: Path) -> int:
        from app.utils.text_utils import content_hash

        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            raise ValueError("Tệp JSON danh sách voucher phải là mảng JSON [].")
        count = 0
        for item in raw:
            if not isinstance(item, dict) or not str(item.get("product_name") or "").strip():
                raise ValueError("Mỗi bản ghi voucher trong JSON phải có trường product_name.")
            msg_body = str(item.get("raw_message") or item.get("product_name") or "").strip()
            chash = str(item.get("content_hash") or content_hash(msg_body))
            v = VoucherItem(
                id=str(item.get("id") or f"vch-{uuid.uuid4().hex[:10]}"),
                product_name=str(item["product_name"]).strip(),
                category=str(item.get("category") or "Khác"),
                brand=item.get("brand"),
                original_price=int(item["original_price"]) if item.get("original_price") not in (None, "") else None,
                sale_price=int(item["sale_price"]) if item.get("sale_price") not in (None, "") else None,
                discount_percent=int(item["discount_percent"]) if item.get("discount_percent") not in (None, "") else None,
                voucher_code=item.get("voucher_code"),
                platform=item.get("platform"),
                product_url=item.get("product_url"),
                received_at=str(item.get("received_at") or utc_now_iso()),
                expiry_date=item.get("expiry_date"),
                source_group_id=str(item.get("source_group_id") or "import"),
                source_group_name=str(item.get("source_group_name") or "Nhập JSON"),
                match_score=float(item.get("match_score") or 0.6),
                analysis_method=str(item.get("analysis_method") or "IMPORT"),
                confidence=float(item.get("confidence") or 0.8),
                reason=str(item.get("reason") or "Nhập từ JSON"),
                raw_message=msg_body,
                is_favorite=bool(item.get("is_favorite", False)),
                content_hash=chash,
            )
            self.save(v)
            count += 1
        return count

    def import_csv(self, path: Path) -> int:
        from app.utils.text_utils import content_hash

        def _opt_int(val: Any) -> int | None:
            s = str(val or "").strip()
            return int(float(s)) if s else None

        count = 0
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            if not reader.fieldnames or "product_name" not in reader.fieldnames:
                raise ValueError("Tệp CSV không đúng schema (thiếu cột bắt buộc product_name).")
            for row in reader:
                pname = str(row.get("product_name") or "").strip()
                if not pname:
                    continue
                chash = content_hash(f"{pname}|{row.get('voucher_code') or ''}|{row.get('sale_price') or ''}")
                v = VoucherItem(
                    id=str(row.get("id") or f"vch-{uuid.uuid4().hex[:10]}"),
                    product_name=pname,
                    category=str(row.get("category") or "Khác"),
                    brand=row.get("brand") or None,
                    original_price=_opt_int(row.get("original_price")),
                    sale_price=_opt_int(row.get("sale_price")),
                    discount_percent=_opt_int(row.get("discount_percent")),
                    voucher_code=row.get("voucher_code") or None,
                    platform=row.get("platform") or None,
                    product_url=row.get("product_url") or None,
                    received_at=str(row.get("received_at") or utc_now_iso()),
                    expiry_date=row.get("expiry_date") or None,
                    source_group_id="import-csv",
                    source_group_name=str(row.get("source_group_name") or "Nhập CSV"),
                    match_score=float(row.get("match_score") or 0.6),
                    analysis_method=str(row.get("analysis_method") or "IMPORT"),
                    confidence=0.8,
                    reason="Nhập từ CSV",
                    raw_message=pname,
                    is_favorite=str(row.get("is_favorite") or "").lower() in ("true", "1", "yes"),
                    content_hash=chash,
                )
                self.save(v)
                count += 1
        return count


class NotificationRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def is_duplicate(self, content_hash: str, window_seconds: int = 3600) -> bool:
        cutoff = (datetime.now(timezone.utc) - timedelta(seconds=window_seconds)).replace(microsecond=0).isoformat()
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT 1 FROM notifications WHERE content_hash = ? AND received_at >= ? LIMIT 1",
                (content_hash, cutoff),
            ).fetchone()
            return row is not None

    def save(self, rec: NotificationRecord) -> None:
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO notifications(
                    id, source_app, notification_key, group_name_raw, sender_name,
                    title, content, expanded_content, content_hash, status,
                    matched_group_id, voucher_id, received_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rec.id,
                    rec.source_app,
                    rec.notification_key,
                    rec.group_name_raw,
                    rec.sender_name,
                    rec.title,
                    rec.content,
                    rec.expanded_content,
                    rec.content_hash,
                    rec.status,
                    rec.matched_group_id,
                    rec.voucher_id,
                    rec.received_at,
                ),
            )

    def list_recent(self, limit: int = 200, status_filter: str = "") -> list[dict[str, Any]]:
        where = {"processed": " WHERE status = 'PROCESSED'", "ignored": " WHERE status != 'PROCESSED'"}.get(status_filter, "")
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM notifications" + where + " ORDER BY received_at DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]


class UsageRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def get_today_usage(self) -> dict[str, int]:
        today = datetime.now(timezone.utc).date().isoformat()
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM ai_usage WHERE usage_date = ?", (today,)).fetchone()
            if not row:
                return {"call_count": 0, "cache_hits": 0, "offline_fallbacks": 0}
            return {
                "call_count": int(row["call_count"]),
                "cache_hits": int(row["cache_hits"]),
                "offline_fallbacks": int(row["offline_fallbacks"]),
            }

    def increment(self, field: str) -> None:
        if field not in ("call_count", "cache_hits", "offline_fallbacks"):
            raise ValueError("Invalid usage field")
        today = datetime.now(timezone.utc).date().isoformat()
        now = utc_now_iso()
        with self.db.connection() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO ai_usage(usage_date, call_count, cache_hits, offline_fallbacks, updated_at) VALUES (?, 0, 0, 0, ?)",
                (today, now),
            )
            conn.execute(
                f"UPDATE ai_usage SET {field} = {field} + 1, updated_at = ? WHERE usage_date = ?",
                (now, today),
            )

    def get_cached_ai(self, cache_key: str) -> dict[str, Any] | None:
        with self.db.connection() as conn:
            row = conn.execute("SELECT result_json FROM ai_cache WHERE cache_key = ?", (cache_key,)).fetchone()
            if not row:
                return None
            return json.loads(row["result_json"])

    def put_cached_ai(self, cache_key: str, result: dict[str, Any]) -> None:
        with self.db.connection() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO ai_cache(cache_key, result_json, created_at) VALUES (?, ?, ?)",
                (cache_key, json.dumps(result, ensure_ascii=False), utc_now_iso()),
            )


class SyncQueueRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def enqueue(self, entity_type: str, entity_id: str, operation: str, payload: dict[str, Any]) -> None:
        now = utc_now_iso()
        item_id = f"{entity_type}:{entity_id}"
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO sync_queue(id, entity_type, entity_id, operation, payload_json, attempts, last_error, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 0, '', ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    operation=excluded.operation,
                    payload_json=excluded.payload_json,
                    updated_at=excluded.updated_at
                """,
                (item_id, entity_type, entity_id, operation, json.dumps(payload, ensure_ascii=False), now, now),
            )

    def list_pending(self, limit: int = 50, max_attempts: int = 5) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM sync_queue WHERE attempts < ? ORDER BY created_at ASC LIMIT ?",
                (max_attempts, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def mark_done(self, item_id: str) -> None:
        with self.db.connection() as conn:
            conn.execute("DELETE FROM sync_queue WHERE id = ?", (item_id,))

    def mark_failed(self, item_id: str, error: str) -> None:
        with self.db.connection() as conn:
            conn.execute(
                "UPDATE sync_queue SET attempts = attempts + 1, last_error = ?, updated_at = ? WHERE id = ?",
                (error[:300], utc_now_iso(), item_id),
            )

    def pending_count(self, max_attempts: int = 5) -> int:
        with self.db.connection() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM sync_queue WHERE attempts < ?", (max_attempts,)).fetchone()[0])


class LogRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def write(self, level: str, component: str, message: str) -> None:
        with self.db.connection() as conn:
            conn.execute(
                "INSERT INTO logs(level, component, message, created_at) VALUES (?, ?, ?, ?)",
                (level.upper(), component, message[:1000], utc_now_iso()),
            )

    def list_recent(self, limit: int = 200) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            rows = conn.execute("SELECT * FROM logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]


class DashboardRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def get_stats(self, ai_daily_limit: int) -> DashboardStats:
        today_prefix = datetime.now(timezone.utc).date().isoformat()
        with self.db.connection() as conn:
            total_groups = conn.execute("SELECT COUNT(*) FROM groups").fetchone()[0]
            tracked_groups = conn.execute("SELECT COUNT(*) FROM groups WHERE enabled = 1").fetchone()[0]
            processed = conn.execute(
                "SELECT COUNT(*) FROM notifications WHERE status = 'PROCESSED'"
            ).fetchone()[0]
            ignored = conn.execute(
                "SELECT COUNT(*) FROM notifications WHERE status != 'PROCESSED'"
            ).fetchone()[0]
            vouchers_total = conn.execute("SELECT COUNT(*) FROM vouchers").fetchone()[0]
            vouchers_today = conn.execute(
                "SELECT COUNT(*) FROM vouchers WHERE received_at LIKE ?", (f"{today_prefix}%",)
            ).fetchone()[0]
            favorites_count = conn.execute("SELECT COUNT(*) FROM favorites").fetchone()[0]
            ai_row = conn.execute(
                "SELECT call_count FROM ai_usage WHERE usage_date = ?", (today_prefix,)
            ).fetchone()
            ai_today = int(ai_row["call_count"]) if ai_row else 0

            # Chuỗi 7 ngày gần nhất
            daily_rows = conn.execute(
                "SELECT substr(received_at, 1, 10) AS d, COUNT(*) AS c FROM vouchers GROUP BY d ORDER BY d DESC LIMIT 7"
            ).fetchall()
            daily_series = [(r["d"], int(r["c"])) for r in reversed(daily_rows)]

            cat_rows = conn.execute(
                "SELECT category, COUNT(*) AS c FROM vouchers GROUP BY category ORDER BY c DESC LIMIT 8"
            ).fetchall()
            categories = [(r["category"] or "Khác", int(r["c"])) for r in cat_rows]

        return DashboardStats(
            tracked_groups_count=int(tracked_groups),
            total_groups_count=int(total_groups),
            notifications_processed=int(processed),
            notifications_ignored=int(ignored),
            vouchers_today=int(vouchers_today),
            vouchers_total=int(vouchers_total),
            favorites_count=int(favorites_count),
            ai_calls_today=ai_today,
            ai_daily_limit=ai_daily_limit,
            daily_voucher_series=daily_series,
            category_distribution=categories,
        )
