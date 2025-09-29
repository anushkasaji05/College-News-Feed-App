# test_db.py
from db import get_connection, populate_sample_posts, preload_top_k, get_post, increment_like, insert_comment, fetch_next_batch, get_posts_range_db





def main():
    conn = get_connection(":memory:")
    populate_sample_posts(conn, count=5)
    rows = preload_top_k(conn, 10)
    print("Preloaded rows count:", len(rows))
    print("Top post (summary):", rows[0])
    pid = rows[0]['id']
    print("get_post:", get_post(conn, pid))
    res = increment_like(conn, pid)
    print("after like (db returned):", res)
    comment_res = insert_comment(conn, pid, author_id="tester", content="Nice post!")
    print("after comment (db returned):", comment_res)
    batch = fetch_next_batch(conn, cursor_score=None, cursor_id=None, batch_size=3)
    print("Fetched batch size:", len(batch))
    for b in batch:
        print("  ", b['id'], "score=", b['score'])
    range_rows = get_posts_range_db(conn, -1e9, 1e9, n=3, cursor=None)
    print("Range query returned:", len(range_rows))
    conn.close()
    

if __name__ == "__main__":
    main()
