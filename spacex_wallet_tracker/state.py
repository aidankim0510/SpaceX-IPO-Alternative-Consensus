from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .collector import DataCollector
from .config import DEFAULT_STALE_AFTER_SECONDS, REFRESH_MIN_INTERVAL


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def parse_snapshot_time(value: Any) -> float | None:
    if not value or not isinstance(value, str):
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S UTC", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=timezone.utc).timestamp()
        except ValueError:
            continue
    return None


class DashboardState:
    def __init__(
        self,
        collector: DataCollector | None = None,
        *,
        stale_after_seconds: int = DEFAULT_STALE_AFTER_SECONDS,
    ) -> None:
        self.collector = collector or DataCollector()
        self.snapshot: dict[str, Any] = {"refreshed_at": "not loaded", "counts": {}}
        self.lock = threading.Lock()
        self.refreshing = False
        self.last_refresh_ts = 0.0
        self.last_success_ts = 0.0
        self.last_attempt_ts = 0.0
        self.last_failure_ts = 0.0
        self.last_error = ""
        self.stale_after_seconds = stale_after_seconds

    def load_snapshot_file(self, path: Path) -> bool:
        try:
            with path.open("r", encoding="utf-8") as fh:
                snapshot = json.load(fh)
        except OSError:
            return False
        except json.JSONDecodeError as exc:
            with self.lock:
                self.snapshot = {
                    **self.snapshot,
                    "error": f"failed to load snapshot {path}: {exc}",
                    "source_errors": [f"snapshot load: {exc}"],
                    "refreshed_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                }
            return False
        if not isinstance(snapshot, dict):
            return False
        snapshot.setdefault("source_errors", [])
        loaded_ts = parse_snapshot_time(snapshot.get("refreshed_at"))
        with self.lock:
            self.snapshot = snapshot
            if loaded_ts:
                self.last_success_ts = loaded_ts
        return True

    def _apply_build(self) -> None:
        now = time.time()
        with self.lock:
            self.last_attempt_ts = now
        try:
            snapshot = self.collector.build_snapshot()
        except Exception as exc:
            with self.lock:
                self.last_failure_ts = time.time()
                self.last_error = str(exc)
                self.snapshot = {
                    **self.snapshot,
                    "error": str(exc),
                    "last_failed_at": utc_now().strftime("%Y-%m-%d %H:%M:%S UTC"),
                }
            raise
        else:
            with self.lock:
                self.last_success_ts = parse_snapshot_time(snapshot.get("refreshed_at")) or time.time()
                self.last_error = ""
                snapshot["refreshing"] = False
                self.snapshot = snapshot
        finally:
            with self.lock:
                self.refreshing = False

    def refresh(self) -> dict[str, Any]:
        with self.lock:
            if self.refreshing:
                return self.snapshot
            self.refreshing = True
            self.last_refresh_ts = time.time()
        self._apply_build()
        return self.get()

    def refresh_async(self, force: bool = False) -> bool:
        now = time.time()
        with self.lock:
            if self.refreshing:
                return False
            if not force and (now - self.last_refresh_ts) < REFRESH_MIN_INTERVAL:
                return False
            self.refreshing = True
            self.last_refresh_ts = now
        thread = threading.Thread(target=self._refresh_from_thread, daemon=True)
        thread.start()
        return True

    def _refresh_from_thread(self) -> None:
        try:
            self._apply_build()
        except Exception as exc:
            print(f"refresh failed: {exc}")

    def get(self) -> dict[str, Any]:
        with self.lock:
            return {**self.snapshot, "refreshing": self.refreshing, "status": self.status_locked()}

    def status_locked(self) -> dict[str, Any]:
        now = time.time()
        refreshed_at = self.snapshot.get("refreshed_at")
        refreshed_ts = self.last_success_ts or parse_snapshot_time(refreshed_at)
        age_seconds = int(now - refreshed_ts) if refreshed_ts else None
        source_errors = list(self.snapshot.get("source_errors") or [])
        is_stale = age_seconds is None or age_seconds > self.stale_after_seconds
        return {
            "ok": not self.refreshing and not is_stale and not self.last_error,
            "refreshing": self.refreshing,
            "fresh": not is_stale,
            "stale": is_stale,
            "age_seconds": age_seconds,
            "stale_after_seconds": self.stale_after_seconds,
            "refreshed_at": refreshed_at,
            "last_attempt_at": datetime.fromtimestamp(self.last_attempt_ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
            if self.last_attempt_ts
            else "",
            "last_success_at": datetime.fromtimestamp(self.last_success_ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
            if self.last_success_ts
            else "",
            "last_failure_at": datetime.fromtimestamp(self.last_failure_ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
            if self.last_failure_ts
            else "",
            "last_error": self.last_error,
            "progress": dict(getattr(self.collector, "progress", {}) or {}),
            "source_errors": source_errors,
            "source_error_count": len(source_errors),
            "counts": dict(self.snapshot.get("counts") or {}),
        }

    def status(self) -> dict[str, Any]:
        with self.lock:
            return self.status_locked()

    def health(self) -> dict[str, Any]:
        status = self.status()
        return {
            "ok": status["ok"],
            "refreshing": status["refreshing"],
            "fresh": status["fresh"],
            "refreshed_at": status["refreshed_at"],
            "age_seconds": status["age_seconds"],
        }

    def start_auto_refresh(self, interval_seconds: int) -> bool:
        if interval_seconds <= 0:
            return False
        thread = threading.Thread(target=self._auto_refresh_loop, args=(interval_seconds,), daemon=True)
        thread.start()
        return True

    def _auto_refresh_loop(self, interval_seconds: int) -> None:
        while True:
            time.sleep(interval_seconds)
            self.refresh_async(force=True)
