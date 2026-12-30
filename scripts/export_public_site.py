#!/usr/bin/env python3
"""Export a privacy-filtered static paper catalogue for GitHub Pages."""
import html, json, os, re, shutil, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import create_app
from app.models import Project, ProjectPaper

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site"


def configured_public_slugs():
    """Fail closed: only projects explicitly present in the private deployment config are public."""
    raw = os.environ.get("PROJECTS_CONFIG_JSON", "").strip()
    if not raw:
        raise SystemExit("PROJECTS_CONFIG_JSON is required; refusing to export every database project")
    try:
        configs = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"PROJECTS_CONFIG_JSON is invalid: {exc}") from exc
    if not isinstance(configs, list) or not configs:
        raise SystemExit("PROJECTS_CONFIG_JSON must be a non-empty array")
    slugs = set()
    for item in configs:
        slug = item.get("slug") if isinstance(item, dict) else None
        if not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
            raise SystemExit("Every configured public project must have a valid slug")
        slugs.add(slug)
    return slugs


def public_http_url(value):
    """Only expose navigable HTTP(S) links; reject javascript:, data:, and malformed URLs."""
    if not isinstance(value, str) or not value.strip():
        return ""
    value = value.strip()
    try:
        parsed = urlsplit(value)
    except ValueError:
        return ""
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return ""
    return value


def main():
    app = create_app()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    hours = int(os.environ.get("PUBLIC_DIGEST_HOURS", "30"))
    cutoff = now - timedelta(hours=hours)
    public_slugs = configured_public_slugs()
    with app.app_context():
        projects = (Project.query.filter(Project.trashed_at.is_(None), Project.slug.in_(public_slugs))
                    .order_by(Project.name).all())
        rows, digest = [], []
        for project in projects:
            links = (ProjectPaper.query.filter_by(project_id=project.id)
                     .filter(ProjectPaper.trashed_at.is_(None))
                     .order_by(ProjectPaper.added_at.desc()).all())
            for link in links:
                paper = link.paper
                if paper is None:
                    continue
                row = {
                    "project": project.name, "project_slug": project.slug,
                    "title": paper.title or "", "authors": paper.authors_list,
                    "year": paper.year or (paper.published_date.year if paper.published_date else None),
                    "abstract": paper.abstract or "", "url": public_http_url(paper.landing_url),
                    "pdf_url": public_http_url(paper.pdf_link),
                    "venue": paper.venue or paper.scholar_venue or paper.journal_ref or "",
                    "citations": paper.citation_count or 0,
                    "arxiv_id": paper.arxiv_id if paper.is_arxiv else "",
                    "added_at": link.added_at.isoformat() + "Z" if link.added_at else "",
                }
                rows.append(row)
                if link.added_at and link.added_at >= cutoff and link.origin == "crawl":
                    digest.append(row)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    (OUT / "papers.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "digest_count.txt").write_text(str(len(digest)), encoding="utf-8")
    digest_lines = [f"# Paper Agent — new papers ({now:%Y-%m-%d} UTC)", "",
                    f"{len(digest)} paper(s) added in the last {hours} hours.", ""]
    for p in digest:
        digest_lines += [f"## [{p['title']}]({p['url']})", f"- Project: {p['project']}",
                         f"- Authors: {', '.join(p['authors'][:8])}", f"- Year: {p['year'] or 'unknown'}",
                         f"- Venue: {p['venue'] or 'not yet known'}", f"- Citations: {p['citations']}", "",
                         p["abstract"][:1200], ""]
    (OUT / "digest.md").write_text("\n".join(digest_lines), encoding="utf-8")
    projects_public = sorted({(project.slug, project.name) for project in projects})
    options = "".join('<option value="' + html.escape(s, quote=True) + '">' + html.escape(n) + '</option>'
                      for s, n in projects_public)
    page = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Processor Prefetch Research — Paper Agent</title>
<meta name="description" content="Curated papers on processor prefetching and memory systems.">
<style>
:root{color-scheme:light dark;font:16px/1.55 system-ui,sans-serif}body{max-width:1050px;margin:2rem auto;padding:0 1rem}
header{margin-bottom:2rem}h1{line-height:1.15}.muted{opacity:.7}.controls{display:flex;gap:.7rem;flex-wrap:wrap;margin:1.2rem 0}
input,select{font:inherit;padding:.65rem;border:1px solid #888;border-radius:8px;min-width:220px}
article{border:1px solid #8886;border-radius:12px;padding:1rem;margin:1rem 0}article h2{font-size:1.12rem;margin:.1rem 0 .4rem}
.meta{font-size:.9rem;opacity:.75}.abstract{white-space:pre-wrap}a{overflow-wrap:anywhere}
</style></head><body><header><h1>Processor Prefetch Research</h1>
<p class="muted">Curated papers on data, instruction, software prefetching, address translation and memory systems.</p>
<div class="controls"><input id="q" type="search" placeholder="Search title, authors, abstract…">
<select id="project"><option value="">All projects</option>__PROJECT_OPTIONS__</select></div>
<p id="count" class="muted">Loading papers…</p></header><main id="papers"></main><script src="app.js"></script></body></html>"""
    (OUT / "index.html").write_text(page.replace("__PROJECT_OPTIONS__", options), encoding="utf-8")
    app_js = r"""
(async function(){const data=await fetch('papers.json').then(r=>r.json());const q=document.querySelector('#q'),sel=document.querySelector('#project'),list=document.querySelector('#papers'),count=document.querySelector('#count');const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));function render(){const term=q.value.toLowerCase(),project=sel.value;const filtered=data.filter(p=>(!project||p.project_slug===project)&&(!term||[p.title,p.abstract,p.project,...p.authors].join(' ').toLowerCase().includes(term)));count.textContent=filtered.length+' of '+data.length+' papers';list.innerHTML=filtered.map(p=>'<article><h2><a rel="noopener" target="_blank" href="'+esc(p.url)+'">'+esc(p.title)+'</a></h2><div class="meta">'+esc(p.project)+' · '+esc(p.year||'Year unknown')+' · '+esc(p.venue||'Venue unknown')+' · '+esc(p.citations)+' citations</div><p>'+esc(p.authors.join(', '))+'</p><p class="abstract">'+esc(p.abstract)+'</p>'+(p.pdf_url?'<a rel="noopener" target="_blank" href="'+esc(p.pdf_url)+'">PDF</a>':'')+'</article>').join('')||'<p>No matching papers.</p>'}q.addEventListener('input',render);sel.addEventListener('change',render);const path=location.pathname.match(/\/projects\/([^/]+)/);if(path)sel.value=decodeURIComponent(path[1]);render()})().catch(e=>{document.querySelector('#count').textContent='Could not load catalogue: '+e});
"""
    (OUT / "app.js").write_text(app_js, encoding="utf-8")
    projects_dir = OUT / "projects"
    if projects_dir.exists():
        shutil.rmtree(projects_dir)
    for slug, _name in projects_public:
        target = projects_dir / slug
        target.mkdir(parents=True, exist_ok=True)
        for filename in ("index.html", "app.js", "papers.json"):
            shutil.copyfile(OUT / filename, target / filename)
    print(f"Exported {len(rows)} paper record(s), {len(digest)} new in digest.")
if __name__ == "__main__":
    main()
