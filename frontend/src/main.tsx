import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { Activity, Database, Download, RefreshCw, ShieldAlert, TrendingUp } from "lucide-react";
import {
  fetchSnapshot,
  fetchStatus,
  triggerRefresh,
  type BinanceRow,
  type HyperliquidPosition,
  type MarketRow,
  type PolymarketPosition,
  type SnapshotPayload,
  type StatusPayload
} from "./api";
import { ageLabel, kst, money, num, pct, shortAddress } from "./format";
import "./styles.css";

type LoadState = {
  snapshot: SnapshotPayload | null;
  status: StatusPayload | null;
  error: string;
};

const PERP_TV_SYMBOL = import.meta.env.VITE_TV_PERP_SYMBOL || "COINBASE:SPCXUSDC.P";
const SPOT_TV_SYMBOL = import.meta.env.VITE_TV_SPOT_SYMBOL || "NASDAQ:SPCX";
const IPO_DATETIME = import.meta.env.VITE_SPACEX_IPO_DATETIME || "TBA";
const LOCKUP_PERIOD = import.meta.env.VITE_SPACEX_LOCKUP_PERIOD || "Tiered through 180 days";
const LOCKUP_SHARES_RELEASED = import.meta.env.VITE_SPACEX_LOCKUP_SHARES_RELEASED || "Staged insider release";

type Analysis = {
  pmNetCost: number;
  pmMtmPnl: number;
  pmLongShares: number;
  pmShortShares: number;
  pmTopWalletShare: number;
  pmTop10WalletShare: number;
  pmUniqueWallets: number;
  pmPositiveRows: number;
  pmNegativeRows: number;
  pmRoi: number;
  probabilityDispersion: number;
  pmPnlRows: PolymarketPosition[];
  pmRoiRows: PolymarketPosition[];
  hlLongNotional: number;
  hlShortNotional: number;
  hlNetBias: number;
  hlTopWallets: HyperliquidPosition[];
  marketRows: MarketRow[];
  velocityRows: ChartPoint[];
  valuationLadder: ChartPoint[];
  totalMarketVolume: number;
  avgMarketPrice: number | null;
  pmCostSeries: ChartPoint[];
  pmPnlSeries: ChartPoint[];
  hlFlowSeries: ChartPoint[];
  probabilityBins: ChartPoint[];
  topCostWallets: ChartPoint[];
  outcomeExposure: ChartPoint[];
  pnlBuckets: ChartPoint[];
  binanceRows: BinanceRow[];
  riskFlags: Insight[];
};

type ChartPoint = {
  label: string;
  value: number;
};

type Insight = {
  label: string;
  value: string;
  tone?: "good" | "warn";
};

function App() {
  const [state, setState] = useState<LoadState>({ snapshot: null, status: null, error: "" });
  const [manualRefreshing, setManualRefreshing] = useState(false);

  const loadSnapshot = useCallback(async () => {
    const [snapshot, status] = await Promise.all([fetchSnapshot(), fetchStatus()]);
    setState({ snapshot, status, error: "" });
  }, []);

  const pollStatus = useCallback(async () => {
    try {
      const status = await fetchStatus();
      setState((current) => {
        const previousRefreshed = current.snapshot?.refreshed_at;
        if (
          !current.snapshot ||
          (previousRefreshed &&
          status.refreshed_at &&
          previousRefreshed !== status.refreshed_at &&
          !status.refreshing)
        ) {
          void loadSnapshot();
        }
        return { ...current, status, error: "" };
      });
    } catch (err) {
      setState((current) => ({ ...current, error: err instanceof Error ? err.message : String(err) }));
    }
  }, [loadSnapshot]);

  useEffect(() => {
    void loadSnapshot().catch((err) => {
      setState({ snapshot: null, status: null, error: err instanceof Error ? err.message : String(err) });
    });
  }, [loadSnapshot]);

  useEffect(() => {
    const id = window.setInterval(() => void pollStatus(), state.status?.refreshing ? 3_000 : 15_000);
    return () => window.clearInterval(id);
  }, [pollStatus, state.status?.refreshing]);

  const refresh = async () => {
    setManualRefreshing(true);
    try {
      const status = await triggerRefresh();
      setState((current) => ({ ...current, status, error: "" }));
      if (!status.refreshing) {
        await loadSnapshot();
      }
    } catch (err) {
      setState((current) => ({ ...current, error: err instanceof Error ? err.message : String(err) }));
    } finally {
      setManualRefreshing(false);
    }
  };

  const snapshot = state.snapshot;
  const status = state.status ?? snapshot?.status ?? null;
  const counts = status?.counts ?? snapshot?.counts ?? {};
  const analysis = useMemo(() => buildAnalysis(snapshot), [snapshot]);
  const freshness = status?.refreshing ? "Refreshing" : status?.fresh ? "Fresh" : "Stale";
  const freshnessClass = status?.refreshing ? "refreshing" : status?.fresh ? "fresh" : "stale";
  const rows = useMemo(() => snapshot?.pm_positions?.slice(0, 40) ?? [], [snapshot]);
  const buildingInitialLiveSnapshot = Boolean(status?.refreshing && status.stale);

  return (
    <div>
      <header>
        <div className="topbar">
          <div className="brand">
            <img className="brandmark" src="/logo_1.png" alt="SpaceX" />
            <div>
              <h1>Market Intelligence</h1>
              <div className="subtle">{status?.refreshed_at ? `Updated ${kst(status.refreshed_at)}` : "Connecting to API"}</div>
            </div>
          </div>
          <div className="actions">
            <span className={`badge ${freshnessClass}`}>{freshness} · {ageLabel(status?.age_seconds)}</span>
            <a className="button" href="/spacex-wallet/api/snapshot">
              <Download size={16} /> JSON
            </a>
            <button className="primary" onClick={refresh} disabled={manualRefreshing || status?.refreshing}>
              <RefreshCw size={16} className={status?.refreshing ? "spin" : ""} /> Refresh
            </button>
          </div>
        </div>
      </header>

      <main>
        <section className="command-hero">
          <div className="hero-copy">
            <div className="hero-meta">
              <span>ORBITAL INTELLIGENCE</span>
              <i />
              <span>LIVE POSITION MONITOR</span>
            </div>
            <h2 className="hero-title">
              <img className="hero-logo" src="/spacex2-cropped.png" alt="SpaceX" />
            </h2>
            <p>
              A live view of Polymarket positioning, Hyperliquid vntl:SPACEX flow, source freshness, and market context around the private SpaceX IPO narrative.
            </p>
          </div>
          <div className="hero-rail">
            <Metric label="PM risk capital" valueText={money(analysis.pmNetCost)} />
            <Metric label="PM wallet universe" valueText={analysis.pmUniqueWallets.toLocaleString()} />
            <Metric label="HL 24h notional" valueText={money(snapshot?.hl_market?.day_notional_volume)} />
            <Metric label="PM mark-to-market PnL" valueText={money(analysis.pmMtmPnl)} />
          </div>
        </section>

        <SnapshotInterpretation analysis={analysis} snapshot={snapshot} status={status} />

        {state.error && <div className="alert"><ShieldAlert size={16} /> API error: {state.error}</div>}

        <section className="metrics compact-metrics" aria-label="Dashboard metrics">
          <Metric label="Polymarket markets" value={counts.pm_markets ?? 0} icon={<Database size={17} />} />
          <Metric label="Polymarket trades" value={counts.pm_trades ?? 0} icon={<Activity size={17} />} />
          <Metric label="PM wallet positions" value={counts.pm_wallet_positions ?? 0} />
          <Metric label="HL participants" value={counts.hl_participants ?? 0} />
          <Metric label="IPO lockup period" valueText={LOCKUP_PERIOD} />
          <Metric label="Shares released after lockup" valueText={LOCKUP_SHARES_RELEASED} />
        </section>

        <LockupPanel />

        <section className="status-grid">
          <StatusCell label="Snapshot age" value={ageLabel(status?.age_seconds)} />
          <StatusCell label={status?.refreshing ? "Refresh progress" : "Last refresh error"} value={status?.progress?.message || status?.last_error || "none"} />
          <StatusCell label="Data status" value={freshness} />
          <StatusCell label="Last attempt" value={kst(status?.last_attempt_at)} />
        </section>

        {buildingInitialLiveSnapshot ? (
          <InitialRefreshGate status={status} />
        ) : (
          <>
        <section className="intel-shell">
          <div className="intel-main">
            <ChartCard
              title="Coinbase SPCX/USDC Perpetual"
              subtitle={`TradingView symbol: ${PERP_TV_SYMBOL}`}
              symbol={PERP_TV_SYMBOL}
              sourceLabel="External TradingView feed"
            />
            <TrendPanel analysis={analysis} />
          </div>
          <aside className="intel-aside">
            <SourceFreshnessPanel snapshot={snapshot} status={status} />
            <AnalysisConsole analysis={analysis} snapshot={snapshot} />
          </aside>
        </section>

        <section className="market-band">
            <ChartCard
            title="Nasdaq SPCX Spot"
            subtitle={`TradingView symbol: ${SPOT_TV_SYMBOL}`}
            symbol={SPOT_TV_SYMBOL}
            sourceLabel="External TradingView feed"
            overlayTitle="Coming soon"
            overlayText={`IPO date/time: ${IPO_DATETIME}`}
          />
          <MarketRadar analysis={analysis} />
        </section>

        <section className="analysis-band">
          <ExposurePanel analysis={analysis} />
          <WalletSignalPanel analysis={analysis} />
          <ConcentrationPanel analysis={analysis} />
        </section>

        <section className="analysis-band secondary">
          <ProbabilityPanel analysis={analysis} />
          <ValuationPanel analysis={analysis} />
          <VelocityPanel analysis={analysis} />
          <PnlMatrixPanel analysis={analysis} />
          <MacroPanel analysis={analysis} />
        </section>

        <section>
          <h2>Polymarket SpaceX Positions</h2>
          <TableWrap>
            <table>
              <thead>
                <tr>
                  <th>Wallet</th><th>Name</th><th>Market</th><th>Outcome</th><th>Net Shares</th><th>Net Cost</th><th>Avg Entry</th><th>Current</th><th>MTM PnL</th><th>Last</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row, idx) => (
                  <tr key={`${row.wallet}-${row.title}-${row.outcome}-${idx}`}>
                    <td title={row.wallet}>{shortAddress(row.wallet)}</td>
                    <td>{row.name || ""}</td>
                    <td>{row.title || ""}</td>
                    <td>{row.outcome || ""}</td>
                    <td>{num(row.net_shares)}</td>
                    <td>{money(row.net_cost)}</td>
                    <td>{num(row.avg_entry, 4)}</td>
                    <td>{num(row.current_price, 4)}</td>
                    <td>{money(row.unrealized_pnl)}</td>
                    <td>{kst(row.last_time)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        </section>

        <section className="split">
          <div>
            <h2>Hyperliquid Current Positions and Flow</h2>
            <TableWrap>
              <table>
                <thead>
                  <tr>
                    <th>Wallet</th><th>Coin</th><th>Current Side</th><th>Current Size</th><th>Position Value</th><th>Entry Share</th><th>Current PnL</th><th>Flow Notional</th><th>Open Long</th><th>Open Short</th><th>Flow Net Size</th><th>Fills</th><th>Last Flow</th>
                  </tr>
                </thead>
                <tbody>
                  {(snapshot?.hl_positions ?? []).slice(0, 35).map((row, idx) => (
                    <tr key={`${row.wallet}-${row.coin}-${idx}`}>
                      <td title={row.wallet}>{shortAddress(row.wallet)}</td>
                      <td>{row.coin || ""}</td>
                      <td>{row.current_side || ""}</td>
                      <td>{num(row.current_size, 3)}</td>
                      <td>{money(row.position_value)}</td>
                      <td>{money(row.entry_share_px)}</td>
                      <td>{money(row.unrealized_pnl)}</td>
                      <td>{money(row.gross_notional)}</td>
                      <td>{money(row.open_long_notional)}</td>
                      <td>{money(row.open_short_notional)}</td>
                      <td>{num(row.net_size, 3)}</td>
                      <td>{row.fills ?? 0}</td>
                      <td>{kst(row.last_time)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
          </div>

          <div>
            <h2>Hyperliquid Recent Participants</h2>
            <TableWrap>
              <table>
                <thead><tr><th>Wallet</th><th>Coins</th><th>Recent Notional</th><th>Touches</th></tr></thead>
                <tbody>
                  {(snapshot?.hl_participants ?? []).slice(0, 18).map((row) => (
                    <tr key={row.wallet}>
                      <td title={row.wallet}>{shortAddress(row.wallet)}</td>
                      <td>{row.coins || ""}</td>
                      <td>{money(row.notional)}</td>
                      <td>{row.trades ?? 0}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
          </div>
        </section>

        <section>
          <h2>Binance Market Context</h2>
          <TableWrap>
            <table>
              <thead><tr><th>Symbol</th><th>Last</th><th>24h %</th><th>Quote Volume</th><th>Funding</th><th>Next Funding</th></tr></thead>
              <tbody>
                {(snapshot?.binance ?? []).map((row) => (
                  <tr key={row.symbol}>
                    <td>{row.symbol}</td>
                    <td>{money(row.last_price)}</td>
                    <td>{pct(row.price_change_pct)}</td>
                    <td>{money(row.quote_volume)}</td>
                    <td>{pct((row.funding_rate ?? 0) * 100, 4)}</td>
                    <td>{kst(row.next_funding_time)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        </section>

        <section>
          <h2>SpaceX Market Universe</h2>
          <TableWrap>
            <table>
              <thead><tr><th>Event</th><th>Question</th><th>Volume</th><th>24h Volume</th><th>Coverage</th></tr></thead>
              <tbody>
                {(snapshot?.markets ?? []).slice(0, 45).map((row, idx) => (
                  <tr key={`${row.question}-${idx}`}>
                    <td>{row.event_title || ""}</td>
                    <td>{row.question || ""}</td>
                    <td>{money(row.volume)}</td>
                    <td>{money(row.volume24hr)}</td>
                    <td>{row.trades_from || ""} to {row.trades_to || ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        </section>
          </>
        )}
      </main>
    </div>
  );
}

function Metric({ label, value, valueText, icon }: { label: string; value?: number; valueText?: string; icon?: React.ReactNode }) {
  return <div className="metric"><div className="metric-head">{icon}<b>{valueText ?? (value ?? 0).toLocaleString()}</b></div><span>{label}</span></div>;
}

function StatusCell({ label, value }: { label: string; value: string }) {
  return <div className="status-cell"><b>{value}</b><span>{label}</span></div>;
}

function TableWrap({ children }: { children: React.ReactNode }) {
  return <div className="tablewrap">{children}</div>;
}

function LockupPanel() {
  const rows = [
    ["Musk carve-out", "Full restriction", "Approximately 366 days"],
    ["First earnings", "Up to 20%", "Two days after the first earnings report"],
    ["Performance trigger", "Additional 10%", "Unlocks early if stock holds 30% above IPO price for 5 of 10 consecutive trading days"],
    ["Rolling tranches", "7% tranches", "Regular intervals through the first 135 days"],
    ["Q3 earnings", "Further 28%", "Releases after Q3 earnings"],
    ["Standard cliff", "Remainder", "Releases at the standard 180-day point"]
  ];

  return (
    <section className="lockup-panel">
      <div className="lockup-head">
        <div>
          <span>IPO Lockup Structure</span>
          <h2>Tiered insider release schedule</h2>
        </div>
        <b>{LOCKUP_PERIOD}</b>
      </div>
      <div className="lockup-grid">
        {rows.map(([phase, release, condition]) => (
          <div className="lockup-row" key={phase}>
            <span>{phase}</span>
            <b>{release}</b>
            <small>{condition}</small>
          </div>
        ))}
      </div>
    </section>
  );
}

function SnapshotInterpretation({
  analysis,
  snapshot,
  status
}: {
  analysis: Analysis;
  snapshot: SnapshotPayload | null;
  status: StatusPayload | null;
}) {
  const probability = analysis.avgMarketPrice;
  const probabilityText = probability === null ? "checking" : pct(probability * 100, 1);
  const probabilityBias = probability === null
    ? "neutral"
    : probability >= 0.6
      ? "bullish"
      : probability <= 0.4
        ? "bearish"
        : "neutral";
  const flowBiasText = `${analysis.hlNetBias >= 0 ? "+" : ""}${pct(analysis.hlNetBias * 100, 1)}`;
  const flowDirection = analysis.hlNetBias >= 0.12 ? "long-biased" : analysis.hlNetBias <= -0.12 ? "short-biased" : "neutral";
  const pnlDirection = analysis.pmMtmPnl >= 0 ? "profitable" : "drawdown";
  const concentrationText = pct(analysis.pmTop10WalletShare * 100, 1);
  const activeMarket = analysis.marketRows[0];
  const activeMarketLabel = activeMarket?.question || activeMarket?.event_title || "checking";
  const freshText = status?.refreshing
    ? "Refreshing"
    : status?.fresh
      ? `Fresh snapshot · ${ageLabel(status.age_seconds)}`
      : `Possibly stale · ${ageLabel(status?.age_seconds)}`;
  const hlVolume = snapshot?.hl_market?.day_notional_volume ?? 0;
  const marketVolume = activeMarket?.volume24hr ?? activeMarket?.volume ?? 0;

  return (
    <section className="interpretation-panel">
      <div className="interpretation-head">
        <span>Executive Read</span>
        <b>{freshText}</b>
      </div>
      <p>
        Summary: Polymarket average probability is <strong>{probabilityText}</strong>, indicating a <strong>{probabilityBias}</strong> regime ·
        Hyperliquid vntl:SPACEX flow is <strong>{flowDirection} ({flowBiasText})</strong> ·
        PM mark-to-market is in a <strong>{pnlDirection} {money(analysis.pmMtmPnl)}</strong> zone.
      </p>
      <div className="interpretation-grid">
        <InterpretationLine
          label="Market probability"
          value={`${probabilityText} · ${probabilityBias}`}
          text="Direction is derived from the average current probability across SpaceX IPO-related prediction markets."
        />
        <InterpretationLine
          label="Flow bias"
          value={`${flowDirection} · HL 24h ${money(hlVolume)}`}
          text="Shows whether synthetic SpaceX exposure is leaning long, short, or neutral."
        />
        <InterpretationLine
          label="Wallet concentration"
          value={`Top 10 wallets ${concentrationText}`}
          text="High concentration means interpretation can be sensitive to a smaller set of wallets."
        />
        <InterpretationLine
          label="Most active market"
          value={money(marketVolume)}
          text={activeMarketLabel}
        />
      </div>
    </section>
  );
}

function InterpretationLine({ label, value, text }: { label: string; value: string; text: string }) {
  return (
    <div className="interpretation-line">
      <b>{label}</b>
      <strong>{value}</strong>
      <span>{text}</span>
    </div>
  );
}

function InitialRefreshGate({ status }: { status: StatusPayload | null }) {
  return (
    <section className="initial-refresh">
      <RefreshCw size={22} className="spin" />
      <div>
        <span>Building live snapshot</span>
        <h2>Loading current Polymarket and Hyperliquid data</h2>
        <p>
          The saved package snapshot is stale, so the dashboard is holding the data tables until the live API refresh completes.
        </p>
      </div>
      <b>{status?.progress?.message || "Starting refresh"}</b>
    </section>
  );
}

function SourceFreshnessPanel({ snapshot, status }: { snapshot: SnapshotPayload | null; status: StatusPayload | null }) {
  const freshness = snapshot?.source_freshness;
  return (
    <section className="freshness-panel">
      <div className="freshness-head">
        <div>
          <span>Source Freshness</span>
          <h2>Backend Data / Chart Feed</h2>
        </div>
        <b>{status?.fresh ? "Live snapshot" : "Needs refresh"}</b>
      </div>
      <div className="freshness-grid">
        <StatusCell label="Backend snapshot" value={kst(freshness?.backend_refreshed_at || status?.refreshed_at)} />
        <StatusCell label="Latest Polymarket trade" value={kst(freshness?.latest_polymarket_trade_at)} />
        <StatusCell label="Latest Hyperliquid flow" value={kst(freshness?.latest_hyperliquid_flow_at)} />
        <StatusCell label="Market discovery" value={sourceDiscoveryLabel(freshness?.market_discovery)} />
        <StatusCell label="Price chart" value={chartFeedLabel(freshness?.chart_feed)} />
      </div>
    </section>
  );
}

function sourceDiscoveryLabel(value: string | null | undefined): string {
  if (!value) return "checking";
  if (value.includes("Gamma live market scan")) return "Gamma live market scan";
  if (value.includes("markets-index candidates")) return "Index candidates + Gamma live price/volume";
  return value;
}

function chartFeedLabel(value: string | null | undefined): string {
  if (!value) return "TradingView external feed";
  if (value.includes("TradingView embed")) return "TradingView embed / independent from dashboard refresh";
  return value;
}

function buildAnalysis(snapshot: SnapshotPayload | null): Analysis {
  const pmPositions = snapshot?.pm_positions ?? [];
  const hlPositions = snapshot?.hl_positions ?? [];
  const markets = snapshot?.markets ?? [];
  const binanceRows = snapshot?.binance ?? [];
  const pmNetCost = pmPositions.reduce((sum, row) => sum + Math.abs(row.net_cost ?? 0), 0);
  const pmMtmPnl = pmPositions.reduce((sum, row) => sum + (row.unrealized_pnl ?? 0), 0);
  const pmLongShares = pmPositions.reduce((sum, row) => sum + Math.max(0, row.net_shares ?? 0), 0);
  const pmShortShares = pmPositions.reduce((sum, row) => sum + Math.abs(Math.min(0, row.net_shares ?? 0)), 0);
  const walletCost = new Map<string, number>();
  for (const row of pmPositions) {
    walletCost.set(row.wallet, (walletCost.get(row.wallet) ?? 0) + Math.abs(row.net_cost ?? 0));
  }
  const sortedWalletCost = [...walletCost.entries()].sort((a, b) => b[1] - a[1]);
  const outcomeCost = new Map<string, number>();
  for (const row of pmPositions) {
    const key = row.outcome || "Unknown";
    outcomeCost.set(key, (outcomeCost.get(key) ?? 0) + Math.abs(row.net_cost ?? 0));
  }
  const pmTopWalletShare = pmNetCost > 0 ? Math.max(0, ...walletCost.values()) / pmNetCost : 0;
  const pmTop10WalletShare = pmNetCost > 0 ? sortedWalletCost.slice(0, 10).reduce((sum, row) => sum + row[1], 0) / pmNetCost : 0;
  const hlLongNotional = hlPositions.reduce((sum, row) => sum + Math.abs(row.open_long_notional ?? (row.current_size && row.current_size > 0 ? row.position_value ?? 0 : 0)), 0);
  const hlShortNotional = hlPositions.reduce((sum, row) => sum + Math.abs(row.open_short_notional ?? (row.current_size && row.current_size < 0 ? row.position_value ?? 0 : 0)), 0);
  const hlNetBias = hlLongNotional + hlShortNotional > 0 ? (hlLongNotional - hlShortNotional) / (hlLongNotional + hlShortNotional) : 0;
  const priced = pmPositions.map((row) => row.current_price ?? 0).filter((value) => value > 0);
  const avgMarketPrice = priced.length ? priced.reduce((sum, value) => sum + value, 0) / priced.length : null;
  const probabilityDispersion = avgMarketPrice === null
    ? 0
    : Math.sqrt(priced.reduce((sum, value) => sum + (value - avgMarketPrice) ** 2, 0) / priced.length);
  const pmPositiveRows = pmPositions.filter((row) => (row.unrealized_pnl ?? 0) > 0).length;
  const pmNegativeRows = pmPositions.filter((row) => (row.unrealized_pnl ?? 0) < 0).length;
  const riskFlags = buildRiskFlags({
    pmTopWalletShare,
    pmTop10WalletShare,
    pmRoi: pmNetCost ? pmMtmPnl / pmNetCost : 0,
    probabilityDispersion,
    hlNetBias,
    markets,
    pmPositions,
  });
  return {
    pmNetCost,
    pmMtmPnl,
    pmLongShares,
    pmShortShares,
    pmTopWalletShare,
    pmTop10WalletShare,
    pmUniqueWallets: walletCost.size,
    pmPositiveRows,
    pmNegativeRows,
    pmRoi: pmNetCost ? pmMtmPnl / pmNetCost : 0,
    probabilityDispersion,
    pmPnlRows: [...pmPositions].sort((a, b) => Math.abs(b.unrealized_pnl ?? 0) - Math.abs(a.unrealized_pnl ?? 0)).slice(0, 8),
    pmRoiRows: [...pmPositions]
      .filter((row) => Math.abs(row.net_cost ?? 0) > 10)
      .sort((a, b) => Math.abs((b.unrealized_pnl ?? 0) / Math.abs(b.net_cost ?? 1)) - Math.abs((a.unrealized_pnl ?? 0) / Math.abs(a.net_cost ?? 1)))
      .slice(0, 8),
    hlLongNotional,
    hlShortNotional,
    hlNetBias,
    hlTopWallets: [...hlPositions].sort((a, b) => Math.abs(b.gross_notional ?? b.position_value ?? 0) - Math.abs(a.gross_notional ?? a.position_value ?? 0)).slice(0, 8),
    marketRows: [...markets].sort((a, b) => (b.volume24hr ?? b.volume ?? 0) - (a.volume24hr ?? a.volume ?? 0)).slice(0, 8),
    velocityRows: [...markets]
      .map((row) => ({ label: compactQuestion(row.question || row.event_title || "Market"), value: (row.volume24hr ?? 0) / Math.max(1, row.liquidity ?? row.volume ?? 1) }))
      .sort((a, b) => b.value - a.value)
      .slice(0, 8),
    valuationLadder: valuationLadder(pmPositions),
    totalMarketVolume: markets.reduce((sum, row) => sum + (row.volume ?? 0), 0),
    avgMarketPrice,
    pmCostSeries: cumulativeSeries(pmPositions, (row) => row.last_time, (row) => Math.abs(row.net_cost ?? 0)),
    pmPnlSeries: cumulativeSeries(pmPositions, (row) => row.last_time, (row) => row.unrealized_pnl ?? 0),
    hlFlowSeries: cumulativeSeries(hlPositions, (row) => row.last_time, (row) => Math.abs(row.gross_notional ?? row.position_value ?? 0)),
    probabilityBins: probabilityHistogram(pmPositions),
    topCostWallets: sortedWalletCost
      .slice(0, 8)
      .map(([wallet, value]) => ({ label: shortAddress(wallet), value })),
    outcomeExposure: [...outcomeCost.entries()]
      .sort((a, b) => b[1] - a[1])
      .slice(0, 6)
      .map(([label, value]) => ({ label, value })),
    pnlBuckets: pnlHistogram(pmPositions),
    binanceRows,
    riskFlags
  };
}

function buildRiskFlags({
  pmTopWalletShare,
  pmTop10WalletShare,
  pmRoi,
  probabilityDispersion,
  hlNetBias,
  markets,
  pmPositions,
}: {
  pmTopWalletShare: number;
  pmTop10WalletShare: number;
  pmRoi: number;
  probabilityDispersion: number;
  hlNetBias: number;
  markets: MarketRow[];
  pmPositions: PolymarketPosition[];
}): Insight[] {
  const activeVolume = markets.reduce((sum, row) => sum + (row.volume24hr ?? 0), 0);
  const totalVolume = markets.reduce((sum, row) => sum + (row.volume ?? 0), 0);
  const highConviction = pmPositions.filter((row) => (row.current_price ?? 0) >= 0.8 || (row.current_price ?? 0) <= 0.2).length;
  return [
    { label: "single-wallet concentration", value: pct(pmTopWalletShare * 100, 1), tone: pmTopWalletShare > 0.25 ? "warn" : "good" },
    { label: "top-10 wallet concentration", value: pct(pmTop10WalletShare * 100, 1), tone: pmTop10WalletShare > 0.6 ? "warn" : "good" },
    { label: "portfolio mark-to-cost", value: pct(pmRoi * 100, 1), tone: pmRoi >= 0 ? "good" : "warn" },
    { label: "probability dispersion", value: pct(probabilityDispersion * 100, 1), tone: probabilityDispersion > 0.22 ? "warn" : "good" },
    { label: "hyperliquid bias", value: `${hlNetBias >= 0 ? "+" : ""}${pct(hlNetBias * 100, 1)}`, tone: Math.abs(hlNetBias) > 0.35 ? "warn" : "good" },
    { label: "24h volume / total volume", value: pct((activeVolume / Math.max(1, totalVolume)) * 100, 1), tone: activeVolume > 0 ? "good" : "warn" },
    { label: "high-conviction PM rows", value: highConviction.toLocaleString(), tone: highConviction > pmPositions.length * 0.25 ? "warn" : "good" },
  ];
}

function valuationLadder(rows: PolymarketPosition[]): ChartPoint[] {
  const grouped = new Map<string, { weighted: number; weight: number }>();
  for (const row of rows) {
    const valuation = extractValuation(row.title || "");
    if (!valuation || row.current_price === undefined || row.current_price === null) continue;
    const label = `$${valuation.toFixed(valuation % 1 ? 2 : 0)}T`;
    const weight = Math.max(1, Math.abs(row.net_cost ?? row.net_shares ?? 1));
    const current = grouped.get(label) ?? { weighted: 0, weight: 0 };
    current.weighted += row.current_price * weight;
    current.weight += weight;
    grouped.set(label, current);
  }
  return [...grouped.entries()]
    .map(([label, row]) => ({ label, value: row.weight ? row.weighted / row.weight : 0 }))
    .sort((a, b) => Number(a.label.replace(/[$T]/g, "")) - Number(b.label.replace(/[$T]/g, "")))
    .slice(0, 10);
}

function extractValuation(text: string): number | null {
  const match = text.match(/(\d+(?:\.\d+)?)\s*T/i);
  return match ? Number(match[1]) : null;
}

function compactQuestion(value: string): string {
  return value.replace(/^Will SpaceX'?s? /i, "").replace(/^Will /i, "").slice(0, 48);
}

function probabilityHistogram(rows: PolymarketPosition[]): ChartPoint[] {
  const bins = Array.from({ length: 10 }, (_, index) => ({ label: `${index * 10}-${index * 10 + 10}%`, value: 0 }));
  for (const row of rows) {
    const price = row.current_price;
    if (price === undefined || price === null || !Number.isFinite(price)) continue;
    const index = Math.max(0, Math.min(9, Math.floor(price * 10)));
    bins[index].value += Math.abs(row.net_cost ?? row.net_shares ?? 1);
  }
  return bins;
}

function pnlHistogram(rows: PolymarketPosition[]): ChartPoint[] {
  const buckets = [
    { label: "< -$1k", value: 0 },
    { label: "-$1k to -$100", value: 0 },
    { label: "-$100 to $0", value: 0 },
    { label: "$0 to $100", value: 0 },
    { label: "$100 to $1k", value: 0 },
    { label: "> $1k", value: 0 }
  ];
  for (const row of rows) {
    const pnl = row.unrealized_pnl ?? 0;
    if (pnl < -1000) buckets[0].value += 1;
    else if (pnl < -100) buckets[1].value += 1;
    else if (pnl < 0) buckets[2].value += 1;
    else if (pnl < 100) buckets[3].value += 1;
    else if (pnl < 1000) buckets[4].value += 1;
    else buckets[5].value += 1;
  }
  return buckets;
}

function cumulativeSeries<T>(rows: T[], getTime: (row: T) => string | undefined, getValue: (row: T) => number): ChartPoint[] {
  const dated = rows
    .map((row) => ({ time: Date.parse(getTime(row) || ""), value: getValue(row) }))
    .filter((row) => Number.isFinite(row.time) && Number.isFinite(row.value))
    .sort((a, b) => a.time - b.time);
  if (!dated.length) return [];
  const bucketCount = Math.min(18, Math.max(6, Math.ceil(Math.sqrt(dated.length))));
  const first = dated[0].time;
  const last = dated[dated.length - 1].time;
  const span = Math.max(1, last - first);
  const buckets = Array.from({ length: bucketCount }, (_, index) => ({
    label: "",
    value: 0,
    start: first + (span * index) / bucketCount
  }));
  for (const row of dated) {
    const index = Math.min(bucketCount - 1, Math.floor(((row.time - first) / span) * bucketCount));
    buckets[index].value += row.value;
  }
  let cumulative = 0;
  return buckets.map((bucket) => {
    cumulative += bucket.value;
    return {
      label: new Date(bucket.start).toLocaleDateString(undefined, { month: "short", day: "numeric" }),
      value: cumulative
    };
  });
}

function AnalysisConsole({ analysis, snapshot }: { analysis: Analysis; snapshot: SnapshotPayload | null }) {
  const hlMarket = snapshot?.hl_market;
  return (
    <section className="terminal-panel signal-board">
      <div className="terminal-head">
        <div>
          <span>Station Terminal</span>
          <h2>Signal Board</h2>
        </div>
        <Activity size={18} />
      </div>
      <div className="signal-grid">
        <Signal label="Polymarket risk capital" value={money(analysis.pmNetCost)} />
        <Signal label="Aggregated PM PnL" value={money(analysis.pmMtmPnl)} tone={analysis.pmMtmPnl >= 0 ? "good" : "warn"} />
        <Signal label="PM wallet universe" value={analysis.pmUniqueWallets.toLocaleString()} />
        <Signal label="Avg current probability" value={analysis.avgMarketPrice === null ? "n/a" : pct(analysis.avgMarketPrice * 100, 1)} />
        <Signal label="HL open interest" value={money(hlMarket?.open_interest)} />
        <Signal label="HL 24h notional" value={money(hlMarket?.day_notional_volume)} />
        <Signal label="HL funding" value={pct((hlMarket?.funding ?? 0) * 100, 4)} />
        <Signal label="HL flow bias" value={`${analysis.hlNetBias >= 0 ? "+" : ""}${pct(analysis.hlNetBias * 100, 1)}`} tone={analysis.hlNetBias >= 0 ? "good" : "warn"} />
      </div>
    </section>
  );
}

function Signal({ label, value, tone }: { label: string; value: string; tone?: "good" | "warn" }) {
  return (
    <div className={`signal ${tone ?? ""}`}>
      <b>{value}</b>
      <span>{label}</span>
    </div>
  );
}

function ExposurePanel({ analysis }: { analysis: Analysis }) {
  const totalShares = analysis.pmLongShares + analysis.pmShortShares || 1;
  const totalFlow = analysis.hlLongNotional + analysis.hlShortNotional || 1;
  return (
    <section className="visual-panel exposure-panel">
      <h2>Exposure Balance</h2>
      <DuoBar leftLabel="PM long shares" rightLabel="PM short shares" left={analysis.pmLongShares / totalShares} right={analysis.pmShortShares / totalShares} />
      <DuoBar leftLabel="HL long flow" rightLabel="HL short flow" left={analysis.hlLongNotional / totalFlow} right={analysis.hlShortNotional / totalFlow} />
      <div className="mini-stat-grid">
        <Signal label="Top wallet share" value={pct(analysis.pmTopWalletShare * 100, 1)} tone={analysis.pmTopWalletShare > 0.25 ? "warn" : "good"} />
        <Signal label="Top 10 wallet share" value={pct(analysis.pmTop10WalletShare * 100, 1)} tone={analysis.pmTop10WalletShare > 0.6 ? "warn" : "good"} />
        <Signal label="PM mark/cost" value={pct(analysis.pmRoi * 100, 1)} tone={analysis.pmRoi >= 0 ? "good" : "warn"} />
        <Signal label="Probability spread" value={pct(analysis.probabilityDispersion * 100, 1)} />
      </div>
    </section>
  );
}

function MarketRadar({ analysis }: { analysis: Analysis }) {
  const maxVolume = Math.max(1, ...analysis.marketRows.map((row) => row.volume24hr ?? row.volume ?? 0));
  return (
    <section className="visual-panel market-panel">
      <h2>Market Heat</h2>
      <div className="heat-list">
        {analysis.marketRows.map((row, idx) => {
          const volume = row.volume24hr ?? row.volume ?? 0;
          return (
            <div className="heat-row" key={`${row.question}-${idx}`}>
              <span>{row.question || row.event_title || "SpaceX market"}</span>
              <b>{money(volume)}</b>
              <i style={{ transform: `scaleX(${Math.max(0.04, volume / maxVolume)})` }} />
            </div>
          );
        })}
      </div>
    </section>
  );
}

function WalletSignalPanel({ analysis }: { analysis: Analysis }) {
  const maxPnl = Math.max(1, ...analysis.pmPnlRows.map((row) => Math.abs(row.unrealized_pnl ?? 0)));
  return (
    <section className="visual-panel wallet-panel">
      <h2>Wallet PnL Ranking</h2>
      <div className="wallet-bars">
        {analysis.pmPnlRows.map((row, idx) => {
          const pnl = row.unrealized_pnl ?? 0;
          return (
            <div className={`wallet-bar ${pnl >= 0 ? "good" : "warn"}`} key={`${row.wallet}-${idx}`}>
              <span>{shortAddress(row.wallet)}</span>
              <i style={{ transform: `scaleX(${Math.max(0.04, Math.abs(pnl) / maxPnl)})` }} />
              <b>{money(pnl)}</b>
            </div>
          );
        })}
      </div>
      <div className="compact-list">
        {analysis.pmRoiRows.slice(0, 4).map((row) => (
          <div key={`${row.wallet}-${row.title}-${row.outcome}`}>
            <span>{shortAddress(row.wallet)} ROI</span>
            <b>{pct(((row.unrealized_pnl ?? 0) / Math.max(1, Math.abs(row.net_cost ?? 1))) * 100, 1)}</b>
          </div>
        ))}
      </div>
    </section>
  );
}

function ValuationPanel({ analysis }: { analysis: Analysis }) {
  return (
    <section className="visual-panel dense-panel valuation-panel">
      <h2>Valuation Ladder</h2>
      <BarStack rows={analysis.valuationLadder} format={(value) => pct(value * 100, 1)} />
    </section>
  );
}

function VelocityPanel({ analysis }: { analysis: Analysis }) {
  return (
    <section className="visual-panel dense-panel velocity-panel">
      <h2>Liquidity Velocity</h2>
      <BarStack rows={analysis.velocityRows} format={(value) => `${num(value, 3)}x`} />
    </section>
  );
}

function ProbabilityPanel({ analysis }: { analysis: Analysis }) {
  return (
    <section className="visual-panel dense-panel probability-panel">
      <h2>Probability Distribution</h2>
      <BarStack rows={analysis.probabilityBins} format={money} />
    </section>
  );
}

function ConcentrationPanel({ analysis }: { analysis: Analysis }) {
  return (
    <section className="visual-panel dense-panel concentration-panel">
      <h2>Wallet Concentration</h2>
      <BarStack rows={analysis.topCostWallets} format={money} />
      <h2 className="subhead">Outcome Exposure</h2>
      <BarStack rows={analysis.outcomeExposure} format={money} />
    </section>
  );
}

function PnlMatrixPanel({ analysis }: { analysis: Analysis }) {
  return (
    <section className="visual-panel dense-panel pnl-panel">
      <h2>PnL Distribution</h2>
      <BarStack rows={analysis.pnlBuckets} format={(value) => value.toLocaleString()} />
      <div className="stat-strip">
        <Signal label="Positive rows" value={analysis.pnlBuckets.slice(3).reduce((sum, row) => sum + row.value, 0).toLocaleString()} tone="good" />
        <Signal label="Negative rows" value={analysis.pnlBuckets.slice(0, 3).reduce((sum, row) => sum + row.value, 0).toLocaleString()} tone="warn" />
      </div>
    </section>
  );
}

function MacroPanel({ analysis }: { analysis: Analysis }) {
  return (
    <section className="visual-panel dense-panel macro-panel">
      <h2>Macro Context</h2>
      <div className="macro-grid">
        {analysis.binanceRows.map((row) => (
          <div className="macro-card" key={row.symbol}>
            <span>{row.symbol}</span>
            <b>{money(row.last_price)}</b>
            <i className={(row.price_change_pct ?? 0) >= 0 ? "good" : "warn"}>{pct(row.price_change_pct)}</i>
            <small>funding {pct((row.funding_rate ?? 0) * 100, 4)}</small>
          </div>
        ))}
      </div>
    </section>
  );
}

function BarStack({ rows, format }: { rows: ChartPoint[]; format: (value: number) => string }) {
  const max = Math.max(1, ...rows.map((row) => row.value));
  return (
    <div className="bar-stack">
      {rows.map((row) => (
        <div className="bar-line" key={row.label}>
          <span>{row.label}</span>
          <i style={{ transform: `scaleX(${Math.max(0.03, row.value / max)})` }} />
          <b>{format(row.value)}</b>
        </div>
      ))}
    </div>
  );
}

function TrendPanel({ analysis }: { analysis: Analysis }) {
  return (
    <section className="terminal-panel trend-panel">
      <div className="terminal-head">
        <div>
          <span>Collected Data Only</span>
          <h2>Trend Lines</h2>
        </div>
        <TrendingUp size={18} />
      </div>
      <div className="line-chart-grid">
        <LineChart title="Cumulative PM risk cost" points={analysis.pmCostSeries} format={money} />
        <LineChart title="Cumulative PM mark-to-market PnL" points={analysis.pmPnlSeries} format={money} />
        <LineChart title="Cumulative HL flow notional" points={analysis.hlFlowSeries} format={money} />
      </div>
    </section>
  );
}

function LineChart({ title, points, format }: { title: string; points: ChartPoint[]; format: (value: number) => string }) {
  const width = 420;
  const height = 150;
  const padX = 18;
  const padY = 18;
  const values = points.map((point) => point.value);
  const minValue = values.length ? Math.min(...values) : 0;
  const maxValue = values.length ? Math.max(...values) : 1;
  const min = Math.min(0, minValue);
  const max = Math.max(1, maxValue);
  const span = Math.max(1, max - min);
  const isFlat = points.length > 1 && maxValue === minValue;
  const xFor = (index: number) => points.length <= 1 ? padX : padX + (index / (points.length - 1)) * (width - padX * 2);
  const yFor = (value: number) => isFlat ? height / 2 : height - padY - ((value - min) / span) * (height - padY * 2);
  const path = points
    .map((point, index) => {
      const x = xFor(index);
      const y = yFor(point.value);
      return `${index === 0 ? "M" : "L"} ${x.toFixed(2)} ${y.toFixed(2)}`;
    })
    .join(" ");
  const last = points[points.length - 1];
  const first = points[0];
  const delta = first && last ? last.value - first.value : 0;
  const deltaText = first && last ? `${delta >= 0 ? "+" : ""}${format(delta)}` : "n/a";
  const areaPath = path && last
    ? `${path} L ${xFor(points.length - 1).toFixed(2)} ${height - padY} L ${xFor(0).toFixed(2)} ${height - padY} Z`
    : "";

  return (
    <div className={`line-card ${isFlat ? "flat" : ""}`}>
      <div className="line-meta">
        <div>
          <span>{title}</span>
          <small>{first?.label || "n/a"} → {last?.label || "n/a"}</small>
        </div>
        <div className="line-values">
          <b>{last ? format(last.value) : "n/a"}</b>
          <em className={delta >= 0 ? "good" : "warn"}>{isFlat ? "No change" : deltaText}</em>
        </div>
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={title}>
        <line className="grid-line" x1={padX} y1={padY} x2={width - padX} y2={padY} />
        <line className="grid-line" x1={padX} y1={height / 2} x2={width - padX} y2={height / 2} />
        <line className="grid-line axis" x1={padX} y1={height - padY} x2={width - padX} y2={height - padY} />
        {areaPath ? <path className="area-path" d={areaPath} /> : null}
        {path ? <path className="trend-path" d={path} /> : null}
        {points.map((point, index) => {
          const x = xFor(index);
          const y = yFor(point.value);
          return <circle key={`${point.label}-${index}`} cx={x} cy={y} r="2.6" />;
        })}
      </svg>
      <div className="line-axis">
        <span>Low {format(minValue)}</span>
        <span>High {format(maxValue)}</span>
      </div>
    </div>
  );
}

function DuoBar({ leftLabel, rightLabel, left, right }: { leftLabel: string; rightLabel: string; left: number; right: number }) {
  return (
    <div className="duo">
      <div className="duo-labels"><span>{leftLabel}</span><span>{rightLabel}</span></div>
      <div className="duo-bar">
        <i className="left" style={{ width: `${Math.max(2, left * 100)}%` }} />
        <i className="right" style={{ width: `${Math.max(2, right * 100)}%` }} />
      </div>
    </div>
  );
}

function ChartCard({
  title,
  subtitle,
  symbol,
  sourceLabel,
  overlayTitle,
  overlayText
}: {
  title: string;
  subtitle: string;
  symbol: string;
  sourceLabel?: string;
  overlayTitle?: string;
  overlayText?: string;
}) {
  return (
    <div className="chart-card">
      <div className="chart-head">
        <div>
          <h2>{title}</h2>
          <span>{subtitle}</span>
        </div>
        {sourceLabel ? <em>{sourceLabel}</em> : null}
      </div>
      <div className="chart-frame">
        <TradingViewWidget symbol={symbol} />
        {overlayTitle && (
          <div className="chart-overlay">
            <b>{overlayTitle}</b>
            <span>{overlayText}</span>
          </div>
        )}
      </div>
    </div>
  );
}

function TradingViewWidget({ symbol }: { symbol: string }) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    setFailed(false);
    container.innerHTML = "";

    const widget = document.createElement("div");
    widget.className = "tradingview-widget-container__widget";
    container.appendChild(widget);

    const script = document.createElement("script");
    script.src = "https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js";
    script.async = true;
    script.onerror = () => setFailed(true);
    script.innerHTML = JSON.stringify({
      autosize: true,
      symbol,
      interval: "60",
      timezone: "Asia/Seoul",
      theme: "dark",
      style: "1",
      locale: "en",
      allow_symbol_change: false,
      hide_top_toolbar: true,
      hide_side_toolbar: false,
      calendar: false,
      support_host: "https://www.tradingview.com"
    });
    container.appendChild(script);
  }, [symbol]);

  return (
    <>
      <div className="tradingview-widget-container" ref={containerRef} />
      {failed ? (
        <div className="chart-fallback">
          <b>TradingView failed to load</b>
          <span>This chart is external. Backend data can still be fresh while the TradingView symbol/feed is unavailable.</span>
        </div>
      ) : null}
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
