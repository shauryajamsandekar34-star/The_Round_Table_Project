# Roundtable — Real-Time Multilingual Live Captions SaaS

Roundtable is a real-time multilingual communication platform where every participant speaks from their own device and reads live translated captions in their preferred language.

---

## Architecture Overview

```text
BNB26_DoomCoders_Internal_Round/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, CORS, rate limiter, lifespan
│   │   ├── config.py            # Environment settings & supported languages
│   │   ├── auth/                # Firebase ID token verification & dependencies
│   │   ├── billing/             # Free/Pro/Team entitlements, usage metering, Razorpay sandbox
│   │   ├── db/                  # SQLAlchemy 2.0 async engine & models
│   │   ├── realtime/            # WebSocket room manager (in-memory + Redis Pub/Sub) & /ws handler
│   │   ├── routers/             # /health, /api/auth, /api/rooms, /api/billing
│   │   └── translation/         # Modular providers (Azure, Google, Gemini, Ollama) + TTL/LRU cache
│   ├── alembic/                 # Database migrations
│   ├── tests/                   # Pytest unit, API, auth, billing, & WebSocket test suite
│   ├── main.py                  # Uvicorn entrypoint (`uvicorn main:app`)
│   ├── translation_proxy.py     # Optional proxy for local TranslateGemma Ollama setups
│   ├── requirements.txt
│   └── .env.example
└── frontend/
    ├── src/
    │   ├── context/             # AuthContext (Firebase) & ThemeContext (Dark/Light)
    │   ├── components/          # Navbar, ProtectedRoute, Footer
    │   ├── lib/api.js           # Authenticated fetch client
    │   └── pages/               # Landing, Login, Signup, Dashboard, Create/Join/Live Room, Settings, Pricing, Billing, Support
    ├── package.json
    └── .env.example
```

### Supported Languages
`English (en)`, `Hindi (hi)`, `Marathi (mr)`, `Tamil (ta)`, `Telugu (te)`, `Kannada (kn)`, `Gujarati (gu)`, `Bengali (bn)`.

---

## Local Development Setup

### 1. Backend Setup

```bash
cd backend
cp .env.example .env
# Using uv (or python -m venv .venv)
uv venv --python 3.12
.venv\Scripts\activate      # Windows PowerShell: .venv\Scripts\Activate.ps1
uv pip install -r requirements.txt

# Run database migrations (defaults to local SQLite; configure DATABASE_URL for PostgreSQL)
python -m alembic upgrade head

# Start the FastAPI server
python -m uvicorn main:app --reload --port 8000
```

### 2. Frontend Setup

```bash
cd frontend
cp .env.example .env
# Add your Firebase Web App credentials in frontend/.env
npm install
npm run dev
```

Open `http://localhost:5173` in **Google Chrome** or **Microsoft Edge** for live browser speech recognition (`SpeechRecognition`). Participants on other browsers can still read live translated captions and type captions.

---

## Environment Variables

### Backend (`backend/.env`)

| Variable | Purpose | Default / Example |
| :--- | :--- | :--- |
| `APP_ENV` | `development` or `production` | `development` |
| `CORS_ORIGINS` | Comma-separated allowed frontend URLs (never `*` in prod) | `http://localhost:5173` |
| `DATABASE_URL` | Async SQLAlchemy URL (`sqlite+aiosqlite` or `postgresql+asyncpg`) | `sqlite+aiosqlite:///./roundtable.db` |
| `REDIS_URL` | Optional Redis URL for multi-instance WebSocket Pub/Sub | _(empty = single-node)_ |
| `TRANSLATION_PROVIDER` | `auto` (cloud failover), `azure`, `google`, `gemini`, `mymemory`, or `ollama` | `auto` |
| `AZURE_TRANSLATOR_KEY` | Microsoft Azure AI Translator key | _(empty)_ |
| `AZURE_TRANSLATOR_REGION` | Azure Translator region | `centralindia` |
| `GOOGLE_TRANSLATE_API_KEY` | Google Cloud Translation API key | _(empty)_ |
| `GEMINI_API_KEY` | Google Gemini API key (free tier at AI Studio, no card needed) | _(empty)_ |
| `MYMEMORY_ENABLED` | Zero-cost public fallback when no API keys are set | `true` |
| `MYMEMORY_EMAIL` | Optional email raising MyMemory free quota from 5k to 50k chars/day | _(empty)_ |
| `OLLAMA_URL` | Local/tunnelled Ollama endpoint | `http://127.0.0.1:11434/api/generate` |
| `FIREBASE_PROJECT_ID` | Firebase project ID for JWT verification | `roundtable-78095` |
| `FIREBASE_CREDENTIALS_PATH` | Optional path to Firebase Admin service account JSON | _(empty = public JWKS)_ |
| `RAZORPAY_TEST_MODE` | Keeps billing strictly in sandbox/test mode | `true` |
| `RAZORPAY_KEY_ID` | Razorpay Test Key ID (`rzp_test_...`) | _(empty = local sandbox)_ |
| `RAZORPAY_KEY_SECRET` | Razorpay Test Key Secret | _(empty)_ |
| `RAZORPAY_WEBHOOK_SECRET` | Razorpay Webhook HMAC secret | _(empty)_ |

### Frontend (`frontend/.env`)

| Variable | Purpose |
| :--- | :--- |
| `VITE_API_BASE_URL` | Backend REST base URL (`http://127.0.0.1:8000` locally) |
| `VITE_WS_URL` | Backend WebSocket base URL (`ws://127.0.0.1:8000/ws` locally) |
| `VITE_FIREBASE_*` | Firebase Web SDK configuration fields |
| `VITE_RAZORPAY_KEY_ID` | Optional Razorpay public test key (`rzp_test_...`) |

---

## Running Tests & Build Checks

### Backend Tests
```bash
cd backend
python -m pytest -v
```
Covers translation caching/retries/mocked providers, Firebase auth enforcement, room creation & plan entitlements, live WebSocket caption fan-out/ping-pong, and Razorpay sandbox checkout & HMAC webhook verification.

### Frontend Production Build
```bash
cd frontend
npm run build
```

---

## Database Migrations (Alembic)

When modifying SQLAlchemy models in `backend/app/db/models.py`:
```bash
cd backend
alembic revision --autogenerate -m "describe_change"
alembic upgrade head
```

---

## Production Deployment Guide

### Recommended Hosting Stack (WebSocket-Compatible)
- **Frontend (`frontend/dist`)**: **Vercel** or **Cloudflare Pages** (global CDN, SPA rewrite to `index.html`).
- **Backend (FastAPI + WebSockets)**: **Railway**, **Fly.io**, or **Render (paid always-on instance)** — *do not deploy the FastAPI WebSocket backend to serverless functions (AWS Lambda / Vercel Functions), as serverless environments terminate persistent WebSockets.*
- **Database**: **Neon** or **Supabase** PostgreSQL (`postgresql+asyncpg://...`).
- **Real-time Scaling (optional)**: **Upstash Redis** (`REDIS_URL=rediss://...`) when running 2+ backend instances.

### Production Checklist (Web & Android APK — No Ollama Required)
1. **End users and APK installs never need Ollama or API keys**: all translation runs on your hosted FastAPI backend using your server-side cloud credentials (`TRANSLATION_PROVIDER=auto` automatically prioritizes Azure -> Google -> Gemini with failover).
2. Set `APP_ENV=production` and restrict `CORS_ORIGINS` to your web frontend domain plus APK origins if packaging with Capacitor (`capacitor://localhost,https://localhost,http://localhost`).
3. Configure at least one cloud translation key on the server (`AZURE_TRANSLATOR_KEY` recommended). Optionally set `GEMINI_API_KEY` as both a cloud translation failover and server-side Speech-to-Text fallback (`POST /api/speech/transcribe`) for Android APK WebViews that lack browser `SpeechRecognition`.
4. Provision PostgreSQL and run `python -m alembic upgrade head`.
5. Set `VITE_API_BASE_URL=https://api.yourdomain.com` and `VITE_WS_URL=wss://api.yourdomain.com/ws` in `frontend/.env` before running `npm run build` for web or Android APK (TWA / Capacitor).
6. Keep `RAZORPAY_TEST_MODE=true` until merchant KYC, privacy policy, terms of service, and business billing setup are complete.

---

## Troubleshooting

- **WebSocket closes immediately with `4001`**: Firebase token missing or `FIREBASE_PROJECT_ID` mismatch between frontend and backend.
- **No speech captions appear**: Ensure you are using Chrome/Edge over `https://` (or `localhost`) and microphone permission is granted.
- **`alembic` fails on SQLite vs PostgreSQL**: Ensure `DATABASE_URL` uses `sqlite+aiosqlite:///...` for SQLite or `postgresql+asyncpg://...` for PostgreSQL.
