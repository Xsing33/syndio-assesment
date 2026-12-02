"""Test scoring logic against expected tiers from the build spec."""
import pytest
from datetime import date
from score import *


@pytest.fixture
def loaded():
    return load_data("data")


class TestAsOf20261005:
    """as_of = 2026-10-05 expectations."""

    @pytest.fixture
    def result(self, loaded):
        customers, usage, tickets = loaded
        return score(customers, usage, tickets, date(2026, 10, 5))

    def test_high_accounts(self, result):
        high = set(result[result["tier"] == "High"]["account_id"])
        assert "ACC-341" in high
        assert "ACC-316" in high
        assert "ACC-372" in high

    def test_dormant_accounts(self, result):
        dormant = set(result[result["tier"] == "Dormant (verify status)"]["account_id"])
        for aid in ["ACC-305", "ACC-313", "ACC-321", "ACC-364", "ACC-375", "ACC-378", "ACC-379"]:
            assert aid in dormant, f"{aid} not Dormant"

    def test_healthy_high_ticket(self, result):
        """Accounts with 13-17 tickets each and flat usage should be Healthy."""
        for aid in ["ACC-351", "ACC-361", "ACC-373", "ACC-376", "ACC-317"]:
            row = result[result["account_id"] == aid]
            assert len(row) == 1, f"{aid} not found"
            assert row.iloc[0]["tier"] == "Healthy", f"{aid}: {row.iloc[0]['tier']}"

    def test_summer_dip_recovered(self, result):
        """Summer dip accounts that recovered should be Healthy."""
        for aid in ["ACC-325", "ACC-346", "ACC-360"]:
            row = result[result["account_id"] == aid]
            assert len(row) == 1, f"{aid} not found"
            assert row.iloc[0]["tier"] == "Healthy", f"{aid}: {row.iloc[0]['tier']}"

    def test_no_churned_in_output(self, result):
        churned = result[result["status"] == "churned"]
        assert len(churned) == 0


class TestAsOf20260706:
    """as_of = 2026-07-06 expectations."""

    @pytest.fixture
    def result(self, loaded):
        customers, usage, tickets = loaded
        return score(customers, usage, tickets, date(2026, 7, 6), include_churned=True)

    def test_summer_dip_watch(self, result):
        for aid in ["ACC-325", "ACC-346", "ACC-360"]:
            row = result[result["account_id"] == aid]
            assert row.iloc[0]["tier"] == "Watch", f"{aid}: {row.iloc[0]['tier']}"

    def test_acc311_high(self, result):
        row = result[result["account_id"] == "ACC-311"]
        assert row.iloc[0]["tier"] == "High"

    def test_acc363_watch(self, result):
        row = result[result["account_id"] == "ACC-363"]
        assert row.iloc[0]["tier"] == "Watch"


class TestEdgeCases:
    """Synthetic edge case tests."""

    def test_insufficient_data(self):
        """Accounts with < 10 observed weeks get Insufficient data."""
        customers_df = pd.DataFrame({
            "account_id": ["ACC-999"],
            "account_name": ["Test"],
            "arr_usd": ["10000"],
            "renewal_date": ["2026-12-01"],
            "csm": ["CSM"],
            "segment": ["SMB"],
            "status": ["active"],
            "notes": [""],
        })
        # Only 5 weeks
        usage_df = pd.DataFrame({
            "account_id": ["ACC-999"] * 5,
            "week_start": pd.date_range("2026-01-05", periods=5, freq="W-MON"),
            "active_users": ["10"] * 5,
            "logins": ["30"] * 5,
            "reports_run": ["25"] * 5,
        })
        tickets_df = pd.DataFrame(columns=["ticket_id", "account_id", "opened_date", "closed_date", "priority", "category"])

        result = score(customers_df, usage_df, tickets_df, date(2026, 3, 1))
        assert len(result) == 1
        assert result.iloc[0]["tier"] == "Insufficient data"

    def test_open_data_export(self):
        """Open data-export ticket flags the account."""
        from score import open_data_export_tickets
        tickets_df = pd.DataFrame({
            "ticket_id": ["TKT-001"],
            "account_id": ["ACC-001"],
            "opened_date": pd.to_datetime(["2026-06-30"]),
            "closed_date": pd.to_datetime([None]),
            "priority": ["P3"],
            "category": ["data-export"],
        })
        result = open_data_export_tickets(tickets_df, "ACC-001", date(2026, 7, 6))
        assert result is True

    def test_closed_export_not_counted(self):
        """Closed data-export ticket doesn't count."""
        from score import open_data_export_tickets
        tickets_df = pd.DataFrame({
            "ticket_id": ["TKT-001"],
            "account_id": ["ACC-001"],
            "opened_date": pd.to_datetime(["2026-06-01"]),
            "closed_date": pd.to_datetime(["2026-06-30"]),
            "priority": ["P3"],
            "category": ["data-export"],
        })
        result = open_data_export_tickets(tickets_df, "ACC-001", date(2026, 7, 6))
        assert result is False
