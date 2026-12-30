#!/usr/bin/env python3
"""Create/update projects from the private PROJECTS_CONFIG_JSON Actions secret."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import create_app, db, members
from app.models import Project

def load_config():
    raw = os.environ.get("PROJECTS_CONFIG_JSON", "").strip()
    if not raw:
        raise SystemExit("Missing GitHub Actions secret PROJECTS_CONFIG_JSON")
    try:
        projects = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"PROJECTS_CONFIG_JSON is not valid JSON: {exc}")
    if not isinstance(projects, list) or not projects:
        raise SystemExit("PROJECTS_CONFIG_JSON must be a non-empty JSON array")
    for item in projects:
        if not isinstance(item, dict):
            raise SystemExit("Each project entry must be an object")
        for field in ("name", "slug", "research_interest"):
            if not item.get(field):
                raise SystemExit(f"Each project requires {field!r}")
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", item["slug"]):
            raise SystemExit(f"Invalid project slug: {item['slug']!r}")
        recipients = item.get("notification_emails", [])
        if not isinstance(recipients, list) or recipients:
            raise SystemExit(f"{item['slug']}: email is disabled; notification_emails must be omitted or empty")
        if int(item.get("crawl_hour", 2)) not in range(24):
            raise SystemExit(f"{item['slug']}: crawl_hour must be 0..23")
    return projects

def main():
    configs = load_config()
    app = create_app()
    with app.app_context():
        for cfg in configs:
            project = Project.query.filter_by(slug=cfg["slug"]).first()
            if project is None:
                project = Project(name=cfg["name"], slug=cfg["slug"])
                db.session.add(project)
            project.name = cfg["name"]
            project.research_interest = cfg["research_interest"]
            project.notification_emails = ""
            project.crawl_hour = int(cfg.get("crawl_hour", 2))
            project.use_biorxiv = bool(cfg.get("use_biorxiv", False))
            project.per_person = bool(cfg.get("per_person", False))
            keywords = cfg.get("saved_keywords")
            project.saved_keywords = json.dumps(keywords) if keywords else None
            db.session.flush()
            # Web-only deployment: do not create recipient/member records.
            project.email_prefs = "{}"
        db.session.commit()
    print(f"Configured {len(configs)} project(s). Recipient addresses remain in encrypted state.")

if __name__ == "__main__":
    main()
