"""Versioned SQLite schema migrations."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from app.database.db import Database


def _migration_v1(conn: sqlite3.Connection) -> None:
    statements = [
        """
        CREATE TABLE IF NOT EXISTS pairing_sessions (
            id TEXT PRIMARY KEY,
            code_hash TEXT NOT NULL UNIQUE,
            status TEXT NOT NULL CHECK(status IN ('active', 'claimed', 'expired', 'revoked')),
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            claimed_at TEXT,
            claimed_device_id TEXT,
            client_ip TEXT
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_pairing_status_expires ON pairing_sessions (status, expires_at);",
        """
        CREATE TABLE IF NOT EXISTS devices (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            device_type TEXT NOT NULL DEFAULT 'iOS',
            user_agent TEXT NOT NULL DEFAULT '',
            token_hash TEXT NOT NULL UNIQUE,
            token_prefix TEXT NOT NULL,
            last_ip TEXT NOT NULL DEFAULT '',
            is_revoked INTEGER NOT NULL DEFAULT 0,
            is_connected INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            last_seen_at TEXT NOT NULL,
            revoked_at TEXT
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_devices_token_hash ON devices (token_hash);",
        "CREATE INDEX IF NOT EXISTS idx_devices_active ON devices (is_revoked, is_connected, last_seen_at);",
        """
        CREATE TABLE IF NOT EXISTS transfers (
            id TEXT PRIMARY KEY,
            batch_key TEXT NOT NULL,
            device_id TEXT NOT NULL REFERENCES devices(id),
            source TEXT NOT NULL DEFAULT 'shortcut',
            status TEXT NOT NULL CHECK(status IN ('in_progress', 'completed', 'partial', 'failed', 'cancelled')),
            total_files INTEGER NOT NULL DEFAULT 0,
            completed_files INTEGER NOT NULL DEFAULT 0,
            total_bytes INTEGER NOT NULL DEFAULT 0,
            client_ip TEXT NOT NULL DEFAULT '',
            error_message TEXT,
            created_at TEXT NOT NULL,
            completed_at TEXT
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_transfers_created_at ON transfers (created_at DESC);",
        "CREATE INDEX IF NOT EXISTS idx_transfers_device ON transfers (device_id, created_at DESC);",
        "CREATE INDEX IF NOT EXISTS idx_transfers_batch_key ON transfers (batch_key);",
        """
        CREATE TABLE IF NOT EXISTS transfer_files (
            id TEXT PRIMARY KEY,
            transfer_id TEXT NOT NULL REFERENCES transfers(id) ON DELETE CASCADE,
            device_id TEXT NOT NULL REFERENCES devices(id),
            original_filename TEXT NOT NULL,
            stored_filename TEXT NOT NULL,
            category TEXT NOT NULL CHECK(category IN ('photos', 'videos', 'files')),
            mime_type TEXT NOT NULL DEFAULT 'application/octet-stream',
            extension TEXT NOT NULL DEFAULT '',
            size_bytes INTEGER NOT NULL DEFAULT 0,
            sha256 TEXT NOT NULL DEFAULT '',
            storage_path TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('receiving', 'completed', 'failed', 'cancelled', 'deleted')),
            transfer_speed_bps REAL NOT NULL DEFAULT 0.0,
            error_message TEXT,
            received_at TEXT NOT NULL
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_transfer_files_received ON transfer_files (received_at DESC);",
        "CREATE INDEX IF NOT EXISTS idx_transfer_files_transfer_id ON transfer_files (transfer_id);",
        "CREATE INDEX IF NOT EXISTS idx_transfer_files_cat_status ON transfer_files (category, status);",
        "CREATE INDEX IF NOT EXISTS idx_transfer_files_name ON transfer_files (original_filename);",
        """
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """,
    ]
    for stmt in statements:
        conn.execute(stmt)


def _migration_v2(conn: sqlite3.Connection) -> None:
    """Upgrade schema for bidirectional transfers, compression metrics, and download tokens."""
    statements = [
        """
        CREATE TABLE transfers_new (
            id TEXT PRIMARY KEY,
            batch_key TEXT NOT NULL,
            device_id TEXT NOT NULL REFERENCES devices(id),
            direction TEXT NOT NULL DEFAULT 'iphone_to_pc' CHECK(direction IN ('iphone_to_pc', 'pc_to_iphone')),
            source_device TEXT NOT NULL DEFAULT 'iPhone',
            destination_device TEXT NOT NULL DEFAULT 'Windows PC',
            source TEXT NOT NULL DEFAULT 'shortcut',
            quality_mode TEXT NOT NULL DEFAULT 'original' CHECK(quality_mode IN ('original', 'optimized')),
            status TEXT NOT NULL CHECK(status IN (
                'pending', 'accepted', 'transferring', 'in_progress',
                'completed', 'partial', 'failed', 'cancelled', 'declined'
            )),
            total_files INTEGER NOT NULL DEFAULT 0,
            completed_files INTEGER NOT NULL DEFAULT 0,
            original_total_bytes INTEGER NOT NULL DEFAULT 0,
            total_bytes INTEGER NOT NULL DEFAULT 0,
            client_ip TEXT NOT NULL DEFAULT '',
            error_message TEXT,
            expires_at TEXT,
            created_at TEXT NOT NULL,
            completed_at TEXT
        );
        """,
        """
        INSERT INTO transfers_new (
            id, batch_key, device_id, direction, source_device, destination_device,
            source, quality_mode, status, total_files, completed_files,
            original_total_bytes, total_bytes, client_ip, error_message, created_at, completed_at
        )
        SELECT
            t.id,
            t.batch_key,
            t.device_id,
            'iphone_to_pc',
            COALESCE((SELECT d.name FROM devices d WHERE d.id = t.device_id), 'iPhone'),
            'Windows PC',
            t.source,
            'original',
            t.status,
            t.total_files,
            t.completed_files,
            t.total_bytes,
            t.total_bytes,
            t.client_ip,
            t.error_message,
            t.created_at,
            t.completed_at
        FROM transfers t;
        """,
        """
        CREATE TABLE transfer_files_new (
            id TEXT PRIMARY KEY,
            transfer_id TEXT NOT NULL REFERENCES transfers_new(id) ON DELETE CASCADE,
            device_id TEXT NOT NULL REFERENCES devices(id),
            direction TEXT NOT NULL DEFAULT 'iphone_to_pc' CHECK(direction IN ('iphone_to_pc', 'pc_to_iphone')),
            original_filename TEXT NOT NULL,
            stored_filename TEXT NOT NULL,
            category TEXT NOT NULL CHECK(category IN ('photos', 'videos', 'files')),
            mime_type TEXT NOT NULL DEFAULT 'application/octet-stream',
            extension TEXT NOT NULL DEFAULT '',
            original_size_bytes INTEGER NOT NULL DEFAULT 0,
            size_bytes INTEGER NOT NULL DEFAULT 0,
            quality_mode TEXT NOT NULL DEFAULT 'original' CHECK(quality_mode IN ('original', 'optimized')),
            compression_ratio REAL NOT NULL DEFAULT 0.0,
            sha256 TEXT NOT NULL DEFAULT '',
            storage_path TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN (
                'pending', 'accepted', 'receiving', 'transferring',
                'completed', 'failed', 'cancelled', 'declined', 'deleted'
            )),
            transfer_speed_bps REAL NOT NULL DEFAULT 0.0,
            error_message TEXT,
            received_at TEXT NOT NULL,
            completed_at TEXT
        );
        """,
        """
        INSERT INTO transfer_files_new (
            id, transfer_id, device_id, direction, original_filename, stored_filename,
            category, mime_type, extension, original_size_bytes, size_bytes,
            quality_mode, compression_ratio, sha256, storage_path,
            status, transfer_speed_bps, error_message, received_at, completed_at
        )
        SELECT
            tf.id,
            tf.transfer_id,
            tf.device_id,
            'iphone_to_pc',
            tf.original_filename,
            tf.stored_filename,
            tf.category,
            tf.mime_type,
            tf.extension,
            tf.size_bytes,
            tf.size_bytes,
            'original',
            0.0,
            tf.sha256,
            tf.storage_path,
            tf.status,
            tf.transfer_speed_bps,
            tf.error_message,
            tf.received_at,
            CASE WHEN tf.status = 'completed' THEN tf.received_at ELSE NULL END
        FROM transfer_files tf;
        """,
        "DROP TABLE transfer_files;",
        "DROP TABLE transfers;",
        "ALTER TABLE transfers_new RENAME TO transfers;",
        "ALTER TABLE transfer_files_new RENAME TO transfer_files;",
        "CREATE INDEX IF NOT EXISTS idx_transfers_created_at ON transfers (created_at DESC);",
        "CREATE INDEX IF NOT EXISTS idx_transfers_device ON transfers (device_id, created_at DESC);",
        "CREATE INDEX IF NOT EXISTS idx_transfers_direction ON transfers (direction, status, created_at DESC);",
        "CREATE INDEX IF NOT EXISTS idx_transfers_batch_key ON transfers (batch_key);",
        "CREATE INDEX IF NOT EXISTS idx_transfer_files_received ON transfer_files (received_at DESC);",
        "CREATE INDEX IF NOT EXISTS idx_transfer_files_transfer_id ON transfer_files (transfer_id);",
        "CREATE INDEX IF NOT EXISTS idx_transfer_files_cat_status ON transfer_files (category, status);",
        "CREATE INDEX IF NOT EXISTS idx_transfer_files_direction ON transfer_files (direction, status, received_at DESC);",
        "CREATE INDEX IF NOT EXISTS idx_transfer_files_name ON transfer_files (original_filename);",
        """
        CREATE TABLE IF NOT EXISTS download_tokens (
            token_hash TEXT PRIMARY KEY,
            transfer_id TEXT NOT NULL REFERENCES transfers(id) ON DELETE CASCADE,
            file_id TEXT,
            device_id TEXT NOT NULL REFERENCES devices(id),
            expires_at TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_download_tokens_transfer ON download_tokens (transfer_id, expires_at);",
    ]
    for stmt in statements:
        conn.execute(stmt)


MIGRATIONS: list[tuple[int, str, callable]] = [
    (1, "initial_schema", _migration_v1),
    (2, "bidirectional_and_compression", _migration_v2),
]


def run_migrations(db: Database) -> int:
    """Apply any pending SQLite schema migrations idempotently and return current version."""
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
        rows = conn.execute("SELECT version FROM schema_migrations;").fetchall()
        applied = {int(r["version"]) for r in rows}

        current_version = max(applied) if applied else 0
        for version, name, fn in MIGRATIONS:
            if version not in applied:
                fn(conn)
                now = datetime.now(timezone.utc).isoformat()
                conn.execute(
                    "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?);",
                    (version, name, now),
                )
                current_version = max(current_version, version)

        return current_version
