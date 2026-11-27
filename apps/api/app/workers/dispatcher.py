"""Queue dispatcher: routes to Celery/Redis in prod or thread pool in local dev."""

from __future__ import annotations

import threading
from app.core.config import get_settings
from app.workers.ats_runner import execute_application_run


def enqueue_auto_apply(application_id: str, tenant_id: str, priority: bool = False) -> str:
    settings = get_settings()
    queue_name = "max_priority" if priority else "standard"
    if settings.use_local_worker:
        t = threading.Thread(
            target=execute_application_run,
            args=(application_id, tenant_id),
            daemon=True,
        )
        t.start()
        return queue_name

    from app.workers.celery_app import run_auto_apply_task
    run_auto_apply_task.apply_async(args=[application_id, tenant_id], queue=queue_name)
    return queue_name
