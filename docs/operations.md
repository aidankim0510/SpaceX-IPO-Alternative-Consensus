# Operations

## Run Tests

From this folder:

```bash
.venv/bin/python -m unittest test_spacex_wallet_dashboard.py
```

The known working Python interpreter is:

```bash
/home/ubuntu/HDD1/other_users/yhjean/polymarket_trading/venv/bin/python
```

## Run Dashboard

```bash
/home/ubuntu/HDD1/other_users/yhjean/polymarket_trading/venv/bin/python spacex_wallet_dashboard.py --port 8500 --base-path /spacex-wallet --auto-refresh-seconds 300 --stale-after-seconds 900
```

Equivalent package entrypoint:

```bash
/home/ubuntu/HDD1/other_users/yhjean/polymarket_trading/venv/bin/python -m spacex_wallet_tracker.app --port 8500 --base-path /spacex-wallet --auto-refresh-seconds 300 --stale-after-seconds 900
```

The app binds to `0.0.0.0:8500`.

This live-start command blocks startup until the first API refresh completes. The first page served after startup is therefore the current rebuilt snapshot, not the packaged snapshot. In live mode the server refreshes every 300 seconds by default, the browser polls `/api/status` every 15 seconds, and the page reloads when a newer refresh is ready.

For fast/offline local preview only, use the packaged snapshot:

```bash
python -m spacex_wallet_tracker.app --host 127.0.0.1 --port 8765 --base-path /spacex-wallet --no-initial-refresh
```

For normal local web development without waiting on the initial refresh, serve the saved snapshot immediately and rebuild live data in the background:

```bash
.venv/bin/python -m spacex_wallet_tracker.app --host 127.0.0.1 --port 8765 --base-path /spacex-wallet --initial-refresh-async
```

For local live refresh, install dependencies and place `markets_index.parquet` in the package root:

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m spacex_wallet_tracker.app --host 127.0.0.1 --port 8765 --base-path /spacex-wallet --initial-refresh-async
```

## Refresh Data

Open:

```text
https://namil.ai.kr/spacex-wallet/refresh?async=1
```

or call locally:

```bash
curl http://127.0.0.1:8500/spacex-wallet/refresh?async=1
```

Then inspect:

```bash
curl http://127.0.0.1:8500/spacex-wallet/api/snapshot
```

Check freshness/status:

```bash
curl http://127.0.0.1:8500/spacex-wallet/healthz
curl http://127.0.0.1:8500/spacex-wallet/api/status
```

## Frontend Dev Server

The React/TypeScript dashboard lives in `frontend/`. Run the Python API server first:

```bash
.venv/bin/python -m spacex_wallet_tracker.app --host 127.0.0.1 --port 8765 --base-path /spacex-wallet
```

Then run the frontend:

```bash
cd frontend
npm install
npm run dev
```

Open:

```text
http://127.0.0.1:5173
```

The Vite dev server proxies `/spacex-wallet/*` to `http://127.0.0.1:8765`, so API updates are reflected by frontend polling.

## Public Routing

Caddy routes:

```text
https://namil.ai.kr/spacex-wallet/ -> 127.0.0.1:8500
```

The packaged Caddy config snapshot is at `config/Caddyfile.current`.

## Permission Setup

This package is copied to:

```text
/home/ubuntu/_other_users/jykim/spacex_wallet_tracker_package
```

That path is a symlink to:

```text
/home/jykim/spacex_wallet_tracker_package
```

ACLs should grant both `ubuntu` and `jykim` recursive read/write/execute-on-directories permissions.
