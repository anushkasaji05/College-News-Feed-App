"""
feed.py — NewsFeed wrapper for the simplified Sorted News Feed project.

- In-memory cache = SkipList (ordered by (score, id)) + dict_map (post_id -> post dict)
- DB-first writes for likes/comments, then in-memory re-rank
"""

from typing import Dict, Any, List, Optional, Tuple
import time
import math

from db import (
    preload_top_k,
    increment_like,
    insert_comment,
    update_score,
    fetch_next_batch,
    get_posts_range_db,
    get_post,
)
from skiplist import SkipList


# ---- scoring (simple & tunable) ---------------------------------------------

def compute_score(
    created_at: int,
    like_count: int,
    comment_count: int,
    now_ts: Optional[int] = None,
    w_l: float = 1.0,
    w_c: float = 1.5,
) -> float:
    """
    Popularity score = (1 * likes) + (1.5 * comments).
    No time-decay applied.
    """
    return (w_l * max(0, like_count)) + (w_c * max(0, comment_count))



# ---- NewsFeed ---------------------------------------------------------------

class NewsFeed:
    def __init__(self, db_conn, preload_k: int = 1000, max_in_memory: int = 1000):
        self.conn = db_conn
        self.max_in_memory = max_in_memory
        self.skip = SkipList()
        # dict_map (HASH MAP): post_id -> post data
        # Used for O(1) lookup by ID, storing the full post object
        self.posts: Dict[str, Dict[str, Any]] = {}
        self.cursor: Optional[Tuple[float, str]] = None  # (score, id) for batch paging
        # Preload if empty
        if not self.posts:
            self.preload_top_k(preload_k)

    # -- internal helpers --

    @staticmethod
    def _key(score: float, post_id: str) -> Tuple[float, str]:
        # natural tuple order (score asc, then id asc). We'll use descending iterators.
        return (score, post_id)

    def _insert_memory(self, post: Dict[str, Any]) -> None:
        """Insert into both skip list (for order) and hash map (for content)."""
        pid = post["id"]
        key = self._key(float(post["score"]), pid)
        # Store full post object in dict_map (hash map)
        self.posts[pid] = post
        # Insert ordering key into skip list
        self.skip.insert(key, pid)

    def _delete_memory(self, post: Dict[str, Any]) -> None:
        """Delete from both skip list and hash map."""
        pid = post["id"]
        key = self._key(float(post["score"]), pid)
        try:
            self.skip.delete(key, pid)
        finally:
            # Remove from dict_map (hash map)
            self.posts.pop(pid, None)

    def _maybe_shrink(self) -> None:
        # Simplified policy: if over capacity, clear and reload top subset from DB
        if len(self.posts) > self.max_in_memory:
            self.clear_memory()
            self.preload_top_k(self.max_in_memory)

    # -- public API --

    def clear_memory(self) -> None:
        """Erase all in-memory structures (skip list + hash map)."""
        self.skip.clear()
        self.posts.clear()

    def preload_top_k(self, k: int) -> None:
        """Load top-k from DB into memory (into skip list + dict_map)."""
        rows = preload_top_k(self.conn, k)
        self.clear_memory()
        last = None
        for r in rows:
            self._insert_memory(r)
            last = r
        self.cursor = (float(last["score"]), str(last["id"])) if last else None

    def get_latest(self, n: int = 10) -> Tuple[List[Dict[str, Any]], Optional[Tuple[float, str]]]:
        """
        Return top n posts from skip list, using dict_map to fetch full objects.
        """
        out: List[Dict[str, Any]] = []
        next_cursor: Optional[Tuple[float, str]] = None
        for key, pid in self.skip.iter_descending():
            # Lookup full post object from dict_map (hash map)
            post = self.posts.get(pid)
            if not post:
                continue
            out.append(post)
            if len(out) >= n:
                next_cursor = (float(post["score"]), str(post["id"]))
                break
        return out, next_cursor

    def get_range(
    self,
    min_score: float,
    max_score: float,
    n: int = 10,
    cursor: Optional[Tuple[float, str]] = None,
) -> Tuple[List[Dict[str, Any]], Optional[Tuple[float, str]]]:
        """
        Return up to n posts with min_score <= score <= max_score in descending order.
        Cursor (score,id) is treated as the last item previously seen; the next page starts strictly below it.
        """
        results: List[Dict[str, Any]] = []
        next_cursor: Optional[Tuple[float, str]] = None

        # If no cursor, start from the true top; otherwise start at <= cursor and skip it once.
        if cursor is None:
            it = self.skip.iter_descending()
            skip_first_equal = False
        else:
            it = self.skip.iter_descending_from(cursor)
            skip_first_equal = True  # enforce strict "after cursor"

        for key, pid in it:
            if skip_first_equal and key == cursor:
                skip_first_equal = False
                continue

            score, _ = key
            if score < min_score:
                break  # we are descending; once below min we can stop
            if score > max_score:
                continue  # above window; keep descending

            post = self.posts.get(pid)
            if not post:
                continue
            results.append(post)
            if len(results) >= n:
                next_cursor = (float(post["score"]), str(post["id"]))
                break

        # DB fallback if we still need more (DB query already uses strict '< cursor' logic)
        remaining = n - len(results)
        if remaining > 0:
            db_rows = get_posts_range_db(self.conn, min_score, max_score, n=remaining, cursor=cursor)
            seen = {p["id"] for p in results}
            for r in db_rows:
                if r["id"] in seen:
                    continue
                results.append(r)
                if len(results) >= n:
                    break
            if db_rows:
                last = db_rows[-1]
                next_cursor = (float(last["score"]), str(last["id"]))

        return results, next_cursor

    def like_post(self, post_id: str, score_half_life_hours: float = 0.0) -> Optional[Dict[str, Any]]:
        """
        DB-first increment like_count, recompute score, persist,
        then update in-memory (skip list + dict_map).
        """
        db_res = increment_like(self.conn, post_id)
        if db_res is None:
            return None

        created_at = int(db_res["created_at"])
        likes = int(db_res["like_count"])
        comments = int(db_res["comment_count"])
        new_score = compute_score(created_at, likes, comments)
        update_score(self.conn, post_id, new_score, int(time.time()))

        post = self.posts.get(post_id)  # dict_map lookup
        if post:
            old_key = self._key(float(post["score"]), post_id)
            try:
                self.skip.delete(old_key, post_id)
            except Exception:
                pass
            # Update hash map entry
            post["like_count"] = likes
            post["comment_count"] = comments
            post["score"] = new_score
            # Reinsert into skip list with new score
            self.skip.insert(self._key(new_score, post_id), post_id)
        else:
            # Not in memory, fetch from DB and insert into hash map + skip list
            row = get_post(self.conn, post_id)
            if row and row.get("is_deleted", 0) == 0:
                self._insert_memory(row)
                self._maybe_shrink()

        return self.posts.get(post_id, None)

    def comment_post(
        self,
        post_id: str,
        content: str,
        author_id: Optional[str] = None,
        score_half_life_hours: float = 0.0,
    ) -> Optional[Dict[str, Any]]:
        """
        DB-first insert comment & increment comment_count,
        then update in-memory (skip list + dict_map).
        """
        db_res = insert_comment(self.conn, post_id, author_id, content)
        if db_res is None:
            return None

        created_at = int(db_res["created_at"])
        likes = int(db_res["like_count"])
        comments = int(db_res["comment_count"])
        new_score = compute_score(created_at, likes, comments)
        update_score(self.conn, post_id, new_score, int(time.time()))

        post = self.posts.get(post_id)  # dict_map lookup
        if post:
            old_key = self._key(float(post["score"]), post_id)
            try:
                self.skip.delete(old_key, post_id)
            except Exception:
                pass
            # Update hash map entry
            post["like_count"] = likes
            post["comment_count"] = comments
            post["score"] = new_score
            # Reinsert into skip list
            self.skip.insert(self._key(new_score, post_id), post_id)
        else:
            row = get_post(self.conn, post_id)
            if row and row.get("is_deleted", 0) == 0:
                self._insert_memory(row)
                self._maybe_shrink()

        return self.posts.get(post_id, None)


