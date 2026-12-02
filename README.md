# Content in Deals

**"I have no idea which of our content actually shows up in deals that close."** — Marketing Lead

A single-page Streamlit app. One question, one answer: for each content piece, does it show up more in won deals than lost deals, and is there enough data to say so?

[Live app](https://content-in-deals-production.up.railway.app)

---

## Who has this problem

The marketing lead and her team — product marketing, demand gen, content. They publish 60+ pieces a year (blogs, case studies, ROI calculators, webinars). The CRM records which accounts engage with which content, and which deals close. But nobody connects the two datasets. Marketing decides what to write next based on volume metrics (pageviews, downloads) and gut feel.

## What it costs them

They don't know whether their content spend produces assets that correlate with revenue, or just assets that perform well on vanity metrics. Blog #1 gets 24% of all engagement but a 29% win rate — below baseline. Without connecting content to deal outcomes, they can't redirect budget from high-volume, underperforming pieces to pieces that actually show up in winning deals. The cost is content budget allocated to the wrong assets.

## What this builds

The app joins three synthetic datasets — 60+ content pieces, 150 opportunities, ~1,300 engagement events — and answers one question per piece: does it appear in won deals more often than lost deals?

The stat is Fisher's exact test with Bonferroni correction. The verdict per piece is **Goes with winning**, **Goes with losing**, or **Not enough data**. Most pieces land in "not enough data," and the app is honest about that.

One scrollable page: verdict cards at the top, one scatter plot (engagement volume vs. win rate), a sortable full table, and a data quality report. A non-technical marketing lead can open the link and understand the page without help.

## What's deliberately not built

- **Revenue attribution** — no credit weighting, no multi-touch models. This is correlation, not causation.
- **Per-deal drill-downs** — content-level view only.
- **Live dashboards or alerts** — static analysis against bundled data (re-uploadable).
- **Fixing blank account IDs** — 69 events have no account. Flagged, not recovered.
- **Multiple charts** — one scatter plot makes "high engagement ≠ winning" visible.
- **Login, database, persistence** — just CSVs and Streamlit.

## How to run

```bash
pip install -r requirements.txt
streamlit run app.py
pytest                     # 31 tests
```

Deployed on Railway via `Procfile`.

## How it was validated

31 automated tests assert every expected number under three configurations (90-day lookback default, pre-publish excluded, lookback zero). The expected numbers came from an independent analysis and were not reverse-engineered into the code — tests were written first. Synthetic edge-case fixtures verify: blank account exclusion, post-close event filtering, boundary dates, three-events-one-deal counting, and duplicate content-ID handling.

## Where the agent was wrong

Three things:

1. **Close-date window logic.** The spec said "dates inclusive" but the reference numbers required an exclusive bound (`ts < close_date`). The agent built it inclusive, producing 1,180 included events vs. the expected 1,173. CNT-1000 came out 24/55 instead of 23/55. Fix: `ts < close_dt` (treats close date as the start of the close day — the deal has already ended).

2. **p-value formatting boundary.** `format_p_value(0.001)` fell through to the wrong branch because the condition was `p < 0.001` (strict) instead of `p <= 0.001`, dropping comma formatting. Fix: `<=` on the boundary.

3. **numpy bool vs. Python bool.** `clean_content` sets `ambiguous_id` as a numpy `bool_`, which fails `is True` identity checks in tests. Fix: `bool()` cast in the assertion.

Full details in [BUILD_LOG.md](BUILD_LOG.md).

## Week two

If the marketing lead came back and said "this is useful, but..."

1. **Content type breakdown.** The ROI Calculator and Case Study types dominate the "goes with winning" section. I'd add a filter by content type and show type-level aggregate stats. The current app groups everything together, but "pricing page" and "case study" have fundamentally different engagement patterns.

2. **Campaign-level rollup.** Campaign is in the data but invisible in the verdicts. A campaign view would answer "is our Compliance-2026 content outperforming our Evergreen content?" without per-piece noise.

3. **Timeline view.** Show when content engagement happens relative to deal stages. A Case Study touched at the negotiation stage means something different from one touched during discovery. The current method treats all timing within the lookback window equally.

4. **Stat threshold tuning.** Bonferroni is conservative by design — only 3 pieces pass. An FDR (Benjamini-Hochberg) alternative or a Bayesian approach could surface more candidates. But this is a product decision, not a statistical one: how many false positives is the team willing to tolerate?

## Structure

```
├── app.py                     # Streamlit UI only — no business logic
├── attribution.py             # Pure functions: load, clean, join, stats, quality
├── tests/test_attribution.py  # 31 tests, every expected number from the spec
├── data/                      # Bundled CSVs (synthetic)
├── BUILD_LOG.md               # Agent decisions, failures, and fixes
├── Procfile                   # Railway deploy
└── requirements.txt           # Pinned: streamlit, pandas, scipy, pytest, plotly
```

---

*Correlation, not causation. Based on account-level engagement; no contact roles on deals.*
