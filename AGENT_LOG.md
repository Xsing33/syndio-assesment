# AGENT_LOG.md

## onset_week algorithm: "current run" interpretation

**Agent suggestion:** Use the first week ever where 2-week rolling mean < 70% baseline. Rejected — this would give onset_week from the earliest decline, not the current run. Summer-dip accounts that dropped June 1 then recovered Sept 7 would show onset_week = June 1 even in October, which is wrong.

**Correction:** Scan backwards from as_of to find the most recent contiguous block of declining weeks. The onset is the first week of that specific run. This handles accounts that dip, recover, then dip again correctly.

## Summer dip cohort: 2026-06-01

**Finding:** 15 accounts (ACC-325, 346, 360, 306, 314, 320, 327, 332, 333, 335, 353, 359, 362, 367, 368) all drop sharply on 2026-06-01 and recover on 2026-09-07. Without the cohort rule, all would be High for the entire summer. With cohort_size >= 5 → Watch, they're correctly flagged as seasonal.

## Cohort size: self-exclusion

**Agent suggestion:** Include the account itself in its cohort count. Rejected — the spec says "number of active accounts whose onset_week is within ±1 week of this account's." The cohort_size doesn't include the account itself. This matters for small cohorts.

## Close-date on same day as data-export ticket

**Decision:** `open_data_export_tickets` returns True if `closed_date` is NaT OR > as_of. A ticket opened 6/30 and closed 7/6 at as_of=7/6 is NOT open (closed_date <= as_of). This matches the spec: "opened ≤ as_of and not closed by as_of."

## Railway deployment

**Decision:** Railway was used because the user already had it configured from the content-in-deals project. Streamlit Community Cloud would also work; Railway was the path of least resistance given the existing CLI auth and the fact that the user prefers Railway for consistency across projects.

---

## Review round 1 fixes

### Duplicate-name picker (app.py)
**What the agent did:** `name_to_id = dict(zip(named["account_name"], named["account_id"]))` which collapsed 72 accounts into 60 options. ACC-316 ($350k, High) was unreachable.
**Why it was wrong:** Account names repeat — 16 exact duplicates and 4 case-different duplicates across 40 account IDs. The dict overwrites entries with the same key.
**How it was caught:** Manual review of the account picker; selecting "Kestrel Mobility" always opened ACC-376.
**Fix:** Key on `account_id` with labels `f"{prefix}{name} ({id})"`. Added `tests/test_app_helpers.py` asserting 72 unique options and both ACC-316 and ACC-376 present. Commit c1f112c.

### Display order: Dormant above High (score.py)
**What the agent did:** `tier_order = {"Dormant (verify status)": 0, "High": 1, ...}` put Dormant first.
**Why it was wrong:** Dormant accounts are probably already lost; High accounts are savable and renewing soon. The 8 Dormant rows pushed the actionable High accounts to row 9.
**How it was caught:** Code review.
**Fix:** `tier_order = {"High": 0, "Watch": 1, "Dormant (verify status)": 2, ...}`. Tier check order unchanged. Commit c1f112c.

### Cohort counts churned accounts (score.py)
**What the agent did:** `compute_cohort_size()` received `active_ids` which included churned accounts when `include_churned=True`. ACC-378 went High→Watch at 2026-06-15 because churned accounts were inflating its cohort.
**Why it was wrong:** Churned accounts should not affect the tier of still-active accounts. The "Show churned" toggle should be display-only.
**How it was caught:** Second-pass review in a separate Claude session, then spec'd as fixes. — "the tiers of active accounts are identical with include_churned=False and True."
**Fix:** Created `nonchurned_ids` from `customers[customers["status"] != "churned"]` and pass that to `compute_cohort_size`. Commit c1f112c.

### Backtest skipped first scoreable week (backtest.py)
**What the agent did:** `start_idx = BASELINE_WEEKS + 2` (= 10) started at weeks[10] = 2026-03-16.
**Why it was wrong:** Accounts are first scoreable at weeks[9] = 2026-03-09 (10 observed weeks). ACC-301, 323, and 345 should be flagged at 2026-03-09, giving them 5 weeks lead time instead of 4.
**How it was caught:** Second-pass review in a separate Claude session, then spec'd as fixes. — expected 8/8 pass rate, code produced 7/8.
**Fix:** `start_idx = MIN_OBSERVED_WEEKS - 1` (= 9). Result: 8/8 flagged ≥4 weeks before renewal. Commit c1f112c.

### Backtest labeled real decliners as "false alarms" (backtest.py)
**What the agent did:** Printed "False alarms: 13 accounts" for every non-churned account that ever hit High.
**Why it was wrong:** All 13 had real, sustained declines and were still ≥30% down at 2026-10-05. They're correct flags, not false alarms.
**How it was caught:** Second-pass review in a separate Claude session, then spec'd as fixes. — expected 0 wrongly flagged accounts.
**Fix:** Split into "real decline" (≥30% drop at 2026-10-05) and "wrongly flagged" (recovered). Result: 13 real decline, 0 wrongly flagged. Added First Watch column and ACC-363 note. Commit c1f112c.

## ACC-345: shortest lead time

**Finding:** ACC-345 has only 13 weeks of usage data before churning. First flagged at 2026-03-09, 5 weeks before renewal 2026-04-11. The shortest lead time among all 8 churned accounts (all others are 5–9 weeks). After the backtest start_idx fix, ACC-345 passes the 4-week threshold — it's flagged, just late relative to the others.

## Duplicate account names

**Finding:** 16 account names map to 2 account IDs each (e.g., Quarry Logistics = ACC-300 and ACC-360). The spec says join on account_id only. Verified: joining on name would merge unrelated accounts with different usage patterns and renewal dates.

---

## Review round 2 fixes

### Test duplicated function instead of importing it
**What the agent did:** `tests/test_app_helpers.py` defined its own `build_account_options()` while `app.py` had an inline `build_options()`. They had already diverged — the app version skipped blank-names (Insufficient data accounts) but the test copy did not.
**Why it was wrong:** The test couldn't catch a regression in `build_options` because it tested a different function. The test's "72 unique options" assertion passed because it never excluded blank-names.
**How it was caught:** Second-pass review in a separate Claude session, then spec'd as fixes. Asked to move the function to a shared module.
**Fix:** Extracted `build_options()` into `ui_helpers.py`; both `app.py` and `tests/test_app_helpers.py` import it. Added a `test_skips_blank_names` test. Commit [pending].
