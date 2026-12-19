# Pitchwire

Config-driven lead intelligence and outbound for consultancies and B2B teams. Pitchwire finds companies that need what you sell (from job postings or a CSV list), filters out recruiters and noise, scores each lead, researches the company, drafts a pitch, and runs a follow-up sequence. **Nothing is sent until a person approves it**, and every email passes a compliance gate for the sender's and the recipient's regions.

Everything specific to one firm (name, niche, signals, case studies, scoring, compliance rules, research goal, follow-up timing) lives in a config folder named by `CONSULTANCY_CONFIG`. The repo ships a fictional demo, **Harborline Analytics**, in `config.demo/`. To adapt it to your firm, see [docs/CONFIGURING.md](docs/CONFIGURING.md).

![The lead pipeline](frontend/e2e/__screenshots__/leads-desktop.png)

## How it works

```mermaid
flowchart LR
  subgraph Sources
    JB[Job boards<br/>Adzuna · TheirStack · SerpApi · JSearch]
    CSV[CSV import]
  end
  JB --> NG[Noise gate<br/>recruiters · exclusions · blacklist]
  CSV --> NG
  NG --> SIG[Signal category]
  SIG --> SC[Scoring pack]
  SC --> CT[Contact + email verification<br/>Apollo · Hunter]
  CT --> RA[Research agent<br/>read-only tools · cited claims]
  RA -->|human approves brief| PI[Pitch + deck<br/>Claude]
  PI -->|human approves| CG{Compliance gate<br/>sender + recipient region}
  CG -->|pass| SMTP[Send · SMTP]
  CG -->|fail| BLK[Blocked · audited]
  SMTP --> FU[Follow-ups<br/>drafted when due · approved]
  SMTP --> IN[Inbox · IMAP<br/>replies · bounces · unsubscribes]
  IN -->|reply or opt-out| STOP[Sequence stops]
```

- **Backend:** FastAPI, SQLAlchemy 2, Alembic, PostgreSQL + pgvector (SQLite for local runs and unit tests).
- **Frontend:** Next.js 15 (App Router), React 19, TanStack Query, Tailwind.
- **AI:** Anthropic Claude for scoring, research, pitches and reply sorting; OpenAI embeddings for case-study matching (optional). Every call goes through one wrapper with spend caps and Langfuse tracing ([docs/OBSERVABILITY.md](docs/OBSERVABILITY.md)).
- **Safety:** a provider allow-list for contact data, a human approval step before any send, a per-region compliance gate, suppression of unsubscribes and bounces, and a research agent that can only read.

## Quick start (demo, no API keys)

Requires Python 3.11+, Node 20+ and Docker (for Postgres).

```bash
docker compose up -d db
make install
export CONSULTANCY_CONFIG=config.demo FAKE_PROVIDERS=true ENVIRONMENT=dev
export DATABASE_URL=postgresql://pitchwire:pitchwire_dev@localhost:5432/pitchwire
export API_TOKEN=$(python -c "print('a'*40)") BACKEND_URL=http://localhost:8000
make migrate seed dev
```

The dashboard runs on http://localhost:3000 and the API on http://localhost:8000. `FAKE_PROVIDERS=true` answers every paid service with deterministic fakes, so nothing costs money and nothing is sent.

- **No Docker?** Use SQLite instead: `export DATABASE_URL=sqlite:///pw.db` (fine for trying it; production uses Postgres).
- **UI only?** `NEXT_PUBLIC_USE_MOCKS=1 npm --prefix frontend run dev` runs the dashboard on mock data with no backend.
- **Windows PowerShell:** set variables with `$env:NAME="value"`, and run the backend with `backend\.venv\Scripts\python -m uvicorn main:app --port 8000` from `backend\`.

## The backend token and the proxy

The browser never talks to the backend directly. The Next.js server proxies `/api/backend/*` to `BACKEND_URL` and adds `Authorization: Bearer <API_TOKEN>`. Set the same `API_TOKEN` (at least 32 characters) on the backend and on the frontend server; it is never exposed to the browser (no `NEXT_PUBLIC_` variable). Every backend route requires it except `GET /health` and the public `GET /unsubscribe` link.

## Commands

| Command | What it does |
|---|---|
| `make install` | Python and Node dependencies, plus the Playwright browser |
| `make dev` | Backend on :8000 and frontend on :3000 |
| `make migrate` | `alembic upgrade head` |
| `make seed` | Load the case studies from the active config |
| `make config-check` | Validate the folder named by `CONSULTANCY_CONFIG` |
| `make lint` / `make typecheck` | ruff and mypy; ESLint and TypeScript |
| `make test` | pytest, then vitest |
| `make e2e` | Playwright (`mock` and `live` projects) and screenshots |
| `make build` | Production build of the frontend |
| `make cost` | LLM spend today, over 7 days and by feature |

`make lint typecheck test build e2e` runs everything CI runs.

## Environment variables

Every variable is listed, with empty values, in [`.env.example`](.env.example); `CLAUDE.md` describes each one. The ones you need:

| Purpose | Variables |
|---|---|
| Always | `CONSULTANCY_CONFIG`, `DATABASE_URL`, `ENVIRONMENT`, `API_TOKEN`, `BACKEND_URL` (frontend) |
| AI | `ANTHROPIC_API_KEY`; optional `OPENAI_API_KEY`, `LANGFUSE_*` |
| Lead sources | any of `ADZUNA_APP_ID`/`ADZUNA_APP_KEY`, `THEIRSTACK_KEY`, `SERPAPI_KEY`, `RAPIDAPI_KEY` |
| Contacts | `APOLLO_API_KEY` and/or `HUNTER_API_KEY` (Hunter also verifies emails) |
| Sending and replies | `SMTP_*`, `IMAP_*`, `PUBLIC_BASE_URL`, `UNSUBSCRIBE_SECRET` |
| Spend caps | `MAX_COST_PER_RUN_USD`, `MAX_COST_PER_DAY_USD`, `MAX_*_CALLS_*` (safe defaults when unset) |
| Background jobs | `SCHEDULER_ENABLED=true` for search, follow-ups and inbox polling |

Real keys go in your own `.env` or your host's secret store, never in the repo.

## Deploying

- **Backend:** Fly.io from the root `Dockerfile` (`fly.toml`). The image serves `config.demo` by default. Keep your real config in a git-ignored folder next to it (for example `config.acme/`; every `config.*` folder except the demo is ignored) and build with `fly deploy --build-arg CONFIG_DIR=config.acme`. Set secrets with `fly secrets set`.
- **Database:** Neon (PostgreSQL with pgvector). Run `make migrate` against it once per release.
- **Frontend:** Vercel, with `BACKEND_URL` and `API_TOKEN` set as server-side environment variables and password protection on.

## Screenshots

| | |
|---|---|
| ![Lead with research brief](frontend/e2e/__screenshots__/research-desktop.png) | ![Compliance gate blocking a send](frontend/e2e/__screenshots__/compliance-fail-desktop.png) |
| Research brief: every claim cites a page the agent read | Compliance gate: a failing rule blocks Send |
| ![Replies and follow-ups](frontend/e2e/__screenshots__/replies-desktop.png) | ![Spend](frontend/e2e/__screenshots__/spend-desktop.png) |
| Replies sorted, interested first; follow-ups wait for approval | LLM spend by day and feature |

## Development

See [`CLAUDE.md`](CLAUDE.md) for the architecture, invariants and conventions, and [`PLAN.md`](PLAN.md) for milestones and owner decisions.
