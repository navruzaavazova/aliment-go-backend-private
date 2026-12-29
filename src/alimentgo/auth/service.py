"""Вход и аккаунт B2 — поведение по domain/auth.md §2–5 и решениям D90, D91, D99.

Транзакции:
- лимит с адреса — своей короткой транзакцией до основной: попытка засчитана при любом исходе;
- основная — `async with session.begin()`; письмо уходит **внутри** неё после записи кода или ссылки: отказ почты —
  откат, `503`, аккаунт, пароль и коды не тронуты (§3, `register` п. 5). Блокировки и соединение пула держатся
  на время отправки — не дольше `SMTP_TIMEOUT_SEC`: дедлайн один на всё письмо (`core/mail/smtp.py`). Отправка
  после коммита потребовала бы компенсации (вернуть пароль, код, окно) под гонкой с `verifyEmail`, а outbox меняет
  семантику `503` договора — поэтому письмо внутри транзакции;
- ошибки, которые меняют счётчик (неверный код, неверный пароль, повтор погашенного refresh), — коммит, потом
  ошибка: иначе откат вернул бы счётчик назад.

Порядок блокировок строк — окно письма → аккаунт → код: два одновременных `register` одной почты встают в очередь
на строке окна, и второй видит аккаунт первого.

В лог — только id и исходы, без почты, паролей, кодов и токенов (domain/auth.md §6, nfr.md §2).
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

import structlog
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from alimentgo.auth import codes, policy, texts
from alimentgo.auth.emails import normalize_email
from alimentgo.auth.errors import (
    CodeExpired,
    CodeInvalid,
    CodeLocked,
    EmailNotVerified,
    EmailTaken,
    InvalidCredentials,
    InvalidPassword,
    MailUnavailable,
    RefreshInvalid,
)
from alimentgo.auth.models import DELETED, UNVERIFIED, VERIFIED, Account, AuthSession, EmailCode, PasswordReset
from alimentgo.auth.passwords import DUMMY_HASH, PasswordHasher
from alimentgo.auth.tokens import KeyRing, Unauthorized, sign_access_token
from alimentgo.cases.repo import account_case_counts, hide_account_cases
from alimentgo.contract import models
from alimentgo.core.config import Settings
from alimentgo.core.http.errors import ApiError
from alimentgo.core.idempotency import IdempotencyKey
from alimentgo.core.mail import MailSender, MailUnavailableError, OutgoingMail
from alimentgo.core.rate_limit import RateLimit, RateLimited, RateLimiter, seconds_until, subject_key

RESET_PATH = "/password/reset"

_log = structlog.get_logger("alimentgo.auth")


def _email_sent(resend_after_sec: int) -> models.EmailSent:
    return models.EmailSent(resend_after_sec=resend_after_sec)


@dataclass(frozen=True, slots=True)
class AuthService:
    settings: Settings
    passwords: PasswordHasher
    limiter: RateLimiter
    mail: MailSender
    key_ring: KeyRing

    @property
    def _hmac_key(self) -> bytes:
        return self.settings.auth_hmac_key.get_secret_value().encode("utf-8")

    def _subject(self, value: str) -> bytes:
        return subject_key(value, self._hmac_key)

    # --- общее -----------------------------------------------------------------------------------------------------

    async def limit_ip(self, session: AsyncSession, rule: RateLimit, ip: str, now: datetime) -> None:
        """Лимит с адреса — своя транзакция: засчитан при любом исходе операции (D99)."""
        async with session.begin():
            await self.limiter.hit_or_raise(session, rule, self._subject(ip), now)

    async def _send(self, mail: OutgoingMail) -> None:
        try:
            await self.mail.send(mail)
        except MailUnavailableError:
            raise MailUnavailable() from None

    async def _alive_account(self, session: AsyncSession, email: str, *, lock: bool = False) -> Account | None:
        query = select(Account).where((Account.email == email) & (Account.status != DELETED))
        if lock:
            query = query.with_for_update()
        result: Account | None = await session.scalar(query)
        return result

    async def _open_session(
        self, session: AsyncSession, account_id: UUID, now: datetime, chain_id: UUID | None = None
    ) -> models.TokenPair:
        refresh = codes.new_opaque_token()
        session.add(
            AuthSession(
                id=uuid4(),
                account_id=account_id,
                chain_id=chain_id or uuid4(),
                token_hash=codes.token_hash(refresh),
                created_at=now,
                expires_at=now + policy.REFRESH_TTL,
            )
        )
        access = sign_access_token(
            account_id, self.key_ring, kid=self.settings.jwt_signing_kid, ttl=policy.ACCESS_TTL, now=now
        )
        return models.TokenPair(access_token=access, refresh_token=refresh)

    async def _code_row(self, session: AsyncSession, account_id: UUID) -> EmailCode | None:
        row: EmailCode | None = await session.scalar(
            select(EmailCode)
            .where(EmailCode.account_id == account_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return row

    async def _code_with_window(self, session: AsyncSession, account: Account, now: datetime) -> int:
        """Код с учётом окна (register, login): блокировка ввода или окно — письма нет; иначе новый код и письмо.

        Возвращает `resend_after_sec`. Строку окна вызывающий уже заблокировал или блокирует здесь — повторная
        блокировка в той же транзакции бесплатна.
        """
        window = await self.limiter.lock(session, policy.EMAIL_CODE_WINDOW, self._subject(account.email), now)
        row = await self._code_row(session, account.id)
        if row is not None and row.locked_until is not None and row.locked_until > now:
            return seconds_until(row.locked_until, now)
        if window.exhausted:
            return window.retry_after_sec()
        await self._issue_code(session, account, row, now)
        window.hit()
        return window.retry_after_sec()

    async def _issue_code(self, session: AsyncSession, account: Account, row: EmailCode | None, now: datetime) -> None:
        """Новый код гасит прежний; счётчик неверных попыток не сбрасывается — «5 подряд» через коды (D99)."""
        code = codes.new_code()
        digest = codes.code_hash(account.id, code, self._hmac_key)
        if row is None:
            session.add(EmailCode(account_id=account.id, code_hash=digest, expires_at=now + policy.CODE_TTL))
        else:
            row.code_hash = digest
            row.expires_at = now + policy.CODE_TTL
        await session.flush()
        await self._send(texts.code_mail(account.email, code))

    # --- register --------------------------------------------------------------------------------------------------

    async def register(
        self, session: AsyncSession, *, email: str, password: str, ip: str, now: datetime
    ) -> models.EmailSent:
        await self.limit_ip(session, policy.IP_REGISTER, ip, now)
        email = normalize_email(email)
        password_hash = await self.passwords.hash(password)  # вне транзакции: медленно, строк не держит
        async with session.begin():
            await self.limiter.lock(session, policy.EMAIL_CODE_WINDOW, self._subject(email), now)
            account = await self._alive_account(session, email, lock=True)
            if account is not None and account.status == VERIFIED:
                raise EmailTaken()
            if account is None:
                account = Account(
                    id=uuid4(), email=email, password_hash=password_hash, status=UNVERIFIED, created_at=now
                )
                session.add(account)
                await session.flush()
            else:
                # Регистрация начинается заново: пароль — новый (владельца определит ввод кода, domain/auth.md §2),
                # срок до уничтожения (7 дней, D99 п. 7) — от последней регистрации. Отказ почты — откат и этого.
                account.password_hash = password_hash
                account.created_at = now
            resend_after = await self._code_with_window(session, account, now)
        return _email_sent(resend_after)

    # --- verifyEmail -----------------------------------------------------------------------------------------------

    async def verify_email(self, session: AsyncSession, *, email: str, code: str, now: datetime) -> models.TokenPair:
        email = normalize_email(email)
        error: ApiError | None = None
        pair: models.TokenPair | None = None
        async with session.begin():
            account = await self._alive_account(session, email, lock=True)
            if account is None or account.status != UNVERIFIED:
                raise CodeExpired()  # аккаунта нет или почта подтверждена — тот же ответ
            row = await self._code_row(session, account.id)
            if row is not None and row.locked_until is not None and row.locked_until > now:
                raise CodeLocked(seconds_until(row.locked_until, now))
            if row is None or row.expires_at <= now:
                raise CodeExpired()
            if codes.codes_match(row.code_hash, account.id, code, self._hmac_key):
                account.status = VERIFIED
                account.verified_at = now
                await session.delete(row)
                pair = await self._open_session(session, account.id, now)
            else:
                row.failed_attempts += 1
                if row.failed_attempts >= policy.CODE_MAX_FAILED:
                    row.failed_attempts = 0
                    row.locked_until = now + policy.CODE_LOCK
                    error = CodeLocked(seconds_until(row.locked_until, now))
                else:
                    error = CodeInvalid(policy.CODE_MAX_FAILED - row.failed_attempts)
        if error is not None:
            raise error  # счётчик уже закоммичен
        assert pair is not None  # noqa: S101 — ветка верного кода
        return pair

    # --- resendEmailCode -------------------------------------------------------------------------------------------

    async def resend_email_code(self, session: AsyncSession, *, email: str, ip: str, now: datetime) -> models.EmailSent:
        await self.limit_ip(session, policy.IP_RESEND, ip, now)
        email = normalize_email(email)
        async with session.begin():
            window = await self.limiter.lock(session, policy.EMAIL_CODE_WINDOW, self._subject(email), now)
            account = await self._alive_account(session, email)
            row = None
            if account is not None and account.status == UNVERIFIED:
                row = await self._code_row(session, account.id)
                if row is not None and row.locked_until is not None and row.locked_until > now:
                    raise CodeLocked(seconds_until(row.locked_until, now))
            if window.exhausted:
                raise RateLimited(window.retry_after_sec())
            if account is not None and account.status == UNVERIFIED:
                await self._issue_code(session, account, row, now)
            window.hit()  # и для неизвестной почты: ответ и окно — одинаковые (не раскрываем)
            resend_after = window.retry_after_sec()
        return _email_sent(resend_after)

    # --- login -----------------------------------------------------------------------------------------------------

    async def login(
        self, session: AsyncSession, *, email: str, password: str, ip: str, now: datetime
    ) -> models.TokenPair:
        await self.limit_ip(session, policy.IP_LOGIN, ip, now)
        email = normalize_email(email)
        error: ApiError | None = None
        pair: models.TokenPair | None = None
        async with session.begin():
            failures = await self.limiter.lock(session, policy.LOGIN_FAILURES, self._subject(email), now)
            if failures.exhausted:
                raise RateLimited(failures.retry_after_sec())
            account = await self._alive_account(session, email)
            # Нет аккаунта — сверка с фиктивным хэшем: время ответа то же.
            matches = await self.passwords.verify(account.password_hash if account else DUMMY_HASH, password)
            if account is None or not matches:
                failures.hit()  # успех счётчик не сбрасывает: лимит — «10 неверных за 15 мин»
                error = InvalidCredentials()
            elif account.status == UNVERIFIED:
                # Пароль верен — статус раскрывается (D41); код — с учётом окна, отказ почты — 503 с откатом.
                error = EmailNotVerified(await self._code_with_window(session, account, now))
            else:
                if self.passwords.needs_rehash(account.password_hash):
                    account.password_hash = await self.passwords.hash(password)
                pair = await self._open_session(session, account.id, now)
        if error is not None:
            raise error
        assert pair is not None  # noqa: S101
        return pair

    # --- requestPasswordReset --------------------------------------------------------------------------------------

    def reset_url(self, token: str) -> str:
        return f"{self.settings.public_base_url}{RESET_PATH}?token={token}"

    async def request_password_reset(
        self, session: AsyncSession, *, email: str, ip: str, now: datetime
    ) -> models.EmailSent:
        await self.limit_ip(session, policy.IP_PASSWORD_RESET, ip, now)
        email = normalize_email(email)
        async with session.begin():
            window = await self.limiter.hit_or_raise(session, policy.PASSWORD_RESET_WINDOW, self._subject(email), now)
            account = await self._alive_account(session, email)
            # Неподтверждённому ссылка не нужна: ему проще зарегистрироваться заново. Ответ тот же (не раскрываем).
            if account is not None and account.status == VERIFIED:
                token = codes.new_opaque_token()
                row = await session.get(PasswordReset, account.id, with_for_update=True)
                if row is None:
                    session.add(
                        PasswordReset(
                            account_id=account.id, token_hash=codes.token_hash(token), expires_at=now + policy.RESET_TTL
                        )
                    )
                else:  # новая ссылка гасит прежнюю (одна действующая на аккаунт, D99)
                    row.token_hash = codes.token_hash(token)
                    row.expires_at = now + policy.RESET_TTL
                await session.flush()
                await self._send(texts.reset_mail(account.email, self.reset_url(token)))
            resend_after = window.retry_after_sec()
        return _email_sent(resend_after)

    # --- страница нового пароля (auth/web) ------------------------------------------------------------------------

    async def _reset_link(self, session: AsyncSession, token: str, now: datetime, *, lock: bool) -> Account | None:
        """Аккаунт действующей ссылки: токен знаком, срок не вышел, аккаунт подтверждён. Иначе `None`."""
        if not codes.looks_like_token(token):
            return None
        query = (
            select(Account)
            .join(PasswordReset, PasswordReset.account_id == Account.id)
            .where(
                (PasswordReset.token_hash == codes.token_hash(token))
                & (PasswordReset.expires_at > now)
                & (Account.status == VERIFIED)
            )
        )
        if lock:
            query = query.with_for_update()
        account: Account | None = await session.scalar(query)
        return account

    async def reset_link_email(self, session: AsyncSession, *, token: str, now: datetime) -> str | None:
        """Открытие ссылки (`GET`) ничего не меняет: почтовые сканеры ссылку не гасят (D99)."""
        async with session.begin():
            account = await self._reset_link(session, token, now, lock=False)
            return account.email if account else None

    async def reset_password(self, session: AsyncSession, *, token: str, password: str, now: datetime) -> bool:
        """Одна успешная смена гасит ссылку (D99). Сессии не отзываются (AG-0032). `False` — ссылка не действует."""
        if not codes.looks_like_token(token):
            return False
        password_hash = await self.passwords.hash(password)
        async with session.begin():
            account = await self._reset_link(session, token, now, lock=True)
            if account is None:
                return False
            account.password_hash = password_hash
            await session.execute(delete(PasswordReset).where(PasswordReset.account_id == account.id))
        _log.info("password_reset", account_id=str(account.id))
        return True

    # --- refreshTokens / logout ------------------------------------------------------------------------------------

    async def refresh(self, session: AsyncSession, *, refresh_token: str, now: datetime) -> models.TokenPair:
        if not codes.looks_like_token(refresh_token):
            raise RefreshInvalid()
        revoked_chain: AuthSession | None = None
        pair: models.TokenPair | None = None
        async with session.begin():
            row: AuthSession | None = await session.scalar(
                select(AuthSession).where(AuthSession.token_hash == codes.token_hash(refresh_token)).with_for_update()
            )
            if row is None or row.revoked_at is not None or row.expires_at <= now:
                raise RefreshInvalid()
            if row.used_at is not None:
                # Повтор погашенного — признак кражи: отзываем всю цепочку входа (D90 п. 2), коммит, потом 401.
                await session.execute(
                    update(AuthSession)
                    .where((AuthSession.chain_id == row.chain_id) & AuthSession.revoked_at.is_(None))
                    .values(revoked_at=now)
                )
                revoked_chain = row
            else:
                status = await session.scalar(select(Account.status).where(Account.id == row.account_id))
                if status != VERIFIED:
                    raise RefreshInvalid()
                row.used_at = now
                pair = await self._open_session(session, row.account_id, now, chain_id=row.chain_id)
        if revoked_chain is not None:
            _log.warning("refresh_reuse_chain_revoked", account_id=str(revoked_chain.account_id))
            raise RefreshInvalid()
        assert pair is not None  # noqa: S101
        return pair

    async def logout(self, session: AsyncSession, *, refresh_token: str, now: datetime) -> None:
        """Идемпотентно: неизвестный, протухший или погашенный токен — тоже `204`."""
        if not codes.looks_like_token(refresh_token):
            return
        async with session.begin():
            await session.execute(
                update(AuthSession)
                .where((AuthSession.token_hash == codes.token_hash(refresh_token)) & AuthSession.revoked_at.is_(None))
                .values(revoked_at=now)
            )

    # --- getAccount / deleteAccount --------------------------------------------------------------------------------

    async def get_account(self, session: AsyncSession, account_id: UUID) -> models.Account:
        async with session.begin():
            account = await session.get(Account, account_id)
            if account is None:
                raise Unauthorized()
            counts = await account_counts(session, account_id)
        return models.Account.model_validate(
            {"email": account.email, "created_at": account.created_at, "counts": counts}
        )

    async def delete(self, session: AsyncSession, *, account_id: UUID, password: str, now: datetime) -> OutgoingMail:
        """`204`: всё в одной транзакции (`delete_account`); письмо об удалении — после коммита, вызывающим."""
        error: ApiError | None = None
        email: str | None = None
        async with session.begin():
            failures = await self.limiter.lock(session, policy.DELETE_FAILURES, self._subject(str(account_id)), now)
            if failures.exhausted:
                raise RateLimited(failures.retry_after_sec(), "Too many attempts")
            account = await session.get(Account, account_id, with_for_update=True)
            if account is None or account.status != VERIFIED:
                raise Unauthorized()
            if not await self.passwords.verify(account.password_hash, password):
                failures.hit()
                error = InvalidPassword()
            else:
                email = account.email
                await delete_account(session, account, now)
        if error is not None:
            raise error
        assert email is not None  # noqa: S101
        _log.info("account_deleted", account_id=str(account_id))
        return texts.deleted_mail(email, self.settings.deleted_account_retention_days)

    async def send_deleted_mail(self, mail: OutgoingMail) -> None:
        """Фоном после `204`: у `deleteAccount` в договоре `503` нет — сбой почты ответа не меняет."""
        try:
            await self.mail.send(mail)
        except MailUnavailableError:
            _log.warning("deleted_mail_failed")


async def account_counts(session: AsyncSession, account_id: UUID) -> dict[str, Any]:
    """`Account.counts` (domain/auth.md §4): дела и подачи — по делам (B3, `cases/repo.py`); `documents` — сумма
    `CaseDigest.documents`, до B7 — `0` (roadmap.md §2)."""
    return await account_case_counts(session, account_id)


async def delete_account(session: AsyncSession, account: Account, now: datetime) -> None:
    """Удаление аккаунта в транзакции вызывающего — **единственное место**, куда эпики дописывают свои сущности.

    Сейчас: аккаунт скрыт (`deleted`), его дела скрыты (B3), сессии, коды, ссылки и ключи идемпотентности удалены.
    Физическое уничтожение — `jobs/purge_expired` через `DELETED_ACCOUNT_RETENTION_DAYS` (⏳ Q26): дела уходят
    с аккаунтом (`ON DELETE CASCADE`). Дописывает B5 — отмена идущих ходов (domain/auth.md §3, `deleteAccount`
    п. 3–4; roadmap.md §2).
    """
    account.status = DELETED
    account.deleted_at = now
    await hide_account_cases(session, account.id, now)
    for table in (AuthSession, EmailCode, PasswordReset, IdempotencyKey):
        await session.execute(delete(table).where(table.account_id == account.id))
