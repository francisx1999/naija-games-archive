# Naija Games Archive

**The open dataset the Nigerian games sector uses to measure itself.**

*An open project by [Apex Grid Technologies](https://www.apexgridapps.com) · [apexgridapps.com](https://www.apexgridapps.com)*

Nobody publishes this data — no official count of studios, games, downloads, or revenue. So we
build it **in the open, together**: anyone can add a studio or developer, and every value carries
a **provenance tier** that says exactly where it came from and how much to trust it.

- **Free for everyone. Open-source.** Code: MIT · Data: CC BY-SA 4.0. See [`LICENSE`](LICENSE).
- **Community-contributed** — add yourself via the GitHub issue form, a PR, or a Google Form.
  See [`CONTRIBUTING.md`](CONTRIBUTING.md). There is **no gatekept list**.
- **Honest by design** — self-reported numbers are labelled 🟡, never dressed up as audited.

📄 **[Why this exists — the problem & business case](docs/motivation-and-business-case.md)** ·
**[Technical white paper](docs/whitepaper.md)**

## Provenance tiers (the heart of the project)

Every value in the dataset is tagged with where it came from — and when we hold more than one, we
**keep and show them all** (self-report *and* our independent estimate, side by side):

| Tier | Meaning | Trust |
|---|---|---|
| 🟡 `self_reported` | The studio told us. Always labelled. | claimed |
| 🔵 `public_source` | From Wikipedia / a store / press, with the link. | sourced |
| 🟣 `modeled` | Our estimate band (e.g. Boxleiter). Never audited. | estimated |
| 🟢 `verified` | A self-report corroborated by an independent public value. | confirmed |

That transparency *is* the credibility. "Self-reported" isn't an apology — it's a precise,
honest claim, and studios are pulled toward the green 🟢 tier by sharing evidence.

## How it works

```
contributions/*.json   →   validate + sanity-check   →   layer independent machine checks   →   data/
(anyone adds a file)       (open, but guardrailed)       (Wikipedia 🔵, Steam/Boxleiter 🟣)     (tiered dataset)
        │                                                          │
   🟡 self-reported                                    🟢 verified = self-report ≈ public value
```

The **crowd** brings coverage (infinite, free — the opposite of the scraping wall). The
**machine** brings trust (independent corroboration). Neither alone is enough; together they work.

## Quick start

```bash
pip install -r requirements.txt
python pipeline.py --validate      # check every contribution (no network) — this is the PR gate
python pipeline.py                 # full build with enrichment → ./data/
python pipeline.py --offline       # build from contributions only, skip network
```

Outputs in `./data/`: `studios.csv`, `games.csv`, **`metrics.csv`** (the long, tiered table),
`revenue_estimates.csv`, `archive.json`, `provenance_manifest.json`, `archive.duckdb`.

## Contribute — and it's hands-off

**📁 Pull request (auto-merged):** copy `contributions/TEMPLATE.json` → `contributions/<you>.json`,
fill in what you want public, open a PR. A PR that touches **only** contribution data and passes
**strict validation** is **merged automatically** — no maintainer needed. Anything touching code,
workflows, or a borderline entry (implausible number, gambling word, missing evidence) falls to a
human instead. The dataset then rebuilds itself.

**📝 GitHub issue (no code):** *Issues → New issue → "Add / claim a studio"*, fill the form. A bot
turns it into a contribution PR automatically, which the same auto-merge gate then decides.

**🔗 Google Form (no code, no GitHub account):** for non-technical founders —
**[fill the form on your phone](https://docs.google.com/forms/d/e/1FAIpQLSdXv8lVNmOJMDxLhHUYUoiQ2cqXB3rTEm1vN22IKVvj3euQLw/viewform)**
and a scheduled importer adds you to the dataset, hands-off. Setup:
[`docs/google-form-setup.md`](docs/google-form-setup.md).

All three doors feed one intake and pass through the same strict validation. Nobody has to
babysit them.

**💱 Report money in your own currency — never convert it yourself.** Give us the naira (or £/€/$)
figure you actually track and say which currency it is. We keep your raw number *and* derive the USD
equivalent at the exchange rate in effect **on your submission's date** (not today's — the naira went
from ~₦416/$ to ~₦1,550/$ between 2022 and 2025), recording the rate on the derived row so anyone can
recompute it. A figure whose currency we can't determine is never assumed to be dollars; it's held
for review. See [`CONTRIBUTING.md`](CONTRIBUTING.md#money-report-it-in-your-own-currency).

**LinkedIn = your verification anchor.** Add your company/founder LinkedIn — we store the link only
(never scraped). It's the strongest proof you're real and Nigerian, and it doubles as your
`evidence_url`, which is what upgrades a 🟡 self-report toward 🟢 verified.

**The one rule:** mark `"submitted_by": "self"` only for a studio *you* represent. Reporting someone
else's studio? Use `"community"`.

## One-time repo setup (so it truly runs itself)
In **Settings → Actions → General → Workflow permissions**: choose **Read and write permissions**
and tick **Allow GitHub Actions to create and approve pull requests**. That's what lets the
auto-merge and self-rebuild actions run without you. Set it once; never touch it again.

## Sources (all free + clean to redistribute)

| Source | Gives | Tier it feeds |
|---|---|---|
| Contributors | Identity + self-reported metrics | 🟡 self_reported |
| Wikipedia (MediaWiki API) | Article verification + narrative | 🔵 public_source |
| Steam Web API + SteamSpy | PC titles, price, reviews → owners | 🟣 modeled (Boxleiter) |

Deliberately **excluded** to keep the *published* dataset clean to redistribute: Google Play /
App Store scraped fields (ToS-sensitive → the v0.2 walker stores facts only), LinkedIn
(manual-verify only, never bulk-scraped).

## Revenue methodology (🟣 modeled — M2 Boxleiter, Steam)

```
owners ≈ review_count × multiplier      (30 / 35 / 50 → low / mid / high band)
gross  = owners × price × (1 − 0.30 Steam cut)
confidence:  A (>500 reviews) · B (>50) · C (≤50)
```
Constants live at the top of `pipeline.py`. Every estimate stores its raw inputs so anyone can
recompute it. Mobile methods (M1 Google Play, M3 App Store) land in v0.2.

## Findings so far (real, and they shaped the plan)

1. **Nigerian game-dev is overwhelmingly mobile/web, not PC** — zero seed studios are on Steam, so
   the "Steam-first" slice is near-empty for Nigeria. **The Google Play walker (v0.2) is the real
   critical path.** Self-reporting fills the gap in the meantime, for free.
2. **Attribution honesty held** — Steam surfaced *Lagos Invasion* etc. (not Nigerian studios); the
   dev-match guard excluded them rather than padding the count.

## Roadmap

- **v0.2** — Google Play walker (M1) + App Store (M3): the mobile bulk, as 🟣 modeled + 🔵 public.
- **v0.3** — itch.io (M4), GitHub Godot/Unity NG devs, Google-Form import script.
- **v1.0** — human QA gate (agency vs studio, gambling exclusion, diaspora flag), monthly refresh,
  a public studio-profile page per entry (the marketing carrot that drives contributions).

## Ethics & scope
Facts + CC-clean text only; respects `robots.txt` and rate-limits with an identifying User-Agent.
Revenue is modeled, never audited. Betting/casino/lottery operators are **out of scope** (Nigeria's
"gaming = gambling" conflation is the #1 source of a wrong count). You can only self-claim your own
studio.
