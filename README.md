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
