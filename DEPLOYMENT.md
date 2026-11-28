# Deploy the backend to EC2

The FastAPI API serves Swagger UI at `/docs` and a liveness endpoint at
`/health`. Docker Compose builds the image and keeps the container running
after an EC2 reboot.

## Important: GitHub safety

Do not push the existing `v2.1` Git history as-is. It contains previously
tracked files under `static/uploads` and hard-coded credentials in earlier
commits. `.gitignore` does not remove files or secrets from existing Git
history. Use a new private repository with a clean initial commit containing
only the backend source and deployment files, or have the old repository's
history safely purged before publishing. Rotate any credentials that appeared
in the old history. Do not use `git add .` from the existing repository.

The current checkout has 467 local upload files; they are not needed to build
the API. The following PowerShell commands copy only source/configuration files
to a clean directory, excluding `.git`, `.env`, and all uploads. First create
an empty **private** GitHub repository, then replace the repository URL below:

```powershell
$source = 'C:\Users\21000\OneDrive\Desktop\AD-Tech\tenali_gig_backend'
$publish = Join-Path $env:USERPROFILE 'tenali_gig_backend_publish'
New-Item -ItemType Directory -Path $publish
$files = @(
  '.dockerignore', '.env.example', '.gitignore', 'DEPLOYMENT.md',
  'Dockerfile', 'docker-compose.yml', 'auth.py', 'database.py',
  'main.py', 'models.py', 'requirements.txt', 'schemas.py'
)
foreach ($file in $files) {
  Copy-Item -LiteralPath (Join-Path $source $file) -Destination $publish
}
Set-Location $publish
git init -b main
git add .dockerignore .env.example .gitignore DEPLOYMENT.md Dockerfile docker-compose.yml auth.py database.py main.py models.py requirements.txt schemas.py
git status --short
git diff --cached --check
git commit -m "Prepare backend for EC2 deployment"
git remote add origin "https://github.com/<YOUR_USER>/<NEW_PRIVATE_REPO>.git"
git push -u origin main
```

Before committing, confirm the status lists only the files above. Replace the
GitHub URL placeholders with the URL of the new private repository; never put
a password, access token, `.env`, or upload files in the repository.

## Configuration

Set these values in an EC2-local `.env` file. Never commit `.env` or
`static/uploads`.

- `DATABASE_URL`: PostgreSQL URL. For the configured RDS instance, use:
  `postgresql://postgres:URL_ENCODED_PASSWORD@srema-sethu-db.c5kog2ymmtmx.ap-southeast-2.rds.amazonaws.com:5432/srema_sethu?sslmode=require`
- `JWT_SECRET_KEY`: a newly generated random secret of at least 32 characters.
- `ALLOWED_ORIGINS`: comma-separated exact browser origins for the deployed
  frontends, with no trailing slash.
- Keep `DEV_TEST_MODE=false` and `ENABLE_DB_RESET_ENDPOINT=false`.

URL-encode any special characters in the database password. Optional Twilio
and Razorpay settings can remain unset if those integrations are not used.

## Deploy on EC2

For a private repository, add a read-only GitHub deploy key to that repository.
On EC2, create the key and display only its public half:

```bash
mkdir -p ~/.ssh
chmod 700 ~/.ssh
ssh-keygen -t ed25519 -C "ec2-backend-readonly" -f ~/.ssh/github_backend_deploy -N ""
cat ~/.ssh/github_backend_deploy.pub
```

Add the displayed public key in GitHub under **Settings → Deploy keys**. Then
configure that key for cloning and updates:

```bash
touch ~/.ssh/config
chmod 600 ~/.ssh/config
cat >> ~/.ssh/config <<'EOF'
Host github-backend
  HostName github.com
  User git
  IdentityFile ~/.ssh/github_backend_deploy
  IdentitiesOnly yes
EOF
git clone "git@github-backend:<YOUR_USER>/<NEW_PRIVATE_REPO>.git" ~/tenali_gig_backend
```

Replace the repository path placeholders. Do not paste the deploy key's
private half anywhere. After cloning:

```bash
cd ~/tenali_gig_backend
umask 077
nano .env
```

Add the following to `.env`, replacing both placeholders. Generate a JWT key
with `openssl rand -hex 32`. If the RDS password contains URL-reserved
characters, create its URL-encoded form without echoing the raw password:

```bash
python3 -c 'from getpass import getpass; from urllib.parse import quote; print(quote(getpass("RDS password: "), safe=""))'
```

```dotenv
DATABASE_URL=postgresql://postgres:URL_ENCODED_PASSWORD@srema-sethu-db.c5kog2ymmtmx.ap-southeast-2.rds.amazonaws.com:5432/srema_sethu?sslmode=require
JWT_SECRET_KEY=PASTE_A_NEW_RANDOM_SECRET_HERE
ALLOWED_ORIGINS=https://your-frontend.example
DEV_TEST_MODE=false
ENABLE_DB_RESET_ENDPOINT=false
```

Save and exit nano, then restrict access to the file and start the API:

```bash
chmod 600 .env
docker compose up -d --build
docker compose ps
curl --fail --show-error http://localhost:8000/health
```

To inspect startup errors:

```bash
docker compose logs --tail=100 api
```

For later code updates, pull the new commit and rebuild:

```bash
git pull --ff-only
docker compose up -d --build
```

## Network access and smoke test

Keep the RDS security group private: inbound TCP 5432 should allow the EC2
security group only. To test Swagger from a browser, add an EC2 security-group
inbound rule for TCP 8000 with the source set to **My IP** (not Anywhere).
Then open `http://<EC2_PUBLIC_IP>:8000/docs`. This is plain HTTP for a restricted
smoke test only; use HTTPS before sending credentials or real user data.

The current upload implementation stores documents under `static/uploads` and
serves them as static files. The Docker image intentionally excludes existing
uploads, and the container does not provide durable upload storage. Do not use
real user documents or personal data until uploads have private, authorized,
persistent storage.

The frontend currently has API URLs pointing at `127.0.0.1:8000`; hosting this
backend alone will not make the frontend call EC2. Update the frontend API base
URL and CORS origins before connecting it from another device.
