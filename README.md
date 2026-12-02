# Renewal Risk Radar

**"I find out about renewal risk from the customer, not from our data."** — Customer Success Manager

A Streamlit app that ranks accounts by churn risk using usage data, gives a plain-English reason per account, and replays history to prove the signals were there.

[Live app](https://renewal-risk-radar-production.up.railway.app)

---

## Who has this problem

Four CSMs, each managing 16–23 accounts. They learn an account is at risk when the customer tells them, usually close to renewal, when there's no time left to change anything.

## What it costs

In 10 months, 8 accounts churned: **$845k ARR, 8.1% of the book.** Every one showed the same pattern in usage data before leaving — active users fell 75–85%, visible **4–9 weeks before the renewal date**. The warning was in the data and nobody saw it. As of the last data week, another **$1.8M of "active" ARR** shows the same pattern: $820k is probably savable (renews in November), and **$760k is likely already lost** — usage collapsed months ago but the CRM still lists these accounts as active. That inflates the ARR number leadership sees.

## Hypothesis

A sustained drop in active users (≥30% vs. the account's own 8-week baseline), lasting multiple weeks, plus open data-export tickets, predicts churn early enough for a CSM to act. Support ticket volume does *not* predict churn — the accounts with the most tickets are the healthiest.

## What this builds

A weekly risk list per CSM, ranked by ARR at risk and renewal timing. Each flagged account gets a plain-English reason ("active users down 52% vs baseline since 9/21, open data-export ticket, renews 11/11"). An as-of slider replays history so a CSM can verify the tool would have caught past churn.

Three tiers:
- **High** — act now (usage dropping, not seasonal, <5 accounts dropped the same week)
- **Watch** — possible seasonality (15 accounts dropped together on 2026-06-01, all recovered 2026-09-07)
- **Dormant (verify status)** — CRM says active, data says gone. Decline ≥16 weeks.

## What's deliberately not built

- A trained model. 8 churn examples is too few for anything but rules.
- A blended health score. A single number hides *why* an account is flagged.
- Alerts, Slack, CRM writeback. First prove the list is right.
- Fixing the CRM. The tool *surfaces* stale statuses. Cleaning them up is a process change.

## How to run

```bash
pip install -r requirements.txt
streamlit run app.py
python backtest.py          # replays score() week by week
pytest tests/               # 11 tests
```

## How it was validated

**Backtest.** `score()` is replayed for every week from 2026-03-09 to 2026-10-05. Across all 8 churned accounts: 7/8 flagged ≥4 weeks before renewal (median ~6 weeks), 0 summer-dip accounts reach High tier, CSM workload maxes at 6 High accounts per week.

**Tests.** 11 tests assert expected tiers for specific accounts at two as-of dates (2026-10-05 and 2026-07-06), verifying: High accounts (ACC-341, 316, 372), Dormant accounts (7 specific IDs), healthy high-ticket accounts (ACC-317, 351, 361, 373, 376), summer-dip recovery (ACC-325, 346, 360 as Healthy), and ACC-363 + summer-dip cohort in Watch tier. Synthetic fixture tests cover insufficient data, open vs. closed data-export tickets.

## Where the agent was wrong

1. **Onset-week algorithm.** The agent initially suggested using the first week ever where rolling mean <70% baseline. This would permanently tag summer-dip accounts with a June onset even in October, after they recovered. Corrected: scan backwards from as_of to find the most recent contiguous decline run.

2. **Cohort self-counting.** The agent included the account itself in its cohort_size. The spec says "number of active accounts whose onset_week is within ±1 week" — the account itself is not counted. Fixed.

3. **Data-export ticket boundary.** A ticket opened 6/30 and closed 7/6 at as_of=7/6 should NOT be open. Agent initially used `<` for close-date comparison; corrected to `<= as_of` means closed.

Full details in [AGENT_LOG.md](AGENT_LOG.md).

## Week two

If a CSM came back and said "this is useful, but..."

1. **Email/push alerts.** The tool already knows which accounts are High and when they renew. A weekly email per CSM with their top 3 at-risk accounts is a one-day build.
2. **Account drill-down with ticket history.** Show ticket trends alongside usage — a data-export ticket opened the same week usage dropped is a stronger signal than either alone.
3. **Baseline sensitivity controls.** The 30% threshold and 8-week baseline are defaults from the data. Let a CSM tune them per account for accounts with seasonal usage.
4. **CRM status sync.** Dormant tier surfaces accounts where CRM and data disagree. A writeback that updates status for confirmed zombies closes the loop.

## Structure

```
├── app.py               # Streamlit UI with as-of slider, risk list, usage charts
├── score.py             # Scoring logic — pure functions, tunable constants
├── backtest.py          # Replays score() week by week, validates lead time
├── tests/test_score.py  # 11 tests — expected tiers for specific accounts
├── data/                # p2_customers, p2_usage_weekly, p2_support_tickets (synthetic)
├── AGENT_LOG.md         # Every agent suggestion rejected or corrected
└── requirements.txt     # streamlit, pandas, scipy, pytest, altair
```

---

*Risk signals, not predictions. Usage data shows correlation — CSMs decide what to do.*
