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
from html import unescape
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlencode, urlparse

import requests

import instaloader

POST_PATH = re.compile(r"^/(reel|p|tv)/([A-Za-z0-9_-]+)/?$")
PROFILE_PATH = re.compile(r"^/([A-Za-z0-9._]+)/?$")
ALLOWED_HOSTS = {"instagram.com", "www.instagram.com", "m.instagram.com"}

INSTAGRAM_IMAGE_HOST_SUFFIXES = (
    ".cdninstagram.com",
    ".fbcdn.net",
    ".instagram.com",
)


class _OpenGraphImageParser(HTMLParser):
    """Read the public profile page's Open Graph image without executing scripts."""

    def __init__(self):
        super().__init__()
        self.image_url = None

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "meta" or self.image_url:
            return
        values = {str(key).lower(): value for key, value in attrs}
        property_name = (values.get("property") or values.get("name") or "").lower()
        if property_name in {"og:image", "twitter:image"}:
            candidate = values.get("content")
            if candidate:
                self.image_url = unescape(candidate.strip())


def is_instagram_image_url(value):
    """Only allow HTTPS image URLs hosted by Instagram's image CDN."""
    if not isinstance(value, str) or len(value) > 8192:
        return False
    try:
        parsed = urlparse(value.strip())
        host = (parsed.hostname or "").lower()
        return (
            parsed.scheme == "https"
            and parsed.username is None
            and parsed.password is None
            and any(host.endswith(suffix) for suffix in INSTAGRAM_IMAGE_HOST_SUFFIXES)
        )
    except Exception:
        return False


def _decode_json_string(raw_value):
    try:
        return json.loads('"' + raw_value + '"')
    except (json.JSONDecodeError, TypeError):
        return None


def profile_picture_from_public_page(username):
    """Fallback: read public profile metadata when Instaloader's profile query is blocked.

    This does not sign in, access private content, or attempt to bypass Instagram
    access controls. Instagram may still return a login wall or rate-limit Vercel.
    """
    url = f"https://www.instagram.com/{username}/"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Cache-Control": "no-cache",
    }
    response = requests.get(url, headers=headers, timeout=(4, 9), allow_redirects=True)
    # Instagram sometimes returns 404 for automated/server-side requests even
    # when a public profile exists. Do not mislabel that response as a confirmed
    # missing account; report it as an unavailable lookup instead.
    if response.status_code == 404:
        raise PermissionError(
            "Instagram did not make this profile available to the server. "
            "The username may be incorrect, or Instagram may be restricting automated requests. "
            "Try the public profile URL again later."
        )
    if response.status_code in (401, 403, 429):
        raise PermissionError("Instagram temporarily restricted this profile lookup. Please try again later.")
    response.raise_for_status()

    final_host = (urlparse(response.url).hostname or "").lower()
    if final_host not in ALLOWED_HOSTS:
        raise PermissionError("Instagram redirected the profile request to a restricted page.")

    html_text = response.text[:3_000_000]
    parser = _OpenGraphImageParser()
    parser.feed(html_text)
    candidates = []
    if parser.image_url:
        candidates.append(parser.image_url)

    # Instagram changes its embedded JSON structure from time to time. Prefer
    # the HD key when it is present, then fall back to the standard profile image.
    for key in ("profile_pic_url_hd", "profile_pic_url"):
        pattern = re.compile(r'"' + key + r'"\s*:\s*"((?:\\.|[^"\\])*)"')
        for match in pattern.finditer(html_text):
            decoded = _decode_json_string(match.group(1))
            if decoded:
                candidates.append(decoded)
                break

    for candidate in candidates:
        candidate = unescape(candidate).replace("\\u0026", "&").replace("\\/", "/")
        if is_instagram_image_url(candidate):
            return candidate

    raise LookupError(
        "Instagram did not expose a public profile picture to the server. "
        "The account may be private, unavailable, or Instagram may be restricting automated requests."
    )


def extract_profile_picture(username):
    """Resolve a public profile picture, trying Instaloader then page metadata."""
    loader_error = None
    try:
        loader = make_loader()
        profile = instaloader.Profile.from_username(loader.context, username)
        picture_url = profile.profile_pic_url
        if is_instagram_image_url(picture_url):
            return {
                "success": True,
                "media_type": "profile_picture",
                "username": profile.username,
                "full_name": profile.full_name or "",
                "is_private": bool(profile.is_private),
                "count": 1,
                "items": [media_item(1, "image", picture_url)],
                "note": "Instagram may provide a lower-resolution profile picture to unauthenticated visitors.",
            }
    except Exception as exc:
        loader_error = type(exc).__name__
        print("Instaloader profile lookup failed:", loader_error)

    try:
        picture_url = profile_picture_from_public_page(username)
        return {
            "success": True,
            "media_type": "profile_picture",
            "username": username,
            "full_name": "",
            "is_private": False,
            "count": 1,
            "items": [media_item(1, "image", picture_url)],
            "note": "Profile picture found in public profile metadata. Image quality is controlled by Instagram.",
        }
    except PermissionError as exc:
        raise PermissionError(str(exc)) from None
    except LookupError as exc:
        raise LookupError(str(exc)) from None
    except requests.RequestException as exc:
        print("Public profile page fallback failed:", type(exc).__name__)
        raise RuntimeError(
            "Instagram could not be reached from the Vercel server. Please try again later."
        ) from None
    except Exception as exc:
        print("Public profile page fallback failed:", type(exc).__name__)
        raise RuntimeError(
            "Could not retrieve this profile picture. Instagram may be temporarily blocking the request."
        ) from None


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
        request_timeout=9.0,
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
                if username.lower() in {"accounts", "explore", "direct", "developer", "about", "legal", "emails", "p", "reel", "reels", "tv", "stories"}:
                    return send_json(self, 400, {"success": False, "error": "Unsupported Instagram URL."})

                payload = extract_profile_picture(username)
                picture_url = payload["items"][0]["url"]

                if params.get("download", ["0"])[0] == "1":
                    self.send_response(302)
                    self.send_header("Location", picture_url)
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    return

                endpoint = "/api/extract"
                download_endpoint = f"{endpoint}?{urlencode({'url': raw_url, 'download': '1', 'item': '1'})}"
                payload["download_endpoint"] = download_endpoint
                return send_json(self, 200, payload)

            return send_json(self, 400, {
                "success": False,
                "error": "Unsupported Instagram URL. Use a Reel, post, carousel, or profile URL.",
            })

        except ValueError as exc:
            return send_json(self, 422, {"success": False, "error": str(exc)})
        except LookupError as exc:
            return send_json(self, 404, {"success": False, "error": str(exc)})
        except PermissionError as exc:
            return send_json(self, 503, {"success": False, "error": str(exc)})
        except requests.Timeout:
            return send_json(self, 504, {
                "success": False,
                "error": "Instagram took too long to respond. Please try again later.",
            })
        except Exception as exc:
            # Do not return raw upstream exception details, cookies, or session data.
            print("Instagram extraction error:", type(exc).__name__)
            return send_json(self, 502, {
                "success": False,
                "error": "Instagram could not provide this media. It may be private, removed, unavailable, or temporarily rate-limited.",
            })

    def log_message(self, format, *args):
        print(format % args)


# Vercel expects a BaseHTTPRequestHandler subclass named `handler`.
handler = InstagramHandler
