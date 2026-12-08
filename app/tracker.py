#!/usr/bin/env python3
"""Decision-log outcome tracker.

Reads data/decisions.jsonl, fetches current prices for logged pools from
the CoinGecko Onchain API, and backfills forward returns at 1h / 6h / 24h
after each signal. A FRAGILE call is vindicated when the price falls; the
log keeps the raw numbers either way, so the screener's hit rate is
auditable instead of asserted.

API access goes through coingecko_client.py (COINGECKO_API_KEY env var),
same as scanner.py.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

from coingecko_client import get as cg_get

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / "data" / "decisions.jsonl"
HORIZONS_H = (1, 6, 24)

def parse_ts(s):
    return datetime.strptime(s, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)

def fetch_prices(addresses):
    """Batch price lookup via the multi-pool endpoint (30 per call)."""
    prices = {}
    for i in range(0, len(addresses), 30):
        chunk = addresses[i:i + 30]
        path = "/onchain/networks/solana/pools/multi/" + ",".join(chunk)
        payload = cg_get(path)
        if payload["status"] != 200:
            raise RuntimeError(f"multi pools: HTTP {payload['status']}")
        for item in payload["data"].get("data", []):
            a = item["attributes"]
            try:
                prices[a["address"]] = float(a["base_token_price_usd"])
            except (TypeError, ValueError, KeyError):
                pass
    return prices

def main():
    if not LOG.exists():
        print("no decision log yet")
        return
    now = datetime.now(timezone.utc)
    entries = [json.loads(l) for l in LOG.read_text().splitlines() if l.strip()]

    due = {}
    for e in entries:
        age_h = (now - parse_ts(e["ts"])).total_seconds() / 3600
        done = {c["after_h"] for c in (e.get("outcome") or {}).get("checks", [])}
        missing = [h for h in HORIZONS_H if age_h >= h and h not in done]
        if missing:
            due.setdefault(e["pool"], []).append((e, missing))
    if not due:
        print("nothing due for backfill")
        return

    prices = fetch_prices(sorted(due))
    filled = 0
    for addr, jobs in due.items():
        price = prices.get(addr)
        if price is None:
            print(f"{addr}: no current price (pool gone?) - left unfilled")
            continue
        for e, missing in jobs:
            entry_price = e["facts"]["price_usd"]
            if not entry_price:
                continue
            change = (price / entry_price - 1) * 100
            oc = e.get("outcome") or {"checks": []}
            e["outcome"] = oc
            for h in missing:
                oc["checks"].append({"after_h": h, "price_usd": price,
                                      "change_pct": round(change, 2)})
                filled += 1
            oc["checks"].sort(key=lambda c: c["after_h"])

    tmp = LOG.with_suffix(".jsonl.tmp")
    tmp.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in entries) + "\n")
    tmp.replace(LOG)
    print(f"outcome_checks_filled={filled} pools_touched={len(due)}")

if __name__ == "__main__":
    main()
