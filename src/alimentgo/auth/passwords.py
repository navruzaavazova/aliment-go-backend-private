"""Пароль — argon2id с солью (domain/auth.md §6). Хэш считается в потоке: event loop не стоит.

Параметры — минимум OWASP для argon2id: 19 MiB, 2 прохода, 1 поток. Умолчание библиотеки (64 MiB × 4 потока)
на ВМ 2 ГБ при параллельных входах опасно; одновременно считаются не больше `HASH_CONCURRENCY` хэшей — остальные ждут.
Неизвестная почта при входе сверяется с `DUMMY_HASH`: время ответа не выдаёт, есть ли аккаунт.
"""

import anyio
import argon2
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

TIME_COST = 2
MEMORY_COST_KIB = 19 * 1024
PARALLELISM = 1
HASH_CONCURRENCY = 4


class PasswordHasher:
    """Один на приложение (`app.state.passwords`): лимитер потоков — общий для всех запросов процесса."""

    def __init__(self) -> None:
        self._hasher = argon2.PasswordHasher(
            time_cost=TIME_COST, memory_cost=MEMORY_COST_KIB, parallelism=PARALLELISM, type=argon2.Type.ID
        )
        self._limiter: anyio.CapacityLimiter | None = None

    def _capacity(self) -> anyio.CapacityLimiter:
        """Создаётся при первом вызове — внутри event loop приложения."""
        if self._limiter is None:
            self._limiter = anyio.CapacityLimiter(HASH_CONCURRENCY)
        return self._limiter

    def hash_sync(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify_sync(self, password_hash: str, password: str) -> bool:
        try:
            return self._hasher.verify(password_hash, password)
        except VerifyMismatchError, VerificationError, InvalidHashError:
            return False

    def needs_rehash(self, password_hash: str) -> bool:
        try:
            return self._hasher.check_needs_rehash(password_hash)
        except InvalidHashError:
            return True

    async def hash(self, password: str) -> str:
        return await anyio.to_thread.run_sync(self.hash_sync, password, limiter=self._capacity())

    async def verify(self, password_hash: str, password: str) -> bool:
        return await anyio.to_thread.run_sync(self.verify_sync, password_hash, password, limiter=self._capacity())


# Хэш случайной строки — для сверки, когда аккаунта нет: та же стоимость, что у настоящей проверки.
DUMMY_HASH = PasswordHasher().hash_sync("dummy-password-for-timing-0")
