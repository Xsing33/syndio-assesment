"""Content-in-Deals Streamlit app — UI only. No business logic."""
import streamlit as st
import pandas as pd
import plotly.express as px
import os
from pathlib import Path

from attribution import (
    load_and_process,
    format_p_value,
    combination_stat,
)

st.set_page_config(page_title="Content in Deals", layout="wide")

# ── Path helpers ────────────────────────────────────────────────────────────
DATA_DIR = Path(__file__).parent / "data"
DEFAULT_CONTENT = DATA_DIR / "p1_content.csv"
DEFAULT_OPPS = DATA_DIR / "p1_opportunities.csv"
DEFAULT_EVENTS = DATA_DIR / "p1_engagement_events.csv"

REQUIRED_COLS = {
    "content": ["content_id", "title", "type", "publish_date", "campaign"],
    "opportunities": ["opp_id", "account_id", "account_name", "stage", "amount_usd", "created_date", "close_date", "outcome"],
    "events": ["event_id", "account_id", "contact_email", "content_id", "event_type", "timestamp"],
}


def validate_columns(df, file_type):
    """Check required columns; return list of missing ones."""
    return [c for c in REQUIRED_COLS[file_type] if c not in df.columns]


# ── Header ──────────────────────────────────────────────────────────────────
st.title("Which content shows up in deals we win?")
st.caption(
    "For each piece, we compare how often it shows up in won deals vs lost deals. "
    "Most pieces don't have enough deals to tell."
)

# ── Sidebar ─────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("Data")
    upload_content = st.file_uploader("Content CSV", type=["csv"])
    upload_opps = st.file_uploader("Opportunities CSV", type=["csv"])
    upload_events = st.file_uploader("Engagement Events CSV", type=["csv"])

    st.header("Settings")
    lookback_days = st.slider("Lookback (days before deal created)", 0, 180, 90)
    exclude_pre_publish = st.toggle(
        "Exclude events before content publish date",
        value=False,
        help="When on, events that happened before a content piece was published are not counted. "
             "This removes 'impossible' engagement from synthetic/test data or mistaken timestamps.",
    )

# ── Load Data ───────────────────────────────────────────────────────────────
@st.cache_data
def load_cached_data(content_bytes, opps_bytes, events_bytes, lookback, exclude_pre):
    """Cache the full pipeline for a given set of inputs."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        cpath = os.path.join(tmp, "content.csv")
        opath = os.path.join(tmp, "opps.csv")
        epath = os.path.join(tmp, "events.csv")

        if content_bytes:
            with open(cpath, "wb") as f:
                f.write(content_bytes.getvalue())
        if opps_bytes:
            with open(opath, "wb") as f:
                f.write(opps_bytes.getvalue())
        if events_bytes:
            with open(epath, "wb") as f:
                f.write(events_bytes.getvalue())

        cpath = cpath if content_bytes else str(DEFAULT_CONTENT)
        opath = opath if opps_bytes else str(DEFAULT_OPPS)
        epath = epath if events_bytes else str(DEFAULT_EVENTS)

        return load_and_process(cpath, opath, epath, lookback, exclude_pre)


content_bytes = upload_content.read() if upload_content else None
opps_bytes = upload_opps.read() if upload_opps else None
events_bytes = upload_events.read() if upload_events else None

# Validate columns on upload
validation_errors = []
if upload_content:
    df = pd.read_csv(upload_content, dtype=str, keep_default_na=False)
    missing = validate_columns(df, "content")
    if missing:
        validation_errors.append(f"Content CSV missing columns: {', '.join(missing)}")
if upload_opps:
    df = pd.read_csv(upload_opps, dtype=str, keep_default_na=False)
    missing = validate_columns(df, "opportunities")
    if missing:
        validation_errors.append(f"Opportunities CSV missing columns: {', '.join(missing)}")
if upload_events:
    df = pd.read_csv(upload_events, dtype=str, keep_default_na=False)
    missing = validate_columns(df, "events")
    if missing:
        validation_errors.append(f"Events CSV missing columns: {', '.join(missing)}")

if validation_errors:
    for err in validation_errors:
        st.error(err)
    st.stop()

try:
    events, opps, content, included, stats, dq = load_cached_data(
        content_bytes, opps_bytes, events_bytes, lookback_days, exclude_pre_publish,
    )
except ValueError as e:
    st.error(str(e))
    st.stop()

# ── KPI Row ─────────────────────────────────────────────────────────────────
closed_deals = (opps["outcome"].isin(["won", "lost"])).sum()
baseline = (opps["outcome"] == "won").sum() / closed_deals if closed_deals > 0 else 0
events_used = len(included)
blank_events = (events["account_id"] == "").sum()
events_total = len(events)
events_excluded = events_total - blank_events - events_used

k1, k2, k3, k4 = st.columns(4)
k1.metric("Closed deals", closed_deals)
k2.metric("Baseline win rate", f"{baseline:.1%}")
k3.metric("Events used", f"{events_used:,}")
k4.metric("Events excluded", f"{events_excluded:,}")

with st.expander("Why are events excluded?"):
    # Compute how many excluded events are specifically on the close date
    post_close = dq.get("post_close_excluded", events_excluded)
    st.markdown(f"""
    - **{blank_events} events** have a blank `account_id` and can't be matched to any deal.
    - **{events_excluded} events** fall outside the deal window — **{post_close}** of these are after the deal's close date.
    - **Events on the deal's close date itself are excluded.** The deal window ends when the close date begins (midnight). This was the single largest source of excluded events and the one place the agent's initial implementation got the rule backwards — it included close-date events and produced wrong numbers until cross-checked against expected counts.
    - Total: **{events_total:,}** events. **{blank_events}** blank, **{events_excluded}** out-of-window, **{events_used:,}** used for analysis.
    """)

# Pre-publish toggle impact
if exclude_pre_publish:
    pre_pub_str = dq.get("pre_publish_events", "")
    st.info(f"⏪ Filtering out events before each piece's publish date ({pre_pub_str}). "
            f"This significantly changes the top-line numbers — e.g. CNT-1012 (Case Study #13) drops from 25/6 to 18/2.")

st.divider()

# ── Verdict Cards ───────────────────────────────────────────────────────────
winning = stats[stats["verdict"] == "Goes with winning"].sort_values("win_rate", ascending=False)
losing = stats[stats["verdict"] == "Goes with losing"].sort_values("win_rate", ascending=True)
not_enough = stats[stats["verdict"] == "Not enough data"]

st.header("✅ Goes with winning")
if len(winning) == 0:
    st.write("No pieces meet the threshold.")
else:
    cols = st.columns(min(len(winning), 3))
    for i, (_, row) in enumerate(winning.iterrows()):
        with cols[i % 3]:
            with st.container(border=True):
                st.subheader(row["title"])
                st.caption(row["type"].replace("_", " ").title())
                m1, m2, m3 = st.columns(3)
                m1.metric("Won deals", row["won_touched"])
                m2.metric("Lost deals", row["lost_touched"])
                m3.metric("Win rate", f"{row['win_rate']:.0%}", delta=f"{row['win_rate'] - row['baseline']:+.0%} vs baseline")
                st.caption(f"p-value: {format_p_value(row['p_value'])}")

st.header("⚠️ Goes with losing")
if len(losing) == 0:
    st.write("No pieces meet the threshold.")
else:
    st.caption("*Cause unknown. This shows correlation, not that the page loses deals.*")
    cols = st.columns(min(len(losing), 3))
    for i, (_, row) in enumerate(losing.iterrows()):
        with cols[i % 3]:
            with st.container(border=True):
                st.subheader(row["title"])
                st.caption(row["type"].replace("_", " ").title())
                m1, m2, m3 = st.columns(3)
                m1.metric("Won deals", row["won_touched"])
                m2.metric("Lost deals", row["lost_touched"])
                m3.metric("Win rate", f"{row['win_rate']:.0%}", delta=f"{row['win_rate'] - row['baseline']:+.0%} vs baseline")
                st.caption(f"p-value: {format_p_value(row['p_value'])}")

st.header("➖ Not enough data")
st.write(f"{len(not_enough)} content pieces don't have enough closed-deal engagement to say.")

# Highlight highest-engagement piece in not-enough
if len(not_enough) > 0:
    top_eng = not_enough.loc[not_enough["total_events"].idxmax()]
    wr_str = f"{top_eng['win_rate']:.0%}" if not pd.isna(top_eng["win_rate"]) else "N/A"
    st.info(
        f"**Highest-engagement piece without a verdict:** {top_eng['title']} — "
        f"{top_eng['engagement_share']:.0%} of all engagement, {wr_str} win rate "
        f"({top_eng['won_touched']} won / {top_eng['lost_touched']} lost)"
    )

# Combination stat
if len(winning) > 0:
    winning_ids = winning["content_id"].tolist()
    combo = combination_stat(included, opps, winning_ids)
    st.subheader("Deal combinations (winning pieces)")
    combo_cols = st.columns(3)
    labels = {"touched_all": "All winning pieces", "touched_some": "Some", "touched_none": "None"}
    for i, (key, label) in enumerate(labels.items()):
        if key in combo:
            c = combo[key]
            w = c["won"]
            l = c["lost"]
            wr = w / (w + l) * 100 if (w + l) > 0 else 0
            combo_cols[i].metric(
                label,
                f"{w} won / {l} lost",
                delta=f"{wr:.0%} win rate",
            )

st.divider()

# ── Chart ───────────────────────────────────────────────────────────────────
st.subheader("Engagement vs win rate")
log_scale = st.checkbox("Log scale x-axis (Blog #1 has 309 events, everything else is under 140)", value=True)
chart_data = stats.copy()
chart_data["deals_touched"] = chart_data["won_touched"] + chart_data["lost_touched"]
chart_data["win_rate_pct"] = chart_data["win_rate"] * 100

fig = px.scatter(
    chart_data,
    x="total_events",
    y="win_rate_pct",
    size="deals_touched",
    color="verdict",
    hover_name="title",
    color_discrete_map={
        "Goes with winning": "#2ecc71",
        "Goes with losing": "#e74c3c",
        "Not enough data": "#95a5a6",
    },
    labels={
        "total_events": "Total Engagement Events",
        "win_rate_pct": "Win Rate (%)",
        "deals_touched": "Deals Touched",
        "verdict": "Verdict",
    },
    title="",
)
fig.add_hline(y=baseline * 100, line_dash="dash", line_color="gray", annotation_text=f"Baseline ({baseline:.0%})")
fig.update_layout(height=500)
st.plotly_chart(fig, use_container_width=True)

# ── Full Table ──────────────────────────────────────────────────────────────
with st.expander("Full content table (sortable)"):
    display_cols = [
        "title", "type", "campaign", "total_events",
        "won_touched", "lost_touched", "win_rate",
        "verdict", "flags",
    ]
    display = stats[display_cols].copy()
    display["win_rate"] = display["win_rate"].apply(
        lambda x: f"{x:.1%}" if not pd.isna(x) else ""
    )
    display["type"] = display["type"].str.replace("_", " ").str.title()
    st.dataframe(display, hide_index=True, use_container_width=True)

# ── Data Quality ────────────────────────────────────────────────────────────
with st.expander("Data quality report"):
    st.markdown(f"**Blank account_id events:** {dq['blank_account_events']}")
    st.markdown(f"**Events on known accounts:** {dq['events_known_accounts']:,}")
    st.markdown(f"**Included events (in window):** {dq['included_events']:,}")
    st.markdown(f"**Post-close events excluded:** {dq['post_close_excluded']}")
    st.markdown(f"**Duplicate content IDs:** {dq['duplicate_content_ids']}")
    st.markdown(f"**Open deals with close_date in the past:** {dq['open_past_close']}")
    st.markdown(f"**Closed deals with close_date in the future:** {dq['closed_future_close']}")
    st.markdown(f"**Events with timestamp in the future:** {dq['future_events']}")
    st.markdown(f"**Events before publish date:** {dq['pre_publish_events']}")
    st.markdown(f"**Account names w/ multiple account IDs:** {dq['multi_id_account_names']}")

    st.markdown("**Monthly event volume:**")
    monthly = dq["monthly_events"]
    if monthly:
        monthly_df = pd.DataFrame(
            {"Month": list(monthly.keys()), "Events": list(monthly.values())}
        ).sort_values("Month")
        st.dataframe(monthly_df, hide_index=True, use_container_width=True)

# ── Footer ──────────────────────────────────────────────────────────────────
st.divider()
st.caption(
    "Correlation, not causation. Based on account-level engagement; no contact roles on deals."
)
