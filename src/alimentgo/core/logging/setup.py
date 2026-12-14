"""structlog → JSON в stdout. Стандартный `logging` (uvicorn, SQLAlchemy, asyncio) — через тот же рендер.

Любое событие с ключом `facts` проходит `PiiRedactor`. `compact_facts` — выход `Pseudonymizer` (B10) и по определению
без ПДн; его проверяет свой тест в B10. Исключение любой записи — только тип и место (`strip_exception_text`).
"""

import logging
import sys
from collections.abc import MutableMapping
from typing import Any

import structlog
from structlog.typing import EventDict, Processor

from alimentgo.core.logging.exceptions import strip_exception_text
from alimentgo.core.logging.pii import PiiRedactor

FACTS_KEY = "facts"


def _pii_processor(redactor: PiiRedactor) -> Processor:
    def process(_: Any, __: str, event: MutableMapping[str, Any]) -> EventDict:
        if FACTS_KEY in event:
            event[FACTS_KEY] = redactor.redact(event[FACTS_KEY])
        return event

    return process


class _StdoutHandler(logging.StreamHandler):  # type: ignore[type-arg]
    """Пишет в текущий `sys.stdout` в момент записи, а не в тот, что был при настройке."""

    @property
    def stream(self) -> Any:
        return sys.stdout

    @stream.setter
    def stream(self, _: Any) -> None:
        pass


def configure_logging(level: str, redactor: PiiRedactor) -> None:
    shared: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        # И для событий structlog, и для записей стандартного logging (`foreign_pre_chain`): иначе JSONRenderer
        # выводит `exc_info` через `repr()` — с текстом исключения.
        strip_exception_text,
        _pii_processor(redactor),
    ]
    structlog.configure(
        processors=[*shared, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=False,
    )
    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.JSONRenderer(ensure_ascii=False),
        ],
    )
    handler = _StdoutHandler()
    handler.setFormatter(formatter)
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level.upper())
    # Свой лог запроса вместо access-лога uvicorn; ошибки uvicorn — через тот же JSON.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logging.getLogger(name).handlers[:] = []
        logging.getLogger(name).propagate = True
    logging.getLogger("uvicorn.access").disabled = True
    # httpx и httpcore пишут в INFO полный URL с query — в нём могут оказаться значения (вызовы модели в B10).
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
