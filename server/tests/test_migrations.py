import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from sqlalchemy.engine import URL


SERVER_ROOT = Path(__file__).resolve().parents[1]


def _run_alembic(database_url: str, *arguments: str) -> None:
    environment = os.environ.copy()
    environment["DATABASE_URL"] = database_url
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", *arguments],
        cwd=SERVER_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_direct_chat_migration_supports_sqlite_upgrade_and_downgrade(tmp_path):
    database_path = tmp_path / "migration-test.db"
    database_url = URL.create(
        "sqlite+aiosqlite",
        database=str(database_path),
    ).render_as_string(hide_password=False)

    _run_alembic(database_url, "upgrade", "head")

    with sqlite3.connect(database_path) as connection:
        message_columns = {
            column[1]: column for column in connection.execute("PRAGMA table_info(messages)")
        }
        assert message_columns["recipient_id"][3] == 0
        assert message_columns["appointment_id"][3] == 0
        assert message_columns["conversation_id"][3] == 0

        doctor_columns = {
            column[1]: column
            for column in connection.execute(
                "PRAGMA table_info(doctor_profiles)"
            )
        }
        assert "qualifications" in doctor_columns

        user_columns = {
            column[1]: column for column in connection.execute("PRAGMA table_info(users)")
        }
        assert user_columns["username"][3] == 0
        username_indexes = {
            row[1]: row
            for row in connection.execute("PRAGMA index_list(users)")
        }
        assert username_indexes["ix_users_username"][2] == 1
        assert user_columns["email_verified"][3] == 1
        token_tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert "account_action_tokens" in token_tables

        foreign_keys = {
            row[2]: row[3]
            for row in connection.execute("PRAGMA foreign_key_list(messages)")
        }
        assert foreign_keys["users"] == "recipient_id"
        assert foreign_keys["appointments"] == "appointment_id"

    _run_alembic(database_url, "downgrade", "-1")
    _run_alembic(database_url, "upgrade", "head")


def test_account_recovery_migration_preserves_existing_accounts_as_verified(tmp_path):
    database_path = tmp_path / "account-recovery-migration.db"
    database_url = URL.create(
        "sqlite+aiosqlite",
        database=str(database_path),
    ).render_as_string(hide_password=False)
    _run_alembic(database_url, "upgrade", "b7e5d4c2190a")

    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "INSERT INTO users "
            "(email, hashed_password, full_name, role, is_active, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                "existing@example.test",
                "already-hashed",
                "Existing User",
                "PATIENT",
                1,
                "2026-01-01 00:00:00",
            ),
        )
        connection.commit()

    _run_alembic(database_url, "upgrade", "head")

    with sqlite3.connect(database_path) as connection:
        assert connection.execute(
            "SELECT email_verified FROM users WHERE email = ?",
            ("existing@example.test",),
        ).fetchone() == (1,)
