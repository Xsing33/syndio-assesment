"""Tests for ui_helpers.py."""
import pytest
from datetime import date
from score import load_data, score
from ui_helpers import build_options


class TestAccountOptions:
    @pytest.fixture
    def options(self):
        """Load data and build options at as_of=2026-10-05."""
        customers, usage, tickets = load_data("data")
        result = score(customers, usage, tickets, date(2026, 10, 5))
        churned_ids = set(customers[customers["status"] == "churned"]["account_id"])
        return build_options(result, churned_ids), result

    def test_72_unique_options(self, options):
        """At as_of 2026-10-05, 72 named accounts (active only)."""
        opts, _ = options
        ids = [opt[0] for opt in opts]
        assert len(ids) == 72, f"Expected 72, got {len(ids)}"
        assert len(set(ids)) == len(ids), "Duplicate IDs in options"

    def test_includes_acc316_and_acc376(self, options):
        """Both ACC-316 and ACC-376 appear despite sharing name Kestrel Mobility."""
        opts, _ = options
        ids = [opt[0] for opt in opts]
        assert "ACC-316" in ids, "ACC-316 Kestrel Mobility missing"
        assert "ACC-376" in ids, "ACC-376 Kestrel Mobility missing"

    def test_high_accounts_first(self, options):
        """High-tier accounts appear first in the options."""
        opts, result = options
        first_id = opts[0][0]
        first_tier = result[result["account_id"] == first_id].iloc[0]["tier"]
        assert first_tier == "High", f"First option {first_id} is {first_tier}, expected High"

    def test_skips_blank_names(self):
        """Accounts with blank names (Insufficient data) are excluded."""
        customers, usage, tickets = load_data("data")
        result = score(customers, usage, tickets, date(2026, 2, 2))
        churned_ids = set(customers[customers["status"] == "churned"]["account_id"])
        options = build_options(result, churned_ids)
        labels = [opt[1] for opt in options]
        for label in labels:
            assert label != " ()", f"Blank-name account slipped through: {label}"