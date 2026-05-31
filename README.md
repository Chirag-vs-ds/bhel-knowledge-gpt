# BHEL Enterprise Knowledge Management Assistant

An enterprise-grade **Retrieval-Augmented Generation (RAG)** system for BHEL employees, trainees, engineers, managers, and technical staff. Upload industrial documents (PDFs, SOPs, manuals, policies, reports, maintenance guides, training material) and ask questions in natural language — answers are grounded **only** in your organizational knowledge base, with **source citations**.

## Features

| Capability | Description |
|------------|-------------|
| **Document ingestion** | PDF, DOCX, TXT, MD — section-aware chunking, ChromaDB |
| **RAG chat** | Grounded answers with re-ranking |
| **Hinglish** | Auto-detect, English search, Hinglish responses |
| **Voice** | Mic + Whisper/Gemini STT, browser TTS playback |
| **Streaming** | SSE responses, typing indicator |
| **Citations** | Clickable sources with page + relevance |
| **Training insights** | Suggested questions after upload |
| **Analytics** | Voice/text and language usage dashboard |
| **LLM** | Gemini 2.5 Flash, OpenAI, Ollama |

## Architecture

```mermaid
flowchart LR
  subgraph client [Frontend React]
    Upload[Upload UI]
    Chat[Chat UI]
  end
  subgraph api [FastAPI Backend]
    Ingest[Ingestion Service]
    RAG[RAG Service]
    VS[Vector Store]
  end
  subgraph store [Persistence]
    Chroma[(ChromaDB)]
    Files[(Uploads + Registry)]
  end
  Upload --> Ingest
  Chat --> RAG
  Ingest --> VS
  RAG --> VS
  VS --> Chroma
  Ingest --> Files
  RAG --> LLM[OpenAI / Ollama]
```

## Quick start (Windows)

### 1. Backend

```powershell
cd c:\Users\chira\Documents\BHEL_project\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
# Optional: set GEMINI_API_KEY in .env for full LLM answers (Google Gemini)
$env:PYTHONPATH = "."
uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs

### 2. Frontend

```powershell
cd c:\Users\chira\Documents\BHEL_project\frontend
npm install
npm run dev
```

Open http://localhost:5173

### 3. Try with sample SOP

1. Sign in (or **Continue without login**): `engineer@bhel` / `bhel2025`
2. Go to **Upload documents** and upload `sample_docs/turbine_startup_sop.txt` as category **SOP**
3. Ask: *What is the lube oil pressure requirement before startup?*

You should get an answer citing the turbine SOP with source excerpts.

## Configuration

Copy `backend/.env.example` to `backend/.env`:

| Variable | Purpose |
|----------|---------|
| `GEMINI_API_KEY` | Gemini chat + Hinglish + insights (recommended) |
| `OPENAI_API_KEY` | Optional Whisper transcription + OpenAI chat |
| `GEMINI_MODEL` | e.g. `gemini-1.5-flash` or `gemini-2.0-flash` |
| `OPENAI_API_KEY` | Optional OpenAI alternative |
| `OLLAMA_BASE_URL` | Local LLM fallback (e.g. `llama3.2`) |
| `EMBEDDING_MODEL` | Sentence-transformers model (default: `all-MiniLM-L6-v2`) |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | Retrieval granularity |
| `MIN_RELEVANCE_SCORE` | Threshold to refuse ungrounded answers |

Without an LLM, the system still returns **retrieved excerpts** from matching chunks.

## Demo accounts

| Username | Role | Password |
|----------|------|----------|
| engineer@bhel | Engineer | bhel2025 |
| manager@bhel | Manager | bhel2025 |
| trainee@bhel | Trainee | bhel2025 |
| admin@bhel | Admin | bhel2025 |

## Docker

```powershell
cd c:\Users\chira\Documents\BHEL_project
$env:GEMINI_API_KEY = "your-gemini-key"
docker compose up --build
```

- Frontend: http://localhost:5173  
- Backend: http://localhost:8000  

## API overview

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/documents/upload` | Upload and index a document |
| GET | `/api/v1/documents` | List indexed documents |
| POST | `/api/v1/chat` | RAG question answering |
| POST | `/api/v1/auth/login` | Obtain JWT |
| GET | `/api/v1/health` | Service health and index stats |

## Production recommendations

1. Replace demo JWT users with Active Directory / LDAP or SSO.
2. Set a strong `JWT_SECRET` and disable `DEMO_USERS_ENABLED`.
3. Use managed OpenAI or on-prem inference with audit logging.
4. Add HTTPS, rate limiting, and virus scanning on uploads.
5. Back up `backend/data/` (Chroma + document registry + uploads).
6. For large corpora, consider GPU embeddings and Qdrant/Pinecone.

## Project structure

```
BHEL_project/
├── backend/          # FastAPI, ChromaDB, RAG pipeline
├── frontend/         # React + Vite chat & upload UI
├── sample_docs/      # Example SOP for testing
├── scripts/          # PowerShell starters
└── docker-compose.yml
```

## License

Internal BHEL use — configure policies and data residency per your IT guidelines.
