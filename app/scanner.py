#!/usr/bin/env python3
"""Solana long-tail fragility scanner (dev runner).

Fetches Solana pool data from the CoinGecko Onchain API, scores each pool's
fragility, and appends high-fragility signals to a decision log (JSONL).
Outcomes are backfilled later by tracker.py so every logged call can be
judged against what the price actually did next.

API access goes through coingecko_client.py, which reads COINGECKO_API_KEY
from the environment. The key never lives in this repo.
"""
import json, time
from datetime import datetime, timezone
from pathlib import Path

from coingecko_client import get as cg_get

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

ENDPOINTS = [
    ("trending_pools", "/onchain/networks/solana/trending_pools"),
    ("new_pools", "/onchain/networks/solana/new_pools"),
]

def fetch(name, path, pages=2):
    pools = []
    for page in range(1, pages + 1):
        payload = cg_get(path, {"page": page})
        if payload["status"] != 200:
            raise RuntimeError(f"{name} page {page}: HTTP {payload['status']}")
        pools.extend(payload["data"].get("data", []))
        time.sleep(0.3)
    return pools

def fnum(x, default=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default

def score_pool(p):
    """Fragility score 0-100 (higher = more fragile). Pure function of the
    pool attributes CoinGecko returns; every component is explainable.
    Returns None when the pool's data is too incomplete to judge (brand-new
    pools often come back with zero liquidity and zero FDV, which says
    nothing about fragility either way)."""
    a = p["attributes"]
    liq = fnum(a.get("reserve_in_usd"))
    fdv = fnum(a.get("fdv_usd")) or fnum(a.get("market_cap_usd"))
    if liq <= 0 or fdv <= 0:
        return None
    vol24 = fnum((a.get("volume_usd") or {}).get("h24"))
    pc = a.get("price_change_percentage") or {}
    h24 = abs(fnum(pc.get("h24")))
    tx = (a.get("transactions") or {}).get("h24") or {}
    buys, sells = fnum(tx.get("buys")), fnum(tx.get("sells"))
    created = a.get("pool_created_at")
    age_h = None
    if created:
        t = datetime.fromisoformat(created.replace("Z", "+00:00"))
        age_h = (datetime.now(timezone.utc) - t).total_seconds() / 3600

    parts = {}
    # Thin liquidity relative to valuation: the classic long-tail trap.
    ratio = (liq / fdv) if fdv > 0 else 0.0
    parts["thin_liquidity"] = 30.0 if ratio < 0.02 else 20.0 if ratio < 0.05 else \
        10.0 if ratio < 0.10 else 0.0
    # Churn: 24h volume dwarfing FDV means the same money spinning, not depth.
    churn = (vol24 / fdv) if fdv > 0 else 0.0
    parts["churn"] = 20.0 if churn > 5 else 12.0 if churn > 2 else 5.0 if churn > 1 else 0.0
    # Newborn pools have no track record to trust.
    parts["newborn"] = 20.0 if age_h is not None and age_h < 24 else \
        10.0 if age_h is not None and age_h < 72 else 0.0
    # Violent 24h moves in either direction mark unstable price discovery.
    parts["violent_move"] = 15.0 if h24 > 200 else 10.0 if h24 > 100 else \
        5.0 if h24 > 50 else 0.0
    # One-sided flow: almost all buys or almost all sells.
    tot = buys + sells
    imb = abs(buys - sells) / tot if tot > 0 else 0.0
    parts["one_sided_flow"] = 15.0 if imb > 0.8 and tot >= 50 else \
        8.0 if imb > 0.65 and tot >= 50 else 0.0

    return round(sum(parts.values()), 1), parts, {
        "liquidity_usd": liq, "fdv_usd": fdv, "volume_h24_usd": vol24,
        "liq_fdv_ratio": round(ratio, 4), "vol_fdv_churn": round(churn, 2),
        "price_change_h24_pct": fnum(pc.get("h24")), "age_hours": None if age_h is None else round(age_h, 1),
        "buys_h24": int(buys), "sells_h24": int(sells),
        "price_usd": fnum(a.get("base_token_price_usd")),
    }

def main(threshold=50.0):
    DATA.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    seen, scored, incomplete = {}, [], 0
    for name, path in ENDPOINTS:
        pools = fetch(name, path)
        snap = DATA / f"snapshot-{name}-{ts}.json"
        snap.write_text(json.dumps(pools, ensure_ascii=False))
        for p in pools:
            seen[p["attributes"]["address"]] = p
    for addr, p in seen.items():
        result = score_pool(p)
        if result is None:
            incomplete += 1
            continue
        score, parts, facts = result
        scored.append((score, p["attributes"].get("name", "?"), addr, parts, facts))
    scored.sort(reverse=True)

    log_path = DATA / "decisions.jsonl"
    logged = 0
    with log_path.open("a") as fh:
        for score, name, addr, parts, facts in scored:
            if score < threshold:
                continue
            fh.write(json.dumps({
                "ts": ts, "signal": "FRAGILE", "pool": addr, "name": name,
                "fragility_score": score, "score_parts": parts, "facts": facts,
                "outcome": None,
            }, ensure_ascii=False) + "\n")
            logged += 1

    print(f"pools_scanned={len(scored) + incomplete} scored={len(scored)} "
          f"data_incomplete_skipped={incomplete} signals_logged={logged} threshold={threshold}")
    for score, name, addr, parts, facts in scored[:10]:
        print(f"{score:5.1f}  {name:28s}  liq=${facts['liquidity_usd']:>10,.0f}  "
              f"fdv=${facts['fdv_usd']:>10,.0f}  h24={facts['price_change_h24_pct']:+7.1f}%  age={facts['age_hours']}h")

if __name__ == "__main__":
    main()
