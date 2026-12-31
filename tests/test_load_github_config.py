import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "load_github_config.py"


def sample_config():
    return {
        "db_encryption_key": "test-key-that-is-at-least-24-chars",
        "projects": [{
            "name": "Processor Prefetch Research",
            "slug": "processor-prefetch",
            "research_interest": "Hardware prefetching",
            "notification_emails": [],
        }],
    }


def test_loader_accepts_web_only_config_without_smtp(tmp_path):
    env_file = tmp_path / "github-env"
    env = {**os.environ, "GITHUB_ENV": str(env_file),
           "PAPER_AGENT_PRIVATE_CONFIG_JSON": json.dumps(sample_config())}
    result = subprocess.run([sys.executable, str(SCRIPT)], env=env, capture_output=True,
                            text=True, check=True)
    output = env_file.read_text()
    assert "DB_ENCRYPTION_KEY<<" in output
    assert "PROJECTS_CONFIG_JSON<<" in output
    assert "LLM_API_BASE<<" in output and "LLM_MODELS<<" in output
    assert "SECRET_KEY<<" in output and "SITE_PASSWORD<<" in output
    assert "SMTP_USER" not in output and "SMTP_PASSWORD" not in output
    assert "test-key-that-is-at-least-24-chars" in output
    assert "test-key-that-is-at-least-24-chars" not in result.stdout


def test_loader_rejects_short_database_key():
    config = sample_config()
    config["db_encryption_key"] = "short"
    env = {**os.environ, "PAPER_AGENT_PRIVATE_CONFIG_JSON": json.dumps(config)}
    result = subprocess.run([sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True)
    assert result.returncode != 0 and "at least 24 characters" in result.stderr


def test_loader_rejects_email_recipients_when_web_only():
    config = sample_config()
    config["projects"][0]["notification_emails"] = ["person@example.com"]
    env = {**os.environ, "PAPER_AGENT_PRIVATE_CONFIG_JSON": json.dumps(config)}
    result = subprocess.run([sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True)
    assert result.returncode != 0 and "email is disabled" in result.stderr


def test_workflow_exports_llm_api_key_for_crawl_steps():
    workflow = (ROOT / ".github" / "workflows" / "free-paper-agent.yml").read_text()
    assert 'LLM_API_KEY: ${{ secrets.LLM_API_KEY }}' in workflow
    assert 'echo "LLM_API_KEY=$LLM_API_KEY"' in workflow


def test_state_restore_only_treats_missing_branch_as_first_run():
    workflow = (ROOT / ".github" / "workflows" / "free-paper-agent.yml").read_text()
    assert "git ls-remote --exit-code --heads origin paper-agent-state" in workflow
    assert 'if [ "$status" -eq 2 ]; then' in workflow
    assert 'exit "$status"' in workflow


def test_manual_dispatch_on_feature_branch_runs_tests_not_publish():
    workflow = (ROOT / ".github" / "workflows" / "free-paper-agent.yml").read_text()
    assert "github.event_name == 'workflow_dispatch' && github.ref != 'refs/heads/main'" in workflow
    assert "github.event_name != 'pull_request' && github.ref == 'refs/heads/main'" in workflow


def test_publish_does_not_export_unused_github_token():
    workflow = (ROOT / ".github" / "workflows" / "free-paper-agent.yml").read_text()
    assert "GITHUB_TOKEN: ${{ github.token }}" not in workflow
    assert 'echo "GITHUB_TOKEN=$GITHUB_TOKEN"' not in workflow
    assert "pull-requests: read" not in workflow


def test_write_permissions_are_scoped_to_publish_job():
    workflow = (ROOT / ".github" / "workflows" / "free-paper-agent.yml").read_text()
    assert re.search(r"(?m)^permissions:\n  contents: read\n\njobs:", workflow)
    assert re.search(
        r"(?m)^  test:\n    permissions:\n      contents: read\n.*?"
        r"^  publish:\n    permissions:\n      contents: write\n"
        r"      pages: write\n      id-token: write",
        workflow,
        re.DOTALL,
    )


def test_pr_checks_cancel_stale_runs_but_production_does_not():
    workflow = (ROOT / ".github" / "workflows" / "free-paper-agent.yml").read_text()
    assert "group: paper-agent-${{ github.ref }}" in workflow
    assert "cancel-in-progress: ${{ github.event_name == 'pull_request' }}" in workflow


def test_ci_does_not_upgrade_pip_unnecessarily():
    workflow = (ROOT / ".github" / "workflows" / "free-paper-agent.yml").read_text()
    assert "pip install --upgrade pip" not in workflow


def test_pr_test_job_has_runtime_timeout():
    workflow = (ROOT / ".github" / "workflows" / "free-paper-agent.yml").read_text()
    assert "  test:\n    permissions:\n      contents: read\n    if:" in workflow
    assert "    timeout-minutes: 15" in workflow
