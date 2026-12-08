#!/usr/bin/env python3
"""Minimal CoinGecko API client (shipped version).

Reads the API key from the COINGECKO_API_KEY environment variable and calls
the CoinGecko Pro API host. Returns {"status": <http status>, "data": <json
body>} so callers handle errors the same way everywhere.

Get a key at https://www.coingecko.com/en/api — any plan works for a smoke
run; the free/demo tiers are rate-limited, so the scanner's two-page fetch
may need smaller settings there.
"""
import json, os, urllib.error, urllib.parse, urllib.request

BASE = "https://pro-api.coingecko.com/api/v3"


def get(path, params=None):
    key = os.environ.get("COINGECKO_API_KEY")
    if not key:
        raise RuntimeError(
            "COINGECKO_API_KEY is not set. Copy .env.example to .env, fill in "
            "your key, and export it (or export the variable directly).")
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={
        "accept": "application/json",
        "x-cg-pro-api-key": key,
        "User-Agent": "longtail-fragility-screener/1.0",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return {"status": resp.status,
                    "data": json.loads(resp.read().decode("utf-8"))}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:500]
        return {"status": e.code, "data": {"error_body": body}}
