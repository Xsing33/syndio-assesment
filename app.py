"""Renewal Risk Radar — Streamlit app."""
import streamlit as st
import pandas as pd
import altair as alt
from datetime import date, timedelta
from score import load_data, score

st.set_page_config(page_title="Renewal Risk Radar", layout="wide")

# ── Load (cached) ────────────────────────────────────────────────────────────
@st.cache_data
def load():
    return load_data("data")

customers, usage, tickets = load()
weeks = sorted(usage["week_start"].dt.date.unique())
week_labels = {i: w.strftime("%b %d, %Y") for i, w in enumerate(weeks)}
churned_ids = set(customers[customers["status"] == "churned"]["account_id"])

# ── Sidebar ─────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("As-of week")
    as_of_idx = st.select_slider(
        "Slide to replay history",
        options=list(range(len(weeks))),
        value=len(weeks) - 1,
        format_func=lambda i: week_labels[i],
    )
    as_of = weeks[as_of_idx]

    st.header("Filters")
    all_csms = sorted(customers["csm"].unique())
    selected_csms = st.multiselect("CSM", options=all_csms, default=all_csms)

    tier_options = ["High", "Watch", "Dormant (verify status)", "Healthy", "Insufficient data"]
    selected_tiers = st.multiselect("Tier", options=tier_options, default=["High", "Watch", "Dormant (verify status)"])

    show_churned = st.toggle("Show churned accounts")

# ── Score ───────────────────────────────────────────────────────────────────
result = score(customers, usage, tickets, as_of, include_churned=show_churned)

# Apply filters
if selected_csms:
    result = result[result["csm"].isin(selected_csms)]
if selected_tiers:
    result = result[result["tier"].isin(selected_tiers)]

# ── Header metrics (book-wide, unfiltered) ──────────────────────────────────
all_result = score(customers, usage, tickets, as_of, include_churned=show_churned)
high_arr = all_result[all_result["tier"] == "High"]["arr_usd"].sum()
high_n = len(all_result[all_result["tier"] == "High"])
dormant_arr = all_result[all_result["tier"] == "Dormant (verify status)"]["arr_usd"].sum()
watch_n = len(all_result[all_result["tier"] == "Watch"])

c1, c2, c3, c4 = st.columns(4)
c1.metric("ARR in High (book-wide)", f"${high_arr:,}")
c2.metric("High accounts (book-wide)", high_n)
c3.metric("ARR in Dormant (book-wide)", f"${dormant_arr:,}")
c4.metric("Watch accounts (book-wide)", watch_n)

# ── Risk table ──────────────────────────────────────────────────────────────
st.subheader("Risk list")

display = result[["account_name", "account_id", "tier", "csm", "arr_usd", "days_to_renewal", "drop_pct", "reason"]].copy()
display["drop_pct"] = (display["drop_pct"] * 100).round(0).astype(int).astype(str) + "%"
display["arr_usd"] = display["arr_usd"].apply(lambda x: f"${x:,}")
display.columns = ["Account", "ID", "Tier", "CSM", "ARR", "Renews (d)", "Drop", "Reason"]

st.dataframe(display, hide_index=True, use_container_width=True, height=500,
             column_config={"Reason": st.column_config.TextColumn(width="large")})

# ── Account detail ──────────────────────────────────────────────────────────
st.subheader("Account detail")

def build_options(scored, churned):
    """Return (id, label) list keyed on account_id, ordered by tier then priority."""
    options = []
    for _, row in scored.iterrows():
        if row.get("tier") == "Insufficient data":
            continue
        if row.get("account_name") == "":
            continue
        prefix = "⚫ " if row["account_id"] in churned else ""
        label = f"{prefix}{row['account_name']} ({row['account_id']})"
        options.append((row["account_id"], label))
    return options

options = build_options(result, churned_ids)
if options:
    selected_aid = st.selectbox(
        "Select an account to see usage chart",
        options=[opt[0] for opt in options],
        format_func=lambda aid: next(lbl for oid, lbl in options if oid == aid),
    )
    row = result[result["account_id"] == selected_aid].iloc[0]

    acct_usage = usage[usage["account_id"] == selected_aid].copy()
    acct_usage["active_users"] = acct_usage["active_users"].astype(int)
    acct_usage["week_start"] = pd.to_datetime(acct_usage["week_start"])
    acct_usage = acct_usage[acct_usage["week_start"].dt.date <= as_of].sort_values("week_start")

    # Reindex to all Mondays from first to last observed week (Fix 7: breaks for gaps)
    if len(acct_usage) > 1:
        first_week = acct_usage["week_start"].min()
        last_week = acct_usage["week_start"].max()
        all_mondays = pd.date_range(first_week, last_week, freq="W-MON")
        acct_usage = acct_usage.set_index("week_start").reindex(all_mondays).reset_index()
        acct_usage = acct_usage.rename(columns={"index": "week_start"})
        # active_users will be NaN for missing weeks; Altair breaks the line

    baseline_val = float(row.get("baseline_au", 0))
    onset = row.get("onset_week")

    line_au = alt.Chart(acct_usage).mark_line(point=True, color="#1f77b4").encode(
        x=alt.X("week_start:T", title=None),
        y=alt.Y("active_users:Q", title="Active Users"),
        tooltip=["week_start", "active_users", "reports_run"],
    )
    # Baseline dashed line
    bl = alt.Chart(pd.DataFrame({"y": [baseline_val]})).mark_rule(
        strokeDash=[4, 4], color="gray"
    ).encode(y="y")
    # As-of red line
    al = alt.Chart(pd.DataFrame({"x": [pd.Timestamp(as_of)]})).mark_rule(
        color="red", strokeWidth=1
    ).encode(x="x")

    chart = alt.layer(line_au, bl, al)

    # Onset marker (orange diamond)
    if onset is not None and pd.notna(onset):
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
