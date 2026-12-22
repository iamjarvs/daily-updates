# Daily Updates

A lightweight, read-only web portal and ingestion API for tracking third-party mentions across news outlets, press wires, Reddit, and LinkedIn.

## Features

- **Read-only public dashboard**: Browse, filter, search, and review mentions by source, timeframe, and syndication group.
- **API-key protected ingestion (`POST /api/ingest`)**: Accepts daily crawler batches with automatic server-side guards:
  - Filters out official first-party/self-authored posts.
  - Canonicalises URLs (removing tracking parameters and normalising Reddit/news hosts) to prevent duplicates.
  - Consolidates syndicated press releases into a single entry with an *"Also listed on"* outlet list.
- **Sync run log**: Tracks every scheduled run, including timestamp, sources checked, new items added, syndications merged, and duplicates skipped.
- **Persistent SQLite storage**: Stored outside the repository directory (`DB_PATH`) so redeployments never lose history.

## Local Development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
INGEST_API_KEY=dev-secret uvicorn app.main:app --reload --port 8001
```

## Environment Variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `INGEST_API_KEY` | Yes (for writes) | — | Bearer token required for `POST /api/ingest` and `DELETE /api/mentions/{id}` |
| `DB_PATH` | No | `./data/daily_updates.db` | SQLite database file path (use `/opt/apps/daily-updates/data/daily_updates.db` in production) |
| `EXCLUDED_DOMAINS` | No | `netris.io` | Comma-separated domains excluded as first-party sources |
| `EXCLUDED_AUTHORS` | No | `netris,netris.io,netris inc,netris inc.,netris_io,u/netris` | Comma-separated official handles/authors excluded as self-posts |
