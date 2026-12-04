# Instagram Reel Extractor API (Vercel)

Extracts a video URL from a publicly accessible Instagram Reel.

## Deploy

1. Upload the ZIP contents to a GitHub repository.
2. Import the repository into Vercel and deploy with default settings.
3. Your API endpoint will be:

`https://YOUR-PROJECT.vercel.app/api/reel?url=INSTAGRAM_REEL_URL`

## Extract URL

`GET /api/reel?url=https://www.instagram.com/reel/SHORTCODE/`

Returns JSON containing `video_url` and `download_endpoint`.

## Download redirect

`GET /api/reel?url=https://www.instagram.com/reel/SHORTCODE/&download=1`

Returns HTTP 302 redirecting to Instagram's temporary media URL.

## Limitations

- Publicly accessible content only; no private-account bypass.
- Instagram may rate-limit or block cloud/serverless IP addresses.
- Instagram can change its systems, so extraction is not guaranteed.
- The media CDN URL may expire; request a fresh one when needed.
- Use only content you own or have permission to download, and respect creator rights and Instagram's terms.
