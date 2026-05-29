"""auth.security 纯函数测试（JWT + 密码哈希）。"""
from __future__ import annotations

from uuid import uuid4

import pytest

from app.modules.auth.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


class TestPasswordHashing:
    def test_hash_and_verify(self):
        hashed = hash_password("mypassword123")
        assert hashed != "mypassword123"
        assert verify_password("mypassword123", hashed)

    def test_wrong_password_fails(self):
        hashed = hash_password("correct")
        assert not verify_password("wrong", hashed)

    def test_different_passwords_produce_different_hashes(self):
        h1 = hash_password("p1")
        h2 = hash_password("p2")
        assert h1 != h2


class TestJWT:
    def test_create_and_decode(self):
        user_id = uuid4()
        token = create_access_token(user_id, "testuser", is_admin=False)
        payload = decode_access_token(token)
        assert payload is not None
        assert payload["sub"] == str(user_id)
        assert payload["username"] == "testuser"
        assert payload["is_admin"] is False

    def test_decode_invalid_token_returns_none(self):
        assert decode_access_token("invalid.token.here") is None

    def test_decode_empty_token_returns_none(self):
        assert decode_access_token("") is None

    def test_admin_flag_preserved(self):
        user_id = uuid4()
        token = create_access_token(user_id, "admin_user", is_admin=True)
        payload = decode_access_token(token)
        assert payload is not None
        assert payload["is_admin"] is True
