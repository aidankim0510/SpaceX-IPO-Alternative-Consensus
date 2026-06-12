# SpaceX Wallet Tracker Package

This folder summarizes the SpaceX Polymarket and Hyperliquid HIP-3 wallet tracking work.

## Contents

- `spacex_wallet_dashboard.py`: compatibility entrypoint for the dashboard server.
- `spacex_wallet_tracker/`: maintainable package split by responsibility.
  - `app.py`: CLI startup.
  - `collector.py`: Polymarket, Hyperliquid, and Binance API collection.
  - `aggregation.py`: position math and overlap logic.
  - `rendering.py`: template context and Jinja2 rendering.
  - `server.py`: HTTP routing and base-path handling.
  - `state.py`: snapshot loading and refresh coordination.
  - `utils.py`: formatting, URL, JSON, and valuation helpers.
  - `templates/dashboard.html`: dashboard markup.
  - `static/dashboard.css`: dashboard styling.
- `frontend/`: React + TypeScript dashboard for `npm run dev` development.
- `test_spacex_wallet_dashboard.py`: unit tests for aggregation, path prefixing, and HIP-3 price conversion.
- `requirements.txt`: Python dependencies for dashboard refreshes.
- `data/latest_snapshot_20260611.json`: latest captured dashboard snapshot at package time.
- `data/polymarket_top_wallets.csv`: Polymarket wallet-level aggregate ranking.
- `data/polymarket_top_positions.csv`: Polymarket wallet-position rows ranked by net cost.
- `data/hyperliquid_spacex_discovered_positions.csv`: discovered `vntl:SPACEX` wallet positions from the current dashboard snapshot.
- `config/Caddyfile.current`: Caddy config snapshot used to expose the dashboard.
- `docs/analysis_summary.md`: key analytical conclusions and caveats.
- `docs/operations.md`: run, refresh, and access notes.

## Current Public URL

Current AWS IP deployment:

`http://43.201.23.203/`

Legacy/domain deployment notes:

`https://namil.ai.kr/spacex-wallet/`

The app is served locally on `0.0.0.0:8500` and proxied by Caddy under `/spacex-wallet/`.

Normal website startup performs a live API refresh before serving the first page. The packaged snapshot is only loaded when the app is started with `--no-initial-refresh` for fast/offline preview.

In live mode the server refreshes every 300 seconds by default. The browser polls `/api/status` every 15 seconds and reloads after a newer refresh is ready.

## Frontend Development

Run the Python API server:

```bash
.venv/bin/python -m spacex_wallet_tracker.app --host 127.0.0.1 --port 8765 --base-path /spacex-wallet
```

This blocks startup until the first live API snapshot is built, so the first page served is current. Use `--initial-refresh-async` only for fast local preview; that mode serves the saved package snapshot while rebuilding live data in the background.

Then run the TypeScript dashboard:

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/spacex-wallet/*` to the Python API server.

## Configuration and Data Files

Do not commit real `.env` files. Use the examples instead:

- `.env.example`: optional Python service environment variables.
- `frontend/.env.example`: optional Vite/TradingView settings.

The frontend also supports optional IPO lockup display values:

```text
VITE_SPACEX_LOCKUP_PERIOD=Tiered through 180 days
VITE_SPACEX_LOCKUP_SHARES_RELEASED=Staged insider release
```

The dashboard summarizes the tiered/rolling lock-up schedule: Musk is carved out under an approximately 366-day restriction; insiders can sell up to 20% two days after the first earnings report; another 10% can unlock early if the stock holds 30% above IPO price for five of ten consecutive trading days; 7% tranches release through the first 135 days; a further 28% follows after Q3 earnings; and the remainder releases at the standard 180-day point.

`markets_index.parquet` is intentionally ignored by Git because it is a large local market index file. Place it in the project root when running full live collection locally or on the server:

```text
markets_index.parquet
```

If the file is missing, the collector falls back to packaged/live discovery where available, but the market universe can be less complete.

## AWS IP Deployment

The current simple production shape is:

- Nginx serves the React build from `/var/www/spacex`.
- The Python API runs on `127.0.0.1:8500` as `spacex-wallet.service`.
- Nginx proxies `/spacex-wallet/*` to the Python API.

Build locally:

```bash
cd frontend
npm install
npm run build
```

Upload/update static frontend assets on the server:

```bash
scp -i ~/Downloads/spacex-ipo.pem -r frontend/dist/index.html frontend/dist/assets ubuntu@43.201.23.203:/tmp/
ssh -i ~/Downloads/spacex-ipo.pem ubuntu@43.201.23.203 \
  'sudo rm -rf /var/www/spacex/assets && \
   sudo cp /tmp/index.html /var/www/spacex/index.html && \
   sudo cp -r /tmp/assets /var/www/spacex/assets && \
   sudo chown -R www-data:www-data /var/www/spacex && \
   rm -rf /tmp/index.html /tmp/assets && \
   sudo nginx -t && sudo systemctl reload nginx'
```

Useful server commands:

```bash
ssh -i ~/Downloads/spacex-ipo.pem ubuntu@43.201.23.203
sudo systemctl status spacex-wallet
sudo journalctl -u spacex-wallet -f
sudo systemctl restart spacex-wallet
sudo systemctl status nginx
```

## Recent fixes

The package includes fixes over the originally-deployed version:
- `/refresh` is now non-blocking and throttled (`REFRESH_MIN_INTERVAL`), so it can't be spammed to amplify upstream API load.
- The background-refresh dedup guard actually holds (no duplicate concurrent rebuilds).
- Added `do_HEAD` (HEAD no longer returns 501).
- Un-prefixed paths return 404 when a base path is configured.
- Polymarket trade fetches now paginate past the previous 1,500-row cap, with a safety cap warning.
- Hyperliquid rows now verify current `vntl:SPACEX` positions via `clearinghouseState`; recent fills remain flow context.
- Missing upstream values render as `n/a` instead of `$0.00`.

## Important Interpretation Note

Hyperliquid `vntl:SPACEX` prices are valuation-index prices, not SpaceX per-share prices.

The conversion used here is:

```text
estimated share price = valuation index / 11.87
```

Example: `vntl:SPACEX` price `2032.3` means about `$2.032T` valuation, or about `$171.2/share` using 11.87B fully diluted shares.
