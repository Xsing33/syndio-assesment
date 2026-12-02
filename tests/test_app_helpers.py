"""Tests for app helper functions."""
import pytest
from datetime import date
from score import load_data, score


def build_account_options(result, churned_ids):
    """Return (id, label) list for an account selectbox.
    
    Labels are 'Account Name (ACC-XXX)', ordered by tier then priority.
    Churned accounts have prefix '⚫ ' when shown.
    """
    options = []
    for _, row in result.iterrows():
        if row.get("tier") == "Insufficient data":
            continue
        prefix = "⚫ " if row.get("account_id") in churned_ids else ""
        label = f"{prefix}{row['account_name']} ({row['account_id']})"
        options.append((row["account_id"], label))
    return options


class TestAccountOptions:
    def test_72_unique_options(self):
        """At as_of 2026-10-05, 72 named accounts (active only)."""
        customers, usage, tickets = load_data("data")
        result = score(customers, usage, tickets, date(2026, 10, 5))
        churned_ids = set(customers[customers["status"] == "churned"]["account_id"])
        options = build_account_options(result, churned_ids)
        ids = [opt[0] for opt in options]
        assert len(ids) == 72, f"Expected 72, got {len(ids)}"
        assert len(set(ids)) == len(ids), "Duplicate IDs in options"

    def test_includes_acc316_and_acc376(self):
        """Both ACC-316 and ACC-376 appear despite sharing name Kestrel Mobility."""
        customers, usage, tickets = load_data("data")
        result = score(customers, usage, tickets, date(2026, 10, 5))
        churned_ids = set(customers[customers["status"] == "churned"]["account_id"])
        options = build_account_options(result, churned_ids)
        ids = [opt[0] for opt in options]
        assert "ACC-316" in ids, "ACC-316 Kestrel Mobility missing"
        assert "ACC-376" in ids, "ACC-376 Kestrel Mobility missing"

    def test_high_accounts_first(self):
        """High-tier accounts appear first in the options."""
        customers, usage, tickets = load_data("data")
        result = score(customers, usage, tickets, date(2026, 10, 5))
        churned_ids = set(customers[customers["status"] == "churned"]["account_id"])
        options = build_account_options(result, churned_ids)
        first_id = options[0][0]
        # First option should be a High-tier account
        first_tier = result[result["account_id"] == first_id].iloc[0]["tier"]
        assert first_tier == "High", f"First option {first_id} is {first_tier}, expected High"
