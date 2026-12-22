"""Мини-SMTP на localhost для `SmtpMailSender`: режимы отказа, молчания и медленных ответов (исходы D98)."""

import asyncio
import email
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.policy import default as default_policy

from alimentgo.core.mail import SmtpMailSender

SENDER = "no-reply@aliment-go.example"
_CODE_RE = re.compile(r"Код подтверждения почты: (\d{6})")


@dataclass
class FakeSmtpServer:
    """`mode`: `ok`, `refuse_mail` (454), `refuse_data` (554), `hang_connect`, `hang_data`, `slow` — каждая строка
    ответа с задержкой `delay_sec`."""

    mode: str = "ok"
    delay_sec: float = 0.0
    received: list[bytes] = field(default_factory=list)
    rcpt: list[str] = field(default_factory=list)
    connections: int = 0
    port: int = 0

    async def _reply(self, writer: asyncio.StreamWriter, line: bytes) -> None:
        if self.mode == "slow":
            await asyncio.sleep(self.delay_sec)
        writer.write(line)
        await writer.drain()

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.connections += 1
        try:
            if self.mode == "hang_connect":
                await asyncio.sleep(1)
                return
            await self._reply(writer, b"220 fake ready\r\n")
            while line := await reader.readline():
                command = line.decode("ascii", "replace").strip()
                upper = command.upper()
                if upper.startswith(("EHLO", "HELO")):
                    await self._reply(writer, b"250 fake\r\n")
                elif upper.startswith("MAIL"):
                    refused = self.mode == "refuse_mail"
                    await self._reply(writer, b"454 Throttling failure\r\n" if refused else b"250 ok\r\n")
                elif upper.startswith("RCPT"):
                    self.rcpt.append(command.split(":", 1)[1].strip().strip("<>"))
                    await self._reply(writer, b"250 ok\r\n")
                elif upper == "DATA":
                    await self._reply(writer, b"354 go ahead\r\n")
                    chunks = []
                    while (chunk := await reader.readline()) not in (b".\r\n", b""):
                        chunks.append(chunk)
                    self.received.append(b"".join(chunks))
                    if self.mode == "hang_data":
                        await asyncio.sleep(1)
                        return
                    refused = self.mode == "refuse_data"
                    await self._reply(writer, b"554 rejected\r\n" if refused else b"250 queued\r\n")
                elif upper == "QUIT":
                    await self._reply(writer, b"221 bye\r\n")
                    return
                else:
                    await self._reply(writer, b"250 ok\r\n")
        finally:
            writer.close()

    def message(self, index: int = -1) -> EmailMessage:
        parsed: EmailMessage = email.message_from_bytes(self.received[index], policy=default_policy)
        return parsed

    def last_code(self) -> str:
        part = self.message().get_body(preferencelist=("plain",))
        assert part is not None
        match = _CODE_RE.search(part.get_content())
        assert match, "в последнем письме нет кода"
        return match.group(1)


@asynccontextmanager
async def running_smtp_server() -> AsyncIterator[FakeSmtpServer]:
    fake = FakeSmtpServer()
    server = await asyncio.start_server(fake.handle, "127.0.0.1", 0)
    fake.port = server.sockets[0].getsockname()[1]
    try:
        yield fake
    finally:
        server.close()


def smtp_sender(port: int, timeout_sec: float = 0.3) -> SmtpMailSender:
    return SmtpMailSender(
        sender=SENDER, host="127.0.0.1", port=port, username=None, password=None, security="none",
        timeout_sec=timeout_sec,
    )  # fmt: skip
