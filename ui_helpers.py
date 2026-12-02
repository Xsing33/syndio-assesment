"""UI helper functions shared between app.py and tests."""
import pandas as pd


def build_options(scored: pd.DataFrame, churned_ids: set) -> list:
    """Return (id, label) list for an account selectbox.

    Labels are 'Account Name (ACC-XXX)', ordered by tier then priority.
    Churned accounts have prefix '⚫ '. Insufficient-data and blank-name
    accounts are excluded.
    """
    options = []
    for _, row in scored.iterrows():
        if row.get("tier") == "Insufficient data":
            continue
        if row.get("account_name") == "":
            continue
        prefix = "⚫ " if row["account_id"] in churned_ids else ""
        label = f"{prefix}{row['account_name']} ({row['account_id']})"
        options.append((row["account_id"], label))
    return options