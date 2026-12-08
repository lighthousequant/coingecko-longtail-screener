#!/usr/bin/env python3
"""Build the static dashboard (index.html) from snapshots + decision log.

Reads the newest snapshot files and data/decisions.jsonl, writes
web/index.html. No framework, no build step: one file a judge can open.
Data source attribution (CoinGecko) is rendered on the page, as the
hackathon rules require.
"""
import glob, html, json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
WEB = ROOT / "web"

def load_latest_snapshot():
    files = sorted(glob.glob(str(DATA / "snapshot-*.json")))
    pools = {}
    for f in files[-4:]:  # newest two endpoint snapshots (2 files per run)
        for p in json.loads(Path(f).read_text()):
            pools[p["attributes"]["address"]] = p
    return pools

def fnum(x, d=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return d

def main():
    import sys
    sys.path.insert(0, str(ROOT / "app"))
    from scanner import score_pool

    pools = load_latest_snapshot()
    rows = []
    for addr, p in pools.items():
        r = score_pool(p)
        if r is None:
            continue
        score, parts, facts = r
        rows.append((score, p["attributes"].get("name", "?"), addr, facts))
    rows.sort(reverse=True)

    entries = []
    log = DATA / "decisions.jsonl"
    if log.exists():
        entries = [json.loads(l) for l in log.read_text().splitlines() if l.strip()]
    entries.sort(key=lambda e: e["ts"], reverse=True)

    filled_1h = [c for e in entries for c in (e.get("outcome") or {}).get("checks", [])
                 if c["after_h"] == 1]
    fell = sum(1 for c in filled_1h if c["change_pct"] < 0)
    hit = f"{fell}/{len(filled_1h)}" if filled_1h else "n/a"

    def money(v):
        return f"${v:,.0f}"

    pool_rows = "\n".join(
        f"<tr><td class='score'>{s:.0f}</td><td>{html.escape(n)}</td>"
        f"<td>{money(f['liquidity_usd'])}</td><td>{money(f['fdv_usd'])}</td>"
        f"<td class='{'neg' if f['price_change_h24_pct'] < 0 else 'pos'}'>{f['price_change_h24_pct']:+.1f}%</td>"
        f"<td>{f['age_hours']}h</td></tr>"
        for s, n, a, f in rows[:25])

    def checks(e):
        oc = (e.get("outcome") or {}).get("checks", [])
        if not oc:
            return "<span class='mut'>pending</span>"
        return " · ".join(
            f"{c['after_h']}h <b class='{'neg' if c['change_pct'] < 0 else 'pos'}'>{c['change_pct']:+.1f}%</b>"
            for c in oc)

    log_rows = "\n".join(
        f"<tr><td>{e['ts'][4:6]}-{e['ts'][6:8]} {e['ts'][9:11]}:{e['ts'][11:13]}Z</td>"
        f"<td>{html.escape(e['name'])}</td><td class='score'>{e['fragility_score']:.0f}</td>"
        f"<td>{money(e['facts']['liquidity_usd'])}</td><td>{checks(e)}</td></tr>"
        for e in entries[:40])

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Long-Tail Fragility Screener — Solana</title>
<style>
  body {{ background:#0d1117; color:#d6dde6; font:14px/1.5 -apple-system,'Segoe UI',Roboto,sans-serif; margin:0; padding:24px; }}
  h1 {{ font-size:20px; margin:0 0 4px; }} h2 {{ font-size:15px; margin:28px 0 8px; color:#f0f4f8; }}
  .sub {{ color:#8b98a5; margin:0 0 16px; }}
  .stats {{ display:flex; gap:24px; flex-wrap:wrap; margin:16px 0; }}
  .stat b {{ display:block; font-size:22px; color:#fff; }}
  .stat span {{ color:#8b98a5; font-size:12px; }}
  table {{ border-collapse:collapse; width:100%; max-width:980px; }}
  th, td {{ text-align:left; padding:6px 10px; border-bottom:1px solid #21262d; font-variant-numeric:tabular-nums; }}
  th {{ color:#8b98a5; font-weight:600; font-size:12px; text-transform:uppercase; letter-spacing:.04em; }}
  .score {{ color:#ffb454; font-weight:700; }} .neg {{ color:#ff7b72; }} .pos {{ color:#3fb950; }} .mut {{ color:#8b98a5; }}
  footer {{ margin-top:32px; color:#8b98a5; font-size:12px; }}
  a {{ color:#58a6ff; }}
</style></head><body>
<h1>Solana Long-Tail Fragility Screener</h1>
<p class="sub">Thin liquidity, churn and violent moves get flagged <i>before</i> they unwind.
Every flag is written to a decision log and graded against what the price did next. Updated {now}.</p>
<div class="stats">
  <div class="stat"><b>{len(rows)}</b><span>pools scored</span></div>
  <div class="stat"><b>{len(entries)}</b><span>fragility calls logged</span></div>
  <div class="stat"><b>{hit}</b><span>calls down after 1h</span></div>
</div>
<h2>Highest fragility right now</h2>
<table><tr><th>Score</th><th>Pool</th><th>Liquidity</th><th>FDV</th><th>24h</th><th>Age</th></tr>
{pool_rows}</table>
<h2>Decision log — every call, graded in public</h2>
<table><tr><th>Time</th><th>Pool</th><th>Score</th><th>Liquidity</th><th>Forward return</th></tr>
{log_rows}</table>
<footer>Data: CoinGecko Onchain API (Solana network). Scores are a transparent ruleset —
liquidity/FDV depth, volume churn, pool age, 24h move, one-sided flow. Not financial advice.</footer>
</body></html>"""
    WEB.mkdir(exist_ok=True)
    (WEB / "index.html").write_text(page)
    print(f"dashboard written: {WEB / 'index.html'} ({len(page)} bytes), pools={len(rows)}, entries={len(entries)}")

if __name__ == "__main__":
    main()
