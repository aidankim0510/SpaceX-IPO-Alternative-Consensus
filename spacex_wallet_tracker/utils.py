from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from typing import Any

from .config import SPACEX_FULLY_DILUTED_SHARES_B


def num(value: Any, default: float | None = 0.0) -> float | None:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def ts_iso(ts: int | float | None, ms: bool = False) -> str:
    if not ts:
        return ""
    value = float(ts) / 1000 if ms else float(ts)
    return datetime.fromtimestamp(value, tz=timezone.utc).strftime("%Y-%m-%d %H:%M")


def json_loads(value: Any, fallback: Any) -> Any:
    if isinstance(value, (list, dict)):
        return value
    try:
        return json.loads(value or "")
    except Exception:
        return fallback


def valuation_b_to_share_price(value: Any) -> float | None:
    if value is None:
        return None
    return float(num(value) or 0.0) / SPACEX_FULLY_DILUTED_SHARES_B


def fmt_money(value: Any) -> str:
    if value is None:
        return "n/a"
    n = float(num(value) or 0.0)
    return f"${n:,.0f}" if abs(n) >= 100 else f"${n:,.2f}"


def fmt_num(value: Any, digits: int = 2) -> str:
    if value is None:
        return "n/a"
    return f"{float(num(value) or 0.0):,.{digits}f}"


def short_addr(addr: str) -> str:
    return f"{addr[:6]}...{addr[-4:]}" if len(addr) > 14 else addr


def cell(value: Any) -> str:
    return html.escape(str(value))


def normalize_base_path(value: str | None) -> str:
    value = (value or "").strip()
    if not value or value == "/":
        return ""
    return "/" + value.strip("/")


def prefix_url(base_path: str, path: str) -> str:
    base = normalize_base_path(base_path)
    clean_path = "/" + path.lstrip("/")
    return f"{base}{clean_path}"

