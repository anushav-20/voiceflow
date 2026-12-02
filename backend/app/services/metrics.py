"""Prometheus metrics. Scraped from GET /metrics (token protected in production)."""
from collections import deque
from datetime import datetime, timezone

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram

registry = CollectorRegistry()

HTTP_REQUESTS = Counter("vf_http_requests_total", "HTTP requests", ["method", "route", "status"], registry=registry)
HTTP_LATENCY = Histogram("vf_http_request_seconds", "HTTP latency", ["route"], registry=registry,
                         buckets=(.005, .01, .025, .05, .1, .25, .5, 1, 2.5, 5))
PROVIDER_CALLS = Counter("vf_provider_calls_total", "Provider calls", ["provider", "operation", "outcome"], registry=registry)
PROVIDER_LATENCY = Histogram("vf_provider_call_seconds", "Provider call latency", ["provider", "operation"],
                             registry=registry, buckets=(.05, .1, .25, .5, 1, 2, 5, 10, 20))
PROVIDER_RETRIES = Counter("vf_provider_retries_total", "Provider retries", ["provider", "operation"], registry=registry)
BREAKER_STATE = Gauge("vf_circuit_breaker_open", "1 when the provider circuit is open", ["provider"], registry=registry)
ACTIVE_CONVERSATIONS = Gauge("vf_active_conversations", "Open voice conversations on this instance", registry=registry)
CONVERSATIONS = Counter("vf_conversations_total", "Finished conversations", ["status"], registry=registry)
TURN_LATENCY = Histogram("vf_turn_seconds", "Per-stage latency of one voice turn", ["stage"], registry=registry,
                         buckets=(.05, .1, .25, .5, .75, 1, 1.5, 2, 3, 5, 10))
USAGE_UNITS = Counter("vf_usage_units_total", "Metered usage", ["kind"], registry=registry)
QUOTA_REJECTIONS = Counter("vf_quota_rejections_total", "Requests rejected by limits", ["reason"], registry=registry)

# Last provider errors on this instance, shown on the admin dashboard.
recent_errors: deque[dict] = deque(maxlen=50)


def note_provider_error(provider: str, operation: str, error: str) -> None:
    recent_errors.appendleft({"at": datetime.now(timezone.utc).isoformat(), "provider": provider,
                              "operation": operation, "error": error[:200]})


def counter_value(counter: Counter, **labels) -> float:
    return registry.get_sample_value(counter._name + "_total", labels) or 0.0


def provider_summary() -> list[dict]:
    """Aggregate success/error counts per provider from this instance's registry."""
    out: dict[str, dict] = {}
    for metric in registry.collect():
        if metric.name != "vf_provider_calls":
            continue
        for s in metric.samples:
            if not s.name.endswith("_total"):
                continue
            row = out.setdefault(s.labels["provider"], {"provider": s.labels["provider"], "ok": 0, "error": 0})
            row["ok" if s.labels["outcome"] == "ok" else "error"] += int(s.value)
    for row in out.values():
        total = row["ok"] + row["error"]
        row["error_rate"] = round(row["error"] / total, 4) if total else 0.0
    return sorted(out.values(), key=lambda r: r["provider"])
