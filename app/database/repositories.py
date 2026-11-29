"""Typed database repositories for pairing, devices, bidirectional transfers, download tokens, and settings."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from app.database.db import Database
from app.security.fingerprint import compute_device_fingerprint, sanitize_client_id


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class QuickDropRepository:
    """Data access layer over SQLite tables."""

    def __init__(self, db: Database) -> None:
        self.db = db

    # ---- Pairing Sessions ----

    def create_pairing_session(
        self,
        code_hash: str,
        ttl_seconds: int,
        revoke_existing: bool = True,
    ) -> dict[str, Any]:
        session_id = str(uuid.uuid4())
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        expires_at = (now_dt + timedelta(seconds=ttl_seconds)).isoformat()

        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE pairing_sessions SET status = 'expired' WHERE status = 'active' AND expires_at <= ?;",
                (now,),
            )
            if revoke_existing:
                conn.execute(
                    "UPDATE pairing_sessions SET status = 'revoked' WHERE status = 'active';"
                )
            conn.execute(
                """
                INSERT INTO pairing_sessions (id, code_hash, status, created_at, expires_at)
                VALUES (?, ?, 'active', ?, ?);
                """,
                (session_id, code_hash, now, expires_at),
            )
        return {
            "id": session_id,
            "status": "active",
            "created_at": now,
            "expires_at": expires_at,
        }

    def get_active_pairing_session(self) -> dict[str, Any] | None:
        now = _utc_now()
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE pairing_sessions SET status = 'expired' WHERE status = 'active' AND expires_at <= ?;",
                (now,),
            )
            row = conn.execute(
                """
                SELECT id, status, created_at, expires_at
                FROM pairing_sessions
                WHERE status = 'active' AND expires_at > ?
                ORDER BY created_at DESC
                LIMIT 1;
                """,
                (now,),
            ).fetchone()
        return dict(row) if row else None

    def revoke_active_pairing_sessions(self) -> int:
        with self.db.transaction() as conn:
            cur = conn.execute(
                "UPDATE pairing_sessions SET status = 'revoked' WHERE status = 'active';"
            )
            return cur.rowcount

    def inspect_pairing_session(self, code_hash: str) -> str:
        """Read-only check of a pairing session status without consuming it."""
        now = _utc_now()
        with self.db.read_conn() as conn:
            session = conn.execute(
                "SELECT status, expires_at FROM pairing_sessions WHERE code_hash = ?;",
                (code_hash,),
            ).fetchone()
            if session is None:
                return "invalid"
            status = session["status"]
            if status == "claimed":
                return "already_claimed"
            if status == "revoked":
                return "revoked"
            if status == "expired" or session["expires_at"] <= now:
                return "expired"
            return "active"

    def find_device_by_identity(
        self, client_id: str, device_fingerprint: str
    ) -> dict[str, Any] | None:
        """Look up an existing paired device by stable client_id or device_fingerprint."""
        clean_cid = sanitize_client_id(client_id)
        fp = (device_fingerprint or "").strip()
        with self.db.read_conn() as conn:
            if clean_cid:
                row = conn.execute(
                    """
                    SELECT * FROM devices
                    WHERE client_id = ?
                    ORDER BY is_hidden ASC, is_revoked ASC, is_connected DESC, last_seen_at DESC
                    LIMIT 1;
                    """,
                    (clean_cid,),
                ).fetchone()
                if row is not None:
                    return dict(row)
            if fp:
                row = conn.execute(
                    """
                    SELECT * FROM devices
                    WHERE device_fingerprint = ?
                    ORDER BY is_hidden ASC, is_revoked ASC, is_connected DESC, last_seen_at DESC
                    LIMIT 1;
                    """,
                    (fp,),
                ).fetchone()
                if row is not None:
                    return dict(row)
        return None

    def count_active_connected_devices(self) -> int:
        with self.db.read_conn() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM devices
                WHERE is_revoked = 0 AND is_connected = 1 AND is_hidden = 0;
                """
            ).fetchone()
        return int(row["cnt"]) if row else 0

    def claim_pairing_session_and_create_device(
        self,
        code_hash: str,
        device_name: str,
        device_type: str,
        user_agent: str,
        token_hash: str,
        token_prefix: str,
        client_ip: str,
        client_id: str = "",
        device_fingerprint: str = "",
        max_paired_devices: int = 0,
        is_temporary: bool = False,
    ) -> tuple[str, dict[str, Any] | None]:
        """Atomically validate & claim pairing code and create/update deduplicated device record."""
        now = _utc_now()
        clean_cid = sanitize_client_id(client_id)
        fp = (device_fingerprint or "").strip() or compute_device_fingerprint(
            client_id=clean_cid,
            user_agent=user_agent,
            device_type=device_type,
            client_ip=client_ip,
            device_name=device_name,
        )

        with self.db.transaction() as conn:
            session = conn.execute(
                "SELECT * FROM pairing_sessions WHERE code_hash = ?;",
                (code_hash,),
            ).fetchone()
            if session is None:
                return "invalid", None

            status = session["status"]
            if status == "claimed":
                return "already_claimed", None
            if status == "revoked":
                return "revoked", None
            if status == "expired" or session["expires_at"] <= now:
                conn.execute(
                    "UPDATE pairing_sessions SET status = 'expired' WHERE id = ? AND status = 'active';",
                    (session["id"],),
                )
                return "expired", None

            existing = None
            if clean_cid:
                existing = conn.execute(
                    """
                    SELECT * FROM devices
                    WHERE client_id = ?
                    ORDER BY is_hidden ASC, is_revoked ASC, is_connected DESC, last_seen_at DESC
                    LIMIT 1;
                    """,
                    (clean_cid,),
                ).fetchone()
            if existing is None and fp:
                existing = conn.execute(
                    """
                    SELECT * FROM devices
                    WHERE device_fingerprint = ?
                    ORDER BY is_hidden ASC, is_revoked ASC, is_connected DESC, last_seen_at DESC
                    LIMIT 1;
                    """,
                    (fp,),
                ).fetchone()

            is_already_active = (
                existing is not None
                and int(existing["is_revoked"]) == 0
                and int(existing["is_connected"]) == 1
                and int(existing["is_hidden"]) == 0
            )
            if not is_already_active and max_paired_devices > 0:
                cnt_row = conn.execute(
                    """
                    SELECT COUNT(*) AS cnt
                    FROM devices
                    WHERE is_revoked = 0 AND is_connected = 1 AND is_hidden = 0;
                    """
                ).fetchone()
                if cnt_row and int(cnt_row["cnt"]) >= max_paired_devices:
                    return "max_devices_reached", None

            device_id = existing["id"] if existing is not None else str(uuid.uuid4())
            cur = conn.execute(
                """
                UPDATE pairing_sessions
                SET status = 'claimed', claimed_at = ?, claimed_device_id = ?, client_ip = ?
                WHERE id = ? AND status = 'active' AND expires_at > ?;
                """,
                (now, device_id, client_ip, session["id"], now),
            )
            if cur.rowcount != 1:
                return "already_claimed", None

            temp_flag = 1 if is_temporary else 0
            if existing is not None:
                # Update existing device in place, invalidating any prior token_hash
                conn.execute(
                    """
                    UPDATE devices
                    SET name = ?,
                        device_type = ?,
                        user_agent = ?,
                        client_id = CASE WHEN ? != '' THEN ? ELSE client_id END,
                        device_fingerprint = ?,
                        token_hash = ?,
                        token_prefix = ?,
                        last_ip = ?,
                        is_revoked = 0,
                        is_connected = 1,
                        is_hidden = 0,
                        is_temporary = ?,
                        revoked_at = NULL,
                        last_seen_at = ?
                    WHERE id = ?;
                    """,
                    (
                        device_name,
                        device_type,
                        user_agent,
                        clean_cid,
                        clean_cid,
                        fp,
                        token_hash,
                        token_prefix,
                        client_ip,
                        temp_flag,
                        now,
                        device_id,
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO devices (
                        id, name, device_type, user_agent, client_id, device_fingerprint,
                        token_hash, token_prefix, last_ip, is_revoked, is_connected,
                        is_temporary, is_hidden, created_at, last_seen_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 1, ?, 0, ?, ?);
                    """,
                    (
                        device_id,
                        device_name,
                        device_type,
                        user_agent,
                        clean_cid,
                        fp,
                        token_hash,
                        token_prefix,
                        client_ip,
                        temp_flag,
                        now,
                        now,
                    ),
                )
            device_row = conn.execute(
                "SELECT * FROM devices WHERE id = ?;", (device_id,)
            ).fetchone()

        return "ok", dict(device_row) if device_row else None

    # ---- Devices ----

    def get_device_by_token_hash(self, token_hash: str) -> dict[str, Any] | None:
        with self.db.read_conn() as conn:
            row = conn.execute(
                "SELECT * FROM devices WHERE token_hash = ?;",
                (token_hash,),
            ).fetchone()
        return dict(row) if row else None

    def get_device_by_id(self, device_id: str) -> dict[str, Any] | None:
        with self.db.read_conn() as conn:
            row = conn.execute(
                "SELECT * FROM devices WHERE id = ?;",
                (device_id,),
            ).fetchone()
        return dict(row) if row else None

    def list_devices(self, include_hidden: bool = False) -> list[dict[str, Any]]:
        where_clause = "" if include_hidden else "WHERE is_hidden = 0"
        with self.db.read_conn() as conn:
            rows = conn.execute(
                f"""
                SELECT id, name, device_type, user_agent, client_id, device_fingerprint,
                       token_prefix, last_ip, is_revoked, is_connected, is_temporary,
                       is_hidden, created_at, last_seen_at, revoked_at
                FROM devices
                {where_clause}
                ORDER BY is_revoked ASC, is_connected DESC, last_seen_at DESC;
                """
            ).fetchall()
        return [dict(r) for r in rows]

    def touch_device_seen(self, device_id: str, client_ip: str) -> None:
        now = _utc_now()
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE devices SET last_seen_at = ?, last_ip = ? WHERE id = ?;",
                (now, client_ip, device_id),
            )

    def set_device_connected(self, device_id: str, connected: bool) -> dict[str, Any] | None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE devices SET is_connected = ? WHERE id = ? AND is_revoked = 0;",
                (1 if connected else 0, device_id),
            )
            row = conn.execute(
                """
                SELECT id, name, device_type, user_agent, client_id, device_fingerprint,
                       token_prefix, last_ip, is_revoked, is_connected, is_temporary,
                       is_hidden, created_at, last_seen_at, revoked_at
                FROM devices WHERE id = ?;
                """,
                (device_id,),
            ).fetchone()
        return dict(row) if row else None

    def revoke_device(self, device_id: str) -> dict[str, Any] | None:
        now = _utc_now()
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE devices
                SET is_revoked = 1, is_connected = 0, revoked_at = ?
                WHERE id = ?;
                """,
                (now, device_id),
            )
            row = conn.execute(
                """
                SELECT id, name, device_type, user_agent, client_id, device_fingerprint,
                       token_prefix, last_ip, is_revoked, is_connected, is_temporary,
                       is_hidden, created_at, last_seen_at, revoked_at
                FROM devices WHERE id = ?;
                """,
                (device_id,),
            ).fetchone()
        return dict(row) if row else None

    def deduplicate_devices(self) -> dict[str, int]:
        """Merge duplicate visible device rows sharing the same fingerprint/identity safely."""
        merged_groups = 0
        removed_count = 0
        with self.db.transaction() as conn:
            rows = conn.execute(
                """
                SELECT id, name, device_type, user_agent, client_id, device_fingerprint,
                       last_ip, is_revoked, is_connected, last_seen_at
                FROM devices
                WHERE is_hidden = 0
                ORDER BY is_revoked ASC, is_connected DESC, last_seen_at DESC;
                """
            ).fetchall()
            groups: dict[str, list[dict[str, Any]]] = {}
            for r in rows:
                item = dict(r)
                fp = (item.get("device_fingerprint") or "").strip()
                if not fp:
                    fp = compute_device_fingerprint(
                        client_id=item.get("client_id") or "",
                        user_agent=item.get("user_agent") or "",
                        device_type=item.get("device_type") or "iOS",
                        client_ip=item.get("last_ip") or "",
                        device_name=item.get("name") or "",
                    )
                    conn.execute(
                        "UPDATE devices SET device_fingerprint = ? WHERE id = ?;",
                        (fp, item["id"]),
                    )
                groups.setdefault(fp, []).append(item)

            for items in groups.values():
                if len(items) <= 1:
                    continue
                merged_groups += 1
                winner_id = items[0]["id"]
                for dup in items[1:]:
                    dup_id = dup["id"]
                    conn.execute(
                        "UPDATE transfers SET device_id = ? WHERE device_id = ?;",
                        (winner_id, dup_id),
                    )
                    conn.execute(
                        "UPDATE transfer_files SET device_id = ? WHERE device_id = ?;",
                        (winner_id, dup_id),
                    )
                    conn.execute(
                        "UPDATE download_tokens SET device_id = ? WHERE device_id = ?;",
                        (winner_id, dup_id),
                    )
                    conn.execute(
                        "UPDATE pairing_sessions SET claimed_device_id = ? WHERE claimed_device_id = ?;",
                        (winner_id, dup_id),
                    )
                    conn.execute("DELETE FROM devices WHERE id = ?;", (dup_id,))
                    removed_count += 1
        return {"merged_groups": merged_groups, "removed_count": removed_count}

    def clear_all_devices(self) -> dict[str, int]:
        """Revoke all devices, delete unreferenced rows, and hide any FK-referenced rows."""
        now = _utc_now()
        deleted_count = 0
        archived_count = 0
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE devices
                SET is_revoked = 1, is_connected = 0,
                    revoked_at = COALESCE(revoked_at, ?)
                WHERE is_hidden = 0;
                """,
                (now,),
            )
            conn.execute("DELETE FROM download_tokens;")

            visible_ids = [
                r["id"]
                for r in conn.execute("SELECT id FROM devices WHERE is_hidden = 0;").fetchall()
            ]
            for dev_id in visible_ids:
                has_ref = conn.execute(
                    """
                    SELECT 1 FROM transfers WHERE device_id = ?
                    UNION ALL
                    SELECT 1 FROM transfer_files WHERE device_id = ?
                    LIMIT 1;
                    """,
                    (dev_id, dev_id),
                ).fetchone()
                if has_ref:
                    conn.execute("UPDATE devices SET is_hidden = 1 WHERE id = ?;", (dev_id,))
                    archived_count += 1
                else:
                    conn.execute(
                        "UPDATE pairing_sessions SET claimed_device_id = NULL WHERE claimed_device_id = ?;",
                        (dev_id,),
                    )
                    conn.execute("DELETE FROM devices WHERE id = ?;", (dev_id,))
                    deleted_count += 1

        return {
            "deleted_count": deleted_count,
            "archived_count": archived_count,
            "total_cleared": deleted_count + archived_count,
        }

    def revoke_idle_devices(self, idle_timeout_minutes: int) -> list[dict[str, Any]]:
        """Auto-revoke connected devices idle longer than idle_timeout_minutes."""
        if idle_timeout_minutes <= 0:
            return []
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        cutoff = (now_dt - timedelta(minutes=idle_timeout_minutes)).isoformat()
        revoked_rows: list[dict[str, Any]] = []
        with self.db.transaction() as conn:
            targets = conn.execute(
                """
                SELECT id, name, device_type, last_ip
                FROM devices
                WHERE is_revoked = 0 AND is_connected = 1 AND is_hidden = 0 AND last_seen_at < ?;
                """,
                (cutoff,),
            ).fetchall()
            for r in targets:
                conn.execute(
                    """
                    UPDATE devices
                    SET is_revoked = 1, is_connected = 0, revoked_at = ?
                    WHERE id = ?;
                    """,
                    (now, r["id"]),
                )
                revoked_rows.append(dict(r))
        return revoked_rows

    def revoke_temporary_devices(self) -> int:
        """Revoke all temporary Cafe Mode devices (called on app shutdown or mode exit)."""
        now = _utc_now()
        with self.db.transaction() as conn:
            cur = conn.execute(
                """
                UPDATE devices
                SET is_revoked = 1, is_connected = 0, revoked_at = COALESCE(revoked_at, ?)
                WHERE is_temporary = 1 AND is_revoked = 0;
                """,
                (now,),
            )
            return cur.rowcount

    # ---- Transfers & Transfer Files (Inbound + Outbound) ----

    def create_transfer(
        self,
        device_id: str,
        source: str,
        client_ip: str,
        batch_key: str | None = None,
        direction: str = "iphone_to_pc",
        source_device: str = "iPhone",
        destination_device: str = "Windows PC",
        quality_mode: str = "original",
        status: str = "in_progress",
        expires_at: str | None = None,
    ) -> dict[str, Any]:
        transfer_id = str(uuid.uuid4())
        now = _utc_now()
        key = batch_key or transfer_id
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO transfers (
                    id, batch_key, device_id, direction, source_device, destination_device,
                    source, quality_mode, status, total_files, completed_files,
                    original_total_bytes, total_bytes, client_ip, expires_at, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 0, 0, ?, ?, ?);
                """,
                (
                    transfer_id,
                    key,
                    device_id,
                    direction,
                    source_device,
                    destination_device,
                    source,
                    quality_mode,
                    status,
                    client_ip,
                    expires_at,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM transfers WHERE id = ?;", (transfer_id,)).fetchone()
        return dict(row)

    def finalize_transfer(
        self,
        transfer_id: str,
        total_files: int,
        completed_files: int,
        total_bytes: int,
        status: str,
        error_message: str | None = None,
        original_total_bytes: int | None = None,
    ) -> None:
        now = _utc_now()
        orig_bytes = total_bytes if original_total_bytes is None else original_total_bytes
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE transfers
                SET status = ?, total_files = ?, completed_files = ?,
                    original_total_bytes = ?, total_bytes = ?, error_message = ?, completed_at = ?
                WHERE id = ?;
                """,
                (
                    status,
                    total_files,
                    completed_files,
                    orig_bytes,
                    total_bytes,
                    error_message,
                    now,
                    transfer_id,
                ),
            )

    def create_file_record(
        self,
        file_id: str,
        transfer_id: str,
        device_id: str,
        original_filename: str,
        stored_filename: str,
        category: str,
        mime_type: str,
        extension: str,
        storage_path: str,
        direction: str = "iphone_to_pc",
        quality_mode: str = "original",
        status: str = "receiving",
        original_size_bytes: int = 0,
        size_bytes: int = 0,
        compression_ratio: float = 0.0,
        sha256: str = "",
    ) -> dict[str, Any]:
        now = _utc_now()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO transfer_files (
                    id, transfer_id, device_id, direction, original_filename, stored_filename,
                    category, mime_type, extension, original_size_bytes, size_bytes,
                    quality_mode, compression_ratio, sha256, storage_path,
                    status, transfer_speed_bps, received_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0.0, ?);
                """,
                (
                    file_id,
                    transfer_id,
                    device_id,
                    direction,
                    original_filename,
                    stored_filename,
                    category,
                    mime_type,
                    extension,
                    original_size_bytes,
                    size_bytes,
                    quality_mode,
                    compression_ratio,
                    sha256,
                    storage_path,
                    status,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM transfer_files WHERE id = ?;", (file_id,)).fetchone()
        return dict(row)

    def complete_file_record(
        self,
        file_id: str,
        stored_filename: str,
        storage_path: str,
        size_bytes: int,
        sha256: str,
        transfer_speed_bps: float,
        original_size_bytes: int | None = None,
        quality_mode: str = "original",
        compression_ratio: float = 0.0,
        mime_type: str | None = None,
        extension: str | None = None,
        category: str | None = None,
    ) -> dict[str, Any]:
        now = _utc_now()
        orig_bytes = size_bytes if original_size_bytes is None else original_size_bytes
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE transfer_files
                SET stored_filename = ?, storage_path = ?, original_size_bytes = ?,
                    size_bytes = ?, quality_mode = ?, compression_ratio = ?,
                    category = COALESCE(?, category),
                    mime_type = COALESCE(?, mime_type),
                    extension = COALESCE(?, extension),
                    sha256 = ?, transfer_speed_bps = ?, status = 'completed',
                    received_at = ?, completed_at = ?
                WHERE id = ?;
                """,
                (
                    stored_filename,
                    storage_path,
                    orig_bytes,
                    size_bytes,
                    quality_mode,
                    compression_ratio,
                    category,
                    mime_type,
                    extension,
                    sha256,
                    transfer_speed_bps,
                    now,
                    now,
                    file_id,
                ),
            )
            row = conn.execute(
                """
                SELECT tf.*, d.name AS device_name,
                       t.source_device, t.destination_device
                FROM transfer_files tf
                LEFT JOIN devices d ON d.id = tf.device_id
                LEFT JOIN transfers t ON t.id = tf.transfer_id
                WHERE tf.id = ?;
                """,
                (file_id,),
            ).fetchone()
        return dict(row)

    def fail_file_record(
        self,
        file_id: str,
        status: str,
        error_message: str,
        size_bytes: int = 0,
    ) -> None:
        now = _utc_now()
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE transfer_files
                SET status = ?, error_message = ?, size_bytes = ?, completed_at = ?
                WHERE id = ?;
                """,
                (status, error_message, size_bytes, now, file_id),
            )

    def mark_file_deleted(self, file_id: str) -> bool:
        with self.db.transaction() as conn:
            cur = conn.execute(
                "UPDATE transfer_files SET status = 'deleted' WHERE id = ? AND status != 'deleted';",
                (file_id,),
            )
            return cur.rowcount > 0

    def get_file_by_id(self, file_id: str) -> dict[str, Any] | None:
        with self.db.read_conn() as conn:
            row = conn.execute(
                """
                SELECT tf.*, d.name AS device_name,
                       t.source_device, t.destination_device
                FROM transfer_files tf
                LEFT JOIN devices d ON d.id = tf.device_id
                LEFT JOIN transfers t ON t.id = tf.transfer_id
                WHERE tf.id = ?;
                """,
                (file_id,),
            ).fetchone()
        return dict(row) if row else None

    def query_files(
        self,
        q: str = "",
        category: str = "all",
        status: str = "all",
        device_id: str = "",
        direction: str = "all",
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        where: list[str] = ["tf.status != 'deleted'"]
        params: list[Any] = []

        if q.strip():
            where.append("(tf.original_filename LIKE ? OR tf.stored_filename LIKE ?)")
            like_q = f"%{q.strip()}%"
            params.extend([like_q, like_q])
        if category and category != "all":
            where.append("tf.category = ?")
            params.append(category)
        if status and status != "all":
            where.append("tf.status = ?")
            params.append(status)
        if device_id.strip():
            where.append("tf.device_id = ?")
            params.append(device_id.strip())
        if direction and direction != "all":
            where.append("tf.direction = ?")
            params.append(direction)

        where_sql = " AND ".join(where)
        with self.db.read_conn() as conn:
            count_row = conn.execute(
                f"SELECT COUNT(*) AS cnt FROM transfer_files tf WHERE {where_sql};",
                params,
            ).fetchone()
            total = int(count_row["cnt"]) if count_row else 0

            rows = conn.execute(
                f"""
                SELECT tf.*, d.name AS device_name,
                       t.source_device, t.destination_device
                FROM transfer_files tf
                LEFT JOIN devices d ON d.id = tf.device_id
                LEFT JOIN transfers t ON t.id = tf.transfer_id
                WHERE {where_sql}
                ORDER BY tf.received_at DESC
                LIMIT ? OFFSET ?;
                """,
                [*params, limit, offset],
            ).fetchall()

        return [dict(r) for r in rows], total

    # ---- Outbound (Windows -> iPhone) Transfer Lifecycle ----

    def create_outbound_transfer(
        self,
        transfer_id: str,
        device_id: str,
        source_device: str,
        destination_device: str,
        quality_mode: str,
        total_files: int,
        original_total_bytes: int,
        total_bytes: int,
        expires_at: str,
        files_meta: list[dict[str, Any]],
    ) -> dict[str, Any]:
        now = _utc_now()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO transfers (
                    id, batch_key, device_id, direction, source_device, destination_device,
                    source, quality_mode, status, total_files, completed_files,
                    original_total_bytes, total_bytes, client_ip, expires_at, created_at
                )
                VALUES (?, ?, ?, 'pc_to_iphone', ?, ?, 'desktop_ui', ?, 'pending', ?, 0, ?, ?, '127.0.0.1', ?, ?);
                """,
                (
                    transfer_id,
                    transfer_id,
                    device_id,
                    source_device,
                    destination_device,
                    quality_mode,
                    total_files,
                    original_total_bytes,
                    total_bytes,
                    expires_at,
                    now,
                ),
            )
            for f in files_meta:
                conn.execute(
                    """
                    INSERT INTO transfer_files (
                        id, transfer_id, device_id, direction, original_filename, stored_filename,
                        category, mime_type, extension, original_size_bytes, size_bytes,
                        quality_mode, compression_ratio, sha256, storage_path,
                        status, transfer_speed_bps, received_at
                    )
                    VALUES (?, ?, ?, 'pc_to_iphone', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', 0.0, ?);
                    """,
                    (
                        f["id"],
                        transfer_id,
                        device_id,
                        f["original_filename"],
                        f["stored_filename"],
                        f["category"],
                        f["mime_type"],
                        f["extension"],
                        f["original_size_bytes"],
                        f["size_bytes"],
                        quality_mode,
                        f["compression_ratio"],
                        f["sha256"],
                        f["storage_path"],
                        now,
                    ),
                )
        result = self.get_transfer_by_id(transfer_id)
        assert result is not None
        return result

    def get_transfer_by_id(self, transfer_id: str) -> dict[str, Any] | None:
        with self.db.read_conn() as conn:
            row = conn.execute(
                """
                SELECT t.*, d.name AS device_name
                FROM transfers t
                LEFT JOIN devices d ON d.id = t.device_id
                WHERE t.id = ?;
                """,
                (transfer_id,),
            ).fetchone()
            if row is None:
                return None
            files = conn.execute(
                """
                SELECT id, transfer_id, device_id, direction, original_filename, stored_filename,
                       category, mime_type, extension, original_size_bytes, size_bytes,
                       quality_mode, compression_ratio, sha256, storage_path, status,
                       transfer_speed_bps, error_message, received_at, completed_at
                FROM transfer_files
                WHERE transfer_id = ?
                ORDER BY rowid ASC;
                """,
                (transfer_id,),
            ).fetchall()
        data = dict(row)
        data["files"] = [dict(f) for f in files]
        return data

    def expire_stale_outbound_transfers(self) -> list[str]:
        now = _utc_now()
        with self.db.transaction() as conn:
            rows = conn.execute(
                """
                SELECT id FROM transfers
                WHERE direction = 'pc_to_iphone' AND status = 'pending'
                  AND expires_at IS NOT NULL AND expires_at <= ?;
                """,
                (now,),
            ).fetchall()
            expired_ids = [r["id"] for r in rows]
            if expired_ids:
                placeholders = ",".join("?" for _ in expired_ids)
                conn.execute(
                    f"""
                    UPDATE transfers
                    SET status = 'cancelled', error_message = 'Transfer approval expired.', completed_at = ?
                    WHERE id IN ({placeholders});
                    """,
                    [now, *expired_ids],
                )
                conn.execute(
                    f"""
                    UPDATE transfer_files
                    SET status = 'cancelled', error_message = 'Transfer approval expired.', completed_at = ?
                    WHERE transfer_id IN ({placeholders}) AND status = 'pending';
                    """,
                    [now, *expired_ids],
                )
        return expired_ids

    def list_outbound_transfers(
        self,
        device_id: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        self.expire_stale_outbound_transfers()
        where = ["t.direction = 'pc_to_iphone'"]
        params: list[Any] = []
        if device_id:
            where.append("t.device_id = ?")
            params.append(device_id)
        where_sql = " AND ".join(where)

        with self.db.read_conn() as conn:
            t_rows = conn.execute(
                f"""
                SELECT t.*, d.name AS device_name
                FROM transfers t
                LEFT JOIN devices d ON d.id = t.device_id
                WHERE {where_sql}
                ORDER BY t.created_at DESC
                LIMIT ?;
                """,
                [*params, limit],
            ).fetchall()
            transfers = [dict(r) for r in t_rows]
            if not transfers:
                return []

            ids = [t["id"] for t in transfers]
            placeholders = ",".join("?" for _ in ids)
            f_rows = conn.execute(
                f"""
                SELECT id, transfer_id, device_id, direction, original_filename, stored_filename,
                       category, mime_type, extension, original_size_bytes, size_bytes,
                       quality_mode, compression_ratio, sha256, storage_path, status,
                       transfer_speed_bps, error_message, received_at, completed_at
                FROM transfer_files
                WHERE transfer_id IN ({placeholders}) AND status != 'deleted'
                ORDER BY rowid ASC;
                """,
                ids,
            ).fetchall()

        by_tid: dict[str, list[dict[str, Any]]] = {}
        for f in f_rows:
            fd = dict(f)
            by_tid.setdefault(fd["transfer_id"], []).append(fd)
        for t in transfers:
            t["files"] = by_tid.get(t["id"], [])
        return transfers

    def update_outbound_transfer_status(
        self,
        transfer_id: str,
        new_status: str,
        file_status: str | None = None,
        error_message: str | None = None,
    ) -> dict[str, Any] | None:
        now = _utc_now()
        terminal = new_status in ("completed", "failed", "cancelled", "declined")
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE transfers
                SET status = ?, error_message = ?,
                    completed_at = CASE WHEN ? THEN ? ELSE completed_at END
                WHERE id = ?;
                """,
                (new_status, error_message, 1 if terminal else 0, now, transfer_id),
            )
            if file_status is not None:
                conn.execute(
                    """
                    UPDATE transfer_files
                    SET status = ?, error_message = ?,
                        completed_at = CASE WHEN ? THEN ? ELSE completed_at END
                    WHERE transfer_id = ? AND status NOT IN ('completed', 'deleted');
                    """,
                    (file_status, error_message, 1 if terminal else 0, now, transfer_id),
                )
        return self.get_transfer_by_id(transfer_id)

    def update_outbound_file_progress(
        self,
        file_id: str,
        status: str,
        speed_bps: float | None = None,
        error_message: str | None = None,
    ) -> dict[str, Any] | None:
        now = _utc_now()
        with self.db.transaction() as conn:
            if status == "completed":
                conn.execute(
                    """
                    UPDATE transfer_files
                    SET status = 'completed', transfer_speed_bps = COALESCE(?, transfer_speed_bps),
                        completed_at = ?
                    WHERE id = ?;
                    """,
                    (speed_bps, now, file_id),
                )
            elif status in ("failed", "cancelled"):
                conn.execute(
                    """
                    UPDATE transfer_files
                    SET status = ?, error_message = ?, completed_at = ?
                    WHERE id = ?;
                    """,
                    (status, error_message, now, file_id),
                )
            else:
                conn.execute(
                    "UPDATE transfer_files SET status = ? WHERE id = ?;",
                    (status, file_id),
                )
        return self.get_file_by_id(file_id)

    def recompute_outbound_transfer_completion(self, transfer_id: str) -> dict[str, Any] | None:
        now = _utc_now()
        with self.db.transaction() as conn:
            rows = conn.execute(
                "SELECT status FROM transfer_files WHERE transfer_id = ? AND status != 'deleted';",
                (transfer_id,),
            ).fetchall()
            if not rows:
                return self.get_transfer_by_id(transfer_id)
            statuses = [r["status"] for r in rows]
            completed_count = sum(1 for s in statuses if s == "completed")
            if all(s == "completed" for s in statuses):
                conn.execute(
                    """
                    UPDATE transfers
                    SET status = 'completed', completed_files = ?, completed_at = ?
                    WHERE id = ? AND status NOT IN ('cancelled', 'declined');
                    """,
                    (completed_count, now, transfer_id),
                )
            elif any(s == "transferring" for s in statuses) or completed_count > 0:
                conn.execute(
                    """
                    UPDATE transfers
                    SET status = 'transferring', completed_files = ?
                    WHERE id = ? AND status IN ('pending', 'accepted', 'transferring');
                    """,
                    (completed_count, transfer_id),
                )
        return self.get_transfer_by_id(transfer_id)

    # ---- Short-Lived Download Tokens ----

    def create_download_token(
        self,
        token_hash: str,
        transfer_id: str,
        device_id: str,
        ttl_seconds: int = 600,
        file_id: str | None = None,
    ) -> dict[str, Any]:
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        expires_at = (now_dt + timedelta(seconds=ttl_seconds)).isoformat()
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM download_tokens WHERE expires_at <= ?;", (now,))
            conn.execute(
                """
                INSERT INTO download_tokens (token_hash, transfer_id, file_id, device_id, expires_at, created_at)
                VALUES (?, ?, ?, ?, ?, ?);
                """,
                (token_hash, transfer_id, file_id, device_id, expires_at, now),
            )
        return {"transfer_id": transfer_id, "expires_at": expires_at}

    def validate_download_token(
        self,
        token_hash: str,
        transfer_id: str,
        file_id: str,
    ) -> dict[str, Any] | None:
        now = _utc_now()
        with self.db.read_conn() as conn:
            row = conn.execute(
                """
                SELECT dt.*, d.is_revoked, d.is_connected
                FROM download_tokens dt
                JOIN devices d ON d.id = dt.device_id
                WHERE dt.token_hash = ?
                  AND dt.transfer_id = ?
                  AND (dt.file_id IS NULL OR dt.file_id = ?)
                  AND dt.expires_at > ?;
                """,
                (token_hash, transfer_id, file_id, now),
            ).fetchone()
        if row is None:
            return None
        if int(row["is_revoked"]) == 1 or int(row["is_connected"]) == 0:
            return None
        return dict(row)

    def revoke_download_tokens_for_transfer(self, transfer_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM download_tokens WHERE transfer_id = ?;", (transfer_id,))

    def get_dashboard_stats(self) -> dict[str, Any]:
        local_today = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
        today_utc_iso = local_today.astimezone(timezone.utc).isoformat()

        with self.db.read_conn() as conn:
            today_row = conn.execute(
                """
                SELECT COUNT(*) AS files_today,
                       COALESCE(SUM(size_bytes), 0) AS bytes_today,
                       COALESCE(SUM(original_size_bytes), 0) AS orig_bytes_today
                FROM transfer_files
                WHERE status = 'completed' AND received_at >= ?;
                """,
                (today_utc_iso,),
            ).fetchone()
            total_row = conn.execute(
                """
                SELECT COUNT(*) AS total_files,
                       COALESCE(SUM(size_bytes), 0) AS total_bytes,
                       COALESCE(SUM(original_size_bytes), 0) AS original_total_bytes
                FROM transfer_files
                WHERE status = 'completed';
                """
            ).fetchone()
            dev_row = conn.execute(
                """
                SELECT COUNT(*) AS connected_devices
                FROM devices
                WHERE is_revoked = 0 AND is_connected = 1 AND is_hidden = 0;
                """
            ).fetchone()

        total_bytes = int(total_row["total_bytes"])
        orig_total = int(total_row["original_total_bytes"])
        return {
            "files_today": int(today_row["files_today"]),
            "bytes_today": int(today_row["bytes_today"]),
            "total_files": int(total_row["total_files"]),
            "total_bytes": total_bytes,
            "bytes_saved_total": max(0, orig_total - total_bytes),
            "connected_devices": int(dev_row["connected_devices"]),
        }

    # ---- Settings ----

    def get_all_settings(self) -> dict[str, str]:
        with self.db.read_conn() as conn:
            rows = conn.execute("SELECT key, value FROM settings;").fetchall()
        return {r["key"]: r["value"] for r in rows}

    def set_settings(self, items: dict[str, str]) -> None:
        now = _utc_now()
        with self.db.transaction() as conn:
            for key, value in items.items():
                conn.execute(
                    """
                    INSERT INTO settings (key, value, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at;
                    """,
                    (key, str(value), now),
                )
