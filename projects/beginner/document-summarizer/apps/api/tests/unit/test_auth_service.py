"""Unit tests for auth_service — no DB, no I/O."""

from __future__ import annotations

import time
import uuid

import pytest

from doc_summarizer.services.auth_service import (
    decode_token,
    hash_password,
    issue_access_token,
    issue_refresh_token,
    verify_password,
)


@pytest.mark.unit
class TestPasswordHashing:
    def test_hash_is_not_plaintext(self):
        assert hash_password("hunter2") != "hunter2"

    def test_verify_correct_password(self):
        h = hash_password("correct-horse-battery-staple")
        assert verify_password("correct-horse-battery-staple", h) is True

    def test_verify_wrong_password(self):
        h = hash_password("correct-horse-battery-staple")
        assert verify_password("wrong-password", h) is False

    def test_same_plain_produces_different_hashes(self):
        # bcrypt uses a random salt each time
        h1 = hash_password("same-secret")
        h2 = hash_password("same-secret")
        assert h1 != h2

    def test_hash_is_bcrypt_prefix(self):
        h = hash_password("anything")
        assert h.startswith("$2b$") or h.startswith("$2a$")


@pytest.mark.unit
class TestJWTTokens:
    def test_access_token_roundtrip(self):
        uid = uuid.uuid4()
        token = issue_access_token(uid)
        payload = decode_token(token, expected_type="access")
        assert payload["sub"] == str(uid)
        assert payload["type"] == "access"

    def test_refresh_token_roundtrip(self):
        uid = uuid.uuid4()
        token = issue_refresh_token(uid)
        payload = decode_token(token, expected_type="refresh")
        assert payload["sub"] == str(uid)
        assert payload["type"] == "refresh"

    def test_wrong_type_raises(self):
        uid = uuid.uuid4()
        access_token = issue_access_token(uid)
        with pytest.raises(ValueError, match="expected refresh"):
            decode_token(access_token, expected_type="refresh")

    def test_refresh_used_as_access_raises(self):
        uid = uuid.uuid4()
        refresh_token = issue_refresh_token(uid)
        with pytest.raises(ValueError, match="expected access"):
            decode_token(refresh_token, expected_type="access")

    def test_tampered_token_raises(self):
        uid = uuid.uuid4()
        token = issue_access_token(uid) + "TAMPERED"
        with pytest.raises(ValueError):
            decode_token(token, expected_type="access")

    def test_tokens_have_unique_jti(self):
        uid = uuid.uuid4()
        t1 = issue_access_token(uid)
        t2 = issue_access_token(uid)
        p1 = decode_token(t1, expected_type="access")
        p2 = decode_token(t2, expected_type="access")
        assert p1["jti"] != p2["jti"]

    def test_access_token_has_iat_and_exp(self):
        uid = uuid.uuid4()
        token = issue_access_token(uid)
        payload = decode_token(token, expected_type="access")
        now = int(time.time())
        assert payload["iat"] <= now
        assert payload["exp"] > now

    def test_refresh_expires_later_than_access(self):
        uid = uuid.uuid4()
        access = decode_token(issue_access_token(uid), expected_type="access")
        refresh = decode_token(issue_refresh_token(uid), expected_type="refresh")
        assert refresh["exp"] > access["exp"]
