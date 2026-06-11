# Analysis Summary

Snapshot packaged on 2026-06-11 KST from the live dashboard.

## Polymarket

The Polymarket side tracks active SpaceX-related markets from `/home/ubuntu/HDD1/polymarket/markets_index.parquet`, then fetches trade data from Polymarket APIs and aggregates by proxy wallet, market, and outcome.

The largest Polymarket exposure seen in the snapshot is concentrated in valuation-threshold markets. Large `No` holders are mostly betting that SpaceX IPO valuation will not exceed high thresholds such as `$3T` or `$3.2T`. The biggest previously observed examples were:

- `third-eye`: large `No` exposure around the `$3T` and `$3.2T` IPO market-cap thresholds.
- `0x16c7...3931`: large `Yes` exposure across `$2.2T`, `$2.4T`, and `$3T` thresholds, with large mark-to-market drawdown in the sampled snapshot.
- `pada`: notable profitable `No` exposure around `$2.0T`, `$2.2T`, and `$2.4T` thresholds.

Use `data/polymarket_top_wallets.csv` and `data/polymarket_top_positions.csv` for the current packaged rows.

## Hyperliquid HIP-3

The correct Hyperliquid target is not native `BTC/ETH/SOL/HYPE`. It is the HIP-3 builder perp:

```text
vntl:SPACEX
```

Current snapshot fields include:

- `hl_market.mark_price`
- `hl_market.mid_price`
- `hl_market.oracle_price`
- `hl_market.open_interest`
- `hl_market.day_notional_volume`

The live dashboard now converts `vntl:SPACEX` valuation index into estimated per-share price using 11.87B fully diluted shares.

## Hyperliquid Holder Caveat

Official Hyperliquid API can verify one wallet at a time via `clearinghouseState`, but it does not provide a public endpoint that returns all holders for a given coin. Therefore:

- Recent-trade participant discovery is available from `recentTrades`.
- Current position verification is performed for discovered wallets via `clearinghouseState`.
- True global Top 20 holders requires an indexer such as MoonDev, Nansen, Coinglass, or an equivalent locally maintained address index.

MoonDev endpoints were checked and require an API key for positions feeds.

## Key Corrected Interpretation

`vntl:SPACEX` price `2024` is not `$2024/share`.

It means roughly:

```text
$2.024T valuation
2024 / 11.87 = about $170.5/share
```
