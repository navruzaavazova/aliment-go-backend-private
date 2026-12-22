"""Ошибки домена входа (domain/auth.md §5) в форме `Error`. `message` — служебный, тексты для UI — в `.arb` по `code`.

Заголовка `Retry-After` нет: его нет в договоре, таймеры — в теле (`retry_after_sec`, `resend_after_sec`, D41).
"""

from alimentgo.core.http.errors import ApiError
from alimentgo.core.rate_limit import RateLimited

__all__ = [
    "CodeExpired",
    "CodeInvalid",
    "CodeLocked",
    "EmailNotVerified",
    "EmailTaken",
    "InvalidCredentials",
    "InvalidPassword",
    "MailUnavailable",
    "RateLimited",
    "RefreshInvalid",
]


class InvalidCredentials(ApiError):
    def __init__(self) -> None:
        super().__init__(400, "invalid_credentials", "Invalid email or password")


class CodeInvalid(ApiError):
    def __init__(self, attempts_left: int) -> None:
        super().__init__(400, "code_invalid", "Verification code is invalid", attempts_left=attempts_left)


class CodeExpired(ApiError):
    def __init__(self) -> None:
        super().__init__(400, "code_expired", "Verification code has expired")


class CodeLocked(ApiError):
    def __init__(self, retry_after_sec: int) -> None:
        super().__init__(429, "code_locked", "Too many attempts", retry_after_sec=retry_after_sec)


class InvalidPassword(ApiError):
    def __init__(self) -> None:
        super().__init__(400, "invalid_password", "Invalid password")


class RefreshInvalid(ApiError):
    """`401` без `WWW-Authenticate`: это не «нет access-токена», клиент не повторяет refresh, а завершает сессию."""

    def __init__(self) -> None:
        super().__init__(401, "refresh_invalid", "Refresh token is invalid or expired")


class EmailNotVerified(ApiError):
    def __init__(self, resend_after_sec: int) -> None:
        super().__init__(403, "email_not_verified", "Email is not verified", resend_after_sec=resend_after_sec)


class EmailTaken(ApiError):
    def __init__(self) -> None:
        super().__init__(409, "email_taken", "Account with this email already exists")


class MailUnavailable(ApiError):
    def __init__(self) -> None:
        super().__init__(503, "mail_unavailable", "Mail service is unavailable")
