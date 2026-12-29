"""Нормализация почты: trim и нижний регистр (`Email`, domain/auth.md §1). Почта — ПДн: в логи только `email_ref`."""


def normalize_email(email: str) -> str:
    return email.strip().lower()
