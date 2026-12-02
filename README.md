# GTM Builder — Take-Home Submission

Two problems, two apps. Both built with agents (Hermes), both validated against expected numbers before trusting the output.

---

## Problem 1: Content in Deals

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

## Repo structure

```
content-in-deals/               # Problem 1: Marketing content attribution
├── app.py                      # Streamlit UI
├── attribution.py              # Pure functions: load, clean, join, stats
├── tests/test_attribution.py   # 31 tests
├── data/                       # Bundled CSVs
├── BUILD_LOG.md                # Agent decisions and fixes
├── Procfile                    # Railway deploy
└── requirements.txt

renewal-risk-radar/             # Problem 2: CS renewal risk (in progress)
├── app.py                      # Streamlit UI with as-of slider
├── score.py                    # Scoring logic, pure functions
├── backtest.py                 # Replays score() week by week
├── tests/test_score.py         # Expected tiers per account
├── data/                       # p2_customers, p2_usage_weekly, p2_support_tickets
└── AGENT_LOG.md                # Every agent suggestion rejected or corrected
```

---

*Correlation, not causation. Based on account-level engagement; no contact roles on deals.*

---

## Problem 2: Renewal Risk Radar

**"I find out about renewal risk from the customer, not from our data."** — Customer Success Manager

**Who has the problem.** Four CSMs, each managing 16–23 accounts. They learn an account is at risk when the customer tells them, usually close to renewal, when there's no time left to change anything.

**What it costs.** In 10 months, 8 accounts churned: **$845k ARR, 8.1% of the book.** Every one showed the same pattern in usage data before leaving — active users fell 75–85%, visible **4–9 weeks before the renewal date**. The warning was in the data and nobody saw it. As of the last data week, another **$1.8M of "active" ARR** shows the same pattern: $820k is probably savable (renews in November), and **$760k is likely already lost** — usage collapsed months ago but the CRM still lists these accounts as active. That inflates the ARR number leadership sees.

**Hypothesis.** A sustained drop in active users (≥30% vs. the account's own 8-week baseline), lasting multiple weeks, plus open data-export tickets, predicts churn early enough for a CSM to act. Support ticket volume does *not* predict churn — the accounts with the most tickets are the healthiest.

**Smallest useful thing.** A weekly risk list per CSM, ranked by ARR at risk and renewal timing. Each flagged account gets a plain-English reason ("active users down 52% vs baseline since 9/21, open data-export ticket, renews 11/11"). An as-of slider replays history so a CSM can verify the tool would have caught past churn. Three tiers: **High** (act now), **Watch** (possible seasonality — verify), **Dormant** (CRM says active, data says gone — verify status).

**Deliberately not building:**
- A trained model. 8 churn examples is too few for anything but rules.
- A blended health score. A single number hides *why* an account is flagged — CSMs need the why to act.
- Alerts, Slack, CRM writeback. First prove the list is right.
- Fixing the CRM. The tool *surfaces* stale statuses. Cleaning them up is a process change.

### Where the agent was wrong

*(To be filled in after building.)*

### Week two

If a CSM came back and said "this is useful, but..."

1. **Email/push alerts.** The tool already knows which accounts are High and when they renew. A weekly email per CSM with their top 3 at-risk accounts is a one-day build.
2. **Account drill-down with ticket history.** The usage chart is there, but CSMs also want to see ticket trends alongside usage — a data-export ticket opened the same week usage dropped is a stronger signal than either alone.
3. **Baseline sensitivity controls.** The 30% threshold and 8-week baseline are defaults from the data. Let a CSM tune them per account. Some accounts have seasonal usage and need a higher threshold.
4. **CRM status sync.** The Dormant tier surfaces accounts where the CRM and data disagree. A writeback that updates `status: churned` for confirmed zombies would close the loop.
