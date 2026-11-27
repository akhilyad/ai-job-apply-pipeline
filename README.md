<h1 align="center">ApplyPilot</h1>

<p align="center">
  <b>Every application tailored, verified against your profile, and isolated per tenant.</b><br/>
  ApplyPilot discovers roles across Workday, LinkedIn, and direct portals, scores them against your CV,<br/>
  renders role-specific PDFs, and runs human-paced Playwright submissions with pause-and-resume screening.
</p>

<p align="center">
  <img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white" />
  <img alt="FastAPI" src="https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white" />
  <img alt="Next.js 15" src="https://img.shields.io/badge/UI-Next.js%2015-000000?logo=nextdotjs&logoColor=white" />
  <img alt="PostgreSQL RLS" src="https://img.shields.io/badge/DB-PostgreSQL%20RLS-336791?logo=postgresql&logoColor=white" />
  <img alt="Stripe" src="https://img.shields.io/badge/Billing-Stripe-635BFF?logo=stripe&logoColor=white" />
  <img alt="Playwright" src="https://img.shields.io/badge/Workers-Playwright%20%2B%20Celery-2EAD33" />
</p>

**Contents:** [Problem](#1-problem-and-scope) · [Requirements](#2-requirements) · [Architecture](#3-system-architecture) · [Pipeline](#4-pipeline-execution) · [Lifecycles](#5-state-lifecycles) · [Data model](#6-data-model) · [API](#7-api-contract) · [Billing & metering](#8-billing-and-metering) · [Failure modes](#9-failure-modes-and-trade-offs) · [Layout](#10-repository-layout) · [Setup](#11-local-setup-and-configuration) · [Deployment](#12-deployment-topology) · [Status](#13-status-and-known-limits)

---

## 1. Problem and scope

Applying across enterprise ATS portals breaks down into repetitive, error-prone work: re-entering identical contact and work-authorization forms, repairing resume parsers that scramble work history dates or bullet formatting, and manually tracking which CV version went to which Job ID.

ApplyPilot separates discovery, PDF generation, and browser submission into an isolated multi-tenant pipeline:

- **Isolates** each tenant at the database, object storage, credential vault, and browser-session layers.
- **Scores** incoming postings against each user's uploaded base CV, skills, and language/certification hard gates.
- **Generates** role-specific CV and cover letter PDFs cleanly via pure-Python ReportLab rendering.
- **Executes** form submissions in ephemeral per-run browser contexts with human-paced typing, curved mouse paths, incremental scrolling, and `Needs Input` pause-and-resume for unmapped mandatory (`*`) portal questions.

**Supported today:** Multi-tenant Workday (`*.myworkdayjobs.com`), LinkedIn Easy Apply, and direct career portals, with PostgreSQL Row-Level Security (`FORCE ROW LEVEL SECURITY`), AES-256-GCM credential storage, Stripe Checkout + webhooks, and a 5-view Next.js dashboard.
**Out of scope:** Automated CAPTCHA solving (workers fail/pause for user handling), automated email inbox OAuth polling inside the SaaS worker, and non-PDF base CV OCR.

**Design rule.** Paid credits are never deducted speculatively. Tailoring credits deduct only after PDF bytes are written to object storage; Auto-Apply credits deduct only after the worker records a confirmed `Submitted` state.

## 2. Requirements

### Functional

| ID | Requirement | Implemented in |
| :-- | :-- | :-- |
| FR-1 | Register and authenticate users with Argon2id password hashes and JWT claims (`tenant_id`), provisioning isolated subscription, ledger, and profile rows atomically. | `apps/api/app/routers/auth.py`, `apps/api/app/core/security.py` |
| FR-2 | Store portal emails, passwords, and session cookies encrypted with AES-256-GCM bound to per-tenant associated authenticated data (`aad=tenant_id`). Never return plaintext secrets from API routes. | `apps/api/app/core/security.py`, `apps/api/app/routers/profile.py` |
| FR-3 | Persist candidate canonical profile, base CV PDFs, supporting documents, former-employer overrides, and company-scoped `screening_qa` rules (`company_tenant` -> `global`). | `apps/api/app/routers/profile.py`, `apps/api/app/models/models.py` |
| FR-4 | Enforce Free-tier base CV limits (`1`) and daily scrape caps (`15/day`), and score ingested jobs against the user's CV and hard gates (C1+ German, mandatory trade certifications, non-full-time exclusions). | `apps/api/app/routers/jobs.py`, `apps/api/app/services/matcher.py`, `apps/api/app/services/metering.py` |
| FR-5 | Generate role-tailored CV and cover letter PDFs, store them under `tenants/{tenant_id}/tailored/{job_id}/`, and deduct 1 tailoring credit only after storage succeeds. | `apps/api/app/routers/tailoring.py`, `apps/api/app/services/tailoring.py` |
| FR-6 | Queue Auto-Apply runs onto `standard` or `max_priority` queues in isolated ephemeral Playwright contexts with randomized typing, curved pointer moves, and optional Max-tier residential proxy routing. | `apps/api/app/workers/dispatcher.py`, `apps/api/app/workers/human_playwright.py` |
| FR-7 | Fill only required (`*` / `required` / `aria-required="true"`) screening fields; pause as `Needs Input` on unmapped mandatory questions, persist user answers via `/resume`, and re-queue without double-charging. | `apps/api/app/workers/ats_runner.py`, `apps/api/app/routers/applications.py` |
| FR-8 | Process Stripe Checkout sessions and signed webhooks idempotently (`stripe_webhook_events`), resetting monthly quotas on `invoice.payment_succeeded` and downgrading on cancellation. | `apps/api/app/routers/billing.py`, `apps/api/app/services/stripe_service.py` |
| FR-9 | Export filtered application history and tailored document download links as RFC-4180 CSV. | `apps/api/app/routers/applications.py` |

### Non-functional

| Area | Requirement | Where it holds |
| :-- | :-- | :-- |
| Tenant isolation | UUID primary keys on every tenant table plus PostgreSQL `ENABLE ROW LEVEL SECURITY` / `FORCE ROW LEVEL SECURITY` keyed on `app.current_tenant_id`. | `apps/api/app/db/rls_postgres.sql`, `apps/api/app/core/deps.py` |
| Object isolation | Storage paths strictly prefixed by `tenants/{tenant_id}/`; cross-tenant object keys raise `PermissionError`. | `apps/api/app/services/storage.py` |
| Encryption | AES-256-GCM with random 12-byte nonces and SHA-256 derived master key (`VAULT_MASTER_KEY`). | `apps/api/app/core/security.py` |
| Credit safety | Atomic post-success deduction; failed runs, timeouts, and `Needs Input` pauses consume zero credits. | `apps/api/app/services/metering.py`, `apps/api/app/workers/ats_runner.py` |
| Webhook safety | Signature verification via `Stripe-Signature` (`STRIPE_WEBHOOK_SECRET` required in production) + event deduplication table. | `apps/api/app/services/stripe_service.py` |
| Frontend build | Strict TypeScript (`tsc`) + Next.js 15 App Router production static/client bundle. | `apps/web/tsconfig.json`, `apps/web/src/app/page.tsx` |

## 3. System architecture

```mermaid
flowchart LR
    subgraph client["Next.js 15 Dashboard · apps/web (Vercel)"]
        ONB["Onboarding & ATS Profile"]
        FEED["Job Feed & Shortlist"]
        STUD["Tailoring Studio"]
        QUEUE["Auto-Apply Queue + HITL"]
        CRM["Application Tracker + CSV"]
    end

    subgraph api["FastAPI Engine · apps/api"]
        AUTH["Auth & JWT<br/>auth.py"]
        PROF["Profile & AES Vault<br/>profile.py"]
        JOBS["Jobs & Matcher<br/>jobs.py · matcher.py"]
        TAIL["PDF Tailoring<br/>tailoring.py"]
        APPS["Queue & CSV<br/>applications.py"]
        BILL["Stripe Billing<br/>billing.py · metering.py"]
    end

    subgraph infra["State, Storage & Workers"]
        PG[("PostgreSQL + RLS<br/>(SQLite in dev)")]
        OBJ[("S3 / Cloudflare R2<br/>(Local store in dev)")]
        RED[("Redis Broker")]
        WSTD["Celery Worker<br/>standard"]
        WMAX["Celery Worker<br/>max_priority + Proxy"]
        PW["Isolated Playwright<br/>human_playwright.py"]
    end

    STRIPE["Stripe Checkout & Webhooks"]

    client -->|Bearer JWT| AUTH & PROF & JOBS & TAIL & APPS & BILL
    BILL <-->|Checkout + Signed Events| STRIPE
    AUTH & PROF & JOBS & TAIL & APPS & BILL --> PG
    PROF & TAIL & APPS --> OBJ
    APPS -->|max_priority / standard| RED
    RED --> WSTD & WMAX --> PW
    PW --> PG & OBJ
```

## 4. Pipeline execution

```mermaid
sequenceDiagram
    autonumber
    participant U as User (Next.js UI)
    participant A as FastAPI API
    participant T as Tailoring Service
    participant Q as Redis / Local Queue
    participant W as Playwright Worker
    participant P as Target Portal (Workday/LinkedIn)
    participant D as PostgreSQL + S3/R2

    U->>A: POST /api/jobs/ingest (scraped postings)
    A->>D: Check daily Free cap + score against BaseCV
    U->>A: POST /api/tailoring/generate (job_id)
    A->>T: Render CV + Cover Letter PDFs (unslop + formatting rules)
    T->>D: Store PDFs under tenants/{tenant_id}/tailored/
    A->>D: Deduct 1 tailoring credit (post-success)
    U->>A: POST /api/applications/queue (job_id, tailored_doc_id)
    A->>Q: Dispatch to max_priority or standard queue
    Q->>W: Start isolated_human_context + decrypted cookies
    W->>P: Navigate, authenticate, scan required (*) fields
    alt Unmapped mandatory (*) question found
        W->>D: Set status = Needs Input, store pending_question
        U->>A: POST /api/applications/{id}/resume (answer, scope)
        A->>D: Persist answer in screening_qa, re-queue job
    else All mandatory fields covered
        W->>P: Attach tailored CV + supporting doc, submit
        W->>D: Save screenshot, set status = Submitted, deduct 1 credit
    end
```

## 5. State lifecycles

**Application worker states and credit metering:**

```mermaid
stateDiagram-v2
    [*] --> Queued: POST /api/applications/queue (credit check only)
    Queued --> Running: Worker acquires isolated context
    Running --> NeedsInput: Unmapped mandatory (*) question
    NeedsInput --> Queued: POST /api/applications/{id}/resume
    Running --> Submitted: Confirmed submission (deduct 1 credit)
    Running --> Failed: Timeout / portal error (0 credits deducted)
```

## 6. Data model

Every tenant-scoped table uses a UUID primary key (`String(36)`) and `tenant_id` (`NOT NULL`, indexed) enforced by `apps/api/app/db/rls_postgres.sql`.

```mermaid
erDiagram
    users ||--|| subscriptions : owns
    users ||--|| credit_ledger : owns
    users ||--|| candidate_profiles : owns
    users ||--o{ screening_qa : configures
    users ||--o{ portal_credentials : encrypts
    users ||--o{ base_cvs : uploads
    users ||--o{ scraped_jobs : ingests
    scraped_jobs ||--o{ tailored_documents : produces
    scraped_jobs ||--o{ applications : tracks
    tailored_documents ||--o{ applications : attaches

    users { string id PK
            string tenant_id UK
            string email UK }
    subscriptions { string id PK
                    string tenant_id UK
                    string tier }
    credit_ledger { string id PK
                    string tenant_id UK
                    int tailoring_remaining
                    int auto_apply_remaining }
    screening_qa { string id PK
                   string tenant_id
                   string company_tenant
                   string normalized_key }
    portal_credentials { string id PK
                         string tenant_id
                         string portal_domain
                         text encrypted_password }
    applications { string id PK
                   string tenant_id
                   string status
                   json pending_question }
```

Standalone table: `stripe_webhook_events` (`event_id` PK) for idempotent webhook processing.

## 7. API contract

All routes except `/api/auth/signup`, `/api/auth/login`, `/api/billing/plans`, `/api/billing/webhook`, and `/api/health` require `Authorization: Bearer <jwt>`.

| Group | Method and path | Purpose |
| :-- | :-- | :-- |
| System | `GET /api/health` | Liveness check |
| Auth | `POST /api/auth/signup` · `POST /api/auth/login` · `GET /api/auth/me` | Provision tenant, issue JWT, inspect session |
| Profile & CV | `GET /api/profile` · `PUT /api/profile` · `POST /api/profile/cvs` · `GET /api/profile/cvs` · `POST /api/profile/supporting-doc` | Manage onboarding profile, base CVs, and supporting PDFs |
| Q&A & Vault | `GET/POST /api/profile/qa` · `DELETE /api/profile/qa/{id}` · `GET/POST /api/profile/credentials` · `DELETE /api/profile/credentials/{id}` | Tenant-scoped screening Q&A and AES-256-GCM credentials |
| Jobs | `GET /api/jobs` · `POST /api/jobs/ingest` · `PATCH /api/jobs/{id}/select` | List scored roles, ingest postings, toggle selection |
| Tailoring | `POST /api/tailoring/generate` · `GET /api/tailoring` · `GET /api/tailoring/{id}/download/{cv\|cover_letter}` | Generate and stream tailored PDFs |
| Applications | `POST /api/applications/queue` · `GET /api/applications` · `POST /api/applications/{id}/resume` · `GET /api/applications/export/csv` | Queue Playwright runs, resolve `Needs Input`, export CSV |
| Billing | `GET /api/billing/plans` · `GET /api/billing/entitlements` · `POST /api/billing/checkout` · `POST /api/billing/webhook` | Tier entitlements, Stripe Checkout, webhook metering |

Error contract: `401` on invalid/expired JWT, `402` (`PAYWALL_BASE_CV_LIMIT`, `PAYWALL_SCRAPE_LIMIT`, `PAYWALL_TAILORING_LIMIT`, `PAYWALL_AUTO_APPLY`) when plan limits or credits are exhausted, `404` for missing or cross-tenant records, and `400` on invalid Stripe webhook signatures or non-`Needs Input` resume calls.

## 8. Billing and metering

| Tier | Price | Base CVs | Scraping | Tailored CV + Letter | Auto-Apply Runs | Queue & Proxy |
| :-- | --: | :-- | :-- | --: | --: | :-- |
| **Free** | $0/mo | 1 | 15 matched jobs/day | 3 (one-time trial) | 0 (paywalled) | — |
| **Pro** | $29/mo | 3 | Unlimited | 75/mo | 50/mo | Standard queue |
| **Max** | $69/mo | Unlimited | Unlimited | 250/mo | 200/mo | `max_priority` + proxy |
| **Top-Up** | $15 one-time | — | — | +50 credits | +40 credits | Paid subscribers only |

## 9. Failure modes and trade-offs

| Situation | Behaviour |
| :-- | :-- |
| Free user clicks Auto-Apply or exceeds 3 CVs / 15 scrapes | API returns HTTP `402` with explicit `PAYWALL_*` code; dashboard opens upgrade modal |
| Worker encounters unmapped mandatory (`*`) question | Application pauses as `Needs Input`, stores `pending_question`, deducts `0` credits |
| Portal timeout, selector drift, or bot block during run | Application transitions to `Failed`, logs error in `step_logs`, deducts `0` credits |
| Duplicate Stripe webhook delivery | `stripe_webhook_events` detects `event_id` and returns `already_processed` |
| Tampered or cross-tenant object key / encrypted secret | `ObjectStorageService` raises `PermissionError`; `decrypt_secret` fails GCM tag check |

| Decision | Chosen | Cost |
| :-- | :-- | :-- |
| Dual-mode DB & queue (`SQLite` + threads in dev, `Postgres + RLS` + `Celery/Redis` in prod) | Zero-setup local runs and tests without Docker, full RLS + distributed workers in Docker | Local dev does not exercise Postgres RLS policies unless run against Postgres |
| Serverless PDF generation (`reportlab`) vs. headless Chromium | Fast stateless PDF synthesis inside Vercel containers and API handlers without launching Chromium | Uses programmatic ReportLab layout instead of CSS print stylesheets |
| Single-project Vercel Services (`vercel.json` + `Dockerfile.vercel`) | Serves `apps/web` and `apps/api` under one origin (`/api/*` -> backend container) with zero CORS issues | Vercel Services is in Beta on all plans; stateless containers require external Postgres, S3/R2, and optional remote CDP / Celery workers |

## 10. Repository layout

```text
.
├── vercel.json                               # Single-project Vercel Services (Beta) routing /api/* and /*
├── docker-compose.yml                        # Postgres, Redis, MinIO S3, FastAPI API, standard + priority Celery workers
├── apps/
│   ├── api/
│   │   ├── Dockerfile                        # Python 3.12 + Chromium Playwright worker/API image
│   │   ├── Dockerfile.vercel                 # Vercel container entrypoint (exposes port 80 / $PORT + Chromium)
│   │   ├── requirements.txt                  # FastAPI, SQLAlchemy, ReportLab, PyJWT, Argon2, Cryptography, Stripe, Celery, Playwright
│   │   ├── .env.example                      # Environment template
│   │   ├── app/
│   │   │   ├── main.py                       # FastAPI app, lifespan schema init, CORS, /api/health
│   │   │   ├── core/                         # config.py, database.py, deps.py, security.py (AES-256-GCM + Argon2 + JWT)
│   │   │   ├── db/rls_postgres.sql           # PostgreSQL FORCE ROW LEVEL SECURITY policies
│   │   │   ├── models/models.py              # 11 SQLAlchemy multi-tenant tables
│   │   │   ├── routers/                      # auth, profile, jobs, tailoring, applications, billing
│   │   │   ├── services/                     # storage, metering, matcher, tailoring, stripe_service
│   │   │   └── workers/                      # human_playwright, ats_runner, celery_app, dispatcher
│   │   └── tests/                            # test_api_flows.py, test_metering_and_security.py (6 passing integration tests)
│   └── web/
│       ├── next.config.mjs                   # Dev-only /api rewrite to 127.0.0.1:8000 (same-origin on Vercel)
│       ├── package.json                      # Next.js 15, React 19, Tailwind CSS, Lucide icons
│       └── src/
│           ├── app/                          # layout.tsx, globals.css, page.tsx (Auth + 5-view shell)
│           ├── components/                   # OnboardingProfileView, JobFeedView, TailoringStudioView, AutoApplyQueueView, ApplicationTrackerView, PaywallModal
│           └── lib/api.ts                    # Typed fetch client + PaywallError (402) handler
└── README.md
```

## 11. Local setup and configuration

Requires Python 3.12+ and Node.js 20+.

```powershell
# 1. Backend API (defaults to SQLite + local object storage + thread worker)
cd apps\api
copy .env.example .env
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# 2. Run backend test suite (6/6 integration tests)
python -m pytest -v tests/

# 3. Frontend Dashboard
cd ..\web
npm install
npm run dev                  # http://localhost:3000
npm run build                # Production typecheck & bundle check

# 4. Full Production Stack (PostgreSQL + Redis + MinIO + Celery Workers)
cd ..\..
docker compose up --build
```

| Variable | Purpose |
| :-- | :-- |
| `DATABASE_URL` | `sqlite:///./applypilot_local.db` locally or `postgresql+psycopg://...` in production |
| `REDIS_URL` · `USE_LOCAL_WORKER` | Redis broker for Celery (`USE_LOCAL_WORKER=false` in prod, `true` in local dev) |
| `JWT_SECRET` · `VAULT_MASTER_KEY` | JWT signing key and 32-byte master key for AES-256-GCM credential encryption |
| `STORAGE_BACKEND` · `S3_ENDPOINT_URL` · `S3_BUCKET` | `local` in dev or `s3` (AWS S3 / Cloudflare R2 / MinIO) in production |
| `STRIPE_SECRET_KEY` · `STRIPE_WEBHOOK_SECRET` | Stripe API secret and webhook signing secret (plus `STRIPE_PRICE_*` IDs) |
| `FRONTEND_URL` · `NEXT_PUBLIC_API_URL` | Stripe redirect/CORS origin and optional API override (defaults to same-origin `""` on Vercel) |
| `MAX_TIER_PROXY_URL` · `BROWSER_WS_ENDPOINT` | Optional Max-tier residential proxy URL and remote CDP Chromium endpoint |

## 12. Deployment topology

Deploy the entire repository in a **single Vercel project** using **Vercel Services** (**Beta** on all plans):

| Service / Layer | Code / Config | Host | Notes |
| :-- | :-- | :-- | :-- |
| **Frontend UI** (`frontend`) | `apps/web` (Next.js 15) | **Vercel** | Configured in root [`vercel.json`](vercel.json); routes `/(.*)` and calls same-origin `/api/*` |
| **Backend API** (`backend`) | `apps/api` ([`Dockerfile.vercel`](apps/api/Dockerfile.vercel)) | **Vercel Container** | Exposes `${PORT:-80}`, runs FastAPI + `reportlab` PDF tailoring + Stripe webhooks + Playwright |
| **Database & Storage** | `rls_postgres.sql` + S3/R2 | **Vercel Marketplace Postgres + Cloudflare R2 / AWS S3** | Required for persistent multi-instance state (`DATABASE_URL`, `STORAGE_BACKEND=s3`); apply `apps/api/app/db/rls_postgres.sql` |
| **Async Workers (Optional)** | `apps/api/app/workers/` | **Upstash Redis + Railway/Fly Celery Worker** or `BROWSER_WS_ENDPOINT` | Set `USE_LOCAL_WORKER=false` + `REDIS_URL` for durable background Auto-Apply queues |

> **Vercel environment variables:** Leave Vercel **Root Directory** at `.` (repo root) so `vercel.json` builds both services, and set `DATABASE_URL`, `JWT_SECRET`, `VAULT_MASTER_KEY`, `STORAGE_BACKEND=s3`, `S3_ENDPOINT_URL`, `S3_BUCKET`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `FRONTEND_URL`, and `STRIPE_*`.

## 13. Status and known limits

- **Verified:** All 6 backend integration tests (`pytest`) and the Next.js 15 production build (`npm run build`) pass locally.
- **Dev vs. Prod boundary:** Local tests run against SQLite and local object storage; PostgreSQL RLS (`rls_postgres.sql`) and Celery/Redis workers require Postgres + Redis (configured in `docker-compose.yml`).
- **Live browser scraping:** `POST /api/jobs/ingest` scores and stores postings cleanly via API; triggering background live Playwright scraping directly from the `JobFeedView` button requires wiring an ingestion worker task for the user's saved `PortalCredential`.
