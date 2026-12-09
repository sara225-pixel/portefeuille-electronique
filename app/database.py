import sqlite3
import os
from pathlib import Path
from dotenv import load_dotenv


load_dotenv()
DB_PATH = Path(os.getenv("DATABASE_PATH", "data/wallet.db"))


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db() -> None:
    with get_connection() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS clients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                identifier TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                name TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id INTEGER NOT NULL,
                account_type TEXT NOT NULL CHECK(account_type IN ('courant', 'epargne')),
                currency TEXT NOT NULL,
                balance REAL NOT NULL DEFAULT 0,
                overdraft_limit REAL NOT NULL DEFAULT 0,
                interest_rate REAL NOT NULL DEFAULT 0,
                FOREIGN KEY(client_id) REFERENCES clients(id)
            );

            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_account_id INTEGER,
                destination_account_id INTEGER,
                amount REAL NOT NULL,
                currency TEXT NOT NULL,
                exchange_rate REAL,
                transaction_type TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY(source_account_id) REFERENCES accounts(id),
                FOREIGN KEY(destination_account_id) REFERENCES accounts(id)
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                client_id INTEGER NOT NULL,
                FOREIGN KEY(client_id) REFERENCES clients(id)
            );
            """
        )
