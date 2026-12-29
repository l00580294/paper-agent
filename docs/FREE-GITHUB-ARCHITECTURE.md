# Free GitHub Actions + Pages architecture

This replaces the always-on host/Oracle deployment. It uses a public repository, GitHub-hosted
standard runners, GitHub Pages, an encrypted state branch, and Gmail SMTP.

## What is free, and what is not

- Standard GitHub-hosted Actions runners are free for public repositories.
- GitHub Pages is available for public repositories on GitHub Free.
- GitHub itself does not provide free LLM inference. The current Paper Agent requires an
  OpenAI-compatible LLM endpoint and model. A provider's free tier may be used if its current
  terms and limits are acceptable; otherwise inference can cost money or must run on hardware
  you already own. Never assume the inference endpoint is free.
- Gmail SMTP is subject to Google's sending limits and abuse controls.
- GitHub schedule events are best-effort, may be delayed, and public-repository schedules are
  disabled after 60 days without repository activity. Keep the repository active and inspect
  Actions failures.

## Privacy and state design

The source repository and Pages site are public. The SQLite database is **not** committed in
plaintext. The workflow checkpoints SQLite WAL, verifies database integrity, gzip-compresses the
snapshot, then encrypts it with OpenSSL AES-256-CBC/PBKDF2 and encrypt-then-MAC authentication
(HMAC-SHA256). The HMAC key is derived independently from the AES key using domain separation.
The MAC is verified before decryption. Only ciphertext is stored in the paper-agent-state branch.
The encryption passphrase is the DB_ENCRYPTION_KEY Actions secret. Snapshots above 95 MiB are
rejected before GitHub's 100 MB per-file limit.

The public exporter uses an explicit allowlist. It publishes paper metadata and abstracts only;
it does not publish email addresses, research-interest text, notes, tags, chat, member data,
screening rejection reasons, or internal crawl logs. Review the exporter before adding fields.

The state branch is force-updated after each successful run and contains only the latest encrypted
snapshot. This limits normal Git history growth but is not an independent backup. Export/decrypt a
copy periodically and test recovery.

## Required GitHub Actions secrets

In repository Settings -> Secrets and variables -> Actions -> New repository secret, configure:

| Secret | Purpose |
|---|---|
| DB_ENCRYPTION_KEY | Long random passphrase for SQLite encryption |
| PAPER_AGENT_SECRET_KEY | Flask secret key |
| PAPER_AGENT_SITE_PASSWORD | Required by app factory; not a public-site login |
| PROJECTS_CONFIG_JSON | Private project config including recipient addresses |
| LLM_API_BASE | OpenAI-compatible API base URL |
| LLM_API_KEY | LLM provider credential |
| LLM_MODELS | Comma-separated model names |
| SMTP_USER | Gmail sender address |
| SMTP_PASSWORD | Google App Password, not normal Gmail password |
| SCHOLAR_API_KEY | Optional Semantic Scholar key |

Use a long, unique DB_ENCRYPTION_KEY and keep an offline copy. If lost, the database cannot
be recovered. Never paste secrets into issues, PRs, source files, or chat.

PROJECTS_CONFIG_JSON should follow config/projects.example.json. Replace example email
addresses with real recipients. The example assigns nightly to the graduate reader and
weekly to the professor. The project is crawled nightly; the existing weekly mail logic sends
the digest on Monday after that night's crawl.

## Cloud LLM provider: Groq Free

The initial recommended provider is Groq's Free API plan. The application already accepts an
OpenAI-compatible endpoint, so no provider-specific SDK or application-code fork is required.

Create an account and API key from https://console.groq.com/keys. Do not enable a paid Developer
plan or add a payment method for this free-only deployment.

Configure these repository Actions secrets:

| Secret | Value |
|---|---|
| LLM_API_BASE | https://api.groq.com/openai/v1 |
| LLM_API_KEY | Your Groq API key |
| LLM_MODELS | openai/gpt-oss-20b |

The model ID is listed in Groq's model documentation. Groq's OpenAI-compatible base URL is
documented at https://console.groq.com/docs/openai. If the selected model is not available to
your account's Free plan, use a model explicitly shown as available in the Groq console and
update LLM_MODELS accordingly.

Free-plan quotas are model- and organization-specific and can change. Check the Free Plan
Limits selector and your account's Limits page before activation; do not copy Developer-plan
limits into a Free-plan capacity estimate. Groq returns HTTP 429 when a rate limit is exceeded.
The nightly job must treat exhausted quota as a failed/incomplete crawl, preserve the previous
encrypted database snapshot, and avoid sending a misleading digest. Do not automatically fall
back to a paid model or enable billing.

This is a best-effort free inference service, not a contractual production SLA. If the daily
paper volume exceeds the account's free quota, reduce the number of LLM calls by filtering
and deduplicating papers before model inference, or allow the run to defer to the next quota
window. Never create multiple accounts to bypass provider limits.

## Gmail SMTP

1. Enable 2-Step Verification on the Gmail account.
2. Create an App Password at https://myaccount.google.com/apppasswords.
3. Put the 16-character App Password in SMTP_PASSWORD.
4. The workflow uses smtp.gmail.com:465 with implicit TLS.

Google may not offer App Passwords for some managed, security-key-only, or Advanced Protection
accounts. Do not use the normal Gmail password.

## Enable GitHub Pages and activate the pipeline

After merging the workflow PR, configure the secrets above and then add this repository Actions variable:

| Variable | Value |
|---|---|
| PAPER_AGENT_ENABLED | true |

The publish job remains disabled until this variable is explicitly set to true. This prevents a merge or scheduled event from trying to run before secrets and Pages are ready.

Then:

1. Open repository Settings -> Pages.
2. Under Build and deployment, choose GitHub Actions as the source.
3. Confirm the repository is public.
4. Open Actions -> Free Paper Agent -> Run workflow for the first manual run.

The first run initializes the encrypted state branch and configures projects from
PROJECTS_CONFIG_JSON. Subsequent scheduled runs restore encrypted SQLite, crawl, send email,
export the public catalogue, create a GitHub issue when new papers were found, persist encrypted
state, and deploy Pages.

## GitHub notifications

When the crawl finds papers in the digest window, the workflow creates a dated public GitHub
issue with the digest. GitHub sends notifications to users subscribed to issue notifications
for the repository. This does not guarantee every repository watcher receives an email; users
must configure their GitHub notification preferences and watch/subscription settings.

## Schedule and retention

- Nightly crawl: 02:17 UTC daily.
- Weekly professor digest: Monday, after that night's crawl, using existing per-address
  weekly preference and weekly_sent_at de-duplication.
- Public digest issue: only when new papers are detected in the 30-hour window.
- Scheduled workflows run only from the default branch and may be delayed. In public
  repositories, schedules are disabled after 60 days without repository activity.

## Important limits

This removes the paid always-on server; it does not make third-party LLM inference free.
The LLM endpoint is mandatory in the current code. Before enabling the schedule, choose a
provider with a genuinely free tier or an endpoint running on hardware you already own, and
validate rate limits, privacy terms, latency and token budget. Crawl token consumption depends
on project size.

The original interactive Flask dashboard cannot run on GitHub Pages. This version provides a
read-only static catalogue. Project setup and edits are controlled through the private
PROJECTS_CONFIG_JSON secret. Browser-based editing, notes, chat and screening management
are not part of this static site.

## Manual validation checklist

- [ ] Configure all required Actions secrets.
- [ ] Enable GitHub Pages with source GitHub Actions.
- [ ] Run workflow manually and inspect Actions logs.
- [ ] Confirm encrypted state branch contains only state/paper-agent.db.enc.
- [ ] Confirm no plaintext DB, recipient address or private note appears in public history.
- [ ] Confirm Gmail receives a test message.
- [ ] Confirm graduate addresses receive nightly mail and professor addresses receive Monday mail.
- [ ] Confirm Pages contains only approved public paper fields.
- [ ] Confirm a GitHub issue is created only when the digest contains new papers.
- [ ] Test recovery by decrypting a copy of the state snapshot with the offline key.
