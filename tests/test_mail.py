"""Письма (texts.md §1–§2, версия 1) и отправка по SMTP (D98): тексты дословно, числа — из политики, исходы SMTP."""

import email
import json
import re
import time
from collections.abc import AsyncIterator
from email.message import Message
from email.policy import default as default_policy

import pytest

from alimentgo.auth import policy, texts
from alimentgo.core.mail import MailUnavailableError, OutgoingMail, SmtpMailSender
from tests.support.contract import contract_schemas
from tests.support.smtp import SENDER, FakeSmtpServer, running_smtp_server, smtp_sender

TO = "user-mail@example.com"


def _lines(value: str) -> set[str]:
    return {line.strip() for line in value.splitlines() if line.strip()}


def _html_text(value: str) -> str:
    """Видимый текст HTML: без тегов, `<br>` и `<p>` — переносы, `&nbsp;` — пробел."""
    value = re.sub(r"<br>|</p>|</td>", "\n", value)
    value = re.sub(r"<[^>]+>", "", value)
    return value.replace("&nbsp;", " ").replace("&amp;", "&")


MAILS = {
    "code": texts.code_mail(TO, "012345"),
    "reset": texts.reset_mail(TO, "https://api.aliment-go.example/password/reset?token=" + "t" * 43),
    "deleted": texts.deleted_mail(TO, 30),
}


@pytest.mark.parametrize("name", list(MAILS))
def test_plain_and_html_say_the_same(name: str) -> None:
    mail = MAILS[name]
    html_lines = _lines(_html_text(mail.html))
    text_lines = _lines(mail.text) - {"—"}
    assert text_lines <= html_lines | {texts.MAIL_CODE_LINE_CODE.format(code="012345")}
    assert texts.MAIL_SIGNATURE_BRAND in mail.text
    assert texts.MAIL_SIGNATURE_NOREPLY in mail.text
    assert "Госуслуг" not in mail.text  # запрет 10


def test_code_is_not_in_subject_or_preheader() -> None:
    mail = MAILS["code"]
    assert "012345" not in mail.subject
    assert "012345" not in texts.MAIL_CODE_PREHEADER
    preheader = re.search(r'<span style="display:none[^>]*>([^<]*)</span>', mail.html)
    assert preheader is not None
    assert "012345" not in preheader.group(1)
    assert "Код подтверждения почты: 012345" in mail.text
    assert ">012345</p>" in mail.html


def test_numbers_in_texts_match_policy() -> None:
    """Числа вписаны в текст (texts.md §0, Г6): срок меняется — меняются тексты здесь и в `.arb`."""
    assert policy.CODE_TTL.total_seconds() == 10 * 60
    assert "10 минут" in texts.MAIL_CODE_LINE_ENTER
    assert "10 минут" in texts.MAIL_CODE_PREHEADER
    assert policy.RESET_TTL.total_seconds() == 3600
    assert "действует час" in texts.MAIL_RESET_LINE_TTL
    password = contract_schemas().openapi["components"]["schemas"]["Password"]
    assert (password["minLength"], password["maxLength"]) == (8, 128)


def test_html_substitutions_are_escaped() -> None:
    mail = texts.reset_mail(TO, 'https://x.example/password/reset?token=a"b<c')
    assert 'a"b<c' not in mail.html
    assert "a&quot;b&lt;c" in mail.html


def test_deleted_mail_retention_days() -> None:
    mail = texts.deleted_mail(TO, 31)
    assert "уничтожаются в течение 31 день." in mail.text
    assert "уничтожаются в течение 31 день." in mail.html


@pytest.mark.parametrize(
    ("n", "expected"),
    [(1, "1 день"), (2, "2 дня"), (4, "4 дня"), (5, "5 дней"), (11, "11 дней"), (12, "12 дней"), (14, "14 дней"),
     (21, "21 день"), (22, "22 дня"), (30, "30 дней"), (32, "32 дня"), (111, "111 дней"), (365, "365 дней")],
)  # fmt: skip
def test_ru_days(n: int, expected: str) -> None:
    assert texts.ru_days(n) == expected


# --- SMTP ----------------------------------------------------------------------------------------------------------


@pytest.fixture
async def smtp_server() -> AsyncIterator[FakeSmtpServer]:
    async with running_smtp_server() as fake:
        yield fake


def _sender(port: int) -> SmtpMailSender:
    return smtp_sender(port)


def _parse(raw: bytes) -> Message:
    return email.message_from_bytes(raw, policy=default_policy)


async def test_smtp_sends_multipart(smtp_server: FakeSmtpServer) -> None:
    await _sender(smtp_server.port).send(MAILS["code"])
    message = _parse(smtp_server.received[0])
    assert message["From"] == f"AlimentGo <{SENDER}>"
    assert message["To"] == TO
    assert message["Subject"] == texts.MAIL_CODE_SUBJECT
    assert message["Reply-To"] is None
    assert str(message["Message-ID"]).endswith("@aliment-go.example>")
    assert message.get_content_type() == "multipart/alternative"
    parts = [part.get_content_type() for part in message.iter_parts()]  # type: ignore[attr-defined]
    assert parts == ["text/plain", "text/html"]


@pytest.mark.parametrize("mode", ["refuse_mail", "refuse_data", "hang_connect"])
async def test_smtp_refusal_is_unavailable(smtp_server: FakeSmtpServer, mode: str) -> None:
    smtp_server.mode = mode
    with pytest.raises(MailUnavailableError):
        await _sender(smtp_server.port).send(MAILS["code"])


async def test_smtp_connection_refused_is_unavailable(unused_tcp_port: int) -> None:
    with pytest.raises(MailUnavailableError):
        await _sender(unused_tcp_port).send(MAILS["code"])


async def test_smtp_timeout_after_data_counts_as_sent(smtp_server: FakeSmtpServer) -> None:
    """Письмо передано, ответа нет: могло уйти — повтор дал бы второе письмо с другим кодом (D98)."""
    smtp_server.mode = "hang_data"
    await _sender(smtp_server.port).send(MAILS["code"])
    assert len(smtp_server.received) == 1


def _to(address: str) -> OutgoingMail:
    return texts.code_mail(address, "012345")


async def test_smtp_idn_domain_goes_as_punycode(smtp_server: FakeSmtpServer) -> None:
    """Домен `.рф` — IDNA и в конверте, и в `To`: без SMTPUTF8 иначе `To` уходит битым (`=?utf-8?b?…?=`)."""
    await _sender(smtp_server.port).send(_to("user@пример.рф"))
    assert smtp_server.rcpt == ["user@xn--e1afmkfd.xn--p1ai"]
    assert _parse(smtp_server.received[0])["To"] == "user@xn--e1afmkfd.xn--p1ai"


@pytest.mark.parametrize("address", ["пользователь@example.com", "пользователь@пример.рф", "not-an-address"])
async def test_smtp_unbuildable_address_is_unavailable(smtp_server: FakeSmtpServer, address: str) -> None:
    """Локальная часть не ASCII — SMTPUTF8 не поддержан (⏳ решение владельца): отказ до соединения, а не `500`."""
    with pytest.raises(MailUnavailableError):
        await _sender(smtp_server.port).send(_to(address))
    assert smtp_server.connections == 0


async def test_smtp_deadline_is_per_mail_not_per_command(smtp_server: FakeSmtpServer) -> None:
    """Каждый ответ — 0,15 с при дедлайне 0,3 с: по командам прошло бы (~0,75 с), дедлайн на письмо — отказ."""
    smtp_server.mode, smtp_server.delay_sec = "slow", 0.15
    started = time.perf_counter()
    with pytest.raises(MailUnavailableError):
        await _sender(smtp_server.port).send(MAILS["code"])
    assert time.perf_counter() - started < 0.45
    assert smtp_server.received == []


async def test_smtp_slow_but_within_deadline_is_sent(smtp_server: FakeSmtpServer) -> None:
    smtp_server.mode, smtp_server.delay_sec = "slow", 0.02
    await smtp_sender(smtp_server.port, timeout_sec=1).send(MAILS["code"])
    assert len(smtp_server.received) == 1


@pytest.mark.usefixtures("app")  # create_app настраивает логи
async def test_smtp_log_has_no_address_subject_or_code(
    smtp_server: FakeSmtpServer, capfd: pytest.CaptureFixture[str]
) -> None:
    capfd.readouterr()
    await _sender(smtp_server.port).send(MAILS["code"])
    smtp_server.mode = "refuse_mail"
    with pytest.raises(MailUnavailableError):
        await _sender(smtp_server.port).send(MAILS["code"])
    with pytest.raises(MailUnavailableError):
        await _sender(smtp_server.port).send(_to("пользователь@пример.рф"))
    captured = capfd.readouterr().out
    events = [json.loads(line) for line in captured.splitlines() if line.startswith("{")]
    assert [(e["outcome"], e.get("smtp_code"), e["stage"]) for e in events if e["event"] == "mail_send"] == [
        ("sent", None, "data"),
        ("refused", 454, "envelope"),
        ("failed", None, "build"),
    ]
    for leak in (TO, "user-mail", "012345", texts.MAIL_CODE_SUBJECT, "пользователь", "пример", "xn--"):
        assert leak not in captured
