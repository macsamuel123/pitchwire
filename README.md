# SignalHunter

Microsoft-stack SMB lead intelligence and pitch management tool for a data boutique.

## Prerequisites

- Node 18+
- Python 3.11+
- PostgreSQL (optional — SQLite used by default for local dev)

## Quick Start

### Backend

```bash
cd backend
python -m venv venv
source venv/Scripts/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
# API available at http://localhost:8000
# Swagger UI at http://localhost:8000/docs
```

### Frontend

```bash
cd frontend
npm install
npx shadcn@latest init          # accept defaults (matches components.json)
npx shadcn@latest add table badge button
npm run dev
# Dashboard at http://localhost:3000
```

### Capabilities

Static JSON — no setup required. Edit `capabilities/case_studies.json` to add/update case studies.

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `sqlite:///./signalhunter_dev.db` | PostgreSQL connection string |

Copy `backend/.env.example` to `backend/.env` and set values.

## API Reference

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check |
| GET | `/leads/` | List all leads |
| POST | `/leads/{id}/approve` | Approve a pitch |
