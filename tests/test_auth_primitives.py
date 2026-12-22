"""Пароли, коды и токены входа: форматы и хэши (domain/auth.md §1, §6)."""

import uuid

import argon2

from alimentgo.auth import codes
from alimentgo.auth.emails import normalize_email
from alimentgo.auth.passwords import DUMMY_HASH, MEMORY_COST_KIB, PasswordHasher

KEY = b"k" * 32


def test_code_is_six_digits() -> None:
    generated = {codes.new_code() for _ in range(200)}
    assert all(len(code) == 6 and code.isdigit() for code in generated)
    assert len(generated) > 150


def test_code_hash_is_keyed_and_bound_to_account() -> None:
    account, other = uuid.uuid4(), uuid.uuid4()
    stored = codes.code_hash(account, "012345", KEY)
    assert codes.codes_match(stored, account, "012345", KEY)
    assert not codes.codes_match(stored, account, "012346", KEY)
    assert not codes.codes_match(stored, other, "012345", KEY)
    assert not codes.codes_match(stored, account, "012345", b"x" * 32)
    assert b"012345" not in stored


def test_opaque_token() -> None:
    token = codes.new_opaque_token()
    assert codes.looks_like_token(token)
    assert not codes.looks_like_token(token + "x")
    assert not codes.looks_like_token("<script>")
    assert codes.token_hash(token) != codes.token_hash(codes.new_opaque_token())
    assert token.encode() not in codes.token_hash(token)


async def test_password_hash_is_argon2id() -> None:
    hasher = PasswordHasher()
    hashed = await hasher.hash("Пароль-кириллицей-1")
    assert hashed.startswith(f"$argon2id$v=19$m={MEMORY_COST_KIB},t=2,p=1$")
    assert await hasher.verify(hashed, "Пароль-кириллицей-1")
    assert not await hasher.verify(hashed, "Пароль-кириллицей-2")
    assert not await hasher.verify("not-a-hash", "x")
    assert not hasher.needs_rehash(hashed)
    assert hasher.needs_rehash(argon2.PasswordHasher(time_cost=1).hash("x"))
    assert not await hasher.verify(DUMMY_HASH, "")


def test_normalize_email() -> None:
    assert normalize_email("  User.Name@Example.COM ") == "user.name@example.com"
