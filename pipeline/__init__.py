"""Ledger Obscura scan pipeline (ARCHITECTURE.md sections 2-3, step E).

Stages, in the order run.run() calls them:
    fetch     SET tables (Playwright) + Yahoo prices -> data/raw/
    validate  stop the run when the scraped data looks wrong
    features  merge tables, per-stock and multi-day metrics (history/)
    signals   classify() into the 5 buckets, sort buckets (formulaVersion)
    publish   history snapshot, data.json, live prices
    notify    LINE (customers / owner)

`python scanner.py` is still the entry point the workflow uses; it just calls run.main().
Moving code here changed no behaviour: tests/ (golden LINE text 2026-12-14) must stay green.
"""
