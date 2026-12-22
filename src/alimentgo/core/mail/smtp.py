"""Отправка по SMTP (D98): Postbox — `postbox.cloud.yandex.net:587`, STARTTLS, логин и пароль — API-ключ из Lockbox;
локально — Mailpit без TLS. Соединение — на письмо: писем мало, держать пул незачем.

Исходы (domain/auth.md §9 — `503` только на явный отказ):
- ответ 4xx/5xx (в том числе `454` — квота Postbox, `535` — ключ), отказ соединения, TLS, таймаут **до** передачи
  письма — `MailUnavailableError`;
- таймаут или разрыв после команды `DATA` — исход неизвестен: письмо могло уйти, считаем отправленным, `warning`.

В лог — ID письма, длительность, исход, класс исключения и SMTP-код. `str(exc)` aiosmtplib несёт адрес получателя —
не логируется.
"""

import time
from email.message import EmailMessage
from email.policy import SMTP as SMTP_POLICY
from email.utils import formataddr, formatdate, make_msgid

import aiosmtplib
import structlog

from alimentgo.core.config import Settings
from alimentgo.core.mail.port import MailUnavailableError, OutgoingMail

SENDER_NAME = "AlimentGo"  # texts.md §1, mail.from.name (`.arb` authWordmark)

_log = structlog.get_logger("alimentgo.mail")


def build_message(mail: OutgoingMail, sender: str) -> EmailMessage:
    """`multipart/alternative`: plain-text и HTML с одним содержанием (texts.md §2). `Reply-To` нет (texts.md §1)."""
    message = EmailMessage(policy=SMTP_POLICY)
    message["From"] = formataddr((SENDER_NAME, sender))
    message["To"] = mail.to
    message["Subject"] = mail.subject
    message["Date"] = formatdate(usegmt=True)
    message["Message-ID"] = make_msgid(domain=sender.rsplit("@", 1)[1])
    message.set_content(mail.text)
    message.add_alternative(mail.html, subtype="html")
    return message


class SmtpMailSender:
    def __init__(
        self,
        *,
        sender: str,
        host: str,
        port: int,
        username: str | None,
        password: str | None,
        security: str,
        timeout_sec: float,
    ) -> None:
        self.sender = sender
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.security = security
        self.timeout_sec = timeout_sec

    @classmethod
    def from_settings(cls, settings: Settings) -> SmtpMailSender:
        if settings.mail_from is None or settings.smtp_host is None:
            raise ValueError("MAIL_FROM и SMTP_HOST обязательны для SMTP")
        return cls(
            sender=settings.mail_from,
            host=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_username,
            password=settings.smtp_password.get_secret_value() if settings.smtp_password else None,
            security=settings.smtp_security,
            timeout_sec=settings.smtp_timeout_sec,
        )

    def _client(self) -> aiosmtplib.SMTP:
        return aiosmtplib.SMTP(
            hostname=self.host,
            port=self.port,
            username=self.username,
            password=self.password,
            timeout=self.timeout_sec,
            use_tls=self.security == "tls",
            start_tls=self.security == "starttls",
        )

    async def send(self, mail: OutgoingMail) -> None:
        started = time.perf_counter()
        payload = build_message(mail, self.sender).as_bytes()
        client = self._client()
        stage = "connect"
        try:
            await client.connect()  # STARTTLS и логин — внутри, если заданы
            stage = "envelope"
            await client.mail(self.sender)
            await client.rcpt(mail.to)
            stage = "data"
            await client.data(payload)
        except aiosmtplib.SMTPResponseException as exc:
            self._log("refused", mail, started, exc, stage, smtp_code=exc.code)
            raise MailUnavailableError(f"SMTP {exc.code}") from None
        except (aiosmtplib.SMTPTimeoutError, aiosmtplib.SMTPServerDisconnected) as exc:
            if stage == "data":
                # Письмо передано, ответа нет: могло уйти. Повтор дал бы второе письмо с другим кодом.
                self._log("uncertain", mail, started, exc, stage)
                return
            self._log("failed", mail, started, exc, stage)
            raise MailUnavailableError(type(exc).__name__) from None
        except (aiosmtplib.SMTPException, OSError, UnicodeError) as exc:
            self._log("failed", mail, started, exc, stage)
            raise MailUnavailableError(type(exc).__name__) from None
        finally:
            client.close()
        self._log("sent", mail, started, None, stage)

    def _log(
        self,
        outcome: str,
        mail: OutgoingMail,
        started: float,
        exc: BaseException | None,
        stage: str,
        smtp_code: int | None = None,
    ) -> None:
        log = _log.info if outcome == "sent" else _log.warning
        log(
            "mail_send",
            template=mail.template,
            outcome=outcome,
            stage=stage,
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
            exc_type=type(exc).__name__ if exc is not None else None,
            smtp_code=smtp_code,
        )
