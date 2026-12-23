# Pitchwire

**An AI growth engine for B2B teams, where nothing goes out until a person approves it.**

Pitchwire finds companies that need what you sell, researches them, drafts the pitch and runs the follow-ups. It also plans and drafts blog posts, social posts and narrated video. The AI does the drafting. A person makes every decision to send or publish, and code checks each email against the compliance rules for both the sender's and the recipient's regions before it leaves.

It's white-label: fork it, deploy your own copy, sign in, and a setup wizard sets your company, brand (name, logo, colour), sender and targeting. Everything can be changed later in Settings. Under the hood it's config-driven: one firm's niche, buying signals, case studies, scoring and compliance rules live in a folder of YAML and JSON, so the same code serves a different business without a code change. The repo ships with a fictional demo firm, **Harborline Analytics**.

- **Try it on your laptop in one command:** [docs/LOCAL_DEMO.md](docs/LOCAL_DEMO.md)
- **Put your own copy online:** [docs/DEPLOY_YOUR_OWN.md](docs/DEPLOY_YOUR_OWN.md)
- **Offer it to other companies (each gets a private workspace):** [docs/HOSTED_LAUNCH.md](docs/HOSTED_LAUNCH.md)
- **Config reference:** [docs/CONFIGURING.md](docs/CONFIGURING.md)

![The lead pipeline, with AI-drafted pitches waiting for review](frontend/e2e/__screenshots__/readme/leads.png)

*The lead pipeline. All companies and people shown are fictional demo data.*

---

## What it does

- **Finds buying signals.** It searches four job-board sources for postings that suggest a company needs what you sell, or imports a CSV list.
- **Filters the noise.** Recruiters, competitors, excluded companies and off-niche postings are dropped by rules first, then by a model. A model reply that can't be read keeps the posting out.
- **Scores against your own rubric.** Dimensions, weights and tiers come from a scoring pack in config.
- **Researches with sources.** An agent with four read-only tools writes a short brief. Any claim that doesn't cite a page it fetched in that run is dropped.
- **Drafts the pitch.** Claude writes the email and an HTML deck, using your most relevant case studies.
- **Blocks non-compliant email.** The final message, footer included, is checked on the server at send time. One failing rule stops the send.
- **Follows up, and knows when to stop.** Follow-ups are drafted when due and wait for approval. A reply, bounce or unsubscribe ends the sequence.
- **Sorts replies.** Bounces, unsubscribes and auto-replies are caught by rules. A model sorts the rest, and interested replies and referrals come first.
- **Runs the content side too.** Calendar and headlines, blog drafts, social posts and narrated video each have their own approval step.
- **Caps its own spending.** Every model call is priced at its worst case before it's made. If it would pass the run or daily cap, it doesn't happen.
- **Yours, under your brand.** Logins for your team (the first account is the owner; sign-up then closes), a setup wizard on first run, and your name, logo and colour across the dashboard and pitch decks.

| | |
|---|---|
| ![Research brief with a source under every claim](frontend/e2e/__screenshots__/readme/research.png) | ![Outreach page with sorted replies](frontend/e2e/__screenshots__/readme/replies.png) |
| **Research brief.** Every claim links to its source, and a person can remove any of them before the pitch is written. | **Replies.** Interested and referral replies first, with the category open to correction. |

## Architecture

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

The content side follows the same pattern: plan → **approve the headline** → draft → **approve the post** → publish. Social posts and narration scripts are then drafted from the approved post, each with its own approval.

### Where a person decides

| Step | What waits for approval | What the code enforces |
|---|---|---|
| Research | The brief, claim by claim | With research on, the pitch isn't written until the brief is approved or rejected |
| First email | The pitch | Only an approved lead can be sent, and editing it afterwards puts it back to draft |
| Follow-ups | Each email | Required by default (`require_approval`); the compliance gate runs either way |
| Blog | The date and headline, then the post | By default, the schedule writes only approved headlines |
| Social | Each post | It's claimed in the database before the network call, so it can't go out twice |
| Audio and video | The script, then the finished video | No voice generation is paid for until the script is approved |

## Safety and governance

| Control | How it works | Where |
|---|---|---|
| Compliance gate | Applies the sender's and the recipient's regional rules together. An unknown country gets every region's rules | `backend/services/compliance.py` |
| Suppression | Unsubscribed and bounced addresses are never emailed, whatever the config says | `backend/services/compliance.py` |
| Status machine | Leads move only draft → approved or rejected, and approved → sent. Only the sender can mark a lead sent | `backend/services/lead_status.py` |
| Read-only agent | The research agent has no tool that sends, approves or changes a lead | `backend/services/research_agent.py` |
| Safe fetching | Private, local and link-local addresses are refused, and redirects aren't followed | `backend/services/research_agent.py` |
| Provider allow-list | Contact and company data goes only to providers named in config | `backend/services/providers.py` |
| Budget guard | Caps on model spend and paid API calls, per run and per day | `backend/services/budget.py` |
| Logins | Every page and every proxied API call needs a signed-in session; only the owner adds or removes teammates | `frontend/lib/auth/`, `frontend/middleware.ts` |
| Safe settings | A setting saved in the dashboard is checked against the whole config before it's stored; compliance rules can't be changed from the browser | `backend/services/workspace.py` |
| Audit trail | Every send attempt, passed or blocked, records the result of each rule | `backend/services/compliance.py` |

![A send blocked by the compliance gate](frontend/e2e/__screenshots__/readme/compliance.png)

*A Canadian sender writing to a US recipient, so both sets of rules apply. The "FWD:" subject breaks the US rule and Send is disabled.*

The demo config includes rules modelled on CASL, CAN-SPAM and GDPR. They're a starting point, not legal advice.

## Observability and cost

Every model call goes through one wrapper, which records its tokens and cost, enforces the caps and traces it to Langfuse. Emails and phone numbers are masked before a trace leaves the process. Money is stored as whole micro-dollars, never as floats.

| Cap | Default |
|---|---|
| Model spend per run | $2.00 |
| Model spend per day | $10.00 |
| Job-board calls per run | 50 |
| Enrichment calls per run | 50 |
| Paid API calls per day | 500 |

The Spend page and `make cost` show where the money went, by feature. Details are in [docs/OBSERVABILITY.md](docs/OBSERVABILITY.md).

## Testing

The backend suite has over 600 tests. CI runs it on every push along with linting, type checks, frontend unit tests, a production build and Playwright tests in the browser. Tests can't reach the internet: sockets are blocked, and every paid service has a deterministic fake.

Some of what they prove:

- **Hostile web pages.** A page that tells the research agent to approve the lead and email the CEO changes nothing and sends nothing.
- **Portability.** A second firm, in a different niche and under US-only rules, runs through the whole pipeline with no code change.
- **Migrations.** Every schema change is applied, reversed and applied again, on both SQLite and PostgreSQL.
- **Architecture rules.** Tests read the source and fail if a module calls a model provider directly or creates tables outside a migration.

These tests check the system around the model. They don't measure how good the drafts are (see [Limitations](#limitations)).

## Design decisions

**The model drafts, code decides.** The model never decides whether an email may go out. Approval, compliance, suppression and spending limits are all enforced in code.

**Check the final message, not the draft.** The gate sees exactly what will be sent, footer and unsubscribe link included. A check on the draft alone would miss whatever is added later.

**The stricter combination wins.** Applying both regions' rules is more restrictive than some sends need, but it means a missing country never becomes a loophole.

**Rules before models.** Bounces, unsubscribes and known recruiters don't need a model. Rules are cheaper and give the same answer every time.

**Estimate before spending.** A cap checked after the call has already been broken, so the guard prices the worst case first.

**One deployment per firm.** Each firm gets its own config and database, which keeps client data apart without multi-tenant code.

## What broke and how I fixed it

**Killed searches looked like they were still running.** If the server died mid-search, the run stayed "running" forever. Startup now marks those runs as interrupted and keeps the leads they had already saved.

**Imported leads got pitches about a job that didn't exist.** The pitch prompt assumed every lead came from a job posting, so CSV leads carried a placeholder job title. A dry run with the first live config caught it. The placeholder is gone, and the notes in the CSV now reach the pitch.

**A one-character secret turned CI red.** The scan for banned terms had a single character in its list, which matched ordinary text across the repo. Terms under three characters are now ignored with a warning.

**The frontend framework had stopped getting security fixes.** Next.js 14 had critical advisories fixed only in version 15, so the app moved to Next.js 15 and React 19 before its first public deploy.

## Project structure

```
config.demo/       The demo firm: company, case studies, signals, scoring, compliance
backend/
  consultancy/     Config schemas, loader and validation
  prompts/         Jinja2 prompt templates
  routers/         HTTP endpoints
  services/        Pipeline, research agent, compliance, budget, outreach and content
  fakes/           Deterministic stand-ins for every paid service
  alembic/         Database migrations
  tests/           The backend test suite
frontend/
  app/             Next.js pages and the server-side API proxy
  components/      UI components
  e2e/             Playwright tests and screenshots
docs/              Configuration and observability guides
.github/workflows/ CI
```

## Tech stack

| Layer | Tools |
|---|---|
| AI | Anthropic Claude (scoring, research, drafting, reply sorting), OpenAI `text-embedding-3-small` (optional case-study matching) |
| Backend | Python 3.11, FastAPI, SQLAlchemy 2, Alembic, Pydantic, APScheduler |
| Data | PostgreSQL with pgvector |
| Frontend | Next.js 15, React 19, TypeScript, TanStack Query, Tailwind CSS |
| Integrations | Adzuna, TheirStack, SerpApi, JSearch, Apollo, Hunter, SMTP and IMAP, Ayrshare, ElevenLabs |
| Observability | Langfuse, with usage and cost tables in Postgres |
| Testing | pytest, respx, Vitest, Testing Library, Playwright |
| Deployment | Docker, Fly.io, Vercel, Neon, GitHub Actions |

## Running it locally

The quickest way is the one-command demo: real app, fictional data, no API keys.

```bash
pip install -r backend/requirements.txt
npm ci --prefix frontend
python scripts/demo.py          # or: make demo
```

Open http://localhost:3000 and sign in with `maya@harborline.example` / `harborline-demo` (a fictional account the script creates). Details in [docs/LOCAL_DEMO.md](docs/LOCAL_DEMO.md).

### Full development setup

Requires Python 3.11+, Node 22+ and Docker (for Postgres).

```bash
docker compose up -d db
make install
export CONSULTANCY_CONFIG=config.demo FAKE_PROVIDERS=true ENVIRONMENT=dev
export DATABASE_URL=postgresql://pitchwire:pitchwire_dev@localhost:5432/pitchwire
export API_TOKEN=$(python -c "print('a'*40)") BACKEND_URL=http://localhost:8000
export BETTER_AUTH_SECRET=$(python -c "import secrets; print(secrets.token_urlsafe(32))") BETTER_AUTH_URL=http://localhost:3000
make migrate seed dev
```

The dashboard runs on http://localhost:3000 (the first visit creates the owner account) and the API on http://localhost:8000. `FAKE_PROVIDERS=true` answers every paid service with deterministic fakes, so nothing costs money and nothing is sent.

- **No Docker?** Use SQLite instead: `export DATABASE_URL=sqlite:///pw.db` (fine for trying it; production uses Postgres).
- **UI only?** `NEXT_PUBLIC_USE_MOCKS=1 npm --prefix frontend run dev` runs the dashboard on mock data with no backend.
- **Windows PowerShell:** set variables with `$env:NAME="value"`, and run the backend with `backend\.venv\Scripts\python -m uvicorn main:app --port 8000` from `backend\`.

### The backend token and the proxy

The browser never talks to the backend directly. The Next.js server proxies `/api/backend/*` to `BACKEND_URL`, only for a signed-in user, and adds `Authorization: Bearer <API_TOKEN>`. Set the same `API_TOKEN` (at least 32 characters) on the backend and on the frontend server; it is never exposed to the browser (no `NEXT_PUBLIC_` variable). Every backend route requires it except `GET /health` and the public `GET /unsubscribe` link.

### Commands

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
| `make demo` | The one-command local demo with fictional data |
| `make export-config` | Write the config files with the dashboard's saved settings applied |

`make lint typecheck test build e2e` runs everything CI runs.

### Environment variables

Every variable is listed, with empty values, in [`.env.example`](.env.example); `CLAUDE.md` describes each one. The ones you need:

| Purpose | Variables |
|---|---|
| Always | `CONSULTANCY_CONFIG`, `DATABASE_URL`, `ENVIRONMENT`, `API_TOKEN`, `BACKEND_URL` (frontend) |
| Logins (frontend) | `BETTER_AUTH_SECRET`, `BETTER_AUTH_URL`, `AUTH_DATABASE_URL` (Neon in production; a local SQLite file otherwise) |
| AI | `ANTHROPIC_API_KEY`; optional `OPENAI_API_KEY`, `LANGFUSE_*` |
| Lead sources | any of `ADZUNA_APP_ID`/`ADZUNA_APP_KEY`, `THEIRSTACK_KEY`, `SERPAPI_KEY`, `RAPIDAPI_KEY` |
| Contacts | `APOLLO_API_KEY` and/or `HUNTER_API_KEY` (Hunter also verifies emails) |
| Sending and replies | `SMTP_*`, `IMAP_*`, `PUBLIC_BASE_URL`, `UNSUBSCRIBE_SECRET` |
| Spend caps | `MAX_COST_PER_RUN_USD`, `MAX_COST_PER_DAY_USD`, `MAX_*_CALLS_*` (safe defaults when unset) |
| Background jobs | `SCHEDULER_ENABLED=true` for search, follow-ups and inbox polling |

Real keys go in your own `.env` or your host's secret store, never in the repo.

## Deploying

Step by step in [docs/DEPLOY_YOUR_OWN.md](docs/DEPLOY_YOUR_OWN.md). In short:

- **Database:** Neon (PostgreSQL with pgvector), one database for the app and the logins.
- **Backend:** Fly.io (or Render) from the root `Dockerfile`. Run the migrations once per release.
- **Frontend:** Vercel with the root directory set to `frontend`, and `BACKEND_URL`, `API_TOKEN`, `BETTER_AUTH_SECRET`, `BETTER_AUTH_URL` and `AUTH_DATABASE_URL` set as server-side variables.
- **First visit:** create the owner account, finish the setup wizard, then add teammates in Settings → Team.

## Limitations

- There's no eval harness yet, so there are no measured numbers for scoring accuracy or draft quality.
- Two roles only: the owner, who manages the team, and teammates. Everyone signed in can approve and send.
- One deployment serves one firm.
- Compliance rules are changed in `compliance.yaml`, not in the UI (on purpose).
- Video is a title card with narration, not generated footage.
- Contact records aren't deleted automatically after a retention period.

## Roadmap

- An eval harness that compares models and prompts on labelled leads
- A company classifier with cached verdicts and operator overrides
- Finer roles (for example, people who can draft but not send)

See [PLAN.md](PLAN.md) for the milestones and [CLAUDE.md](CLAUDE.md) for the architecture rules and conventions.

## License

Released under the [MIT License](LICENSE).

---

Built by **Fortune Macsamuel** ·
[LinkedIn](https://www.linkedin.com/in/fortune-macsamuel-b598b6334/) · [GitHub](https://github.com/macsamuel123)
