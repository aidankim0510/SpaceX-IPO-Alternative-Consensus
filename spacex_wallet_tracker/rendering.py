from __future__ import annotations

from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .config import PACKAGE_DIR
from .utils import fmt_money, fmt_num, prefix_url, short_addr, valuation_b_to_share_price


TEMPLATE_DIR = PACKAGE_DIR / "spacex_wallet_tracker" / "templates"
STATIC_DIR = PACKAGE_DIR / "spacex_wallet_tracker" / "static"

_ENV = Environment(
    loader=FileSystemLoader(str(TEMPLATE_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
)
_ENV.globals.update(
    fmt_money=fmt_money,
    fmt_num=fmt_num,
    short_addr=short_addr,
)


def dashboard_context(snapshot: dict[str, Any], base_path: str = "") -> dict[str, Any]:
    hl_market = snapshot.get("hl_market") or {}
    overlap = snapshot.get("overlap", [])
    source_errors = snapshot.get("source_errors") or []
    status_info = snapshot.get("status") or {}
    age_seconds = status_info.get("age_seconds")
    if age_seconds is None:
        age_label = "unknown age"
    elif age_seconds < 90:
        age_label = f"{age_seconds}s old"
    elif age_seconds < 7200:
        age_label = f"{age_seconds // 60}m old"
    else:
        age_label = f"{age_seconds // 3600}h old"
    freshness_label = "Refreshing" if status_info.get("refreshing") else "Fresh" if status_info.get("fresh") else "Stale"
    freshness_class = "refreshing" if status_info.get("refreshing") else "fresh" if status_info.get("fresh") else "stale"
    progress = status_info.get("progress") or {}
    return {
        "counts": snapshot.get("counts", {}),
        "pm_rows": snapshot.get("pm_positions", [])[:40],
        "hl_rows": snapshot.get("hl_positions", [])[:35],
        "hl_participants": snapshot.get("hl_participants", [])[:18],
        "hl_market": hl_market,
        "markets": snapshot.get("markets", [])[:45],
        "binance": snapshot.get("binance", []),
        "overlap_text": ", ".join(short_addr(x) for x in overlap) if overlap else "No exact address overlap in this refresh.",
        "source_errors": source_errors,
        "source_error_text": "; ".join(str(x) for x in source_errors[:5]),
        "mark_share": valuation_b_to_share_price(hl_market.get("mark_price")),
        "mid_share": valuation_b_to_share_price(hl_market.get("mid_price")),
        "oracle_share": valuation_b_to_share_price(hl_market.get("oracle_price")),
        "json_url": prefix_url(base_path, "/api/snapshot"),
        "status_url": prefix_url(base_path, "/api/status"),
        "health_url": prefix_url(base_path, "/healthz"),
        "refresh_url": prefix_url(base_path, "/refresh?async=1"),
        "static_url": prefix_url(base_path, "/static/dashboard.css"),
        "script_url": prefix_url(base_path, "/static/dashboard.js"),
        "status_info": status_info,
        "progress": progress,
        "age_label": age_label,
        "freshness_label": freshness_label,
        "freshness_class": freshness_class,
        "status": "Refreshing data..." if snapshot.get("refreshing") else f"Refreshed {snapshot.get('refreshed_at','')}",
    }


def render_dashboard(snapshot: dict[str, Any], base_path: str = "") -> str:
    template = _ENV.get_template("dashboard.html")
    return template.render(**dashboard_context(snapshot, base_path))
