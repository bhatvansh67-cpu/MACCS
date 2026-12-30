import logging
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider

logger = logging.getLogger(__name__)


def configure_telemetry(service_name: str, otlp_endpoint: str = "") -> None:
    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)
    # shortcut: OTLP exporter dependency deferred until Phase 7 monitoring stack is chosen
    if otlp_endpoint:
        logger.info(
            "otel_otlp_endpoint_configured_exporter_deferred",
            extra={"endpoint": otlp_endpoint},
        )
    trace.set_tracer_provider(provider)


def instrument_fastapi(app: Any) -> None:
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor.instrument_app(app)
    except Exception:
        logger.warning("fastapi_otel_instrumentation_skipped", exc_info=True)
