import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("export_public_site", ROOT / "scripts" / "export_public_site.py")
exporter = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(exporter)


def test_export_requires_explicit_public_project_allowlist(monkeypatch):
    monkeypatch.delenv("PROJECTS_CONFIG_JSON", raising=False)
    try:
        exporter.configured_public_slugs()
    except SystemExit as exc:
        assert "refusing to export every database project" in str(exc)
    else:
        raise AssertionError("export must fail closed without a public project allowlist")


def test_export_only_allows_configured_project_slugs(monkeypatch):
    monkeypatch.setenv("PROJECTS_CONFIG_JSON", json.dumps([
        {"slug": "processor-prefetch"}, {"slug": "tlb-prefetch"}
    ]))
    assert exporter.configured_public_slugs() == {"processor-prefetch", "tlb-prefetch"}


def test_export_rejects_invalid_project_slug(monkeypatch):
    monkeypatch.setenv("PROJECTS_CONFIG_JSON", json.dumps([{"slug": "../private"}]))
    try:
        exporter.configured_public_slugs()
    except SystemExit as exc:
        assert "valid slug" in str(exc)
    else:
        raise AssertionError("invalid slug must be rejected")


def test_export_allows_only_http_and_https_urls():
    assert exporter.public_http_url("https://arxiv.org/abs/1234.56789") == "https://arxiv.org/abs/1234.56789"
    assert exporter.public_http_url("http://example.org/paper") == "http://example.org/paper"
    assert exporter.public_http_url("javascript:alert(1)") == ""
    assert exporter.public_http_url("data:text/html,hello") == ""
    assert exporter.public_http_url("//evil.example/path") == ""
    assert exporter.public_http_url(None) == ""


def test_export_rejects_malformed_url():
    assert exporter.public_http_url("http://[invalid") == ""
