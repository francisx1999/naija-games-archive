#!/usr/bin/env python3
"""
Import Google Form responses (published as CSV) into contributions/*.json.

How it fits together:
  Google Form  →  Google Sheet  →  (File ▸ Share ▸ Publish to web ▸ CSV)  →  public CSV URL
  A scheduled GitHub Action (form-import.yml) runs this script, which:
    1. fetches the CSV,
    2. converts each NEW response row into a contribution,
    3. strict-validates it with the trusted pipeline,
    4. writes clean ones to contributions/ (they get committed and the dataset self-rebuilds),
       and parks borderline ones in pending_review/ for a human — never silently published.

Idempotent: a per-response key (timestamp|name) is recorded in .form_imported.txt so re-runs
never double-import. Studios already present in contributions/ are skipped (curated data wins).

Usage:
    python scripts/import_form.py <csv-url-or-local-path>
    FORM_CSV_URL=<url> python scripts/import_form.py
"""
from __future__ import annotations
import csv, io, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pipeline  # trusted: reuse slugify() + validate()

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTRIB = os.path.join(ROOT, "contributions")
REVIEW = os.path.join(ROOT, "pending_review")
STATE = os.path.join(ROOT, ".form_imported.txt")

METRIC_HEADERS = {           # form column keyword -> metric field
    "total downloads": "total_downloads",
    "team size": "staff",
    "staff": "staff",
    "year founded": "founded_year",
    "annual revenue": "revenue_annual",     # currency-neutral until the currency answer resolves it
    "funding": "funding",                   # ditto
    "number of games": "games_count",
}

# The form asks for money in the currency the respondent actually thinks in (naira for a Nigerian
# studio; £/€/$ for a diaspora one), plus a separate currency question. Naira and dollars get their
# own field names; any other supported currency rides on the neutral field + a "currency" key, and
# pipeline.py derives the USD twin from fx_rates.json either way.
#
# If the currency is missing or unrecognised we leave the field neutral with NO currency ON PURPOSE:
# pipeline.validate() then warns, strict mode blocks, and the row parks in pending_review/ — because
# silently treating ₦5,000,000 as $5,000,000 would overstate a studio's revenue by ~1,500×.
MONEY_BY_CCY = {
    "revenue_annual": {"NGN": "revenue_ngn_annual", "USD": "revenue_usd_annual"},
    "funding":        {"NGN": "funding_ngn",        "USD": "funding_usd"},
}
ISO_CODES = ("NGN", "USD", "GBP", "EUR", "CAD", "ZAR", "GHS", "KES")
CURRENCY_WORDS = {                        # fallback keyword -> ISO code (must exist in fx_rates.json)
    "naira": "NGN", "₦": "NGN",
    "canadian": "CAD",                    # before "dollar": "Canadian Dollars" is NOT USD
    "pound": "GBP", "£": "GBP",
    "euro": "EUR", "€": "EUR",
    "rand": "ZAR",
    "cedi": "GHS", "₵": "GHS",
    "shilling": "KES",
    "dollar": "USD", "$": "USD",          # generic, so it must be matched last
}


def normalize_currency(raw: str):
    """Form answer -> ISO code, or None. None = unknown, and is NEVER guessed as USD.

    The ISO code in the answer wins: 'C$ Canadian Dollars (CAD)' must resolve to CAD, not USD,
    which a naive substring scan for 'dollar' would do — booking a Canadian figure as USD would
    overstate it ~1.4×. Only if no code is present do we fall back to keywords, generic last.
    """
    t = (raw or "").strip()
    if not t:
        return None
    m = re.search(r"\b(" + "|".join(ISO_CODES) + r")\b", t.upper())
    if m:
        return m.group(1)
    h = t.lower()
    for word, code in CURRENCY_WORDS.items():
        if word in h:
            return code
    return None


def field_for(header: str):
    """Map a Google-Form column header to our field key (or a ('metric', field) tuple)."""
    h = header.strip().lower()
    if "timestamp" in h:
        return None
    if "email" in h:                       # in case the form collects it — we ignore it
        return None
    if "currency" in h:                    # which unit the money answers are in
        return "currency"
    if "name" in h and "linkedin" not in h and "other" not in h:
        return "name"
    if "how is it nigerian" in h or ("nigerian" in h and "name" not in h):
        return "nexus"
    if h.startswith("type") or h == "type" or "what type" in h:
        return "type"
    if "city" in h or "state" in h:
        return "city_state"
    if "website" in h:
        return "website"
    if "linkedin" in h:
        return "linkedin_url"
    if "other links" in h or "other link" in h:
        return "other_links"
    if "own studio" in h or "your own" in h or "submitting your own" in h:
        return "own"
    if "proof" in h or "ownership" in h:
        return "evidence_url"
    if "number of games" in h:
        return ("metric", "games_count")
    for kw, fld in METRIC_HEADERS.items():
        if kw in h:
            return ("metric", fld)
    if "games shipped" in h or "titles" in h:
        return "games_block"
    if "anything else" in h or "notes" in h:
        return "notes"
    return None


def iso_date(ts: str):
    """Google Form timestamp -> 'YYYY-MM-DD', or None if it can't be read.

    Forms writes the responses sheet in the sheet's locale, e.g. '7/13/2026 13:12:19' (US) —
    so a naive ts[:10] yields '7/13/2026 ', which is not a date. submitted_at feeds the FX rate
    lookup, so getting this wrong picks the wrong exchange rate (or none at all).
    """
    ts = (ts or "").strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}", ts):                 # already ISO
        return ts[:10]
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})", ts)       # M/D/YYYY or D/M/YYYY
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        month, day = (b, a) if a > 12 else (a, b)           # >12 can only be the day
        if 1 <= month <= 12 and 1 <= day <= 31:
            return f"{y:04d}-{month:02d}-{day:02d}"
    return None                                             # unreadable: never invent a date


def to_int(v):
    num = re.sub(r"[^\d.]", "", str(v or ""))
    if not num:
        return None
    try:
        return int(float(num))
    except ValueError:
        return None


def row_to_contribution(row: dict, timestamp: str) -> dict:
    vals, metrics = {}, []
    for header, value in row.items():
        f = field_for(header or "")
        if not f or value is None or not str(value).strip():
            continue
        v = str(value).strip()
        if isinstance(f, tuple):                     # a metric column
            n = to_int(v)
            if n is not None:
                metrics.append({"field": f[1], "value": n})
        else:
            vals[f] = v

    # resolve money fields against the currency answer; unknown currency stays neutral so the
    # pipeline flags it for review rather than defaulting it to USD
    raw_ccy = (vals.get("currency") or "").strip()
    ccy = normalize_currency(raw_ccy)
    for m in metrics:
        if m["field"] not in MONEY_BY_CCY:
            continue
        if not ccy:                                   # unit unknown → left neutral, parked for review
            m["note"] = (f"unrecognised currency {raw_ccy!r} on the form response — no rate in "
                         f"fx_rates.json, unit unknown" if raw_ccy else
                         "currency missing on the form response — unit unknown") + ", needs review"
        elif ccy in MONEY_BY_CCY[m["field"]]:         # ₦ / $ get their own field names
            m["field"] = MONEY_BY_CCY[m["field"]][ccy]
            m["currency"] = ccy
        else:                                         # £ / € / etc: neutral field + explicit currency
            m["currency"] = ccy

    # normalize dropdown text -> our enums
    type_map = {"studio": "studio", "solo": "solo", "agency": "agency", "publisher": "publisher"}
    t = next((tv for k, tv in type_map.items() if k in vals.get("type", "").lower()), "unknown")
    nexus_map = {"hq in nigeria": "hq_in_ng", "abroad": "ng_founder_diaspora",
                 "market focus": "ng_market_focus"}
    nx = next((nv for k, nv in nexus_map.items() if k in vals.get("nexus", "").lower()), "unknown")
    is_self = vals.get("own", "").lower().startswith("yes")

    city = state = None
    if vals.get("city_state"):
        bits = [b.strip() for b in vals["city_state"].split(",")]
        city = bits[0] or None
        state = bits[1] if len(bits) > 1 else bits[0]

    notes = " | ".join(x for x in (vals.get("games_block"), vals.get("notes"),
                       (f"other links: {vals['other_links']}" if vals.get("other_links") else None)) if x)

    return {
        "name": vals.get("name", "").strip(),
        "type": t,
        "hq_state": state,
        "hq_city": city,
        "nigerian_nexus": nx,
        "website": vals.get("website"),
        "linkedin_url": vals.get("linkedin_url"),
        "submitted_by": "self" if is_self else "community",
        "submitted_at": iso_date(timestamp),
        "claim_status": "self_reported" if is_self else "unclaimed",
        "evidence_url": vals.get("evidence_url"),
        "discovery_source": "google-form",
        "notes": notes or None,
        "self_reported_metrics": metrics,
        "games": [],
    }


def load_state():
    if not os.path.exists(STATE):
        return set()
    with open(STATE, encoding="utf-8") as f:
        return set(line.strip() for line in f if line.strip())


def append_state(keys):
    with open(STATE, "a", encoding="utf-8") as f:
        for k in keys:
            f.write(k + "\n")


def fetch_csv(source: str) -> str:
    if source.startswith("http"):
        import requests
        try:
            import certifi
            verify = certifi.where()
        except Exception:
            verify = True
        r = requests.get(source, timeout=30, verify=verify,
                         headers={"User-Agent": pipeline.UA})
        r.raise_for_status()
        return r.text
    with open(source, encoding="utf-8") as f:
        return f.read()


def main():
    source = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("FORM_CSV_URL", "")
    if not source:
        print("No form source. Set FORM_CSV_URL (repo variable) or pass a CSV path/URL. Skipping.")
        _out(0, 0)
        return

    text = fetch_csv(source)
    rows = list(csv.DictReader(io.StringIO(text)))
    print(f"Fetched {len(rows)} response row(s).")

    state = load_state()
    new_keys, imported, flagged, skipped = [], 0, 0, 0
    os.makedirs(CONTRIB, exist_ok=True)

    for row in rows:
        ts = next((v for k, v in row.items() if k and "timestamp" in k.lower()), "")
        name = next((str(v).strip() for k, v in row.items()
                     if field_for(k or "") == "name" and v), "")
        if not name:
            continue
        key = f"{ts}|{name}".strip("|")
        if key in state:
            continue

        contrib = row_to_contribution(row, ts)
        slug = pipeline.slugify(contrib["name"])
        new_keys.append(key)

        dest = os.path.join(CONTRIB, f"{slug}.json")
        if os.path.exists(dest):
            print(f"  = {slug}: already in dataset — skipped (curated data wins)")
            skipped += 1
            continue

        errs, warns = pipeline.validate(contrib, dest)
        if errs or warns:                      # strict: any warning parks it for a human
            os.makedirs(REVIEW, exist_ok=True)
            with open(os.path.join(REVIEW, f"{slug}.json"), "w", encoding="utf-8") as f:
                json.dump({**contrib, "_review_reasons": errs + warns}, f, indent=2, ensure_ascii=False)
            print(f"  ⚠ {slug}: parked in pending_review/ ({'; '.join(errs + warns)})")
            flagged += 1
        else:
            with open(dest, "w", encoding="utf-8") as f:
                json.dump(contrib, f, indent=2, ensure_ascii=False)
            print(f"  ✓ {slug}: imported")
            imported += 1

    if new_keys:
        append_state(new_keys)
    print(f"\nImported {imported}, flagged {flagged}, skipped {skipped} (of {len(new_keys)} new).")
    _out(imported, flagged)


def _out(imported, flagged):
    gh = os.environ.get("GITHUB_OUTPUT")
    if gh:
        with open(gh, "a", encoding="utf-8") as f:
            f.write(f"imported={imported}\nflagged={flagged}\n")


if __name__ == "__main__":
    main()
