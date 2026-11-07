# 🎬 Short Drama & Movie API (`movie-api`)

A clean, modular, high-performance FastAPI service dedicated to discovering, filtering, and streaming short drama movies and episode content from platforms like **ShortFlix** and **ReelShort**.

---

## 🏗 Project Architecture

```
movie-api/
├── app/
│   ├── main.py                     # FastAPI app factory & CORS setup
│   ├── core/
│   │   ├── config.py               # Environment configuration
│   │   └── cache.py                # In-memory TTL caching engine
│   ├── schemas/                    # Pydantic request & response models
│   │   ├── movie.py                # MovieContentResponse, MovieListItem, GenreItem, etc.
│   │   └── browse.py               # BrowseResponse, ShelfItem, BannerItem
│   ├── services/                   # Scraper engines & business logic
│   │   ├── base.py                 # BaseMovieService interface
│   │   ├── shortflix.py            # ShortFlix catalog, metadata & m3u8 stream parser
│   │   ├── reelshort.py            # ReelShort catalog, metadata & stream parser
│   │   └── movie_manager.py        # Unified aggregator, search & dispatcher
│   └── api/                        # Route controllers
│       └── v1/
│           ├── router.py           # Combined v1 API router
│           └── endpoints/
│               ├── movie.py        # /movie/content, /trending, /list, /genres
│               └── browse.py       # /browse, /shelf, /services, /languages
├── tests/
│   └── test_movie_api.py           # Comprehensive integration tests
├── requirements.txt
├── run.py                          # CLI runner entrypoint
└── README.md
```

---

## 🚀 Quick Start

### 1. Setup Virtual Environment
```bash
cd movie-api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Run Server

Optionally copy `.env.example` to `.env` and edit it. Existing environment variables
take precedence over the local file.

```bash
python run.py
```
Or with uvicorn:
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Interactive documentation:
- **Swagger UI:** [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- **ReDoc:** [http://127.0.0.1:8000/redoc](http://127.0.0.1:8000/redoc)

---

## Deploy to Vercel

Deploy the standalone API in this folder. The repository's `backend/` contains
local download and automation tasks, and `src/` contains frontend source without
a standalone frontend build setup; these are separate from this deployment.

### Vercel dashboard

1. Push this repository to your Git provider and import it as a new Vercel project.
2. Set **Root Directory** to `movie-api`.
3. Select the **FastAPI** framework preset. Leave the Build Command, Output
   Directory, and Install Command overrides disabled so Vercel uses its defaults.
4. Add these environment variables for Production and Preview:

   | Variable | Value |
   |---|---|
   | `DEBUG` | `false` |
   | `CACHE_ENABLED` | `true` |
   | `CACHE_TTL_SECONDS` | `300` |
   | `CORS_ORIGINS` | Your frontend origin, e.g. `https://your-frontend.vercel.app`; separate multiple origins with commas |

5. Deploy. Check `https://your-project.vercel.app/health` and open
   `https://your-project.vercel.app/docs` to try the endpoints.

No database, Redis, or provider credentials are required by this service.
`HOST` and `PORT` are only used by the local runner.

### Vercel CLI

Run from the repository root, using a Vercel CLI version that supports services:

```bash
npx vercel          # run from the repository root
```

This API is deployed as the `movie-api` service of the repository's multi-service
Vercel project (see the root `vercel.json`). Public requests to `/api/v1/*` are
routed here; everything else goes to the `backend` service. Set the environment
variables in the Vercel dashboard, then deploy to production with `npx vercel --prod`.
Use `npx vercel dev` from the repository root to run both services locally.

`.python-version` selects Python 3.12. The in-memory cache is temporary and separate
for each running function instance. Upstream providers can reject datacenter
requests or return unavailable streams; check the Vercel function logs when an
upstream request fails.

To connect your frontend, set its `VITE_API_BASE_URL` to
`https://your-project.vercel.app` (without `/api` or a trailing slash) and rebuild it.
On the shared domain only `/api/v1/...` reaches this service.

---

## 📚 API Endpoints

### 1. Trending, Listing & Genres

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/movie/trending?limit=15&platform=all` | Top trending & popular dramas across platforms |
| `GET` | `/api/v1/movie/list?page=1&limit=20&genre=ceo&platform=all&search=...` | Paginated listing with filtering by genre, platform & search keyword |
| `GET` | `/api/v1/movie/genres?platform=all` | List all available drama genres with counts |
| `GET` | `/api/v1/movie/genres/{genre_slug}` | Shortcut to get dramas under a specific genre (e.g. `/genres/ceo`, `/genres/werewolf`, `/genres/romance`) |

### 2. Movie Content & Streaming

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/v1/movie/content` | Extract full drama details & all episode `.m3u8` streams by JSON body `{"url": "..."}` |
| `GET` | `/api/v1/movie/content?url=...` | Same as POST via query param |
| `GET` | `/api/v1/movie/content?url=...&episode=2` | Resolve a fresh public stream for the selected episode, bypassing cached content |
| `GET` | `/api/v1/movie/supported-platforms` | List supported platforms (`shortflix`, `reelshort`, `tencent`) and sample URLs |
| `GET` | `/api/v1/movie/detect?url=...` | Detect platform from URL |

**Platform notes:**
- **ShortFlix & ReelShort**: Direct `.m3u8` streams are extracted where available. ReelShort catalog pages may provide chapter metadata without direct stream URLs; pass `episode=N` to resolve another episode from its public episode page.
- **Tencent Video (`v.qq.com` / `wetv.vip`)**: Provides complete episode listings and metadata. On Vercel serverless (`movie-api`), `stream_url` is `null` because `yt-dlp` is not present; each episode exposes `page_url` (e.g. `https://v.qq.com/x/cover/<cid>/<vid>.html`). Pass this `page_url` to the local `backend` downloader (`POST /api/movie/download`) or `research/download_tencent.py` to download the video or resolve streams. On the local `backend`, `stream_url` is resolved directly via `yt-dlp`. A null URL means the provider has not supplied a public stream or requires local extraction.

### 3. Shelves & Catalog Browsing

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/browse?service=ReelShort&language=English` | Category shelves & banners |
| `GET` | `/api/v1/browse/shelf?url=...&page=1` | Paginated shelf collection |

---

## 💡 Example Requests

### 1. Get Trending Movies
```bash
curl "http://127.0.0.1:8000/api/v1/movie/trending?limit=5"
```

### 2. Filter Movies by Genre (e.g. CEO or Romance)
```bash
curl "http://127.0.0.1:8000/api/v1/movie/genres/ceo?limit=10"
```

### 3. Search Movies
```bash
curl "http://127.0.0.1:8000/api/v1/movie/list?search=cat&page=1&limit=10"
```

### 4. Extract Complete Drama Content & m3u8 Streams
```bash
curl -X POST http://127.0.0.1:8000/api/v1/movie/content \
  -H "Content-Type: application/json" \
  -d '{"url": "https://www.shortflix.net/id/videos/what-the-demon-lord-is-a-cat"}'
```

---

## 🧪 Tests

```bash
cd movie-api
.venv/bin/python3 tests/test_movie_api.py
```
