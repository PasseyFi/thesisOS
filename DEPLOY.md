# Deploy ThesisOS

Local OSS stays on `STORAGE_BACKEND=file` and `HOSTED_MODE=false`. Use this page for the hosted multi-user Docker stack: Caddy, FastAPI (serving the compiled React app), and PocketBase.

## 1. Local Docker test

Copy `.env.example` to `.env` if needed, then:

```bash
docker compose up --build
```

Open [http://localhost](http://localhost). Signed-out visitors land on the public Showcase Fund. Create an email/password account from **Sign in** — OAuth keys are optional for this local check.

Compose forces `STORAGE_BACKEND=pocketbase` and `HOSTED_MODE=true` for the `app` service. PocketBase data persists in `./pb_data`. Leave `DOMAIN`, `PB_DOMAIN`, and `VITE_PB_URL` unset for local HTTP: the app is at [http://localhost](http://localhost) and PocketBase Admin is at [http://localhost:8090/_/](http://localhost:8090/_/). The compiled frontend talks to PocketBase at `http://localhost:8090`.

Default admin credentials (override in `.env`):

- `POCKETBASE_ADMIN_EMAIL=admin@thesisos.local`
- `POCKETBASE_ADMIN_PASSWORD=change-me-pocketbase`

For host-side FastAPI/Vite development against PocketBase only:

```bash
docker compose --profile dev up -d pocketbase_dev
```

That publishes PocketBase on `127.0.0.1:8090` and stores data in `./pb_data_dev`. It stays off during a normal `docker compose up` and on the VPS. Point the local API at `POCKETBASE_URL=http://127.0.0.1:8090`. Do not run `pocketbase_dev` and Caddy together: both want host port 8090.

## 2. VPS deploy (Ubuntu / Debian)

Caddy is the public entry point. FastAPI (`8000`) stays on the internal Docker network. PocketBase stays internal to Docker; Caddy publishes it on `8090` for local testing and on `PB_DOMAIN` in production. Leave `DOMAIN` and `PB_DOMAIN` unset for local HTTP.

### Point your domain DNS

In your domain registrar (Cloudflare, Namecheap, and others), create two **A** records:

- `yourdomain.com` (or `app.yourdomain.com`) → `<YOUR_VPS_IP>`
- `pb.yourdomain.com` → `<YOUR_VPS_IP>`
- If you use Cloudflare, orange-cloud proxy is supported. Set SSL/TLS to **Full** or **Full (strict)** when Caddy is serving HTTPS. Flexible mode also works because Caddy serves the origin on port 80 and does not 308-redirect those requests.

### Prep the VPS once (SSH in)

```bash
# Install Docker + Compose plugin
curl -fsSL https://get.docker.com | sh

# Open SSH, HTTP, and HTTPS
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw enable
```

### Clone the repo and set production `.env`

```bash
git clone https://github.com/PasseyFi/thesisOS.git /opt/thesisOS
cd /opt/thesisOS
cp .env.example .env
nano .env
```

In `.env`, set:

- `DOMAIN=yourdomain.com` (app hostname; Caddy can issue Let's Encrypt HTTPS)
- `PB_DOMAIN=pb.yourdomain.com` (PocketBase hostname; must be set whenever the frontend uses that host)
- `VITE_PB_URL=https://pb.yourdomain.com` (baked into the frontend at image build time)
- `HOSTED_MODE=true`
- `STORAGE_BACKEND=pocketbase`
- `POCKETBASE_ADMIN_EMAIL=...` and a strong `POCKETBASE_ADMIN_PASSWORD=...`
- `PLATFORM_OPENROUTER_API_KEY=...` (for free starter runs)
- `CORS_ORIGINS=https://yourdomain.com`

Compose already forces `STORAGE_BACKEND=pocketbase` and `HOSTED_MODE=true` for the `app` service.

### Boot it

```bash
docker compose up -d --build
docker compose logs -f caddy app pocketbase
```

Wait about 15 seconds for Caddy to grab the Let's Encrypt cert, then open:

- App: `https://yourdomain.com`
- PocketBase Admin: `https://pb.yourdomain.com/_/`

Caddy provisions Let's Encrypt HTTPS automatically on ports 80/443 once `DOMAIN` and `PB_DOMAIN` are real hostnames. Recreate the `caddy` container after changing those values so the new hostnames are applied: `docker compose up -d caddy`.

`https://pb.yourdomain.com/api/health` must return PocketBase JSON. If that URL returns the ThesisOS app or `{"detail":"Sign in required"}`, Caddy is still sending the PocketBase hostname to FastAPI and sign-in will fail with 401.

### Updating later

```bash
cd /opt/thesisOS
git pull
docker compose up -d --build app
```

This rebuilds `app` only. `pocketbase` and `./pb_data` stay in place. Rebuild `app` after changing `VITE_PB_URL`, because that value is compiled into the frontend.

### Backup safety net

Inside PocketBase Admin (`https://pb.yourdomain.com/_/` → **Settings → Backups**), turn on **Auto backups** (for example daily cron `0 3 * * *`, keep last 7). PocketBase zips the SQLite DB and uploaded files into `./pb_data/backups/`, and can push those zips to S3/R2.

## 3. Optional Google / GitHub OAuth

1. Open `https://pb.yourdomain.com/_/` and sign in as the PocketBase admin.
2. Enable Google and/or GitHub under **Collections → users → Options → OAuth2**.
3. Set the PocketBase **Application URL** to `https://pb.yourdomain.com`.
4. Add the provider redirect URL `https://pb.yourdomain.com/api/oauth2-redirect`.

Email/password sign-in continues to work without OAuth.

## 4. Smoke check

- Signed-out visit loads the Showcase Fund and public dossiers at `/t/<slug>`.
- Sign in, fork a thesis, confirm 10 free AI runs in Settings.
- Set a handle, enable **Make Portfolio Public**, then open `/p/<handle>`.
