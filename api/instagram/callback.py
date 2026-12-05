"""GET /api/instagram/callback — exchange OAuth code and upgrade token."""
from urllib.parse import urlencode
from api.ig_common import APIHandler, APP_ID, APP_SECRET, REDIRECT_URI, IG_GRAPH, MetaAPIError, fail_upstream, verify_state

class handler(APIHandler):
    def do_GET(self):
        if not self.require_config(): return
        if not REDIRECT_URI:
            return self.json(500, {"success": False, "error": "IG_REDIRECT_URI is not configured."})
        p = self.params()
        if p.get("error"):
            return self.json(400, {"success": False, "error": p.get("error_description") or p["error"]})
        code, state = p.get("code"), p.get("state")
        if not code or not state:
            return self.json(400, {"success": False, "error": "Missing OAuth code or state."})
        if not verify_state(state):
            return self.json(400, {"success": False, "error": "Invalid or expired OAuth state. Start authorization again."})
        try:
            short = self.upstream("POST", "https://api.instagram.com/oauth/access_token", data={
                "client_id": APP_ID, "client_secret": APP_SECRET,
                "grant_type": "authorization_code", "redirect_uri": REDIRECT_URI,
                "code": code,
            })
            short_token = short.get("access_token")
            if not short_token:
                return self.json(502, {"success": False, "error": "Meta did not return a short-lived access token."})
            long = self.upstream("GET", IG_GRAPH + "/access_token", params={
                "grant_type": "ig_exchange_token", "client_secret": APP_SECRET,
                "access_token": short_token,
            })
            return self.json(200, {
                "success": True, "access_token": long.get("access_token"),
                "token_type": "bearer", "expires_in": long.get("expires_in"),
                "user_id": short.get("user_id"),
                "note": "Store this token securely on your server. This stateless API does not persist tokens.",
            })
        except MetaAPIError as exc:
            fail_upstream(self, exc)
        except Exception as exc:
            self.json(504, {"success": False, "error": "OAuth exchange failed or timed out.", "detail": str(exc)[:300]})
