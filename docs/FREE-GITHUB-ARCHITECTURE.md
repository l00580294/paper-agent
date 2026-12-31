# Free GitHub Actions + Pages architecture

This is a web-only deployment. GitHub Actions crawls and analyzes papers, then publishes a
read-only catalogue to GitHub Pages. No email, SMTP, Gmail App Password, or GitHub Issue
notification is configured.

## Cost and limits

- Standard GitHub-hosted Actions runners are free for public repositories.
- GitHub Pages is available for public repositories on GitHub Free.
- GitHub itself does not provide free LLM inference. This deployment uses Groq Free, subject
  to changing model availability and rate limits. No paid fallback or automatic billing is used.
- GitHub schedules are best-effort and may be delayed; schedules in public repositories are
  disabled after 60 days without repository activity.
- Groq's free quota is limited; this is not an unlimited or permanent free-service guarantee.

## Required Actions secrets

Only two repository Actions secrets are required:

| Secret | Purpose |
|---|---|
| `LLM_API_KEY` | Groq Free API credential |
| `PAPER_AGENT_PRIVATE_CONFIG_JSON` | Persistent database encryption key and project research configuration |

See `config/github-private-config.example.json`. The private config contains no email
addresses or SMTP credentials. Back up the database encryption key offline; losing it makes
the encrypted state snapshot unrecoverable. Never commit the completed JSON.

### Configure the two secrets

1. Keep the existing `LLM_API_KEY` secret with your Groq key. Do not paste it into source files.
2. Generate a random database key locally (Python required):
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```
3. Copy `config/github-private-config.example.json` into a local text editor and replace the
   `db_encryption_key` placeholder with the generated value. Keep the project settings as
   desired; leave `notification_emails` empty or omit it.
4. In GitHub, open **Settings → Secrets and variables → Actions → New repository secret**.
   Set the name to `PAPER_AGENT_PRIVATE_CONFIG_JSON` and the value to the entire completed JSON
   document (not just the encryption key).
5. Save it. Do not create Gmail, SMTP, `LLM_API_BASE`, or `LLM_MODELS` secrets; the workflow
   supplies the Groq endpoint/model itself. Existing unused secrets may simply be left in place.

Never send either secret in chat, add them to a commit, or put them in a public issue.

## Groq Free model

The workflow uses `https://api.groq.com/openai/v1` and `openai/gpt-oss-20b`. Groq's current
Free Plan limits table lists this model (10 RPM, 100 RPD, 8K TPM, 200K TPD per organization/model
at the time of this review); exact limits remain account-specific and can change. See
https://console.groq.com/docs/rate-limits and https://console.groq.com/docs/models. Create a key at
https://console.groq.com/keys. Do not upgrade to the paid Developer plan, add a payment method,
or enable automatic billing. A quota failure stops the run; there is no paid fallback.

## State and public-site privacy

The SQLite database is not committed in plaintext. The workflow encrypts the database snapshot
and stores only ciphertext in the `paper-agent-state` branch. Keep an offline copy of the key.

The public exporter publishes paper metadata and abstracts only, and only for project slugs
explicitly listed in the private deployment configuration. Database projects not present in that
allowlist are never exported. External paper/PDF links are restricted to HTTP(S) URLs. It does not
publish email addresses, research-interest text, notes, tags, chat, member data, screening rejection
reasons, or internal crawl logs. Review the exporter before adding fields.

## Activate the pipeline

After merging the workflow PR and saving the two secrets, configure this repository Actions
variable:

| Variable | Value |
|---|---|
| `PAPER_AGENT_ENABLED` | `true` |

The publish job remains disabled until this variable is explicitly set.

Then:
1. Open repository Settings -> Pages.
2. Choose GitHub Actions as the Pages build source.
3. Confirm the repository is public.
4. Enable the pipeline only after reviewing the configuration.

The first run initializes encrypted state, configures the project, crawls papers, exports the
catalogue, persists encrypted state, and deploys Pages. Later runs repeat the crawl and deploy.

## Website and schedule

- Nightly crawl: 02:17 UTC daily (best-effort GitHub schedule).
- The public website is the sole update surface; the catalogue refreshes after each successful run.
- No email is sent. No GitHub Issues are created as notifications.
- The website is read-only and public. Project configuration is managed through the private JSON secret.

## Static-site limitations

GitHub Pages cannot run the original interactive Flask dashboard. This deployment provides a
read-only static catalogue with search and project filtering. Browser editing, notes, chat, and
screening management are not included.

## Validation checklist

- [ ] Configure the two Actions secrets.
- [ ] Enable GitHub Pages with source GitHub Actions.
- [ ] Run the workflow and inspect Actions logs.
- [ ] Confirm the state branch contains only the encrypted database snapshot.
- [ ] Confirm no plaintext database, recipient address, or private note appears in public history.
- [ ] Confirm Pages displays the expected papers and filters.
- [ ] Test recovery with the offline encryption key.
