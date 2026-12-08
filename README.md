# Solana Long-Tail Fragility Screener

**Thin liquidity, churn and violent moves get flagged *before* they unwind — and every flag is graded in public against what the price did next.**

Built for the CoinGecko "Long Tail" Hackathon (Trading & Financial Markets track) on Superteam Earn. This project was created from scratch during the hackathon period (December 2026).

**Live demo:** <!-- DEMO_URL -->https://coingecko-longtail-screener.pages.dev/ (placeholder — updated on deploy)

---

## The problem

Solana's long tail mints hundreds of new DEX pools a day. Most are harmless fun; some are structurally fragile — a pool with $30k of liquidity propping up a $1.5M FDV, volume spinning at 10× the pool's own valuation, or a price that already moved +1,400% in 24 hours. When these unwind, they unwind in minutes, and retail traders are the exit liquidity.

Existing screeners show *what is hot*. Almost none show *what is fragile*, and none of them keep score of their own warnings. This screener does both:

1. It scores every trending/new Solana pool for **fragility** with a transparent, explainable ruleset.
2. It writes every high-fragility call to a **decision log** with a full data snapshot, then **backfills the actual forward returns at 1h / 6h / 24h** — so the screener's hit rate is auditable instead of asserted.

## Does it work? The log grades itself

Live run, 2026-12-04 → 2026-12-08 (data in `data/decisions.jsonl`, regenerate anytime):

| Horizon | Calls graded | Price fell after the flag |
|---|---|---|
| 1h | 416 | 54.6% |
| 6h | 392 | 65.3% |
| 24h | 294 | **81.6%** |

A FRAGILE call is vindicated when the price falls. The raw numbers stay in the log either way — including the calls that were wrong.

## How it works

```
CoinGecko Onchain API (Solana)
  trending_pools + new_pools          multi-pool price lookups
        │                                     ▲
        ▼                                     │
  app/scanner.py ──► fragility score ──► data/decisions.jsonl
        (0–100, five explainable            │  (signal + snapshot)
         components)                        ▼
                                     app/tracker.py
                                     backfills +1h/+6h/+24h returns
                                            │
                                            ▼
                              app/build_dashboard.py ──► web/index.html
```

### The fragility score (0–100, higher = more fragile)

Every component is a pure function of the pool attributes CoinGecko returns — no black box:

| Component | Max pts | What it catches |
|---|---|---|
| Thin liquidity | 30 | Liquidity/FDV ratio < 2% — valuation held up by a puddle |
| Churn | 20 | 24h volume > 5× FDV — the same money spinning, not depth |
| Newborn | 20 | Pool younger than 24h — no track record to trust |
| Violent move | 15 | \|24h price change\| > 200% — unstable price discovery |
| One-sided flow | 15 | > 80% buys or sells over 24h with real trade count |

Pools with zero liquidity or zero FDV are skipped, not scored — missing data says nothing about fragility either way. Signals are logged at score ≥ 50.

## How the CoinGecko API is used

CoinGecko data is the product's core driver — there is no other data source.

| Endpoint | Used for |
|---|---|
| `GET /onchain/networks/solana/trending_pools` | Candidate universe: pools the market is piling into right now |
| `GET /onchain/networks/solana/new_pools` | Candidate universe: pools created minutes ago |
| `GET /onchain/networks/solana/pools/multi/{addresses}` | Batch price lookups (30/call) to grade logged calls at 1h/6h/24h |

Fields consumed per pool: `reserve_in_usd`, `fdv_usd`, `volume_usd.h24`, `price_change_percentage.h24`, `transactions.h24` (buys/sells), `pool_created_at`, `base_token_price_usd`. Calls go to the Pro host (`pro-api.coingecko.com/api/v3`) with the `x-cg-pro-api-key` header; the key is read from the `COINGECKO_API_KEY` environment variable and never stored in this repo.

## How Solana is used

Solana is not a label here — it is the dataset. Every pool scored is a live Solana DEX pool identified by its on-chain pool address (kept in every decision-log record, so any call can be verified against the chain). The screener targets exactly the segment where Solana is most distinctive: the high-velocity long tail of new pool creation, where fragility risk concentrates. Pool age is computed from the on-chain `pool_created_at` timestamp, and forward grading uses the pools' live on-chain prices.

## Run it yourself

Requirements: Python 3.10+, a CoinGecko API key ([get one](https://www.coingecko.com/en/api)).

```bash
git clone https://github.com/lighthousequant/coingecko-longtail-screener.git
cd coingecko-longtail-screener

cp .env.example .env        # fill in your own COINGECKO_API_KEY
export $(cat .env | xargs)

python3 app/scanner.py          # scan Solana pools, log fragile signals
python3 app/tracker.py          # backfill 1h/6h/24h outcomes for due calls
python3 app/build_dashboard.py  # regenerate web/index.html from the data
open web/index.html             # or just read the hosted demo
```

No key handy? The repo ships with real sample data — `data/decisions.jsonl`
(421 graded calls) plus one snapshot pair — so `build_dashboard.py` and the
scoring function work offline out of the box.

## Repository layout

```
app/
  coingecko_client.py   API client (key from env, Pro host, header auth)
  scanner.py            pool fetch + fragility scoring + decision log writer
  tracker.py            forward-return backfill (1h / 6h / 24h)
  build_dashboard.py    static dashboard generator (no framework, one file)
data/
  decisions.jsonl       the decision log: every call + its graded outcome
  snapshot-*.json       sample API snapshots (example input)
web/
  index.html            the dashboard (hosted as the live demo)
```

## Screenshots

<!-- Screenshots of the live dashboard are added with the demo deployment. -->

## Notes

- Data source: CoinGecko Onchain API (Solana network), credited on the dashboard itself.
- Scores are a transparent ruleset, published so anyone can disagree with them line by line.
- Not financial advice. Fragility is a risk lens, not a sell signal.
