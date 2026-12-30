import smtplib

import pytest


def test_web_only_mode_never_attempts_email(monkeypatch):
    monkeypatch.setenv("PAPER_AGENT_WEB_ONLY", "1")
    monkeypatch.setenv("NOTIFIER_TYPE", "email")
    monkeypatch.setenv("NOTIFY_EMAILS", "person@example.com")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "465")
    monkeypatch.setenv("SMTP_USER", "sender@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "test-password")

    def unexpected_send(*args, **kwargs):
        pytest.fail("SMTP must never be invoked in web-only mode")

    monkeypatch.setattr(smtplib, "SMTP_SSL", unexpected_send)
    monkeypatch.setattr(smtplib, "SMTP", unexpected_send)

    from app.crawl import send_notification

    assert send_notification("subject", "body", project_emails="person@example.com") is False
