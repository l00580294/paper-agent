# Free GitHub Actions + Pages architecture

This replaces the always-on host/Oracle deployment. It uses a public repository, GitHub-hosted
standard runners, GitHub Pages, an encrypted state branch, and Gmail SMTP.

## What is free, and what is not

- Standard GitHub-hosted Actions runners are free for public repositories.
- GitHub Pages is available for public repositories on GitHub Free.
- GitHub itself does not provide free LLM inference. This deployment uses Groq Free, subject
  to its changing model availability and rate limits. No paid fallback or automatic billing is used.
- Gmail SMTP is subject to Google's sending limits and abuse controls.
- GitHub schedule events are best-effort, may be delayed, and public-repository schedules are
  disabled after 60 days without repository activity. Keep the repository active and inspect
  Actions failures.

## Minimal GitHub Actions secrets

The workflow now needs only **two repository Actions secrets**:

| Secret | Purpose |
|---|---|
| `LLM_API_KEY` | Groq Free API credential |
| `PAPER_AGENT_PRIVATE_CONFIG_JSON` | One private JSON object containing the database key, Gmail credentials, and project/recipient configuration |

The private config schema is illustrated in `config/github-private-config.example.json`.
Create one long random database key (at least 24 characters), then keep an offline backup.
For example, generate it locally with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Replace the example sender, Google App Password, and recipient email addresses in the JSON
before saving the whole object as the `PAPER_AGENT_PRIVATE_CONFIG_JSON` secret. Do not commit
your completed private JSON file. The database key is durable across runs because it is stored
inside this secret; the workflow never generates a new encryption key on each run.

The loader creates ephemeral Flask `SECRET_KEY` and `SITE_PASSWORD` values at runtime. They
are not persisted because the Flask app is used only as a crawler/service container; GitHub
Pages serves the exported static files and does not run Flask sessions or login.

## Groq Free model configuration

The workflow uses the OpenAI-compatible Groq endpoint and the initial model candidate:

- API base: `https://api.groq.com/openai/v1`
- Model: `openai/gpt-oss-20b`

Create the key at https://console.groq.com/keys. Do not enable a paid Developer plan, add a
payment method, or enable automatic billing. If this model is not available on the account's
Free plan, update the default model in `scripts/load_github_config.py` to one explicitly
available in the Groq console.

Free-plan quotas are model- and organization-specific and can change. Check the Free Plan
Limits selector and your account's Limits page before activation. A 429/quota failure must stop
the run rather than silently switch to a paid model. No paid fallback is configured.

## State privacy

The source repository and Pages site are public. The SQLite database is **not** committed in
plaintext. The workflow checkpoints SQLite WAL, verifies database integrity, gzip-compresses the
snapshot, then encrypts it with OpenSSL AES-256-CBC/PBKDF2 and encrypt-then-MAC authentication
(HMAC-SHA256). The HMAC key is derived independently from the AES key using domain separation.
The MAC is verified before decryption. Only ciphertext is stored in the `paper-agent-state`
branch. Snapshots above 95 MiB are rejected before GitHub's 100 MB per-file limit.

The public exporter uses an explicit allowlist. It publishes paper metadata and abstracts only;
it does not publish email addresses, research-interest text, notes, tags, chat, member data,
screening rejection reasons, or internal crawl logs. Review the exporter before adding fields.

The state branch is force-updated after each successful run and contains only the latest encrypted
snapshot. This limits normal Git history growth but is not an independent backup. Keep an offline
copy of the database key and test recovery periodically.

## Gmail SMTP

The private JSON config contains the sender Gmail address and Google App Password. Create the
App Password at https://myaccount.google.com/apppasswords after enabling 2-Step Verification.
Use the App Password, not the normal Gmail password. Google may not offer App Passwords for
some managed, security-key-only, or Advanced Protection accounts.

## Enable GitHub Pages and activate the pipeline

After merging the workflow PR and saving the two secrets, configure this repository Actions
variable:

| Variable | Value |
|---|---|
| `PAPER_AGENT_ENABLED` | `true` |

The publish job remains disabled until this variable is explicitly set to true. This prevents a
merge or scheduled event from trying to run before configuration and Pages are ready.

Then:
1. Open repository Settings -> Pages.
2. Under Build and deployment, choose GitHub Actions as the source.
3. Confirm the repository is public.
4. Open Actions -> Free Paper Agent -> Run workflow for the first manual run.

The first run initializes the encrypted state branch and configures projects from the private
JSON secret. Subsequent runs restore encrypted SQLite, crawl, send email, export the public
catalogue, create a GitHub issue when new papers are found, persist encrypted state, and deploy
Pages.

## Notifications and schedule

- Graduate reader: Nightly email.
- Professor: Weekly email on Monday, after that night's crawl.
- GitHub notification: a dated public issue is created when new papers are found. Users must
  subscribe to issue notifications; repository watching alone does not guarantee email.
- Nightly crawl: 02:17 UTC daily.
- Public digest issue: only when new papers are detected in the 30-hour window.
- Scheduled workflows are best-effort and may be delayed. In public repositories, schedules
  are disabled after 60 days without repository activity.

## Static-site limitations

The original interactive Flask dashboard cannot run on GitHub Pages. This version provides a
read-only static catalogue. Project setup, recipient changes, and notification preferences are
managed through the private JSON secret. Browser-based editing, notes, chat, and screening
management are not part of this static site.

## Manual validation checklist

- [ ] Configure the two Actions secrets.
- [ ] Enable GitHub Pages with source GitHub Actions.
- [ ] Run the workflow manually and inspect Actions logs.
- [ ] Confirm encrypted state branch contains only `state/paper-agent.db.enc`.
- [ ] Confirm no plaintext DB, recipient address, or private note appears in public history.
- [ ] Confirm Gmail receives a test message.
- [ ] Confirm graduate addresses receive nightly mail and professor addresses receive Monday mail.
- [ ] Confirm Pages contains only approved public paper fields.
- [ ] Confirm a GitHub issue is created only when the digest contains new papers.
- [ ] Test recovery by decrypting a copy of the state snapshot with the offline key.
