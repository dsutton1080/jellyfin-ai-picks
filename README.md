# jellyfin-ai-picks

Self-hosted recommendation layer for Jellyfin powered by a local LLM. Generates a personalized "AI Picks" batch with a 1–2 sentence *why* for each pick, optionally writes the batch back to a Jellyfin Collection, and serves a small dashboard at a Coolify-managed domain.

```
┌─────────────────────────────────────────────────────────────┐
│  Jellyfin  ◄──► ai-picks-api  ◄──► llama.cpp (Gemma 4 E4B)  │
│                       │                                      │
│                       ▼                                      │
│                  SQLite (picks.db)                           │
│                       ▲                                      │
│                 ai-picks-web                                 │
└─────────────────────────────────────────────────────────────┘
```

## Stack
- **API**: FastAPI + httpx (Python 3.12) — Jellyfin client, OpenAI-compatible LLM client, SQLite cache.
- **Web**: Vite + React 18 + TS + Tailwind 3 — single page, pick grid, regenerate button.
- **LLM**: Gemma 4 E4B served via llama.cpp / llama-swap at an OpenAI-compatible endpoint.
- **Deploy**: Docker Compose locally; Coolify in production at `aipicks.dsutton.dev`.

## Quick start

```bash
git clone git@github.com:dsutton1080/jellyfin-ai-picks.git
cd jellyfin-ai-picks
cp .env.example .env
# Edit .env: set JELLYFIN_API_KEY, JELLYFIN_USER_ID, confirm LLM_BASE_URL
docker compose up -d --build

# First batch (read-only; COLLECTION_WRITE_ENABLED=false by default)
curl -X POST http://localhost:8420/regenerate

# Open dashboard
xdg-open http://localhost:8421
```

## Configuration

All settings live in `.env` — see `.env.example` for the full list. Key fields:

| Variable | Default | Notes |
|----------|---------|-------|
| `JELLYFIN_URL` | `http://host.docker.internal:8096` | Use `host.docker.internal` because Jellyfin runs on host network |
| `JELLYFIN_API_KEY` | — | Dashboard → API Keys → "+" in Jellyfin |
| `JELLYFIN_USER_ID` | — | Get via `curl -H "X-Emby-Token: $KEY" http://localhost:8096/Users` |
| `LLM_BASE_URL` | `http://host.docker.internal:9080/v1` | llama.cpp / llama-swap OpenAI endpoint |
| `LLM_MODEL` | `gemma4-e4b` | Whatever your llama-swap config maps to |
| `PICKS_COUNT` | `12` | How many picks per batch |
| `SAFE_BET_RATIO` | `0.7` | Fraction of `safe_bet` vs `stretch_pick` |
| `CANDIDATE_POOL_SIZE` | `60` | Unwatched items sent to the LLM (keep small for E4B context) |
| `COLLECTION_WRITE_ENABLED` | `false` | Flip to `true` after eyeballing first batch |
| `UPTIME_KUMA_PUSH_URL` | — | Optional push monitor heartbeat |

## API endpoints

| Method | Path | What |
|--------|------|------|
| `GET`  | `/picks` | Latest picks with hydrated Jellyfin metadata + poster URLs |
| `POST` | `/regenerate` | Generate a new batch (history → candidates → LLM → DB → optional collection) |
| `GET`  | `/health` | Reachability of Jellyfin + LLM + last batch timestamp |

## Cron

Add to your crontab to regenerate nightly at 3 AM:

```
0 3 * * * curl -fsS -X POST http://localhost:8420/regenerate >> /home/dsutton/logs/ai-picks/regenerate.log 2>&1
```

Make sure `/home/dsutton/logs/ai-picks/` exists.

## Coolify deploy

1. New Application → Git Repository → `dsutton1080/jellyfin-ai-picks` (private — connect via GitHub App).
2. Build pack: **Docker Compose**.
3. Domains:
   - `aipicks.dsutton.dev` → web (port 80)
   - `aipicks-api.dsutton.dev` → api (port 8420)
4. Environment variables: paste everything from `.env`, plus set `VITE_API_BASE_URL=https://aipicks-api.dsutton.dev` at build time.
5. Deploy.

## Tests

```bash
cd api
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

## Local smoke test (without docker)

```bash
cd api
python -m venv .venv && source .venv/bin/activate
pip install -e .
# Copy .env to api/.env or export individually
export JELLYFIN_URL=http://localhost:8096
export JELLYFIN_API_KEY=...
export JELLYFIN_USER_ID=...
export LLM_BASE_URL=http://localhost:9080/v1
export DB_PATH=./picks.db
uvicorn src.main:app --port 8420 --reload
curl -X POST http://localhost:8420/regenerate | jq
```

## Roadmap

- **Cycle 1 (this)**: end-to-end MVP — single user, JSON-mode picks, optional collection write.
- **Cycle 2**: thumbs up/down feedback, blacklist UI, multi-user.
- **Cycle 3**: embedding-based similarity, watch-history re-ranking, episode-level recs.

## License
MIT
