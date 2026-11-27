# ApplyPilot — Multi-Tenant ATS Automation SaaS

Multi-tenant SaaS application for automated job discovery, ATS match scoring, tailored 2-page CV and cover letter PDF generation, and isolated Playwright application submission across Workday, LinkedIn, and direct company career portals.

## Features

- **Multi-Tenant Isolation:** Every database model uses UUID primary keys and `tenant_id` columns backed by PostgreSQL Row-Level Security (`FORCE ROW LEVEL SECURITY` in `apps/api/app/db/rls_postgres.sql`).
- **Encrypted Credential Vault:** Portal login credentials and persistent browser cookies are encrypted at rest with AES-256-GCM bound to per-tenant associated authenticated data (`app/core/security.py`).
- **5-View Dashboard (`apps/web`):**
  1. **Onboarding & ATS Profile:** Upload base CV PDFs, store screening answers, and manage AES-256 portal credentials.
  2. **Job Feed & Shortlist:** Ingest and score roles against your uploaded CV, skills, and hard gates.
  3. **Tailoring Studio:** Generate, preview, and download role-specific CV and cover letter PDFs.
  4. **Auto-Apply Queue:** Monitor live worker execution (`Queued`, `Running`, `Needs Input`, `Submitted`, `Failed`), inspect step logs, and answer unmapped required (`*`) portal questions to resume runs.
  5. **Application Tracker:** Filter submitted roles, open archived PDFs, and export a CSV log.
- **Async Worker Pool (`apps/api/app/workers`):** Isolated per-run Playwright browser contexts (`isolated_human_context`) with randomized keystroke timing, curved pointer movement, incremental scrolling, and `standard` vs. `max_priority` queues via Celery + Redis.
- **Stripe Billing & Credit Metering:** Free ($0/mo), Pro ($29/mo), Max ($69/mo), and Pay-As-You-Go Top-Ups ($15 one-time) with idempotent webhook handling and atomic post-success credit deduction.

## Project Structure

```text
saas_app/
├── docker-compose.yml            # PostgreSQL, Redis, MinIO S3, FastAPI API, and Celery workers
├── apps/
│   ├── api/
│   │   ├── app/
│   │   │   ├── core/             # Config, DB session + RLS context, Argon2/JWT & AES-256-GCM vault
│   │   │   ├── db/               # PostgreSQL Row-Level Security SQL policies
│   │   │   ├── models/           # SQLAlchemy 2.0 multi-tenant schema
│   │   │   ├── routers/          # auth, profile, jobs, tailoring, applications, billing
│   │   │   ├── services/         # S3/local storage, credit metering, job matcher, PDF tailoring, Stripe
│   │   │   └── workers/          # Human-like Playwright runner, ATS wizard worker, Celery & local dispatcher
│   │   └── tests/                # Pytest suite (tenant isolation, AES-256 vault, Stripe webhooks, HITL, caps)
│   └── web/                      # Next.js 15 App Router TypeScript + Tailwind dashboard
```

## Quick Start (Local Development)

### 1. Backend API (`apps/api`)
```powershell
cd apps\api
copy .env.example .env
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend Dashboard (`apps/web`)
```powershell
cd apps\web
npm install
npm run dev
```

### 3. Production Stack (Docker Compose)
```powershell
docker compose up --build
```

## Running Tests
```powershell
cd apps\api
python -m pytest -v
```
