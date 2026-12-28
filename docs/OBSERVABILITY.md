# Observability and cost control

Pitchwire must never surprise its owner with API spend. Every LLM call and every paid HTTP call
goes through one of two modules. Each call is capped before it is made, recorded after it is
made, and, for LLM calls, traced to Langfuse.

## The two gateways

| Module | Handles | Nothing else may |
|---|---|---|
| `backend/services/llm.py` | Claude completions (`llm.complete`) and OpenAI embeddings (`llm.embed`, `llm.embed_batch`) | import `anthropic` or `openai`, or build a Langfuse client |
| `backend/services/paid_api.py` | job boards, enrichment providers, page fetches and other external HTTP (`paid_api.request`, or `paid_api.client` as a drop-in for `httpx.AsyncClient`) | import or call `httpx` (the one exception is `services/alerts.py`) |

AST tests enforce both rules.

Every call names a `feature` (for example `pitch`, `deck_html`, `lead_embedding`, `job_search`,
`enrich`). Default models are `claude-sonnet-4-6` (`LLM_MODEL_DEFAULT`) and
`claude-haiku-4-5-20251001` (`LLM_MODEL_FAST`). Prices live in `backend/services/pricing.py` as
integer micro-dollars per million tokens. An unknown model is priced at the most expensive entry
and logs a WARNING.

## Run scopes

Every call must run inside `budget.run_scope(name)`. Calling `llm` or `paid_api` outside one raises
`NoRunScope`. A scope is one user action or one job:

- API endpoints use `@budget.run_scoped("api:<endpoint>")`, for example `api:generate_pitch`,
  `api:decks_create` and `api:scraper_run`.
- The scheduled search runs as `cron:job_search`, and the optional startup search as
  `cron:startup_search`.
- Background contact enrichment runs as `task:auto_enrich`, and the seed script as
  `cli:seed` (`make seed`).

Each scope writes a `runs` row with a fresh `session_id`. Its status is `running`, then
`completed`, `failed` or `budget_exceeded`.

## Usage tables

| Table | One row per | Columns |
|---|---|---|
| `runs` | run scope | `id`, `name`, `session_id`, `status`, `created_at`, `finished_at` |
| `llm_usage` | LLM or embedding call | `run_id`, `feature`, `model`, `input_tokens`, `output_tokens`, `cost_micros` (INTEGER), `created_at` |
| `api_usage` | paid HTTP call | `run_id`, `provider`, `feature`, `created_at` |

Money is always integer micro-dollars. Floats appear only when formatting for display.

## Caps

Before each call, the code checks the caps below against what is already recorded. An unset or
empty value uses the default; it never means unlimited.

| Env var | Default | Limits |
|---|---|---|
| `MAX_COST_PER_RUN_USD` | 2.00 | LLM spend in one run |
| `MAX_COST_PER_DAY_USD` | 10.00 | LLM spend since 00:00 UTC, across all runs |
| `MAX_SEARCH_CALLS_PER_RUN` | 50 | `job_search` HTTP calls in one run |
| `MAX_ENRICH_CALLS_PER_RUN` | 50 | `enrich` HTTP calls in one run |
| `MAX_PAID_API_CALLS_PER_DAY` | 500 | paid HTTP calls since 00:00 UTC (the free `web` and `duckduckgo` providers are recorded but not counted) |

LLM calls are checked with their worst-case cost, in integer micros:

- **complete:** `ceil(prompt_chars / 4)` input tokens × input price + `max_tokens` × output price
  (`prompt_chars` includes the system prompt)
- **embed:** `ceil(chars / 4)` input tokens × input price

After the call, the real token counts from the provider are recorded.

When a cap would be exceeded:

1. The call is not made, and `BudgetExceeded` is raised. The API returns **402**.
2. The run is marked `budget_exceeded`.
3. The owner is alerted once per run.
4. Nothing retries automatically. Search and enrichment loops stop instead of swallowing it.

## Owner alert

`backend/services/alerts.py` always logs the alert at ERROR. If `OWNER_ALERT_WEBHOOK_URL` is set,
it also POSTs this JSON, and nothing more:

```json
{"run_id": 42, "run_name": "api:generate_pitch", "cap": "per_run",
 "spent_micros": 1990000, "limit_micros": 2000000}
```

`cap` is one of `per_run`, `per_day`, `search_calls`, `enrich_calls` or `paid_api_day`. The payload
never contains lead, contact or company data.

## Langfuse tracing

Langfuse Python SDK v3. Set `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_HOST`
(default `https://cloud.langfuse.com`). Without the keys, tracing is a silent no-op. Any Langfuse
error is caught and logged at WARNING, never raised.

Each LLM call creates one generation, named after its feature. It records `model`,
`usage_details` (`input`, `output`) and `cost_details` (`total`, in USD). Its trace has:

- **name:** the run name, for example `api:generate_pitch` or `cron:job_search`
- **session_id:** the run's `session_id`, so every call from one action groups together
- **tags:** `project=pitchwire`, `feature=<feature>` and `environment=<ENVIRONMENT>`

**Masking.** Before anything leaves the process, input, output and metadata are masked. Email
addresses become `[email]`, phone numbers become `[phone]`, and any string longer than 4,000
characters is truncated. The same function is passed to the Langfuse client as its `mask`.

`llm.flush()` runs on app shutdown and at the end of every CLI, so short-lived processes don't
drop traces.

## Fake providers

`FAKE_PROVIDERS=true` routes `llm.py`, `paid_api.py` and `email_sender.py` to the deterministic
fakes in `backend/fakes/`. Use it for tests, e2e runs and local demos. The app refuses to start
with `FAKE_PROVIDERS=true` and `ENVIRONMENT=prod`. Calls through fakes are still capped and recorded.

## Seeing spend: `make cost`

```
$ make cost
LLM spend today (UTC):      $0.42
LLM spend last 7 days:      $3.17

By feature (last 7 days):
  deck_html                    12 calls  $2.40
  pitch                        40 calls  $0.61
  ...

Paid-API calls by provider (last 7 days):
  adzuna                       96 calls
  hunter                       18 calls
```

It reads `llm_usage` and `api_usage` from the database at `DATABASE_URL` (`python -m cli.cost`).

## The provider allow-list

Langfuse receives prompts, so it is a data destination like any other provider. It is used only
when `langfuse` is listed under `allowed_providers.observability` in the consultancy's compliance
config. If it is not listed, no Langfuse client is ever built and one WARNING is logged at
startup; `llm_usage` rows and every spend cap still work as normal. The same allow-list governs
the LLM providers (`anthropic` for completions, `openai` for embeddings) and enrichment providers.
A refused provider is logged at ERROR and nothing is sent.

## Eval scores (M18)

`make eval` posts two numeric scores to the trace of every eval call: `tier_match` and `signal_match` (1 when the result matches the label, 0 when not), with a comment naming the lead and the variant. Filter traces by `feature=eval` and the `cron:eval` session to compare variants in Langfuse. With the Langfuse keys unset, the eval still runs and prints the same table; nothing is sent.
