from __future__ import annotations

import json
import time
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

import requests

from .aggregation import (
    aggregate_hyperliquid_fills,
    aggregate_polymarket_trades,
    find_wallet_overlap,
    merge_hyperliquid_positions,
)
from .config import (
    BINANCE_FAPI,
    DEFAULT_HL_COINS,
    DEFAULT_PM_MARKETS,
    DEFAULT_SNAPSHOT_FILE,
    DEFAULT_TIMEOUT,
    HL_INFO_API,
    MARKETS_INDEX,
    PM_DATA_API,
    PM_GAMMA_API,
    PM_TRADE_MAX_PAGES,
    PM_TRADE_PAGE_LIMIT,
    USER_AGENT,
)
from .utils import json_loads, num, ts_iso, valuation_b_to_share_price


GAMMA_MARKET_SEARCH_PAGES = 100
GAMMA_MARKET_SEARCH_LIMIT = 100


class DataCollector:
    def __init__(self, markets_index: Any = MARKETS_INDEX) -> None:
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})
        self.source_errors: list[str] = []
        self.progress: dict[str, Any] = {"phase": "idle", "message": ""}
        self.markets_index = markets_index

    def _record_error(self, source: str, exc: Any) -> None:
        self.source_errors.append(f"{source}: {exc}")

    def _set_progress(self, phase: str, message: str = "") -> None:
        self.progress = {"phase": phase, "message": message}

    def load_snapshot_markets(self, limit: int = DEFAULT_PM_MARKETS) -> list[dict[str, Any]]:
        try:
            with DEFAULT_SNAPSHOT_FILE.open("r", encoding="utf-8") as fh:
                snapshot = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            self._record_error("market fallback snapshot", exc)
            return []
        markets = snapshot.get("markets") if isinstance(snapshot, dict) else []
        if not isinstance(markets, list):
            return []
        return [dict(row) for row in markets[:limit] if isinstance(row, dict)]

    def market_matches_spacex_ipo(self, market: dict[str, Any]) -> bool:
        text = " ".join(
            str(market.get(key) or "")
            for key in ("slug", "event_slug", "event_title", "question", "description", "title")
        ).lower()
        spacex = any(token in text for token in ("spacex", "space x", "space-x", "spcx"))
        ipoish = any(
            token in text
            for token in (
                "ipo",
                "initial public offering",
                "ticker",
                "market cap",
                "valuation",
                "raise",
                "underwriter",
                "list on",
                "public ticker",
            )
        )
        return spacex and ipoish

    def normalize_gamma_market(self, raw: dict[str, Any]) -> dict[str, Any]:
        condition_id = (raw.get("conditionId") or raw.get("condition_id") or raw.get("market_id") or "").lower()
        token_ids = json_loads(raw.get("clobTokenIds"), [])
        return {
            "market_id": condition_id or str(raw.get("id") or ""),
            "condition_id": condition_id,
            "slug": raw.get("slug") or "",
            "event_title": raw.get("groupItemTitle") or raw.get("eventTitle") or raw.get("title") or raw.get("question") or "",
            "question": raw.get("question") or raw.get("title") or "",
            "status": "active" if raw.get("active") and not raw.get("closed") else str(raw.get("status") or ""),
            "asset_id_0": token_ids[0] if len(token_ids) > 0 else raw.get("asset_id_0"),
            "asset_id_1": token_ids[1] if len(token_ids) > 1 else raw.get("asset_id_1"),
            "trades_from": raw.get("startDate") or raw.get("trades_from") or "",
            "trades_to": raw.get("updatedAt") or raw.get("trades_to") or "",
            "volume": num(raw.get("volume")),
            "volume24hr": num(raw.get("volume24hr")),
            "liquidity": num(raw.get("liquidity")),
            "market_source": "gamma-live",
        }

    def fetch_live_spacex_markets(self, limit: int = DEFAULT_PM_MARKETS) -> list[dict[str, Any]]:
        rows_by_condition: dict[str, dict[str, Any]] = {}
        for page in range(GAMMA_MARKET_SEARCH_PAGES):
            try:
                res = self.session.get(
                    f"{PM_GAMMA_API}/markets",
                    params={
                        "active": "true",
                        "closed": "false",
                        "limit": GAMMA_MARKET_SEARCH_LIMIT,
                        "offset": page * GAMMA_MARKET_SEARCH_LIMIT,
                    },
                    timeout=DEFAULT_TIMEOUT,
                )
                batch = res.json() if res.ok else []
                if not res.ok:
                    self._record_error("polymarket gamma market discovery", f"HTTP {res.status_code}")
                    break
            except Exception as exc:
                self._record_error("polymarket gamma market discovery", exc)
                break
            if not isinstance(batch, list) or not batch:
                break
            for raw in batch:
                if not isinstance(raw, dict) or not self.market_matches_spacex_ipo(raw):
                    continue
                row = self.normalize_gamma_market(raw)
                key = row.get("condition_id") or row.get("market_id") or row.get("slug")
                if key:
                    rows_by_condition[str(key)] = row
            if len(batch) < GAMMA_MARKET_SEARCH_LIMIT:
                break
        rows = list(rows_by_condition.values())
        rows.sort(key=lambda r: (float(num(r.get("volume24hr")) or 0.0), float(num(r.get("volume")) or 0.0)), reverse=True)
        return rows[:limit]

    def load_spacex_markets(self, limit: int = DEFAULT_PM_MARKETS) -> list[dict[str, Any]]:
        live_rows = self.fetch_live_spacex_markets(limit)
        if live_rows:
            return live_rows
        if not self.markets_index.exists():
            self._record_error("markets index", f"{self.markets_index} not found; using packaged snapshot markets")
            return self.load_snapshot_markets(limit)
        try:
            import polars as pl
        except ImportError as exc:
            self._record_error("markets index", f"{exc}; using packaged snapshot markets")
            return self.load_snapshot_markets(limit)

        lf = pl.scan_parquet(str(self.markets_index))
        text = pl.concat_str(
            [
                pl.col(c).fill_null("")
                for c in ["slug", "event_slug", "event_title", "question", "description"]
            ],
            separator=" ",
        ).str.to_lowercase()
        spacex = text.str.contains(r"(spacex|space\s*x|space-x|spcx)")
        ipoish = text.str.contains(
            r"(ipo|initial public offering|ticker|market cap|valuation|raise|underwriter|list on|public ticker)"
        )
        df = (
            lf.with_columns(text.alias("_text"))
            .filter(spacex & ipoish & (pl.col("status") == "active"))
            .select(
                [
                    "market_id",
                    "slug",
                    "event_title",
                    "question",
                    "status",
                    "asset_id_0",
                    "asset_id_1",
                    "trades_from",
                    "trades_to",
                ]
            )
            .collect()
        )
        rows = df.to_dicts()
        for row in rows:
            row["market_source"] = "markets-index"
        rows.sort(key=lambda r: ((r.get("trades_to") or ""), (r.get("event_title") or "")), reverse=True)
        return rows[:limit]

    def fetch_gamma_prices(self, markets: list[dict[str, Any]]) -> dict[tuple[str, str], float]:
        prices: dict[tuple[str, str], float] = {}
        for market in markets:
            slug = market.get("slug")
            if not slug:
                continue
            try:
                res = self.session.get(
                    f"{PM_GAMMA_API}/markets",
                    params={"slug": slug},
                    timeout=DEFAULT_TIMEOUT,
                )
                data = res.json() if res.ok else []
                if not res.ok:
                    self._record_error("polymarket gamma", f"HTTP {res.status_code} for {slug}")
            except Exception as exc:
                self._record_error("polymarket gamma", exc)
                continue
            if not isinstance(data, list) or not data:
                continue
            raw = data[0]
            condition_id = (raw.get("conditionId") or market.get("market_id") or "").lower()
            outcomes = json_loads(raw.get("outcomes"), [])
            outcome_prices = json_loads(raw.get("outcomePrices"), [])
            market["volume"] = num(raw.get("volume"))
            market["volume24hr"] = num(raw.get("volume24hr"))
            market["liquidity"] = num(raw.get("liquidity"))
            market["condition_id"] = condition_id
            for outcome, price in zip(outcomes, outcome_prices):
                prices[(condition_id, str(outcome))] = float(num(price) or 0.0)
        return prices

    def fetch_polymarket_trades(self, markets: list[dict[str, Any]]) -> list[dict[str, Any]]:
        trades: list[dict[str, Any]] = []
        capped_markets = 0
        for market in markets:
            condition_id = (market.get("condition_id") or market.get("market_id") or "").lower()
            if not condition_id:
                continue
            for page in range(PM_TRADE_MAX_PAGES):
                offset = page * PM_TRADE_PAGE_LIMIT
                try:
                    res = self.session.get(
                        f"{PM_DATA_API}/trades",
                        params={"market": condition_id, "limit": PM_TRADE_PAGE_LIMIT, "offset": offset},
                        timeout=DEFAULT_TIMEOUT,
                    )
                    batch = res.json() if res.ok else []
                    if not res.ok:
                        self._record_error("polymarket trades", f"HTTP {res.status_code} for {condition_id}")
                except Exception as exc:
                    self._record_error("polymarket trades", exc)
                    break
                if not isinstance(batch, list) or not batch:
                    break
                trades.extend(batch)
                if len(batch) < PM_TRADE_PAGE_LIMIT:
                    break
                time.sleep(0.05)
            else:
                capped_markets += 1
        if capped_markets:
            self._record_error(
                "polymarket trades",
                f"reached Polymarket 3000-offset API cap for {capped_markets} markets; position math uses available recent history",
            )
        return trades

    def fetch_hyperliquid_recent(self, coins: tuple[str, ...] = DEFAULT_HL_COINS) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        participants: dict[str, dict[str, Any]] = defaultdict(lambda: {"wallet": "", "coins": set(), "notional": 0.0, "trades": 0})
        for coin in coins:
            try:
                res = self.session.post(
                    HL_INFO_API,
                    json={"type": "recentTrades", "coin": coin},
                    timeout=DEFAULT_TIMEOUT,
                )
                batch = res.json() if res.ok else []
                if not res.ok:
                    self._record_error("hyperliquid recentTrades", f"HTTP {res.status_code} for {coin}")
            except Exception as exc:
                self._record_error("hyperliquid recentTrades", exc)
                continue
            if not isinstance(batch, list):
                continue
            for trade in batch[:120]:
                notional = float(num(trade.get("px")) or 0.0) * float(num(trade.get("sz")) or 0.0)
                for user in trade.get("users") or []:
                    wallet = str(user).lower()
                    if not wallet:
                        continue
                    row = participants[wallet]
                    row["wallet"] = wallet
                    row["coins"].add(coin)
                    row["notional"] += notional
                    row["trades"] += 1

        ranked = sorted(participants.values(), key=lambda r: r["notional"], reverse=True)[:18]
        fills: list[dict[str, Any]] = []
        for participant in ranked:
            wallet = participant["wallet"]
            try:
                res = self.session.post(
                    HL_INFO_API,
                    json={"type": "userFills", "user": wallet},
                    timeout=DEFAULT_TIMEOUT,
                )
                batch = res.json() if res.ok else []
                if not res.ok:
                    self._record_error("hyperliquid userFills", f"HTTP {res.status_code} for {wallet}")
            except Exception as exc:
                self._record_error("hyperliquid userFills", exc)
                continue
            if not isinstance(batch, list):
                continue
            for fill in batch[:400]:
                if fill.get("coin") in coins:
                    fill["user"] = wallet
                    fills.append(fill)
        for row in ranked:
            row["coins"] = ", ".join(sorted(row["coins"]))
        return ranked, aggregate_hyperliquid_fills(fills)

    def fetch_hyperliquid_current_positions(
        self,
        wallets: list[str],
        coins: tuple[str, ...] = DEFAULT_HL_COINS,
    ) -> list[dict[str, Any]]:
        wanted = set(coins)
        rows: list[dict[str, Any]] = []
        for wallet in sorted({w.lower() for w in wallets if w}):
            try:
                res = self.session.post(
                    HL_INFO_API,
                    json={"type": "clearinghouseState", "user": wallet},
                    timeout=DEFAULT_TIMEOUT,
                )
                data = res.json() if res.ok else {}
                if not res.ok:
                    self._record_error("hyperliquid clearinghouseState", f"HTTP {res.status_code} for {wallet}")
            except Exception as exc:
                self._record_error("hyperliquid clearinghouseState", exc)
                continue
            if not isinstance(data, dict):
                continue
            for asset in data.get("assetPositions") or []:
                position = asset.get("position") if isinstance(asset, dict) else None
                if not isinstance(position, dict):
                    continue
                coin = str(position.get("coin") or "")
                if coin not in wanted:
                    continue
                size = float(num(position.get("szi")) or 0.0)
                if abs(size) <= 1e-12:
                    continue
                entry_valuation_b = num(position.get("entryPx"), default=None)
                position_value = float(num(position.get("positionValue")) or 0.0)
                rows.append(
                    {
                        "wallet": wallet,
                        "coin": coin,
                        "current_size": size,
                        "current_side": "Long" if size > 0 else "Short",
                        "entry_valuation_b": entry_valuation_b,
                        "entry_share_px": valuation_b_to_share_price(entry_valuation_b),
                        "position_value": position_value,
                        "unrealized_pnl": num(position.get("unrealizedPnl")),
                        "return_on_equity": num(position.get("returnOnEquity"), default=None),
                        "margin_used": num(position.get("marginUsed")),
                        "liquidation_px": num(position.get("liquidationPx"), default=None),
                        "leverage": asset.get("leverage"),
                    }
                )
        rows.sort(key=lambda r: abs(r["position_value"]), reverse=True)
        return rows

    def fetch_hyperliquid_market_context(self) -> dict[str, Any]:
        try:
            data = self.session.post(
                HL_INFO_API,
                json={"type": "metaAndAssetCtxs", "dex": "vntl"},
                timeout=DEFAULT_TIMEOUT,
            ).json()
        except Exception as exc:
            self._record_error("hyperliquid metaAndAssetCtxs", exc)
            return {}
        if not isinstance(data, list) or len(data) != 2:
            return {}
        meta, contexts = data
        universe = meta.get("universe", []) if isinstance(meta, dict) else []
        for idx, asset in enumerate(universe):
            if asset.get("name") == "vntl:SPACEX" and idx < len(contexts):
                ctx = contexts[idx]
                return {
                    "coin": "vntl:SPACEX",
                    "mark_price": num(ctx.get("markPx")),
                    "mid_price": num(ctx.get("midPx")),
                    "oracle_price": num(ctx.get("oraclePx")),
                    "open_interest": num(ctx.get("openInterest")),
                    "day_notional_volume": num(ctx.get("dayNtlVlm")),
                    "day_base_volume": num(ctx.get("dayBaseVlm")),
                    "funding": num(ctx.get("funding")),
                    "max_leverage": asset.get("maxLeverage"),
                    "margin_mode": asset.get("marginMode"),
                }
        return {}

    def fetch_binance_context(self, symbols: tuple[str, ...] = ("BTCUSDT", "ETHUSDT", "SOLUSDT")) -> list[dict[str, Any]]:
        rows = []
        for symbol in symbols:
            try:
                ticker = self.session.get(f"{BINANCE_FAPI}/ticker/24hr", params={"symbol": symbol}, timeout=DEFAULT_TIMEOUT).json()
                premium = self.session.get(f"{BINANCE_FAPI}/premiumIndex", params={"symbol": symbol}, timeout=DEFAULT_TIMEOUT).json()
            except Exception as exc:
                self._record_error("binance context", exc)
                continue
            rows.append(
                {
                    "symbol": symbol,
                    "last_price": num(ticker.get("lastPrice")),
                    "price_change_pct": num(ticker.get("priceChangePercent")),
                    "quote_volume": num(ticker.get("quoteVolume")),
                    "mark_price": num(premium.get("markPrice")),
                    "funding_rate": num(premium.get("lastFundingRate")),
                    "next_funding_time": ts_iso(int(num(premium.get("nextFundingTime")) or 0), ms=True),
                }
            )
        return rows

    def build_snapshot(self, pm_market_limit: int = DEFAULT_PM_MARKETS) -> dict[str, Any]:
        self.source_errors = []
        self._set_progress("markets", "Loading SpaceX Polymarket markets")
        markets = self.load_spacex_markets(pm_market_limit)
        self._set_progress("polymarket_prices", f"Fetching prices for {len(markets)} markets")
        prices = self.fetch_gamma_prices(markets)
        self._set_progress("polymarket_trades", f"Fetching trades for {len(markets)} markets")
        pm_trades = self.fetch_polymarket_trades(markets)
        self._set_progress("polymarket_aggregate", f"Aggregating {len(pm_trades)} Polymarket trades")
        pm_positions = aggregate_polymarket_trades(pm_trades, prices)
        self._set_progress("hyperliquid_recent", "Fetching Hyperliquid recent participants and fills")
        hl_participants, hl_positions = self.fetch_hyperliquid_recent()
        self._set_progress("hyperliquid_positions", f"Verifying {len(hl_participants)} Hyperliquid wallets")
        hl_current_positions = self.fetch_hyperliquid_current_positions([row["wallet"] for row in hl_participants])
        hl_positions = merge_hyperliquid_positions(hl_positions, hl_current_positions)
        self._set_progress("hyperliquid_market", "Fetching Hyperliquid market context")
        hl_market = self.fetch_hyperliquid_market_context()
        self._set_progress("binance", "Fetching Binance market context")
        binance = self.fetch_binance_context()
        self._set_progress("overlap", "Computing wallet overlap")
        overlap = find_wallet_overlap(
            [row["wallet"] for row in pm_positions],
            [row["wallet"] for row in hl_positions]
            + [row["wallet"] for row in hl_current_positions]
            + [row["wallet"] for row in hl_participants],
        )
        latest_pm_ts = max((int(num(row.get("last_ts")) or 0) for row in pm_positions), default=0)
        latest_hl_ts = max((int(num(row.get("last_ts")) or 0) for row in hl_positions), default=0)
        market_sources = sorted({str(row.get("market_source") or "unknown") for row in markets})
        if market_sources == ["markets-index"]:
            market_discovery = "markets-index candidates; Gamma live price/volume by slug"
        elif market_sources == ["gamma-live"]:
            market_discovery = "Gamma live market scan"
        else:
            market_discovery = ", ".join(market_sources) if market_sources else "none"
        snapshot = {
            "refreshed_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
            "markets": markets,
            "pm_positions": pm_positions,
            "hl_participants": hl_participants,
            "hl_positions": hl_positions,
            "hl_current_positions": hl_current_positions,
            "hl_market": hl_market,
            "binance": binance,
            "overlap": overlap,
            "source_freshness": {
                "backend_refreshed_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                "latest_polymarket_trade_at": ts_iso(latest_pm_ts),
                "latest_hyperliquid_flow_at": ts_iso(latest_hl_ts, ms=True),
                "market_discovery": market_discovery,
                "chart_feed": "TradingView embed; independent from dashboard refresh",
            },
            "source_errors": list(self.source_errors),
            "counts": {
                "pm_markets": len(markets),
                "pm_trades": len(pm_trades),
                "pm_wallet_positions": len(pm_positions),
                "hl_participants": len(hl_participants),
                "hl_wallet_positions": len(hl_positions),
                "hl_current_positions": len(hl_current_positions),
                "overlap": len(overlap),
            },
        }
        self._set_progress("idle", "")
        return snapshot
