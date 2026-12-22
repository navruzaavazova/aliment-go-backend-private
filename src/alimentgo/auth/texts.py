"""Тексты писем — `.workflow/tasks/AG-0061/docs/texts.md` §1–§2, версия 1, дословно. Своих строк здесь нет.

Статус — черновик (⏳ Q124): «наш текст» ждёт утверждения владельца, письмо об удалении и срок — проверки клиента
(Q127, Q66). Правка текста — правка этих констант вместе с texts.md. Имена констант — ID строк texts.md
(`MAIL_CODE_SUBJECT` — `mail.code.subject`).

Числа «10 минут» и «час» вписаны в текст, как в `.arb` приложения: `tests/test_mail.py` сверяет их с `auth/policy.py`.
Кода нет ни в теме, ни в прехедере (texts.md, письмо 1; Б2). В HTML каждая подстановка экранируется.
"""

import html

from alimentgo.core.mail import OutgoingMail

# --- §1. Отправитель — core/mail/smtp.py: SENDER_NAME = mail.from.name -------------------------------------------

# --- §2. Подпись ---------------------------------------------------------------------------------------------------
MAIL_SIGNATURE_BRAND = "AlimentGo · Взыскание алиментов"  # mail.signature.brand
MAIL_SIGNATURE_NOREPLY = "Письмо отправлено автоматически, отвечать на него не нужно."  # mail.signature.noreply

_SIGNATURE_TEXT = f"—\n{MAIL_SIGNATURE_BRAND}\n{MAIL_SIGNATURE_NOREPLY}\n"

# --- Письмо 1. Код подтверждения -----------------------------------------------------------------------------------
TEMPLATE_CODE = "mail.code"
MAIL_CODE_SUBJECT = "Код подтверждения почты — AlimentGo"  # mail.code.subject
MAIL_CODE_PREHEADER = "Введите код в приложении. Он действует 10 минут."  # mail.code.preheader
MAIL_CODE_LINE_CODE = "Код подтверждения почты: {code}"  # mail.code.line_code
MAIL_CODE_LINE_ENTER = "Введите его в приложении AlimentGo. Код действует 10 минут."  # mail.code.line_enter
MAIL_CODE_LINE_REPLACE = "Если запросите новый код, этот перестанет действовать."  # mail.code.line_replace
MAIL_CODE_LINE_NOT_YOU = (  # mail.code.line_not_you
    "Не регистрировались и не входили в AlimentGo? Ничего делать не нужно: без кода почта не будет подтверждена."
)

_CODE_TEXT = f"""{MAIL_CODE_LINE_CODE}

{MAIL_CODE_LINE_ENTER}
{MAIL_CODE_LINE_REPLACE}

{MAIL_CODE_LINE_NOT_YOU}

{_SIGNATURE_TEXT}"""

_CODE_HTML = """<p style="margin:0 0 8px;font-size:15px;line-height:1.55;color:#54575D">Код подтверждения почты:</p>
<p style="margin:0 0 20px;font-size:32px;line-height:1.15;font-weight:800;letter-spacing:6px;color:#1C1B1A">{code}</p>
<p style="margin:0 0 12px;font-size:15px;line-height:1.55;color:#1C1B1A">Введите его в приложении AlimentGo. Код действует 10&nbsp;минут.<br>Если запросите новый код, этот перестанет действовать.</p>
<p style="margin:0;font-size:13px;line-height:1.45;color:#54575D">Не регистрировались и не входили в AlimentGo? Ничего делать не нужно: без кода почта не будет подтверждена.</p>"""  # noqa: E501 — разметка texts.md дословно

# --- Письмо 2. Ссылка для нового пароля ----------------------------------------------------------------------------
TEMPLATE_RESET = "mail.reset"
MAIL_RESET_SUBJECT = "Ссылка для нового пароля — AlimentGo"  # mail.reset.subject
MAIL_RESET_PREHEADER = "Ссылка действует час и открывается один раз."  # mail.reset.preheader
MAIL_RESET_LINE_OPEN = "Чтобы задать новый пароль для AlimentGo, откройте ссылку:"  # mail.reset.line_open
MAIL_RESET_BUTTON = "Задать новый пароль"  # mail.reset.button
MAIL_RESET_LINE_TTL = "Ссылка действует час и открывается один раз."  # mail.reset.line_ttl
MAIL_RESET_LINE_FALLBACK = "Кнопка не открывается? Скопируйте ссылку в браузер:"  # mail.reset.line_fallback
MAIL_RESET_LINE_NOT_YOU = (  # mail.reset.line_not_you
    "Не запрашивали новый пароль? Ничего делать не нужно: пароль останется прежним."
)

_RESET_TEXT = f"""{MAIL_RESET_LINE_OPEN}
{{reset_url}}

{MAIL_RESET_LINE_TTL}

{MAIL_RESET_LINE_NOT_YOU}

{_SIGNATURE_TEXT}"""

_RESET_HTML = """<p style="margin:0 0 20px;font-size:15px;line-height:1.55;color:#1C1B1A">Чтобы задать новый пароль для AlimentGo, откройте ссылку:</p>
<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:0 0 16px"><tr><td style="border-radius:100px;background:#3F6BD8"><a href="{reset_url}" style="display:inline-block;padding:16px 28px;font-size:16px;line-height:1;font-weight:600;color:#FFFFFF;text-decoration:none;border-radius:100px">Задать новый пароль</a></td></tr></table>
<p style="margin:0 0 16px;font-size:15px;line-height:1.55;color:#1C1B1A">Ссылка действует час и открывается один раз.</p>
<p style="margin:0 0 4px;font-size:13px;line-height:1.45;color:#54575D">Кнопка не открывается? Скопируйте ссылку в браузер:</p>
<p style="margin:0 0 16px;font-size:13px;line-height:1.45;word-break:break-all"><a href="{reset_url}" style="color:#2C55B8">{reset_url}</a></p>
<p style="margin:0;font-size:13px;line-height:1.45;color:#54575D">Не запрашивали новый пароль? Ничего делать не нужно: пароль останется прежним.</p>"""  # noqa: E501

# --- Письмо 3. Аккаунт удалён (⚠️ на проверку клиенту: Q127, Q66) --------------------------------------------------
TEMPLATE_DELETED = "mail.deleted"
MAIL_DELETED_SUBJECT = "Аккаунт и данные удалены — AlimentGo"  # mail.deleted.subject
MAIL_DELETED_PREHEADER = "Вход закрыт на всех устройствах."  # mail.deleted.preheader
MAIL_DELETED_TITLE = "Аккаунт и данные удалены"  # mail.deleted.title
MAIL_DELETED_LINE_WHAT = (  # mail.deleted.line_what
    "Ваш аккаунт в AlimentGo удалён вместе со всем, что в нём хранилось: делами и их планами, документами, подачами"
    " и их сроками, данными о вас, должниках и детях. Вернуть их не получится."
)
MAIL_DELETED_LINE_SESSIONS = "Вход в аккаунт закрыт на всех устройствах."  # mail.deleted.line_sessions
MAIL_DELETED_LINE_RETENTION = (  # mail.deleted.line_retention — юридическое, клиенту
    "Удалённое сразу скрыто: его не видно ни в приложении, ни на других устройствах. Полностью, включая резервные"
    " копии, данные уничтожаются в течение {retention_days}."
)
MAIL_DELETED_LINE_DOCX = "Скачанные .docx на телефоне останутся."  # mail.deleted.line_docx

_DELETED_TEXT = f"""{MAIL_DELETED_TITLE}

{MAIL_DELETED_LINE_WHAT}

{MAIL_DELETED_LINE_SESSIONS}

{MAIL_DELETED_LINE_RETENTION}

{MAIL_DELETED_LINE_DOCX}

{_SIGNATURE_TEXT}"""

_DELETED_HTML = """<p style="margin:0 0 16px;font-size:21px;line-height:1.25;font-weight:700;color:#1C1B1A">Аккаунт и данные удалены</p>
<p style="margin:0 0 12px;font-size:15px;line-height:1.55;color:#1C1B1A">Ваш аккаунт в AlimentGo удалён вместе со всем, что в нём хранилось: делами и их планами, документами, подачами и их сроками, данными о вас, должниках и детях. Вернуть их не получится.</p>
<p style="margin:0 0 12px;font-size:15px;line-height:1.55;color:#1C1B1A">Вход в аккаунт закрыт на всех устройствах.</p>
<p style="margin:0 0 12px;font-size:15px;line-height:1.55;color:#1C1B1A">Удалённое сразу скрыто: его не видно ни в приложении, ни на других устройствах. Полностью, включая резервные копии, данные уничтожаются в течение {retention_days}.</p>
<p style="margin:0;font-size:13px;line-height:1.45;color:#54575D">Скачанные .docx на телефоне останутся.</p>"""  # noqa: E501

# --- HTML-обёртка писем --------------------------------------------------------------------------------------------
CONTENT_SLOT = "<!-- CONTENT -->"
_WRAPPER_HTML = """<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<title>{subject}</title>
</head>
<body style="margin:0;padding:0;background:#F7F7F5">
<span style="display:none;max-height:0;overflow:hidden;opacity:0;color:#F7F7F5">{preheader}</span>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#F7F7F5">
<tr><td align="center" style="padding:32px 16px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:480px;font-family:Inter,-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif">
<tr><td style="padding:0 4px 16px;font-size:17px;line-height:1;font-weight:800;letter-spacing:2px;color:#1C1B1A">AlimentGo</td></tr>
<tr><td style="background:#FFFFFF;border:1px solid #EDEBE7;border-radius:20px;padding:28px 24px">
<!-- CONTENT -->
</td></tr>
<tr><td style="padding:20px 4px 0;font-size:12px;line-height:1.4;color:#6B6E75">AlimentGo · Взыскание алиментов<br>Письмо отправлено автоматически, отвечать на него не нужно.</td></tr>
</table>
</td></tr>
</table>
</body>
</html>
"""  # noqa: E501


def ru_days(n: int) -> str:
    """`{retention_days}` — число со словом (texts.md §0): 1 — «день», 2–4 — «дня», иначе «дней»; 11–14 — «дней»."""
    if n % 10 == 1 and n % 100 != 11:
        word = "день"
    elif 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        word = "дня"
    else:
        word = "дней"
    return f"{n} {word}"


def _wrap(subject: str, preheader: str, content: str) -> str:
    page = _WRAPPER_HTML.format(subject=html.escape(subject), preheader=html.escape(preheader))
    return page.replace(CONTENT_SLOT, content, 1)


def code_mail(to: str, code: str) -> OutgoingMail:
    """Одно письмо на регистрацию, повтор кода и вход с неподтверждённой почтой (texts.md, письмо 1; Б1)."""
    return OutgoingMail(
        template=TEMPLATE_CODE,
        to=to,
        subject=MAIL_CODE_SUBJECT,
        text=_CODE_TEXT.format(code=code),
        html=_wrap(MAIL_CODE_SUBJECT, MAIL_CODE_PREHEADER, _CODE_HTML.format(code=html.escape(code))),
    )


def reset_mail(to: str, reset_url: str) -> OutgoingMail:
    return OutgoingMail(
        template=TEMPLATE_RESET,
        to=to,
        subject=MAIL_RESET_SUBJECT,
        text=_RESET_TEXT.format(reset_url=reset_url),
        html=_wrap(MAIL_RESET_SUBJECT, MAIL_RESET_PREHEADER, _RESET_HTML.format(reset_url=html.escape(reset_url))),
    )


def deleted_mail(to: str, retention_days: int) -> OutgoingMail:
    days = ru_days(retention_days)
    return OutgoingMail(
        template=TEMPLATE_DELETED,
        to=to,
        subject=MAIL_DELETED_SUBJECT,
        text=_DELETED_TEXT.format(retention_days=days),
        html=_wrap(
            MAIL_DELETED_SUBJECT, MAIL_DELETED_PREHEADER, _DELETED_HTML.format(retention_days=html.escape(days))
        ),
    )
