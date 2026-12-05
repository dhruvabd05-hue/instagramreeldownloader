"""Public/authorized Instagram media URL extractor for Vercel Python Functions.

Supported public content:
- Reels (/reel/<shortcode>/)
- Posts and carousel posts (/p/<shortcode>/)
- IGTV posts (/tv/<shortcode>/)
- Public profile pictures (/<username>/)

Story and Highlight URLs are not supported by this API.
"""

import json
import re
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlencode, urlparse

import instaloader

POST_PATH = re.compile(r"^/(reel|p|tv)/([A-Za-z0-9_-]+)/?$")
PROFILE_PATH = re.compile(r"^/([A-Za-z0-9._]+)/?$")
ALLOWED_HOSTS = {"instagram.com", "www.instagram.com", "m.instagram.com"}


def send_json(handler, status, payload):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


def make_loader():
    return instaloader.Instaloader(
        quiet=True,
        save_metadata=False,
        download_comments=False,
        post_metadata_txt_pattern="",
        storyitem_metadata_txt_pattern="",
        max_connection_attempts=1,
        request_timeout=15.0,
    )


def media_item(index, media_type, media_url, thumbnail_url=None):
    return {
        "index": index,
        "media_type": media_type,
        "url": media_url,
        "thumbnail_url": thumbnail_url or (media_url if media_type == "image" else None),
    }


def post_to_payload(post, shortcode, source_kind):
    """Convert a public Post into a stable JSON response."""
    items = []
    media_count = int(post.mediacount or 1)

    if media_count > 1:
        for index, node in enumerate(post.get_sidecar_nodes(), start=1):
            if node.is_video and node.video_url:
                items.append(media_item(index, "video", node.video_url, node.display_url))
            else:
                items.append(media_item(index, "image", node.display_url))
        result_type = "carousel"
    else:
        if post.is_video:
            if not post.video_url:
                raise ValueError("Video URL is unavailable for this post.")
            items.append(media_item(1, "video", post.video_url, post.url))
        else:
            items.append(media_item(1, "image", post.url))
        result_type = "reel" if source_kind == "reel" else "post"

    if not items:
        raise ValueError("No accessible media was found in this Instagram post.")

    return {
        "success": True,
        "media_type": result_type,
        "source_type": source_kind,
        "shortcode": shortcode,
        "username": post.owner_username,
        "caption": post.caption or "",
        "hashtags": list(post.caption_hashtags or []),
        "count": len(items),
        "items": items,
        # Backwards-compatible fields for the original Reel API.
        "is_video": bool(items[0]["media_type"] == "video"),
        "video_url": items[0]["url"] if items[0]["media_type"] == "video" else None,
    }


class InstagramHandler(BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        params = parse_qs(urlparse(self.path).query)
        raw_url = params.get("url", [None])[0]

        if not raw_url:
            return send_json(self, 400, {
                "success": False,
                "error": "Missing required query parameter: url",
                "example": "/api/extract?url=https://www.instagram.com/reel/SHORTCODE/",
            })

        raw_url = raw_url.strip()
        if len(raw_url) > 2048:
            return send_json(self, 400, {"success": False, "error": "Instagram URL is too long."})

        try:
            parsed = urlparse(raw_url)
            if (
                parsed.scheme not in ("http", "https")
                or (parsed.hostname or "").lower() not in ALLOWED_HOSTS
            ):
                return send_json(self, 400, {
                    "success": False,
                    "error": "Only valid Instagram URLs are accepted.",
                })

            path = parsed.path or "/"

            post_match = POST_PATH.match(path)
            if post_match:
                source_kind, shortcode = post_match.groups()
                loader = make_loader()
                post = instaloader.Post.from_shortcode(loader.context, shortcode)
                payload = post_to_payload(post, shortcode, source_kind)
                media_items = payload["items"]

                if params.get("download", ["0"])[0] == "1":
                    try:
                        selected = int(params.get("item", ["1"])[0])
                    except (TypeError, ValueError):
                        return send_json(self, 400, {"success": False, "error": "The item parameter must be a number."})
                    if selected < 1 or selected > len(media_items):
                        return send_json(self, 404, {
                            "success": False,
                            "error": f"Item must be between 1 and {len(media_items)}.",
                        })
                    self.send_response(302)
                    self.send_header("Location", media_items[selected - 1]["url"])
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    return

                endpoint = "/api/extract"
                payload["download_endpoints"] = [
                    f"{endpoint}?{urlencode({'url': raw_url, 'download': '1', 'item': item['index']})}"
                    for item in media_items
                ]
                payload["download_endpoint"] = payload["download_endpoints"][0]
                payload["note"] = "Media CDN URLs are temporary. Request a fresh extraction if a link expires."
                return send_json(self, 200, payload)

            profile_match = PROFILE_PATH.match(path)
            if profile_match:
                username = profile_match.group(1)
                # Avoid treating reserved Instagram routes as profile names.
                if username.lower() in {"accounts", "explore", "direct", "developer", "about", "legal", "emails", "p", "reel", "tv", "stories"}:
                    return send_json(self, 400, {"success": False, "error": "Unsupported Instagram URL."})

                loader = make_loader()
                profile = instaloader.Profile.from_username(loader.context, username)
                picture_url = profile.profile_pic_url
                item = media_item(1, "image", picture_url)
                if params.get("download", ["0"])[0] == "1":
                    self.send_response(302)
                    self.send_header("Location", picture_url)
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    return

                endpoint = "/api/extract"
                download_endpoint = f"{endpoint}?{urlencode({'url': raw_url, 'download': '1', 'item': '1'})}"
                return send_json(self, 200, {
                    "success": True,
                    "media_type": "profile_picture",
                    "username": profile.username,
                    "full_name": profile.full_name or "",
                    "is_private": bool(profile.is_private),
                    "count": 1,
                    "items": [item],
                    "download_endpoint": download_endpoint,
                    "note": "The profile picture URL may be temporary; Instagram may provide a lower-resolution version without login.",
                })

            return send_json(self, 400, {
                "success": False,
                "error": "Unsupported Instagram URL. Use a Reel, post, carousel, or profile URL.",
            })

        except ValueError as exc:
            return send_json(self, 422, {"success": False, "error": str(exc)})
        except Exception as exc:
            # Do not return upstream exception details or session/request data.
            print("Instagram extraction error:", type(exc).__name__)
            return send_json(self, 502, {
                "success": False,
                "error": "Instagram could not provide this media. It may be private, removed, unavailable, or temporarily rate-limited.",
            })

    def log_message(self, format, *args):
        print(format % args)


# Vercel expects a BaseHTTPRequestHandler subclass named `handler`.
handler = InstagramHandler
