# 🔭 LongTail Scout

**An AI agent that hunts long-tail Solana tokens — and shows its work.**

Built for the **Long Tail hackathon** (CoinGecko API × Superteam, AI Agents track).

**Live dashboard:** https://savyznv1.github.io/longtail-scout/ · **Repo:** https://github.com/savyznv1/longtail-scout

## The problem

Every day, hundreds of new tokens launch on Solana. The interesting ones — the
long tail — move hours or days before they ever get a CoinGecko listing page.
By the time a human finds them through social media, the move is over or the
rug has already happened. Checking each candidate manually (liquidity, holder
concentration, mint/freeze authority, buy/sell pressure) takes minutes per
token, and nobody can do that for every new pool.

## The solution

LongTail Scout is an autonomous research agent that runs a four-stage pipeline:

1. **Discover** — pulls *trending* and *brand-new* Solana pools from CoinGecko's
   on-chain (GeckoTerminal) endpoints. This surfaces pre-listing tokens that
   have no CoinGecko coin page yet.
2. **Verify** — every candidate mint is checked against **Solana mainnet RPC**:
   mint authority, freeze authority, supply, and largest-holder concentration.
   Market data says what is moving; the chain says whether it can be trusted.
3. **Score** — a transparent, deterministic 0–100 composite score:
   momentum 25 · liquidity & turnover 25 · holder spread 20 ·
   authority safety 15 · trust & age 15.
4. **Explain** — each token gets a verdict (**Watch** ≥ 65, **Caution** 45–64,
   **Avoid** < 45) with plain-language reasons and explicit risk flags
   (e.g. *"Freeze authority still active — wallets can be frozen"*,
   *"Top 10 accounts hold 72% of supply"*).

Results are published to a static dashboard (`index.html`) that anyone can open
during judging — no wallet, no login, no build step.

### Agent features

- **Agent briefing** — every scan opens with a deterministic briefing: the
  top 3 picks, the 2 most dangerous tokens, new entrants since the last scan,
  and the biggest score riser. Generated from the scan's own numbers, never
  free-form text.
- **24h sparklines** — hourly OHLCV closes per pool, rendered on every card.
- **Scan-over-scan delta** — tokens new to the list get a `New` badge;
  returning tokens show their score movement (▲/▼) versus the previous scan.
- **Auto-refresh** — a GitHub Actions workflow (`.github/workflows/scan.yml`)
  re-runs the agent on a 6-hourly schedule and commits fresh `data/scan.json`
  for the GitHub Pages dashboard (GitHub may delay scheduled runs on quiet
  repos). Every scan is timestamped on the dashboard, so exactly how fresh
  the data is stays visible. It reads the key from the `COINGECKO_API_KEY`
  repository secret.

## Architecture

```
CoinGecko Pro API                          Solana mainnet RPC
├─ /onchain/.../trending_pools             ├─ getMultipleAccounts (parsed mints)
├─ /onchain/.../new_pools                  ├─ pool owner → DEX program
├─ /onchain/.../tokens/{mint}              └─ getTokenSupply (via parsed mint)
└─ /search/trending (cross-check)
            \                              /
             └──── agent/scout.py ────────┘
                    discover → verify → score → explain
                              │
                        data/scan.json
                              │
              index.html + styles.css + app.js  (static dashboard)
```

## CoinGecko endpoints used (exact)

| Endpoint | Purpose |
|---|---|
| `GET /api/v3/onchain/networks/solana/trending_pools` | Momentum candidates: price change (1h/6h/24h), volume, reserve, buys/sells, unique traders |
| `GET /api/v3/onchain/networks/solana/new_pools` | Fresh launches — the true long tail, often pre-listing |
| `GET /api/v3/onchain/networks/solana/tokens/{mint}/info` | Name, symbol, image, listing status, holder distribution, honeypot + developer-holding signals |
| `GET /api/v3/onchain/networks/solana/pools/{pool}/ohlcv/hour` | 24 hourly closes per pool → sparkline on every card |
| `GET /api/v3/search/trending` | Cross-check: is a candidate also trending CoinGecko-wide? |

## Solana on-chain component

Every scored token is verified live against Solana mainnet
(`https://api.mainnet-beta.solana.com`, overridable via `SOLANA_RPC`):

- `getMultipleAccounts` with `jsonParsed` — mint authority, freeze authority,
  supply, decimals for all candidate mints in one call.
- Pool account owner → DEX program identification (Orca, Raydium, Meteora,
  pump.fun, PumpSwap).
- Holder concentration comes from CoinGecko token-info (the public RPC's
  `getTokenLargestAccounts` is rate-limited to unusability); it includes pool
  vault accounts, so it is an upper bound, not proof of insider control.

## Run it

```bash
# 1. Provide a CoinGecko Pro API key (never commit it)
export COINGECKO_API_KEY=your_key_here

# 2. Run the agent — writes data/scan.json with live data
python3 agent/scout.py

# 3. Serve the dashboard
python3 -m http.server 8000
# open http://localhost:8000
```

Requirements: Python 3.10+ standard library only. No dependencies, no build step.

## Scoring details

- **Momentum (25)** — 24h price change (saturating curve so +500% ≠ 5× +100%),
  6h trend consistency, buy/sell ratio.
- **Liquidity & turnover (25)** — log-scale pool reserve plus volume/reserve
  churn (a hot pool with thin liquidity is an exit trap).
- **Holder spread (20)** — inverse of top-10 holder share of supply.
- **Authority safety (15)** — mint authority revoked (+9), freeze authority
  revoked (+6).
- **Trust & age (15)** — pool age, unique-trader breadth, FDV sanity.

Dust pools (reserve < $3k or 24h volume < $1k) and wrapped SOL/USDC/USDT are
filtered out before scoring.

## Roadmap

- Score-change alerts (Telegram/Discord) on top of the 6-hourly auto-scan.
- Wallet-aware mode: score tokens against a user's existing holdings.
- Backtesting: track how Watch/Caution/Avoid verdicts performed after 24h/7d.
- More networks (Base, BNB Chain) via the same CoinGecko on-chain endpoints.
- Optional execution layer: one-click swap links for Watch-listed tokens.

## Disclaimer

Research tooling, not financial advice. Scores are heuristic signals from
public market and on-chain data; always verify before trading.
