# The Naija Games Archive — Technical White Paper

**Version:** 0.2
**Publisher:** [Apex Grid Technologies](https://www.apexgridapps.com) · apexgridapps.com
**Licences:** code MIT · dataset CC BY-SA 4.0
**Status:** open, community-contributed, self-maintaining

---

## Abstract

The Naija Games Archive is an open dataset and pipeline that assembles a provenance-tracked
registry of Nigerian game developers, the games they have shipped, and modeled revenue estimates —
using only free and redistributable data. Its central design problem is *trust under uncertainty*:
the ground-truth data (private financials, mobile install counts) is unobtainable, so the system is
built around a **provenance-tier model** in which every value is labelled by origin and reliability,
multiple conflicting values for the same fact are retained and shown side-by-side, and estimates are
always published as confidence-banded ranges rather than point figures. Contribution is open to
anyone; correctness is enforced by automated validation rather than by a human gatekeeper.

---

## 1. Problem statement

Nigeria is a top-tier African gaming market on the *demand* side — ~$300M in 2024 consumer revenue,
second only to Egypt, within a continent-wide market of $1.8B and 349M gamers
([Carry1st × Newzoo, 2025](https://gamesindustryafrica.com/2025/02/05/africas-gaming-market-reaches-1-8bn/)).
Yet there is no authoritative dataset of the *supply* side — the studios and developers who serve
that market. The obstacles are structural, not incidental:

1. **No official register.** Company registries do not classify "game studio"; national statistics
   have no interactive-media line item.
2. **Ground truth is private.** Studio revenue, staffing, and funding are largely undisclosed.
3. **The public signal is mobile and thin.** Nigerian game-dev is overwhelmingly mobile/web. App
   stores publish *buckets* (e.g. "1M+ installs"), not exact counts, and never revenue.
4. **Category confusion.** "Gaming" is frequently conflated with gambling, corrupting naive counts.
5. **Existing trackers are paid and non-representative.** Commercial estimators are closed and
   poorly cover the Nigerian market.

An empirical finding from the first build run makes the constraint concrete: a Steam-first approach
returns **near-zero** Nigerian studios, because the sector does not live on PC storefronts. Any
credible approach must therefore combine **crowd-contributed data** (for coverage) with
**independent machine checks** (for trust), and must be honest about wide error bands.

## 2. Design principles

- **Free and redistributable inputs only.** No paid APIs or closed directories. Store facts and
  CC-clean text; respect each source's `robots.txt` and Terms of Service.
- **Honesty as a feature.** No value is presented with more certainty than its origin warrants.
  Estimates are ranges with confidence tiers; self-reports are labelled as such.
- **Reproducibility.** Every row carries `source_url` / provenance, and every estimate stores the
  raw inputs used to compute it.
- **Open contribution, automated correctness.** Anyone can contribute; a validator — not a
  maintainer — is the gate.
- **Self-maintaining.** Building the dataset and accepting well-formed contributions are automated
  so the project survives without a dedicated operator.

## 3. Provenance-tier model (core contribution)

Every value in the dataset is tagged with exactly one **tier**, which travels with it permanently:

| Tier | Origin | Trust | Example |
|---|---|---|---|
| 🟡 `self_reported` | The studio submitted it | *claimed* | "We have 5M downloads" |
| 🔵 `public_source` | A public page (Wikipedia, store, press) | *sourced* | A Wikipedia article link |
| 🟣 `modeled` | Computed by an estimator | *estimated* | Boxleiter revenue band |
| 🟢 `verified` | A self-report corroborated by an independent value | *confirmed* | Self-report within 3× of a modeled value |

Two properties make this more than a label:

1. **Metrics are multi-valued.** A single fact (e.g. a studio's downloads) may hold a
   `self_reported` value *and* a `modeled` value simultaneously. **Both are stored and displayed.**
   The dataset never silently overwrites a claim with an estimate or vice-versa.
2. **Verification is derived, not asserted.** The `verified` tier is produced by reconciliation
   (§6), not by anyone declaring a number true. A self-reported value is promoted to 🟢 only when an
   independent public/modeled value agrees within tolerance; when they disagree, both are kept and
   the conflict is annotated.

This directly addresses the trust-under-uncertainty problem: readers are never asked to trust the
dataset — they are shown the evidence and its provenance, and can judge for themselves.

## 4. Data model

The archive is emitted as CSV, JSON, and a DuckDB database. The schema separates **identity** from
**claims**:

- **`studios`** — one row per developer: identity, geography, `nigerian_nexus`
  (`hq_in_ng` / `ng_founder_diaspora` / `ng_market_focus`), `type`
  (`studio` / `solo` / `agency` / `publisher`), `linkedin_url`, claim/submission provenance, and
  Wikipedia verification.
- **`games`** — one row per shipped title: platforms, price, monetization, store/owner signals,
  source tier, and provenance.
- **`metrics`** — the tiered heart of the dataset. One row per *(entity, field, tier)*:
  `entity_id`, `entity_type`, `field`, `value`, **`tier`**, `source_url`, `submitted_by`,
  `evidence_url`, `confidence`, `note`, `recorded_at`. This long-format table is what makes a fact
  able to carry several provenance-tagged values at once.
- **`revenue_estimates`** — one row per *(game, method)*: `gross_usd_low/_mid/_high`, `confidence`,
  `inputs_json` (the raw numbers used), and a travelling "modeled, not audited" disclaimer.

### 4.1 Currency: raw figure kept, USD derived at a dated rate

A money figure is meaningless without its unit, and Nigerian studios think in naira while
cross-country comparison demands dollars. The archive refuses to choose between the two.

Contributors report money in the currency they actually track (₦, or £/€/$ for diaspora studios) and
**never convert it themselves**. The pipeline stores the **raw figure** (`revenue_ngn_annual`) and
derives a **USD twin** (`revenue_usd_annual`) using the exchange rate in effect **on that
submission's own date**, from a dated table (`fx_rates.json`). Both rows are published; the derived
row carries the rate and rate-date in its `note`, so any figure can be audited or recomputed.

Dating the rate is not a detail. The naira moved from ₦426/$ (2022) to ₦1,518/$ (2025), so
converting a 2022 figure at today's rate would understate that studio ~4×. Conversely, reading a
naira figure as dollars would overstate it ~1,500× — so a money value whose currency cannot be
determined is **never assumed to be USD**; it is held for human review rather than published.

This is the same principle as the provenance tiers: keep the source value, derive transparently,
and never destroy the original.

## 5. Revenue estimation methodology

Because true revenue is unobtainable, revenue is **modeled** from public signals and published as a
low/mid/high band with a confidence tier. Methods:

- **M1 — Google Play (mobile; the bulk of Nigerian games).** Play publishes install *buckets*, not
  counts. A point estimate is taken as the geometric mean of the bucket floor and the next floor
  (with an explicit cap rule for the open top bucket). Paid: `installs × price × (1 − 30% store
  cut)`, with an emerging-market realization haircut. Free-to-play: `installs × ARPU`, using a
  documented emerging-market benchmark. F2P is the weakest estimate (ARPU dominates → widest bands).
  Because it relies on reading public store pages, it stores facts only and is rate-limited.
- **M2 — Steam (PC), Boxleiter method.** `owners ≈ review_count × multiplier` (30/35/50 for the
  low/mid/high band), then `gross = owners × price × (1 − 30% Steam cut)`. Confidence is set by
  sample size: **A** (>500 reviews) / **B** (>50) / **C** (≤50). Cross-checked against SteamSpy.
- **M3 — Apple App Store.** No install count; `downloads ≈ ratings_count × ratio` (documented
  benchmark), then M1 math. Structurally weaker than Play → confidence **C**.
- **M4 — itch.io.** Uses publicly exposed sale/download counts when available; otherwise omitted.
- **M5 — studio-level fallback.** For studios with no trackable store titles, revenue is estimated
  from `staff_band × revenue-per-employee` benchmark, flagged as headcount-derived (confidence **C**).

All model constants (multipliers, store cut, benchmarks) are defined in one place, documented, and
serialized into each estimate's `inputs_json` so any result can be recomputed independently. v0.2
ships M2 live; M1/M3/M4/M5 are specified and staged.

## 6. Reconciliation → the verified tier

After all tiers are collected, a reconciliation pass groups values by *(entity, canonical field)*.
For each `self_reported` value with an independent `public_source` or `modeled` value for the same
field:

- if the two agree within a **3× ratio**, a new 🟢 `verified` metric is emitted, citing the
  corroborating source;
- otherwise both values are retained and the self-report is annotated with the conflict and its
  magnitude.

Field aliases (e.g. `total_downloads`, `self_reported_downloads` → `downloads`) are canonicalized so
that claims and estimates about the same underlying quantity are compared correctly. The tolerance
is intentionally loose: the goal is corroboration of order-of-magnitude honesty, not spurious
precision.

## 7. Trust and anti-abuse

Openness without guardrails degrades into a press-release board. The system defends correctness
automatically:

- **Schema + plausibility validation.** Numeric self-reports are bounds-checked against per-field
  sanity bands (e.g. downloads ≤ 1e9, founding year in range). Out-of-band values are flagged for
  human review rather than published silently.
- **Category screen.** A keyword filter flags betting/casino/lottery entities as **out of scope**,
  countering the gaming-vs-gambling conflation.
- **Self-claim discipline.** A contributor may mark data `self` (owner claim) only for their own
  studio; an `evidence_url` — a LinkedIn or official page — is what enables promotion to 🟢. Reports
  about third parties are recorded as `community` leads, not owner claims.
- **Strict mode.** A `--strict` validation mode treats *warnings* (implausible numbers, gambling
  flags, missing evidence) as blocking. This is the gate used for automated acceptance.

## 8. Governance and operations (hands-off by design)

Three contribution doors feed one intake (`contributions/<slug>.json`, one file per entity to avoid
merge conflicts):

1. **Pull request** — for contributors comfortable with Git.
2. **GitHub issue form** — no coding; a bot parses the submission into a contribution file and opens
   a PR on the contributor's behalf.
3. **Web form** — for non-technical founders, imported into the same intake.

Acceptance and maintenance are automated by CI:

- **Auto-merge.** A pull-request that touches **only** `contributions/*.json` and passes
  `--strict` validation is merged automatically. The workflow runs from the trusted base branch
  (via `pull_request_target`) and validates the PR's *data* with the base-branch pipeline — **no
  PR-supplied code is ever executed** — so a submission cannot subvert its own checks. Anything
  touching code, workflows, or the template is left for a human.
- **Self-rebuild.** The dataset is regenerated on every merge and on a monthly schedule, re-running
  enrichment (install buckets and store signals move slowly), and committed back automatically.

The net effect: correctness is enforced by machines; a human is required only for the genuinely
ambiguous minority that validation flags.

## 9. Licensing and ethics

- **Facts vs. copyright.** Individual facts (names, titles, public prices, public buckets) are not
  copyrightable and may be stored. Narrative text is limited to CC-clean sources (e.g. Wikipedia,
  CC BY-SA). The dataset is released under **CC BY-SA 4.0**.
- **Source respect.** Retrieval honours `robots.txt` and rate limits, and identifies itself with a
  descriptive User-Agent. The published dataset deliberately excludes fields whose *redistribution*
  would be Terms-of-Service-sensitive.
- **LinkedIn: link only.** A contributor-supplied LinkedIn URL is stored as an identity and
  verification anchor. **LinkedIn is never scraped** — consistent with its Terms and with the
  project's ethics.
- **Modeled means modeled.** Every revenue figure ships with a disclaimer stating it is a modeled
  estimate, not audited financials.

## 10. Limitations and known gaps

Stated plainly, not hidden:

- **Coverage is contribution-limited** until self-reporting and the mobile walkers scale; early
  counts are a floor, not a total.
- **Work-for-hire and web-only revenue are largely invisible** (no public product signal).
- **Free-to-play revenue is the weakest estimate** — the ARPU assumption dominates the band.
- **App Store estimates are structurally weaker than Play** (no install count).
- **Self-reports may be optimistic.** This is mitigated, not eliminated, by the verified tier,
  sanity bands, and always-visible labelling — never by presenting a claim as fact.
- **FX rates are OFFICIAL rates, and Nigeria's official rate was not the real one.** `fx_rates.json`
  is built by `scripts/update_fx.py` from World Bank indicator `PA.NUS.FCRF` (official exchange
  rate, LCU per US$, period average; CC BY 4.0) — citable and reproducible, not hand-entered. But
  Nigeria held its official rate well below the parallel-market rate until the 2023 float (official
  ~₦426/$ in 2022, while the street rate was far higher), so dollar figures derived for those years
  read **high** versus what a studio could actually realise for its naira. Rates are annual period
  averages, so within-year moves are lost. The raw local-currency figure is always kept beside the
  derived one: prefer it when the exact number matters, and treat converted values as *derived*.
- **Form responses are public before review.** The Google Form's responses sheet is published as CSV
  so the importer can read it without credentials; that URL is world-readable. Submissions are
  intended for a public dataset (CC BY-SA 4.0) and the form says so, but a response parked for
  human review is already visible at that URL.

## 11. Roadmap

- **v0.2 →** Google Play walker (M1) and App Store (M3): the mobile bulk, as 🟣 modeled / 🔵 public.
- **v0.3 →** itch.io (M4) and open-source repositories (Godot/Unity) for the indie long tail.
- **v1.0 →** human QA conventions (agency vs. studio, diaspora flagging), monthly refresh cadence,
  and a public per-studio profile page — the visibility incentive that drives the contribution
  flywheel.

---

## Appendix — reproducibility

```bash
pip install -r requirements.txt
python pipeline.py --validate          # schema + plausibility checks, no network
python pipeline.py --validate --strict # warnings block (the automated-acceptance gate)
python pipeline.py --offline           # build from contributions only
python pipeline.py                     # full build with enrichment → ./data/
```

Every estimate is recomputable from its stored `inputs_json`; every fetched fact is traceable via
`source_url` and the run's `provenance_manifest.json`. Model constants live at the top of
`pipeline.py`. See [`motivation-and-business-case.md`](motivation-and-business-case.md) for why the
project exists, and [`../CONTRIBUTING.md`](../CONTRIBUTING.md) to contribute.
