# Google Form → dataset (setup, once)

This wires a **Google Form** (the no-code door for non-technical founders) into the archive so it
runs itself: a founder fills the form on their phone → a day later they're in the dataset, with
**no maintainer action**. You do the three steps below **once**.

```
Google Form  →  responses Sheet  →  Publish to web (CSV)  →  scheduled Action (form-import.yml)
                                                                   ↓ converts new rows
                                                          contributions/*.json  (auto-committed)
                                                                   ↓
                                                          dataset rebuilds itself
   borderline rows → pending_review/ + a review issue (the only thing a human ever looks at)
```

## Step 1 — Create the form

### ⭐ Easiest: let a script build it (zero typing)
Use **[`scripts/create_google_form.gs`](../scripts/create_google_form.gs)** — it creates the entire
form (all 17 questions, dropdowns, required fields) automatically:
1. Open [script.google.com](https://script.google.com) → **New project**.
2. Paste the whole `.gs` file in → **Save** → **Run** (approve the one-time permission prompt).
3. Open **View ▸ Logs** — it prints the form's **edit** and **responder** links. Done.

*(Google Forms cannot import an Excel/CSV to build a form — that feature doesn't exist. The script
is the true one-click path. A reference spreadsheet is included at
[`docs/naija-games-form-questions.xlsx`](naija-games-form-questions.xlsx) for copy-pasting if you'd
rather build it by hand.)*

### Or build it by hand (copy these questions exactly)
Make a new Google Form. **Turn OFF "Collect email addresses"** (Settings ▸ Responses) so no personal
data is published. Add these questions in order. The importer matches on the **keywords in each
question**, so keep the wording close — you can rephrase around them, but keep the bold keyword.

| # | Question (keep the **bold** keyword) | Answer type | Options |
|--:|---|---|---|
| 1 | Studio / developer **name** | Short answer | *(required)* |
| 2 | What **type** of studio is this? | Multiple choice | Studio · Solo developer · Agency · Publisher · Not sure |
| 3 | How is it **Nigerian**? | Multiple choice | HQ in Nigeria · Nigerian founder based abroad · Nigerian market focus · Not sure |
| 4 | **City** and State | Short answer | e.g. `Lagos, Lagos` |
| 5 | **Website** | Short answer | |
| 6 | **LinkedIn** (company or founder profile) | Short answer | *your strongest verification anchor* |
| 7 | **Other links** (X / itch / Play / Steam / GitHub) | Short answer | |
| 8 | Are you submitting your **own studio**? | Multiple choice | Yes — this is my studio · No — I know of it |
| 9 | **Proof** of ownership link (for self-claims) | Short answer | |
| 10 | **Total downloads** (optional) | Short answer | numbers, commas OK |
| 11 | **Team size** / staff (optional) | Short answer | number |
| 12 | **Year founded** (optional) | Short answer | e.g. `2020` |
| 13 | **Annual revenue** (optional) | Short answer | number |
| 14 | **Funding** raised (optional) | Short answer | number |
| 14b | **Currency** of the money figures above | Multiple choice | ₦ Naira (NGN) · $ USD · £ GBP · € EUR · C$ CAD · R ZAR · ₵ GHS · KSh KES |
| 15 | **Number of games** shipped (optional) | Short answer | number |
| 16 | **Games shipped** — titles & platforms (optional) | Paragraph | |
| 17 | **Anything else** the sector should know? (optional) | Paragraph | |

Dropdown wording is normalized automatically (e.g. "Studio" → `studio`, "HQ in Nigeria" →
`hq_in_ng`, "Yes — this is my studio" → a `self` claim).

### Money and currency

Respondents answer in the currency they actually think in — naira for a Lagos studio, £/€/$ for a
diaspora one — so questions 13/14 ask for a bare number and **14b asks which currency it is**.
Nobody is asked to do the conversion themselves.

The importer keeps the **raw figure** (e.g. `revenue_ngn_annual`, or a neutral `revenue_annual` plus
`"currency": "GBP"`), and the pipeline derives the **USD twin** (`revenue_usd_annual`) using the rate
in effect **on that submission's own date**, from `fx_rates.json`. Both rows are published, and the
derived row records the exact rate and rate-date it used — so any conversion can be recomputed, or
corrected later by editing `fx_rates.json` and re-running the pipeline.

Dating the rate is not a nicety: the naira went from roughly ₦416/$ to ₦1,550/$ between 2022 and
2025, so converting an old naira figure at today's rate would understate that studio by ~4×.

If the currency answer is blank, or is a currency with no rate in `fx_rates.json`, the money figure
is **not** assumed to be USD — the raw value is kept and the row is parked in `pending_review/` for
a human. Reading ₦5,000,000 as $5,000,000 would overstate that studio's revenue by roughly 1,500×,
which is exactly the class of error the archive exists to avoid. To support a new currency, add a
dated series for it in `fx_rates.json`.

## Step 2 — Publish the responses as CSV

1. Open the form's **Responses** tab → the green Sheets icon to create/link a response Sheet.
2. In that Sheet: **File ▸ Share ▸ Publish to web**.
3. Choose the **responses sheet**, format **Comma-separated values (.csv)**, click **Publish**.
4. Copy the public CSV link (looks like `https://docs.google.com/spreadsheets/d/e/…/pub?output=csv`).

## Step 3 — Tell the repo where the CSV is

In GitHub: **Settings ▸ Secrets and variables ▸ Actions ▸ Variables ▸ New repository variable**
- **Name:** `FORM_CSV_URL`
- **Value:** the CSV link from Step 2

That's it. The `import-google-form` workflow runs daily (and on demand from the Actions tab).

## What happens after

- **Clean submissions** become `contributions/*.json`, are committed automatically, and the dataset
  rebuilds — the founder appears with everything labelled 🟡 self-reported (→ 🟢 verified once their
  LinkedIn/evidence corroborates a public value).
- **Borderline submissions** (implausible number, gambling word, self-claim with no evidence) are
  parked in `pending_review/` and a GitHub issue is opened. **That review issue is the only thing a
  human ever needs to look at** — and only when one appears.
- **Duplicates never happen:** each response is keyed in `.form_imported.txt`; studios already in
  `contributions/` are left untouched (curated data wins).

## Test it without waiting for the schedule
- Add a test response via the live form, then run the workflow manually: **Actions ▸ import-google-form ▸ Run workflow**.
- Or locally: `python scripts/import_form.py "<your-csv-url>"`.
