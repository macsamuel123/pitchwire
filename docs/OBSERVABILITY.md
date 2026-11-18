# Observability & cost standard (every project that calls an LLM or any paid API)

The owner tracks every project in one Langfuse account and must never be surprised by API spend.
This is a hard requirement, not a nice-to-have.

## How to implement
Use the installed `langfuse` skill (`.claude/skills/langfuse`, invoke it with the Skill tool) for ALL Langfuse work:
it fetches the current docs before coding, uses the latest SDK, and has you run the app and self-audit the
traces. Follow it; the snippet below is only a reminder of the shape, not a substitute.

## Required
1. **Langfuse tracing on every LLM call.** Env vars: `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`,
   `LANGFUSE_HOST` (default https://cloud.langfuse.com). All three go in `.env.example`.
   If the keys are unset, tracing is a silent no-op; it must never crash the app.
2. **One wrapper, one place.** Put all LLM calls behind a single module
   (`app/llm.py` / `src/lib/llm.ts`). Nothing else imports the provider SDK directly.
   The wrapper records, per call: model, input/output tokens (`usage_details`), latency, and
   `cost_details` (use Langfuse's built-in model pricing, or compute in integer micro-dollars; no floats for money).
3. **Tag everything.** Every trace carries `project=<repo name>`, `feature=<e.g. research_run>`,
   `environment` (dev|prod), and a `session_id` that groups one user action / scheduled run.
   Scheduled and background jobs get their own trace names (`cron:<job>`).
4. **Budget guards (enforced in code).**
   - Per-run cap and per-day cap, configurable by env (`MAX_COST_PER_RUN_USD`, `MAX_COST_PER_DAY_USD`).
   - Before each call, check spend so far; when a cap is hit, stop, mark the run `budget_exceeded`,
     alert the owner, and do not retry automatically.
   - Hard limits on loop iterations / tool calls / search calls per run.
5. **Cost is visible to the owner.** A `make cost` (or `/cost` in a Telegram bot) prints spend today /
   this week / by feature, from Langfuse or the local usage table.
6. **Tests.** Unit test that the budget guard stops a run at the cap; unit test that the wrapper
   works with Langfuse keys unset; no test ever calls a real provider.

## Python snippet (Langfuse SDK v3)
```python
from langfuse import get_client, observe

@observe(as_type="generation", name="llm.call")
def call_llm(client, *, model, messages, feature, session_id=None, **kw):
    lf = get_client()
    lf.update_current_trace(session_id=session_id, tags=[PROJECT, feature, ENV],
                            metadata={"project": PROJECT, "feature": feature})
    resp = client.messages.create(model=model, messages=messages, **kw)
    lf.update_current_generation(
        model=model, input=messages, output=resp.content[0].text,
        usage_details={"input": resp.usage.input_tokens, "output": resp.usage.output_tokens},
    )
    spend.record(feature, resp.usage)   # feeds the budget guard
    return resp
```
Call `get_client().flush()` before a short-lived process exits.
