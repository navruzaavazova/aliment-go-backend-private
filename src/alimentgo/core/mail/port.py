"""Порт отправки письма. Реализация — `SmtpMailSender`; в тестах — `FakeMailSender`."""

from dataclasses import dataclass
from typing import Protocol


class MailUnavailableError(Exception):
    """Письмо **точно не принято**: явный отказ сервера или сбой до передачи письма. Операция отвечает `503`.

    Текст исключения — только служебный: ни адреса, ни темы.
    """


@dataclass(frozen=True, slots=True)
class OutgoingMail:
    """`template` — ID письма для лога (`mail.code`, …): в лог уходит он, а не адрес, тема или тело."""

    template: str
    to: str
    subject: str
    text: str
    html: str


class MailSender(Protocol):
    async def send(self, mail: OutgoingMail) -> None:
        """Отправить или поднять `MailUnavailableError`. Исход неизвестен (таймаут после `DATA`) — отправлено."""
        ...


class UnconfiguredMailSender:
    """Почта не настроена (только `ENV=test` без подмены): любое письмо — отказ."""

    async def send(self, mail: OutgoingMail) -> None:
        raise MailUnavailableError("почта не настроена")
