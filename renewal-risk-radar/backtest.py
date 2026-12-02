"""Replay score() week by week to validate lead time, false alarms, workload."""
import pandas as pd
from datetime import date, timedelta
from score import load_data, score, BASELINE_WEEKS


def get_weeks(usage: pd.DataFrame) -> list:
    """Get sorted unique week_start dates from usage data."""
    weeks = sorted(usage["week_start"].dt.date.unique())
    return weeks


def run_backtest(data_dir: str = "data"):
    """Run score() for every week from week 10 to the end. Save results."""
    customers, usage, tickets = load_data(data_dir)
    weeks = get_weeks(usage)

    # Start from week 10 (BASELINE_WEEKS + 2 weeks for rolling)
    start_idx = BASELINE_WEEKS + 2  # need 10+ weeks of data
    if start_idx >= len(weeks):
        start_idx = len(weeks) - 1

    all_results = []
    for i in range(start_idx, len(weeks)):
        as_of = weeks[i]
        try:
            r = score(customers, usage, tickets, as_of, include_churned=True)
            r["as_of"] = as_of
            all_results.append(r)
        except Exception as e:
            print(f"Error at {as_of}: {e}")

    if not all_results:
        print("No results generated")
        return

    combined = pd.concat(all_results, ignore_index=True)
    combined.to_csv("backtest_results.csv", index=False)

    # ── Lead time per churned account ────────────────────────────────────────
    churned_ids = set(customers[customers["status"] == "churned"]["account_id"])
    churned_customers = customers[customers["status"] == "churned"].set_index("account_id")

    print("## Lead time (churned accounts)")
    print("| Account | First Watch/High | First High | Weeks before renewal | Weeks before last usage |")
    print("|---------|-----------------|------------|---------------------|------------------------|")

    lead_times = []
    for aid in sorted(churned_ids):
        acct_rows = combined[combined["account_id"] == aid].sort_values("as_of")
        if len(acct_rows) == 0:
            continue

        flagged = acct_rows[acct_rows["tier"].isin(["Watch", "High"])]
        first_watchhigh = flagged["as_of"].min() if len(flagged) > 0 else None
        first_high = flagged[flagged["tier"] == "High"]["as_of"].min() if len(flagged[flagged["tier"] == "High"]) > 0 else None

        cust = churned_customers.loc[aid]
        renewal = cust["renewal_date"].date()
        wks_before = None
        wks_last = None

        if first_watchhigh:
            wks_before = (renewal - first_watchhigh).days / 7

        # Last usage week
        acct_usage = usage[usage["account_id"] == aid]
        if len(acct_usage) > 0:
            last_usage = acct_usage["week_start"].max().date()
            if first_watchhigh:
                wks_last = (last_usage - first_watchhigh).days / 7

        fwh_str = str(first_watchhigh) if first_watchhigh else "Never"
        fh_str = str(first_high) if first_high else "-"
        wb_str = f"{wks_before:.0f}" if wks_before is not None else "-"
        wl_str = f"{wks_last:.0f}" if wks_last is not None else "-"

        print(f"| {aid} | {fwh_str} | {fh_str} | {wb_str} | {wl_str} |")

        if first_watchhigh and wks_before:
            lead_times.append({"id": aid, "weeks_before_renewal": wks_before, "first_high": fh_str})

    # Pass criteria
    good = [lt for lt in lead_times if lt["weeks_before_renewal"] >= 4]
    print(f"\n**Pass:** {len(good)}/{len(lead_times)} flagged >= 4 weeks before renewal")

    # ── False alarms ──────────────────────────────────────────────────────────
    non_churned = combined[~combined["account_id"].isin(churned_ids)]
    false_high = non_churned[non_churned["tier"] == "High"]
    summer_ids = {"ACC-325", "ACC-346", "ACC-360"}
    summer_false = false_high[false_high["account_id"].isin(summer_ids)]
    print(f"\n**False alarms (non-churned, ever High):** {false_high['account_id'].nunique()} accounts")
    print(f"Summer dip accounts reaching High: {summer_false['account_id'].nunique()} (expected 0)")

    # ── Workload ──────────────────────────────────────────────────────────────
    high_only = combined[combined["tier"] == "High"]
    csm_workload = high_only.groupby(["as_of", "csm"]).size().reset_index(name="count")
    if len(csm_workload) > 0:
        max_per_csm = csm_workload.groupby("csm")["count"].max()
        median_per_csm = csm_workload.groupby("csm")["count"].median()
        print(f"\n**CSM workload (High accounts):**")
        for csm in max_per_csm.index:
            print(f"  {csm}: max {max_per_csm[csm]}, median {median_per_csm[csm]:.1f}")

    return combined


if __name__ == "__main__":
    run_backtest()
