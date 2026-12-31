import csv
import hashlib
import hmac
import io
import os
import secrets
import sqlite3
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

CENT = Decimal("0.01")


def to_decimal(value: Any, field_name: str = "importo") -> Decimal:
    try:
        dec = Decimal(str(value).strip().replace(",", "."))
    except (InvalidOperation, ValueError, AttributeError) as exc:
        raise ValueError(f"{field_name.capitalize()} non valido.") from exc
    if not dec.is_finite():
        raise ValueError(f"{field_name.capitalize()} non valido.")
    return dec.quantize(CENT, rounding=ROUND_HALF_UP)


def _hash_password(password: str, salt_hex: str | None = None) -> str:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return f"{salt.hex()}${digest.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, digest_hex = stored.split("$", 1)
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 200_000)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


class BudgetStore:
    def __init__(self, db_path: str):
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    password_hash TEXT NOT NULL,
                    total_budget_cents INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS categories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    name TEXT NOT NULL COLLATE NOCASE,
                    budget_cents INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                    UNIQUE (user_id, name)
                );

                CREATE TABLE IF NOT EXISTS expenses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    category_id INTEGER NOT NULL,
                    amount_cents INTEGER NOT NULL,
                    note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                    FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE CASCADE
                );
                """
            )

    def register_user(self, username: str, password: str) -> int:
        clean_user = username.strip()
        if len(clean_user) < 3 or len(clean_user) > 32:
            raise ValueError("Il nome utente deve avere tra 3 e 32 caratteri.")
        if len(password) < 6:
            raise ValueError("La password deve avere almeno 6 caratteri.")

        pw_hash = _hash_password(password)
        try:
            with self._connect() as conn:
                cur = conn.execute(
                    "INSERT INTO users (username, password_hash, total_budget_cents) VALUES (?, ?, 0)",
                    (clean_user, pw_hash),
                )
                return int(cur.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise ValueError("Nome utente già in uso.") from exc

    def authenticate(self, username: str, password: str) -> dict[str, Any]:
        clean_user = username.strip()
        if not clean_user or not password:
            raise ValueError("Inserisci nome utente e password.")

        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, username, password_hash FROM users WHERE username = ?",
                (clean_user,),
            ).fetchone()

        if row is None or not _verify_password(password, row["password_hash"]):
            raise ValueError("Credenziali non valide.")

        return {"id": int(row["id"]), "username": row["username"]}

    def set_total_budget(self, user_id: int, amount: Any) -> None:
        dec = to_decimal(amount, "budget totale")
        if dec < Decimal("0.00"):
            raise ValueError("Il budget totale non può essere negativo.")
        cents = int(dec * 100)

        with self._connect() as conn:
            allocated = conn.execute(
                "SELECT COALESCE(SUM(budget_cents), 0) AS s FROM categories WHERE user_id = ?",
                (user_id,),
            ).fetchone()["s"]
            if cents < allocated:
                raise ValueError(
                    f"Budget totale troppo basso: hai già assegnato {allocated / 100:.2f} € alle voci."
                )
            conn.execute(
                "UPDATE users SET total_budget_cents = ? WHERE id = ?",
                (cents, user_id),
            )

    def upsert_category(self, user_id: int, name: str, budget_amount: Any) -> None:
        clean_name = " ".join(name.strip().split())
        if not clean_name or len(clean_name) > 40:
            raise ValueError("Nome categoria non valido (1-40 caratteri).")
        dec = to_decimal(budget_amount, "budget voce")
        if dec < Decimal("0.00"):
            raise ValueError("Il budget della voce non può essere negativo.")
        new_cents = int(dec * 100)

        with self._connect() as conn:
            user_row = conn.execute(
                "SELECT total_budget_cents FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            if user_row is None:
                raise ValueError("Utente non trovato.")
            total_cents = int(user_row["total_budget_cents"])

            existing = conn.execute(
                "SELECT id, budget_cents FROM categories WHERE user_id = ? AND name = ?",
                (user_id, clean_name),
            ).fetchone()
            old_cents = int(existing["budget_cents"]) if existing else 0

            other_allocated = conn.execute(
                "SELECT COALESCE(SUM(budget_cents), 0) AS s FROM categories WHERE user_id = ? AND id != ?",
                (user_id, int(existing["id"]) if existing else -1),
            ).fetchone()["s"]

            if other_allocated + new_cents > total_cents:
                disponibile = (total_cents - other_allocated) / 100
                raise ValueError(
                    f"Superi il budget totale. Disponibile per '{clean_name}': {disponibile:.2f} €."
                )

            if existing:
                conn.execute(
                    "UPDATE categories SET budget_cents = ? WHERE id = ?",
                    (new_cents, int(existing["id"])),
                )
            else:
                conn.execute(
                    "INSERT INTO categories (user_id, name, budget_cents) VALUES (?, ?, ?)",
                    (user_id, clean_name, new_cents),
                )

    def add_expense(self, user_id: int, category_name: str, amount: Any, note: str = "") -> None:
        dec = to_decimal(amount, "spesa")
        if dec <= Decimal("0.00"):
            raise ValueError("La spesa deve essere maggiore di zero.")
        cents = int(dec * 100)
        clean_note = note.strip()[:120]

        with self._connect() as conn:
            cat = conn.execute(
                "SELECT id FROM categories WHERE user_id = ? AND name = ?",
                (user_id, category_name),
            ).fetchone()
            if cat is None:
                raise ValueError("Categoria non trovata.")

            conn.execute(
                "INSERT INTO expenses (user_id, category_id, amount_cents, note) VALUES (?, ?, ?, ?)",
                (user_id, int(cat["id"]), cents, clean_note),
            )

    def delete_expense(self, user_id: int, expense_id: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM expenses WHERE id = ? AND user_id = ?",
                (expense_id, user_id),
            )

    def delete_category(self, user_id: int, category_id: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM categories WHERE id = ? AND user_id = ?",
                (category_id, user_id),
            )

    def get_summary(self, user_id: int) -> dict[str, Any]:
        with self._connect() as conn:
            user_row = conn.execute(
                "SELECT total_budget_cents FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            total_budget = (int(user_row["total_budget_cents"]) if user_row else 0) / 100.0

            rows = conn.execute(
                """
                SELECT
                    c.id,
                    c.name,
                    c.budget_cents / 100.0 AS previsto,
                    COALESCE(SUM(e.amount_cents), 0) / 100.0 AS speso
                FROM categories c
                LEFT JOIN expenses e ON e.category_id = c.id AND e.user_id = c.user_id
                WHERE c.user_id = ?
                GROUP BY c.id, c.name, c.budget_cents
                ORDER BY c.name ASC
                """,
                (user_id,),
            ).fetchall()

            categories = []
            tot_previsto = 0.0
            tot_speso = 0.0
            for r in rows:
                prev = float(r["previsto"])
                speso = float(r["speso"])
                residuo = round(prev - speso, 2)
                tot_previsto += prev
                tot_speso += speso
                categories.append(
                    {
                        "id": int(r["id"]),
                        "Voce": r["name"],
                        "Previsto": round(prev, 2),
                        "Speso": round(speso, 2),
                        "Residuo": residuo,
                    }
                )

            expenses = [
                {
                    "id": int(e["id"]),
                    "Data": e["created_at"],
                    "Voce": e["category_name"],
                    "Importo": round(int(e["amount_cents"]) / 100.0, 2),
                    "Nota": e["note"],
                }
                for e in conn.execute(
                    """
                    SELECT e.id, e.created_at, e.amount_cents, e.note, c.name AS category_name
                    FROM expenses e
                    JOIN categories c ON c.id = e.category_id
                    WHERE e.user_id = ?
                    ORDER BY e.id DESC
                    """,
                    (user_id,),
                ).fetchall()
            ]

        return {
            "total_budget": round(total_budget, 2),
            "tot_previsto": round(tot_previsto, 2),
            "tot_speso": round(tot_speso, 2),
            "residuo_globale": round(total_budget - tot_speso, 2),
            "categories": categories,
            "expenses": expenses,
        }

    def export_csv(self, user_id: int) -> str:
        summary = self.get_summary(user_id)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Data", "Voce", "Importo", "Nota"])
        for row in summary["expenses"]:
            writer.writerow([row["Data"], row["Voce"], f"{row['Importo']:.2f}", row["Nota"]])
        return buf.getvalue()
