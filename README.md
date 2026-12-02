# Content-in-Deals

A Streamlit app that answers: *which content shows up in won deals more than lost deals?*

Built from a take-home spec. The human will write the real README.

## Quick start

```bash
pip install -r requirements.txt
streamlit run app.py
pytest
```

## Structure

- `app.py` — Streamlit UI only
- `attribution.py` — Pure functions for loading, cleaning, stats
- `tests/test_attribution.py` — All tests (31 passing)
- `data/` — Bundled CSVs
- `BUILD_LOG.md` — Agent decisions and issues
