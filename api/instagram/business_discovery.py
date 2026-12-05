"""GET/POST /api/instagram/business_discovery — lookup a public professional account."""
from urllib.parse import quote
from api.ig_common import APIHandler, FB_GRAPH, GRAPH_VERSION, MetaAPIError, fail_upstream, normalize_profile

DISCOVERY_FIELDS = "id,username,name,account_type,biography,profile_picture_url,followers_count,follows_count,media_count"

class handler(APIHandler):
    def do_GET(self):
        self.run_lookup()
    def do_POST(self):
        self.run_lookup()
    def run_lookup(self):
        if not self.require_config(secret=False): return
        p = self.params()
        token, ig_user_id, username = p.get("access_token"), p.get("ig_user_id"), p.get("target_username")
        if not all((token, ig_user_id, username)):
            return self.json(400, {"success": False, "error": "Required: access_token, ig_user_id, target_username."})
        username = username.strip().lstrip("@")
        if not username or len(username) > 30 or not all(c.isalnum() or c in "._" for c in username):
            return self.json(400, {"success": False, "error": "target_username is not a valid Instagram username."})
        # Business Discovery is a Facebook Login / Instagram Graph API capability.
        # It requires a compatible Facebook user token and permissions; an Instagram
        # Login token from /oauth may not authorize this endpoint.
        fields = "business_discovery.username(" + username + "){" + DISCOVERY_FIELDS + "}"
        url = f"{FB_GRAPH}/{GRAPH_VERSION}/{quote(str(ig_user_id), safe='')}"
        try:
            data = self.upstream("GET", url, params={"fields": fields, "access_token": token})
            profile = data.get("business_discovery")
            if not profile:
                return self.json(404, {"success": False, "error": "No Business/Creator account was returned for this username."})
            self.json(200, {"success": True, "profile": normalize_profile(profile)})
        except MetaAPIError as exc:
            fail_upstream(self, exc)
        except Exception:
            self.json(504, {"success": False, "error": "Business Discovery lookup failed or timed out."})
