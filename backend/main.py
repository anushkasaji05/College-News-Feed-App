from fastapi import FastAPI, HTTPException # type: ignore
from fastapi.staticfiles import StaticFiles # type: ignore
from fastapi.responses import FileResponse # type: ignore
from pydantic import BaseModel # type: ignore
from typing import Optional
import os

from service import (
    get_posts,
    get_hot_posts,
    get_cold_posts,
    add_comment,
    get_comments,
    like_post
)

app = FastAPI()

# Serve static files
app.mount("/static", StaticFiles(directory="../frontend"), name="static")

# Serve index.html
@app.get("/")
async def root():
    return FileResponse("../frontend/index.html")

# ---- Request Models ----
class CommentRequest(BaseModel):
    post_id: str
    content: str
    author_id: Optional[str] = None

class LikeRequest(BaseModel):
    post_id: str

# ---- API Endpoints ----

@app.get("/api/posts")
def api_get_posts(limit: int = 10, offset: int = 0):
    posts = get_posts(limit=limit, offset=offset)
    return {"posts": posts}

@app.get("/api/posts/hot")
def api_get_hot(limit: int = 10):
    posts = get_hot_posts(limit=limit)
    return {"posts": posts}

@app.get("/api/posts/cold")
def api_get_cold(limit: int = 10):
    posts = get_cold_posts(limit=limit)
    return {"posts": posts}

@app.post("/api/posts/comment")
def api_add_comment(req: CommentRequest):
    res = add_comment(req.post_id, req.content, req.author_id)
    if res is None:
        raise HTTPException(status_code=404, detail="Post not found")
    return res

@app.get("/api/posts/{post_id}/comments")
def api_get_comments(post_id: str):
    comments = get_comments(post_id)
    return {"comments": comments}

@app.post("/api/posts/like")
def api_like_post(req: LikeRequest):
    res = like_post(req.post_id)
    if res is None:
        raise HTTPException(status_code=404, detail="Post not found")
    return res
