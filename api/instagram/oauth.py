"""GET /api/instagram/oauth — create Instagram Login authorization URL."""
from urllib.parse import urlencode
from api.ig_common import APIHandler, APP_ID, APP_SECRET, REDIRECT_URI, signed_state

class handler(APIHandler):
    def do_GET(self):
        if not self.require_config(): return
        if not REDIRECT_URI:
            return self.json(500, {"success": False, "error": "Set IG_REDIRECT_URI to this deployment's callback URL."})
        try:
            state = signed_state()
            query = urlencode({
                "client_id": APP_ID,
                "redirect_uri": REDIRECT_URI,
                "response_type": "code",
                "scope": "instagram_business_basic",
                "state": state,
                "enable_fb_login": "0",
                "force_authentication": "1",
            })
            self.json(200, {"success": True, "authorization_url": "https://www.instagram.com/oauth/authorize?" + query, "state_expires_in": 600})
        except Exception as exc:
            self.json(500, {"success": False, "error": str(exc)})
