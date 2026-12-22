"""Числа домена входа — в одном месте (domain/auth.md §1–3, D90, D91, D99).

Константы, а не окружение: они вписаны в тексты писем и `.arb` приложения («10 минут», «час», texts.md §0), смена —
PR вместе с текстами; `tests/test_mail.py` сверяет. Исключение — срок уничтожения удалённого аккаунта
(`DELETED_ACCOUNT_RETENTION_DAYS`, ⏳ Q66) — настройка окружения.
"""

from datetime import timedelta

from alimentgo.core.rate_limit import RateLimit

CODE_LENGTH = 6
CODE_TTL = timedelta(minutes=10)
CODE_MAX_FAILED = 5  # подряд, через новые коды тоже (D99)
CODE_LOCK = timedelta(minutes=15)

RESET_TTL = timedelta(hours=1)

ACCESS_TTL = timedelta(minutes=30)
REFRESH_TTL = timedelta(days=60)

UNVERIFIED_TTL = timedelta(days=7)  # от created_at (D90 п. 3)

_FIFTEEN_MIN = timedelta(minutes=15)

# Окна повтора письма — на почту (HMAC): ответ одинаковый для любой почты.
EMAIL_CODE_WINDOW = RateLimit("email_code", 1, timedelta(seconds=60))
PASSWORD_RESET_WINDOW = RateLimit("password_reset", 1, timedelta(seconds=60))

# Неверные пароли.
LOGIN_FAILURES = RateLimit("login_failures", 10, _FIFTEEN_MIN)  # на почту (D91 п. 3)
DELETE_FAILURES = RateLimit("delete_failures", 5, _FIFTEEN_MIN)  # на аккаунт (D90)

# Лимиты с адреса (D99): за CGNAT сотни абонентов на адрес, приложение нишевое — пороги заведомо выше живого трафика.
# Считаются все запросы операции, с любым исходом.
IP_REGISTER = RateLimit("ip:register", 20, _FIFTEEN_MIN)
IP_RESEND = RateLimit("ip:resend_email_code", 20, _FIFTEEN_MIN)
IP_PASSWORD_RESET = RateLimit("ip:password_reset", 20, _FIFTEEN_MIN)
IP_LOGIN = RateLimit("ip:login", 60, _FIFTEEN_MIN)
