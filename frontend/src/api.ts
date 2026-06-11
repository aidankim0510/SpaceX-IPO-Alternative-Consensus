export type Counts = {
  pm_markets?: number;
  pm_trades?: number;
  pm_wallet_positions?: number;
  hl_participants?: number;
  hl_wallet_positions?: number;
  hl_current_positions?: number;
  overlap?: number;
};

export type StatusPayload = {
  ok: boolean;
  refreshing: boolean;
  fresh: boolean;
  stale: boolean;
  age_seconds: number | null;
  stale_after_seconds: number;
  refreshed_at: string;
  last_attempt_at: string;
  last_success_at: string;
  last_failure_at: string;
  last_error: string;
  progress?: {
    phase?: string;
    message?: string;
  };
  source_errors: string[];
  source_error_count: number;
  counts: Counts;
};

export type PolymarketPosition = {
  wallet: string;
  name?: string;
  title?: string;
  outcome?: string;
  net_shares?: number;
  net_cost?: number;
  avg_entry?: number;
  current_price?: number;
  unrealized_pnl?: number;
  last_time?: string;
};

export type HyperliquidPosition = {
  wallet: string;
  coin?: string;
  current_side?: string;
  current_size?: number;
  position_value?: number;
  entry_share_px?: number;
  unrealized_pnl?: number;
  gross_notional?: number;
  open_long_notional?: number;
  open_short_notional?: number;
  net_size?: number;
  avg_open_long_share_px?: number;
  avg_open_short_share_px?: number;
  closed_pnl?: number;
  fees?: number;
  fills?: number;
  last_time?: string;
};

export type Participant = {
  wallet: string;
  coins?: string;
  notional?: number;
  trades?: number;
};

export type MarketRow = {
  event_title?: string;
  question?: string;
  volume?: number;
  volume24hr?: number;
  liquidity?: number;
  trades_from?: string;
  trades_to?: string;
};

export type BinanceRow = {
  symbol?: string;
  last_price?: number;
  price_change_pct?: number;
  quote_volume?: number;
  funding_rate?: number;
  next_funding_time?: string;
};

export type HyperliquidMarket = {
  coin?: string;
  mark_price?: number;
  mid_price?: number;
  oracle_price?: number;
  open_interest?: number;
  day_notional_volume?: number;
  day_base_volume?: number;
  funding?: number;
  max_leverage?: number;
  margin_mode?: string;
};

export type SourceFreshness = {
  backend_refreshed_at?: string;
  latest_polymarket_trade_at?: string;
  latest_hyperliquid_flow_at?: string;
  market_discovery?: string;
  chart_feed?: string;
};

export type SnapshotPayload = {
  refreshed_at: string;
  counts: Counts;
  pm_positions: PolymarketPosition[];
  hl_positions: HyperliquidPosition[];
  hl_participants: Participant[];
  markets: MarketRow[];
  hl_market?: HyperliquidMarket;
  binance: BinanceRow[];
  overlap: string[];
  source_freshness?: SourceFreshness;
  source_errors?: string[];
  status?: StatusPayload;
};

const API_BASE = import.meta.env.VITE_API_BASE || "/spacex-wallet";

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`${res.status} ${res.statusText}`);
  }
  return (await res.json()) as T;
}

export async function fetchSnapshot(): Promise<SnapshotPayload> {
  return getJson<SnapshotPayload>("/api/snapshot");
}

export async function fetchStatus(): Promise<StatusPayload> {
  return getJson<StatusPayload>("/api/status");
}

export async function triggerRefresh(): Promise<StatusPayload> {
  const res = await fetch(`${API_BASE}/api/refresh`, {
    method: "POST",
    cache: "no-store"
  });
  if (!res.ok) {
    throw new Error(`${res.status} ${res.statusText}`);
  }
  return (await res.json()) as StatusPayload;
}
