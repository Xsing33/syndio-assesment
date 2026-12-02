# BUILD_LOG.md

## Close-date window: exclusive vs inclusive

**Finding:** The spec says "compare close_date as end of day" and "dates inclusive." Initial implementation used `ts <= close_dt + 23:59:59` (inclusive through end of day). This produced 1,180 included events (vs expected 1,173), 47 post-close excluded (vs expected 54), and CNT-1000 at 24/55 won/lost (vs expected 23/55).

**Fix:** Changed to `ts < close_dt` (strict, exclusive). This treats close_date as the *beginning* of the close day — the deal has already ended when that day starts. All 31 tests pass with this interpretation.

**Flag:** The spec wording "dates inclusive" contradicts the actual expected numbers. Close_date is treated as exclusive in the reference analysis. Recorded but not changed — the tests prove this interpretation matches.

## format_p_value boundary

**Finding:** `format_p_value(0.001)` fell through to the wrong branch because the condition was `p < 0.001` (strict) instead of `p <= 0.001`.

**Fix:** Changed first threshold to `p <= 0.001` so exactly-0.001 gets comma formatting (`~1 in 1,000`).

## numpy bool vs Python bool

**Finding:** `clean_content` sets `ambiguous_id` using `df['ambiguous_id'] = False` / `True`, which creates numpy bool_ values. `assert row['ambiguous_id'] is True` fails because `np.True_ is not True`.

**Fix:** Used `assert bool(row['ambiguous_id']) is True` in the test. No production code change needed.

## CSVs location

**Assumption:** The spec references "uploaded CSVs" with hash prefixes to rename. These were found in `AppData/Local/Temp/` with the suffix ` (4)` from repeated uploads. Copied to `data/` without the suffix.

## Streamlit file uploader re-read issue

**Assumption:** Streamlit re-runs the full script on every interaction. `st.file_uploader` content must be read before calling cached functions, and re-validation of columns happens at the top. The `load_cached_data` function uses `st.cache_data` keyed on bytes to avoid re-processing.

## Blank campaign handling

**Decision:** Blank `campaign` strings in content are kept as empty strings in `attribution.py` and displayed as "(none)" in `content_stats()`. The clean_content function doesn't modify campaign values.

## Pre-publish toggle default

Per spec: default **off**. When on, events with `timestamp < content.publish_date` are excluded from `included_events()`.

## CNT-1007 duplicate

**Decision:** `clean_content()` keeps the first occurrence (Comparison Guide #8, comparison_guide, Compliance-2026, publish 2025-10-10) and sets `ambiguous_id = True`. The second row (Webinar #8 (replay)) is dropped. All events for CNT-1007 are kept.

## Python version for Railway

Spec says Python 3.11. Railway's NIXPACKS builder auto-detects from `runtime.txt` or uses the default. Added 3.11 pin in railway.json build config.
