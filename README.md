# PasseyFi

**Open-source AI hedge fund OS — turn raw research or a one-line spark into screened theses, 12-month driver charts, vol-targeted portfolios, and Watchtower invalidation checks.**

PasseyFi is a local-first investment committee workspace. Agents extract, research, and monitor. You remain the CIO: nothing is sized, merged, or closed until you approve it, and every approved mutation is appended to a changelog.

[![Python 3.11+](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-green?style=flat-square)]

<p align="center">
  <a href="https://passey.fi"><strong>Try PasseyFi ↗</strong></a> ·
  <a href="#why-this-exists"><strong>Why this exists</strong></a> ·
  <a href="#the-3-stage-workflow"><strong>Workflow</strong></a> ·
  <a href="#key-capabilities"><strong>Capabilities</strong></a> ·
  <a href="#quickstart"><strong>Quickstart</strong></a> ·
  <a href="#self-hosted-multi-user"><strong>Self-hosting</strong></a> ·
  <a href="#repository-structure"><strong>Repository</strong></a>
</p>


## Why this exists

- Retail investors already have endless data and AI reports. They still lack the hedge-fund **process**: expression and hedging, vol-adjusted sizing, explicit invalidations, and an auditable exit.
- Chat windows forget the book. PasseyFi keeps a dossier per thesis — core claim, tickers, observables, sources, charts, and changelog — so the next decision starts from the record.
- Agents propose. The CIO approves. Price rules never go to an LLM as raw candles.

## The 3-stage workflow

1. **Ideation.** Fork a public thesis, ingest a podcast transcript, quarterly letter, or thread, or prompt the Copilot agent with a one-line spark.
2. **Buildup.** Run **Build investment thesis**, or use Copilot to screen peers on live snapshots and financials. Choose a directional or long/short expression, attach a 12-month driver chart, and write Entry, Confirmation, and Invalidation observables.
3. **Portfolio integration and discipline.** Activate the thesis, size the book with covariance-based volatility targeting (`Equal-Risk / Inverse-Vol` or `Scale Current`), inspect the correlation matrix, and let Watchtower routines check the observables. Sizing and exits stay in the changelog.

```mermaid
flowchart LR
  CIO["You · CIO<br/>approve / size / close"]

  subgraph S1["1 · Ideation"]
    Fork["Fork public thesis"]
    Ingest["Ingest source"]
    Spark["Copilot spark"]
  end

  subgraph S2["2 · Buildup"]
    Research["Research agent"]
    Copilot["Copilot tools"]
    Case["Expression, chart, observables"]
  end

  subgraph S3["3 · Portfolio and discipline"]
    Size["Vol-targeted sizing"]
    Watch["Watchtower routines"]
    Log["Changelog"]
  end

  Store["backend/storage.py"]
  Files["Local files · data/"]
  PB["PocketBase · hosted"]

  CIO --> S1 --> S2 --> S3
  S1 --> Analyst["Analyst agent"]
  Analyst --> Store
  Research --> Store
  Copilot --> Store
  Watch --> Store
  Store --> Files
  Store --> PB
```

Python modules still live under `backend/desks/`. The UI calls them agents.

## Screenshots

<!-- 1. Thesis dossier and 12-month driver chart
![Thesis dossier and driver chart](docs/screenshot-dossier.png)
-->

<!-- 2. Portfolio vol-targeting and correlation matrix
![Portfolio vol-targeting and correlation matrix](docs/screenshot-portfolio.png)
-->

<!-- 3. Context-aware Copilot with peer screening and proposal cards
![Copilot peer screening and proposal cards](docs/screenshot-copilot.png)
-->

Capture these after `python start.py` and drop the images in `docs/`.

## Key capabilities

- Multi-step Copilot with `web_search`, yfinance snapshots and financials, pair stats, and driver-formula evaluation
- 12-month driver charts from a ticker, a comma overlay, or an `A/B` ratio, including macro aliases such as `US10Y` and `COPPER`
- Covariance-based volatility targeting, risk contribution, and a live correlation matrix
- Deterministic Watchtower price rules in Python; qualitative checks use the research record
- Bring-your-own keys: OpenRouter, OpenAI, Anthropic, Gemini, or Ollama. Demo Mode runs with no key
- Public dossiers at `/t/<slug>` and public portfolios at `/p/<handle>`, with one-click fork into another book

## Quickstart

Requires Python 3.11+, Node.js, and pnpm. This path uses structured files. No database and no PocketBase credentials.

```bash
git clone https://github.com/PasseyFi/thesisOS.git
cd thesisOS
python -m pip install -e .
pnpm --dir frontend install
python start.py
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173).

Demo Mode works immediately. The repo seeds three theses: `ai-power-bottleneck`, `copper-structural-deficit`, and `us-curve-steepener`. To use a live model, open **Settings**, choose a provider, paste a key, and save. You can also copy `.env.example` to `.env` and set `OPENROUTER_API_KEY` or another provider key. Leave `STORAGE_BACKEND=file` and `HOSTED_MODE=false`.

`python start.py` launches FastAPI on `127.0.0.1:8000` and Vite on `127.0.0.1:5173`. Ctrl+C stops both.

To test hosted auth locally without the full Docker stack:

```bash
docker compose --profile dev up -d pocketbase_dev
```

That publishes PocketBase on `127.0.0.1:8090` and stays off during a normal `docker compose up`.

## Self-hosted multi-user

Caddy, FastAPI, and PocketBase come up with Docker Compose. Full notes are in [DEPLOY.md](DEPLOY.md).

```bash
cp .env.example .env
docker compose up --build
```

Locally, leave `DOMAINS` and `PB_DOMAIN` unset. The app is at [https://localhost](https://localhost) and PocketBase Admin is at [https://pb.localhost/_/](https://pb.localhost/_/). The checked-in `Caddyfile` serves HTTPS on port 443 with `tls internal`.

For a VPS, set these in `.env`. `DOMAINS` needs a space after each comma:

```bash
DOMAINS=yourdomain.com, www.yourdomain.com
PB_DOMAIN=pb.yourdomain.com
VITE_PB_URL=https://pb.yourdomain.com
CORS_ORIGINS=https://yourdomain.com,https://www.yourdomain.com
HOSTED_MODE=true
STORAGE_BACKEND=pocketbase
POCKETBASE_ADMIN_EMAIL=...
POCKETBASE_ADMIN_PASSWORD=...
PLATFORM_OPENROUTER_API_KEY=...
```

Then:

```bash
docker compose up -d --build
```

Compose forces `STORAGE_BACKEND=pocketbase`, `HOSTED_MODE=true`, and `THESISOS_DISABLE_SCHEDULER=true` for the `app` service. Hosted visitors can browse public dossiers, sign in, fork theses, and use 10 free AI runs before adding their own OpenRouter key. Rebuild `app` after changing `VITE_PB_URL`.

## Repository structure

```text
thesisOS/
├── start.py                      # FastAPI :8000 + Vite :5173
├── pyproject.toml
├── .env.example
├── docker-compose.yml            # PocketBase + app + Caddy
├── Caddyfile                     # DOMAINS → app, PB_DOMAIN → PocketBase
├── Dockerfile
├── DEPLOY.md
├── backend/
│   ├── main.py
│   ├── models.py                 # Pydantic schemas
│   ├── storage.py                # sole file/PocketBase I/O boundary
│   ├── storage_file.py
│   ├── storage_pocketbase.py
│   ├── llm.py                    # LiteLLM + Demo Mode fallbacks
│   ├── risk_engine.py            # vol targeting, correlation, stress tests
│   ├── scheduler.py              # local Watchtower routines
│   ├── desks/
│   │   ├── analyst.py
│   │   ├── research.py
│   │   ├── copilot.py
│   │   ├── red_team.py
│   │   ├── risk_pm.py
│   │   ├── watchtower.py
│   │   └── prompts/*.md          # editable agent prompts
│   ├── tools/
│   │   ├── registry.py           # web_search, yfinance, MCP
│   │   └── market_data.py        # prices, formulas, price rules
│   └── routes/
├── frontend/                     # React + TypeScript + Vite
│   └── src/
│       ├── views/                # Overview, theses, Help, public pages
│       └── types.ts              # mirrors backend/models.py
├── data/                         # local file workspace
│   ├── portfolio.json
│   ├── inbox/
│   └── theses/<slug>/
│       ├── thesis.json
│       ├── changelog.jsonl
│       ├── sources/
│       └── artifacts/
└── tests/
```

Contributors can change agent behavior in `backend/desks/prompts/*.md` and keep every read and write behind `backend/storage.py`.

## Development

```bash
python start.py
```
