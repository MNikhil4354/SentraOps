"""OpenTelemetry tracing setup and span helpers for SentraOps."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider


def configure_telemetry(service_name: str = "nexusiq-backend") -> trace.Tracer:
    """Initialize a vendor-neutral OpenTelemetry TracerProvider."""
    if not isinstance(trace.get_tracer_provider(), TracerProvider):
        provider = TracerProvider(
            resource=Resource.create({"service.name": service_name}),
        )
        trace.set_tracer_provider(provider)
    return trace.get_tracer(service_name)


@contextmanager
def trace_span(name: str, **attributes: str | int | float | bool) -> Iterator[trace.Span]:
    """Create an OpenTelemetry span with structured attributes."""
    tracer = trace.get_tracer("nexusiq-backend")
    with tracer.start_as_current_span(name) as span:
        for key, val in attributes.items():
            span.set_attribute(key, val)
        yield span
