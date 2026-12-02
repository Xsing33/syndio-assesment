"""Renewal Risk Radar — minimum viable app."""
import streamlit as st
import pandas as pd
import altair as alt
from datetime import date
from score import load_data, score

st.set_page_config(page_title="Renewal Risk Radar", layout="wide")

# ── Load (cached) ────────────────────────────────────────────────────────────
@st.cache_data
def load():
    return load_data("data")

customers, usage, tickets = load()
weeks = sorted(usage["week_start"].dt.date().unique())

# ── Sidebar ─────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("As-of week")
    as_of_idx = st.slider(
        "Slide to replay history",
        min_value=0, max_value=len(weeks) - 1,
        value=len(weeks) - 1,
        format_func=lambda i: weeks[i].strftime("%b %d, %Y"),
    )
    as_of = weeks[as_of_idx]
    show_churned = st.toggle("Show churned accounts")

# ── Score ───────────────────────────────────────────────────────────────────
result = score(customers, usage, tickets, as_of, include_churned=show_churned)

# ── Header metrics ──────────────────────────────────────────────────────────
high_arr = result[result["tier"] == "High"]["arr_usd"].sum()
high_n = len(result[result["tier"] == "High"])
dormant_arr = result[result["tier"] == "Dormant (verify status)"]["arr_usd"].sum()
watch_n = len(result[result["tier"] == "Watch"])

c1, c2, c3, c4 = st.columns(4)
c1.metric("ARR in High", f"${high_arr:,}")
c2.metric("High accounts", high_n)
c3.metric("ARR in Dormant", f"${dormant_arr:,}")
c4.metric("Watch accounts", watch_n)

# ── Risk table ──────────────────────────────────────────────────────────────
st.subheader("Risk list")

def color_tier(val):
    colors = {
        "High": "background-color: #ffcccc",
        "Watch": "background-color: #fff3cd",
        "Dormant (verify status)": "background-color: #e0e0e0",
    }
    return colors.get(val, "")

display = result[["account_name", "tier", "csm", "arr_usd", "days_to_renewal", "drop_pct", "reason"]].copy()
display["drop_pct"] = (display["drop_pct"] * 100).round(0).astype(int).astype(str) + "%"
display["arr_usd"] = display["arr_usd"].apply(lambda x: f"${x:,}")
display.columns = ["Account", "Tier", "CSM", "ARR", "Renews (d)", "Drop", "Reason"]

styled = display.style.applymap(color_tier, subset=["Tier"])
st.dataframe(styled, hide_index=True, use_container_width=True, height=500,
             column_config={"Reason": st.column_config.TextColumn(width="large")})

# ── Account detail ──────────────────────────────────────────────────────────
st.subheader("Account detail")
names = result["account_name"].tolist()
if names:
    selected = st.selectbox("Select an account to see usage chart", names)
    row = result[result["account_name"] == selected].iloc[0]
    aid = row["account_id"]

    acct_usage = usage[usage["account_id"] == aid].copy()
    acct_usage["active_users"] = acct_usage["active_users"].astype(int)
    acct_usage["week_start"] = pd.to_datetime(acct_usage["week_start"])
    acct_usage = acct_usage[acct_usage["week_start"].dt.date <= as_of].sort_values("week_start")

    baseline_val = row.get("baseline_au", 0)
    onset = row.get("onset_week")

    line_au = alt.Chart(acct_usage).mark_line(point=True, color="#1f77b4").encode(
        x=alt.X("week_start:T", title=None),
        y=alt.Y("active_users:Q", title="Active Users"),
        tooltip=["week_start", "active_users", "reports_run"],
    )
    bl = alt.Chart(pd.DataFrame({"y": [baseline_val]})).mark_rule(
        strokeDash=[4, 4], color="gray"
    ).encode(y="y")
    al = alt.Chart(pd.DataFrame({"x": [pd.Timestamp(as_of)]})).mark_rule(
        color="red", strokeWidth=1
    ).encode(x="x")

    chart = alt.layer(line_au, bl, al)
    if onset is not None and hasattr(onset, "timestamp"):
        onset_ts = pd.Timestamp(onset)
        onset_data = acct_usage[acct_usage["week_start"] == onset_ts]
        if len(onset_data) > 0:
            onset_marker = alt.Chart(onset_data).mark_point(
                color="orange", size=120, shape="diamond"
            ).encode(x="week_start:T", y="active_users:Q")
            chart += onset_marker

    chart = chart.properties(height=300)
    st.altair_chart(chart, use_container_width=True)
    st.caption(row["reason"])

# ── Footer ──────────────────────────────────────────────────────────────────
st.divider()
st.caption("Correlation, not causation. Usage drops are signals — CSMs decide what to do.")
