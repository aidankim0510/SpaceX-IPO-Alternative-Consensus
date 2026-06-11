from __future__ import annotations

import os
from pathlib import Path


PACKAGE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SNAPSHOT_FILE = PACKAGE_DIR / "data" / "latest_snapshot_20260611.json"
LOCAL_MARKETS_INDEX = PACKAGE_DIR / "markets_index.parquet"
PRODUCTION_MARKETS_INDEX = Path("/home/ubuntu/HDD1/polymarket/markets_index.parquet")
MARKETS_INDEX = LOCAL_MARKETS_INDEX if LOCAL_MARKETS_INDEX.exists() else PRODUCTION_MARKETS_INDEX
PM_DATA_API = "https://data-api.polymarket.com"
PM_GAMMA_API = "https://gamma-api.polymarket.com"
HL_INFO_API = "https://api.hyperliquid.xyz/info"
BINANCE_FAPI = "https://fapi.binance.com/fapi/v1"

DEFAULT_PM_MARKETS = int(os.environ.get("SPACEX_PM_MARKET_LIMIT", "12"))
PM_TRADE_PAGE_LIMIT = 500
PM_TRADE_MAX_PAGES = 7  # Polymarket data API rejects historical activity offsets above 3000.
DEFAULT_HL_COINS = ("vntl:SPACEX",)
DEFAULT_TIMEOUT = 12
REFRESH_MIN_INTERVAL = 45
DEFAULT_AUTO_REFRESH_INTERVAL = 300
DEFAULT_STALE_AFTER_SECONDS = 900
USER_AGENT = "Mozilla/5.0 (compatible; spacex-wallet-dashboard/0.1)"
SPACEX_FULLY_DILUTED_SHARES_B = 11.87
