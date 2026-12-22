"""Письма (texts.md §1–§2, версия 1) и отправка по SMTP (D98): тексты дословно, числа — из политики, исходы SMTP."""

import asyncio
import email
import json
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from email.message import Message
from email.policy import default as default_policy

import pytest

from alimentgo.auth import policy, texts
from alimentgo.core.mail import MailUnavailableError, SmtpMailSender
from tests.support.contract import contract_schemas

TO = "user-mail@example.com"
SENDER = "no-reply@aliment-go.example"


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


@dataclass
class FakeSmtpServer:
    """Мини-SMTP на localhost: режимы отказа и молчания для исходов D98."""

    mode: str = "ok"
    received: list[bytes] = field(default_factory=list)
    port: int = 0

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            if self.mode == "hang_connect":
                await asyncio.sleep(1)
                return
            writer.write(b"220 fake ready\r\n")
            await writer.drain()
            while line := await reader.readline():
                command = line.decode("ascii", "replace").strip().upper()
                if command.startswith(("EHLO", "HELO")):
                    writer.write(b"250 fake\r\n")
                elif command.startswith("MAIL"):
                    writer.write(b"454 Throttling failure\r\n" if self.mode == "refuse_mail" else b"250 ok\r\n")
                elif command.startswith("RCPT"):
                    writer.write(b"250 ok\r\n")
                elif command == "DATA":
                    writer.write(b"354 go ahead\r\n")
                    await writer.drain()
                    chunks = []
                    while (chunk := await reader.readline()) not in (b".\r\n", b""):
                        chunks.append(chunk)
                    self.received.append(b"".join(chunks))
                    if self.mode == "hang_data":
                        await asyncio.sleep(1)
                        return
                    writer.write(b"554 rejected\r\n" if self.mode == "refuse_data" else b"250 queued\r\n")
                elif command == "QUIT":
                    writer.write(b"221 bye\r\n")
                    await writer.drain()
                    return
                else:
                    writer.write(b"250 ok\r\n")
                await writer.drain()
        finally:
            writer.close()


@pytest.fixture
async def smtp_server() -> AsyncIterator[FakeSmtpServer]:
    fake = FakeSmtpServer()
    server = await asyncio.start_server(fake.handle, "127.0.0.1", 0)
    fake.port = server.sockets[0].getsockname()[1]
    yield fake
    server.close()


def _sender(port: int) -> SmtpMailSender:
    return SmtpMailSender(
        sender=SENDER, host="127.0.0.1", port=port, username=None, password=None, security="none", timeout_sec=0.3
    )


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


@pytest.mark.usefixtures("app")  # create_app настраивает логи
async def test_smtp_log_has_no_address_subject_or_code(
    smtp_server: FakeSmtpServer, capfd: pytest.CaptureFixture[str]
) -> None:
    capfd.readouterr()
    await _sender(smtp_server.port).send(MAILS["code"])
    smtp_server.mode = "refuse_mail"
    with pytest.raises(MailUnavailableError):
        await _sender(smtp_server.port).send(MAILS["code"])
    captured = capfd.readouterr().out
    events = [json.loads(line) for line in captured.splitlines() if line.startswith("{")]
    assert [(e["outcome"], e.get("smtp_code")) for e in events if e["event"] == "mail_send"] == [
        ("sent", None),
        ("refused", 454),
    ]
    for leak in (TO, "user-mail", "012345", texts.MAIL_CODE_SUBJECT):
        assert leak not in captured
