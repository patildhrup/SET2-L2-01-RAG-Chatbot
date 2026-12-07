# RAG Chatbot

A full-stack document chatbot that ingests PDF/TXT files, retrieves relevant text with semantic search, and generates grounded answers with source citations.

## Architecture

```text
React + Vite frontend
        |
        | REST / SSE-style chat requests
        v
FastAPI backend
        |
        +-- SQLite / Firestore repositories: users, knowledge bases, documents, chat
        +-- Document ingestion: extract -> clean -> chunk -> embed
        +-- Chroma: persistent vector storage and similarity retrieval
        +-- Groq LLM: grounded answer generation
        +-- Local or Supabase storage: uploaded documents
```

**Backend:** Python, FastAPI, Pydantic settings, SQLAlchemy/Firestore, LangChain, Chroma, Sentence Transformers, PyPDF, and Groq.

**Frontend:** React, Vite, Tailwind CSS, Zustand, React Router, Axios, Firebase Authentication, and Lucide icons.

## Local Setup

### Prerequisites

- Python 3.12+
- Node.js 20+
- Groq API key
- Firebase web configuration (optional when using local authentication)

### 1. Backend

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Create `backend/.env`:

```dotenv
ENVIRONMENT=development
AUTH_SECRET_KEY=replace-with-a-long-random-secret
AUTH_ALLOW_LEGACY_HEADER=true
GROQ_API_KEY=your-groq-api-key
GROQ_MODEL=llama-3.3-70b-versatile
CORS_ORIGINS=http://localhost:5173
STORAGE_BACKEND=local
DB_AUTO_CREATE=true
```

Then start the API:

```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

SQLite and local document/Chroma directories are created under `backend/data/` by default. API documentation is available at `http://localhost:8000/docs`.

### 2. Frontend

```powershell
cd frontend
npm install
copy .env.example .env
npm run dev
```

Set `frontend/.env`:

```dotenv
VITE_API_BASE_URL=http://localhost:8000/api/v1
VITE_FIREBASE_API_KEY=
VITE_FIREBASE_AUTH_DOMAIN=
VITE_FIREBASE_PROJECT_ID=
VITE_FIREBASE_STORAGE_BUCKET=
VITE_FIREBASE_MESSAGING_SENDER_ID=
VITE_FIREBASE_APP_ID=
```

Open the Vite URL printed in the terminal, typically `http://localhost:5173`.

## Key Design Decisions

- **Owner-scoped knowledge bases:** Documents and chat data are isolated by owner and knowledge-base identifiers.
- **Persistent Chroma collections:** Embeddings survive restarts; collection names separate knowledge bases.
- **Idempotent ingestion:** Deterministic chunk IDs make retries safe and stale chunks are removed after reprocessing.
- **Grounded retrieval:** Answers are generated only when enough relevant context is retrieved; otherwise the API returns a no-context response.
- **Citations:** Chat responses include document, filename, page/chunk, and relevance metadata.
- **Development-friendly storage:** SQLite and local files are defaults; the storage backend can be switched to Supabase and persistence can use an external database URL.
- **Dual authentication seam:** Local signed tokens are used by default, while Firebase ID-token verification is supported for Firebase-backed deployments.
