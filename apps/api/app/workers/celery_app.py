"""Celery application with dedicated standard and Max-priority queues."""

from __future__ import annotations

from celery import Celery
from app.core.config import get_settings

settings = get_settings()
celery_app = Celery("applypilot", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.task_routes = {
    "app.workers.celery_app.run_auto_apply_task": {"queue": "standard"},
}


@celery_app.task(name="app.workers.celery_app.run_auto_apply_task", bind=True, max_retries=2)
def run_auto_apply_task(self, application_id: str, tenant_id: str):
    from app.workers.ats_runner import execute_application_run
    execute_application_run(application_id, tenant_id)
