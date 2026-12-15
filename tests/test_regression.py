"""Fails if a code change alters scan results or the LINE message for a known day.
See tests/golden.py for how to update the reference after an intended (L3/L4) change."""
import math

import golden
import scanner


def _same(a, b):
    if isinstance(a, float) or isinstance(b, float):
        return a is not None and b is not None and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)
    return a == b


def test_stocks_match_reference_scan():
    ref, stocks, lists, basis, _ = golden.compute()
    assert basis == ref["basis"]
    ref_by = {s["symbol"]: s for s in ref["stocks"]}
    got_by = {s["symbol"]: s for s in stocks}
    assert set(got_by) == set(ref_by), "symbol set changed"
    diffs = []
    for sym, r in ref_by.items():
        g = got_by[sym]
        for k in golden.CHECK_KEYS:
            if not _same(g.get(k), r.get(k)):
                diffs.append(f"{sym}.{k}: ref={r.get(k)!r} now={g.get(k)!r}")
    assert not diffs, f"{len(diffs)} differences, first 20:\n" + "\n".join(diffs[:20])


def test_bucket_order_matches_reference():
    ref, stocks, lists, basis, _ = golden.compute()
    for b, *_ in scanner.BUCKETS:
        ref_syms = [s["symbol"] for s in ref["stocks"] if b in (s.get("tags") or [])]
        assert sorted(ref_syms) == sorted(x["symbol"] for x in lists[b]), f"bucket {b} members changed"


def test_line_message_unchanged():
    *_, text = golden.compute()
    with open(golden.EXPECTED_LINE, encoding="utf-8") as f:
        expected = f.read()
    assert text.rstrip("\n") == expected.rstrip("\n"), "LINE text changed (L4: owner approval + regenerate with `python tests/golden.py --write`)"
