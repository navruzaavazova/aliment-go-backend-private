"""Название дела и короткое имя должника (domain/cases.md §1, §5; D90 п. 8, D101).

`debtor_short_name` собирает только сервер — приложение его не форматирует, только показывает.
"""

from typing import Any

NEW_CASE_TITLE = "Новое дело"  # до первого плана (D90 п. 8); дальше `title` пишет приём хода (B6)

_INITIALS = 2


def debtor_short_name(full_name: Any) -> str | None:
    """«Фамилия И. О.»: первое слово как есть, инициалы двух следующих, дальше — отбрасываются (D101).

    Не строка, пустая или из одних пробелов — `None`. Одно слово — только фамилия.
    """
    if not isinstance(full_name, str):
        return None
    words = full_name.split()
    if not words:
        return None
    surname, *rest = words
    initials = [f"{word[0].upper()}." for word in rest[:_INITIALS]]
    return " ".join([surname, *initials])
