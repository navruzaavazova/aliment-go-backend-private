"""Почта в тестах: письма — в `outbox`, отказ — по флагу. Код из письма тест берёт отсюда."""

import re
from dataclasses import dataclass, field

from alimentgo.core.mail import MailUnavailableError, OutgoingMail

_CODE_RE = re.compile(r"Код подтверждения почты: (\d{6})")
_RESET_RE = re.compile(r"(https?://\S+/password/reset\?token=[A-Za-z0-9_-]+)")


@dataclass
class FakeMailSender:
    outbox: list[OutgoingMail] = field(default_factory=list)
    fail: bool = False

    async def send(self, mail: OutgoingMail) -> None:
        if self.fail:
            raise MailUnavailableError("отказ в тесте")
        self.outbox.append(mail)

    def to(self, email: str) -> list[OutgoingMail]:
        return [mail for mail in self.outbox if mail.to == email]

    def last_code(self, email: str) -> str:
        match = _CODE_RE.search(self.to(email)[-1].text)
        assert match, "в последнем письме нет кода"
        return match.group(1)

    def last_reset_url(self, email: str) -> str:
        match = _RESET_RE.search(self.to(email)[-1].text)
        assert match, "в последнем письме нет ссылки"
        return match.group(1)
