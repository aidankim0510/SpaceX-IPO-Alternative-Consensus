from __future__ import annotations

from typing import Any

from .utils import num, ts_iso, valuation_b_to_share_price


def aggregate_polymarket_trades(
    trades: list[dict[str, Any]],
    current_prices: dict[tuple[str, str], float] | None = None,
) -> list[dict[str, Any]]:
    current_prices = current_prices or {}
    grouped: dict[tuple[str, str, str, str], dict[str, Any]] = {}

    for trade in trades:
        wallet = (trade.get("proxyWallet") or trade.get("wallet") or "").lower()
        condition_id = (trade.get("conditionId") or "").lower()
        outcome = str(trade.get("outcome") or "")
        if not wallet or not condition_id or not outcome:
            continue
        key = (wallet, condition_id, outcome, str(trade.get("slug") or ""))
        row = grouped.setdefault(
            key,
            {
                "wallet": wallet,
                "condition_id": condition_id,
                "slug": trade.get("slug") or "",
                "title": trade.get("title") or trade.get("question") or "",
                "outcome": outcome,
                "buy_shares": 0.0,
                "sell_shares": 0.0,
                "buy_usdc": 0.0,
                "sell_usdc": 0.0,
                "last_ts": 0,
                "last_trade_price": None,
                "name": trade.get("name") or trade.get("pseudonym") or "",
            },
        )

        size = float(num(trade.get("size")) or 0.0)
        price = float(num(trade.get("price")) or 0.0)
        usdc = size * price
        side = str(trade.get("side") or "").upper()
        if side == "BUY":
            row["buy_shares"] += size
            row["buy_usdc"] += usdc
        elif side == "SELL":
            row["sell_shares"] += size
            row["sell_usdc"] += usdc
        ts = int(num(trade.get("timestamp")) or 0)
        if ts >= int(row["last_ts"]):
            row["last_trade_price"] = price
        row["last_ts"] = max(int(row["last_ts"]), ts)

    positions: list[dict[str, Any]] = []
    for row in grouped.values():
        net_shares = row["buy_shares"] - row["sell_shares"]
        net_cost = row["buy_usdc"] - row["sell_usdc"]
        gross_usdc = row["buy_usdc"] + row["sell_usdc"]
        current = current_prices.get((row["condition_id"], row["outcome"]))
        if current is None and row.get("last_trade_price") is not None:
            current = float(row["last_trade_price"])
        mtm_value = net_shares * current if current is not None else 0.0
        avg_entry = net_cost / net_shares if abs(net_shares) > 1e-12 else 0.0
        positions.append(
            {
                **row,
                "net_shares": net_shares,
                "net_cost": net_cost,
                "gross_usdc": gross_usdc,
                "avg_entry": avg_entry,
                "current_price": current,
                "mtm_value": mtm_value,
                "unrealized_pnl": mtm_value - net_cost if current is not None else 0.0,
                "last_time": ts_iso(row["last_ts"]),
            }
        )

    positions.sort(key=lambda r: abs(r["net_cost"]), reverse=True)
    return positions


def aggregate_hyperliquid_fills(fills: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    for fill in fills:
        wallet = (fill.get("user") or fill.get("wallet") or "").lower()
        coin = str(fill.get("coin") or "")
        if not wallet or not coin:
            continue
        row = grouped.setdefault(
            (wallet, coin),
            {
                "wallet": wallet,
                "coin": coin,
                "open_long_notional": 0.0,
                "open_short_notional": 0.0,
                "close_long_notional": 0.0,
                "close_short_notional": 0.0,
                "open_long_size": 0.0,
                "open_short_size": 0.0,
                "close_long_size": 0.0,
                "close_short_size": 0.0,
                "closed_pnl": 0.0,
                "fees": 0.0,
                "fills": 0,
                "last_ts": 0,
            },
        )
        size = float(num(fill.get("sz")) or 0.0)
        notional = size * float(num(fill.get("px")) or 0.0)
        direction = str(fill.get("dir") or "")
        if direction == "Open Long":
            row["open_long_notional"] += notional
            row["open_long_size"] += size
        elif direction == "Open Short":
            row["open_short_notional"] += notional
            row["open_short_size"] += size
        elif direction == "Close Long":
            row["close_long_notional"] += notional
            row["close_long_size"] += size
        elif direction == "Close Short":
            row["close_short_notional"] += notional
            row["close_short_size"] += size
        row["closed_pnl"] += float(num(fill.get("closedPnl")) or 0.0)
        row["fees"] += float(num(fill.get("fee")) or 0.0)
        row["fills"] += 1
        row["last_ts"] = max(int(row["last_ts"]), int(num(fill.get("time")) or 0))

    rows = []
    for row in grouped.values():
        row["last_time"] = ts_iso(row["last_ts"], ms=True)
        row["gross_notional"] = (
            row["open_long_notional"]
            + row["open_short_notional"]
            + row["close_long_notional"]
            + row["close_short_notional"]
        )
        row["avg_open_long_valuation_b"] = (
            row["open_long_notional"] / row["open_long_size"] if row["open_long_size"] else None
        )
        row["avg_open_short_valuation_b"] = (
            row["open_short_notional"] / row["open_short_size"] if row["open_short_size"] else None
        )
        row["avg_open_long_share_px"] = valuation_b_to_share_price(row["avg_open_long_valuation_b"])
        row["avg_open_short_share_px"] = valuation_b_to_share_price(row["avg_open_short_valuation_b"])
        row["net_size"] = row["open_long_size"] + row["close_short_size"] - row["open_short_size"] - row["close_long_size"]
        rows.append(row)
    rows.sort(key=lambda r: r["gross_notional"], reverse=True)
    return rows


def merge_hyperliquid_positions(
    flow_rows: list[dict[str, Any]],
    current_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    for row in flow_rows:
        key = (row.get("wallet", "").lower(), str(row.get("coin") or ""))
        merged[key] = dict(row)
    for row in current_rows:
        key = (row.get("wallet", "").lower(), str(row.get("coin") or ""))
        target = merged.setdefault(
            key,
            {
                "wallet": row.get("wallet", ""),
                "coin": row.get("coin", ""),
                "open_long_notional": 0.0,
                "open_short_notional": 0.0,
                "close_long_notional": 0.0,
                "close_short_notional": 0.0,
                "open_long_size": 0.0,
                "open_short_size": 0.0,
                "close_long_size": 0.0,
                "close_short_size": 0.0,
                "closed_pnl": 0.0,
                "fees": 0.0,
                "fills": 0,
                "last_ts": 0,
                "last_time": "",
                "gross_notional": 0.0,
                "avg_open_long_valuation_b": None,
                "avg_open_short_valuation_b": None,
                "avg_open_long_share_px": None,
                "avg_open_short_share_px": None,
                "net_size": 0.0,
            },
        )
        target.update(row)
    rows = list(merged.values())
    rows.sort(
        key=lambda r: (
            abs(float(num(r.get("position_value")) or 0.0)),
            float(num(r.get("gross_notional")) or 0.0),
        ),
        reverse=True,
    )
    return rows


def find_wallet_overlap(pm_wallets: list[str], hl_wallets: list[str]) -> list[str]:
    return sorted({w.lower() for w in pm_wallets} & {w.lower() for w in hl_wallets})
