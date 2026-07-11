#!/usr/bin/env python3
"""
Turn a submitted GitHub issue-form (the 'Add / claim a studio' template) into a
contributions/<slug>.json file, so non-technical founders never have to touch Git.

Runs in CI (see .github/workflows/issue-to-pr.yml). Reads the issue body from $ISSUE_BODY,
writes the contribution file, and prints `slug=<slug>` to $GITHUB_OUTPUT. The generated PR is
then gated by the same strict auto-merge validation as any other contribution — so a garbled
parse fails validation and falls to a human rather than silently merging.

Input is untrusted text; we only ever serialize it into JSON data (never execute it).
"""
from __future__ import annotations
import os, re, json, sys

NO_RESPONSE = "_no response_"

# issue-form label  ->  our field
LABEL_MAP = {
    "studio / developer name": "name",
    "type": "type",
    "nigerian nexus": "nigerian_nexus",
    "city / state": "city_state",
    "website": "website",
    "linkedin (company or founder profile)": "linkedin_url",
    "other links (x, itch, play, steam, github…)": "other_links",
    "are you submitting your own studio?": "own",
    "proof of ownership (for self-claims)": "evidence_url",
    "optional numbers (self-reported)": "metrics_block",
    "games shipped (optional)": "games_block",
    "anything else the sector should know": "notes",
}
METRIC_FIELDS = {"total_downloads", "revenue_usd_annual", "revenue_usd_lifetime",
                 "staff", "founded_year", "funding_usd", "games_count"}


def slugify(name: str) -> str:
    return "".join(c.lower() if c.isalnum() else "-" for c in name).strip("-").replace("--", "-")


def parse_issue_form(body: str) -> dict:
    """GitHub renders issue forms as '### Label\\n\\nvalue' blocks."""
    out = {}
    parts = re.split(r"^###\s+", body, flags=re.MULTILINE)
    for block in parts:
        if "\n" not in block:
            continue
        label, _, value = block.partition("\n")
        key = LABEL_MAP.get(label.strip().lower())
        if not key:
            continue
        v = value.strip()
        if v and v.lower() != NO_RESPONSE:
            out[key] = v
    return out


def parse_metrics(block: str) -> list:
    metrics = []
    for line in (block or "").splitlines():
        if ":" not in line:
            continue
        f, _, v = line.partition(":")
        f = f.strip().lower()
        if f not in METRIC_FIELDS:
            continue
        num = re.sub(r"[^\d.]", "", v)
        if num:
            try:
                metrics.append({"field": f, "value": int(float(num))})
            except ValueError:
                pass
    return metrics


def build_contribution(fields: dict) -> dict:
    name = fields.get("name", "").strip()
    if not name:
        print("::error::issue is missing a studio name", file=sys.stderr)
        sys.exit(1)

    city = state = None
    if fields.get("city_state"):
        bits = [b.strip() for b in fields["city_state"].split(",")]
        city = bits[0] or None
        state = bits[1] if len(bits) > 1 else bits[0]

    is_self = (fields.get("own", "").lower().startswith("yes"))
    notes = " | ".join(x for x in (fields.get("games_block"), fields.get("notes"),
                                   (f"other links: {fields['other_links']}" if fields.get("other_links") else None)) if x)

    contrib = {
        "name": name,
        "type": (fields.get("type") or "unknown").strip(),
        "hq_state": state,
        "hq_city": city,
        "nigerian_nexus": (fields.get("nigerian_nexus") or "unknown").strip(),
        "website": fields.get("website"),
        "linkedin_url": fields.get("linkedin_url"),
        "submitted_by": "self" if is_self else "community",
        "submitted_at": os.environ.get("ISSUE_DATE", ""),
        "claim_status": "self_reported" if is_self else "unclaimed",
        "evidence_url": fields.get("evidence_url"),
        "discovery_source": f"issue-form #{os.environ.get('ISSUE_NUMBER', '?')}",
        "notes": notes or None,
        "self_reported_metrics": parse_metrics(fields.get("metrics_block", "")),
        "games": [],
    }
    return contrib


def main():
    body = os.environ.get("ISSUE_BODY", "")
    if not body.strip():
        print("::error::empty issue body", file=sys.stderr)
        sys.exit(1)
    contrib = build_contribution(parse_issue_form(body))
    slug = slugify(contrib["name"])
    os.makedirs("contributions", exist_ok=True)
    path = f"contributions/{slug}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(contrib, f, indent=2, ensure_ascii=False)
    print(f"wrote {path}")
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a", encoding="utf-8") as f:
            f.write(f"slug={slug}\n")
    else:
        print(f"slug={slug}")


if __name__ == "__main__":
    main()
