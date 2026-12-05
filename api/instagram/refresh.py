"""GET/POST /api/instagram/refresh — refresh an active long-lived Instagram token."""
from api.ig_common import APIHandler, IG_GRAPH, MetaAPIError, fail_upstream

class handler(APIHandler):
    def do_GET(self):
        self.run_refresh()
    def do_POST(self):
        self.run_refresh()
    def run_refresh(self):
        if not self.require_config(secret=False): return
        token = self.params().get("access_token")
        if not token:
            return self.json(400, {"success": False, "error": "Provide access_token in JSON body or Authorization: Bearer header."})
        try:
            data = self.upstream("GET", IG_GRAPH + "/refresh_access_token", params={
                "grant_type": "ig_refresh_token", "access_token": token,
            })
            self.json(200, {"success": True, "access_token": data.get("access_token"), "token_type": "bearer", "expires_in": data.get("expires_in")})
        except MetaAPIError as exc:
            fail_upstream(self, exc)
        except Exception:
            self.json(504, {"success": False, "error": "Token refresh failed or timed out."})
