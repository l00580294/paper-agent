# Oracle Cloud ARM64 + GitHub Actions deployment

This guide is the deployment companion for the Oracle A1 ARM64 profile. It does not
create an Oracle account or provision cloud resources automatically; those steps require
the account owner's console, identity verification, and acceptance of Oracle's terms.

## Target architecture

- Oracle OCI Ampere A1 VM, Ubuntu ARM64, within the tenancy's Always Free quota.
- Docker Compose runs one Gunicorn worker with four threads.
- Application state lives under a persistent local filesystem at \`/opt/paper-agent/data\`.
- Backup snapshots live on a separately mounted block volume at
  \`/mnt/paper-agent-backups\`.
- The app binds to loopback port 5000. Use a VPN or TLS reverse proxy; do not expose
  the Flask app directly to the public Internet.
- GitHub Actions runs tests and an emulated ARM64 image build on pull requests. A push
  to \`main\` deploys only after the repository variable \`OCI_DEPLOY_ENABLED=true\`.

## 1. Create the Oracle account and VM

1. Open https://cloud.oracle.com/ and choose **Sign Up**. Use accurate account and billing
   information. Oracle may require phone and payment-card verification.
2. Select **Germany Central (Frankfurt)** as the home region if offered and if you intend
   to keep the VM there. The Always Free compute shape must be created in the home region.
   The home region is difficult or impossible to change later; choose carefully.
3. After the tenancy is active, open Compute -> Instances -> Create instance.
4. Name it \`paper-agent-01\`; choose an Ubuntu image explicitly labelled **Always Free Eligible**
   and an Ampere A1 Flex shape. Allocate no more than the current free-tenancy allowance:
   2 OCPUs and 12 GB memory total. Do not select paid shapes or paid add-ons.
5. Use a public subnet with a reserved public IPv4 address if you need direct SSH access.
   Restrict TCP/22 ingress to your own fixed IP address, not \`0.0.0.0/0\`. Keep application
   port 5000 private. If your ISP IP changes, update the security list/NSG rule.
6. Generate an SSH key pair locally. Upload only the public key to OCI. Keep the private key
   on your own computer; never paste it into ChatGPT or commit it to GitHub.
7. Check the estimated monthly cost before clicking Create. Confirm the VM and boot volume
   show Always Free eligibility.

Oracle Always Free A1 capacity can be unavailable in a region. If the console reports
"out of host capacity", retry later or consider another home region before completing
account setup. Idle Always Free instances can be reclaimed under Oracle's published policy.

## 2. Create and mount persistent data/backup storage

The boot volume and any additional block volumes share the tenancy's Always Free block
storage allowance (currently 200 GB total). Keep the combined allocation within that
limit, including the boot volume. For example, use a 50 GB boot volume and a 50 GB backup
volume if the console confirms both are Always Free eligible.

On the VM, after attaching a separate backup block volume, identify it with \`lsblk -f\`.
Format it only if it is a new, empty volume; formatting destroys existing data. Mount it
persistently by UUID in \`/etc/fstab\` at \`/mnt/paper-agent-backups\`. Then:

\`\`\`bash
sudo install -d -m 0750 /opt/paper-agent/data
sudo install -d -m 0750 /mnt/paper-agent-backups/paper-agent
findmnt -T /opt/paper-agent/data
mountpoint -q /mnt/paper-agent-backups
\`\`\`

Do not put the live SQLite database on NFS/SMB. The backup volume must be a real mounted
filesystem, not merely a directory on the boot disk.

## 3. Prepare Ubuntu and clone the deployment branch

Install Docker Engine and the Docker Compose v2 plugin using Docker's official Ubuntu
installation instructions: https://docs.docker.com/engine/install/ubuntu/

Create a dedicated service account (or use a dedicated non-root deployment account).
For the initial bootstrap:

\`\`\`bash
sudo apt-get update
sudo apt-get install -y git rsync curl ca-certificates
sudo useradd --create-home --shell /bin/bash paperagent
sudo usermod -aG docker paperagent
sudo mkdir -p /opt/paper-agent
sudo chown -R paperagent:paperagent /opt/paper-agent
sudo -iu paperagent
git clone --branch feature/oracle-arm64-github-actions https://github.com/l00580294/paper-agent.git /opt/paper-agent
cd /opt/paper-agent
cp .env.example .env
chmod 600 .env
\`\`\`

Edit \`.env\` using the project's existing required LLM, database and SMTP settings. Merge
the values from \`deploy/env.compose.example\` without duplicating existing keys. At minimum,
confirm these values:

\`\`\`dotenv
DATA_DIR=/opt/paper-agent/data
BACKUP_MOUNT=/mnt/paper-agent-backups
BACKUP_HOST_DIR=/mnt/paper-agent-backups/paper-agent
WEB_PORT=5000
DATABASE_URL=sqlite:////data/related_work.db
LOGS_DIR=/data/logs
BACKUP_RETENTION_DAYS=30
\`\`\`

The account running Docker must be able to read/write the data and backup directories.
Keep \`.env\` outside version control and never add its contents to GitHub Actions logs.

## 4. Bootstrap and validate once manually

From \`/opt/paper-agent\`:

\`\`\`bash
docker compose config --quiet
docker compose build web
docker compose up -d web
docker compose ps
docker compose logs --tail=100 web
\`\`\`

Then test mail delivery, a manual crawl, a backup, and a restore to a separate test database.
Do not install the production cron schedule until the restore drill passes. Follow
[docs/T1-DEPLOYMENT.md](T1-DEPLOYMENT.md) for the T1 operational acceptance gates.

## 5. Configure GitHub Actions deployment

Create an SSH key pair dedicated to GitHub Actions -> Oracle VM. Add its public key to
\`~paperagent/.ssh/authorized_keys\` on the VM. Do not reuse the OCI administrator key.
Restrict the key to the deployment account. On GitHub, open repository Settings ->
Secrets and variables -> Actions.

Add repository **secrets**:

- \`OCI_SSH_HOST\`: VM public IPv4 address or DNS name.
- \`OCI_SSH_USER\`: deployment account, e.g. \`paperagent\`.
- \`OCI_SSH_PRIVATE_KEY\`: private key for the GitHub Actions -> VM connection.
- \`OCI_SSH_KNOWN_HOSTS\`: verified SSH host-key line for this VM. Obtain and verify the
  fingerprint through the OCI console/your own trusted SSH session; do not blindly trust
  an unverified \`ssh-keyscan\` result.

Add repository **variables**:

- \`OCI_DEPLOY_PATH\`: \`/opt/paper-agent\`.
- \`OCI_DEPLOY_ENABLED\`: set to \`true\` only after the manual bootstrap and restore drill.

The workflow runs tests and builds an ARM64 image for pull requests. It deploys only on a
push to \`main\`; it never deploys code from an unmerged PR. Deployment transfers source
files but excludes \`.env\`, \`data/\`, database files and \`.git/\`, then runs
\`deploy/remote_deploy.sh\` on the VM. This rebuilds and restarts only the web service.
Scheduled host cron remains independent of application deployment.

## 6. Rollback and operational safety

- Keep the last known-good Git commit SHA in your deployment notes. To roll back, check out
  that SHA in a controlled maintenance window, rerun \`docker compose build web\`, then
  \`docker compose up -d --no-deps web\`.
- Do not let Actions overwrite the live SQLite database or \`.env\`; the workflow excludes
  both from rsync.
- Do not deploy from \`pull_request\` events. Only a merge/push to \`main\` can deploy.
- Keep a separate verified backup and periodically test restoration.
- Configure Oracle budget notifications/alerts. Free-tier labels and limits should be
  checked on each resource before provisioning; never assume an arbitrary resource is free.
