from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse
import requests, random
from urllib.parse import urlparse
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from utils import limiter

app = FastAPI(title="Instagram Public API")

# Attach middleware for rate limiting
app.state.limiter = limiter
app.add_middleware(SlowAPIMiddleware)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)",
    "Mozilla/5.0 (X11; Linux x86_64)"
]

def extract_username(input_url: str):
    try:
        parsed = urlparse(input_url)
        path = parsed.path.strip("/")
        return path.split("/")[0]
    except:
        return None


def fetch_data(username: str):
    url = f"https://www.instagram.com/{username}/?__a=1&__d=dis"
    headers = {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "application/json"
    }
    response = requests.get(url, headers=headers, timeout=10)
    if response.status_code != 200:
        return None
    return response.json()

@app.exception_handler(RateLimitExceeded)
def rate_limit_handler(request: Request, exc: RateLimitExceeded):
    return JSONResponse(status_code=429, content={"status": "error", "message": "Rate limit exceeded"})

@app.get("/")
def home():
    return {
        "message": "Instagram Public API (FastAPI with Anti Rate Limit)",
        "usage": "/api/insta?url=https://www.instagram.com/username/"
    }

@app.get("/api/insta")
@limiter.limit("5/minute")  # 5 requests per minute per IP
def insta_lookup(url: str = Query(...)):
    username = extract_username(url)
    if not username:
        return JSONResponse(status_code=400, content={"status": "error", "message": "Invalid Instagram URL"})

    data = fetch_data(username)
    if not data:
        return JSONResponse(status_code=404, content={"status": "error", "message": "User not found or private"})

    user = data["graphql"]["user"]

    profile_info = {
        "username": user["username"],
        "full_name": user["full_name"],
        "biography": user["biography"],
        "external_url": user["external_url"],
        "followers": user["edge_followed_by"]["count"],
        "following": user["edge_follow"]["count"],
        "posts_count": user["edge_owner_to_timeline_media"]["count"],
        "is_private": user["is_private"],
        "is_verified": user["is_verified"],
        "profile_pic_hd": user["profile_pic_url_hd"],
        "category": user.get("category_name"),
        "professional_account_type": user.get("professional_account_type")
    }

    posts_data = []
    reels_data = []

    edges = user["edge_owner_to_timeline_media"]["edges"]

    for edge in edges[:15]:  # limit for safety
        node = edge["node"]
        post_info = {
            "id": node["id"],
            "shortcode": node["shortcode"],
            "caption": node["edge_media_to_caption"]["edges"][0]["node"]["text"] if node["edge_media_to_caption"]["edges"] else "",
            "likes": node["edge_liked_by"]["count"],
            "comments": node["edge_media_to_comment"]["count"],
            "media_type": node["__typename"],
            "media_url": node["display_url"],
            "timestamp": node["taken_at_timestamp"]
        }
        posts_data.append(post_info)
        if node["__typename"] == "GraphVideo":
            reels_data.append(post_info)

    return {
        "status": "success",
        "profile": profile_info,
        "posts": posts_data,
        "reels": reels_data,
        "posts_returned": len(posts_data),
        "reels_returned": len(reels_data)
    }