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

## Streamlit Community Cloud deployment

**Agent suggestion:** Use Railway (like content-in-deals). Rejected — spec says "Streamlit Community Cloud from the public repo." Need to deploy via the Streamlit deploy button or CLI.

## ACC-345: late flag

**Finding:** ACC-345 has only 13 weeks of usage data before churning. First flagged at 2026-03-16, 26 days (3.7 weeks) before renewal 2026-04-11. Falls just short of the 4-week threshold. Matches the spec's expectation that ACC-345 is "late."

## Duplicate account names

**Finding:** 16 account names map to 2 account IDs each (e.g., Quarry Logistics = ACC-300 and ACC-360). The spec says join on account_id only. Verified: joining on name would merge unrelated accounts with different usage patterns and renewal dates.
