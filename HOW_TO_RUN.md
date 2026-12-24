# How to Run Yaadein 1.0

Quick copy-paste command guide for running **Yaadein 1.0** locally on Windows (PowerShell), Docker, and mobile.

---

## 1. Local Development (No Docker Required)

Your `.env` file already configures SQLite (`yaadein_dev.db`), demo auth (`AUTH_MODE=demo`), and your API keys. If setting up fresh on another machine, first copy `.env.example` to `.env`:

```powershell
cd "d:\My Coding Project\Yaadein 1.0"
Copy-Item .env.example .env
```

### Terminal 1 — Start Backend (FastAPI)

```powershell
cd "d:\My Coding Project\Yaadein 1.0"
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8080 --reload
```

- API Root: http://127.0.0.1:8080/
- OpenAPI / Swagger Docs: http://127.0.0.1:8080/docs
- Health Check: http://127.0.0.1:8080/health

### Terminal 2 — Start Frontend (React + Vite)

```powershell
cd "d:\My Coding Project\Yaadein 1.0\frontend"
npm run dev -- --host 127.0.0.1 --port 5173
```

- Web App: http://127.0.0.1:5173/

*(First time only, run `npm install` inside `frontend\` before `npm run dev`.)*

---

## 2. Active AI Models (`.env`)

| Role | Provider | Model |
| :--- | :--- | :--- |
| Voice transcription | Groq | `whisper-large-v3-turbo` |
| JSON metadata extraction & search intent | Groq | `openai/gpt-oss-20b` |
| Vision description & grounded storytelling | Gemini | `gemini-3.5-flash-lite` |
| 768-dim vector embeddings | Gemini | `gemini-embedding-001` |

> If `GROQ_API_KEY` is unset, audio transcription and metadata extraction automatically fall back to Gemini (when `GEMINI_API_KEY` is set) or deterministic local fallbacks (when neither key is set).

---

## 3. With Docker (PostgreSQL + `pgvector`)

If Docker Desktop is installed:

```powershell
cd "d:\My Coding Project\Yaadein 1.0"
docker-compose up --build
```

---

## 4. Mobile Quick-Capture (Expo)

```powershell
cd "d:\My Coding Project\Yaadein 1.0\mobile"
npm install
$env:EXPO_PUBLIC_API_URL = "http://<YOUR_LAN_IP>:8080"
npx expo start
```

---

## 5. Testing, Linting & Evaluation

```powershell
cd "d:\My Coding Project\Yaadein 1.0"

# Lint (ruff)
python -m ruff check backend eval tests --config backend/pyproject.toml

# Unit & integration tests (15 tests)
python -m pytest -v -c backend/pyproject.toml

# Evaluation benchmark (updates eval/results.csv)
python eval/run_eval.py

# Frontend TypeScript check & production build
cd "d:\My Coding Project\Yaadein 1.0\frontend"
npm run build
```

---

## 6. Common Troubleshooting

**Port `8080` already in use (`Errno 10048`):**
```powershell
Get-NetTCPConnection -LocalPort 8080 -ErrorAction SilentlyContinue |
  Select-Object -ExpandProperty OwningProcess -Unique |
  Where-Object { $_ -ne 0 } |
  ForEach-Object { Stop-Process -Id $_ -Force }
```

**Reset local database & re-seed demo memories:**
```powershell
cd "d:\My Coding Project\Yaadein 1.0"
Remove-Item yaadein_dev.db -ErrorAction SilentlyContinue
Remove-Item uploads\* -Recurse -Force -ErrorAction SilentlyContinue
```
Then restart the backend server to automatically re-seed the 6 demo memories and search logs.

**Memory shows under "Undated":**
A memory appears under **Undated** when no year (`1880–2035`) is detected in the voice note or caption. Mention a year and place when recording or add a quick caption (e.g., `Manali trip, 2021`).
