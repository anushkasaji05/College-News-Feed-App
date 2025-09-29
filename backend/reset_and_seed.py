# reset_and_seed.py
import time
import uuid
import db
from typing import Optional

DB_PATH = "feed.db"   # change if you use a different path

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


def main():
    conn = db.get_connection(DB_PATH)
    cur = conn.cursor()

    # 1) wipe existing data (comments first due to FK)
    cur.execute("BEGIN;")
    cur.execute("DELETE FROM comments;")
    cur.execute("DELETE FROM posts;")
    cur.execute("COMMIT;")

    # 2) prepare deterministic sample data (15 posts)
    #    Each tuple = (likes, number_of_comments)
    sample_data = [
        (0, 0),  (1, 0),  (0, 1),  (2, 1),  (3, 2),
        (5, 0),  (0, 5),  (4, 3),  (6, 1),  (2, 6),
        (10, 0), (0, 10), (7, 4),  (8, 2),  (5, 5),
    ]

    now_ts = int(time.time())

    # 3) insert posts + comments in a single transaction
    cur.execute("BEGIN;")

    for i, (likes, n_comments) in enumerate(sample_data, start=1):
        post_id = str(uuid.uuid4())
        author_id = f"author_{i}"
        created_at = now_ts - i * 60  # stagger by 1 minute per post

        score = compute_score(created_at, likes, n_comments)

        # Insert the post first (so FK on comments.post_id is satisfied)
        cur.execute(
            """
            INSERT INTO posts
            (id, author_id, content, created_at, like_count, comment_count, score, last_score_update)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                post_id,
                author_id,
                f"Sample post {i}",
                created_at,
                likes,
                n_comments,     # <- set from actual number of comments we will insert
                score,
                now_ts,
            ),
        )

        # Insert n_comments comments for this post
        for j in range(1, n_comments + 1):
            comment_id = str(uuid.uuid4())
            comment_author = f"c_author_{((i + j) % 7) + 1}"
            comment_created = created_at + j  # keep chronological order
            comment_text = f"Comment {j} on Sample post {i}"

            cur.execute(
                """
                INSERT INTO comments
                (id, post_id, author_id, content, created_at)
                VALUES (?, ?, ?, ?, ?);
                """,
                (
                    comment_id,
                    post_id,
                    comment_author,
                    comment_text,
                    comment_created,
                ),
            )

    cur.execute("COMMIT;")

    # 4) (optional) compact
    cur.execute("VACUUM;")
    conn.commit()

    print("Reset complete. Inserted 15 posts with comments and computed scores.")

if __name__ == "__main__":
    main()
