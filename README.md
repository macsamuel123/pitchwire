# Pitchwire

Config-driven lead intelligence and pitch drafting for consultancies. Pitchwire searches job boards for postings that signal a need in your niche, filters out recruiters and noise, scores each lead, matches it to your case studies and drafts a pitch email and deck. Nothing is sent until a person approves it.

Everything specific to a consultancy (name, niche, signals, case studies, scoring and compliance rules) lives in a config folder named by `CONSULTANCY_CONFIG`. The repo ships a fictional demo, Harborline Analytics, in `config.demo/`.

## Quick start (demo, no API keys)

Requires Python 3.11+ and Node 18+.

```bash
make install
export CONSULTANCY_CONFIG=config.demo DATABASE_URL=sqlite:///pw.db FAKE_PROVIDERS=true ENVIRONMENT=dev
export API_TOKEN=$(python -c "print('a'*40)") BACKEND_URL=http://localhost:8000
make migrate seed
make dev
```

The dashboard runs on http://localhost:3000 and the API on http://localhost:8000. `FAKE_PROVIDERS=true` uses deterministic fakes instead of paid services. To see the UI on mock data with no backend, run `NEXT_PUBLIC_USE_MOCKS=1 npm --prefix frontend run dev`.

## Configuration

All environment variables are listed, with empty values, in `.env.example`. Real keys go in your own `.env`, which is never committed. A full configuration guide follows in `docs/CONFIGURING.md`.

## Development

`make lint typecheck test build e2e` runs every check that CI runs. See `CLAUDE.md` for the architecture and the project rules.
