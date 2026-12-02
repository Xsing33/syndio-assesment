"""Renewal Risk Radar — scoring logic. Pure functions, no Streamlit.

Thresholds as tunable constants (section 3 of spec).
"""

import pandas as pd
import numpy as np
from datetime import date, timedelta
from typing import Tuple, Optional, Dict

# ── Tunable thresholds ───────────────────────────────────────────────────────
BASELINE_WEEKS = 8       # first N observed weeks for baseline mean
RECENT_WEEKS = 2         # last N weeks for recent mean
DROP_THRESHOLD = 0.30    # drop_pct >= this triggers risk
COHORT_WINDOW = 1        # ±N weeks for cohort clustering
COHORT_SIZE = 5          # cohort_size >= this → Watch instead of High
DORMANT_WEEKS = 16       # weeks_declining >= this → Dormant
MIN_OBSERVED_WEEKS = 10  # fewer than this → Insufficient data


def load_data(data_dir: str = "data") -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load CSVs. Strip whitespace from names. Parse dates."""
    customers = pd.read_csv(f"{data_dir}/p2_customers.csv", dtype=str, keep_default_na=False)
    usage = pd.read_csv(f"{data_dir}/p2_usage_weekly.csv", dtype=str, keep_default_na=False)
    tickets = pd.read_csv(f"{data_dir}/p2_support_tickets.csv", dtype=str, keep_default_na=False)

    # Strip whitespace
    for col in customers.columns:
        if customers[col].dtype == object:
            customers[col] = customers[col].str.strip()
    for col in usage.columns:
        if usage[col].dtype == object:
            usage[col] = usage[col].str.strip()
    for col in tickets.columns:
        if tickets[col].dtype == object:
            tickets[col] = tickets[col].str.strip()

    # Parse dates
    customers["renewal_date"] = pd.to_datetime(customers["renewal_date"])
    usage["week_start"] = pd.to_datetime(usage["week_start"])
    tickets["opened_date"] = pd.to_datetime(tickets["opened_date"])
    tickets["closed_date"] = pd.to_datetime(tickets["closed_date"], errors="coerce")

    return customers, usage, tickets


def roll_renewal(renewal_date: pd.Timestamp, as_of: date) -> Tuple[pd.Timestamp, bool]:
    """If renewal_date < as_of, add 12 months until >= as_of.

    Returns (next_renewal, rolled).
    """
    rolled = False
    dt = renewal_date
    while dt.date() < as_of:
        # add 12 months (approximate — add 365 days for simplicity across years)
        dt = dt + pd.DateOffset(months=12)
        rolled = True
    return dt, rolled


def find_onset_and_weeks(
    weekly: pd.DataFrame, baseline_au: float, as_of: date,
) -> Tuple[Optional[pd.Timestamp], int]:
    """Find onset_week and weeks_declining for the current declining run.

    A "declining week" is one where the 2-week rolling mean of active_users
    is < 70% of baseline. The "current run" is the most recent contiguous
    block of declining weeks that's ongoing at as_of.

    Returns (onset_week, weeks_declining). onset_week is None if no decline.
    """
    df = weekly.sort_values("week_start").copy()
    # Only consider weeks on or before as_of
    df = df[df["week_start"].dt.date <= as_of]

    if len(df) < 2:
        return None, 0

    # 2-week rolling mean
    df["active_users"] = df["active_users"].astype(float)
    df["rolling_2w"] = df["active_users"].rolling(window=2, min_periods=2).mean()

    # Identify declining weeks
    threshold = baseline_au * (1 - DROP_THRESHOLD)  # 70% of baseline
    df["declining"] = df["rolling_2w"] < threshold

    if df["declining"].sum() == 0:
        return None, 0

    # Find the current run: scan backwards from the last week
    # Find the most recent contiguous block of declining weeks
    weeks_list = df[["week_start", "declining"]].values

    # Find the start of the current run (going backwards from the end)
    run_start_idx = None
    in_run = False
    for i in range(len(weeks_list) - 1, -1, -1):
        if weeks_list[i][1]:  # declining
            in_run = True
            run_start_idx = i
        elif in_run:
            # We found a non-declining week while in a run
            # The onset is the NEXT week (i+1) — the first declining week after this non-declining one
            run_start_idx = i + 1
            break
        else:
            # Not declining and not in a run — keep going
            pass

    if run_start_idx is None:
        return None, 0

    # If we reached the beginning and everything is declining
    # run_start_idx is already set to the first declining index from the backward scan
    # But need to handle the case where all weeks are declining — the onset is the first week
    if run_start_idx == 0 and weeks_list[0][1]:
        # All weeks declining — onset is the first week
        pass
    elif in_run and run_start_idx == 0 and not weeks_list[0][1]:
        # The first week is not declining but all after are — onset is week 1
        run_start_idx = 1

    onset_week = weeks_list[run_start_idx][0]
    weeks_declining = len(weeks_list) - run_start_idx

    return onset_week, weeks_declining


def compute_baseline(weekly: pd.DataFrame, as_of: date, metric: str = "active_users") -> float:
    """Mean of metric over the account's first BASELINE_WEEKS observed weeks ≤ as_of."""
    df = weekly.sort_values("week_start")
    df = df[df["week_start"].dt.date <= as_of]
    first_n = df.head(BASELINE_WEEKS)
    if len(first_n) == 0:
        return 0.0
    return first_n[metric].astype(float).mean()


def compute_recent(weekly: pd.DataFrame, as_of: date, metric: str = "active_users") -> float:
    """Mean of metric over the last RECENT_WEEKS observed weeks ≤ as_of."""
    df = weekly.sort_values("week_start")
    df = df[df["week_start"].dt.date <= as_of]
    last_n = df.tail(RECENT_WEEKS)
    if len(last_n) == 0:
        return 0.0
    return last_n[metric].astype(float).mean()


def compute_last_seen(weekly: pd.DataFrame, as_of: date) -> Optional[pd.Timestamp]:
    """Latest usage week ≤ as_of. Returns None if no data."""
    df = weekly.sort_values("week_start")
    df = df[df["week_start"].dt.date <= as_of]
    if len(df) == 0:
        return None
    return df["week_start"].max()


def open_data_export_tickets(tickets: pd.DataFrame, account_id: str, as_of: date) -> bool:
    """True if the account has a data-export ticket opened ≤ as_of and not closed by as_of."""
    acct_tickets = tickets[tickets["account_id"] == account_id]
    for _, t in acct_tickets.iterrows():
        if t["category"] != "data-export":
            continue
        if pd.isna(t["opened_date"]) or t["opened_date"].date() > as_of:
            continue
        # Check not closed (closed_date is NaT or > as_of)
        if pd.isna(t["closed_date"]) or t["closed_date"].date() > as_of:
            return True
    return False


def open_p1p2_count(tickets: pd.DataFrame, account_id: str, as_of: date) -> int:
    """Count of open P1/P2 tickets as of as_of."""
    acct_tickets = tickets[tickets["account_id"] == account_id]
    count = 0
    for _, t in acct_tickets.iterrows():
        if t["priority"] not in ("P1", "P2"):
            continue
        if pd.isna(t["opened_date"]) or t["opened_date"].date() > as_of:
            continue
        if pd.isna(t["closed_date"]) or t["closed_date"].date() > as_of:
            count += 1
    return count


def compute_cohort_size(
    all_onsets: Dict[str, Optional[pd.Timestamp]],
    account_id: str,
    onset_week: Optional[pd.Timestamp],
    active_account_ids: set,
) -> int:
    """Number of active accounts whose onset_week is within ±1 week of this account's."""
    if onset_week is None:
        return 0
    count = 0
    for aid, onset in all_onsets.items():
        if aid == account_id:
            continue
        if aid not in active_account_ids:
            continue
        if onset is None:
            continue
        delta = abs((onset - onset_week).days)
        if delta <= COHORT_WINDOW * 7:  # ±1 week
            count += 1
    return count


def score(
    customers: pd.DataFrame,
    usage: pd.DataFrame,
    tickets: pd.DataFrame,
    as_of: date,
    include_churned: bool = False,
) -> pd.DataFrame:
    """Score all active accounts as of `as_of`. One row per account.

    Uses only data on or before as_of.
    Excludes churned accounts unless include_churned=True.
    Requires ≥ MIN_OBSERVED_WEEKS; otherwise tier = "Insufficient data".
    """
    # Filter to active accounts
    if include_churned:
        eligible = customers.copy()
    else:
        eligible = customers[customers["status"] != "churned"].copy()

    # First pass: compute baseline and onset for all accounts
    account_data = {}
    active_ids = set(eligible["account_id"])
    # Cohort computation must exclude churned accounts, even when include_churned=True
    nonchurned_ids = set(customers[customers["status"] != "churned"]["account_id"])

    for _, row in eligible.iterrows():
        aid = row["account_id"]
        acct_usage = usage[usage["account_id"] == aid].sort_values("week_start")
        acct_usage = acct_usage[acct_usage["week_start"].dt.date <= as_of]

        n_weeks = len(acct_usage)
        if n_weeks < MIN_OBSERVED_WEEKS:
            account_data[aid] = {"tier": "Insufficient data", "n_weeks": n_weeks}
            continue

        baseline_au = compute_baseline(acct_usage, as_of, "active_users")
        baseline_reports = compute_baseline(acct_usage, as_of, "reports_run")
        recent_au = compute_recent(acct_usage, as_of, "active_users")
        recent_reports = compute_recent(acct_usage, as_of, "reports_run")

        drop_pct = 1 - recent_au / baseline_au if baseline_au > 0 else 0.0
        reports_drop_pct = 1 - recent_reports / baseline_reports if baseline_reports > 0 else 0.0

        onset_week, weeks_declining = find_onset_and_weeks(acct_usage, baseline_au, as_of)
        last_seen = compute_last_seen(acct_usage, as_of)
        usage_stopped = False
        if last_seen is not None:
            days_since = (as_of - last_seen.date()).days
            usage_stopped = days_since >= 21  # ≥3 weeks

        open_export = open_data_export_tickets(tickets, aid, as_of)
        open_p1p2 = open_p1p2_count(tickets, aid, as_of)

        # Roll renewal forward
        next_renewal, renewal_rolled = roll_renewal(row["renewal_date"], as_of)
        days_to_renewal = (next_renewal.date() - as_of).days

        account_data[aid] = {
            "account_name": row["account_name"],
            "account_id": aid,
            "arr_usd": int(row["arr_usd"]),
            "csm": row["csm"],
            "segment": row["segment"],
            "status": row["status"],
            "n_weeks": n_weeks,
            "baseline_au": round(baseline_au, 1),
            "recent_au": round(recent_au, 1),
            "drop_pct": round(drop_pct, 4),
            "onset_week": onset_week,
            "weeks_declining": weeks_declining,
            "reports_drop_pct": round(reports_drop_pct, 4),
            "open_export": open_export,
            "open_p1p2": open_p1p2,
            "last_seen": last_seen,
            "usage_stopped": usage_stopped,
            "next_renewal": next_renewal,
            "renewal_rolled": renewal_rolled,
            "days_to_renewal": days_to_renewal,
            # To be filled after cohort computation
            "cohort_size": 0,
            "tier": "",
        }

    # Second pass: compute cohort sizes
    all_onsets = {aid: d.get("onset_week") for aid, d in account_data.items()
                  if isinstance(d.get("onset_week"), pd.Timestamp)}
    for aid, d in account_data.items():
        if d.get("tier") == "Insufficient data":
            continue
        onset = d.get("onset_week")
        d["cohort_size"] = compute_cohort_size(all_onsets, aid, onset, nonchurned_ids)

    # Assign tiers
    for aid, d in account_data.items():
        if d.get("tier") == "Insufficient data":
            continue

        drop_pct = d["drop_pct"]
        weeks_declining = d["weeks_declining"]
        cohort_size = d["cohort_size"]
        open_export = d["open_export"]
        usage_stopped = d["usage_stopped"]

        # Checked in order:
        if drop_pct >= DROP_THRESHOLD and weeks_declining >= DORMANT_WEEKS:
            d["tier"] = "Dormant (verify status)"
        elif usage_stopped:
            d["tier"] = "High"
        elif drop_pct >= DROP_THRESHOLD and open_export:
            d["tier"] = "High"
        elif drop_pct >= DROP_THRESHOLD and cohort_size < COHORT_SIZE:
            d["tier"] = "High"
        elif drop_pct >= DROP_THRESHOLD and cohort_size >= COHORT_SIZE:
            d["tier"] = "Watch"
        else:
            d["tier"] = "Healthy"

    # Build DataFrame
    rows = []
    for aid, d in account_data.items():
        if d.get("tier") == "Insufficient data":
            rows.append({
                "account_id": aid,
                "account_name": "",
                "arr_usd": 0,
                "csm": "",
                "segment": "",
                "status": "",
                "tier": "Insufficient data",
                "drop_pct": 0.0,
                "weeks_declining": 0,
                "days_to_renewal": 0,
                "priority": 0,
                "reason": f"Fewer than {MIN_OBSERVED_WEEKS} observed weeks ({d['n_weeks']})",
            })
            continue

        # Priority: arr_usd * (2 if days_to_renewal <= 90 else 1)
        priority_mult = 2 if d["days_to_renewal"] <= 90 else 1
        priority = d["arr_usd"] * priority_mult

        # Build reason
        parts = []
        if d["drop_pct"] >= DROP_THRESHOLD and d["onset_week"] is not None:
            onset_str = d["onset_week"].strftime("%m/%d") if hasattr(d["onset_week"], "strftime") else str(d["onset_week"])
            parts.append(
                f"Active users down {d['drop_pct']:.0%} vs baseline since {onset_str}"
                f" (reports down {d['reports_drop_pct']:.0%})"
            )
        if d["open_export"]:
            parts.append("open data-export ticket")
        if d["renewal_rolled"]:
            parts.append("renewal date was stale, assumed +12 mo")
        if d["days_to_renewal"] > 0:
            parts.append(f"renews {d['next_renewal'].strftime('%m/%d')} ({d['days_to_renewal']} days)")

        if d["tier"] == "Watch":
            parts.append(f"dropped the same week as {d['cohort_size']} other accounts, check for seasonality")

        reason = " · ".join(parts) if parts else "No risk signals detected"

        rows.append({
            "account_id": aid,
            "account_name": d["account_name"],
            "arr_usd": d["arr_usd"],
            "csm": d["csm"],
            "segment": d["segment"],
            "status": d["status"],
            "tier": d["tier"],
            "drop_pct": d["drop_pct"],
            "weeks_declining": d["weeks_declining"],
            "days_to_renewal": d["days_to_renewal"],
            "priority": priority,
            "reason": reason,
            # Store for chart
            "baseline_au": d["baseline_au"],
            "recent_au": d["recent_au"],
            "onset_week": d["onset_week"],
            "cohort_size": d["cohort_size"],
            "open_export": d["open_export"],
            "open_p1p2": d["open_p1p2"],
            "usage_stopped": d["usage_stopped"],
            "reports_drop_pct": d["reports_drop_pct"],
            "last_seen": d["last_seen"],
            "next_renewal": d["next_renewal"],
            "renewal_rolled": d["renewal_rolled"],
            "n_weeks": d["n_weeks"],
        })

    df = pd.DataFrame(rows)

    # Sort: Insufficient data always at end, then by tier priority
    tier_order = {
        "High": 0,
        "Watch": 1,
        "Dormant (verify status)": 2,
        "Healthy": 3,
        "Insufficient data": 4,
    }
    df["tier_sort"] = df["tier"].map(tier_order)
    df = df.sort_values(["tier_sort", "priority"], ascending=[True, False])
    df = df.drop(columns=["tier_sort"])

    return df
