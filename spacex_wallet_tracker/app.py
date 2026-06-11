from __future__ import annotations

import argparse
import os
from pathlib import Path

from .config import DEFAULT_AUTO_REFRESH_INTERVAL, DEFAULT_SNAPSHOT_FILE, DEFAULT_STALE_AFTER_SECONDS
from .server import create_server, find_free_port
from .state import DashboardState
from .utils import normalize_base_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--base-path", default=os.environ.get("SPACEX_DASHBOARD_BASE", ""))
    parser.add_argument("--snapshot-file", default=os.environ.get("SPACEX_DASHBOARD_SNAPSHOT", str(DEFAULT_SNAPSHOT_FILE)))
    parser.add_argument(
        "--auto-refresh-seconds",
        type=int,
        default=int(os.environ["SPACEX_AUTO_REFRESH_SECONDS"]) if os.environ.get("SPACEX_AUTO_REFRESH_SECONDS") else None,
        help=f"Background refresh interval. Defaults to {DEFAULT_AUTO_REFRESH_INTERVAL} in live mode and 0 with --no-initial-refresh.",
    )
    parser.add_argument(
        "--stale-after-seconds",
        type=int,
        default=int(os.environ.get("SPACEX_STALE_AFTER_SECONDS", str(DEFAULT_STALE_AFTER_SECONDS))),
    )
    parser.add_argument("--no-initial-refresh", action="store_true")
    parser.add_argument(
        "--initial-refresh-async",
        action="store_true",
        help="Serve the saved snapshot immediately and rebuild live data in the background.",
    )
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    base_path = normalize_base_path(args.base_path)
    port = args.port or find_free_port()
    auto_refresh_seconds = (
        args.auto_refresh_seconds
        if args.auto_refresh_seconds is not None
        else 0
        if args.no_initial_refresh
        else DEFAULT_AUTO_REFRESH_INTERVAL
    )
    state = DashboardState(stale_after_seconds=args.stale_after_seconds)
    server = create_server(args.host, port, state, base_path)
    if (args.no_initial_refresh or args.initial_refresh_async) and args.snapshot_file:
        state.load_snapshot_file(Path(args.snapshot_file))
    if args.initial_refresh_async:
        print("Serving saved snapshot immediately; building live snapshot in the background...")
        state.refresh_async(force=True)
    elif not args.no_initial_refresh:
        print("Building initial live snapshot; this can take a minute...")
        state.refresh()
        print(f"Initial live snapshot built: {state.status().get('refreshed_at')}")
    if auto_refresh_seconds:
        state.start_auto_refresh(auto_refresh_seconds)
    print(f"SpaceX wallet dashboard: http://127.0.0.1:{port}{base_path or '/'}")
    server.serve_forever()


if __name__ == "__main__":
    main()
