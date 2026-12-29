"""Почта: порт отправки и SMTP-реализация (Yandex Cloud Postbox, D98). Тексты писем — у компонента (`auth/texts.py`)."""

from alimentgo.core.mail.port import MailSender, MailUnavailableError, OutgoingMail, UnconfiguredMailSender
from alimentgo.core.mail.smtp import SmtpMailSender

__all__ = ["MailSender", "MailUnavailableError", "OutgoingMail", "SmtpMailSender", "UnconfiguredMailSender"]
