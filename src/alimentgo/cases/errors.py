"""Ошибки домена дела (domain/cases.md §7) в форме `Error`. `message` — служебный, тексты для UI — по `code`."""

from alimentgo.core.http.errors import ApiError


class CaseNotFound(ApiError):
    """Дела нет, оно удалено или чужое — неотличимо (domain/cases.md §1)."""

    def __init__(self) -> None:
        super().__init__(404, "case_not_found", "Case not found")


class CaseArchived(ApiError):
    def __init__(self) -> None:
        super().__init__(409, "case_archived", "Case is archived")
