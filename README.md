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

## Hosted deploy

To run ThesisOS as a multi-user web app with one command (`docker compose up --build` → Caddy + FastAPI + PocketBase), follow [DEPLOY.md](DEPLOY.md). Hosted visitors can browse the public Showcase Fund, sign in with email/password or Google/GitHub, fork theses, and use 10 free AI runs before adding their own OpenRouter key.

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
