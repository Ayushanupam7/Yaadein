# Yaadein 1.0 — Living Family Archive & Storyteller

> **Turn old, fading family photographs and short voice notes into a restored, searchable, citation-backed family timeline.**

Yaadein 1.0 is a full-stack multimodal AI & computer vision monorepo designed to preserve family heritage without hallucinating stories. Every answer cites exact `[Memory #ID]` records and verbatim voice quotes, and refuses to fabricate details when similarity falls below a strict grounding gate.

---

## Architecture

```mermaid
flowchart LR
    subgraph Clients["Clients"]
        Web["React 18 + Vite + Tailwind\n(Timeline, Slider, Voice, RAG Chat)"]
        Mobile["Expo React Native\n(Camera + Voice Quick-Capture)"]
    end

    subgraph API["FastAPI Backend (Cloud Run, PORT=8080)"]
        Auth["Auth Dependency\nFirebase ID Token / Demo Bypass"]
        CV["OpenCV Restoration\nAuto-Crop · Deskew · Denoise · LAB CLAHE"]
        ML["Occasion Classifier\nPyTorch/HF w/ scikit-learn Fallback"]
        Groq["Groq API (Low-Latency)\nWhisper · JSON Extract · Intent Parse"]
        Gemini["Gemini API (Multimodal)\nVision Describe · Cited Storytelling"]
        RAG["Hybrid RAG + Grounding Gate\n(sim >= 0.45 required)"]
    end

    subgraph Data["Storage & Database"]
        PG["PostgreSQL + pgvector\n(HNSW Cosine Index, Supabase-ready)"]
        Storage["Supabase Storage\n(or local /uploads fallback)"]
    end

    Web --> Auth
    Mobile --> Auth
    Auth --> CV
    CV --> Storage
    CV --> Gemini
    Auth --> Groq
    Groq --> ML
    ML --> PG
    Gemini --> RAG
    RAG --> PG
```

---

## Monorepo Structure

```text
.
├── backend/                  # Python 3.11 + FastAPI (async), SQLAlchemy 2, psycopg, pgvector
│   ├── api/routes.py         # REST endpoints (/api/memories/*, /api/search, /api/metrics, /health)
│   ├── core/                 # Config, Firebase Auth, Supabase/local storage, DB, JSON logging
│   ├── models/db_models.py   # users, memories, memory_embeddings (vector(768) HNSW), search_logs
│   ├── schemas/              # Pydantic v2 API & strict LLM JSON extraction schemas
│   ├── services/             # cv_restore, classifier, llm_router, rag, seed_data
│   ├── Dockerfile            # Multi-stage Cloud Run image (PORT=8080)
│   ├── pyproject.toml        # Ruff & pytest configuration
│   └── requirements.txt
├── frontend/                 # React 18 + TypeScript + Vite + Tailwind CSS + Lucide icons
│   └── src/components/       # Header, TimelineView, MemoryModal, BeforeAfterSlider, AddMemoryView, AskMemoriesView, MetricsView
├── mobile/                   # Minimal Expo + TypeScript quick-capture screen
│   └── App.tsx               # Camera/gallery picker + voice recorder -> /api/memories/upload
├── eval/
│   ├── golden_memories.json  # Curated evaluation set (12 memories, 12 queries incl. unanswerable)
│   ├── run_eval.py           # pandas + NumPy evaluation harness
│   └── results.csv           # Generated evaluation metrics CSV
├── tests/                    # 15 pytest unit & FastAPI integration tests
├── docker-compose.yml        # PostgreSQL (pgvector/pgvector:pg16) + FastAPI backend
├── .github/workflows/ci.yml  # Ruff lint, pytest, and eval smoke check on every push/PR
└── .env.example              # Environment variable template (no hardcoded secrets)
```

---

## Quick Start

### 1. Environment Setup
```bash
cp .env.example .env
```
By default, **`AUTH_MODE=demo`** and **`SEED_DEMO_DATA=true`** are enabled, and missing `GROQ_API_KEY` / `GEMINI_API_KEY` / `SUPABASE_URL` trigger clean local fallbacks so the entire stack runs out of the box with zero paid API keys.

### 2. Backend + PostgreSQL (`pgvector`) via Docker Compose
```bash
docker-compose up --build
```
- API root: `http://localhost:8080`
- OpenAPI / Swagger docs: `http://localhost:8080/docs`
- Health check: `http://localhost:8080/health`

### 3. Web Frontend (`React + Vite`)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. Vite proxies `/api`, `/uploads`, and `/health` to `http://localhost:8080`. If the backend isn't running, the frontend gracefully switches into **Preview Mode** with illustrated vintage before/after memories.

### 4. Mobile Quick-Capture (`Expo`)
```bash
cd mobile
npm install
EXPO_PUBLIC_API_URL=http://<YOUR_LAN_IP>:8080 npx expo start
```

### 5. Local Verification (No Docker Required)
```bash
# Lint
python -m ruff check backend eval tests --config backend/pyproject.toml

# Tests (runs against an isolated SQLite test database + mocked Groq/Gemini/Firebase)
python -m pytest -v -c backend/pyproject.toml

# Evaluation benchmark
python eval/run_eval.py

# Frontend typecheck & production build
cd frontend && npm run build
```

---

## Key API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/memories/upload` | Multipart upload (`photo`, optional `audio`, optional `caption`). Runs `restore → transcribe → extract → classify → describe → embed → store`. |
| `GET` | `/api/memories` | Chronological family timeline with optional `occasion`, `year`, `place` filters. |
| `GET` | `/api/memories/{id}` | Full memory details with before/after image URLs, audio URL, and transcript. |
| `DELETE` | `/api/memories/{id}` | Deletes memory, local media files (if any), and cascades `memory_embeddings`. |
| `POST` | `/api/search` | Hybrid RAG search returning cited narrative, matched cards, grounding flag, and telemetry. |
| `GET` | `/api/metrics` | Aggregated stats from `search_logs`: total memories, mean/P95 latency, Groq vs Gemini split, grounded vs fallback rate. |
| `GET` | `/health` | Readiness check for Docker Compose and Google Cloud Run. |

---

## Engineering Trade-Offs

- **Dual-LLM Routing (`Groq` + `Gemini`)**: High-frequency, structured tasks (Whisper transcription, Pydantic JSON extraction, search intent parsing) go to Groq for low latency. Multimodal photo understanding and warm citation-grounded storytelling go to Gemini. Both paths wrap HTTP 429/5xx errors in exponential backoff retries and emit structured JSON logs (`model_used`, `latency_ms`, `tokens_used`).
- **Anti-Hallucination Grounding Gate (`0.45`)**: Family archives are deeply personal—inventing a fake trip or relative breaks trust immediately. Queries whose `top_similarity < 0.45` short-circuit before calling the storytelling LLM and return `"No matching family memory found in your archive yet."`.
- **Hybrid Retrieval (`0.75 × vector + 0.25 × lexical`)**: Pure vector search occasionally misses exact family nouns (names, towns, years), while pure keyword search misses paraphrases. Combining pgvector HNSW cosine distance (`<=>`), SQL `WHERE` filters, and lexical overlap improves robustness.
- **Zero-Friction Local Portability**: Production uses PostgreSQL + `pgvector` (Supabase-ready by swapping `DATABASE_URL`), Supabase Storage, and Firebase ID token verification. Custom SQLAlchemy `TypeDecorator` columns (`EmbeddingVectorType`, `StringListType`), local `/uploads` mounting, `AUTH_MODE=demo`, and a deterministic 768-dim fallback embedder let tests and first-run demos work immediately without external cloud dependencies.
- **Classifier Fallback**: Provides a clean PyTorch / Hugging Face zero-shot interface (`USE_TORCH_CLASSIFIER=true`) that gracefully falls back to a fast, deterministic `scikit-learn` TF-IDF + Logistic Regression baseline whenever GPU or model weights are unavailable.

---

## Evaluation Metrics

Measured via `python eval/run_eval.py` against [`eval/golden_memories.json`](eval/golden_memories.json) and saved to [`eval/results.csv`](eval/results.csv):

| Metric | Value | Unit | Notes |
| :--- | ---: | :--- | :--- |
| Occasion Classifier Macro F1 | 1.0000 | score (0-1) | scikit-learn TF-IDF + LogReg on 12 golden memories |
| Retrieval Recall@3 (Keyword) | 1.0000 | ratio (0-1) | 9/9 answerable queries |
| Retrieval Recall@3 (Vector 768-dim) | 1.0000 | ratio (0-1) | 9/9 answerable queries |
| Retrieval Recall@3 (Hybrid 0.75/0.25) | 1.0000 | ratio (0-1) | 9/9 answerable queries |
| Grounding / Gate Overall Accuracy | 1.0000 | ratio (0-1) | threshold=0.45 across 12 queries |
| Anti-Hallucination Fallback Accuracy | 1.0000 | ratio (0-1) | 3/3 unanswerable queries refused |
| Retrieval Mean Latency | 2.4860 | ms | Local deterministic vector + keyword scoring |
| Retrieval P95 Latency | 3.6800 | ms | NumPy 95th percentile across eval queries |

> *Note:* Evaluation above uses the deterministic local fallback embedder and baseline classifier to stay reproducible offline in CI. Swap in `GEMINI_API_KEY` and expand `eval/golden_memories.json` with your own family test queries to benchmark live API embeddings and end-to-end latency.

---

## Deploying to Google Cloud Run & Supabase

1. Provision a **Supabase** project and enable the `vector` extension (`CREATE EXTENSION IF NOT EXISTS vector;`).
2. Set `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_KEY`, `AUTH_MODE=firebase`, `FIREBASE_PROJECT_ID`, `GROQ_API_KEY`, and `GEMINI_API_KEY` as Cloud Run secrets/environment variables.
3. Deploy the backend container (multi-stage `backend/Dockerfile`, listens on `PORT=8080`):
   ```bash
   gcloud run deploy yaadein-api --source . --port 8080 --region asia-south1
   ```
   *(Ensure Cloud Run build points to `backend/Dockerfile`.)*
