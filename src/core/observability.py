"""可观测性 — 结构化日志 + OpenTelemetry 链路追踪 + 指标"""
import logging
import structlog
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from prometheus_client import Counter, Histogram, generate_latest
import time


# ====== 结构化日志 ======

_LEVEL_MAP = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL,
}


def setup_logging(log_level: str = "INFO"):
    level = _LEVEL_MAP.get(log_level.upper(), logging.INFO)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.StackInfoRenderer(),
            structlog.dev.set_exc_info,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.dev.ConsoleRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


# ====== OpenTelemetry 链路追踪 ======

def setup_tracing(endpoint: str = "http://localhost:4317", service_name: str = "fullstack-ai"):
    provider = TracerProvider()
    exporter = OTLPSpanExporter(endpoint=endpoint)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    return trace.get_tracer(service_name)


# ====== Prometheus 指标 ======

REQUEST_COUNT = Counter(
    "fsai_requests_total",
    "Total requests",
    ["method", "endpoint", "status"],
)

GENERATION_DURATION = Histogram(
    "fsai_generation_duration_seconds",
    "Code generation duration",
    ["phase"],
    buckets=[10, 30, 60, 120, 300, 600],
)

LLM_CALL_COUNT = Counter(
    "fsai_llm_calls_total",
    "Total LLM API calls",
    ["model", "task", "status"],
)

LLM_TOKEN_USAGE = Counter(
    "fsai_llm_tokens_total",
    "Total LLM tokens used",
    ["model", "type"],
)


class MetricsMiddleware:
    """FastAPI 中间件 — 自动采集请求指标"""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start = time.time()
        status_code = "500"

        async def send_wrapper(response):
            nonlocal status_code
            if response["type"] == "http.response.start":
                status_code = str(response.get("status", 500))
            await send(response)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            duration = time.time() - start
            GENERATION_DURATION.labels(phase="request").observe(duration)
            REQUEST_COUNT.labels(
                method=scope.get("method", ""),
                endpoint=scope.get("path", ""),
                status=status_code,
            ).inc()
