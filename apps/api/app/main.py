"""ApplyPilot Multi-Tenant SaaS FastAPI Application."""

from __future__ import annotations

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from app.core.config import get_settings
from app.core.database import Base, engine
from app.routers import applications, auth, billing, jobs, profile, tailoring


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if engine.dialect.name == "postgresql":
        with engine.connect() as conn:
            conn.execute(text("SELECT pg_advisory_lock(847291)"))
            try:
                Base.metadata.create_all(bind=conn)
                conn.commit()
            finally:
                conn.execute(text("SELECT pg_advisory_unlock(847291)"))
                conn.commit()
    else:
        Base.metadata.create_all(bind=engine)
    yield


settings = get_settings()
app = FastAPI(title="ApplyPilot SaaS API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url, "http://127.0.0.1:3000", "http://localhost:3000"],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(jobs.router)
app.include_router(tailoring.router)
app.include_router(applications.router)
app.include_router(billing.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "applypilot-api"}
