# Instagram Media Extractor API (Vercel)

This project now supports extracting media URLs from public Instagram content that the API can access.

## Supported media types

| Type | URL format | Result |
|---|---|---|
| Reels | `https://www.instagram.com/reel/SHORTCODE/` | Video URL and thumbnail |
| Posts | `https://www.instagram.com/p/SHORTCODE/` | Image or video URL |
| Carousel posts | `https://www.instagram.com/p/SHORTCODE/` | Every image/video item, separately |
| IGTV | `https://www.instagram.com/tv/SHORTCODE/` | Video URL and thumbnail |
| Profile picture | `https://www.instagram.com/USERNAME/` | Profile picture URL |

Stories and Highlights have been removed and are not supported.

## Deploy

1. Upload the ZIP contents to a GitHub repository.
2. Import the repository into Vercel and deploy.
3. Use the general endpoint:

`https://YOUR-PROJECT.vercel.app/api/extract?url=INSTAGRAM_URL`

The old endpoint remains available for compatibility:

`https://YOUR-PROJECT.vercel.app/api/reel?url=INSTAGRAM_REEL_URL`

Both endpoints now use the same extractor.

## Extract media URLs

`GET /api/extract?url=https://www.instagram.com/reel/SHORTCODE/`

The JSON response includes `media_type`, `caption`, `hashtags`, `items`, `count`, and download endpoints. Each item contains a `media_type`, `url`, and (when available) `thumbnail_url`.

For carousel posts, `items` contains every carousel item. Each item gets its own download endpoint.

## Download / redirect

First item:

`GET /api/extract?url=INSTAGRAM_URL&download=1`

Specific carousel item (1-based index):

`GET /api/extract?url=INSTAGRAM_URL&download=1&item=2`

The API responds with HTTP 302 to Instagram's temporary media URL.

## Limitations and responsible use

- Publicly accessible content only; no private-account bypass.
- Stories and Highlights are not supported by this project.
- Instagram may rate-limit or block cloud/serverless IP addresses. The DP route first tries Instaloader, then falls back to public profile-page metadata; both can still be blocked by Instagram.
- Instagram can change its systems, so extraction is not guaranteed.
- Media CDN URLs may expire; request a fresh extraction when a URL expires.
- Use only media you own or have permission to download. Respect creator rights and Instagram's terms.


## Instagram Platform OAuth and profile API

The existing `/api/extract` and `/api/reel` media routes are preserved. New Vercel Python routes:

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/instagram/oauth` | GET | Returns the Instagram authorization URL |
| `/api/instagram/callback` | GET | Validates signed state, exchanges code, upgrades to a long-lived token |
| `/api/instagram/refresh` | GET or POST | Refreshes an active long-lived Instagram Login token |
| `/api/instagram/profile` | GET or POST | Reads the connected professional account's profile |
| `/api/instagram/business_discovery` | GET or POST | Looks up another eligible Business/Creator account |

### Vercel environment variables

Set these in Vercel → Project → Settings → Environment Variables, then redeploy:

- `IG_APP_ID` — defaults to the app ID currently configured in the source.
- `IG_APP_SECRET` — **required; do not put the secret in source control or frontend code.**
- `IG_REDIRECT_URI` — exact callback URL, for example `https://YOUR-PROJECT.vercel.app/api/instagram/callback`. Add the same URL to the Meta app's valid OAuth redirect URIs.
- `IG_GRAPH_VERSION` — optional, defaults to `v27.0`.
- `IG_CORS_ORIGIN` — optional; set to your website origin instead of `*` for production.

The App Secret supplied during development has been exposed in chat. Rotate/regenerate it in the Meta app dashboard and put the replacement only in Vercel as `IG_APP_SECRET`. For security, this project deliberately does not hard-code an App Secret fallback even though an App ID fallback is present.

### Example calls

1. `GET /api/instagram/oauth` → open the returned `authorization_url` in a browser.
2. Meta redirects to the configured callback. The callback returns `access_token`, `expires_in`, and `user_id`. Store the token securely on your server; this API is stateless and does not persist it.
3. `POST /api/instagram/profile` with JSON `{"access_token":"..."}` or an `Authorization: Bearer ...` header.
4. `POST /api/instagram/refresh` with JSON `{"access_token":"..."}`.
5. `POST /api/instagram/business_discovery` with JSON `{"access_token":"FACEBOOK_LOGIN_TOKEN","ig_user_id":"CONNECTED_IG_USER_ID","target_username":"username"}`.

### Important Meta API constraints

- Instagram Login uses `graph.instagram.com` and the `instagram_business_basic` permission for the connected Business/Creator account. The requested fields depend on the account type, permissions, and current Meta API availability.
- Business Discovery is a separate Instagram Graph API capability using `graph.facebook.com`. It requires a compatible Facebook Login token, the required permissions, and an eligible connected professional Instagram account ID. An Instagram Login token from `/api/instagram/oauth` is not guaranteed to work for Business Discovery; use the Facebook Login setup required by Meta for that feature.
- Personal/consumer accounts and private data outside the API's permissions are not exposed.
- OAuth tokens are returned to the caller and are not stored by these stateless functions. Do not expose tokens in browser URLs, logs, or public frontend code.


OAuth authorization URL patch: adds `enable_fb_login=0` and `force_authentication=1` to the Instagram Login authorization URL. The short-lived code exchange posts to `https://api.instagram.com/oauth/access_token`; the long-lived token exchange remains on `graph.instagram.com`.
