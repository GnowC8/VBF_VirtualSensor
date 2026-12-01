"""Structured event logging; caller owns handlers and destination lifecycle."""

import json
import logging
from dataclasses import asdict
from datetime import UTC, datetime

from bowlfeeder.core.events import EventCorrelation, SensorEvent


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(
            {
                "logged_at_utc": datetime.fromtimestamp(record.created, UTC).isoformat(),
                "level": record.levelname,
                "message": record.getMessage(),
                **getattr(record, "fields", {}),
            },
            allow_nan=False,
        )


class LoggingEventSink:
    def __init__(self, logger: logging.Logger) -> None:
        self._logger = logger

    def write(
        self, events: tuple[SensorEvent, ...], correlations: tuple[EventCorrelation, ...]
    ) -> None:
        for event in events:
            self._logger.info(
                "sensor_event",
                extra={
                    "fields": {
                        "event_type": type(event).__name__,
                        "event": asdict(event),
                    }
                },
            )
        for link in correlations:
            self._logger.info("event_correlation", extra={"fields": {"correlation": asdict(link)}})
