from __future__ import annotations

from spacex_wallet_tracker.aggregation import (
    aggregate_hyperliquid_fills,
    aggregate_polymarket_trades,
    find_wallet_overlap,
    merge_hyperliquid_positions,
)
from spacex_wallet_tracker.app import main
from spacex_wallet_tracker.collector import DataCollector
from spacex_wallet_tracker.config import DEFAULT_HL_COINS
from spacex_wallet_tracker.rendering import render_dashboard
from spacex_wallet_tracker.server import create_server, find_free_port, make_handler
from spacex_wallet_tracker.state import DashboardState
from spacex_wallet_tracker.utils import (
    fmt_money as _fmt_money,
    normalize_base_path,
    prefix_url,
    valuation_b_to_share_price,
)


if __name__ == "__main__":
    main()
