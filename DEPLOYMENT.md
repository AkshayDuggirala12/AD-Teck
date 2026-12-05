# Sethu Platform API deployment

The API is deployed from the clean `main` branch of the private
`AkshayDuggirala12/SremaSethu` repository. The legacy `v2.1` history contains
old credentials and tracked uploads; do not merge or push that history into
the clean deployment branch.

Current smoke-test URLs:

- Swagger: `http://3.25.123.13:8000/docs`
- Health: `http://3.25.123.13:8000/health`

The API currently uses plain HTTP. Treat this as a temporary test deployment:
do not submit real user credentials or personal documents until HTTPS and
private upload storage are in place.

## EC2 environment

Keep the real `.env` on EC2 only, with file mode `600`. Never commit `.env` or
`static/uploads`.

```dotenv
DATABASE_URL=postgresql://postgres:URL_ENCODED_PASSWORD@srema-sethu-db.c5kog2ymmtmx.ap-southeast-2.rds.amazonaws.com:5432/srema_sethu?sslmode=require
JWT_SECRET_KEY=USE_A_NEW_RANDOM_SECRET_OF_AT_LEAST_32_CHARACTERS
ALLOWED_ORIGINS=http://localhost:3000
DEV_TEST_MODE=false
ENABLE_DB_RESET_ENDPOINT=false
TWILIO_ACCOUNT_SID=
TWILIO_AUTH_TOKEN=
TWILIO_PHONE_NUMBER=whatsapp:+14155238886
```

URL-encode special characters in the database password. `psycopg[binary]`
supports SQLAlchemy URLs using `postgresql+psycopg://`; `psycopg2-binary`
supports the standard `postgresql://` URL shown above.

Set the Twilio values on EC2 (never commit them). For the WhatsApp sandbox,
use the sender shown on Twilio's sandbox page, including the `whatsapp:` prefix.
Rotate any Twilio auth token that has been shared or exposed.

`ALLOWED_ORIGINS` must contain the **web page's origin**, not the API URL. For
local Next.js development, `http://localhost:3000` is the origin. If the web
app is hosted elsewhere, add its exact origin (for example
`https://app.example.com`) as a comma-separated value. Native mobile apps do
not use browser CORS, but still require HTTPS for production traffic.

To update the EC2 setting without exposing the rest of `.env`:

```bash
cd ~/tenali_gig_backend
nano .env
chmod 600 .env
docker compose up -d --build
curl --fail --show-error http://localhost:8000/health
```

For code updates from the clean deployment branch:

```bash
cd ~/tenali_gig_backend
git pull --ff-only
docker compose up -d --build
docker compose ps
docker compose logs --tail=100 api
```

## Network and data safety

The EC2 security group currently allows TCP 8000 from `0.0.0.0/0`. Because
this is unencrypted HTTP, restrict it to trusted source IPs until HTTPS is
configured. Keep RDS port 5432 accessible only from the EC2 security group.

The API currently serves files under `static/uploads` directly, and container
uploads are not durable. Do not store real identity documents or other
sensitive user files there. Configure authenticated private object storage
and HTTPS before production use.
