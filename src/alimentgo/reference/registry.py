"""Что сервер отдаёт из справочников спеки (D97): версии, хэши опубликованных файлов, справочные PDF.

Версия — настройка сервера, одна на все окружения: смена — PR и деплой (domain/reference.md §1). Содержание
справочников — клиента 🔒, здесь только выбор файлов.
"""

from collections.abc import Mapping
from types import MappingProxyType

# Пара к rules/v3 (spec/rules/README.md); тот же файл отдаёт мок.
QUESTION_BANK_VERSION = "v5"

# Одна версия — одно содержимое байт в байт (D53, D54): версия — ключ кэша клиента, правку под той же версией
# он не увидит. CI сверяет каждый файл с записью. Новая версия справочника — новая запись; старые не меняются.
PUBLISHED_SHA256: Mapping[str, str] = MappingProxyType(
    {
        "question_bank/v5.json": "9a7465bcf949191eb058350c5c3dff3f1906b257f68f03416bbcb0c5b8b602ce",
    }
)

# guide_id → файл в docs/client/ (D83, D97). id — значение `StepLink` `<id>_guide` из contract/question.schema.json:
# CI сверяет таблицу с перечнем в обе стороны.
GUIDES: Mapping[str, str] = MappingProxyType(
    {
        "admin_claim": "инструкция административный иск 16.11.2026.pdf",
    }
)
