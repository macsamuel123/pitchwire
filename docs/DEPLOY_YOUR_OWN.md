# Deploy your own Pitchwire

This puts your own copy online, under your brand, for your team only. It takes about an hour
the first time. You'll use three free-tier-friendly services:

| Part | Where | Why |
|---|---|---|
| Database | **Neon** (Postgres) | leads, settings and the login accounts |
| Backend (Python) | **Fly.io** (or Render) | the pipeline, scheduled searches, sending and replies; it has to keep running |
| Dashboard (Next.js) | **Vercel** | the web app your team signs in to |

Want to try it on your laptop first? See [LOCAL_DEMO.md](LOCAL_DEMO.md).

Never paste keys or passwords into chat tools or commit them. Type them only into the
services' own settings pages or your terminal.

## 1. Fork and clone

Fork the repo on GitHub, then:

```
git clone https://github.com/<you>/pitchwire.git
cd pitchwire
```

You can start from the demo config (`config.demo`), or from the neutral template
`config.starter` (placeholder company, broad categories, no case studies), which is what a hosted
service with many workspaces should use. The setup wizard replaces the company, sender, brand and
targeting with yours, and everything else can be changed later in Settings. To keep your own
copy of the config files (recommended once you're happy with them), see step 6.

## 2. Create the database (Neon)

1. Create a Neon project in the region closest to your users.
2. Copy two connection strings from the dashboard:
   - the **direct** one for the backend (`postgresql://…`), and
   - the **pooled** one (its host has `-pooler`) for the dashboard's logins.

The same database holds both: the backend's tables and the login tables don't overlap. The
first migration turns on `pgvector` for you.

## 3. Start the backend (Fly.io)

Install the Fly CLI and sign in, then from the repo root:

```
fly launch --no-deploy --copy-config
```

Make a token the dashboard will use to reach the backend, and keep it in your password
manager (you'll need it again in step 4):

```
openssl rand -hex 32
```

Set the backend's secrets (each value typed into your terminal):

```
fly secrets set \
  DATABASE_URL="<Neon direct URL>" \
  ENVIRONMENT=prod \
  API_TOKEN="<the token>" \
  UNSUBSCRIBE_SECRET="$(openssl rand -hex 32)" \
  SECRETS_KEY="$(python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')" \
  PUBLIC_BASE_URL="https://<your-app>.fly.dev" \
  ANTHROPIC_API_KEY="<your key>"
```

You can add the rest of the keys and the mailbox later in the dashboard (**Settings →
Connections**), where they're stored encrypted with `SECRETS_KEY`. Or set them here as secrets,
all listed in
`.env.example`: job boards (`ADZUNA_*`, `SERPAPI_KEY`, …), `HUNTER_API_KEY`, the mailbox
(`SMTP_*`, `IMAP_*`), and optionally `OPENAI_API_KEY`, `LANGFUSE_*`, `AYRSHARE_*`,
`ELEVENLABS_API_KEY`. Turn on scheduled searches with `SCHEDULER_ENABLED=true` when ready.

Deploy, then create the tables:

```
fly deploy
fly ssh console -C "alembic -c alembic/alembic.ini upgrade head"
```

`https://<your-app>.fly.dev/health` should answer `{"status":"ok",…}`. Run the migration
command again after each update that adds one.

**Render instead of Fly:** create a Web Service from the repo using the `Dockerfile`, set the
same environment variables, and run the same `alembic` command from its Shell tab. On the free
plan it sleeps when idle, so scheduled searches only run while it's awake.

## 4. Put the dashboard online (Vercel)

1. In Vercel, **Add New → Project**, import your fork, and set **Root Directory** to `frontend`.
   Vercel reads the Node version (22) from `package.json`.
2. Add these environment variables (Production):

   | Name | Value |
   |---|---|
   | `BACKEND_URL` | `https://<your-app>.fly.dev` |
   | `API_TOKEN` | the same token as the backend |
   | `BETTER_AUTH_SECRET` | a new random value: `openssl rand -base64 32` |
   | `BETTER_AUTH_URL` | your dashboard's address, for example `https://<project>.vercel.app` (or your own domain) |
   | `AUTH_DATABASE_URL` | the Neon **pooled** URL |

   None of these may start with `NEXT_PUBLIC_`.
3. Deploy. If you later add your own domain, update `BETTER_AUTH_URL` and redeploy.

## 5. First sign-in and setup

1. Open the dashboard. With no accounts yet, it asks you to **create the owner account**.
   That's you; sign-up closes straight after.
2. The **setup wizard** opens: your company, brand (name, logo, colour), who sends the
   emails (with your postal address, which anti-spam law requires), a first case study, and
   who to look for. Until it's finished, every page brings you back to it.
3. Add teammates in **Settings → Team**: share an **invite link** (they create their own
   account; it expires after 7 days and you can turn it off), or add them with a starting
   password. Only the owner can add or remove people.
4. Signed-out visitors to your dashboard's address see the Pitchwire landing page with Sign in
   and Create an account. To skip it and go straight to sign-in, set `LANDING_PAGE=off` on Vercel.

## 6. After launch

- **Offering it to other companies?** [HOSTED_LAUNCH.md](HOSTED_LAUNCH.md) turns on open sign-up,
  with a private workspace for each company that signs up.

- **Your config files:** from your laptop, against the same database,
  `DATABASE_URL=<Neon direct URL> CONSULTANCY_CONFIG=config.demo make export-config OUT=../config.mine`
  writes the five files with your saved settings applied. Keep the folder (`config.*` folders
  are git-ignored) and build with it from then on: `fly deploy --build-arg CONFIG_DIR=config.mine`.
- **Compliance rules** (CASL, CAN-SPAM, GDPR) are shown read-only in Settings. To change them,
  edit `compliance.yaml` in your config folder and redeploy.
- **Email warm-up:** use a separate sending domain with SPF, DKIM and DMARC, warm it up for 2–3
  weeks, and check it with a spam tester before sending pitches.
- **Something broke after an update?** If saved settings no longer fit a changed config file,
  the backend won't start and its log names the section. Reset it with
  `fly ssh console -C "python -m cli.settings reset <section>"`.
