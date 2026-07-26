"""Unit tests for auth helpers and webhook HMAC."""

import hashlib
import hmac

import pytest

from app.core.security import verify_webhook_signature


def test_verify_webhook_signature_accepts_valid_hmac():
    secret = "dev-webhook-secret"
    body = b'{"job_id":"abc","status":"succeeded"}'
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert verify_webhook_signature(body, signature, secret) is True
    assert verify_webhook_signature(body, f"sha256={signature}", secret) is True


def test_verify_webhook_signature_rejects_tampered_payload():
    secret = "dev-webhook-secret"
    body = b'{"ok":true}'
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert verify_webhook_signature(b'{"ok":false}', signature, secret) is False


def test_verify_webhook_signature_rejects_wrong_secret():
    body = b"payload"
    signature = hmac.new(b"a", body, hashlib.sha256).hexdigest()
    assert verify_webhook_signature(body, signature, "b") is False
