"""
Service layer between FastAPI and feed/db.
Wraps NewsFeed and db.py helpers into simple functions.
"""

from typing import List, Dict, Any, Optional
import db
from feed import NewsFeed

# --- Setup: DB connection & NewsFeed instance ---
conn = db.get_connection("feed.db")
feed = NewsFeed(conn, preload_k=200, max_in_memory=500)


# --- Service Functions ---

def get_posts(limit: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
    posts, _ = feed.get_latest(limit + offset)
    return posts[offset:offset + limit]

def get_hot_posts(limit: int = 10) -> List[Dict[str, Any]]:
    posts, _ = feed.get_range(min_score=float("-inf"), max_score=float("inf"), n=limit)
    return sorted(posts, key=lambda p: p["score"], reverse=True)

def get_cold_posts(limit: int = 10) -> List[Dict[str, Any]]:
    posts, _ = feed.get_range(min_score=float("-inf"), max_score=float("inf"), n=limit)
    return sorted(posts, key=lambda p: p["score"])

def add_comment(post_id: str, text: str, author_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    return feed.comment_post(post_id, content=text, author_id=author_id)


def get_comments(post_id: str) -> List[Dict[str, Any]]:
    cur = conn.execute(
        "SELECT id, author_id, content, created_at FROM comments WHERE post_id = ? ORDER BY created_at DESC;",
        (post_id,)
    )
    return [dict(row) for row in cur.fetchall()]

def like_post(post_id: str) -> Optional[Dict[str, Any]]:
    result = feed.like_post(post_id)
    return result