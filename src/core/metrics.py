"""Prometheus metrics wrapper."""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

_METRIC_PREFIX = "agent_platform_"


class PrometheusMeter:
    """Prometheus-backed application metrics collector."""

    def __init__(self) -> None:
        self._counters: dict[str, Counter] = {}
        self._histograms: dict[str, Histogram] = {}
        self._gauges: dict[str, Gauge] = {}

    def increment_counter(
        self,
        name: str,
        *,
        value: float = 1.0,
        labels: dict[str, str] | None = None,
    ) -> None:
        """Increment a counter metric."""
        counter = self._get_counter(name, labels)
        if labels:
            counter.labels(**labels).inc(value)
        else:
            counter.inc(value)

    def observe_histogram(
        self,
        name: str,
        value: float,
        *,
        labels: dict[str, str] | None = None,
    ) -> None:
        """Record a histogram observation."""
        histogram = self._get_histogram(name, labels)
        if labels:
            histogram.labels(**labels).observe(value)
        else:
            histogram.observe(value)

    def set_gauge(
        self,
        name: str,
        value: float,
        *,
        labels: dict[str, str] | None = None,
    ) -> None:
        """Set a gauge metric value."""
        gauge = self._get_gauge(name, labels)
        if labels:
            gauge.labels(**labels).set(value)
        else:
            gauge.set(value)

    def _metric_name(self, name: str) -> str:
        if name.startswith(_METRIC_PREFIX):
            return name
        return f"{_METRIC_PREFIX}{name}"

    def _label_names(self, labels: dict[str, str] | None) -> list[str]:
        return sorted(labels.keys()) if labels else []

    def _get_counter(self, name: str, labels: dict[str, str] | None) -> Counter:
        metric_name = self._metric_name(name)
        label_names = self._label_names(labels)
        key = f"{metric_name}:{','.join(label_names)}"
        if key not in self._counters:
            self._counters[key] = Counter(metric_name, f"{name} counter", label_names)
        return self._counters[key]

    def _get_histogram(self, name: str, labels: dict[str, str] | None) -> Histogram:
        metric_name = self._metric_name(name)
        label_names = self._label_names(labels)
        key = f"{metric_name}:{','.join(label_names)}"
        if key not in self._histograms:
            self._histograms[key] = Histogram(metric_name, f"{name} histogram", label_names)
        return self._histograms[key]

    def _get_gauge(self, name: str, labels: dict[str, str] | None) -> Gauge:
        metric_name = self._metric_name(name)
        label_names = self._label_names(labels)
        key = f"{metric_name}:{','.join(label_names)}"
        if key not in self._gauges:
            self._gauges[key] = Gauge(metric_name, f"{name} gauge", label_names)
        return self._gauges[key]
