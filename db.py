from datetime import datetime
import os
import sqlite3
import mysql.connector
from flask import g

_SQLITE_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mental_local.db")
_DATE_COLUMNS = {"created_at", "report_date", "post_date"}


def _parse_row_value(col_name, value):
    if col_name in _DATE_COLUMNS and isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return value
    return value


class _SQLiteCursorWrapper:
    """Adapts sqlite3.Cursor to the mysql-connector cursor interface used by routes."""

    def __init__(self, cursor, dictionary=False):
        self._cursor = cursor
        self._dictionary = dictionary

    @property
    def lastrowid(self):
        return self._cursor.lastrowid

    def execute(self, query, params=None):
        sqlite_query = query.replace("%s", "?")
        if params is None:
            self._cursor.execute(sqlite_query)
        else:
            self._cursor.execute(sqlite_query, tuple(params))

    def executemany(self, query, seq_of_params):
        sqlite_query = query.replace("%s", "?")
        self._cursor.executemany(sqlite_query, seq_of_params)

    def _format_row(self, row):
        if row is None:
            return None
        col_names = [desc[0] for desc in self._cursor.description]
        if self._dictionary:
            return {col: _parse_row_value(col, val) for col, val in zip(col_names, row)}
        return tuple(_parse_row_value(col, val) for col, val in zip(col_names, row))

    def fetchone(self):
        return self._format_row(self._cursor.fetchone())

    def fetchall(self):
        return [self._format_row(row) for row in self._cursor.fetchall()]

    def close(self):
        self._cursor.close()


class _SQLiteConnectionWrapper:
    """Adapts sqlite3.Connection to the mysql-connector connection interface."""

    def __init__(self, conn):
        self._conn = conn

    def cursor(self, dictionary=False):
        return _SQLiteCursorWrapper(self._conn.cursor(), dictionary=dictionary)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()


def _init_sqlite_db(conn):
    """Creates schema and seeds initial demo data if the fallback SQLite DB is empty."""
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='users'")
    if cur.fetchone() is not None:
        cur.close()
        return

    cur.executescript("""
        CREATE TABLE users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE posts (
            post_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            is_anonymous INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        );
        CREATE TABLE comments (
            comment_id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (post_id) REFERENCES posts(post_id),
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        );
        CREATE TABLE reactions (
            user_id INTEGER NOT NULL,
            post_id INTEGER NOT NULL,
            reaction TEXT NOT NULL CHECK(reaction IN ('like', 'dislike')),
            PRIMARY KEY (user_id, post_id),
            FOREIGN KEY (user_id) REFERENCES users(user_id),
            FOREIGN KEY (post_id) REFERENCES posts(post_id)
        );
        CREATE TABLE tags (
            tag_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        );
        CREATE TABLE post_tags (
            post_id INTEGER NOT NULL,
            tag_id INTEGER NOT NULL,
            PRIMARY KEY (post_id, tag_id),
            FOREIGN KEY (post_id) REFERENCES posts(post_id),
            FOREIGN KEY (tag_id) REFERENCES tags(tag_id)
        );
        CREATE TABLE reported_posts (
            report_id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            reason TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (post_id) REFERENCES posts(post_id),
            FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
        );
    """)

    cur.executemany(
        "INSERT INTO users (username) VALUES (?)",
        [('admin',), ('john_doe',), ('jane_smith',), ('alex_ready',)],
    )
    cur.executemany(
        "INSERT INTO tags (name) VALUES (?)",
        [('Anxiety',), ('Stress',), ('Depression',), ('Self-Care',), ('Motivation',)],
    )
    cur.executemany(
        "INSERT INTO posts (user_id, content, is_anonymous) VALUES (?, ?, ?)",
        [
            (2, "Feeling a bit overwhelmed with work lately. Any tips for managing stress?", 0),
            (3, "Just wanted to share that I had a great therapy session today. Progress feels good!", 0),
            (2, "Sometimes I feel like I'm the only one struggling, but reading these posts helps.", 1),
        ],
    )
    cur.executemany(
        "INSERT INTO post_tags (post_id, tag_id) VALUES (?, ?)",
        [(1, 1), (1, 2), (2, 4), (3, 3)],
    )
    cur.executemany(
        "INSERT INTO comments (post_id, user_id, content) VALUES (?, ?, ?)",
        [
            (1, 3, "I find that taking 5-minute breaks every hour really helps!"),
            (1, 4, "You're not alone, John. We're all in this together."),
            (2, 2, "That's amazing, Jane! Keep going."),
        ],
    )
    cur.executemany(
        "INSERT INTO reactions (user_id, post_id, reaction) VALUES (?, ?, ?)",
        [(3, 1, 'like'), (4, 1, 'like'), (2, 3, 'like')],
    )
    conn.commit()
    cur.close()


def _get_sqlite_db():
    conn = sqlite3.connect(_SQLITE_DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    _init_sqlite_db(conn)
    return _SQLiteConnectionWrapper(conn)


def get_db():
    """
    Establishes and returns a database connection.
    
    The connection is stored in Flask's global context 'g' to be reused
    within a single request cycle. Falls back to a local SQLite database
    when MySQL is unavailable so the frontend remains usable.
    
    Returns:
        MySQLConnection | _SQLiteConnectionWrapper: The active database connection.
    """
    if 'db' not in g:
        try:
            # Connect to the MySQL database named 'mental'
            # host: localhost, user: root, password: root
            g.db = mysql.connector.connect(
                host="localhost",
                user="root",
                password="root",
                database="mental",
                connection_timeout=2,
            )
        except mysql.connector.Error:
            g.db = _get_sqlite_db()
    return g.db

def close_db(e=None):
    """
    Closes the database connection if it exists.
    
    This is registered as a teardown function in app.py to ensure 
    resources are freed after each request.
    
    Args:
        e (Exception, optional): Any exception that occurred during the request.
    """
    db = g.pop('db', None)

    if db is not None:
        db.close()
