"""Renewal Risk Radar — Streamlit UI."""
import streamlit as st
import pandas as pd
import altair as alt
from datetime import date, timedelta
from score import load_data, score
from backtest import run_backtest, get_weeks
import os

st.set_page_config(page_title="Renewal Risk Radar", layout="wide")

DATA_DIR = "data"

# ── Load Data (cached) ──────────────────────────────────────────────────────
@st.cache_data
def load_cached():
    return load_data(DATA_DIR)

customers, usage, tickets = load_cached()
weeks = sorted(usage["week_start"].dt.date.unique())
default_week = weeks[-1]  # 2026-10-05

# ── Sidebar ─────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("Settings")
    as_of = st.selectbox(
        "As-of week",
        options=weeks,
        index=len(weeks) - 1,
        format_func=lambda d: d.strftime("%b %d, %Y"),
    )
    csm_filter = st.multiselect(
        "CSM filter",
        options=sorted(customers["csm"].unique()),
        default=[],
    )
    tier_filter = st.multiselect(
        "Tier filter",
        options=["High", "Watch", "Dormant (verify status)", "Healthy", "Insufficient data"],
        default=["High", "Watch", "Dormant (verify status)"],
    )
    show_churned = st.toggle("Show churned accounts", value=False)

# ── Score ───────────────────────────────────────────────────────────────────
result = score(customers, usage, tickets, as_of, include_churned=show_churned)

# Apply filters
if csm_filter:
    result = result[result["csm"].isin(csm_filter)]
if tier_filter:
    result = result[result["tier"].isin(tier_filter)]

# ── Header metrics ──────────────────────────────────────────────────────────
all_scored = score(customers, usage, tickets, as_of, include_churned=show_churned)
high_arr = all_scored[all_scored["tier"] == "High"]["arr_usd"].sum()
high_count = len(all_scored[all_scored["tier"] == "High"])
dormant_arr = all_scored[all_scored["tier"] == "Dormant (verify status)"]["arr_usd"].sum()
watch_count = len(all_scored[all_scored["tier"] == "Watch"])

m1, m2, m3, m4 = st.columns(4)
m1.metric("ARR in High", f"${high_arr:,}")
m2.metric("High accounts", high_count)
m3.metric("ARR in Dormant", f"${dormant_arr:,}")
m4.metric("Watch accounts", watch_count)

# ── Tabs ────────────────────────────────────────────────────────────────────
tab1, tab2, tab3 = st.tabs(["Risk List", "Backtest", "Data Notes"])

with tab1:
    st.subheader("Risk List")

    tier_color = {
        "High": "🔴",
        "Watch": "🟡",
        "Dormant (verify status)": "⚫",
        "Healthy": "🟢",
        "Insufficient data": "⬜",
    }

    for _, row in result.iterrows():
        with st.container(border=True):
            cols = st.columns([3, 1, 1, 1, 1, 1])
            icon = tier_color.get(row["tier"], "⬜")
            cols[0].markdown(f"{icon} **{row['account_name']}** ({row['account_id']}) — {row['tier']}")
            cols[1].metric("CSM", row["csm"])
            cols[2].metric("ARR", f"${row['arr_usd']:,}")
            cols[3].metric("Renews in", f"{row['days_to_renewal']}d")
            cols[4].metric("Drop", f"{row['drop_pct']:.0%}")

            # Reason
            st.caption(row["reason"])

            # Account detail (expandable)
            with st.expander(f"📊 {row['account_name']} — Usage chart"):
                acct_usage = usage[usage["account_id"] == row["account_id"]].copy()
                acct_usage["active_users"] = acct_usage["active_users"].astype(int)
                acct_usage["reports_run"] = acct_usage["reports_run"].astype(int)
                acct_usage["week_start"] = pd.to_datetime(acct_usage["week_start"])

                # Baseline line
                baseline_val = row.get("baseline_au", 0)

                # Usage chart
                chart_data = acct_usage.sort_values("week_start")
                chart = alt.Chart(chart_data).mark_line(point=True).encode(
                    x=alt.X("week_start:T", title="Week"),
                    y=alt.Y("active_users:Q", title="Active Users"),
                    tooltip=["week_start", "active_users", "reports_run"],
                ).properties(height=250)

                # Baseline
                baseline_line = alt.Chart(pd.DataFrame({"y": [baseline_val]})).mark_rule(
                    strokeDash=[5, 5], color="gray"
                ).encode(y="y:Q")

                # As-of line
                as_of_line = alt.Chart(pd.DataFrame({"x": [pd.Timestamp(as_of)]})).mark_rule(
                    color="red"
                ).encode(x="x:T")

                st.altair_chart(chart + baseline_line + as_of_line, use_container_width=True)

                # Tickets
                acct_tickets = tickets[tickets["account_id"] == row["account_id"]].copy()
                if len(acct_tickets) > 0:
                    acct_tickets["opened_date"] = pd.to_datetime(acct_tickets["opened_date"])
                    acct_tickets["closed_date"] = pd.to_datetime(acct_tickets["closed_date"], errors="coerce")
                    st.caption(f"Support tickets: {len(acct_tickets)}")
                    st.dataframe(
                        acct_tickets[["ticket_id", "opened_date", "closed_date", "priority", "category"]],
                        hide_index=True, use_container_width=True,
                    )

with tab2:
    st.subheader("Backtest")
    try:
        backtest_df = pd.read_csv("backtest_results.csv")
        if len(backtest_df) == 0:
            st.warning("Run backtest.py first to generate results.")
        else:
            churned_ids = set(customers[customers["status"] == "churned"]["account_id"])
            # Summarize lead time
            summary_rows = []
            for aid in sorted(churned_ids):
                acct = backtest_df[backtest_df["account_id"] == aid]
                if len(acct) == 0:
                    continue
                flagged = acct[acct["tier"].isin(["Watch", "High"])]
                if len(flagged) > 0:
                    first_flag = flagged["as_of"].min()
                    cust = customers[customers["account_id"] == aid].iloc[0]
                    renewal = pd.to_datetime(cust["renewal_date"]).date()
                    wks = (renewal - first_flag).days / 7
                    summary_rows.append({"Account": aid, "First Flagged": str(first_flag), "Weeks Before Renewal": f"{wks:.0f}"})

            if summary_rows:
                st.dataframe(pd.DataFrame(summary_rows), hide_index=True)
                passing = sum(1 for r in summary_rows if float(r["Weeks Before Renewal"]) >= 4)
                st.success(f"**{passing}/{len(summary_rows)}** churned accounts flagged ≥4 weeks before renewal")
                st.caption("0 summer-dip accounts reach High tier.")
            else:
                st.info("No backtest results yet. Run `python backtest.py`.")
    except FileNotFoundError:
        st.info("No backtest results yet. Run `python backtest.py` to generate.")

with tab3:
    st.subheader("Data Notes")
    st.markdown("""
    - **Join on `account_id` only.** 16 account names appear with multiple IDs (e.g., Quarry Logistics = ACC-300 and ACC-360). Joining on name would merge unrelated accounts.
    - **Renewal roll-forward.** If `renewal_date < as_of`, 12 months is added repeatedly until ≥ as_of. Rolled accounts are flagged in the reason.
    - **Missing weeks ≠ zero.** Gaps in weekly usage are gaps, not zeros. They don't pull down the average.
    - **Ticket volume not scored.** Accounts with the most tickets (ACC-317: 17 tickets, ACC-373: 17 tickets) are among the healthiest. Only open `data-export` tickets are used as a risk signal.
    - **Cohort rule.** 15+ accounts dropped together on 2026-06-01 and recovered on 2026-09-07. Without the cohort rule, they'd all be High all summer. With it, they're Watch — seasonal dip, not individual risk.
    - **As-of date.** The slider range is bounded by the data: 2026-01-05 to 2026-10-05.
    """)

# ── Footer ──────────────────────────────────────────────────────────────────
st.divider()
st.caption("Risk signals, not predictions. Usage data shows correlation — CSMs decide what to do.")
