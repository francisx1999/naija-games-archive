#!/usr/bin/env python3
"""
Rebuild fx_rates.json from open data — no hand-typed rates, no API key.

Source: World Bank Open Data, indicator PA.NUS.FCRF
        "Official exchange rate (LCU per US$, period average)"
        https://api.worldbank.org/v2/country/{ISO3}/indicator/PA.NUS.FCRF
        Licence: CC BY 4.0 — free to redistribute, which is the whole point of this project.

Why the World Bank and not a live FX API:
  * it is dated and historical — we convert a 2022 naira figure at the 2022 rate, not today's,
    and most free FX APIs only give you "latest" (or charge for history),
  * it is citable, so a reader can audit any converted figure back to a public source,
  * it needs no key, so the unattended pipeline has no secret to rotate.

Known limitation, stated plainly (also in the whitepaper):
  These are OFFICIAL rates. Nigeria ran a managed official rate well below the parallel-market
  rate until the 2023 float (official ~₦425/$ in 2022 while the street rate was far higher), so
  dollar figures derived for those years read HIGH versus what a studio could actually get for
  its naira. The raw naira figure is always kept alongside, precisely so this choice is auditable
  and reversible.

Granularity is annual (period average), dated YYYY-01-01. A submission is converted at the rate
for its own year. Re-run this script to refresh (e.g. once a year, when the World Bank posts a
new year), then re-run pipeline.py — every derived USD value is recomputed and re-stamped.

Usage:
    python scripts/update_fx.py            # rewrite fx_rates.json
    python scripts/update_fx.py --dry-run  # print what would change, write nothing
"""
from __future__ import annotations
import json, os, sys, time
from datetime import datetime, timezone

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "fx_rates.json")
API = "https://api.worldbank.org/v2/country/{iso3}/indicator/PA.NUS.FCRF"
UA = "NaijaGamesArchive/0.2 (open dataset by Apex Grid Technologies; +https://www.apexgridapps.com)"

# currency -> (World Bank country/aggregate code, why it's here)
CURRENCIES = {
    "NGN": ("NGA", "Nigeria — the primary case"),
    "GBP": ("GBR", "diaspora studios in the UK"),
    "EUR": ("EMU", "diaspora studios in the euro area"),
    "CAD": ("CAN", "diaspora studios in Canada"),
    "ZAR": ("ZAF", "South Africa — the other big African games market"),
    "GHS": ("GHA", "Ghana — nearest neighbouring games scene"),
    "KES": ("KEN", "Kenya — ditto"),
}
FIRST_YEAR = 2015


def fetch(iso3, tries=3):
    """{'YYYY-01-01': rate} of local-currency-units per USD, from the World Bank.

    Retries: the API times out often enough that a single attempt is not reliable. A partial
    table would silently mis-convert money, so a currency that cannot be fetched raises and the
    whole file is left untouched — never half-written.
    """
    for attempt in range(tries):
        try:
            r = requests.get(API.format(iso3=iso3), headers={"User-Agent": UA}, timeout=30,
                             params={"format": "json", "per_page": "100",
                                     "date": f"{FIRST_YEAR}:{datetime.now(timezone.utc).year}"})
            r.raise_for_status()
            break
        except requests.RequestException as e:
            if attempt == tries - 1:
                raise RuntimeError(f"{iso3}: giving up after {tries} tries ({type(e).__name__})")
            print(f"    {iso3}: {type(e).__name__}, retrying…")
            time.sleep(2 ** attempt)
    body = r.json()
    if not isinstance(body, list) or len(body) < 2 or not body[1]:
        raise RuntimeError(f"no data returned for {iso3}: {body!r:.200}")
    out = {}
    for row in body[1]:
        if row.get("value") is None:            # a year the World Bank hasn't posted yet
            continue
        out[f"{row['date']}-01-01"] = round(float(row["value"]), 4)
    if not out:
        raise RuntimeError(f"every year was null for {iso3}")
    return dict(sorted(out.items()))


def main():
    dry = "--dry-run" in sys.argv
    rates = {"USD": {f"{FIRST_YEAR}-01-01": 1.0}}     # the base: 1 USD is 1 USD
    for ccy, (iso3, _why) in CURRENCIES.items():
        series = fetch(iso3)
        rates[ccy] = series
        lo, hi = min(series), max(series)
        print(f"  {ccy} ({iso3}): {len(series)} years, {lo[:4]}–{hi[:4]}, "
              f"latest {series[hi]:,.2f} {ccy}/USD")

    doc = {
        "_comment": [
            "Units of each currency per 1 USD, by effective date. Rebuild with:",
            "    python scripts/update_fx.py",
            "",
            "DO NOT hand-edit the rates: they are fetched from the World Bank so that every",
            "converted figure in the dataset can be audited back to a citable public source.",
            "",
            "Conversion picks the latest rate dated at or before a figure's own date, so a 2022",
            "naira revenue converts at the 2022 rate -- not today's. Each derived metric records",
            "the rate and rate_date it used, and the raw figure is always kept, so any value can",
            "be recomputed or corrected by refreshing this file and re-running pipeline.py.",
            "",
            "LIMITATION: these are OFFICIAL rates (World Bank PA.NUS.FCRF, period average).",
            "Nigeria held the official rate below the parallel-market rate until the 2023 float,",
            "so USD figures derived for those years read high versus what a studio could really",
            "get for its naira. The raw local-currency figure is kept alongside so this is",
            "auditable and reversible. Granularity is annual.",
            "",
            "A currency not listed here is never guessed: the raw figure is kept, no USD twin is",
            "derived, and the row is flagged for human review.",
        ],
        "base": "USD",
        "verified": True,
        "source": "World Bank Open Data, indicator PA.NUS.FCRF (Official exchange rate, LCU per "
                  "US$, period average) — https://api.worldbank.org/v2/country/NGA/indicator/"
                  "PA.NUS.FCRF — licence CC BY 4.0",
        "retrieved_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "rates": rates,
    }

    if dry:
        print("\n--dry-run: fx_rates.json NOT written")
        return
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"\nWrote {OUT}")


if __name__ == "__main__":
    main()
