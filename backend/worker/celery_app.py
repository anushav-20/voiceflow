from celery import Celery

from app.config import get_settings

s = get_settings()
celery = Celery("voiceflow", broker=s.redis_url, backend=None, include=["worker.tasks"])
celery.conf.update(
    task_acks_late=True,                 # a task is only acknowledged after it finished: crash => redelivery
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_default_queue="voiceflow",
    task_always_eager=s.celery_eager,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "reap-stale-conversations": {"task": "voiceflow.reap_stale", "schedule": 300.0},
        "report-usage-to-stripe": {"task": "voiceflow.report_usage", "schedule": 900.0},
    },
)
