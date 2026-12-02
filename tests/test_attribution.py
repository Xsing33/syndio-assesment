"""Test attribution logic against expected numbers from build spec section 5."""
import pytest
import pandas as pd
import numpy as np
from io import StringIO
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from attribution import (
    load_and_process,
    load_content,
    clean_content,
    included_events,
    content_stats,
    combination_stat,
    format_p_value,
    data_quality_report,
)


@pytest.fixture
def default_data():
    """Load with default 90-day lookback, pre-publish off."""
    return load_and_process(
        content_path='data/p1_content.csv',
        opps_path='data/p1_opportunities.csv',
        events_path='data/p1_engagement_events.csv',
        lookback_days=90,
        exclude_pre_publish=False,
    )


class TestDefaultSettings:
    """Section 5: Expected numbers with default settings."""

    def test_total_events(self, default_data):
        events, _, _, _, _, _ = default_data
        assert len(events) == 1296

    def test_blank_account_events(self, default_data):
        events, _, _, _, _, _ = default_data
        assert (events['account_id'] == '').sum() == 69

    def test_events_on_known_accounts(self, default_data):
        events, _, _, _, _, _ = default_data
        known = len(events) - (events['account_id'] == '').sum()
        assert known == 1227

    def test_included_events(self, default_data):
        _, _, _, included, _, _ = default_data
        assert len(included) == 1173

    def test_post_close_excluded(self, default_data):
        events, _, _, included, _, _ = default_data
        known = len(events) - (events['account_id'] == '').sum()
        post_close = known - len(included)
        assert post_close == 54

    def test_closed_won_lost(self, default_data):
        _, opps, _, _, _, _ = default_data
        closed = opps[opps['outcome'].isin(['won', 'lost'])]
        won = (opps['outcome'] == 'won').sum()
        lost = (opps['outcome'] == 'lost').sum()
        assert len(closed) == 108
        assert won == 39
        assert lost == 69

    def test_cnt1012(self, default_data):
        _, _, _, _, stats, _ = default_data
        row = stats[stats['content_id'] == 'CNT-1012'].iloc[0]
        assert row['won_touched'] == 25
        assert row['lost_touched'] == 6

    def test_cnt1006(self, default_data):
        _, _, _, _, stats, _ = default_data
        row = stats[stats['content_id'] == 'CNT-1006'].iloc[0]
        assert row['won_touched'] == 24
        assert row['lost_touched'] == 7

    def test_cnt1005(self, default_data):
        _, _, _, _, stats, _ = default_data
        row = stats[stats['content_id'] == 'CNT-1005'].iloc[0]
        assert row['won_touched'] == 4
        assert row['lost_touched'] == 53

    def test_cnt1000(self, default_data):
        _, _, _, _, stats, _ = default_data
        row = stats[stats['content_id'] == 'CNT-1000'].iloc[0]
        assert row['won_touched'] == 23
        assert row['lost_touched'] == 55
        assert row['total_events'] == 309
        assert row['verdict'] == 'Not enough data'

    def test_bonferroni_count(self, default_data):
        _, _, _, _, stats, _ = default_data
        passing = stats[stats['verdict'] != 'Not enough data']
        assert len(passing) == 3
        ids = set(passing['content_id'])
        assert ids == {'CNT-1012', 'CNT-1006', 'CNT-1005'}

    def test_combination_both(self, default_data):
        _, opps, _, included, stats, _ = default_data
        winning_ids = stats[stats['verdict'] == 'Goes with winning']['content_id'].tolist()
        combo = combination_stat(included, opps, winning_ids)
        assert combo['touched_all']['won'] == 17
        assert combo['touched_all']['lost'] == 0

    def test_combination_neither(self, default_data):
        _, opps, _, included, stats, _ = default_data
        winning_ids = stats[stats['verdict'] == 'Goes with winning']['content_id'].tolist()
        combo = combination_stat(included, opps, winning_ids)
        assert combo['touched_none']['won'] == 7
        assert combo['touched_none']['lost'] == 56


class TestPrePublishExcluded:
    """Pre-publish toggle on."""

    def test_cnt1012_pre_publish(self):
        _, _, _, _, stats, _ = load_and_process(exclude_pre_publish=True)
        row = stats[stats['content_id'] == 'CNT-1012'].iloc[0]
        assert row['won_touched'] == 18
        assert row['lost_touched'] == 2

    def test_cnt1006_pre_publish(self):
        _, _, _, _, stats, _ = load_and_process(exclude_pre_publish=True)
        row = stats[stats['content_id'] == 'CNT-1006'].iloc[0]
        assert row['won_touched'] == 11
        assert row['lost_touched'] == 2

    def test_cnt1005_pre_publish(self):
        _, _, _, _, stats, _ = load_and_process(exclude_pre_publish=True)
        row = stats[stats['content_id'] == 'CNT-1005'].iloc[0]
        assert row['won_touched'] == 0
        assert row['lost_touched'] == 25


class TestLookbackZero:
    """Lookback = 0 days."""

    def test_cnt1012_lb0(self):
        _, _, _, _, stats, _ = load_and_process(lookback_days=0)
        row = stats[stats['content_id'] == 'CNT-1012'].iloc[0]
        assert row['won_touched'] == 20
        assert row['lost_touched'] == 6

    def test_cnt1006_lb0(self):
        _, _, _, _, stats, _ = load_and_process(lookback_days=0)
        row = stats[stats['content_id'] == 'CNT-1006'].iloc[0]
        assert row['won_touched'] == 20
        assert row['lost_touched'] == 4

    def test_cnt1005_lb0(self):
        _, _, _, _, stats, _ = load_and_process(lookback_days=0)
        row = stats[stats['content_id'] == 'CNT-1005'].iloc[0]
        assert row['won_touched'] == 3
        assert row['lost_touched'] == 46


class TestEdgeCases:
    """Synthetic fixtures for edge cases."""

    def test_blank_account_excluded(self):
        """Event with blank account_id is not matched to any deal."""
        events_df = pd.DataFrame({
            'event_id': ['EVT-001'],
            'account_id': [''],
            'contact_email': ['test@example.com'],
            'content_id': ['CNT-1000'],
            'event_type': ['view'],
            'timestamp': ['2025-06-01T12:00:00'],
        })
        opps_df = pd.DataFrame({
            'opp_id': ['OPP-001'],
            'account_id': ['ACC-999'],
            'account_name': ['Test Co'],
            'stage': ['Closed Won'],
            'amount_usd': ['10000'],
            'created_date': ['2025-05-01'],
            'close_date': ['2025-07-01'],
            'outcome': ['won'],
        })
        content_df = pd.DataFrame({
            'content_id': ['CNT-1000'],
            'title': ['Test'],
            'type': ['blog'],
            'publish_date': ['2025-01-01'],
            'campaign': ['Test'],
        })

        from attribution import clean_events, clean_opportunities, clean_content, included_events
        events = clean_events(events_df)
        opps = clean_opportunities(opps_df)
        content = clean_content(content_df)
        included = included_events(events, opps, content)
        assert len(included) == 0  # blank account_id → no join

    def test_post_close_event_excluded(self):
        """Event after close_date is excluded."""
        events_df = pd.DataFrame({
            'event_id': ['EVT-001'],
            'account_id': ['ACC-001'],
            'contact_email': ['test@example.com'],
            'content_id': ['CNT-1000'],
            'event_type': ['view'],
            'timestamp': ['2025-08-15T12:00:00'],  # AFTER close_date
        })
        opps_df = pd.DataFrame({
            'opp_id': ['OPP-001'],
            'account_id': ['ACC-001'],
            'account_name': ['Test Co'],
            'stage': ['Closed Won'],
            'amount_usd': ['10000'],
            'created_date': ['2025-05-01'],
            'close_date': ['2025-07-01'],
            'outcome': ['won'],
        })
        content_df = pd.DataFrame({
            'content_id': ['CNT-1000'],
            'title': ['Test'],
            'type': ['blog'],
            'publish_date': ['2025-01-01'],
            'campaign': ['Test'],
        })

        from attribution import clean_events, clean_opportunities, clean_content, included_events
        events = clean_events(events_df)
        opps = clean_opportunities(opps_df)
        content = clean_content(content_df)
        included = included_events(events, opps, content)
        assert len(included) == 0  # post-close

    def test_event_on_close_date_excluded(self):
        """Event on close_date is excluded (close_date as end-of-day exclusive)."""
        events_df = pd.DataFrame({
            'event_id': ['EVT-001'],
            'account_id': ['ACC-001'],
            'contact_email': ['test@example.com'],
            'content_id': ['CNT-1000'],
            'event_type': ['view'],
            'timestamp': ['2025-07-01T10:00:00'],  # ON close_date
        })
        opps_df = pd.DataFrame({
            'opp_id': ['OPP-001'],
            'account_id': ['ACC-001'],
            'account_name': ['Test Co'],
            'stage': ['Closed Won'],
            'amount_usd': ['10000'],
            'created_date': ['2025-05-01'],
            'close_date': ['2025-07-01'],
            'outcome': ['won'],
        })
        content_df = pd.DataFrame({
            'content_id': ['CNT-1000'],
            'title': ['Test'],
            'type': ['blog'],
            'publish_date': ['2025-01-01'],
            'campaign': ['Test'],
        })

        from attribution import clean_events, clean_opportunities, clean_content, included_events
        events = clean_events(events_df)
        opps = clean_opportunities(opps_df)
        content = clean_content(content_df)
        included = included_events(events, opps, content)
        assert len(included) == 0  # on close_date = excluded

    def test_three_events_one_deal_counts_once(self):
        """Three events on one deal count as one touch."""
        events_df = pd.DataFrame({
            'event_id': ['EVT-001', 'EVT-002', 'EVT-003'],
            'account_id': ['ACC-001', 'ACC-001', 'ACC-001'],
            'contact_email': ['a@x.com', 'b@x.com', 'c@x.com'],
            'content_id': ['CNT-1000', 'CNT-1000', 'CNT-1000'],
            'event_type': ['view', 'view', 'view'],
            'timestamp': ['2025-06-01T10:00', '2025-06-15T10:00', '2025-06-20T10:00'],
        })
        opps_df = pd.DataFrame({
            'opp_id': ['OPP-001'],
            'account_id': ['ACC-001'],
            'account_name': ['Test Co'],
            'stage': ['Closed Won'],
            'amount_usd': ['10000'],
            'created_date': ['2025-05-01'],
            'close_date': ['2025-07-01'],
            'outcome': ['won'],
        })
        content_df = pd.DataFrame({
            'content_id': ['CNT-1000'],
            'title': ['Test'],
            'type': ['blog'],
            'publish_date': ['2025-01-01'],
            'campaign': ['Test'],
        })

        from attribution import clean_events, clean_opportunities, clean_content, included_events, content_stats
        events = clean_events(events_df)
        opps = clean_opportunities(opps_df)
        content = clean_content(content_df)
        included = included_events(events, opps, content)
        stats = content_stats(events, included, opps, content)
        row = stats[stats['content_id'] == 'CNT-1000'].iloc[0]
        assert row['won_touched'] == 1  # one deal, not three events

    def test_duplicate_content_id_keeps_first_metadata(self):
        """CNT-1007 duplicate keeps first row's metadata."""
        content_df = pd.DataFrame({
            'content_id': ['CNT-1007', 'CNT-1007', 'CNT-1008'],
            'title': ['Comparison Guide #8', 'Webinar #8 (replay)', 'Other'],
            'type': ['comparison_guide', 'webinar', 'podcast'],
            'publish_date': ['2025-10-10', '2025-09-10', '2025-12-21'],
            'campaign': ['Compliance-2026', 'Evergreen', ''],
        })
        cleaned = clean_content(content_df)
        assert len(cleaned) == 2
        # The kept CNT-1007 should use first row's data
        row = cleaned[cleaned['content_id'] == 'CNT-1007'].iloc[0]
        assert row['title'] == 'Comparison Guide #8'
        assert row['type'] == 'comparison_guide'
        assert row['campaign'] == 'Compliance-2026'
        assert bool(row['ambiguous_id']) is True

    def test_event_on_lookback_boundary_included(self):
        """Event exactly on created_date - lookback_days is included."""
        events_df = pd.DataFrame({
            'event_id': ['EVT-001'],
            'account_id': ['ACC-001'],
            'contact_email': ['test@example.com'],
            'content_id': ['CNT-1000'],
            'event_type': ['view'],
            'timestamp': ['2025-02-01T00:00:00'],  # exactly lookback start (May 1 - 90 = Feb 1)
        })
        opps_df = pd.DataFrame({
            'opp_id': ['OPP-001'],
            'account_id': ['ACC-001'],
            'account_name': ['Test Co'],
            'stage': ['Closed Won'],
            'amount_usd': ['10000'],
            'created_date': ['2025-05-01'],
            'close_date': ['2025-07-01'],
            'outcome': ['won'],
        })
        content_df = pd.DataFrame({
            'content_id': ['CNT-1000'],
            'title': ['Test'],
            'type': ['blog'],
            'publish_date': ['2025-01-01'],
            'campaign': ['Test'],
        })

        from attribution import clean_events, clean_opportunities, clean_content, included_events
        events = clean_events(events_df)
        opps = clean_opportunities(opps_df)
        content = clean_content(content_df)
        included = included_events(events, opps, content)
        assert len(included) == 1  # on boundary = included

    def test_pre_publish_filter_excludes_early_events(self):
        """Exclude pre-publish toggle removes events before publish_date."""
        events_df = pd.DataFrame({
            'event_id': ['EVT-001', 'EVT-002'],
            'account_id': ['ACC-001', 'ACC-001'],
            'contact_email': ['a@x.com', 'b@x.com'],
            'content_id': ['CNT-1000', 'CNT-1000'],
            'event_type': ['view', 'view'],
            'timestamp': ['2025-03-01T12:00', '2025-06-01T12:00'],
        })
        opps_df = pd.DataFrame({
            'opp_id': ['OPP-001'],
            'account_id': ['ACC-001'],
            'account_name': ['Test Co'],
            'stage': ['Closed Won'],
            'amount_usd': ['10000'],
            'created_date': ['2025-04-01'],
            'close_date': ['2025-07-01'],
            'outcome': ['won'],
        })
        content_df = pd.DataFrame({
            'content_id': ['CNT-1000'],
            'title': ['Test'],
            'type': ['blog'],
            'publish_date': ['2025-04-01'],
            'campaign': ['Test'],
        })

        from attribution import clean_events, clean_opportunities, clean_content, included_events
        events = clean_events(events_df)
        opps = clean_opportunities(opps_df)
        content = clean_content(content_df)

        inc_default = included_events(events, opps, content, exclude_pre_publish=False)
        inc_filtered = included_events(events, opps, content, exclude_pre_publish=True)

        assert len(inc_default) == 2  # both in window
        assert len(inc_filtered) == 1  # only the post-publish one


class TestFormatPValue:
    def test_very_small(self):
        assert '1 in a million' in format_p_value(1e-10)

    def test_small(self):
        assert '1 in 1,000' in format_p_value(0.001)

    def test_nan(self):
        assert format_p_value(float('nan')) == 'N/A'

    def test_large(self):
        result = format_p_value(0.5)
        assert '1 in' in result


class TestDataQuality:
    def test_data_quality_report(self):
        events, opps, content, included, stats, dq = load_and_process()
        assert dq['blank_account_events'] == 69
        assert dq['post_close_excluded'] == 54
        assert dq['duplicate_content_ids'] == ['CNT-1007']
        assert dq['multi_id_account_names'] == 60
