"""Shared helpers for Instagram Platform endpoints on Vercel."""
import hashlib
import hmac
import json
import os
import time
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

import requests

APP_ID = os.getenv("IG_APP_ID", "1785298772540586").strip()
# Intentionally no hard-coded app-secret fallback. Set IG_APP_SECRET in Vercel.
APP_SECRET = os.getenv("IG_APP_SECRET", "").strip()
REDIRECT_URI = os.getenv("IG_REDIRECT_URI", "").strip()
GRAPH_VERSION = os.getenv("IG_GRAPH_VERSION", "v27.0").strip()
IG_GRAPH = "https://graph.instagram.com"
FB_GRAPH = "https://graph.facebook.com"

class APIHandler(BaseHTTPRequestHandler):
    def json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", os.getenv("IG_CORS_ORIGIN", "*"))
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", os.getenv("IG_CORS_ORIGIN", "*"))
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()

    def params(self):
        values = parse_qs(urlparse(self.path).query)
        result = {k: v[-1] for k, v in values.items() if v}
        if self.command in ("POST", "PUT"):
            try:
                length = min(int(self.headers.get("Content-Length", "0")), 65536)
                raw = self.rfile.read(length) if length else b""
                if raw:
                    data = json.loads(raw.decode("utf-8"))
                    if isinstance(data, dict):
                        result.update(data)
                    elif self.headers.get("Content-Type", "").startswith("application/x-www-form-urlencoded"):
                        from urllib.parse import parse_qs as pqs
                        result.update({k: v[-1] for k, v in pqs(raw.decode()).items() if v})
            except (ValueError, UnicodeDecodeError):
                pass
        auth = self.headers.get("Authorization", "")
        if auth.lower().startswith("bearer ") and "access_token" not in result:
            result["access_token"] = auth[7:].strip()
        return result

    def require_config(self, secret=True):
        missing = []
        if not APP_ID: missing.append("IG_APP_ID")
        if secret and not APP_SECRET: missing.append("IG_APP_SECRET")
        if missing:
            self.json(500, {"success": False, "error": "Server configuration is incomplete.", "missing_environment_variables": missing})
            return False
        return True

    def upstream(self, method, url, **kwargs):
        kwargs.setdefault("timeout", (5, 15))
        kwargs.setdefault("headers", {"Accept": "application/json"})
        response = requests.request(method, url, **kwargs)
        try:
            data = response.json()
        except ValueError:
            data = {"error": {"message": "Meta returned a non-JSON response."}}
        if not response.ok or (isinstance(data, dict) and data.get("error")):
            err = data.get("error", {}) if isinstance(data, dict) else {}
            message = err.get("message", "Meta API request failed.") if isinstance(err, dict) else str(err)
            raise MetaAPIError(message, response.status_code, err.get("code") if isinstance(err, dict) else None)
        return data

    def log_message(self, fmt, *args):
        # Avoid logging query strings, which may contain OAuth codes or tokens.
        print("Instagram API request:", self.command, urlparse(self.path).path, self.log_date_time_string())

class MetaAPIError(Exception):
    def __init__(self, message, status=502, code=None):
        super().__init__(message)
        self.status = status if 400 <= status <= 599 else 502
        self.code = code

def fail_upstream(handler, exc):
    handler.json(exc.status, {"success": False, "error": str(exc), "meta_error_code": exc.code})

def signed_state():
    if not APP_SECRET:
        raise RuntimeError("IG_APP_SECRET is not configured.")
    issued = str(int(time.time()))
    mac = hmac.new(APP_SECRET.encode(), issued.encode(), hashlib.sha256).hexdigest()
    return issued + "." + mac

def verify_state(state):
    try:
        issued, supplied = state.split(".", 1)
        age = int(time.time()) - int(issued)
        expected = hmac.new(APP_SECRET.encode(), issued.encode(), hashlib.sha256).hexdigest()
        return 0 <= age <= 600 and hmac.compare_digest(supplied, expected)
    except Exception:
        return False

def normalize_profile(profile):
    return {
        "id": profile.get("id"),
        "username": profile.get("username"),
        "name": profile.get("name"),
        "account_type": profile.get("account_type"),
        "biography": profile.get("biography") or profile.get("bio") or "",
        "bio": profile.get("biography") or profile.get("bio") or "",
        "profile_picture_url": profile.get("profile_picture_url") or profile.get("dp_url"),
        "dp_url": profile.get("profile_picture_url") or profile.get("dp_url"),
        "followers_count": profile.get("followers_count"),
        "follows_count": profile.get("follows_count"),
        "media_count": profile.get("media_count"),
    }
