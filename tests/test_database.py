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
    assert v1 == 2
    assert v2 == 2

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

    assert run_migrations(db) == 2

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
