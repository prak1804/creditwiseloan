# Deployment

## Platform research (checked 18 Dec 2026)

Requirements: run a Docker/Python web app with ~350 MB RAM, a managed PostgreSQL, free or genuinely low cost, ideally
without a credit card. Render, Vercel and Supabase were excluded on request.

| Option | Free compute | Free PostgreSQL | Card needed | Notes |
|---|---|---|---|---|
| **Railway (chosen)** | Free plan: $5 of usage/month, 1 project, 3 services, ≤1 vCPU / 0.5 GB RAM each; services sleep after 5–10 min without traffic | Yes, single-node Postgres with 1 × 0.5 GB volume; sleeps and wakes on connection, data kept | No | Deploys from GitHub using our `Dockerfile`; HTTPS domain included. One-time 30-day trial ($5) on top. If the $5 runs out, services stop until next month |
| Koyeb | Free instance exists, but the free Starter plan was withdrawn for new accounts on 2026-02-26 | 1 GB, 5 compute-hours/month | Yes ($29 pre-auth) | Not free to start |
| Hugging Face Spaces | CPU Basic for Docker Spaces now reported as restricted/paid for new free accounts; ephemeral disk | No | – | Would also need an external DB |
| Fly.io / Google Cloud Run / Azure / Oracle | Free allowances | Varies | Yes | Card required |
| PythonAnywhere (free) | 1 web app | No PostgreSQL on free tier | No | No Postgres, so it fails a requirement |
| Neon (DB only) | – | 1 GB/project, 100 CU-h/month, scales to zero | No | Good alternative database if Railway's 0.5 GB volume is too small; set `DATABASE_URL` and `DB_SSL_REQUIRE=1` |

Sources: [Railway free plan](https://docs.railway.com/pricing/free-plan), [Railway trial](https://docs.railway.com/pricing/free-trial),
[Koyeb pricing](https://koyeb.com/pricing), [Koyeb plan change summary](https://agentdeals.dev/vendor/koyeb),
[Neon free plan](https://neon.com/docs/introduction/free-plan), [HF forum: Spaces changes](https://discuss.huggingface.co/t/docker-sdk-now-marked-as-paid-when-creating-a-new-space/177580/5),
[free container hosting comparison](https://snapdeploy.dev/blog/free-cloud-deployment-platforms-2026-comparison).
Free tiers change often. Re-check these pages before you rely on them.

**Expected free-tier behaviour:** the first request after ~10 idle minutes takes some seconds while the service wakes
(the model loads on start). Run the web service with 1 Gunicorn worker to stay inside 0.5 GB RAM (measured: ~350 MB with 2 workers).

## Deploy to Railway (about 10 minutes)

1. Sign in at <https://railway.com> with the GitHub account that can see `prak1804/creditwiseloan`
   (GitHub sign-in also verifies the account for the full trial).
2. **New Project → Deploy from GitHub repo →** `prak1804/creditwiseloan`. Railway detects `railway.json` and builds the `Dockerfile`.
3. In the project, **+ New → Database → PostgreSQL**.
4. Open the web service → **Variables** and add:

   | Variable | Value |
   |---|---|
   | `DATABASE_URL` | `${{Postgres.DATABASE_URL}}` (reference variable) |
   | `DJANGO_SECRET_KEY` | output of `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
   | `DJANGO_ADMIN_EMAIL` | your admin email |
   | `DJANGO_ADMIN_PASSWORD` | a strong password (≥10 characters, not common) |
   | `DJANGO_ADMIN_NAME` | your name |
   | `GUNICORN_WORKERS` | `1` |
   | `DJANGO_HSTS_SECONDS` | `3600` (optional) |
   | `SEED_DEMO_APPLICATIONS` | `30` (optional: imports 30 dataset rows as demo applications, without their labels) |

   `RAILWAY_PUBLIC_DOMAIN` is provided by Railway. The settings add it to `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` automatically,
   together with Railway's health-check host. Railway only sets this variable once a domain exists, so if the domain
   was generated after the first deploy, **redeploy once** or every page returns `400 Bad Request`.
5. **Settings → Networking → Generate Domain.** Railway terminates HTTPS. Django redirects HTTP to HTTPS and sets secure cookies.
6. Deploy. The entrypoint waits for the database, runs migrations, creates the cache table and the admin, then starts Gunicorn.
   Railway marks the deploy healthy once `/api/health/` returns 200.
7. Sign in at `https://<your-domain>/login/`. Create loan-officer accounts in **Administration** (`/admin/`).

### Post-deploy checks

```bash
curl https://<your-domain>/api/health/        # {"status":"ok","database":{"ok":true,"vendor":"postgresql"},"model":{"loaded":true,...}}
```
Then in the browser: log in → New application → Submit → result page → Review → dashboard counts update → Applications search.

### Email (optional)

Without configuration, applicant emails are written to the log and stored in the outbox with status `LOGGED`. Railway blocks outbound
SMTP below its Pro plan, so on Railway use Brevo's HTTPS API (free tier, no card):

| Variable | Value |
|---|---|
| `EMAIL_BACKEND` | `apps.notifications.backends.BrevoEmailBackend` |
| `BREVO_API_KEY` | your Brevo API key (keep it in Railway variables, never in the repo) |
| `DEFAULT_FROM_EMAIL` | a sender address verified in Brevo, e.g. `CreditWise <you@yourdomain.com>` |

On hosts that allow SMTP, use `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend` with `EMAIL_HOST`, `EMAIL_PORT`,
`EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` and `EMAIL_USE_TLS`. Links in emails use `SITE_URL`, or the Railway domain when it isn't set.

## Production settings summary

* `DJANGO_DEBUG=0` (default). Startup fails without `DJANGO_SECRET_KEY`.
* Gunicorn (`--preload`, workers/threads/timeout from env), WhiteNoise for compressed, hashed static files.
* `SECURE_PROXY_SSL_HEADER`, HTTPS redirect (health check exempt), secure + HttpOnly cookies, optional HSTS, `X-Frame-Options: DENY`.
* Logs go to stdout (requests, logins, predictions, errors), where the platform collects them.
* The model artifact ships inside the image (`ml/artifacts/`), and the version is recorded with every prediction.

## Any other Docker host

```bash
docker build -t creditwise-web .
docker run -p 8000:8000 --env-file .env -e DATABASE_URL=postgres://... creditwise-web
```
