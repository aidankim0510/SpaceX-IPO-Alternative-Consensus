(function () {
  const root = document.documentElement;
  const statusUrl = root.dataset.statusUrl;
  const initialRefreshedAt = root.dataset.refreshedAt || "";
  let lastRefreshedAt = initialRefreshedAt;

  if (!statusUrl) {
    return;
  }

  function ageLabel(seconds) {
    if (seconds === null || seconds === undefined) return "unknown age";
    if (seconds < 90) return `${seconds}s old`;
    if (seconds < 7200) return `${Math.floor(seconds / 60)}m old`;
    return `${Math.floor(seconds / 3600)}h old`;
  }

  function freshness(status) {
    if (status.refreshing) return ["Refreshing", "refreshing"];
    if (status.fresh) return ["Fresh", "fresh"];
    return ["Stale", "stale"];
  }

  function setText(id, value) {
    const el = document.getElementById(id);
    if (el) el.textContent = value;
  }

  function updatePage(status) {
    const [label, cls] = freshness(status);
    const age = ageLabel(status.age_seconds);
    const badge = document.getElementById("freshness-badge");
    if (badge) {
      badge.className = `badge ${cls}`;
      badge.textContent = `${label} · ${age}`;
    }
    setText("status-label", label);
    setText("status-refreshed-at", status.refreshed_at || "not loaded");
    setText("status-age", age);
    setText("status-source-errors", String(status.source_error_count || 0));
    const progress = status.progress || {};
    setText("status-progress", progress.message || status.last_error || "none");
    setText("status-progress-caption", status.refreshing ? "refresh progress" : "last refresh error");
  }

  async function poll() {
    try {
      const res = await fetch(statusUrl, { cache: "no-store" });
      const status = await res.json();
      updatePage(status);
      if (
        lastRefreshedAt &&
        status.refreshed_at &&
        status.refreshed_at !== lastRefreshedAt &&
        !status.refreshing
      ) {
        window.location.reload();
        return;
      }
      if (status.refreshed_at) {
        lastRefreshedAt = status.refreshed_at;
      }
    } catch (_err) {
      // Keep the existing page visible if status polling has a transient failure.
    }
  }

  window.setInterval(poll, 15000);
  poll();
})();
