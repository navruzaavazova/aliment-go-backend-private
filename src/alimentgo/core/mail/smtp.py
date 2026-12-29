"""Отправка по SMTP (D98): Postbox — `postbox.cloud.yandex.net:587`, STARTTLS, логин и пароль — API-ключ из Lockbox;
локально — Mailpit без TLS. Соединение — на письмо: писем мало, держать пул незачем.

Исходы (domain/auth.md §9 — `503` только на явный отказ):
- письмо не собрать (адрес с не-ASCII локальной частью: SMTPUTF8 не поддержан, ⏳ решение владельца; любой сбой
  сборки), ответ 4xx/5xx (в том числе `454` — квота Postbox, `535` — ключ), отказ соединения, TLS, дедлайн
  **до** команды `DATA` — `MailUnavailableError`;
- дедлайн или разрыв на этапе `DATA` — исход неизвестен: письмо могло уйти, считаем отправленным, `warning`.
  Сюда же попадает и ожидание `354`, когда тело ещё не ушло: `aiosmtplib.data()` не разделяет команду и тело,
  а разбирать протокол вручную ради редкого случая не стоит. Худший исход — `202` без письма: человек нажмёт
  «Отправить ещё раз» через 60 с.

Дедлайн — **один на всё письмо** (`SMTP_TIMEOUT_SEC`): connect, EHLO, STARTTLS, AUTH, MAIL, RCPT, DATA. Таймаут
`aiosmtplib` действует на каждую команду, и медленный сервер растянул бы отправку до ~8 × таймаут. Письмо уходит
внутри транзакции операции (откат при `503`), поэтому дедлайн ограничивает и время, пока держатся блокировки строк
и соединение пула.

Домен адреса — в IDNA (`пример.рф` → `xn--e1afmkfd.xn--p1ai`) и в конверте, и в `To`. Почта в БД — как ввели.

В лог — ID письма, длительность, исход, класс исключения и SMTP-код. `str(exc)` aiosmtplib несёт адрес получателя —
не логируется.
"""

import asyncio
import time
from email.message import EmailMessage
from email.policy import SMTP as SMTP_POLICY
from email.utils import formataddr, formatdate, make_msgid

import aiosmtplib
import structlog
from email_validator import EmailNotValidError, validate_email

from alimentgo.core.config import Settings
from alimentgo.core.mail.port import MailUnavailableError, OutgoingMail

SENDER_NAME = "AlimentGo"  # texts.md §1, mail.from.name (`.arb` authWordmark)

_log = structlog.get_logger("alimentgo.mail")


class NonAsciiAddressError(ValueError):
    """Локальная часть адреса не ASCII: без SMTPUTF8 письмо не отправить (⏳ решение владельца)."""


def ascii_address(address: str) -> str:
    """Адрес для конверта и `To`: домен — IDNA (как `EmailStr`, IDNA 2008), локальная часть — только ASCII."""
    try:
        validated = validate_email(address, check_deliverability=False)
    except EmailNotValidError:
        raise ValueError("адрес не разобран") from None  # текст исключения без адреса
    if validated.ascii_email is None:
        raise NonAsciiAddressError("локальная часть не ASCII")
    return validated.ascii_email


def build_message(mail: OutgoingMail, sender: str, to: str) -> EmailMessage:
    """`multipart/alternative`: plain-text и HTML с одним содержанием (texts.md §2). `Reply-To` нет (texts.md §1).

    `to` — ASCII-адрес (`ascii_address`).
    """
    message = EmailMessage(policy=SMTP_POLICY)
    message["From"] = formataddr((SENDER_NAME, sender))
    message["To"] = to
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
        stage = "build"
        try:
            to = ascii_address(mail.to)
            payload = build_message(mail, self.sender, to).as_bytes()
        except Exception as exc:  # noqa: BLE001 — любой сбой сборки (HeaderWriteError, UnicodeError, …) — отказ
            self._log("failed", mail, started, exc, stage)
            raise MailUnavailableError(type(exc).__name__) from None
        client = self._client()
        stage = "connect"
        try:
            async with asyncio.timeout(self.timeout_sec):  # один дедлайн на всё письмо, а не на команду
                await client.connect()  # STARTTLS и логин — внутри, если заданы
                stage = "envelope"
                await client.mail(self.sender)
                await client.rcpt(to)
                stage = "data"
                await client.data(payload)
        except aiosmtplib.SMTPResponseException as exc:
            self._log("refused", mail, started, exc, stage, smtp_code=exc.code)
            raise MailUnavailableError(f"SMTP {exc.code}") from None
        except (TimeoutError, aiosmtplib.SMTPTimeoutError, aiosmtplib.SMTPServerDisconnected) as exc:
            if stage == "data":
                # Этап DATA: письмо могло уйти (или ещё ждали `354` — не различаем). Повтор дал бы второе письмо
                # с другим кодом, поэтому считаем отправленным.
                self._log("uncertain", mail, started, exc, stage)
                return
            self._log("failed", mail, started, exc, stage)
            raise MailUnavailableError(type(exc).__name__) from None
        except (aiosmtplib.SMTPException, OSError, UnicodeError, ValueError) as exc:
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
