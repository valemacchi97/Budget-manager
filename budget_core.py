from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(os.environ.get("BUDGET_DB_PATH", "budget_manager.db"))

CATEGORIES: list[tuple[str, str]] = [
    ("Stipendio", "⚡"),
    ("Spesa", "🛒"),
    ("Casa", "🏠"),
    ("Auto", "🚗"),
    ("Svago", "✨"),
    ("Cibo fuori", "🍕"),
    ("Salute", "💊"),
    ("Extra", "🐾"),
]


def _connect(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Path = DEFAULT_DB_PATH) -> None:
    with _connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                tx_type TEXT NOT NULL CHECK (tx_type IN ('income', 'expense')),
                amount REAL NOT NULL CHECK (amount > 0),
                category TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                tx_date TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS budgets (
                user_id INTEGER NOT NULL,
                month_key TEXT NOT NULL,
                category TEXT NOT NULL,
                limit_amount REAL NOT NULL CHECK (limit_amount >= 0),
                PRIMARY KEY (user_id, month_key, category),
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            );
            """
        )


def _hash_password(password: str, salt_hex: str | None = None) -> str:
    if salt_hex:
        salt = bytes.fromhex(salt_hex)
    else:
        salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return f"{salt.hex()}${digest.hex()}"


def _verify_password(password: str, stored: str | None) -> bool:
    if not stored or "$" not in stored:
        return False
    try:
        salt_hex, digest_hex = stored.split("$", 1)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (ValueError, TypeError):
        return False

    hashed = _hash_password(password, salt.hex())
    if "$" not in hashed:
        return False
    _, actual_hex = hashed.split("$", 1)
    return hmac.compare_digest(actual_hex, digest_hex)

def register_user(username: str, password: str, db_path: Path = DEFAULT_DB_PATH) -> tuple[bool, str]:
    clean_user = (username or "").strip()
    if len(clean_user) < 3:
        return False, "Il nome utente deve avere almeno 3 caratteri."
    if len(password or "") < 4:
        return False, "La password deve avere almeno 4 caratteri."

    init_db(db_path)
    try:
        with _connect(db_path) as conn:
            conn.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                (clean_user, _hash_password(password)),
            )
        return True, "Account creato! Ora puoi accedere."
    except sqlite3.IntegrityError:
        return False, "Questo nome utente è già in uso."


def authenticate_user(username: str, password: str, db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any] | None:
    clean_user = (username or "").strip()
    if not clean_user or not password:
        return None

    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT id, username, password_hash FROM users WHERE LOWER(username) = LOWER(?)",
            (clean_user,),
        ).fetchone()
    if not row or not _verify_password(password, row["password_hash"]):
        return None
    return {"id": int(row["id"]), "username": str(row["username"])}


def add_transaction(
    user_id: int,
    tx_type: str,
    amount: float,
    category: str,
    note: str = "",
    tx_date: str | None = None,
    db_path: Path = DEFAULT_DB_PATH,
) -> tuple[bool, str]:
    if tx_type not in ("income", "expense"):
        return False, "Tipo movimento non valido."
    if amount <= 0:
        return False, "Inserisci un importo maggiore di zero."

    clean_date = tx_date or date.today().isoformat()
    clean_note = (note or "").strip()[:120]
    clean_cat = (category or "Extra").strip()

    init_db(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO transactions (user_id, tx_type, amount, category, note, tx_date)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user_id, tx_type, float(amount), clean_cat, clean_note, clean_date),
        )
    return True, "Movimento salvato."


def delete_transaction(user_id: int, tx_id: int, db_path: Path = DEFAULT_DB_PATH) -> None:
    init_db(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "DELETE FROM transactions WHERE id = ? AND user_id = ?",
            (int(tx_id), int(user_id)),
        )


def list_transactions(
    user_id: int,
    month_key: str | None = None,
    tx_type: str | None = None,
    category: str | None = None,
    db_path: Path = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    init_db(db_path)
    sql = """
        SELECT id, tx_type, amount, category, note, tx_date
        FROM transactions
        WHERE user_id = ?
    """
    params: list[Any] = [int(user_id)]

    if month_key:
        sql += " AND substr(tx_date, 1, 7) = ?"
        params.append(month_key)
    if tx_type in ("income", "expense"):
        sql += " AND tx_type = ?"
        params.append(tx_type)
    if category and category != "Tutte":
        sql += " AND category = ?"
        params.append(category)

    sql += " ORDER BY tx_date DESC, id DESC"

    with _connect(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def get_month_summary(user_id: int, month_key: str, db_path: Path = DEFAULT_DB_PATH) -> dict[str, float]:
    rows = list_transactions(user_id=user_id, month_key=month_key)
    income = sum(float(r["amount"]) for r in rows if r["tx_type"] == "income")
    expense = sum(float(r["amount"]) for r in rows if r["tx_type"] == "expense")
    return {
        "income": income,
        "expense": expense,
        "balance": income - expense,
    }


def upsert_budget(
    user_id: int,
    month_key: str,
    category: str,
    limit_amount: float,
    db_path: Path = DEFAULT_DB_PATH,
) -> None:
    init_db(db_path)
    with _connect(db_path) as conn:
        if limit_amount <= 0:
            conn.execute(
                "DELETE FROM budgets WHERE user_id = ? AND month_key = ? AND category = ?",
                (user_id, month_key, category),
            )
        else:
            conn.execute(
                """
                INSERT INTO budgets (user_id, month_key, category, limit_amount)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id, month_key, category)
                DO UPDATE SET limit_amount = excluded.limit_amount
                """,
                (user_id, month_key, category, float(limit_amount)),
            )


def get_budgets_status(user_id: int, month_key: str, db_path: Path = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    init_db(db_path)
    with _connect(db_path) as conn:
        budgets = conn.execute(
            "SELECT category, limit_amount FROM budgets WHERE user_id = ? AND month_key = ? ORDER BY category",
            (user_id, month_key),
        ).fetchall()
        spent_rows = conn.execute(
            """
            SELECT category, COALESCE(SUM(amount), 0) AS spent
            FROM transactions
            WHERE user_id = ? AND tx_type = 'expense' AND substr(tx_date, 1, 7) = ?
            GROUP BY category
            """,
            (user_id, month_key),
        ).fetchall()

    spent_map = {str(r["category"]): float(r["spent"]) for r in spent_rows}
    result: list[dict[str, Any]] = []
    for b in budgets:
        cat = str(b["category"])
        limit_val = float(b["limit_amount"])
        spent_val = spent_map.get(cat, 0.0)
        ratio = (spent_val / limit_val) if limit_val > 0 else 0.0
        result.append(
            {
                "category": cat,
                "limit": limit_val,
                "spent": spent_val,
                "remaining": limit_val - spent_val,
                "ratio": ratio,
            }
        )
    return result
