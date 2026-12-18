# Hunting Solana's Long Tail With an AI Agent: What I Built for the Long Tail Hackathon

*By savyznv1 — builder of [LongTail Scout](https://savyznv1.github.io/longtail-scout/), submitted to the CoinGecko API × Superteam "Long Tail" hackathon (AI Agents track, submission #434). Code: [github.com/savyznv1/longtail-scout](https://github.com/savyznv1/longtail-scout) · Demo: [Loom walkthrough](https://www.loom.com/share/47bedb87cd5845a8a4d665d1ed8d0438)*

## The problem: the interesting tokens have no page yet

Every day, hundreds of new tokens launch on Solana. The interesting ones — the long tail — move hours or days before they ever get a CoinGecko listing page. By the time a human finds them through social media, the move is over or the rug has already happened.

Checking each candidate manually takes minutes per token: How deep is the liquidity? Who holds the supply? Is the mint authority still alive, so the creator can print more? Can wallets be frozen? Is the buying real, or one wallet washing itself? Nobody can do that for every new pool, every day. That is exactly the kind of repetitive research an agent should do — if you feed it the right data and make it show its work.

That last part mattered to me. A score nobody can audit is just an opinion with a number attached. So LongTail Scout was designed around one rule: **every verdict must come with plain-language reasons and explicit risk flags**, generated deterministically from the scan's own numbers — never free-form text the model invents.

## How it works: discover, verify, score, explain

The agent runs a four-stage pipeline in a single Python file (standard library only, no dependencies, no build step):

1. **Discover** — pull *trending* and *brand-new* Solana pools from CoinGecko's on-chain (GeckoTerminal) endpoints. This is the key insight of the whole build: the on-chain endpoints surface pre-listing tokens that have no CoinGecko coin page yet. If you only query listed coins, you are structurally late to the long tail.
2. **Verify** — check every candidate mint against Solana mainnet RPC: mint authority, freeze authority, supply, decimals, and which DEX program owns the pool account (Orca, Raydium, Meteora, pump.fun, PumpSwap).
3. **Score** — a transparent 0–100 composite: momentum 25, liquidity & turnover 25, holder spread 20, authority safety 15, trust & age 15.
4. **Explain** — each token gets a verdict (**Watch** ≥ 65, **Caution** 45–64, **Avoid** < 45) with reasons and risk flags like *"Freeze authority still active — wallets can be frozen"* or *"Top 10 accounts hold 72% of supply."*

Results land on a static dashboard anyone can open — no wallet, no login. Every scan opens with an agent briefing (top 3 picks, the 2 most dangerous tokens, new entrants since the last scan, the biggest score riser), each card carries a 24-hour sparkline from hourly OHLCV closes, and returning tokens show their score movement versus the previous scan.

## The data behind the agent

Five CoinGecko endpoints do almost all the work:

| Endpoint | What it gives the agent |
|---|---|
| `GET /api/v3/onchain/networks/solana/trending_pools` | Momentum candidates: price change (1h/6h/24h), volume, reserve, buys/sells, unique traders |
| `GET /api/v3/onchain/networks/solana/new_pools` | Fresh launches — the true long tail, often pre-listing |
| `GET /api/v3/onchain/networks/solana/tokens/{mint}/info` | Name, symbol, image, holder distribution, honeypot and developer-holding signals |
| `GET /api/v3/onchain/networks/solana/pools/{pool}/ohlcv/hour` | 24 hourly closes per pool → the sparkline on every card |
| `GET /api/v3/search/trending` | Cross-check: is a candidate also trending CoinGecko-wide? |

The division of labour between the API and the chain is deliberate. **Market data says what is moving; the chain says whether it can be trusted.** CoinGecko tells me a pool is hot; Solana RPC tells me the mint authority was never revoked. Neither source alone is enough, and the most dangerous tokens are precisely the ones that look great in one and terrible in the other.

## Three honest constraints I hit

**1. "Unknown" is a real answer, and you must design for it.** The token-info honeypot and risk signals sometimes come back as `unknown` rather than a clean boolean. My first instinct was to treat missing data as neutral. That is wrong for a risk tool: an unknown honeypot flag on a brand-new token is itself information. The agent now surfaces it as an explicit flag instead of silently scoring it as safe. If you build on these endpoints, decide your policy for `unknown` before you write the scoring code, not after.

**2. Brand-new pools have no history — literally.** The freshest pools from `new_pools` often have no hourly OHLCV yet, so there is no sparkline and no 6h/24h trend to score. The momentum component has to degrade gracefully: score what exists (early buy/sell pressure, unique traders, reserve), and let pool age count against trust rather than pretending a two-hour-old pool has a track record.

**3. The public Solana RPC will rate-limit you.** Holder concentration ideally comes from `getTokenLargestAccounts`, but on the public RPC that call is rate-limited to unusability at scan scale. I moved holder distribution to CoinGecko's token-info endpoint and kept RPC for what it does reliably in one batched call — `getMultipleAccounts` with `jsonParsed` returns mint/freeze authority, supply and decimals for all candidate mints at once. One caveat I document in the README: the holder figures include pool vault accounts, so top-10 concentration is an *upper bound*, not proof of insider control. Saying that out loud in the UI matters; a risk flag that overstates certainty is its own kind of misinformation.

There was a fourth, operational lesson. The dashboard refreshes through a GitHub Actions workflow on a 6-hourly schedule — but GitHub delays or drops scheduled runs on quiet repositories, so in practice scans landed roughly once a day. My README originally claimed the dashboard was "never stale." It wasn't true, and I corrected it: every scan is timestamped on the dashboard so exactly how fresh the data is stays visible. If your agent publishes on a schedule you don't control, show the timestamp and let users judge.

## Why this stack

I built LongTail Scout with an AI coding agent as my pair, which shaped the choices: Python standard library only, one agent file, a static dashboard, GitHub Pages hosting. Zero dependencies means zero dependency rot, and a static page means judges — and now anyone — can open the result without a wallet, a login, or a build step. The CoinGecko Analyst API access from the hackathon (mine runs to 31 December 2026) made the on-chain endpoints the obvious data layer: one key, one base URL, and coverage of pools that don't exist anywhere else in the CoinGecko product yet.

Scoring details I would defend to another builder: momentum uses a saturating curve so +500% doesn't count as five times +100%; liquidity is log-scale, and volume/reserve churn is scored because a hot pool with thin liquidity is an exit trap; dust pools (reserve under $3k or 24h volume under $1k) and wrapped SOL/USDC/USDT are filtered before scoring so the agent never wastes its briefing on noise.

## What I would tell the next builder

Start from the data you wish existed, then check whether the on-chain endpoints already have it — for pre-listing Solana tokens, they do. Keep the agent's reasoning deterministic and auditable; let the model write code, not verdicts. Treat `unknown` as a signal, design for pools with no history, batch your RPC calls, and never claim freshness you can't prove.

Next on my roadmap: score-change alerts, backtesting how Watch/Caution/Avoid verdicts actually performed after 24h and 7d, and extending the same pipeline to Base and BNB Chain through the same CoinGecko on-chain endpoints.

*LongTail Scout is research tooling, not financial advice. Scores are heuristic signals from public market and on-chain data; always verify before trading.*
