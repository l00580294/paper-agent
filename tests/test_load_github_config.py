import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "load_github_config.py"


def sample_config():
    return {
        "db_encryption_key": "test-key-that-is-at-least-24-chars",
        "smtp_user": "sender@example.com",
        "smtp_password": "test-app-password",
        "projects": [{
            "name": "Processor Prefetch Research",
            "slug": "processor-prefetch",
            "research_interest": "Hardware prefetching",
            "notification_emails": ["grad@example.com", "prof@example.com"],
            "email_preferences": {
                "grad@example.com": "nightly",
                "prof@example.com": "weekly",
            },
        }],
    }


def test_loader_writes_minimal_private_config_and_safe_defaults(tmp_path):
    env_file = tmp_path / "github-env"
    env = {
        **os.environ,
        "GITHUB_ENV": str(env_file),
        "PAPER_AGENT_PRIVATE_CONFIG_JSON": json.dumps(sample_config()),
    }
    result = subprocess.run(
        [sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True, check=True
    )
    output = env_file.read_text()
    assert "DB_ENCRYPTION_KEY<<" in output
    assert "SMTP_USER<<" in output
    assert "PROJECTS_CONFIG_JSON<<" in output
    assert "LLM_API_BASE<<" in output
    assert "LLM_MODELS<<" in output
    assert "SECRET_KEY<<" in output and "SITE_PASSWORD<<" in output
    assert "test-key-that-is-at-least-24-chars" in output
    assert "test-app-password" in output
    assert "test-key-that-is-at-least-24-chars" not in result.stdout
    assert "test-app-password" not in result.stdout


def test_loader_rejects_short_database_key():
    config = sample_config()
    config["db_encryption_key"] = "short"
    env = {**os.environ, "PAPER_AGENT_PRIVATE_CONFIG_JSON": json.dumps(config)}
    result = subprocess.run([sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True)
    assert result.returncode != 0
    assert "at least 24 characters" in result.stderr


def test_loader_rejects_missing_recipient_preferences():
    config = sample_config()
    config["projects"][0]["notification_emails"] = []
    env = {**os.environ, "PAPER_AGENT_PRIVATE_CONFIG_JSON": json.dumps(config)}
    result = subprocess.run([sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True)
    assert result.returncode != 0
    assert "notification_emails" in result.stderr
