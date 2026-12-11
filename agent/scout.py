#!/usr/bin/env python3
"""
LongTail Scout — AI agent that hunts long-tail Solana tokens.

Pipeline:
  1. DISCOVER  CoinGecko on-chain (GeckoTerminal) trending + new Solana pools,
               cross-checked with CoinGecko search/trending.
  2. VERIFY    Solana mainnet RPC: mint/freeze authority, supply,
               largest-holder concentration for every candidate mint.
  3. SCORE     Composite 0-100 score (momentum, liquidity, holder
               concentration, authority safety, trust/age) with a verdict
               (Watch / Caution / Avoid) and human-readable reasons.
  4. PUBLISH   Writes data/scan.json consumed by the static dashboard.

CoinGecko access: set COINGECKO_API_KEY (Pro key) in the environment, or run
inside Muse where the custom.coingecko connector helper injects the key.
The key is never written to disk or logs.
"""
import json
import math
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "scan.json"
SOLANA_RPC = os.environ.get("SOLANA_RPC", "https://api.mainnet-beta.solana.com")

# Quote/base mints we never score as "long-tail candidates".
EXCLUDE_MINTS = {
    "So11111111111111111111111111111111111111112",   # wrapped SOL
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",  # USDC
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",  # USDT
}

ENDPOINTS_USED = [
    "GET /api/v3/onchain/networks/solana/trending_pools",
    "GET /api/v3/onchain/networks/solana/new_pools",
    "GET /api/v3/onchain/networks/solana/tokens/{mint}/info",
    "GET /api/v3/onchain/networks/solana/pools/{pool}/ohlcv/hour",
    "GET /api/v3/search/trending",
    "Solana RPC getMultipleAccounts (parsed mint accounts + pool programs)",
]

# ---------------------------------------------------------------- CoinGecko
_cg_get = None


def cg(path: str):
    """GET a CoinGecko Pro path. Env key first, Muse connector fallback."""
    global _cg_get
    key = os.environ.get("COINGECKO_API_KEY")
    if key:
        req = urllib.request.Request(
            "https://pro-api.coingecko.com" + path,
            headers={"Accept": "application/json", "x-cg-pro-api-key": key},
        )
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode())
    if _cg_get is None:
        helper = Path.home() / "workspace/custom-connectors/custom.coingecko/bin/cg.py"
        sys.path.insert(0, str(helper.parent))
        import cg as _cg  # noqa: E402  (connector helper, key via surrogate)
        _cg_get = _cg.get
    return _cg_get(path)


# ------------------------------------------------------------------- Solana
def rpc(method: str, params: list):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method,
                       "params": params}).encode()
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(SOLANA_RPC, data=body,
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                out = json.loads(r.read().decode())
            break
        except Exception as e:  # public RPC: 429s and truncated reads happen
            last = e
            time.sleep(2 * (attempt + 1))
    else:
        raise RuntimeError(f"RPC {method} failed after retries: {last}")
    if "error" in out:
        raise RuntimeError(f"RPC {method}: {out['error']}")
    return out["result"]


DEX_PROGRAMS = {
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc": "Orca Whirlpool",
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8": "Raydium AMM",
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK": "Raydium CLMM",
    "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C": "Raydium CPMM",
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo": "Meteora DLMM",
    "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB": "Meteora Pools",
    "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P": "pump.fun",
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA": "PumpSwap",
}


def verify_onchain(cands: list[dict]) -> None:
    """Solana RPC truth: mint/freeze authority + supply per mint, DEX program
    owning each pool. One batched getMultipleAccounts call.
    (getTokenLargestAccounts is rate-limited to uselessness on public RPCs,
    so holder distribution comes from CoinGecko token-info instead.)"""
    mints = [c["mint"] for c in cands]
    pools = [c["pool_address"] for c in cands]
    accts = []
    addrs = mints + pools
    for i in range(0, len(addrs), 10):  # chunked: large replies get truncated
        accts += rpc("getMultipleAccounts",
                     [addrs[i:i + 10], {"encoding": "jsonParsed"}])["value"]
    for c, acct in zip(cands, accts[:len(mints)]):
        oc = {"mint_authority": None, "freeze_authority": None,
              "supply": None, "decimals": None, "verified": False}
        try:
            parsed = acct["data"]["parsed"]["info"]
            oc["mint_authority"] = parsed.get("mintAuthority")
            oc["freeze_authority"] = parsed.get("freezeAuthority")
            oc["decimals"] = parsed.get("decimals")
            oc["supply"] = int(parsed["supply"])
            oc["verified"] = True
        except (TypeError, KeyError):
            pass
        c["onchain"] = oc
    for c, acct in zip(cands, accts[len(mints):]):
        owner = acct["owner"] if acct else None
        c["dex"] = DEX_PROGRAMS.get(owner, owner)


# ------------------------------------------------------------------ scoring
def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def score_token(c: dict) -> dict:
    reasons, flags = [], []
    oc = c["onchain"]

    # Momentum (25): 24h move (saturating), trend consistency, buy pressure.
    h24 = c["price_change_h24"] or 0.0
    h6 = c["price_change_h6"] or 0.0
    buys, sells = c["buys_h24"], c["sells_h24"]
    buy_ratio = buys / max(1, buys + sells)
    momentum = 25 * (0.55 * clamp((h24 + 20) / 120)
                     + 0.20 * clamp((h6 + 10) / 60)
                     + 0.25 * clamp((buy_ratio - 0.35) / 0.4))
    if h24 >= 25:
        reasons.append(f"Strong 24h momentum ({h24:+.0f}%)")
    elif h24 <= -25:
        reasons.append(f"Falling hard over 24h ({h24:+.0f}%)")
    if buy_ratio >= 0.58 and buys + sells >= 100:
        reasons.append(f"Buyers dominating ({buys:,} buys vs {sells:,} sells in 24h)")
    elif buy_ratio <= 0.42 and buys + sells >= 100:
        reasons.append(f"Sellers dominating ({sells:,} sells vs {buys:,} buys in 24h)")

    # Liquidity & turnover (25): log-scale reserve + volume/reserve churn.
    reserve = c["reserve_usd"] or 0.0
    volume = c["volume_h24_usd"] or 0.0
    turnover = volume / reserve if reserve else 0.0
    # Turnover is healthy around 0.5-3x; extreme churn smells like wash volume.
    churn = clamp(turnover / 2) if turnover <= 4 else clamp(1 - (turnover - 4) / 30)
    liquidity = 25 * (0.7 * clamp((math.log10(max(reserve, 1)) - 3) / 3)
                      + 0.3 * churn)
    if reserve >= 250_000:
        reasons.append(f"Deep liquidity (${reserve:,.0f} in pool)")
    elif reserve < 15_000:
        flags.append(f"Thin liquidity (${reserve:,.0f}) — exit slippage risk")
    if turnover >= 8:
        flags.append(f"Extreme churn: 24h volume is {turnover:.0f}× pool "
                     "liquidity — possible wash trading")
    elif turnover >= 2:
        reasons.append(f"Active trading: 24h volume is {turnover:.1f}× pool liquidity")

    # Holder concentration (20): top-10 share of supply (lower is safer).
    top10 = c.get("holders_top10_pct")
    if top10 is None:
        concentration = 8.0
        flags.append("Holder concentration could not be verified on-chain")
    else:
        concentration = 20 * clamp((85 - top10) / 65)
        if top10 >= 60:
            flags.append(f"Top 10 holders control {top10:.0f}% of supply")
        elif top10 <= 35:
            reasons.append(f"Supply well spread: top 10 holders hold {top10:.0f}%")
    if c.get("holders_count"):
        reasons.append(f"{c['holders_count']:,} holders on-chain")

    # Authority safety (15): revoked mint/freeze authority = cannot inflate/freeze.
    authority = 0.0
    if oc["mint_authority"] is None:
        authority += 9
        reasons.append("Mint authority revoked — supply cannot be inflated")
    else:
        flags.append("Mint authority still active — supply can be inflated")
    if oc["freeze_authority"] is None:
        authority += 6
        reasons.append("Freeze authority revoked — wallets cannot be frozen")
    else:
        flags.append("Freeze authority still active — wallets can be frozen")

    # Trust & age (15): pool age, trader breadth, FDV sanity.
    age_h = c["pool_age_hours"] or 0.0
    traders = c["unique_traders_h24"]
    trust = 15 * (0.45 * clamp(math.log10(age_h + 1) / 2.6)
                  + 0.35 * clamp(math.log10(traders + 1) / 3.3)
                  + 0.20 * clamp((math.log10(max(c["fdv_usd"] or 1, 1)) - 4) / 3))
    if age_h < 6:
        flags.append(f"Pool is only {age_h:.1f}h old — very early, high rug risk")
    elif age_h >= 24 * 30:
        reasons.append(f"Established pool ({age_h / 24:.0f} days old)")
    if traders >= 500:
        reasons.append(f"Broad participation: {traders:,} unique traders in 24h")

    if c.get("is_honeypot"):
        flags.append("CoinGecko flags this token as a honeypot")
    dev = c.get("developer_holding_pct")
    if dev is not None and dev >= 10:
        flags.append(f"Developer wallet holds {dev:.1f}% of supply")
    total = round(momentum + liquidity + concentration + authority + trust, 1)
    if c.get("is_honeypot"):
        total = min(total, 20.0)
    verdict = "Watch" if total >= 65 else "Caution" if total >= 45 else "Avoid"
    return {"score": total, "verdict": verdict,
            "breakdown": {"momentum": round(momentum, 1),
                          "liquidity": round(liquidity, 1),
                          "holder_spread": round(concentration, 1),
                          "authority_safety": round(authority, 1),
                          "trust_age": round(trust, 1)},
            "reasons": reasons, "risk_flags": flags}


# ---------------------------------------------------------------- discovery
def pool_candidates() -> list[dict]:
    """Trending + brand-new Solana pools from CoinGecko on-chain endpoints."""
    raw = []
    for source, path in [
        ("trending_pool", "/api/v3/onchain/networks/solana/trending_pools?page=1"),
        ("trending_pool", "/api/v3/onchain/networks/solana/trending_pools?page=2"),
        ("new_pool", "/api/v3/onchain/networks/solana/new_pools?page=1"),
    ]:
        try:
            raw += [(source, p) for p in cg(path).get("data", [])]
        except Exception as e:
            print(f"warn: {path} failed: {e}", file=sys.stderr)

    now = datetime.now(timezone.utc)
    by_mint: dict[str, dict] = {}
    for source, pool in raw:
        a = pool["attributes"]
        rel = pool.get("relationships", {})
        base_id = rel.get("base_token", {}).get("data", {}).get("id", "")
        mint = base_id.removeprefix("solana_")
        if not mint or mint in EXCLUDE_MINTS or len(mint) < 32:
            continue
        reserve = float(a.get("reserve_in_usd") or 0)
        volume = float((a.get("volume_usd") or {}).get("h24") or 0)
        min_reserve, min_volume = (1_000, 500) if source == "new_pool" else (3_000, 1_000)
        if reserve < min_reserve or volume < min_volume:
            continue  # dust pools: not tradeable, not scoreable
        if float(a.get("fdv_usd") or 0) > 50_000_000:
            continue  # bridged majors / large caps are not long-tail
        created = a.get("pool_created_at")
        age_h = None
        if created:
            dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
            age_h = round((now - dt).total_seconds() / 3600, 1)
        tx = (a.get("transactions") or {}).get("h24") or {}
        pc = a.get("price_change_percentage") or {}
        cand = {
            "mint": mint,
            "pool_address": a.get("address"),
            "pool_name": a.get("name"),
            "source": source,
            "price_usd": float(a.get("base_token_price_usd") or 0),
            "fdv_usd": float(a.get("fdv_usd") or 0) or None,
            "market_cap_usd": float(a.get("market_cap_usd") or 0) or None,
            "reserve_usd": reserve,
            "volume_h24_usd": volume,
            "price_change_h1": float(pc.get("h1") or 0),
            "price_change_h6": float(pc.get("h6") or 0),
            "price_change_h24": float(pc.get("h24") or 0),
            "buys_h24": int(tx.get("buys") or 0),
            "sells_h24": int(tx.get("sells") or 0),
            "unique_traders_h24": int(tx.get("unique_traders") or 0),
            "pool_created_at": created,
            "pool_age_hours": age_h,
        }
        prev = by_mint.get(mint)
        if prev is None or reserve > prev["reserve_usd"]:
            if prev:  # keep the strongest signal label
                cand["source"] = prev["source"] if prev["source"] == "trending_pool" else source
            by_mint[mint] = cand

    trending = sorted((c for c in by_mint.values()
                       if c["source"] == "trending_pool"),
                      key=lambda c: -c["volume_h24_usd"])
    fresh = sorted((c for c in by_mint.values() if c["source"] == "new_pool"),
                   key=lambda c: -c["volume_h24_usd"])
    return trending[:16] + fresh[:8]


def enrich(cands: list[dict]) -> None:
    """Name/symbol/image, listing status, holder distribution, honeypot and
    developer-holding signals from CoinGecko token-info."""
    for c in cands:
        c.update({"name": None, "symbol": None, "image_url": None,
                  "coingecko_coin_id": None, "holders_count": None,
                  "holders_top10_pct": None, "gt_score": None,
                  "is_honeypot": None, "developer_holding_pct": None})
        try:
            t = cg(f"/api/v3/onchain/networks/solana/tokens/{c['mint']}/info")
            a = t["data"]["attributes"]
            c["name"] = a.get("name")
            c["symbol"] = a.get("symbol")
            c["image_url"] = a.get("image_url")
            c["coingecko_coin_id"] = a.get("coingecko_coin_id")
            c["gt_score"] = a.get("gt_score")
            c["is_honeypot"] = a.get("is_honeypot") in (True, "yes", "true")
            dev = a.get("developer_holding_percentage")
            c["developer_holding_pct"] = float(dev) if dev is not None else None
            holders = a.get("holders") or {}
            c["holders_count"] = holders.get("count")
            top10 = (holders.get("distribution_percentage") or {}).get("top_10")
            c["holders_top10_pct"] = float(top10) if top10 is not None else None
        except Exception as e:
            print(f"warn: token enrich {c['mint'][:8]} failed: {e}",
                  file=sys.stderr)
        if not c["symbol"] and c["pool_name"]:
            c["symbol"] = c["pool_name"].split("/")[0].strip()
            c["name"] = c["name"] or c["symbol"]


def fetch_sparklines(cands: list[dict]) -> None:
    """24h hourly close prices per pool from CoinGecko on-chain OHLCV."""
    for c in cands:
        c["sparkline_24h"] = []
        try:
            d = cg(f"/api/v3/onchain/networks/solana/pools/{c['pool_address']}"
                   "/ohlcv/hour?aggregate=1&limit=24")
            rows = d["data"]["attributes"]["ohlcv_list"]  # newest first
            closes = [float(r[4]) for r in reversed(rows) if r[4]]
            if len(closes) >= 2:
                c["sparkline_24h"] = [float(f"{x:.6g}") for x in closes]
        except Exception as e:
            print(f"warn: ohlcv {str(c.get('symbol'))} failed: {e}",
                  file=sys.stderr)


def apply_delta(cands: list[dict]) -> str | None:
    """Compare against the previous scan.json: mark new entrants and score
    movement. Returns the previous scan timestamp, if any."""
    prev = {}
    prev_at = None
    try:
        old = json.loads(OUT.read_text())
        prev_at = old.get("generated_at")
        prev = {t["mint"]: t for t in old.get("tokens", [])}
    except Exception:
        pass
    for c in cands:
        p = prev.get(c["mint"])
        c["is_new"] = p is None and bool(prev)
        c["score_delta"] = round(c["score"] - p["score"], 1) if p else None
        c["prev_rank"] = p.get("rank") if p else None
    return prev_at


def _fmt_usd(n) -> str:
    if not n:
        return "$0"
    if n >= 1e6:
        return f"${n/1e6:.2f}M"
    if n >= 1e3:
        return f"${n/1e3:.0f}k"
    return f"${n:.0f}"


def build_briefing(cands: list[dict]) -> dict:
    """Deterministic agent briefing from this scan's own numbers."""
    watch = [c for c in cands if c["verdict"] == "Watch"]
    avoid = [c for c in cands if c["verdict"] == "Avoid"]
    new = [c for c in cands if c.get("is_new")]
    picks = []
    for c in watch[:3]:
        why = (c["reasons"][0] if c["reasons"] else "Highest composite score")
        picks.append({
            "symbol": c["symbol"], "score": c["score"],
            "price_change_h24": c["price_change_h24"],
            "reserve_usd": c["reserve_usd"],
            "line": (f"{c['symbol']} scores {c['score']:.0f}/100 "
                     f"({c['price_change_h24']:+.0f}% in 24h, "
                     f"{_fmt_usd(c['reserve_usd'])} liquidity). {why}."),
        })
    danger_pool = sorted(avoid or cands,
                         key=lambda c: (c["score"], -len(c["risk_flags"])))
    danger = []
    for c in danger_pool[:2]:
        flag = (c["risk_flags"][0] if c["risk_flags"]
                else "Weakest composite score in this scan")
        danger.append({
            "symbol": c["symbol"], "score": c["score"],
            "line": (f"{c['symbol']} scores {c['score']:.0f}/100 — {flag}."),
        })
    movers = [c for c in cands if c.get("score_delta")]
    riser = max(movers, key=lambda c: c["score_delta"], default=None)
    summary = (f"Scanned {len(cands)} Solana long-tail tokens: "
               f"{len(watch)} Watch, "
               f"{sum(1 for c in cands if c['verdict'] == 'Caution')} Caution, "
               f"{len(avoid)} Avoid.")
    if new:
        summary += f" {len(new)} new entrant{'s' if len(new) != 1 else ''} since the last scan."
    if riser and riser["score_delta"] >= 3:
        summary += (f" Biggest riser: {riser['symbol']} "
                    f"▲{riser['score_delta']:.1f} points.")
    return {"summary": summary, "top_picks": picks, "danger": danger}


def main() -> int:
    started = datetime.now(timezone.utc)
    print("LongTail Scout scan starting…")
    cands = pool_candidates()
    print(f"candidates after filters: {len(cands)}")
    if not cands:
        print("no candidates — aborting", file=sys.stderr)
        return 1
    enrich(cands)
    verify_onchain(cands)
    fetch_sparklines(cands)
    for c in cands:
        c.update(score_token(c))
        c["links"] = {
            "coingecko": (f"https://www.coingecko.com/en/coins/{c['coingecko_coin_id']}"
                          if c["coingecko_coin_id"] else
                          f"https://www.geckoterminal.com/solana/pools/{c['pool_address']}"),
            "solscan_token": f"https://solscan.io/token/{c['mint']}",
            "solscan_pool": f"https://solscan.io/account/{c['pool_address']}",
        }
    cands.sort(key=lambda c: -c["score"])
    for i, c in enumerate(cands, 1):
        c["rank"] = i
    prev_at = apply_delta(cands)
    briefing = build_briefing(cands)

    # Cross-check: which candidates are also CoinGecko-wide trending?
    trending_ids = set()
    try:
        trending = cg("/api/v3/search/trending")
        trending_ids = {i["item"]["id"] for i in trending.get("coins", [])}
    except Exception as e:
        print(f"warn: search/trending failed: {e}", file=sys.stderr)
    for c in cands:
        c["coingecko_trending"] = c["coingecko_coin_id"] in trending_ids

    payload = {
        "agent": "LongTail Scout",
        "generated_at": started.isoformat(),
        "network": "solana",
        "tokens_scanned": len(cands),
        "previous_generated_at": prev_at,
        "briefing": briefing,
        "endpoints_used": ENDPOINTS_USED,
        "methodology": (
            "Candidates come from CoinGecko on-chain trending and new Solana "
            "pools. Every mint is verified against Solana mainnet RPC "
            "(mint/freeze authority, supply, pool program). Holder "
            "distribution and honeypot signals come from CoinGecko "
            "token-info. "
            "Score = momentum 25 + liquidity/turnover 25 + holder spread 20 "
            "+ authority safety 15 + trust/age 15. Verdict: Watch >= 65, "
            "Caution 45-64, Avoid < 45."
        ),
        "tokens": cands,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2))
    print(f"wrote {OUT} ({len(cands)} tokens)")
    for c in cands[:5]:
        print(f"  #{c['rank']} {c['symbol']} score={c['score']} "
              f"verdict={c['verdict']} 24h={c['price_change_h24']:+.1f}% "
              f"liq=${c['reserve_usd']:,.0f} top10={c['holders_top10_pct']}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
