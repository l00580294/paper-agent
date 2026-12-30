#!/usr/bin/env python3
"""Load the single private deployment config into the GitHub Actions environment.

PAPER_AGENT_PRIVATE_CONFIG_JSON is a GitHub Actions secret with this shape:
{
  "db_encryption_key": "...",
  "smtp_user": "...",
  "smtp_password": "...",
  "projects": [ ... same objects as config/projects.example.json ... ]
}
No secret values are printed to the log.
"""
import json
import os
import secrets
import sys


def _write_env(path: str, name: str, value: str) -> None:
    # GitHub's multiline env-file syntax; use a random delimiter to avoid collisions.
    delimiter = "PAPER_AGENT_" + secrets.token_hex(16)
    while delimiter in value:
        delimiter = "PAPER_AGENT_" + secrets.token_hex(16)
    with open(path, "a", encoding="utf-8") as stream:
        stream.write(f"{name}<<{delimiter}\n{value}\n{delimiter}\n")


def load_config(raw: str) -> dict:
    try:
        config = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"PAPER_AGENT_PRIVATE_CONFIG_JSON is invalid JSON: {exc}") from exc
    if not isinstance(config, dict):
        raise ValueError("Private config must be a JSON object")
    key = config.get("db_encryption_key")
    if not isinstance(key, str) or len(key) < 24:
        raise ValueError("db_encryption_key must be a string of at least 24 characters")
    for field in ("smtp_user", "smtp_password"):
        if not isinstance(config.get(field), str) or not config[field].strip():
            raise ValueError(f"{field} is required")
    projects = config.get("projects")
    if not isinstance(projects, list) or not projects:
        raise ValueError("projects must be a non-empty array")
    for index, project in enumerate(projects):
        if not isinstance(project, dict):
            raise ValueError(f"projects[{index}] must be an object")
        for field in ("name", "slug", "research_interest", "notification_emails"):
            if not project.get(field):
                raise ValueError(f"projects[{index}].{field} is required")
        if not isinstance(project["notification_emails"], list) or not project["notification_emails"]:
            raise ValueError(f"projects[{index}].notification_emails must be a non-empty array")
        prefs = project.get("email_preferences", {})
        if not isinstance(prefs, dict) or any(v not in ("nightly", "weekly", "off") for v in prefs.values()):
            raise ValueError(f"projects[{index}].email_preferences values must be nightly, weekly, or off")
    return config


def main() -> int:
    raw = os.environ.get("PAPER_AGENT_PRIVATE_CONFIG_JSON", "")
    if not raw:
        raise SystemExit("Missing PAPER_AGENT_PRIVATE_CONFIG_JSON Actions secret")
    config = load_config(raw)
    env_file = os.environ.get("GITHUB_ENV")
    if not env_file:
        raise SystemExit("GITHUB_ENV is not set; this loader is intended for GitHub Actions")
    values = {
        "DB_ENCRYPTION_KEY": config["db_encryption_key"],
        "SMTP_USER": config["smtp_user"].strip(),
        "SMTP_PASSWORD": config["smtp_password"],
        "PROJECTS_CONFIG_JSON": json.dumps(config["projects"], ensure_ascii=False),
        # Flask is used as an application/service container by the crawler, not exposed as a web server.
        # These ephemeral values satisfy the legacy app factory and are intentionally not persisted.
        "SECRET_KEY": secrets.token_urlsafe(48),
        "SITE_PASSWORD": secrets.token_urlsafe(32),
        "LLM_API_BASE": "https://api.groq.com/openai/v1",
        "LLM_MODELS": "openai/gpt-oss-20b",
        "SMTP_HOST": "smtp.gmail.com",
        "SMTP_PORT": "465",
        "NOTIFIER_TYPE": "email",
    }
    for name, value in values.items():
        _write_env(env_file, name, value)
    print("Private deployment configuration validated and loaded (secret values redacted).")


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ValueError as exc:
        raise SystemExit(str(exc))
