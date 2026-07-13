# Contributing to the Naija Games Archive

*An open project by [Apex Grid Technologies](https://www.apexgridapps.com).*

**This is an open dataset. Anyone can add a studio or developer — there is no gatekept list.**
The whole point: the sector has no data, so we build it together, in the open.

Everything you contribute is public under **CC BY-SA 4.0**. Numbers you provide are labelled
**🟡 self-reported** and shown as such — honestly, never dressed up as audited figures. If we can
corroborate a number against an independent public source (a store page, Wikipedia, press), it's
upgraded to **🟢 verified**.

## Three ways to contribute (pick what suits you)

### 1. 📝 Open an issue (no coding)
Go to **Issues → New issue → "➕ Add / claim a Nigerian game studio or developer"**, fill the form,
submit. A maintainer converts it into a data file. Easiest path for studio founders.

### 2. 📁 Open a pull request (auto-merged — the hands-off path)
1. Copy `contributions/TEMPLATE.json` to `contributions/<your-studio-slug>.json`.
2. Fill in what you want public. **Only `name` is required** — delete any metric you don't want to
   report. Zeros are ignored. Add your `linkedin_url` — it's the strongest identity anchor and
   doubles as your proof of ownership.
3. Open a PR. If it touches **only** `contributions/*.json` and passes **strict validation**, it
   **merges automatically** — no maintainer needed. Borderline entries (implausible numbers, a
   gambling word, a self-claim with no evidence) are held for a human instead.

### 3. 🔗 Google Form (non-technical — no GitHub account needed)
**→ [Add your studio via the form](https://docs.google.com/forms/d/e/1FAIpQLSdXv8lVNmOJMDxLhHUYUoiQ2cqXB3rTEm1vN22IKVvj3euQLw/viewform)**

Fill it in on your phone. A scheduled importer converts new responses into contributions
automatically, strict-validates them, and adds the clean ones to the dataset — no maintainer in the
loop. Setup and the exact question list: [`docs/google-form-setup.md`](docs/google-form-setup.md).

Everything you submit becomes part of a **public** open dataset (CC BY-SA 4.0) — please don't put
anything in the form you wouldn't want published.

## Money: report it in your own currency

**Never convert your figures yourself.** Report revenue and funding in the currency you actually
track — naira for most Nigerian studios, or £/€/$ if that's what you use — and tell us which
currency it is (the form asks; in JSON, the field name or a `"currency"` key says so).

We keep your **raw figure** and derive the **USD equivalent** ourselves, using the exchange rate in
effect *on the date you submitted* (from [`fx_rates.json`](fx_rates.json)) — not today's rate, since
the naira moved from ~₦416/$ in 2022 to ~₦1,550/$ in 2025. Both rows are published, and the derived
row records the exact rate used, so anyone can check or recompute it.

| You track in | Use these fields |
|---|---|
| ₦ Naira | `revenue_ngn_annual`, `funding_ngn` |
| $ USD | `revenue_usd_annual`, `funding_usd` |
| anything else | `revenue_annual`, `funding` **+** `"currency": "GBP"` (EUR/CAD/ZAR/GHS/KES also supported) |

A money figure whose currency we can't determine is **never assumed to be dollars** — it's held for
human review. Reading ₦5,000,000 as $5,000,000 would overstate a studio by ~1,500×, and this archive
exists precisely to not do that.

## The one rule that keeps this trustworthy
- Set `"submitted_by": "self"` **only for a studio you actually represent.** Add an `evidence_url`
  (a link from your official site/social) so we can mark you 🟢 verified.
- Reporting someone *else's* studio? Use `"submitted_by": "community"` — it's recorded as a lead,
  not an owner claim, and won't carry self-reported financials as fact.

## Provenance tiers (every value carries one, forever)
| Tier | Meaning |
|---|---|
| 🟡 `self_reported` | You told us. Labelled as such. |
| 🔵 `public_source` | From Wikipedia / a store / press (with the link). |
| 🟣 `modeled` | Our estimate band (e.g. Boxleiter). Never audited. |
| 🟢 `verified` | A self-report corroborated by an independent public value. |

When we hold more than one tier for the same fact, **we keep and show them all.**

## What's out of scope
Betting / casino / lottery operators (Nigeria's "gaming = gambling" conflation). Pure
work-for-hire agencies with no owned titles are recorded but flagged `type: agency` and excluded
from studio counts.

## Check your file before submitting
```bash
pip install -r requirements.txt
python pipeline.py --validate      # checks every contribution, no network
python pipeline.py                 # full build into ./data/ (needs internet)
```
Errors block a row; warnings (e.g. an implausible number, a missing evidence link) flag it for a
human to look at — they don't stop you contributing.
