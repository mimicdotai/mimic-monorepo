# Mimic API

FastAPI service with Spotify OAuth login, JWT authorization, and PostgreSQL storage for Spotify tokens.

## Setup

1. Create a [Spotify app](https://developer.spotify.com/dashboard) and add redirect URIs for each environment:
   - Local: `http://127.0.0.1:8000/auth/spotify/callback`
   - Production: `https://<your-domain>/auth/spotify/callback`

2. Start PostgreSQL and create a database:

```bash
createdb mimic
```

3. Copy env vars and fill in credentials:

```bash
cp .env.example .env
```

Generate a Fernet key for token encryption:

```bash
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

4. Run migrations:

```bash
uv run alembic upgrade head
```

5. Start the server:

```bash
uv run fastapi dev app/main.py
```

## Docker deployment

Build and run with Docker Compose (uses `.env` for configuration):

```bash
docker compose up --build
```

Or build and run the image directly:

```bash
docker build -t mimic-api .
docker run --rm -p 8000:8000 --env-file .env mimic-api
```

The container runs `alembic upgrade head` on startup by default, then starts Uvicorn on port `8000`. Override with environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `PORT` | `8000` | HTTP port inside the container |
| `RUN_MIGRATIONS` | `true` | Set to `false` to skip migrations on startup |
| `FORWARDED_ALLOW_IPS` | `*` | Trusted proxy IPs for `X-Forwarded-*` headers |

Set all required app secrets (`DATABASE_URL`, `JWT_SECRET_KEY`, Spotify keys, etc.) via `--env-file .env` or your platform's secret manager. Do not bake `.env` into the image.

Health check: `GET /` returns `{"status":"ok"}`.

## Auth flow

### Web (default)

1. Open `GET /auth/spotify/login` in a browser — redirects to Spotify.
2. After approval, Spotify redirects to `/auth/spotify/callback`.
3. The callback upserts the user and encrypted Spotify tokens in PostgreSQL, then returns your JWT:

```json
{
  "access_token": "<jwt>",
  "token_type": "bearer"
}
```

4. Use the JWT on protected routes:

```bash
curl -H "Authorization: Bearer <jwt>" http://127.0.0.1:8000/auth/me
```

5. Set a lyrics language preference (ISO 639-1 codes from `/public/languages`):

```bash
curl -X PUT -H "Authorization: Bearer <jwt>" \
  -H "Content-Type: application/json" \
  -d '{"language": "ja"}' \
  http://127.0.0.1:8000/auth/me/language
```

### Mobile (deep link)

1. Open the login URL with your app redirect URI:

```
GET /auth/spotify/login?redirect_uri=acme://auth/callback&client=mobile
```

2. After Spotify approval, the backend redirects to your app with a **one-time exchange code** (not a long-lived JWT):

```
acme://auth/callback?code=<exchange_code>
```

3. Redeem the code server-side:

```bash
curl -X POST http://127.0.0.1:8000/auth/exchange \
  -H "Content-Type: application/json" \
  -d '{"code": "<exchange_code>"}'
```

4. Store the returned JWT and use it on protected routes.

On error, the app receives:

```
acme://auth/callback?error=access_denied&error_description=...
```

Any app `redirect_uri` with a valid scheme is accepted (e.g. `mimic://auth/callback`, `exp://192.168.0.1:8081/--/auth/callback`).

Spotify always redirects to the **server** callback (`SPOTIFY_REDIRECT_URI`), not your app deep link. For production, set either:

```bash
PUBLIC_API_URL=https://mimic.example.com
```

or explicitly:

```bash
SPOTIFY_REDIRECT_URI=https://mimic.example.com/auth/spotify/callback
```

Register that HTTPS callback in the [Spotify app settings](https://developer.spotify.com/dashboard). The backend then redirects mobile clients to `acme://auth/callback?code=...`.

Re-login with consent if scopes were added:

```
http://127.0.0.1:8000/auth/spotify/login?consent=true&redirect_uri=acme://auth/callback
```

## Finding songs

For studying a song that is in none of the learner's playlists. All need a login and use the
study language.

- `GET /songs/search?q=` — songs with lyrics in the language whose title or artist holds the
  text. Mimic's own collection is searched first; with few results, Apple Music or Spotify is
  asked as well, and those songs come back with `has_lyrics: false` until looked up.
- `GET /songs/popular` — songs to start from that the learner does not have yet, and in
  `found` the songs kept from earlier searches.
- `POST /songs/{id}/prepare` — looks the lyrics up if needed; answers `ready`, `no_lyrics`,
  `other_language`, `unknown_song` or `try_again`.
- `POST /songs/{id}/save` — adds the song to the learner's "Found songs" playlist.
- `DELETE /songs/{id}/save` — takes it out again; the playlist goes with its last song.

## Public web pages

Served by the API itself, for the app stores and the sign-in providers to link to:

- `/` — home page: what Mimic is and what it reads from each music service
- `/privacy` — privacy policy
- `/terms` — terms of service
- `/copyright` — credits, and how a rights holder asks for lyrics to be removed
- `/health` — a one-line status answer

## Database schema

| Table | Purpose |
|-------|---------|
| `users` | Spotify profile snapshot and internal user identity |
| `spotify_credentials` | Encrypted access/refresh tokens, expiry, scopes |
| `playlists` | User playlist metadata synced from Spotify |
| `playlist_tracks` | Tracks within each playlist |
| `track_lyrics` | Lyrics fetched from LRCLIB, keyed by Spotify track ID |
| `track_meanings` | AI-generated song meaning per track + learner language (cached) |
| `flashcards` | User vocabulary flashcards generated from lyrics selections |

JWT `sub` is the internal `users.id` UUID. Spotify tokens stay server-side only.

## Playlists

On login, playlist sync runs in the background. Playlist metadata comes from `/me/playlists`; items are fetched via `/playlists/{id}/items` with the user's token. **Liked Songs** syncs via `/me/tracks` when `user-library-read` scope is granted.

**Note:** Re-login with consent if scopes were added after your first authorization:

```
http://127.0.0.1:8000/auth/spotify/login?consent=true
```

Some Spotify playlists (e.g. Discover Weekly) still cannot have tracks fetched via the API — those are skipped during sync.

## Lyrics

After playlist sync, lyrics are fetched automatically in the background from [LRCLIB](https://lrclib.net), a free lyrics API that needs no key. LRCLIB asks clients to identify themselves, so set a contact in `.env`:

```
LRCLIB_USER_AGENT=Mimic/0.1.0 (you@example.com)
```

LRCLIB does not say what language a lyric is in, so the API detects it from the text (`app/services/lyrics_language.py`) and stores an ISO 639-1 code, or `und` when it is not sure.

Lyrics are stored in `track_lyrics` (one row per unique Spotify track). Tracks with no match are stored with `status: not_found` so they aren't retried on every sync. If LRCLIB is unreachable nothing is stored and the track is tried again next time. `POST /lyrics/sync` works for about 45 seconds per call and reports the rest in `tracks_pending`.

```bash
curl -X POST -H "Authorization: Bearer <jwt>" http://127.0.0.1:8000/lyrics/sync
curl -H "Authorization: Bearer <jwt>" http://127.0.0.1:8000/lyrics/{spotify_track_id}
```

## Tracks with lyrics

List deduplicated tracks from all of the user's synced playlists that have **found** lyrics matching the user's **preferred language** (set via `PUT /auth/me/language`):

```bash
curl -H "Authorization: Bearer <jwt>" http://127.0.0.1:8000/tracks
```

Override the language filter explicitly:

```bash
curl -H "Authorization: Bearer <jwt>" "http://127.0.0.1:8000/tracks?language=ja"
```

`GET /playlists/{id}` also returns only tracks with lyrics in the user's preferred language. If no preference is set, track lists are empty until one is configured.

### Track album artwork

Album cover for a Spotify track (proxied or redirected from Spotify CDN). Resolved via Spotify `GET /tracks/{id}` — **not stored in the database**. URLs and image bytes are cached in memory (default 24h).

**Proxy (default)** — returns `image/jpeg` (or detected type) with `Cache-Control`:

```bash
curl -H "Authorization: Bearer <jwt>" \
  http://127.0.0.1:8000/tracks/{spotify_track_id}/image \
  --output cover.jpg
```

**Redirect** — `307` to Spotify CDN (still caches the resolved URL server-side):

```bash
curl -I -H "Authorization: Bearer <jwt>" \
  "http://127.0.0.1:8000/tracks/{spotify_track_id}/image?redirect=true"
```

Optional query: `?size=300` (preferred image height in pixels).

Use in the app as an `<Image source={{ uri: \`${API}/tracks/${id}/image`, headers: { Authorization: ... } }} />` URL.

### Track meaning (AI, cached)

Generate a learner-friendly English summary of what a song is about. Generated **once** per `(spotify_track_id, language)` and stored in `track_meanings`; later requests return the cached row.

```bash
curl -H "Authorization: Bearer <jwt>" \
  http://127.0.0.1:8000/tracks/{spotify_track_id}/meaning
```

Optional: `?language=ja` (defaults to user's `preferred_language`).

Response (`200`):

```json
{
  "spotify_track_id": "abc123",
  "track_name": "鉄道橋",
  "artist_name": "C子あまね",
  "language": "ja",
  "meaning": "This song explores...",
  "cached": false,
  "model_name": "gpt-4o-mini",
  "created_at": "2026-06-13T12:00:00Z"
}
```

`cached: true` when served from the database without calling OpenAI. Requires synced lyrics (`status: found`). Errors: `404` no lyrics, `503`/`504` OpenAI failure.

## Flashcards

Generate flashcard drafts from lyrics selections. With `OPENAI_COMPATIBLE_KEY` set, an AI model fills the card. Without it, the card is filled from free sources: Jisho (Japanese words), English Wiktionary (other languages), `pykakasi` for kana readings, and machine translation for lines (DeepL if `DEEPL_API_KEY` is set, otherwise MyMemory; `MYMEMORY_EMAIL` raises its daily allowance). Anything those cannot supply is left blank for the user to type. Line translations (`GET /lyrics/{id}/translation`) follow the same rule. The app reads cards aloud with the phone's own voice, so no audio files are generated and the `audio` URLs in responses are `null`; the R2 settings below are no longer needed for flashcards. Configure in `.env`:

```
OPENAI_COMPATIBLE_KEY=your_openai_api_key
S3_URL=https://<account_id>.r2.cloudflarestorage.com
S3_ACCESS_ID=...
S3_SECRET_ACCESS_KEY=...
S3_BUCKET=mimic
# Optional: public CDN base for permanent audio URLs
R2_PUBLIC_BASE_URL=https://cdn.example.com
```

### Generate draft

```bash
curl -X POST -H "Authorization: Bearer <jwt>" \
  -H "Content-Type: application/json" \
  -d '{
    "spotify_track_id": "abc123",
    "selection_type": "word",
    "selected_text": "意見",
    "context_line": "自分の意見を言ってください",
    "language": "ja"
  }' \
  http://127.0.0.1:8000/flashcards/generate
```

`language` is optional when the user has `preferred_language` set via `PUT /auth/me/language`.

Response (`200`):

```json
{
  "draft": {
    "front_word": "意見",
    "reading": "いけん",
    "meaning": "Opinion",
    "example_lyric": "自分の意見を言ってください",
    "example_translation": "Please state your opinion",
    "notes": "A noun meaning a view or opinion...",
    "source": {
      "spotify_track_id": "abc123",
      "track_name": "鉄道橋",
      "artist_name": "C子あまね",
      "lyric_snippet_start_ms": null,
      "lyric_snippet_label": null
    },
    "audio": {
      "word_url": "https://.../word.mp3",
      "example_url": "https://.../example.mp3",
      "snippet_url": "https://.../snippet.mp3"
    }
  }
}
```

Errors: `400` invalid input/language, `401` unauthorized, `404` track/lyrics not found, `422` validation, `429` rate limit, `503`/`504` OpenAI/TTS failure.

Drafts are cached in memory for one hour per `(user, track, selection)` to avoid duplicate AI calls.

### Save flashcard

After the user edits the draft in the app:

```bash
curl -X POST -H "Authorization: Bearer <jwt>" \
  -H "Content-Type: application/json" \
  -d '{
    "spotify_track_id": "abc123",
    "selection_type": "word",
    "front_word": "意見",
    "reading": "いけん",
    "meaning": "Opinion",
    "example_lyric": "自分の意見を言ってください",
    "example_translation": "Please state your opinion",
    "language": "ja",
    "is_suspended": false,
    "audio_word_url": "https://.../word.mp3",
    "audio_example_url": "https://.../example.mp3",
    "audio_snippet_url": "https://.../snippet.mp3"
  }' \
  http://127.0.0.1:8000/flashcards
```

Response (`201`):

```json
{
  "id": "uuid",
  "reps_completed": 0,
  "reps_total": 2,
  "created_at": "2026-06-13T12:00:00Z"
}
```

For `selection_type: "verse"`, the full lyric line is treated as `front_word` and meaning/translation cover the whole line.

### List flashcards

```bash
curl -H "Authorization: Bearer <jwt>" http://127.0.0.1:8000/flashcards
```

Optional query params: `?language=ja` to filter by language, `?include_suspended=true` to include suspended cards.

Response (`200`):

```json
{
  "total": 1,
  "flashcards": [
    {
      "id": "uuid",
      "spotify_track_id": "abc123",
      "selection_type": "word",
      "front_word": "意見",
      "reading": "いけん",
      "meaning": "Opinion",
      "example_lyric": "自分の意見を言ってください",
      "example_translation": "Please state your opinion",
      "notes": null,
      "language": "ja",
      "is_suspended": false,
      "reps_completed": 0,
      "reps_total": 2,
      "source": {
        "spotify_track_id": "abc123",
        "track_name": "鉄道橋",
        "artist_name": "C子あまね",
        "lyric_snippet_start_ms": null,
        "lyric_snippet_label": null
      },
      "audio": {
        "word_url": "https://...",
        "example_url": "https://...",
        "snippet_url": "https://..."
      },
      "created_at": "2026-06-13T12:00:00Z",
      "updated_at": "2026-06-13T12:00:00Z"
    }
  ]
}
```

## Fetching Spotify data

Use `get_valid_spotify_access_token(session, user_id)` from `app.services.spotify_tokens` in protected routes. It returns a valid access token and refreshes automatically when expired.

## Endpoints

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/auth/spotify/login` | No | Start Spotify OAuth (optional `redirect_uri`, `client`) |
| GET | `/auth/spotify/callback` | No | Spotify OAuth callback (JSON or deep-link redirect) |
| POST | `/auth/exchange` | No | Redeem one-time mobile exchange code for JWT |
| GET | `/auth/me` | Bearer JWT | Current user from database |
| GET | `/auth/me/language` | Bearer JWT | Get user's language preference |
| PUT | `/auth/me/language` | Bearer JWT | Set user's language preference |
| GET | `/playlists` | Bearer JWT | List stored playlists |
| GET | `/playlists/{id}` | Bearer JWT | Playlist with tracks |
| GET | `/tracks` | Bearer JWT | All playlist tracks that have lyrics (optional `?language=ja`) |
| GET | `/tracks/{spotify_track_id}/image` | Bearer JWT | Track album art (proxy or `?redirect=true`) |
| GET | `/tracks/{spotify_track_id}/meaning` | Bearer JWT | AI song meaning (generated once, then cached) |
| POST | `/playlists/sync` | Bearer JWT | Sync all playlists from Spotify |
| POST | `/playlists/sync/background` | Bearer JWT | Start sync in background |
| GET | `/lyrics/{spotify_track_id}` | Bearer JWT | Get stored lyrics for a track |
| GET | `/lyrics/{spotify_track_id}/translation` | Bearer JWT | English translation of each lyric line (generated once per track, then cached; needs OpenAI) |
| POST | `/lyrics/sync` | Bearer JWT | Fetch lyrics for all unsynced tracks |
| POST | `/lyrics/sync/background` | Bearer JWT | Start lyrics sync in background |
| POST | `/flashcards/generate` | Bearer JWT | AI-generate flashcard draft + TTS audio URLs |
| GET | `/flashcards` | Bearer JWT | List user's saved flashcards |
| POST | `/flashcards` | Bearer JWT | Save user-edited flashcard |
| DELETE | `/flashcards/{id}` | Bearer JWT | Delete a flashcard |
| GET | `/public/languages` | No | List supported translation languages |
| GET | `/public/playlists/{id}/items` | No | Fetch a public playlist and its tracks from Spotify |

Protect other routes with `get_current_user` from `app.auth.deps`.

## Public playlist lookup

Fetch any **public** Spotify playlist by ID. **No JWT required** for callers, but Spotify requires a user access token server-side — client credentials cannot read playlist items. The server calls `GET /playlists/{id}/items` with a stored user token.

The API uses, in order:
1. `SPOTIFY_SERVICE_REFRESH_TOKEN` from `.env` if set
2. Otherwise, the most recently logged-in user's stored Spotify token

```bash
curl http://127.0.0.1:8000/public/playlists/37i9dQZF1DXcBWIGoYBM5M/items
```

To set up a dedicated service account, log in once at `/auth/spotify/login?consent=true` and add the refresh token to `.env` as `SPOTIFY_SERVICE_REFRESH_TOKEN`. Or simply log in any user — that token will be used automatically as fallback.

Accepts a raw Spotify playlist ID, URI (`spotify:playlist:...`), or open.spotify.com URL path segment.
