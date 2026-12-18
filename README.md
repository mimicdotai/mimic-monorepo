# Mimic

Learn languages through the music you already listen to. Mimic connects to your Spotify account, syncs playlists, fetches lyrics, and turns words and phrases from songs into AI-generated flashcards with audio. Review vocabulary with spaced repetition, explore song meanings, and study from tracks in your library.

## Monorepo structure

```
mimic-monorepo/
├── backend/       # FastAPI API — auth, playlists, lyrics, flashcards, SRS
└── mimic-expo/    # Expo (React Native) mobile app
```

| Package | Stack | Purpose |
|---------|-------|---------|
| [`backend/`](backend/) | Python 3.12, FastAPI, PostgreSQL, Alembic | Spotify OAuth, playlist sync, LRCLIB lyrics, OpenAI flashcard generation |
| [`mimic-expo/`](mimic-expo/) | Expo 56, React Native, Expo Router, Uniwind | iOS/Android app — onboarding, track browsing, flashcard creation, daily review |

For full API documentation, auth flows, and endpoint reference, see [`backend/README.md`](backend/README.md).

## Features

- **Spotify login** — OAuth with deep-link support for mobile
- **Playlist sync** — Import playlists and Liked Songs from Spotify
- **Lyrics** — Fetched from LRCLIB (free, no API key), with the language detected from the text and matched to your target language
- **Flashcards** — Tap words or lines in lyrics to generate AI-filled cards, read aloud with the phone's built-in voice
- **Spaced repetition** — Daily review decks and session-based SRS
- **Song meanings** — AI-generated summaries of what a song is about (cached per track + language)
- **Supported languages** — Japanese, Italian, French, Nepali, Norwegian (ISO 639-1)

## Prerequisites

- [Node.js](https://nodejs.org/) and [Bun](https://bun.sh/) (or npm) for the mobile app
- [Python 3.12+](https://www.python.org/) and [uv](https://docs.astral.sh/uv/) for the API
- [PostgreSQL](https://www.postgresql.org/)
- A [Spotify Developer app](https://developer.spotify.com/dashboard)
- Optional: OpenAI API key (without one, cards and translations use free dictionaries and machine translation)

## Quick start

### 1. Backend

```bash
cd backend

# Create database
createdb mimic

# Configure environment (create .env with required vars — see below)
# cp .env.example .env

# Generate a Fernet key for encrypting Spotify tokens
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

# Run migrations and start the API
uv run alembic upgrade head
uv run fastapi dev app/main.py
```

The API runs at `http://127.0.0.1:8000`. Health check: `GET /` → `{"status":"ok"}`.

**Docker:**

```bash
cd backend
docker compose up --build
```

### 2. Mobile app

```bash
cd mimic-expo
bun install   # or npm install

# Point the app at your local API (optional — defaults to 127.0.0.1:8000)
export EXPO_PUBLIC_API_URL=http://127.0.0.1:8000

bun start     # or npx expo start
```

Use a development build (`expo-dev-client`) for Spotify OAuth deep links. On Android emulators, the app defaults to `10.0.2.2:8000` for the API host.

**EAS builds:**

```bash
cd mimic-expo
npx eas-cli build --profile development
```

## Environment variables

### Backend (`backend/.env`)

| Variable | Required | Description |
|----------|----------|-------------|
| `SPOTIFY_CLIENT_ID` | Yes | Spotify app client ID |
| `SPOTIFY_CLIENT_SECRET` | Yes | Spotify app client secret |
| `JWT_SECRET_KEY` | Yes | Secret for signing JWTs |
| `TOKEN_ENCRYPTION_KEY` | Yes | Fernet key for encrypting Spotify tokens at rest |
| `DATABASE_URL` | Yes | PostgreSQL URL (default: `postgresql+asyncpg://postgres:postgres@localhost:5432/mimic`) |
| `SPOTIFY_REDIRECT_URI` | No | OAuth callback (default: `http://127.0.0.1:8000/auth/spotify/callback`) |
| `PUBLIC_API_URL` | No | Public API origin for production OAuth callbacks |
| `LRCLIB_USER_AGENT` | No | How the API identifies itself to LRCLIB, e.g. `Mimic/0.1.0 (you@example.com)` |
| `OPENAI_COMPATIBLE_KEY` | No | Key for any OpenAI-compatible AI service (set `OPENAI_COMPATIBLE_URL` and `MODEL_NAME` to match). Needed for song meanings; optional for cards and translations |
| `AI_FEATURES` | No | Which features use the AI model: `all` (default) or a comma-separated list of `meaning`, `cards`, `translation`, `notes` (the "in this line" note on a word card, and meanings for words the free dictionaries do not explain). The rest use dictionaries and machine translation |
| `S3_URL`, `S3_ACCESS_ID`, `S3_SECRET_ACCESS_KEY` | No | Cloudflare R2 (S3-compatible) for flashcard audio |
| `R2_PUBLIC_BASE_URL` | No | Public CDN base URL for audio files |
| `SPOTIFY_SERVICE_REFRESH_TOKEN` | No | Dedicated token for public playlist lookups |

Register these Spotify redirect URIs in your Spotify app settings:

- Local: `http://127.0.0.1:8000/auth/spotify/callback`
- Production: `https://<your-domain>/auth/spotify/callback`

### Mobile app

| Variable | Required | Description |
|----------|----------|-------------|
| `EXPO_PUBLIC_API_URL` | No | API base URL (default: `http://127.0.0.1:8000` on iOS/simulator, `http://10.0.2.2:8000` on Android emulator) |

The app uses the `acme://auth/callback` deep link scheme for Spotify OAuth (configured in `mimic-expo/app.json`).

## How it works

```mermaid
flowchart LR
  App[Mimic app] -->|JWT| API[FastAPI backend]
  API -->|OAuth| Spotify[Spotify]
  API -->|Lyrics| LRCLIB[LRCLIB]
  API -->|Generate cards + meanings| OpenAI[OpenAI]
  API -->|Audio storage| R2[Cloudflare R2]
  API --> DB[(PostgreSQL)]
```

1. User logs in with Spotify via the mobile app.
2. Backend stores encrypted tokens and syncs playlists in the background.
3. Lyrics are fetched from LRCLIB for tracks in the user's target language.
4. User selects words or lines in lyrics to generate flashcard drafts (AI). The app speaks them with the phone's text-to-speech.
5. Saved flashcards enter an SRS queue for daily review.

## Development

| Task | Command |
|------|---------|
| Run API locally | `cd backend && uv run fastapi dev app/main.py` |
| Run DB migrations | `cd backend && uv run alembic upgrade head` |
| Create migration | `cd backend && uv run alembic revision --autogenerate -m "description"` |
| Start Expo dev server | `cd mimic-expo && bun start` |
| Run on iOS simulator | `cd mimic-expo && bun ios` |
| Run on Android emulator | `cd mimic-expo && bun android` |

## License

Private project — all rights reserved unless otherwise noted.
