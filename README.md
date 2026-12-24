# ThesisOS

**Open-source AI Hedge Fund OS — 4 specialized desks + You as CIO.**

ThesisOS is a local-first Investment Committee workspace. You paste research, the desks extract and stress-test it, and nothing hits the book until you approve. The product is a decision system with an audit trail.

## Architecture

Four narrow desks run the IC lifecycle. You remain the CIO.

| Desk | Job |
| --- | --- |
| **Analyst** | Ingest a transcript, letter, or post. Extract atomic claims. Propose a 4-way merge: `reinforces`, `refines`, `challenges`, or `new`. |
| **Red Team** | Attack the thesis. Surface crowding, the bear case, what is already priced in, and falsifiable invalidation observables. |
| **Risk / PM** | Check the thesis against the whole book: ticker and theme overlap, cash %, sizing range, and what to trim. |
| **Watchtower** | Interrogate locked observables. Price rules run in Python via `yfinance`. Qualitative checks use the LLM. A broken exit trigger raises a CIO alert. |

```text
You (CIO)
   │  approve / size / close
   ▼
┌─────────────┐   ┌─────────────┐   ┌─────────────┐   ┌─────────────┐
│   Analyst   │   │  Red Team   │   │  Risk / PM  │   │ Watchtower  │
└─────────────┘   └─────────────┘   └─────────────┘   └─────────────┘
   │                  │                  │                  │
   └──────────────────┴────────┬─────────┴──────────────────┘
                               ▼
              Structured file workspaces under data/
              theses/<slug>/thesis.json
              theses/<slug>/changelog.jsonl
              theses/<slug>/sources/  artifacts/
              inbox/     portfolio.json
```

Local OSS uses structured files and no database. Thesis research lives in `thesis.json`. Personal sizing lives in `portfolio.json`. Every CIO-approved mutation appends a changelog entry. All disk I/O goes through `backend/storage.py`. Hosted deploys switch the same adapter to PocketBase with `STORAGE_BACKEND=pocketbase`.

The console uses a left sidebar: **Theses**, **Portfolio**, **Inbox**, **Routines**, **Closed**, and **Settings**.

## Quickstart

Requires Python 3.11+, Node.js, and pnpm.

```bash
python -m pip install -e .
pnpm --dir frontend install
python start.py
```

Then open [http://127.0.0.1:5173](http://127.0.0.1:5173).

Demo Mode works with no API key. The repo ships three seeded theses (`ai-power-bottleneck`, `copper-structural-deficit`, `us-curve-steepener`) and deterministic desk fallbacks. To use a live model, open **Settings**, choose OpenRouter or another provider, paste your API key, and save. You can also put keys in `.env`.

`python start.py` launches FastAPI on `:8000` and Vite on `:5173`. Ctrl+C stops both.

The GitHub quickstart stays on `STORAGE_BACKEND=file` and `HOSTED_MODE=false`. No PocketBase credentials are required.

To test hosted auth and sharing locally, start only the dev PocketBase container:

```bash
docker compose --profile dev up -d pocketbase_dev
```

It listens on `127.0.0.1:8090` and is excluded from production `docker compose up`.

## Hosted deploy

To run ThesisOS as a multi-user web app with one command (`docker compose up --build` → Caddy + FastAPI + PocketBase), follow [DEPLOY.md](DEPLOY.md). Hosted visitors can browse the public Showcase Fund, sign in with email/password or Google/GitHub, fork theses, and use 10 free AI runs before adding their own OpenRouter key.

### VPS deploy (Ubuntu / Debian)

Caddy is the public entry point. FastAPI stays on the internal Docker network. Locally, leave `DOMAIN` and `PB_DOMAIN` unset: the app is at `http://localhost` and PocketBase Admin is at `http://localhost:8090/_/`.

#### Point your domain DNS

In your domain registrar (Cloudflare, Namecheap, and others), create two **A** records:

- `yourdomain.com` (or `app.yourdomain.com`) → `<YOUR_VPS_IP>`
- `pb.yourdomain.com` → `<YOUR_VPS_IP>`
- If you use Cloudflare, orange-cloud proxy is supported. Prefer SSL/TLS **Full** or **Full (strict)** when Caddy is serving HTTPS. Flexible mode also works because Caddy keeps the origin reachable on port 80.


#### Clone the repo and set production `.env`

```bash
git clone https://github.com/PasseyFi/thesisOS.git /opt/thesisOS
cd /opt/thesisOS
cp .env.example .env
nano .env
```

In `.env`, set:

- `DOMAIN=yourdomain.com` (app hostname; Caddy can issue Let's Encrypt HTTPS)
- `PB_DOMAIN=pb.yourdomain.com` (PocketBase hostname; required for hosted sign-in)
- `VITE_PB_URL=https://pb.yourdomain.com`
- `HOSTED_MODE=true`
- `STORAGE_BACKEND=pocketbase`
- `POCKETBASE_ADMIN_EMAIL=...` and a strong `POCKETBASE_ADMIN_PASSWORD=...`
- `PLATFORM_OPENROUTER_API_KEY=...` (for free starter runs)
- `CORS_ORIGINS=https://yourdomain.com`

Compose already forces `STORAGE_BACKEND=pocketbase` and `HOSTED_MODE=true` for the `app` service. Setting them in `.env` keeps the production file explicit.

#### Boot it

```bash
docker compose up -d --build
docker compose logs -f caddy app pocketbase
```

Wait about 15 seconds for Caddy to grab the Let's Encrypt cert, then open:

- App: `https://yourdomain.com`
- PocketBase Admin: `https://pb.yourdomain.com/_/` (enable Google/GitHub OAuth here if you want, setting the OAuth callback URL to `https://pb.yourdomain.com/api/oauth2-redirect`)

#### Updating later

```bash
cd /opt/thesisOS
git pull
docker compose up -d --build app
```

This rebuilds `app` only. `pocketbase` and `./pb_data` stay in place. Rebuild `app` after changing `VITE_PB_URL`.

#### 6. Backup safety net

Inside PocketBase Admin (`https://pb.yourdomain.com/_/` → **Settings → Backups**), turn on **Auto backups** (for example daily cron `0 3 * * *`, keep last 7). PocketBase zips the SQLite DB and uploaded files into `./pb_data/backups/`, and can push those zips to S3/R2.

## How the 4 Desks Work

1. **Inbox.** Paste a source or use a sample preset. Analyst extracts candidate theses with tickers and entry/exit observables. You Create new thesis, Merge with running thesis, or Discard.
2. **Red Team.** Run it before sizing. It writes the crowding/bear case and can lock new invalidation observables.
3. **Risk / PM.** Run it against `portfolio.json`. The dossier shows overlap and a recommended size range. You still set the size.
4. **Watchtower.** Price observables (`ticker < threshold for N days`, drawdown) are evaluated in Python. Qualitative observables are checked against ingested sources. Broken invalidations surface on the allocation strip.

## Screenshot

![CIO Desk — allocation strip, thesis dossier, and VRT chart with entry and invalidation lines](docs/screenshot-cio-desk.png)

*Screenshot placeholder. Capture the CIO Desk after `python start.py` and drop the image at `docs/screenshot-cio-desk.png`.*

## Roadmap

- Executable PTC invalidation rules
- Hosted shared theses via PocketBase (see DEPLOY.md)

## Development

```bash
python -m pytest
pnpm --dir frontend build
```
