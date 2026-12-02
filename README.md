# Renewal Risk Radar

**"I find out about renewal risk from the customer, not from our data."** — Customer Success Manager

A Streamlit app that ranks accounts by churn risk using usage data, gives a plain-English reason per account, and replays history to prove the signals were there.

[Live app](https://renewal-risk-radar-production.up.railway.app)

---

## Who has this problem

Four CSMs, each managing 16–23 accounts. They learn an account is at risk when the customer tells them, usually close to renewal, when there's no time left to change anything.

## What it costs

In 10 months, 8 accounts churned: **$845k ARR, 8.1% of the book.** Every one showed the same pattern in usage data before leaving — active users fell 75–85%, visible **5–9 weeks before the renewal date** (median 7.5 weeks). The warning was in the data and nobody saw it.

As of the last data week (Oct 5, 2026), the app flags:
- **5 High accounts, $980k ARR.** Three of them (ACC-316 Kestrel Mobility, ACC-341 Falcon Media, ACC-372 Glacier Analytics, **$820k**) renew within ~40 days. These are savable.
- **8 Dormant accounts, $820k ARR.** Usage collapsed months ago but the CRM still lists them as active. Probably already lost.

## Hypothesis

A sustained drop in active users (≥30% vs. the account's own 8-week baseline), lasting multiple weeks, plus open data-export tickets, predicts churn early enough for a CSM to act. Support ticket volume does *not* predict churn — the accounts with the most tickets (ACC-351: 17 tickets, ACC-373: 16 tickets) are among the healthiest.

## What this builds

A weekly risk list ranked by ARR at risk and renewal timing. Each flagged account gets a plain-English reason ("active users down 52% vs baseline since 9/21, open data-export ticket, renews 11/11"). An as-of slider replays history so a CSM can verify the tool would have caught past churn.

Three tiers:
- **High** — act now (usage dropping, not seasonal, <5 accounts dropped the same week)
- **Watch** — possible seasonality (15 accounts dropped together on 2026-06-01, all recovered 2026-09-07)
- **Dormant (verify status)** — CRM says active, data says gone. Decline ≥16 weeks.

## What's deliberately not built

- A trained model. 8 churn examples is too few for anything but rules.
- A blended health score. A single number hides *why* an account is flagged.
- Alerts, Slack, CRM writeback. First prove the list is right.
- Fixing the CRM. The tool *surfaces* stale statuses. Cleaning them up is a process change.

## What I cut

During the build, several things were built then removed to keep the tool simple:
- **Tabs.** Original had three tabs (Risk List, Backtest, Data Notes). The Backtest tab required reading a CSV the user had to generate separately. Now the backtest runs standalone (`python backtest.py`) and the risk list is the single page.
- **In-app backtest view.** Removed when it required the user to run Python first. The backtest is a developer tool; CSMs just need the risk list.
- **Ticket table in account detail.** Removed to keep the chart the primary focus. The reason string already mentions open data-export and P1/P2 tickets.
- **Reports-run line in chart.** Kept the chart to one metric (active users). Drop in reports is still in the reason text.
- **Account manager selector.** Built then replaced with a simpler CSM multiselect filter that doesn't require picking a "view."

## How to run

```bash
pip install -r requirements.txt
streamlit run app.py
python backtest.py          # replays score() week by week, prints lead-time table
pytest tests/               # 15 tests
```

## How it was validated

**Backtest.** `score()` is replayed for every week from 2026-03-09 to 2026-10-05. Results: **8/8** churned accounts flagged Watch or High ≥4 weeks before renewal (range 5–9 weeks, median 7.5), 0 summer-dip accounts reached High tier, 0 non-churned accounts wrongly flagged (all 13 that hit High still had ≥30% decline at 2026-10-05 — they're correct flags). CSM workload maxes at 6 High accounts per week.

**Tests.** 15 tests assert expected tiers for specific accounts at two as-of dates (2026-10-05 and 2026-07-06), verifying: High accounts (ACC-341, 316, 372), Dormant accounts (7 specific IDs), healthy high-ticket accounts (ACC-317, 351, 361, 373, 376), summer-dip recovery (ACC-325, 346, 360 as Healthy), ACC-363 + summer-dip cohort in Watch tier, plus ui_helpers tests (72 unique picker options, no blank-names, no duplicate droppped). Synthetic fixture tests cover insufficient data, open vs. closed data-export tickets.

### Data validation

Every dataset has quirks. Here's what was found and how each was handled:

- **20 account names repeat across different IDs.** 16 are exact duplicates (e.g., Quarry Logistics = ACC-300 and ACC-360) and 4 differ only in capitals (e.g., Silverline Textiles vs SILVERLINE TEXTILES). Join on `account_id` only. The account picker shows `"Name (ACC-XXX)"` so duplicate names are distinguishable.
- **48 of 72 active accounts have renewal dates already in the past.** Each is rolled forward 12 months at a time until ≥ as_of. The reason string includes "renewal date was stale, assumed +12 mo" when this happens.
- **Missing usage weeks ≠ zero usage.** Gaps in weekly data are left as gaps (NaN), shown as line breaks in the chart, never filled with 0.
- **ARR doesn't match usage patterns (correlation ~0.1).** Each account is compared to its own first 8 weeks as a baseline, not to a fixed threshold. A $350k account and an $80k account use the same 30% drop rule — what matters is the change, not the absolute.
- **Ticket count is inversely related to risk.** The accounts with the most tickets (ACC-351: 17, ACC-373: 16, ACC-317: 14) have flat usage and are Healthy. Only open data-export tickets are scored; P1/P2 counts are shown but don't affect the tier.
- **Summer dip.** 15 accounts drop 60–70% on 2026-06-01 and recover on 2026-09-07. Without the cohort rule, they'd all be High all summer. With it, they're Watch — seasonal, not individual risk.
- **Data ends 2026-10-05.** Everything is "as of" a date, no projections. The slider ranges from 2026-01-05 to 2026-10-05.

## Where the agent was wrong

This is the real value of the assignment — showing where the agent produced plausible-looking but wrong output.

1. **Duplicate-name picker.** The agent built `name_to_id = dict(zip(names, ids))` which silently collapsed 72 accounts into 60 options. Selecting "Kestrel Mobility" always opened ACC-376, and ACC-316 ($350k, High) was unreachable. No test covered the picker; the bug was caught in review by selecting Kestrel Mobility.

2. **Backtest off-by-one.** The agent started the backtest at `week[10]` = 2026-03-16, missing the first scoreable week at `week[9]` = 2026-03-09. This undercounted lead time: ACC-301, 323, and 345 should be flagged at 2026-03-09 (5 weeks before renewal), not 2026-03-16 (4 weeks). The pass rate went from 7/8 to 8/8 with the correct start week.

3. **False alarms mislabeled.** The agent reported "False alarms: 13 accounts" counting every non-churned account that ever reached High. All 13 had real, sustained declines and were still ≥30% down at 2026-10-05 — correct flags, not false alarms. Fixed by splitting the report: 13 real declines, 0 wrongly flagged.

4. **Dormant sorted above High.** The agent put "Dormant (verify status)" first in the sort order, so the 8 probably-already-lost accounts filled the top of the page. High accounts — savable, renewing soon — started at row 9. Fixed: High → Watch → Dormant → Healthy.

5. **Test duplicated function instead of importing it.** The test file had its own `build_account_options()` copy that didn't match the app's `build_options()` — the app version skipped blank-names but the test copy did not. When the function was moved to `ui_helpers.py` and both imported it, the tests could actually catch regressions.

6. **Cohort self-count.** Earlier, the agent included the account itself in its `cohort_size`. The spec says cohort counts *other* accounts. Fixed early; details in AGENT_LOG.md.

Full details in [AGENT_LOG.md](AGENT_LOG.md).

## Week two

If a CSM came back and said "this is useful, but…"

**" I don't want another tool to check."** → Weekly Slack DM per CSM with their top 3 at-risk accounts, one sentence each. The tool already knows the list; this is a one-day delivery-layer build.

**" What do I actually do about these?"** → Add the last contact date from CRM and the CSM's notes field. "High usage drop + no contact in 30 days" is a stronger signal than either alone.

**"Some of these aren't real."** → Add a "snooze" button that lets CSMs dismiss an account for 30 days with a reason. Track which gets dismissed most often — that's the signal the threshold needs tuning.

---

## Structure

```
├── app.py               # Streamlit: as-of slider, CSM/tier filters, risk table, chart
├── score.py             # Scoring logic — pure functions, tunable constants
├── backtest.py          # Replays score() week by week, validates lead time
├── ui_helpers.py        # Shared UI functions (build_options)
├── tests/
│   ├── test_score.py    # 11 tests — expected tiers for specific accounts
│   └── test_app_helpers.py  # 4 tests — picker, dedup, order, blank-names
├── data/                # p2_customers, p2_usage_weekly, p2_support_tickets (synthetic)
├── AGENT_LOG.md         # Every agent suggestion rejected or corrected
├── Procfile             # Railway deployment: streamlit run
└── requirements.txt     # streamlit, pandas, scipy, pytest, altair
```

---

*Risk signals, not predictions. Usage data shows correlation — CSMs decide what to do.*