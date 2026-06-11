import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from spacex_wallet_tracker.aggregation import (
    aggregate_hyperliquid_fills,
    aggregate_polymarket_trades,
    find_wallet_overlap,
    merge_hyperliquid_positions,
)
from spacex_wallet_tracker.collector import DataCollector
from spacex_wallet_tracker.config import DEFAULT_HL_COINS
from spacex_wallet_tracker.rendering import render_dashboard
from spacex_wallet_tracker.server import make_handler
from spacex_wallet_tracker.state import DashboardState
from spacex_wallet_tracker.utils import (
    fmt_money,
    prefix_url,
    valuation_b_to_share_price,
)

from spacex_wallet_dashboard import DEFAULT_HL_COINS as SHIM_DEFAULT_HL_COINS
from spacex_wallet_dashboard import _fmt_money


class DashboardAggregationTests(unittest.TestCase):
    def test_polymarket_aggregates_wallet_outcome_cost_and_mtm(self):
        trades = [
            {
                "proxyWallet": "0xabc",
                "side": "BUY",
                "conditionId": "0xcond",
                "slug": "space-x",
                "title": "SpaceX IPO",
                "outcome": "Yes",
                "size": 100,
                "price": 0.25,
                "timestamp": 1000,
            },
            {
                "proxyWallet": "0xabc",
                "side": "SELL",
                "conditionId": "0xcond",
                "slug": "space-x",
                "title": "SpaceX IPO",
                "outcome": "Yes",
                "size": 40,
                "price": 0.5,
                "timestamp": 2000,
            },
        ]

        positions = aggregate_polymarket_trades(trades, {("0xcond", "Yes"): 0.4})

        self.assertEqual(len(positions), 1)
        pos = positions[0]
        self.assertEqual(pos["wallet"], "0xabc")
        self.assertEqual(pos["net_shares"], 60)
        self.assertAlmostEqual(pos["net_cost"], 5.0)
        self.assertAlmostEqual(pos["avg_entry"], 0.0833333333)
        self.assertAlmostEqual(pos["mtm_value"], 24.0)
        self.assertAlmostEqual(pos["unrealized_pnl"], 19.0)

    def test_hyperliquid_aggregates_fills_by_direction(self):
        fills = [
            {
                "user": "0xdef",
                "coin": "BTC",
                "dir": "Open Long",
                "sz": "2",
                "px": "100",
                "closedPnl": "0",
                "fee": "-0.1",
                "time": 1000,
            },
            {
                "user": "0xdef",
                "coin": "BTC",
                "dir": "Close Long",
                "sz": "1",
                "px": "120",
                "closedPnl": "20",
                "fee": "-0.1",
                "time": 2000,
            },
        ]

        rows = aggregate_hyperliquid_fills(fills)

        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["wallet"], "0xdef")
        self.assertEqual(row["coin"], "BTC")
        self.assertAlmostEqual(row["open_long_notional"], 200.0)
        self.assertAlmostEqual(row["close_long_notional"], 120.0)
        self.assertAlmostEqual(row["closed_pnl"], 20.0)
        self.assertAlmostEqual(row["fees"], -0.2)

    def test_overlap_is_exact_case_insensitive_address_match(self):
        overlap = find_wallet_overlap(["0xAbC", "0x123"], ["0xabc", "0x999"])
        self.assertEqual(overlap, ["0xabc"])

    def test_prefix_url_keeps_dashboard_links_under_base_path(self):
        self.assertEqual(prefix_url("/spacex-wallet", "/api/snapshot"), "/spacex-wallet/api/snapshot")
        self.assertEqual(prefix_url("/spacex-wallet/", "/refresh"), "/spacex-wallet/refresh")
        self.assertEqual(prefix_url("", "/refresh"), "/refresh")

    def test_hyperliquid_default_tracks_spacex_hip3_market(self):
        self.assertEqual(DEFAULT_HL_COINS, ("vntl:SPACEX",))
        self.assertEqual(SHIM_DEFAULT_HL_COINS, DEFAULT_HL_COINS)

    def test_spacex_hip3_valuation_index_converts_to_share_price(self):
        self.assertAlmostEqual(valuation_b_to_share_price(2024), 170.514, places=3)

    def test_missing_money_formats_as_unavailable(self):
        self.assertEqual(fmt_money(None), "n/a")
        self.assertEqual(_fmt_money(None), "n/a")

    def test_polymarket_trade_fetch_paginates_until_short_batch(self):
        class Response:
            ok = True

            def __init__(self, rows):
                self.rows = rows

            def json(self):
                return self.rows

        class Session:
            def __init__(self):
                self.offsets = []

            def get(self, _url, params, timeout):
                self.offsets.append(params["offset"])
                if params["offset"] in (0, 500, 1000):
                    return Response([{"id": params["offset"]}] * 500)
                return Response([{"id": 1500}])

        collector = DataCollector()
        collector.session = Session()
        rows = collector.fetch_polymarket_trades([{"condition_id": "0xcond"}])

        self.assertEqual(collector.session.offsets, [0, 500, 1000, 1500])
        self.assertEqual(len(rows), 1501)

    def test_polymarket_trade_fetch_stops_at_api_offset_cap(self):
        class Response:
            ok = True

            def json(self):
                return [{"id": 1}] * 500

        class Session:
            def __init__(self):
                self.offsets = []

            def get(self, _url, params, timeout):
                self.offsets.append(params["offset"])
                return Response()

        collector = DataCollector()
        collector.session = Session()
        rows = collector.fetch_polymarket_trades([{"condition_id": "0xcond"}])

        self.assertEqual(collector.session.offsets, [0, 500, 1000, 1500, 2000, 2500, 3000])
        self.assertEqual(len(rows), 3500)
        self.assertTrue(any("3000-offset API cap" in err for err in collector.source_errors))

    def test_market_loader_falls_back_to_packaged_snapshot_when_index_missing(self):
        collector = DataCollector(markets_index=Path("/tmp/definitely_missing_markets_index.parquet"))
        collector.fetch_live_spacex_markets = lambda _limit: []
        rows = collector.load_spacex_markets(2)

        self.assertEqual(len(rows), 2)
        self.assertIn("slug", rows[0])
        self.assertTrue(any("markets index" in err for err in collector.source_errors))

    def test_live_gamma_market_discovery_filters_spacex_ipo_markets(self):
        class Response:
            ok = True

            def json(self):
                return [
                    {
                        "conditionId": "0xspace",
                        "slug": "will-spacex-list-on-nasdaq",
                        "question": "Will SpaceX list on NASDAQ?",
                        "active": True,
                        "closed": False,
                        "clobTokenIds": '["yes-token", "no-token"]',
                        "volume": "100",
                        "volume24hr": "7",
                        "liquidity": "30",
                        "updatedAt": "2026-06-11T00:00:00Z",
                    },
                    {
                        "conditionId": "0xother",
                        "slug": "new-rihanna-album",
                        "question": "New Rihanna album before GTA VI?",
                        "active": True,
                        "closed": False,
                    },
                ]

        class Session:
            def __init__(self):
                self.params = []

            def get(self, _url, params, timeout):
                self.params.append(params)
                return Response()

        collector = DataCollector()
        collector.session = Session()

        rows = collector.fetch_live_spacex_markets(5)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["condition_id"], "0xspace")
        self.assertEqual(rows[0]["asset_id_0"], "yes-token")
        self.assertEqual(rows[0]["market_source"], "gamma-live")

    def test_hyperliquid_current_positions_parse_clearinghouse_state(self):
        class Response:
            ok = True

            def json(self):
                return {
                    "assetPositions": [
                        {
                            "position": {
                                "coin": "vntl:SPACEX",
                                "szi": "-2",
                                "entryPx": "2024",
                                "positionValue": "4048",
                                "unrealizedPnl": "12.5",
                                "marginUsed": "100",
                            },
                            "leverage": {"type": "isolated", "value": 3},
                        }
                    ]
                }

        class Session:
            def post(self, _url, json, timeout):
                self.request = json
                return Response()

        collector = DataCollector()
        collector.session = Session()
        rows = collector.fetch_hyperliquid_current_positions(["0xABC"])

        self.assertEqual(rows[0]["wallet"], "0xabc")
        self.assertEqual(rows[0]["coin"], "vntl:SPACEX")
        self.assertEqual(rows[0]["current_side"], "Short")
        self.assertAlmostEqual(rows[0]["current_size"], -2.0)
        self.assertAlmostEqual(rows[0]["entry_share_px"], 170.514, places=3)

    def test_hyperliquid_merge_keeps_flow_and_current_position(self):
        merged = merge_hyperliquid_positions(
            [{"wallet": "0xabc", "coin": "vntl:SPACEX", "gross_notional": 50, "net_size": 1}],
            [{"wallet": "0xABC", "coin": "vntl:SPACEX", "current_size": 2, "position_value": 100}],
        )

        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["gross_notional"], 50)
        self.assertEqual(merged[0]["current_size"], 2)

    def test_dashboard_state_loads_packaged_snapshot_shape(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "snapshot.json"
            path.write_text('{"refreshed_at":"saved","counts":{"pm_markets":1}}', encoding="utf-8")

            state = DashboardState()
            self.assertTrue(state.load_snapshot_file(path))

        self.assertEqual(state.get()["refreshed_at"], "saved")
        self.assertEqual(state.get()["counts"]["pm_markets"], 1)
        self.assertEqual(state.get()["source_errors"], [])

    def test_dashboard_status_marks_old_snapshot_stale(self):
        state = DashboardState(stale_after_seconds=1)
        state.snapshot = {"refreshed_at": "2026-01-01 00:00:00 UTC", "counts": {}, "source_errors": ["x"]}
        state.last_success_ts = 0

        status = state.status()

        self.assertFalse(status["fresh"])
        self.assertTrue(status["stale"])
        self.assertEqual(status["source_error_count"], 1)

    def test_dashboard_template_links_static_css_under_base_path(self):
        html = render_dashboard({"counts": {}, "hl_market": {}}, "/spacex-wallet")

        self.assertIn('href="/spacex-wallet/static/dashboard.css"', html)
        self.assertIn('src="/spacex-wallet/static/dashboard.js"', html)
        self.assertIn('href="/spacex-wallet/api/status"', html)
        self.assertIn('data-status-url="/spacex-wallet/api/status"', html)
        self.assertIn("SpaceX Wallet Tracker", html)

    def test_handler_recognizes_refresh_api_under_base_path(self):
        handler = make_handler(DashboardState(), "/spacex-wallet")

        self.assertEqual(handler._strip_base_path(handler, "/spacex-wallet/api/refresh"), "/api/refresh")

    def test_dashboard_template_shows_progress_while_refreshing(self):
        html = render_dashboard(
            {
                "counts": {},
                "hl_market": {},
                "refreshing": True,
                "status": {"refreshing": True, "progress": {"message": "Fetching trades"}},
            },
            "/spacex-wallet",
        )

        self.assertIn("Fetching trades", html)
        self.assertIn("refresh progress", html)

    def test_server_serves_static_css(self):
        handler_cls = make_handler(DashboardState(), "/spacex-wallet")
        calls = {}
        handler = object.__new__(handler_cls)

        def fake_send(content, content_type="text/html; charset=utf-8", status=200):
            calls["content"] = content
            calls["content_type"] = content_type
            calls["status"] = status

        handler._send = fake_send
        handler._send_static("/static/dashboard.css")

        self.assertEqual(calls["status"], 200)
        self.assertEqual(calls["content_type"], "text/css")
        self.assertIn(b"color-scheme", calls["content"])

    def test_server_serves_static_js(self):
        handler_cls = make_handler(DashboardState(), "/spacex-wallet")
        calls = {}
        handler = object.__new__(handler_cls)

        def fake_send(content, content_type="text/html; charset=utf-8", status=200):
            calls["content"] = content
            calls["content_type"] = content_type
            calls["status"] = status

        handler._send = fake_send
        handler._send_static("/static/dashboard.js")

        self.assertEqual(calls["status"], 200)
        self.assertIn(calls["content_type"], ("text/javascript", "application/javascript"))
        self.assertIn(b"setInterval", calls["content"])

    def test_health_and_status_payloads_are_json(self):
        state = DashboardState()
        handler_cls = make_handler(state, "/spacex-wallet")
        calls = []
        handler = object.__new__(handler_cls)

        def fake_send(content, content_type="text/html; charset=utf-8", status=200):
            calls.append((content, content_type, status))

        handler._send = fake_send
        handler.path = "/spacex-wallet/api/status"
        handler.do_GET()
        handler.path = "/spacex-wallet/healthz"
        handler.do_GET()

        self.assertEqual(calls[0][1], "application/json; charset=utf-8")
        self.assertEqual(calls[1][1], "application/json; charset=utf-8")
        self.assertIn(b'"refreshing"', calls[0][0])
        self.assertIn(calls[1][2], (200, 503))


if __name__ == "__main__":
    unittest.main()
