import json
import re
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

import instaloader

REEL_PATH = re.compile(r"^/(?:reel|p|tv)/([A-Za-z0-9_-]+)/?$")


def send_json(handler, status, payload):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


class handler(BaseHTTPRequestHandler):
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
                "example": "/api/reel?url=https://www.instagram.com/reel/SHORTCODE/"
            })

        try:
            parsed = urlparse(raw_url.strip())
            if parsed.scheme not in ("http", "https") or parsed.hostname not in (
                "instagram.com", "www.instagram.com"
            ):
                return send_json(self, 400, {
                    "success": False,
                    "error": "Only Instagram URLs are accepted."
                })

            match = REEL_PATH.match(parsed.path)
            if not match:
                return send_json(self, 400, {
                    "success": False,
                    "error": "Invalid Instagram Reel URL."
                })

            shortcode = match.group(1)
            loader = instaloader.Instaloader(
                quiet=True,
                save_metadata=False,
                download_comments=False,
                post_metadata_txt_pattern=""
            )
            post = instaloader.Post.from_shortcode(loader.context, shortcode)

            if not post.is_video or not post.video_url:
                return send_json(self, 422, {
                    "success": False,
                    "error": "This Instagram post does not contain an accessible video."
                })

            video_url = post.video_url

            if params.get("download", ["0"])[0] == "1":
                self.send_response(302)
                self.send_header("Location", video_url)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                return

            return send_json(self, 200, {
                "success": True,
                "shortcode": shortcode,
                "caption": post.caption or "",
                "is_video": True,
                "video_url": video_url,
                "download_endpoint": f"/api/reel?url={raw_url}&download=1",
                "note": "The video_url is temporary and may expire."
            })

        except Exception as exc:
            print("Reel extraction error:", type(exc).__name__, str(exc)[:250])
            return send_json(self, 502, {
                "success": False,
                "error": "Could not extract this reel. It may be private, removed, or Instagram may be rate-limiting this request."
            })

    def log_message(self, format, *args):
        print(format % args)
