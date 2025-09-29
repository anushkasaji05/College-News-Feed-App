
import sqlite3
import os
import uuid
import time
from typing import Optional, List, Tuple, Dict, Any

def get_connection(db_path: str = "feed.db") -> sqlite3.Connection:
    """
    Create (or open) and return a sqlite3.Connection.
    Sets sensible pragmas for a simple app (WAL for better concurrency).
    """
    need_init = not os.path.exists(db_path)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    # Return rows as sqlite3.Row for dict-like access
    conn.row_factory = sqlite3.Row
    # Enable WAL journal mode for better concurrent reads/writes
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    if need_init:
        init_db(conn)
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """
    Create the posts and comments tables and indexes if they do not exist.
    """
    cur = conn.cursor()
    cur.executescript("""
    CREATE TABLE IF NOT EXISTS posts (
      id TEXT PRIMARY KEY,
      author_id TEXT,
      content TEXT NOT NULL,
      created_at INTEGER NOT NULL,
      like_count INTEGER DEFAULT 0,
      comment_count INTEGER DEFAULT 0,
      score REAL DEFAULT 0.0,
      last_score_update INTEGER,
      is_deleted INTEGER DEFAULT 0
    );
    CREATE INDEX IF NOT EXISTS idx_posts_score_desc ON posts(score DESC, id);
    CREATE INDEX IF NOT EXISTS idx_posts_created_at ON posts(created_at DESC);

    CREATE TABLE IF NOT EXISTS comments (
      id TEXT PRIMARY KEY,
      post_id TEXT NOT NULL,
      author_id TEXT,
      content TEXT NOT NULL,
      created_at INTEGER NOT NULL,
      FOREIGN KEY(post_id) REFERENCES posts(id)
    );
    CREATE INDEX IF NOT EXISTS idx_comments_post ON comments(post_id, created_at DESC);
    """)
    conn.commit()


def preload_top_k(conn: sqlite3.Connection, k: int = 1000) -> List[Dict[str, Any]]:
    """Return up to k top posts ordered by score DESC from DB as list of dicts."""
    cur = conn.execute(
        """SELECT id, author_id, content, created_at, like_count, comment_count, score
           FROM posts WHERE is_deleted=0 ORDER BY score DESC, id DESC LIMIT ?;""", (k,)
    )
    rows = [dict(r) for r in cur.fetchall()]
    return rows


def get_post(conn: sqlite3.Connection, post_id: str) -> Optional[Dict[str, Any]]:
    cur = conn.execute(
        "SELECT id, author_id, content, created_at, like_count, comment_count, score, is_deleted FROM posts WHERE id = ?;",
        (post_id,)
    )
    row = cur.fetchone()
    return dict(row) if row else None


def increment_like(conn: sqlite3.Connection, post_id: str) -> Optional[Dict[str, Any]]:
    """
    Increment like_count for post_id and return a dict with created_at, like_count, comment_count, old_score.
    Returns None if post not found or is_deleted.
    The function commits the transaction.
    """
    cur = conn.cursor()
    try:
        cur.execute("BEGIN;")
        updated = cur.execute(
            "UPDATE posts SET like_count = like_count + 1 WHERE id = ? AND is_deleted = 0;",
            (post_id,)
        ).rowcount
        if updated == 0:
            cur.execute("ROLLBACK;")
            return None
        row = cur.execute("SELECT created_at, like_count, comment_count, score FROM posts WHERE id = ?;", (post_id,)).fetchone()
        cur.execute("COMMIT;")
        return dict(row) if row else None
    except Exception:
        cur.execute("ROLLBACK;")
        raise


def insert_comment(conn: sqlite3.Connection, post_id: str, author_id: Optional[str], content: str) -> Optional[Dict[str, Any]]:
    """
    Insert a comment for post_id, increment comment_count, and return created_at, like_count, comment_count, score.
    Returns None if post not found/is_deleted.
    """
    cur = conn.cursor()
    comment_id = str(uuid.uuid4())
    now_ts = int(time.time())
    try:
        cur.execute("BEGIN;")
        # Ensure post exists and is not deleted
        row = cur.execute("SELECT id FROM posts WHERE id = ? AND is_deleted = 0;", (post_id,)).fetchone()
        if not row:
            cur.execute("ROLLBACK;")
            return None
        cur.execute(
            "INSERT INTO comments (id, post_id, author_id, content, created_at) VALUES (?, ?, ?, ?, ?);",
            (comment_id, post_id, author_id, content, now_ts)
        )
        cur.execute("UPDATE posts SET comment_count = comment_count + 1 WHERE id = ?;", (post_id,))
        row2 = cur.execute("SELECT created_at, like_count, comment_count, score FROM posts WHERE id = ?;", (post_id,)).fetchone()
        cur.execute("COMMIT;")
        return dict(row2) if row2 else None
    except Exception:
        cur.execute("ROLLBACK;")
        raise


def update_score(conn: sqlite3.Connection, post_id: str, new_score: float, now_ts: Optional[int] = None) -> bool:
    """Update materialized score and last_score_update for a post. Returns True if updated."""
    if now_ts is None:
        now_ts = int(time.time())
    cur = conn.cursor()
    cur.execute("UPDATE posts SET score = ?, last_score_update = ? WHERE id = ?;", (new_score, now_ts, post_id))
    conn.commit()
    return cur.rowcount > 0


def fetch_next_batch(conn: sqlite3.Connection, cursor_score: Optional[float] = None, cursor_id: Optional[str] = None, batch_size: int = 1000) -> List[Dict[str, Any]]:
    """
    Fetch next batch after the given cursor (score,id). If cursor is None, returns top batch.
    Uses ORDER BY score DESC, id DESC and the lexicographic comparison for paging.
    """
    if cursor_score is None:
        # return top batch
        cur = conn.execute(
            "SELECT id, author_id, content, created_at, like_count, comment_count, score FROM posts WHERE is_deleted=0 ORDER BY score DESC, id DESC LIMIT ?;",
            (batch_size,)
        )
        return [dict(r) for r in cur.fetchall()]
    else:
        # cursor-based paging: get items with score < cursor_score OR (score = cursor_score AND id < cursor_id)
        cur = conn.execute(
            """
            SELECT id, author_id, content, created_at, like_count, comment_count, score FROM posts
            WHERE is_deleted=0 AND (score < ? OR (score = ? AND id < ?))
            ORDER BY score DESC, id DESC LIMIT ?;
            """,
            (cursor_score, cursor_score, cursor_id, batch_size)
        )
        return [dict(r) for r in cur.fetchall()]


def get_posts_range_db(conn: sqlite3.Connection, min_score: float, max_score: float, n: int = 10, cursor: Optional[Tuple[float, str]] = None) -> List[Dict[str, Any]]:
    """
    Fetch up to n posts from DB whose score is between min_score and max_score inclusive, ordered descending.
    cursor: optional (cursor_score, cursor_id) to continue pagination.
    """
    if cursor is None:
        cur = conn.execute(
            "SELECT id, author_id, content, created_at, like_count, comment_count, score FROM posts WHERE is_deleted=0 AND score BETWEEN ? AND ? ORDER BY score DESC, id DESC LIMIT ?;",
            (min_score, max_score, n)
        )
    else:
        c_score, c_id = cursor
        cur = conn.execute(
            """
            SELECT id, author_id, content, created_at, like_count, comment_count, score FROM posts
            WHERE is_deleted=0 AND score BETWEEN ? AND ?
              AND (score < ? OR (score = ? AND id < ?))
            ORDER BY score DESC, id DESC LIMIT ?;
            """,
            (min_score, max_score, c_score, c_score, c_id, n)
        )
    return [dict(r) for r in cur.fetchall()]


def populate_sample_posts(conn: sqlite3.Connection, count: int = 1000) -> None:
    """
    Populate the posts table with `count` sample posts if table is empty. Useful for demos/tests.
    WARNING: Simple helper; content is synthetic.
    """
    cur = conn.cursor()
    existing = cur.execute("SELECT COUNT(1) as c FROM posts;").fetchone()[0]
    if existing > 0:
        print("DB already has posts; skipping sample population.")
        return
    import random
    now_ts = int(time.time())
    for i in range(count):
        pid = str(uuid.uuid4())
        author = f"author_{random.randint(1,50)}"
        created = now_ts - random.randint(0, 60*60*24*7)  # within last week
        likes = random.randint(0, 200)
        comments = random.randint(0, 50)
        # simple score for sample: log1p(likes) + 1.5*log1p(comments) + small recency term
        import math
        score = math.log1p(likes) + 1.5 * math.log1p(comments) + (created / 1e9)
        cur.execute(
            "INSERT INTO posts (id, author_id, content, created_at, like_count, comment_count, score, last_score_update) VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
            (pid, author, f"Sample post {i}", created, likes, comments, score, now_ts)
        )
    conn.commit()
    print(f"Inserted {count} sample posts.")
