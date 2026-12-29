"""Low-cardinality catalog metrics; aggregate across Gunicorn workers."""
import os
from pathlib import Path
from time import perf_counter

from flask import Response, g, request
from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST, multiprocess
from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily


class ContainerMetrics:
    def collect(self):
        try:
            values = dict(line.split() for line in Path("/sys/fs/cgroup/cpu.stat").read_text().splitlines())
            yield CounterMetricFamily("bookstore_container_cpu_seconds", "Container CPU time", value=int(values["usage_usec"]) / 1e6)
        except (OSError, ValueError, KeyError):
            pass
        try:
            yield GaugeMetricFamily("bookstore_container_memory_bytes", "Container cgroup memory", value=int(Path("/sys/fs/cgroup/memory.current").read_text()))
        except (OSError, ValueError):
            pass


def configure_telemetry(app):
    registry = CollectorRegistry()
    multi = bool(os.getenv("PROMETHEUS_MULTIPROC_DIR"))
    labels = ("method", "route", "status")
    requests = Counter("bookstore_http_requests_total", "Catalog HTTP requests", labels, registry=None if multi else registry)
    duration = Histogram("bookstore_http_request_duration_seconds", "Catalog request duration", labels, registry=None if multi else registry)

    @app.before_request
    def start():
        g.started = perf_counter()

    @app.after_request
    def observe(response):
        route = request.url_rule.rule if request.url_rule else ""
        if route in ("/books", "/books/<isbn>"):
            key = (request.method, route, str(response.status_code))
            requests.labels(*key).inc()
            duration.labels(*key).observe(perf_counter() - g.started)
        return response

    @app.get("/metrics")
    def metrics():
        target = registry
        if multi:
            target = CollectorRegistry()
            multiprocess.MultiProcessCollector(target)
        target.register(ContainerMetrics()) if multi else None
        return Response(generate_latest(target), content_type=CONTENT_TYPE_LATEST)
