# CLAUDE.md

## Project
Pitchwire is a config-driven lead-intelligence and pitch tool. Each deployment serves one consultancy. The pipeline runs in this order:
1. Pull job postings from job boards (Adzuna, TheirStack, SerpApi, JSearch).
2. Run a noise gate that drops recruiters, agencies, excluded companies, competitors and off-niche postings.
3. Classify each remaining posting into the consultancy's signal categories.
4. Score it with the active scoring pack.
5. Find a contact (optional, Apollo/Hunter).
6. Match the posting to the consultancy's case studies with embeddings.
7. Draft a pitch email and an HTML deck with Claude.

The result is a DRAFT lead. A human approves it. It is sent by SMTP only if the compliance gate passes for both the sender's and the recipient's regions.

Users:
- **Operator/approver**, the single role, who works in the web dashboard. The operator also authors the config files.
- **The sender worker**, the only actor that may set a lead to SENT.

All consultancy-specific content lives in the folder named by `CONSULTANCY_CONFIG`: `company.yaml`, `case_studies.json`, `signals.yaml`, `scoring.yaml` and `compliance.yaml`. The repo ships a fictional demo, **Harborline Analytics**, in `config.demo/`. The requirements are in `docs/BUILD_BRIEF.md` and `docs/*-BRD.md`. Those files are gitignored because they name the previous firm, so never copy their wording into tracked files. PLAN.md records the owner decisions.

The stack is kept from the existing repo and is deliberately boring:
- **Backend:** Python 3.11, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, httpx, APScheduler, FastAPI BackgroundTasks for search runs, Jinja2 for prompt templates, and PyYAML.
- **DB:** PostgreSQL 16 with pgvector (Docker Compose locally, Neon in prod). Unit tests use SQLite; `postgres`-marked tests use a local Postgres service.
- **LLM:** Anthropic Claude for pitch, deck, scoring and noise-gate calls, and OpenAI `text-embedding-3-small` for embeddings. Both go only through `backend/services/llm.py`. Tracing uses the Langfuse Python SDK v3; do all Langfuse work with the `langfuse` skill.
- **Frontend:** Next.js 15 (App Router; 15.5.x is the patched line), React 19, TypeScript, Tailwind, TanStack Query, framer-motion and lucide-react. The browser reaches the backend only through a Next.js server-side proxy that adds the `API_TOKEN` header.
- **Tests:** pytest, pytest-socket and respx on the backend; vitest, Testing Library and Playwright (`mock` and `live` projects) on the frontend.
- **Hosting:** the backend runs on Fly.io from the root `Dockerfile`, the frontend on Vercel (with password protection), and Postgres on Neon. CI runs on GitHub Actions.

## Commands
<!-- For humans and the coder. The orchestrator auto-detects these; put overrides in orchestrator.yaml. -->
- Install: `make install` (pip installs `backend/requirements.txt` and `backend/requirements-dev.txt`, then runs `npm ci --prefix frontend` and `npx --prefix frontend playwright install chromium`)
- Dev server: `make dev` (port 3000 for the frontend, port 8000 for the backend). It needs `CONSULTANCY_CONFIG=config.demo` and, from M4, `API_TOKEN` and `BACKEND_URL=http://localhost:8000`. To run the UI on mock data with no backend: `NEXT_PUBLIC_USE_MOCKS=1 npm --prefix frontend run dev` (port 3000).
- Test: `make test` (`cd backend && pytest`, then `npm --prefix frontend test`). Set `TEST_DATABASE_URL` to also run the `postgres`-marked tests locally.
- E2e and screenshots: `make e2e` (Playwright `mock` and `live`; `live` runs with `FAKE_PROVIDERS=true`).
- Lint: `make lint` (`ruff check backend && ruff format --check backend && npm --prefix frontend run lint`)
- Typecheck: `make typecheck` (`mypy backend`, then `npm --prefix frontend run typecheck`)
- Build: `make build` (`npm --prefix frontend run build`)
- Other targets:
  - `make migrate`: runs `alembic upgrade head`.
  - `make seed`: loads the case studies from config.
  - `make config-check`: validates the folder named by `CONSULTANCY_CONFIG`.
  - `make cost`: prints spend today, over the last 7 days and by feature.
  - `make eval`: runs the eval harness (M18): `MODELS=a,b VARIANTS=default,strict LIMIT=N`.
  - `make eval-guard`: the security screen's catch rate and false alarms (M55).

## Architecture
```
config.demo/                  Harborline Analytics demo config; the ONLY place niche/brand content lives
config.starter/               neutral template a new hosted workspace starts from (M40)
  company.yaml                name, tagline, website, sender{name,email,postal_address}, services, tone, region, banned_strings, matching
  case_studies.json           fictional case studies (id, title, client, industry, challenge, solution, outcome, tags, signal_match, url)
  signals.yaml                categories, fallback, technologies, job titles, keywords, regions, excluded companies, competitors, noise gate
  scoring.yaml                active_pack + packs (dimensions, weights, rubrics, tiers, gaps)
  compliance.yaml             regions{key: {law, rules[{id,type,params}]}}, region_membership, footer_template, allowed_providers{llm,enrichment,observability,publishing,media}
  eval/                       labelled leads (M18)
shared/color-tokens.json      allowed colour tokens (read by the Pydantic schema and the frontend colour map)
backend/
  main.py                     app factory, routers, config load at startup, scheduler behind SCHEDULER_ENABLED
  auth.py                     API_TOKEN bearer check (all routes except /health, /unsubscribe)
  tenancy.py                  current workspace (X-Workspace-Id, default 1), Tenant mixin, automatic per-workspace query filter (M39)
  db.py, db_types.py          engine/session; portable Embedding type (pgvector | JSON)
  models.py, schemas.py       SQLAlchemy models; Pydantic API schemas
  consultancy/                schema.py, loader.py (get_config; relative paths resolve against the repo root), check.py, seed.py
  prompts/*.j2                vendor-neutral Jinja2 templates filled from config
  routers/                    HTTP only: validate, call services, map domain errors to status codes (admin.py: workspace creation for sign-up, server only, M42)
  services/
    llm.py                    ONLY importer of anthropic/openai and ONLY constructor of the Langfuse client; masking; usage rows; budget guard
    paid_api.py               ONLY httpx path to job boards, enrichment and posting services; call counting and caps
    alerts.py                 owner-alert webhook (the only other httpx user; payload has no lead data)
    budget.py, pricing.py     run scopes, caps, cost estimate, integer micro-dollar prices
    providers.py              allow-list check (llm | enrichment | observability | publishing | media)
    credentials.py            keys and mailbox saved in Settings → Connections (M38); get(name) = saved value, else the env var
    content.py, publisher.py  content calendar (M24) and publishing to the site's Postgres table (M25)
    content_research.py       topic proposals from web search and draft checks (M26)
    content_plan.py           calendar slots: dates and headlines approved before writing (M27)
    social.py                 social posts from approved blog posts, posted through one service (M28)
    media.py                  narration audio and a title-card video from approved scripts (M29)
    content_agent.py          the content assistant (M44): multi-turn chats with a ReAct agent whose tools only create or edit drafts
    lead_status.py            status state machine
    guard.py, output_check.py screen untrusted input (M55); code checks on model drafts, held via guard.hold (M56)
    html_clean.py             deck slide content cleaned to an allow-list; the page comes from prompts/deck_scaffold.j2 (M56)
    signal_detector.py, noise_gate.py, scorer.py, matcher.py
    pitch_generator.py, deck_generator.py, compliance.py, email_sender.py
    job_searcher.py, contact_finder.py, pipeline.py
    web_leads.py              web search lanes (M60): weekly web searches the fast model turns into draft leads
  fakes/                      deterministic LLM, embeddings, Langfuse, job-board, enrichment and SMTP fakes (tests + FAKE_PROVIDERS)
  cli/                        cost.py, eval.py (M18 eval harness; logic in services/eval_harness.py), guard_eval.py (M55)
  alembic/versions/           every schema change
  tests/                      pytest; conftest.py (db, client, postgres, config, config_override); fixtures/configs/ (acme_legal_ops, broken_*); vendor_terms.txt
frontend/
  app/                        routes: /, /leads, /leads/[id], /capabilities, /noise-gate, /outreach, /content, /settings, /spend, /setup (M32), /login (M35), /welcome (M37, public landing), /privacy and /terms (M43, public), /signals (M49, signal feed)
  app/api/auth/, api/account/ Better Auth endpoints and the team routes (M35)
  lib/auth/                   core.ts (Better Auth setup, owner and team rules), server.ts (instance from env), client.ts
  app/api/backend/[...path]/  server-side proxy to BACKEND_URL; adds the API_TOKEN header
  components/                 layout/, dashboard/, leads/, capabilities/, ui/
  lib/api.ts                  ONLY place the client calls the backend (via the proxy; serves lib/mocks/ when NEXT_PUBLIC_USE_MOCKS=1)
  lib/types.ts, query-keys.ts, signal-colors.ts
  lib/mocks/                  mock API responses incl. the Harborline public config
  e2e/                        Playwright specs + __screenshots__/
Makefile, Dockerfile, docker-compose.yml, fly.toml, vercel.json, .env.example (single, at root), README.md, docs/CONFIGURING.md, docs/OBSERVABILITY.md, docs/DEPLOY_YOUR_OWN.md, docs/HOSTED_LAUNCH.md (M43)
```

## Invariants (the reviewer blocks merges that break these)
Each invariant is enforced from the milestone named in brackets. Before that milestone, a PR must not make things worse: it must not add new violations in the files it touches.

- INV-1 [M13]: No material from the previous firm appears in any tracked file.
  - `test_banned_strings.py` must pass against the terms from `BANNED_STRINGS`, `.banned-strings` and `company.yaml`. In CI (`CI=true` or `REQUIRE_BANNED_STRINGS=1`), an empty external list is a failure.
  - Never write those terms in tracked files. That includes PLAN.md, CLAUDE.md, tests and commit messages. The only exception is the `banned_strings:` list of the active `company.yaml`.
  - Old migrations are scrubbed, not excluded.
- INV-2 [M13]: Code is vendor- and niche-neutral. Names, URLs, keywords, blocklists, case studies, dimensions, rubrics, recommendations, region mappings and compliance rules live only in config. Prompt text lives only in `backend/prompts/`. `test_vendor_neutral.py` passes.
- INV-3 [M6]: Config is read only through `consultancy.loader.get_config()` and validated by `consultancy/schema.py` at startup. From M40 it returns the current workspace's config (the shared folder plus that workspace's saved settings).
  - A missing or invalid config, or an unset `CONSULTANCY_CONFIG`, raises `ConfigError` naming the file and the field.
  - A relative `CONSULTANCY_CONFIG` resolves against the repo root.
  - There are no defaults for company name, sender identity or region.
  - Compliance rules are `{id, type, params}` with per-type validated params.
- INV-4 [M11 for dimensions, M12 for signals]: Signal keys, dimension keys and case-study IDs are strings validated against config. There are no Python `Enum`s and no TypeScript literal unions of niche values. Unknown signal keys render as the fallback category.
- INV-5 [M2] (observability a): Every LLM and embedding call goes through `services/llm.py`.
  - Each call is traced to Langfuse with the tags `project=pitchwire`, `feature=<feature>` and `environment=<ENVIRONMENT>`.
  - Each trace carries a `session_id` for its user action (`api:<endpoint>`) or scheduled job (`cron:<job>`).
  - Emails and phone numbers are masked, and strings over 4,000 characters are truncated, before anything leaves the process.
  - No other module imports `anthropic` or `openai`, or constructs a Langfuse client.
  - Model IDs appear only in `llm.py` and `pricing.py`.
- INV-6 [M2] (observability b): Before every call, code enforces these caps, using the worst-case estimate (`ceil(prompt_chars/4)` input tokens plus `max_tokens` output tokens):

  | Cap | Default |
  |---|---|
  | `MAX_COST_PER_RUN_USD` | 2.00 |
  | `MAX_COST_PER_DAY_USD` | 10.00 |
  | `MAX_SEARCH_CALLS_PER_RUN` | 50 |
  | `MAX_ENRICH_CALLS_PER_RUN` | 50 |
  | `MAX_PAID_API_CALLS_PER_DAY` | 500 |

  - An unset cap uses its default; it never means unlimited.
  - When a cap trips, the code stops, marks the run `budget_exceeded`, alerts the owner once through `services/alerts.py`, and never retries automatically. The alert carries only the run id and name, the cap, the amount spent and the limit, with no lead, contact or company data.
  - Job-board and enrichment HTTP calls go only through `paid_api.request`.
  - Unknown models are priced at the most expensive entry in the table.
- INV-7 [M2] (observability c): `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_HOST` are in `.env.example`. If the keys are missing, tracing is a silent no-op. Any Langfuse exception is caught and logged, never raised. Short-lived processes call `flush()`.
- INV-8 [M2 for money, M11 for scores]: Money is integer micro-dollars (`*_micros`) in the DB, the API and the code. Floats appear only in display formatting. Scores are stored as integers.
- INV-9 [M14]: The only lead status transitions are `DRAFT→APPROVED`, `DRAFT→REJECTED` and `APPROVED→SENT`, all made through `lead_status.transition`.
  - Only the sender sets `SENT`, and only after SMTP succeeds.
  - Any other transition returns 409.
  - Editing an approved draft resets it to `DRAFT`.
  - Every transition writes a `lead_events` row.
  - Before M14, never weaken the existing approve-before-send check.
- INV-10 [M15]: No email is sent unless the lead is `APPROVED` and `compliance.check` passes on the server at send time.
  - The check runs on the final message: the draft plus the rendered footer.
  - It applies the rules of the sender's region and the recipient's region. Countries resolve to regions through `region_membership`, and an unknown or unmapped country means every region's rules apply.
  - Every send attempt, passed or blocked, writes `compliance_audit` rows and a `lead_events` row.
  - A blocked send returns 409, calls the sender zero times, and leaves the lead `APPROVED`.
  - Suppressed addresses are never sent to.
- INV-11 [M2 for masking, M16 for the allow-list]: Contact and company data goes only to providers listed in `compliance.yaml` `allowed_providers` for their kind (`llm`, `enrichment`, `observability`, `publishing`, `media`). Langfuse counts as an `observability` provider. `providers.ensure_allowed` runs before any network I/O in `llm.py`, in `paid_api.py`, and before the Langfuse client is constructed. When Langfuse is not allowed, no traces are sent, and usage rows and caps still work.
- INV-12 [M1, M2 for FAKE_PROVIDERS]: Tests never touch the network or real providers.
  - pytest-socket disables sockets. The only exception is `postgres`-marked tests, which may reach localhost.
  - HTTP is faked with respx. LLM, embeddings, Langfuse, SMTP and every provider use `backend/fakes/`.
  - `FAKE_PROVIDERS=true` switches `llm.py`, `paid_api.py` and `email_sender.py` to the fakes, and refuses to start when `ENVIRONMENT=prod`.
  - Frontend tests use `lib/mocks/` or the `live` project with `FAKE_PROVIDERS=true`.
- INV-13 [M1]: There are no secrets in code, fixtures or `.env.example`; that file holds names with empty values only. Env vars are read in one settings module per concern. `.env` and `.banned-strings` are gitignored.
- INV-14 [M1 for create_all, M2 for the roundtrip]: Schema changes ship only as Alembic migrations with a working `downgrade`.
  - `test_migrations.py` must pass the upgrade/downgrade/upgrade roundtrip on SQLite and PostgreSQL.
  - A migration that drops or converts data states its data policy in its docstring and has a seeded-row test for both directions.
  - App code never calls `create_all`, which an AST test enforces.
- INV-15 [M1]: The existing UI layout is preserved: the same routes plus `/spend`, `/content` (M24), the `/setup` wizard (M32), `/login` (M35), the public `/welcome` landing page (M37), the public `/privacy` and `/terms` pages (M43) and the `/signals` feed (M49), the sidebar and bottom nav, and the same components and styling classes. Only the wording changes.
  - Client code reaches the backend only through `frontend/lib/api.ts`, which calls the `/api/backend` proxy from M4 onwards.
  - Config colours map through `lib/signal-colors.ts`, never through dynamically built class names.
  - Any UI change ships with refreshed desktop and phone Playwright screenshots (from M3).
- INV-16 [M1]: Nothing that costs money or makes a network call runs at import or startup. The scheduler starts only when `SCHEDULER_ENABLED=true`, and the startup search runs only when `SEARCH_ON_STARTUP=true`. Search runs execute as background tasks.
- INV-17 [M9]: Prompt templates are rendered with Jinja2 `StrictUndefined`. Lead, job and contact text is passed in as variables and never concatenated into template source.
- INV-18 [M4]: Every backend route except `GET /health`, `GET /unsubscribe` and `POST /hooks/engagers/<secret>` (M51) requires `Authorization: Bearer <API_TOKEN>`, compared with `hmac.compare_digest`. `API_TOKEN` is read only on the server, never through a `NEXT_PUBLIC_*` variable, and never appears in the client bundle. Startup refuses a missing or short token outside dev with fakes. New routes inherit the guard; a test walks `app.routes`. The `/hooks/` routes take a per-workspace secret in the path instead: only its SHA-256 is stored, it is shown once, it is rate-limited, and a request carrying `X-Workspace-Id` is refused.
- INV-19 [M35, M42]: People sign in with Better Auth (`frontend/lib/auth/`), with accounts in the deployment's own database. Every account belongs to one workspace (`workspaceId`, `workspaceRole` on the user), decided only by the user-create hook in `core.ts`, which every way in passes through: the first account owns workspace 1; a valid invite link (header or `pw_invite` cookie; one link per workspace, made, replaced or revoked by its owner, expiring after 7 days) joins its workspace; owners add teammates to their own workspace; with `OPEN_SIGNUP=true` anyone else gets a new workspace from the backend's `POST /admin/workspaces` and owns it; otherwise sign-up is refused. Open sign-up requires email confirmation (Resend). The `/api/backend` proxy and `/api/account/*` forward or answer only with a valid session (401 otherwise), and the proxy sets `X-Workspace-Id` from the session, never from the browser, and never forwards `admin/` paths; `/admin/*` refuses any request carrying `X-Workspace-Id`. The middleware sends pages without a session cookie to `/login`. `BETTER_AUTH_SECRET`, `RESEND_API_KEY` and `GOOGLE_CLIENT_SECRET` never use a `NEXT_PUBLIC_*` name. Mock mode skips the page redirect but never the proxy check.
- INV-20 [M38]: Provider keys and mailbox settings are read only through `credentials.get(name)` (the current workspace's value saved in Settings → Connections; only workspace 1 falls back to the env var, M40). Saved values are encrypted with `SECRETS_KEY`, never returned to the browser (only whether they're set and the last four characters of secrets), and a saved server (SMTP, IMAP, publish database, Langfuse host) must resolve to a public address.
- INV-21 [M39]: Every table holding a workspace's data uses the `Tenant` mixin (`workspace_id`), and ORM queries are filtered to the current workspace by `tenancy` automatically. Never bypass it with raw SQL on tenant tables; only code that must see every workspace (the scheduler, migrations, and `webhooks.resolve` finding which workspace a webhook secret belongs to) passes `execution_options(all_workspaces=True)`. The backend trusts `X-Workspace-Id` only behind the API token; the proxy derives it from the signed-in session.

## Conventions
- **Python:** ruff (format and lint, line length 100) and mypy on `backend/`. All public functions have type hints. Use `snake_case` for modules and functions and `PascalCase` for Pydantic and SQLAlchemy models. Routers stay thin, and logic lives in `services/`. Services raise domain exceptions, and routers map them to status codes:

  | Exception | Result |
  |---|---|
  | `BudgetExceeded` | 402 |
  | `IllegalTransition`, `ComplianceFailed` | 409 |
  | validation errors | 422 |
  | `ProviderError` | 502 |
  | missing or wrong token | 401 |
  | `ConfigError`, `ProviderNotAllowed` | fail fast, or logged at ERROR; never swallowed |

  Never use a bare `except:`. Log with `logging.getLogger(__name__)`, never `print`.
- **Time:** use timezone-aware UTC (`datetime.now(timezone.utc)`). Replace `datetime.utcnow` in any file you touch.
- **TypeScript:** strict mode. Components are `PascalCase` in kebab-case files (`lead-card.tsx`). Server state goes through TanStack Query with keys from `lib/query-keys.ts`. No `any` in `lib/`.
- **Tests:**
  - Backend tests live in `backend/tests/test_<module>.py`, one behaviour per test, named `test_<behaviour>`.
  - Use the shared `client`, `db` and `postgres` fixtures (from M1), and the `config` and `config_override("acme_legal_ops")` fixtures (from M6). `conftest.py` sets `CONSULTANCY_CONFIG` to the absolute path of `config.demo` and sends a test `API_TOKEN`.
  - Frontend unit tests sit next to their component (`*.test.tsx`). E2e specs live in `frontend/e2e/`.
  - Every done criterion maps to at least one test whose name or docstring contains the criterion ID (e.g. `M6-C4`).
- **Config:** keys are `snake_case`, signal keys are `UPPER_SNAKE`, region keys are upper-case (`CA`, `US`, `EU`), countries are ISO 3166-1 alpha-2, and colours are tokens from `shared/color-tokens.json`. Demo data uses only fictional names and `*.example` domains. If you extend a schema, the same PR updates `config.demo/`, `acme_legal_ops`, `docs/CONFIGURING.md` (from M17) and the tests.
- **Commits:** one milestone per PR, titled `M<n>: <title>`. Commit messages must not contain banned terms.

## Required keys
<!-- Env var NAMES only, never values. The orchestrator asks the owner for each one on Telegram. -->
- CONSULTANCY_CONFIG — path to the consultancy config folder (`config.demo` for the demo); a relative path resolves against the repo root; required, no fallback
- DATABASE_URL — PostgreSQL+pgvector connection string (Neon in prod, Docker locally)
- ENVIRONMENT — `dev` or `prod`; used in Langfuse tags; blocks FAKE_PROVIDERS in prod
- API_TOKEN — shared bearer token (at least 32 chars) the backend requires; set on both Fly (backend) and Vercel (server-side proxy only)
- BACKEND_URL — backend base URL that the Next.js server-side proxy forwards to (server-only, never `NEXT_PUBLIC_`)
- ALLOWED_ORIGINS — comma-separated extra CORS origins (for local dev against the backend directly)
- NEXT_PUBLIC_USE_MOCKS — `1` to run the frontend on `lib/mocks/` (dev and e2e only)
- BETTER_AUTH_SECRET — login session secret for the Next.js app (at least 32 random characters; frontend server only, M35)
- BETTER_AUTH_URL — the dashboard's public URL, for example the Vercel URL (frontend server only, M35)
- AUTH_DATABASE_URL — where accounts live: the Neon `postgres://` URL in prod; a `file:` SQLite path or empty (`frontend/.auth.db`) for local runs (M35)
- AUTH_RATE_LIMIT — `off` disables the sign-in attempt limit (e2e only; default on)
- OPEN_SIGNUP — `true` lets anyone sign up and get their own private workspace (the hosted service, M42; default off: sign-up needs an invite link); needs RESEND_API_KEY and EMAIL_FROM
- RESEND_API_KEY — Resend key for sign-up confirmation emails (frontend server only, M42); when set, new addresses must be confirmed before sign-in
- EMAIL_FROM — sender for confirmation emails, on a domain verified in Resend (M42)
- AUTH_EMAIL_OUTBOX — file path that confirmation emails are written to instead of sent (local runs and e2e only; refused on Vercel production, M42)
- GOOGLE_CLIENT_ID — Google OAuth client for "Continue with Google" (frontend server only, M42; optional)
- GOOGLE_CLIENT_SECRET — Google OAuth client secret (frontend server only, M42; optional)
- LEGAL_OPERATOR_NAME — legal name of whoever runs a hosted service, shown in /privacy and /terms (frontend server only, M43; optional)
- LEGAL_CONTACT_EMAIL — address for privacy and deletion requests, shown in /privacy and /terms (M43; optional)
- LEGAL_REVIEWED — `true` removes the "starting template" notice from /privacy and /terms once reviewed (M43; default off)
- LANDING_PAGE — `off` sends signed-out visitors at `/` to `/login` instead of the public landing page (M37; default on)
- NEXT_PUBLIC_REPO_URL — the GitHub repo the landing page links to (M37; default the upstream Pitchwire repo)
- PUBLIC_BASE_URL — public backend URL used to build unsubscribe links
- UNSUBSCRIBE_SECRET — HMAC secret for signing unsubscribe tokens
- SECRETS_KEY — Fernet key that encrypts API keys and mailbox passwords saved in Settings → Connections; required in prod to save them (M38; dev derives one from API_TOKEN)
- ANTHROPIC_API_KEY — Claude calls for pitch, deck, scoring and the noise gate
- OPENAI_API_KEY — `text-embedding-3-small` embeddings for case-study matching (optional; matching falls back to tags)
- LLM_MODEL_DEFAULT — model for pitch and deck HTML (default: the model the existing code uses, set in `pricing.py`)
- LLM_MODEL_FAST — model for research, use cases, scoring and the noise gate (default: the existing fast model)
- LANGFUSE_PUBLIC_KEY — Langfuse tracing public key
- LANGFUSE_SECRET_KEY — Langfuse tracing secret key
- LANGFUSE_HOST — Langfuse host (default https://cloud.langfuse.com)
- MAX_COST_PER_RUN_USD — LLM spend cap per run (default 2.00)
- MAX_COST_PER_DAY_USD — LLM spend cap per UTC day (default 10.00)
- MAX_SEARCH_CALLS_PER_RUN — job-board API call cap per run (default 50)
- MAX_ENRICH_CALLS_PER_RUN — enrichment API call cap per run (default 50)
- MAX_PAID_API_CALLS_PER_DAY — daily cap across all non-LLM paid APIs (default 500)
- OWNER_ALERT_WEBHOOK_URL — webhook POSTed once when a budget cap trips; the payload has no lead data (optional; the trip is always logged)
- SCHEDULER_ENABLED — `true` to run the periodic job search (default `false`)
- SEARCH_ON_STARTUP — `true` to run one search at boot (default `false`)
- FAKE_PROVIDERS — `true` to use `backend/fakes/` for LLM, paid APIs and SMTP (e2e/dev only; refused when ENVIRONMENT=prod)
- ADZUNA_APP_ID — Adzuna job board app ID
- ADZUNA_APP_KEY — Adzuna job board key
- SERPAPI_KEY — SerpApi job search
- RAPIDAPI_KEY — JSearch job board via RapidAPI
- THEIRSTACK_KEY — TheirStack tech-stack job search
- APOLLO_API_KEY — Apollo.io contact enrichment (optional)
- HUNTER_API_KEY — Hunter.io email lookup and verification (optional)
- SCRAPERAPI_KEY — optional fallback scraper for contact lookups (Apollo or Hunter recommended)
- SMTP_HOST — outbound mail server
- SMTP_PORT — outbound mail port
- SMTP_USER — SMTP username (the sending mailbox)
- SMTP_PASSWORD — SMTP password
- IMAP_HOST — mail server the replies are read from (M22; usually the same mailbox as SMTP)
- IMAP_PORT — IMAP port (default 993)
- IMAP_USER — IMAP username (the sending mailbox)
- IMAP_PASSWORD — IMAP password
- PUBLISH_DATABASE_URL — the site's own Postgres database (Supabase included) that approved blog posts are published to (M25; optional)
- AYRSHARE_API_KEY — the social posting service for approved social posts (M28; optional)
- AYRSHARE_PROFILE_KEY — the client profile to post as, on Ayrshare business plans (M28; optional)
- UPLOAD_POST_API_KEY — Upload-Post key; when set, approved social posts go through Upload-Post instead of Ayrshare (M51; optional)
- UPLOAD_POST_USER — the Upload-Post profile name whose linked accounts are posted to (M51)
- UPLOAD_POST_LINKEDIN_PAGE_ID — a LinkedIn company page to post to; empty posts to the profile owner's own LinkedIn (M51; optional)
- ELEVENLABS_API_KEY — narration audio for approved scripts (M29; optional)
- MEDIA_FONT_PATH — font for the video title card (M29; default DejaVu Sans Bold)
- BANNED_STRINGS — comma-separated terms from the previous firm for the banned-strings scan (CI secret; never committed)
- REQUIRE_BANNED_STRINGS — `1` makes the banned-strings scan fail when no external term list is provided (set in CI)
- TEST_DATABASE_URL — local or CI PostgreSQL+pgvector URL for `postgres`-marked tests
- REQUIRE_POSTGRES_TESTS — `1` in CI so that skipped Postgres tests fail the build
