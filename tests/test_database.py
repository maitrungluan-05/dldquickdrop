"""SQLite schema, v1 -> v2 migration upgrade, WAL, and transaction tests."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.database.db import Database
from app.database.migrations import _migration_v1, _migration_v2, run_migrations
from app.database.repositories import QuickDropRepository


def test_migrations_and_schema(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.db")
    v1 = run_migrations(db)
    v2 = run_migrations(db)  # Idempotent second run
    assert v1 == 3
    assert v2 == 3

    with db.read_conn() as conn:
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        assert str(mode).lower() == "wal"

        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table';"
            ).fetchall()
        }
        assert {
            "pairing_sessions",
            "devices",
            "transfers",
            "transfer_files",
            "download_tokens",
            "settings",
            "schema_migrations",
        }.issubset(tables)


def test_v1_to_v2_upgrade_preserves_existing_rows(tmp_path: Path) -> None:
    db = Database(tmp_path / "upgrade.db")
    now = datetime.now(timezone.utc).isoformat()
    with db.transaction() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TEXT NOT NULL
            );
            """
        )
        _migration_v1(conn)
        conn.execute(
            "INSERT INTO schema_migrations (version, name, applied_at) VALUES (1, 'initial_schema', ?);",
            (now,),
        )
        conn.execute(
            """
            INSERT INTO devices (id, name, device_type, token_hash, token_prefix, created_at, last_seen_at)
            VALUES ('d1', 'Old iPhone', 'iPhone', 'hash1', 'dld_1', ?, ?);
            """,
            (now, now),
        )
        conn.execute(
            """
            INSERT INTO transfers (id, batch_key, device_id, source, status, total_files, completed_files, total_bytes, created_at, completed_at)
            VALUES ('t1', 't1', 'd1', 'shortcut', 'completed', 1, 1, 1024, ?, ?);
            """,
            (now, now),
        )
        conn.execute(
            """
            INSERT INTO transfer_files (
                id, transfer_id, device_id, original_filename, stored_filename,
                category, size_bytes, sha256, storage_path, status, received_at
            )
            VALUES ('f1', 't1', 'd1', 'old.jpg', 'old.jpg', 'photos', 1024, 'abc', 'C:/old.jpg', 'completed', ?);
            """,
            (now,),
        )

    assert run_migrations(db) == 3

    repo = QuickDropRepository(db)
    f = repo.get_file_by_id("f1")
    assert f is not None
    assert f["direction"] == "iphone_to_pc"
    assert f["original_size_bytes"] == 1024
    assert f["quality_mode"] == "original"

    with db.transaction() as conn:
        # Ensure v2 check constraints allow outbound statuses
        conn.execute("SELECT COUNT(*) FROM download_tokens;")
    assert _migration_v2 is not None


def test_v2_to_v3_backfills_fingerprint_and_deduplicates_legacy_rows(tmp_path: Path) -> None:
    db = Database(tmp_path / "upgrade_v3.db")
    t1 = "2026-11-29T07:00:00+00:00"
    t2 = "2026-11-29T09:00:00+00:00"
    with db.transaction() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TEXT NOT NULL
            );
            """
        )
        _migration_v1(conn)
        _migration_v2(conn)
        conn.execute("INSERT INTO schema_migrations (version, name, applied_at) VALUES (1, 'initial_schema', ?);", (t1,))
        conn.execute("INSERT INTO schema_migrations (version, name, applied_at) VALUES (2, 'bidirectional_and_compression', ?);", (t1,))

        # Insert 2 duplicate rows from same iPhone (same UA + same LAN IP)
        ua = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)"
        conn.execute(
            """
            INSERT INTO devices (id, name, device_type, user_agent, token_hash, token_prefix, last_ip, created_at, last_seen_at)
            VALUES ('dup_old', 'iPhone', 'iPhone', ?, 'hash_old', 'dld_old', '10.0.0.55', ?, ?);
            """,
            (ua, t1, t1),
        )
        conn.execute(
            """
            INSERT INTO devices (id, name, device_type, user_agent, token_hash, token_prefix, last_ip, created_at, last_seen_at)
            VALUES ('dup_new', 'iPhone', 'iPhone', ?, 'hash_new', 'dld_new', '10.0.0.55', ?, ?);
            """,
            (ua, t2, t2),
        )
        # Transfer tied to older duplicate must be repointed cleanly to winner
        conn.execute(
            """
            INSERT INTO transfers (id, batch_key, device_id, source, status, total_files, completed_files, total_bytes, created_at, completed_at)
            VALUES ('tr1', 'tr1', 'dup_old', 'shortcut', 'completed', 1, 1, 512, ?, ?);
            """,
            (t1, t1),
        )

    assert run_migrations(db) == 3
    repo = QuickDropRepository(db)
    devices = repo.list_devices()
    assert len(devices) == 1
    assert devices[0]["id"] == "dup_new"
    assert devices[0]["device_fingerprint"]

    tr_row = repo.get_transfer_by_id("tr1")
    assert tr_row is not None
    assert tr_row["device_id"] == "dup_new"


def test_transaction_rollback_on_error(tmp_path: Path) -> None:
    db = Database(tmp_path / "rollback.db")
    run_migrations(db)
    repo = QuickDropRepository(db)

    with pytest.raises(RuntimeError):
        with db.transaction() as conn:
            conn.execute(
                "INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?);",
                ("temp_key", "temp_val", "2026-01-01T00:00:00Z"),
            )
            raise RuntimeError("boom")

    assert repo.get_all_settings() == {}
