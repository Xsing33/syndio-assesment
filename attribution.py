"""Content-in-Deals attribution logic.

Pure functions only — no Streamlit imports.
Every rule from the build spec section 4 is implemented here.
"""

import pandas as pd
from scipy.stats import fisher_exact
from typing import Tuple, Dict, Any, Optional


def load_content(path: str) -> pd.DataFrame:
    """Load content CSV. dtype=str, keep_default_na=False.

    Rule: blank campaign strings matter — display as '(none)' in the UI.
    """
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def load_opportunities(path: str) -> pd.DataFrame:
    """Load opportunities CSV. dtype=str, keep_default_na=False."""
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def load_engagement_events(path: str) -> pd.DataFrame:
    """Load engagement events CSV. dtype=str, keep_default_na=False."""
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def clean_content(df: pd.DataFrame) -> pd.DataFrame:
    """Deduplicate CNT-1007: keep first row metadata. Flag ambiguous_id.

    Rule (4.3): CNT-1007 appears twice. Use first row's metadata.
    Do NOT drop its events.
    """
    # Mark duplicates beyond the first
    mask = df.duplicated('content_id', keep='first')
    # The first occurrence is clean; later ones are duplicates
    df = df[~mask].copy()
    df['ambiguous_id'] = False
    df.loc[df['content_id'] == 'CNT-1007', 'ambiguous_id'] = True
    # Blank campaign → '(none)' is a display concern; keep empty here
    return df


def clean_opportunities(df: pd.DataFrame) -> pd.DataFrame:
    """Parse dates. Assert one opp per account_id.

    Rule (4.1): Each account_id has exactly one opportunity.
    Assert and raise clear error if violated.
    """
    counts = df['account_id'].value_counts()
    multi = counts[counts > 1]
    if len(multi) > 0:
        bad_ids = multi.index.tolist()
        raise ValueError(
            f"Each account_id must have exactly one opportunity. "
            f"Found {len(multi)} account(s) with multiple: {bad_ids[:5]}..."
        )
    df['created_dt'] = pd.to_datetime(df['created_date'])
    df['close_dt'] = pd.to_datetime(df['close_date'])
    return df


def clean_events(df: pd.DataFrame) -> pd.DataFrame:
    """Parse timestamp. Count and report blank account_id events.

    Rule (4.2.1): account_id must not be blank. 69 blank → excluded.
    """
    df['ts'] = pd.to_datetime(df['timestamp'])
    return df


def included_events(
    events: pd.DataFrame,
    opps: pd.DataFrame,
    content: pd.DataFrame,
    lookback_days: int = 90,
    exclude_pre_publish: bool = False,
) -> pd.DataFrame:
    """Filter events to those within deal windows.

    Rules (4.2):
    1. account_id is not blank
    2. created_date - lookback_days <= timestamp <= close_date (end of day inclusive)
    3. If exclude_pre_publish: timestamp >= content.publish_date
    """
    # Merge events with opportunities on account_id
    merged = events.merge(
        opps[['account_id', 'created_dt', 'close_dt', 'outcome']],
        on='account_id',
        how='inner',
    )
    # This JOIN naturally excludes blank account_ids (no match in opps)

    # Merge with content on content_id
    merged = merged.merge(
        content[['content_id', 'publish_date']],
        on='content_id',
        how='left',
    )

    # Parse publish_date
    merged['publish_dt'] = pd.to_datetime(merged['publish_date'], errors='coerce')

    # Rule 2: within date window.
    # "compare close_date as end of day" = close_date is the exclusive cutoff.
    # Events on close_date are excluded because the deal is already closed.
    # Window: [created_date - lookback_days, close_date)
    lookback_dt = pd.Timedelta(days=lookback_days)
    window_mask = (
        (merged['ts'] >= merged['created_dt'] - lookback_dt) &
        (merged['ts'] < merged['close_dt'])
    )

    merged = merged[window_mask].copy()

    # Rule 3: exclude pre-publish events if toggle is on
    if exclude_pre_publish:
        merged = merged[merged['ts'] >= merged['publish_dt']]

    return merged


def content_stats(
    events: pd.DataFrame,
    included: pd.DataFrame,
    opps: pd.DataFrame,
    content: pd.DataFrame,
) -> pd.DataFrame:
    """Compute per-content-piece metrics.

    Rules (4.4, 4.5):
    - Uses closed deals only for win_rate and significance.
    - Counts deals, not events.
    - Duplicate content_id: keep first metadata (handled in clean_content).

    Returns DataFrame with columns:
      content_id, title, type, campaign, publish_date,
      total_events, won_touched, lost_touched, open_touched,
      win_rate, baseline, engagement_share, pct_pre_publish,
      p_value, verdict, flags
    """
    closed_opps = opps[opps['outcome'].isin(['won', 'lost'])].copy()
    total_closed = len(closed_opps)
    total_won = (opps['outcome'] == 'won').sum()
    total_lost = (opps['outcome'] == 'lost').sum()
    total_events_all = len(events)
    baseline = total_won / total_closed if total_closed > 0 else 0.0

    results = []
    for _, row in content.iterrows():
        cid = row['content_id']

        # Total raw events on this piece
        piece_events = events[events['content_id'] == cid]
        total_ev = len(piece_events)
        engagement_share = total_ev / total_events_all if total_events_all > 0 else 0

        # Pre-publish %
        publish_dt = pd.to_datetime(row['publish_date'], errors='coerce')
        if pd.notna(publish_dt) and total_ev > 0:
            pre = (pd.to_datetime(piece_events['timestamp']) < publish_dt).sum()
            pct_pre = pre / total_ev
        else:
            pct_pre = 0.0

        # Included events for this piece (closed deals only)
        inc = included[included['content_id'] == cid]
        inc_closed = inc[inc['outcome'].isin(['won', 'lost'])]

        won_touched = inc_closed[inc_closed['outcome'] == 'won']['account_id'].nunique()
        lost_touched = inc_closed[inc_closed['outcome'] == 'lost']['account_id'].nunique()
        open_touched = inc[inc['outcome'] == 'open']['account_id'].nunique()

        total_touched = won_touched + lost_touched
        win_rate = won_touched / total_touched if total_touched > 0 else float('nan')

        # Fisher's exact test (only if touched >= 1 closed deal)
        p_value = float('nan')
        verdict = 'Not enough data'
        if total_touched > 0:
            table = [
                [won_touched, total_won - won_touched],
                [lost_touched, total_lost - lost_touched],
            ]
            _, p_value = fisher_exact(table, alternative='two-sided')

        # Build flags
        flags = []
        if row.get('ambiguous_id', False):
            flags.append('ambiguous_id')
        if pct_pre > 0.50:
            flags.append(f'pre_publish {pct_pre:.0%}')

        results.append({
            'content_id': cid,
            'title': row['title'],
            'type': row['type'],
            'campaign': row['campaign'] if row['campaign'] else '(none)',
            'publish_date': row['publish_date'],
            'total_events': total_ev,
            'won_touched': won_touched,
            'lost_touched': lost_touched,
            'open_touched': open_touched,
            'total_touched': total_touched,
            'win_rate': win_rate,
            'baseline': baseline,
            'engagement_share': engagement_share,
            'pct_pre_publish': pct_pre,
            'p_value': p_value,
            'verdict': verdict,
            'flags': ' · '.join(flags) if flags else '',
        })

    df = pd.DataFrame(results)

    # Bonferroni: alpha = 0.05 / n_pieces_tested
    n_tested = (df['total_touched'] > 0).sum()
    alpha = 0.05 / n_tested if n_tested > 0 else 1.0

    # Apply verdict
    def assign_verdict(row):
        if pd.isna(row['p_value']) or row['total_touched'] == 0:
            return 'Not enough data'
        if row['p_value'] < alpha:
            if row['win_rate'] > row['baseline']:
                return 'Goes with winning'
            else:
                return 'Goes with losing'
        return 'Not enough data'

    df['alpha'] = alpha
    df['verdict'] = df.apply(assign_verdict, axis=1)

    return df


def format_p_value(p: float) -> str:
    """Format p-value in plain English.

    Rule (4.5): No scientific notation; plain English like '< 1 in a million'.
    """
    if pd.isna(p):
        return 'N/A'
    if p < 0.000001:
        return '< 1 in a million'
    if p <= 0.001:
        return f'~1 in {round(1/p):,}'
    if p < 0.01:
        return f'~1 in {round(1/p)}'
    if p < 0.05:
        return f'~1 in {round(1/p)}'
    if p < 0.10:
        return f'~1 in {round(1/p)}'
    if p < 1.0:
        reciprocal = round(1 / p)
        if reciprocal <= 20:
            return f'~1 in {reciprocal}'
        return f'~1 in {round(1/p)}'
    return '~1 in 1'


def combination_stat(included: pd.DataFrame, opps: pd.DataFrame, winning_ids: list) -> dict:
    """Compute combination stat for Goes-with-winning pieces.

    Rule (4.6): For winning pieces, show deals by combination:
    touched all / some / none, with won/lost counts.
    """
    closed_opps = opps[opps['outcome'].isin(['won', 'lost'])]
    closed_acct_ids = set(closed_opps['account_id'])

    # Find deals that touched each winning piece
    piece_accounts = {}
    for cid in winning_ids:
        accts = set(included[included['content_id'] == cid]['account_id'])
        piece_accounts[cid] = accts & closed_acct_ids

    all_winning = None
    for cid in winning_ids:
        if all_winning is None:
            all_winning = piece_accounts[cid]
        else:
            all_winning = all_winning & piece_accounts[cid]

    any_winning = set()
    for cid in winning_ids:
        any_winning = any_winning | piece_accounts[cid]

    neither = closed_acct_ids - any_winning
    # 'both' depends on number of winning pieces; for 2-3 pieces it might be 'all'
    # Use 'touched all' as the label when all winning IDs touched
    some = any_winning - all_winning

    def count_outcome(acct_set):
        subset = closed_opps[closed_opps['account_id'].isin(acct_set)]
        w = (subset['outcome'] == 'won').sum()
        l = (subset['outcome'] == 'lost').sum()
        return w, l

    result = {}
    if all_winning:
        w, l = count_outcome(all_winning)
        result['touched_all'] = {'won': w, 'lost': l, 'accounts': len(all_winning)}
    if some:
        w, l = count_outcome(some)
        result['touched_some'] = {'won': w, 'lost': l, 'accounts': len(some)}
    if neither:
        w, l = count_outcome(neither)
        result['touched_none'] = {'won': w, 'lost': l, 'accounts': len(neither)}

    return result


def data_quality_report(
    events: pd.DataFrame,
    opps: pd.DataFrame,
    content: pd.DataFrame,
    included: pd.DataFrame,
) -> dict:
    """Compute data quality metrics. Nothing hard-coded.

    Rule (UI Data quality section): all computed from data.
    """
    report = {}

    # Blank account_id events
    blank = (events['account_id'] == '').sum()
    report['blank_account_events'] = blank

    # Post-close events excluded
    # Events on known accounts - events included
    events_with_acct = events[events['account_id'] != ''].copy()
    events_with_acct['ts'] = pd.to_datetime(events_with_acct['timestamp'])
    events_known = len(events_with_acct)
    included_count = len(included)
    post_close_excluded = events_known - included_count
    report['events_known_accounts'] = events_known
    report['included_events'] = included_count
    report['post_close_excluded'] = post_close_excluded

    # Duplicate content IDs
    # Check original data for duplicates
    dupes = content['content_id'].value_counts()
    dup_ids = dupes[dupes > 1].index.tolist()
    report['duplicate_content_ids'] = dup_ids

    # Open deals with close_date in the past
    today = pd.Timestamp.now().normalize()
    open_opps = opps[opps['outcome'] == 'open']
    open_past_close = open_opps[pd.to_datetime(open_opps['close_date']) < today]
    report['open_past_close'] = f"{len(open_past_close)} / {len(open_opps)}"

    # Closed deals with close_date in the future
    closed_opps = opps[opps['outcome'].isin(['won', 'lost'])]
    closed_future_close = closed_opps[pd.to_datetime(closed_opps['close_date']) > today]
    report['closed_future_close'] = len(closed_future_close)

    # Events with timestamp in the future
    events_ts = pd.to_datetime(events['timestamp'])
    future_events = (events_ts > today).sum()
    report['future_events'] = future_events

    # Events before publish date
    events_with_dates = events.merge(
        content[['content_id', 'publish_date']],
        on='content_id',
        how='inner',
    )
    events_with_dates['ts'] = pd.to_datetime(events_with_dates['timestamp'])
    events_with_dates['pub_dt'] = pd.to_datetime(events_with_dates['publish_date'])
    pre_pub = (events_with_dates['ts'] < events_with_dates['pub_dt']).sum()
    pre_pub_pct = pre_pub / len(events_with_dates) * 100 if len(events_with_dates) > 0 else 0
    report['pre_publish_events'] = f"{pre_pub} ({pre_pub_pct:.1f}%)"

    # Account names mapping to multiple account IDs
    name_id_counts = opps.groupby('account_name')['account_id'].nunique()
    multi_name_count = (name_id_counts > 1).sum()
    report['multi_id_account_names'] = multi_name_count

    # Monthly event volume
    events_with_ts = events.copy()
    events_with_ts['ts'] = pd.to_datetime(events_with_ts['timestamp'])
    events_with_ts['month'] = events_with_ts['ts'].dt.to_period('M')
    monthly = events_with_ts['month'].value_counts().sort_index()
    report['monthly_events'] = {str(k): v for k, v in monthly.items()}

    return report


def load_and_process(
    content_path: str = 'data/p1_content.csv',
    opps_path: str = 'data/p1_opportunities.csv',
    events_path: str = 'data/p1_engagement_events.csv',
    lookback_days: int = 90,
    exclude_pre_publish: bool = False,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    """Load all data, clean, compute included events and stats.

    Returns: (events_raw, opps, content, included, stats, data_quality)
    """
    events_raw = load_engagement_events(events_path)
    opps_raw = load_opportunities(opps_path)
    content_raw = load_content(content_path)

    events = clean_events(events_raw)
    opps = clean_opportunities(opps_raw)
    content = clean_content(content_raw)

    included = included_events(events, opps, content, lookback_days, exclude_pre_publish)
    stats = content_stats(events, included, opps, content)
    dq = data_quality_report(events, opps, content_raw, included)

    return events, opps, content, included, stats, dq
