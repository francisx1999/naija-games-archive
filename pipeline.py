#!/usr/bin/env python3
"""
Naija Games Archive — open, community-contributed, provenance-tiered pipeline.
An open project by Apex Grid Technologies (https://www.apexgridapps.com).

The sector has no data. So instead of scraping a locked list, this is an OPEN system:
anyone adds a studio by dropping a JSON file in ./contributions/ (via PR, the GitHub issue
form, or a Google Form we import). The pipeline then layers independent machine checks on top.

Every value in the dataset carries a PROVENANCE TIER that travels with it forever:
    self_reported  🟡  the studio told us            (label it, always)
    public_source  🔵  from Wikipedia / a store / press
    modeled        🟣  our estimate band (Boxleiter…) — never audited
    verified       🟢  a self-report corroborated by an independent public/modeled value

When we hold more than one tier for the same fact, we KEEP AND SHOW ALL OF THEM. That
transparency is the product's credibility, not a weakness.

Usage:
    python pipeline.py               # validate + enrich + write ./data/
    python pipeline.py --validate    # validate contributions only (for CI / PR checks), no network
    python pipeline.py --offline     # build from contributions only, skip Wikipedia/Steam

Outputs (./data/): studios.csv, games.csv, metrics.csv (long, tiered), revenue_estimates.csv,
                   archive.json, provenance_manifest.json, (archive.duckdb if duckdb installed)
"""
from __future__ import annotations
import csv, json, re, time, os, sys, glob
from collections import defaultdict
from datetime import datetime, timezone

# Windows consoles default to cp1252 and can't print emoji/arrows; force UTF-8.
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

try:
    import requests
except ImportError:
    requests = None
try:
    import certifi
    _CA = certifi.where()
except Exception:
    _CA = True

UA = "NaijaGamesArchive/0.2 (open dataset by Apex Grid Technologies; +https://www.apexgridapps.com)"
ROOT = os.path.dirname(os.path.abspath(__file__))
CONTRIB = os.path.join(ROOT, "contributions")
OUT = os.path.join(ROOT, "data")

TIERS = ("self_reported", "public_source", "modeled", "verified")
TIER_ICON = {"self_reported": "🟡", "public_source": "🔵", "modeled": "🟣", "verified": "🟢"}
TIER_TRUST = {"self_reported": 1, "public_source": 2, "modeled": 2, "verified": 3}

# Plausibility bands — self-reports outside these are flagged for human review, not auto-published.
SANITY = {
    "total_downloads": (0, 1_000_000_000),
    "self_reported_downloads": (0, 1_000_000_000),
    "revenue_usd_annual": (0, 1_000_000_000),
    "revenue_usd_lifetime": (0, 1_000_000_000),
    "self_reported_revenue_usd": (0, 1_000_000_000),
    "staff": (1, 100_000),
    "founded_year": (1980, 2026),
    "funding_usd": (0, 1_000_000_000),
    "games_count": (0, 10_000),
    "revenue_ngn_annual": (0, 1_500_000_000_000),
    "revenue_ngn_lifetime": (0, 1_500_000_000_000),
    "funding_ngn": (0, 1_500_000_000_000),
}
GAMBLING_WORDS = ("bet", "casino", "lottery", "betting", "wager", "sportsbook", "poker")

# ---- currency ----------------------------------------------------------------
# A money figure is meaningless without its unit. Contributors report in the currency they
# actually think in — naira for a Lagos studio, £/€/$ for a diaspora one — and the archive
# compares in USD. So we keep the RAW figure and derive a USD twin at the rate in effect on the
# figure's own date, never today's rate (the naira devalued ~4× between 2022 and 2024).
#
# A money figure whose currency we cannot determine is NEVER assumed to be USD: reading
# ₦5,000,000 as $5,000,000 overstates revenue ~1,500×. It is flagged for human review instead.
FX_PATH = os.path.join(ROOT, "fx_rates.json")

# Money can be reported two ways:
#   1. a currency-specific field name  -> revenue_ngn_annual, funding_usd, ...
#   2. a neutral field name + "currency": "GBP"  -> revenue_annual, funding, ...
# Either way we derive the USD twin below. Neutral + no currency = blocked.
CCY_FIELD_TO_USD = {                       # currency-specific raw field -> derived USD field
    "revenue_ngn_annual": ("NGN", "revenue_usd_annual"),
    "revenue_ngn_lifetime": ("NGN", "revenue_usd_lifetime"),
    "funding_ngn": ("NGN", "funding_usd"),
}
NEUTRAL_MONEY_TO_USD = {                   # neutral field (needs "currency") -> derived USD field
    "revenue_annual": "revenue_usd_annual",
    "revenue_lifetime": "revenue_usd_lifetime",
    "revenue": "revenue_usd_annual",
    "funding": "funding_usd",
}
_FX = None


def load_fx():
    global _FX
    if _FX is None:
        try:
            with open(FX_PATH, encoding="utf-8") as f:
                _FX = json.load(f).get("rates", {}) or {}
        except (OSError, json.JSONDecodeError):
            _FX = {}
    return _FX


def fx_currencies():
    return tuple(load_fx().keys())


def fx_rate_for(currency, date_str):
    """Units of `currency` per USD on date_str — the latest rate dated at or before it."""
    series = load_fx().get((currency or "").upper())
    d = (date_str or "")[:10]
    if not series or not re.match(r"^\d{4}-\d{2}-\d{2}$", d):
        return None, None                  # unknown currency, or undated: refuse to guess
    eligible = [k for k in series if k <= d]
    if not eligible:
        return None, None                  # predates our table: refuse to extrapolate
    key = max(eligible)
    return series[key], key


def to_usd(value, currency, date_str):
    """Return (usd, rate, rate_date), or (None, None, None) if it cannot be dated/converted."""
    rate, rate_date = fx_rate_for(currency, date_str)
    if not rate or not isinstance(value, (int, float)):
        return None, None, None
    return round(value / rate, 2), rate, rate_date


def money_conversion(m, fallback_date):
    """For a self-reported metric, return (currency, usd_field, as_of) if it needs a USD twin."""
    f = m.get("field")
    as_of = m.get("as_of") or fallback_date
    if f in CCY_FIELD_TO_USD:
        ccy, usd_field = CCY_FIELD_TO_USD[f]
        return ccy, usd_field, as_of
    if f in NEUTRAL_MONEY_TO_USD:
        ccy = (m.get("currency") or "").upper()
        return (ccy or None), NEUTRAL_MONEY_TO_USD[f], as_of
    return None, None, as_of

# ---- Boxleiter revenue model (M2, Steam) -------------------------------------
BOXLEITER = (30, 35, 50)   # owners ≈ reviews × mult (low/mid/high)
STEAM_CUT = 0.30


def now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def slugify(name):
    return "".join(c.lower() if c.isalnum() else "-" for c in name).strip("-").replace("--", "-")


def metric(entity_id, entity_type, field, value, tier, **kw):
    return {
        "entity_id": entity_id, "entity_type": entity_type, "field": field, "value": value,
        "tier": tier, "source_url": kw.get("source_url"), "submitted_by": kw.get("submitted_by"),
        "submitted_at": kw.get("submitted_at"), "evidence_url": kw.get("evidence_url"),
        "confidence": kw.get("confidence"), "note": kw.get("note"), "recorded_at": now_iso(),
    }


# ---- polite HTTP -------------------------------------------------------------
class Http:
    def __init__(self, min_interval=1.2, enabled=True):
        self.enabled = enabled and requests is not None
        self.min_interval = min_interval
        self._last = 0.0
        self.log = []
        if self.enabled:
            self.s = requests.Session()
            self.s.headers.update({"User-Agent": UA})
            self.s.verify = _CA

    def get(self, url, **kw):
        """Fetch with retries. Returns None on failure — a flaky third-party source must never
        kill an unattended build; the studio simply stays un-enriched and the failure is recorded
        in the provenance manifest. Every caller already tolerates None."""
        if not self.enabled:
            return None
        for attempt in range(3):
            wait = self.min_interval - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            try:
                r = self.s.get(url, timeout=20, **kw)
            except requests.RequestException as e:
                self._last = time.time()
                if attempt == 2:
                    print(f"   ⚠ fetch failed after 3 tries: {url} ({type(e).__name__})")
                    self.log.append({"url": url, "status": "error", "error": type(e).__name__,
                                     "retrieved_at": now_iso()})
                    return None
                time.sleep(2 ** attempt)         # 1s, 2s
                continue
            self._last = time.time()
            self.log.append({"url": r.url, "status": r.status_code, "retrieved_at": now_iso()})
            if r.status_code >= 400:             # 429/503 etc: an error page is not data
                print(f"   ⚠ fetch returned {r.status_code}: {url}")
                return None
            return r


def _json(r):
    """Response -> dict, or {} if there's no response or the body isn't JSON (an HTML error page,
    a rate-limit notice). Same principle as Http.get: bad data from a source is not fatal."""
    if not r:
        return {}
    try:
        return r.json() or {}
    except ValueError:
        print(f"   ⚠ non-JSON response from {getattr(r, 'url', '?')}")
        return {}


# ---- contributions -----------------------------------------------------------
def load_contributions():
    out = []
    for p in sorted(glob.glob(os.path.join(CONTRIB, "*.json"))):
        if os.path.basename(p).upper().startswith("TEMPLATE"):
            continue
        try:
            with open(p, encoding="utf-8") as f:
                out.append((p, json.load(f)))
        except json.JSONDecodeError as e:
            out.append((p, {"__parse_error__": str(e)}))
    return out


def validate(contrib, path):
    """Return (errors, warnings). Errors block the row; warnings flag for human review."""
    errors, warnings = [], []
    if "__parse_error__" in contrib:
        return [f"invalid JSON: {contrib['__parse_error__']}"], []
    name = (contrib.get("name") or "").strip()
    if not name:
        errors.append("missing 'name'")
    if contrib.get("type") not in ("studio", "solo", "agency", "publisher", "unknown", None):
        warnings.append(f"unusual type '{contrib.get('type')}'")
    if contrib.get("nigerian_nexus") not in ("hq_in_ng", "ng_founder_diaspora", "ng_market_focus", "unknown", None):
        warnings.append(f"unusual nigerian_nexus '{contrib.get('nigerian_nexus')}'")
    blob = f"{name} {contrib.get('notes','')}".lower()
    if any(w in blob for w in GAMBLING_WORDS):
        warnings.append("possible betting/casino entity — OUT OF SCOPE, needs human review")
    is_self = contrib.get("submitted_by") == "self"
    has_evidence = bool(contrib.get("evidence_url") or contrib.get("linkedin_url")
                        or (contrib.get("socials") or {}).get("linkedin"))
    for m in contrib.get("self_reported_metrics", []) or []:
        f, v = m.get("field"), m.get("value")
        if f in SANITY and isinstance(v, (int, float)):
            lo, hi = SANITY[f]
            if not (lo <= v <= hi):
                warnings.append(f"{f}={v} outside plausible [{lo:,}, {hi:,}] — flagged for review")
        if is_self and v and not (m.get("evidence_url") or has_evidence):
            warnings.append(f"self-reported '{f}' has no evidence_url/LinkedIn — stays 🟡 unverified")

        # --- currency guards: a money figure in the wrong unit is a ~1,500× error ---
        cur = (m.get("currency") or "").upper()
        if cur and f:
            named = next((c for c in fx_currencies() if f"_{c.lower()}" in f), None)
            if named and named != cur:
                errors.append(f"'{f}' is a {named} field but currency says {cur} — unit mismatch")
        if v not in (None, "", 0):
            ccy, usd_field, as_of = money_conversion(m, contrib.get("submitted_at"))
            if usd_field and not ccy:
                warnings.append(f"money figure '{f}'={v} has no currency — add \"currency\": "
                                f"\"NGN\"/\"USD\"/… ; never assumed to be USD, so it needs review")
            elif usd_field and ccy and not fx_rate_for(ccy, as_of)[0]:
                if ccy not in fx_currencies():
                    warnings.append(f"'{f}'={v} is in {ccy}, which has no rate in fx_rates.json — "
                                    f"raw figure kept, no USD derived; needs human review")
                else:
                    warnings.append(f"'{f}'={v} ({ccy}) has no usable date ('{as_of}') — cannot pick "
                                    f"an FX rate, so no USD value is derived; needs human review")
    return errors, warnings


# ---- enrichment (public_source + modeled) ------------------------------------
WIKI_API = "https://en.wikipedia.org/w/api.php"


def wiki_lookup(http, title):
    r = http.get(WIKI_API, params={"action": "query", "prop": "extracts|info", "inprop": "url",
                                   "exintro": 1, "explaintext": 1, "redirects": 1,
                                   "titles": title, "format": "json"})
    if not r:
        return None, None
    try:
        for _, pg in _json(r).get("query", {}).get("pages", {}).items():
            if "missing" in pg:
                return None, None
            return pg.get("fullurl"), (pg.get("extract") or "")[:400]
    except Exception:
        pass
    return None, None


def _dev_match(devpub, name):
    n = name.lower()
    for d in devpub:
        d = (d or "").lower()
        if n in d or d in n or (len(n) > 4 and n.split()[0] in d):
            return True
    return False


def steam_walk(http, name):
    """Return list of (game_dict, revenue_dict|None) for titles whose dev/pub match `name`."""
    res = []
    r = http.get("https://store.steampowered.com/api/storesearch/",
                 params={"term": name.split()[0], "cc": "us", "l": "en"})
    if not r:
        return res
    for item in (_json(r).get("items", []) or [])[:10]:
        aid = item["id"]
        rd = http.get("https://store.steampowered.com/api/appdetails", params={"appids": aid})
        node = _json(rd).get(str(aid), {})
        d = node.get("data") if node.get("success") else None
        if not d or not _dev_match((d.get("developers") or []) + (d.get("publishers") or []), name):
            continue
        price = (d.get("price_overview") or {}).get("final")
        price_usd = round(price / 100, 2) if price else (0.0 if d.get("is_free") else None)
        ss = http.get("https://steamspy.com/api.php", params={"request": "appdetails", "appid": aid})
        ssj = _json(ss)
        reviews = (int(ssj.get("positive", 0)) + int(ssj.get("negative", 0))) if ssj.get("positive") is not None else None
        store_url = f"https://store.steampowered.com/app/{aid}/"
        game = {"title": d.get("name"), "platforms": "steam",
                "release_date": (d.get("release_date") or {}).get("date"),
                "genre": ", ".join(g["description"] for g in (d.get("genres") or [])[:3]),
                "price_usd": price_usd, "owners_bucket": ssj.get("owners"),
                "ratings_count": reviews, "store_url": store_url}
        rev = None
        if reviews and price_usd is not None and reviews > 0:
            g = lambda mult: round(reviews * mult * price_usd * (1 - STEAM_CUT), 2)
            conf = "A" if reviews > 500 else "B" if reviews > 50 else "C"
            rev = {"low": g(BOXLEITER[0]), "mid": g(BOXLEITER[1]), "high": g(BOXLEITER[2]),
                   "confidence": conf, "inputs": {"reviews": reviews, "price_usd": price_usd,
                                                  "multipliers": BOXLEITER, "steam_cut": STEAM_CUT}}
        res.append((game, rev))
    return res


# ---- reconciliation (produce the 🟢 verified tier) ---------------------------
def reconcile(metrics):
    """A self_reported value within 3× of an independent public/modeled value → 🟢 verified."""
    added = []
    groups = defaultdict(list)
    for m in metrics:
        groups[(m["entity_id"], _canon_field(m["field"]))].append(m)
    for (eid, _), ms in groups.items():
        selfs = [m for m in ms if m["tier"] == "self_reported"]
        exts = [m for m in ms if m["tier"] in ("public_source", "modeled")]
        for s in selfs:
            for e in exts:
                try:
                    sv, ev = float(s["value"]), float(e["value"])
                except (TypeError, ValueError):
                    continue
                if ev <= 0:
                    continue
                ratio = sv / ev
                if 1 / 3 <= ratio <= 3:
                    added.append(metric(eid, s["entity_type"], s["field"], s["value"], "verified",
                                        source_url=e.get("source_url"),
                                        note=f"self-report corroborated by {e['tier']} value {e['value']}"))
                else:
                    s["note"] = (s.get("note") or "") + f" | ⚠ conflicts with {e['tier']}={e['value']} ({ratio:.1f}×)"
    return added


def _canon_field(f):
    # naira fields canonicalize to their OWN key, never to revenue_usd — otherwise reconciliation
    # would compare a ₦ figure against a $ figure and "find" a 1,500× conflict that isn't real.
    aliases = {"self_reported_downloads": "downloads", "total_downloads": "downloads",
               "self_reported_revenue_usd": "revenue_usd", "revenue_usd_annual": "revenue_usd",
               "revenue_usd_lifetime": "revenue_usd",
               "revenue_ngn_annual": "revenue_ngn", "revenue_ngn_lifetime": "revenue_ngn"}
    return aliases.get(f, f)


# ---- run ---------------------------------------------------------------------
def run(validate_only=False, offline=False, strict=False):
    contribs = load_contributions()
    print(f"Loaded {len(contribs)} contributions from ./contributions/\n")

    n_err = n_warn = 0
    for path, c in contribs:
        errs, warns = validate(c, path)
        tag = os.path.basename(path)
        for e in errs:
            print(f"  ✗ ERROR [{tag}] {e}"); n_err += 1
        for w in warns:
            print(f"  ⚠ warn  [{tag}] {w}"); n_warn += 1
    if validate_only:
        print(f"\nValidation: {len(contribs) - n_err}/{len(contribs)} OK, "
              f"{n_err} error(s), {n_warn} warning(s)."
              + ("  [strict: warnings block]" if strict else ""))
        # strict mode (used by auto-merge) treats warnings as blocking → human review
        sys.exit(1 if (n_err or (strict and n_warn)) else 0)

    os.makedirs(OUT, exist_ok=True)
    http = Http(enabled=not offline)
    studios, games, metrics, revenue = [], [], [], []

    for path, c in contribs:
        errs, _ = validate(c, path)
        if errs:
            continue
        name = c["name"].strip()
        sid = slugify(name)
        prov = {"submitted_by": c.get("submitted_by"), "submitted_at": c.get("submitted_at")}
        print(f"== {name} ({sid})  [{c.get('submitted_by','?')}/{c.get('claim_status','?')}]")

        # (1) 🟡 self-reported metrics from the contribution
        for m in c.get("self_reported_metrics", []) or []:
            if m.get("value") in (None, 0, ""):
                continue
            metrics.append(metric(sid, "studio", m["field"], m["value"], "self_reported",
                                  evidence_url=m.get("evidence_url") or c.get("evidence_url"),
                                  note=m.get("note"), **prov))

            # a foreign-currency self-report keeps its raw row above, and gains a USD twin converted
            # at the rate in effect on its own date — the rate is recorded so it can be recomputed
            ccy, usd_field, as_of = money_conversion(m, c.get("submitted_at"))
            if usd_field and ccy:                      # USD reports pass through at rate 1.0
                usd, rate, rate_date = to_usd(m["value"], ccy, as_of)
                if usd is None:
                    print(f"   ⚠ {m['field']}={m['value']} kept in {ccy} only "
                          f"(no FX rate for {ccy} at '{as_of}')")
                    continue
                print(f"   💱 {m['field']}={m['value']:,} {ccy} → {usd_field}=${usd:,.2f} "
                      f"@ {rate:,.2f} {ccy}/$ ({rate_date})")
                metrics.append(metric(sid, "studio", usd_field, usd, "self_reported",
                                      evidence_url=m.get("evidence_url") or c.get("evidence_url"),
                                      note=f"derived from {m['field']}={m['value']:,} {ccy} at "
                                           f"{rate:,.2f} {ccy}/USD (rate of {rate_date}, "
                                           f"fx_rates.json)", **prov))

        # (1b) 🟡 self-reported games
        for g in c.get("games", []) or []:
            gid = slugify(f"{sid}-{g.get('title','')}")
            games.append({"game_id": gid, "studio_id": sid, "title": g.get("title"),
                          "platforms": ";".join(g.get("platforms", []) or []),
                          "release_date": g.get("release_date"), "genre": g.get("genre"),
                          "price_usd": g.get("price_usd"), "monetization": g.get("monetization"),
                          "ratings_count": None, "owners_bucket": None,
                          "store_url": g.get("store_url"), "source_tier": "self_reported",
                          "source_url": g.get("store_url"), "recorded_at": now_iso()})
            for fld in ("self_reported_downloads", "self_reported_revenue_usd"):
                if g.get(fld):
                    metrics.append(metric(gid, "game", fld, g[fld], "self_reported",
                                          evidence_url=c.get("evidence_url"), **prov))

        # (2) 🔵 public_source — Wikipedia verification
        wiki_url, wiki_extract = (None, None)
        if not offline:
            wiki_url, wiki_extract = wiki_lookup(http, name)
            if wiki_url:
                print(f"   🔵 wikipedia: {wiki_url}")
                metrics.append(metric(sid, "studio", "wikipedia_article", wiki_url,
                                      "public_source", source_url=wiki_url))

        # (3) 🟣 modeled — Steam catalog walk + Boxleiter
        steam_titles = 0
        if not offline:
            for game, rev in steam_walk(http, name):
                steam_titles += 1
                gid = slugify(f"{sid}-{game['title']}")
                games.append({"game_id": gid, "studio_id": sid, **game,
                              "monetization": "free" if game["price_usd"] == 0 else "paid",
                              "source_tier": "public_source", "source_url": game["store_url"],
                              "recorded_at": now_iso()})
                if game.get("owners_bucket"):
                    metrics.append(metric(gid, "game", "owners_bucket", game["owners_bucket"],
                                          "public_source", source_url=game["store_url"]))
                if rev:
                    revenue.append({"game_id": gid, "method": "M2_boxleiter", "period": "lifetime",
                                    "gross_usd_low": rev["low"], "gross_usd_mid": rev["mid"],
                                    "gross_usd_high": rev["high"], "confidence": rev["confidence"],
                                    "inputs_json": json.dumps(rev["inputs"]), "computed_at": now_iso(),
                                    "disclaimer": "MODELED estimate from public Steam signals; not audited."})
                    metrics.append(metric(gid, "game", "revenue_usd_lifetime", rev["mid"], "modeled",
                                          source_url=game["store_url"], confidence=rev["confidence"],
                                          note=f"Boxleiter band {rev['low']}–{rev['high']}"))
            print(f"   🟣 steam: {steam_titles} owned title(s)" if steam_titles
                  else "   — steam: none (mobile/web-only → Play walker is v0.2 priority)")

        linkedin_url = c.get("linkedin_url") or (c.get("socials") or {}).get("linkedin")
        studios.append({"studio_id": sid, "name": name, "type": c.get("type"),
                        "hq_state": c.get("hq_state"), "hq_city": c.get("hq_city"),
                        "nigerian_nexus": c.get("nigerian_nexus"),
                        "website": c.get("website"), "linkedin_url": linkedin_url,
                        "claim_status": c.get("claim_status"),
                        "submitted_by": c.get("submitted_by"), "submitted_at": c.get("submitted_at"),
                        "wikipedia_url": wiki_url, "wikipedia_extract": wiki_extract,
                        "discovery_source": c.get("discovery_source"), "notes": c.get("notes"),
                        "steam_titles": steam_titles, "recorded_at": now_iso()})

    # (4) 🟢 verified — reconcile self-reports against independent values
    verified = reconcile(metrics)
    metrics.extend(verified)

    write_outputs(studios, games, metrics, revenue, http.log)
    summarize(studios, games, metrics, revenue, verified)


def write_csv(path, rows):
    if not rows:
        return
    keys = list({k for r in rows for k in r.keys()})
    order = list(rows[0].keys()) + [k for k in keys if k not in rows[0]]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=order)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def write_outputs(studios, games, metrics, revenue, manifest):
    write_csv(os.path.join(OUT, "studios.csv"), studios)
    write_csv(os.path.join(OUT, "games.csv"), games)
    write_csv(os.path.join(OUT, "metrics.csv"), metrics)
    write_csv(os.path.join(OUT, "revenue_estimates.csv"), revenue)
    with open(os.path.join(OUT, "archive.json"), "w", encoding="utf-8") as f:
        json.dump({"generated_at": now_iso(), "tiers": list(TIERS), "studios": studios,
                   "games": games, "metrics": metrics, "revenue_estimates": revenue},
                  f, indent=2, ensure_ascii=False)
    with open(os.path.join(OUT, "provenance_manifest.json"), "w", encoding="utf-8") as f:
        json.dump({"generated_at": now_iso(), "user_agent": UA, "fetches": manifest}, f, indent=2)
    try:
        import duckdb
        db = os.path.join(OUT, "archive.duckdb")
        if os.path.exists(db):
            os.remove(db)
        con = duckdb.connect(db)
        for tbl, rows in (("studios", studios), ("games", games),
                          ("metrics", metrics), ("revenue_estimates", revenue)):
            csvp = os.path.join(OUT, f"{tbl}.csv")
            if rows and os.path.exists(csvp):
                con.execute(f"CREATE TABLE {tbl} AS SELECT * FROM read_csv_auto(?)", [csvp])
        con.close()
        print("\nDuckDB written -> data/archive.duckdb")
    except ImportError:
        print("\n(duckdb not installed — CSV/JSON written; .duckdb skipped)")


def summarize(studios, games, metrics, revenue, verified):
    by_tier = defaultdict(int)
    for m in metrics:
        by_tier[m["tier"]] += 1
    print("\n" + "=" * 60)
    print(f"Studios:  {len(studios)}   Games: {len(games)}   Metrics: {len(metrics)}")
    for t in TIERS:
        print(f"   {TIER_ICON[t]} {t:<14} {by_tier[t]}")
    print(f"Revenue estimates (modeled): {len(revenue)}")
    print("=" * 60)
    print("Every value carries its tier + provenance. Self-reported is labeled, never hidden.")


if __name__ == "__main__":
    run(validate_only="--validate" in sys.argv, offline="--offline" in sys.argv,
        strict="--strict" in sys.argv)
