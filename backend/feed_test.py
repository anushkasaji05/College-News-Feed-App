# feed_test.py
import unittest
import time
import math

from db import get_connection
from feed import NewsFeed, compute_score

NOW = int(time.time())

def make_score(likes: int, comments: int, created_at: int = NOW) -> float:
    # Must match feed.compute_score defaults: w_l=1.0, w_c=1.5, no decay
    return math.log1p(max(0, likes)) + 1.5 * math.log1p(max(0, comments))

class TestNewsFeed(unittest.TestCase):
    def setUp(self):
        # Fresh in-memory DB each test; schema auto-created by get_connection
        self.conn = get_connection(":memory:")

        # Insert deterministic posts directly with known likes/comments/scores
        # Ordering (DESC): pHigh > pMid > pLow > p4 > p5
        posts = [
            ("pHigh", "author1", "High score", NOW - 1000, 10, 0),  # ~2.3979
            ("pMid",  "author2", "Mid score",  NOW - 900,  2,  0),  # ~1.0986
            ("pLow",  "author3", "Low score",  NOW - 800,  0,  0),  # 0.0
            ("p4",    "author4", "Lower",      NOW - 700,  0,  0),  # 0.0 (id tie-breaker below pLow since id < pLow? NOTE: order uses (score,id) DESC)
            ("p5",    "author5", "Lowest",     NOW - 600,  0,  0),  # 0.0
        ]

        cur = self.conn.cursor()
        for pid, author, content, created_at, likes, comments in posts:
            score = make_score(likes, comments, created_at)
            cur.execute(
                "INSERT INTO posts (id, author_id, content, created_at, like_count, comment_count, score, last_score_update, is_deleted) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0);",
                (pid, author, content, created_at, likes, comments, score, NOW),
            )
        self.conn.commit()

        # Build the feed (preload top 3 to exercise batch cursor later)
        self.feed = NewsFeed(self.conn, preload_k=3, max_in_memory=3)

    def tearDown(self):
        self.conn.close()

    def test_get_latest_order(self):
        posts, next_cur = self.feed.get_latest(3)
        ids = [p["id"] for p in posts]
        # With our data, top3 should be: pHigh, pMid, pLow, p5, p4 by id desc
        # Since only 3 preloaded, and our preload_k=3, expect exactly these:
        self.assertEqual(ids, ["pHigh", "pMid", "pLow"])
        self.assertIsNotNone(next_cur)

    def test_like_then_comment_reorders(self):
        # Initially top is pHigh > pMid > (p5)
        top_before, _ = self.feed.get_latest(3)
        self.assertEqual([p["id"] for p in top_before], ["pHigh", "pMid", "pLow"])

        # Like pMid once (score increases but still below pHigh)
        upd = self.feed.like_post("pMid")
        self.assertIsNotNone(upd)
        self.assertEqual(upd["like_count"], 3)  # was 2
        # Still likely below pHigh
        top_after_like, _ = self.feed.get_latest(2)
        self.assertEqual(top_after_like[0]["id"], "pHigh")

        # Comment pMid once (1.5*log1p(1) boost) -> should surpass pHigh now
        upd2 = self.feed.comment_post("pMid", content="Nice one!", author_id="u1")
        self.assertIsNotNone(upd2)
        self.assertEqual(upd2["comment_count"], 1)
        # Re-check ordering; pMid should be first now
        top_after_comment, _ = self.feed.get_latest(2)
        self.assertEqual([p["id"] for p in top_after_comment], ["pMid", "pHigh"])

    def test_get_range_basic_and_paging(self):
        # Ask for top 2 in a wide score range
        res1, cur1 = self.feed.get_range(min_score=-1e9, max_score=1e9, n=2)
        self.assertEqual([p["id"] for p in res1], ["pHigh", "pMid"])
        self.assertIsNotNone(cur1)

        # Continue with cursor to get next page (should return the 3rd preloaded)
        res2, cur2 = self.feed.get_range(min_score=-1e9, max_score=1e9, n=2, cursor=cur1)
        # Third one should be p5 (see test_get_latest_order rationale)
        self.assertGreaterEqual(len(res2), 1)
        self.assertEqual(res2[0]["id"], "pLow")

    def test_fetch_new_batch(self):
        # Preload_k=3; cursor points to the last of those (p5).
        # There are still two lower/equal score posts in DB: p4 and pLow (both 0, ids p4 < pLow so order by id DESC: pLow then p4 or vice versa)
        loaded = self.feed.fetch_new_batch(batch_size=10)
        # We expect 2 more items loaded (p4 and pLow)
        self.assertEqual(loaded, 2)
        latest, _ = self.feed.get_latest(5)
        # Now top in this new batch should still show highest among loaded rows; but since we cleared memory, only p5 and p4 exist in-memory now.
        ids = [p["id"] for p in latest]
        self.assertIn("p5", ids)
        self.assertIn("p4", ids)

if __name__ == "__main__":
    unittest.main()
