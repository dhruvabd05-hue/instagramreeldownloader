"""GET/POST /api/instagram/profile — connected professional account fields."""
from api.ig_common import APIHandler, IG_GRAPH, MetaAPIError, fail_upstream, normalize_profile

FIELDS = "id,username,name,account_type,biography,profile_picture_url,followers_count,follows_count,media_count"

class handler(APIHandler):
    def do_GET(self):
        self.run_profile()
    def do_POST(self):
        self.run_profile()
    def run_profile(self):
        if not self.require_config(secret=False): return
        token = self.params().get("access_token")
        if not token:
            return self.json(400, {"success": False, "error": "Provide access_token in JSON body or Authorization: Bearer header."})
        try:
            data = self.upstream("GET", IG_GRAPH + "/me", params={"fields": FIELDS, "access_token": token})
            self.json(200, {"success": True, "profile": normalize_profile(data)})
        except MetaAPIError as exc:
            fail_upstream(self, exc)
        except Exception:
            self.json(504, {"success": False, "error": "Profile lookup failed or timed out."})
