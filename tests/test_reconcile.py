from qris_recon.reconcile import reconcile

from .helpers import df, internal_row as I, switch_row as S


def ids(frame, col="rrn"):
    return sorted(frame[col].tolist())


def test_match_needs_same_rrn_and_amount():
    r = reconcile(df([I("1", 100_000), I("2", 150_000)]),
                  df([S("1", 100_000), S("2", 151_000)]))
    assert ids(r["match"]) == ["1"]
    assert ids(r["issue"]) == ["2"]          # our side
    assert ids(r["gantung"]) == ["2"]        # switch side
    assert r["amount_mismatch"]["difference"].tolist() == [1000.0]


def test_onus_is_not_reconciled_against_switch():
    r = reconcile(df([I("1", 50_000, issuer="DEMOPAY WALLET")]), df([S("9", 1)]))
    assert ids(r["onus"]) == ["1"]
    assert r["issue"].empty


def test_cutoff_rules():
    rows = [
        I("1", 1, created="2026-09-14 23:58:00", expired="2026-09-15 00:03:00"),
        I("2", 1, created="2026-09-14 23:26:00", expired="2026-09-14 23:36:00"),
        I("3", 1, created="2026-09-14 14:00:00", expired="2026-09-14 14:05:00"),
    ]
    r = reconcile(df(rows), df([S("x", 1)]))
    assert ids(r["cutoff_next"]) == ["1", "2"]
    assert ids(r["issue"]) == ["3"]


def test_yesterdays_cutoff_is_never_postponed_twice():
    late = I("7", 10, created="2026-09-13 23:59:00", expired="2026-09-14 00:04:00")
    arrived = I("8", 20, created="2026-09-13 23:58:00", expired="2026-09-14 00:03:00")
    r = reconcile(df([I("1", 5)]), df([S("1", 5), S("8", 20)]),
                  cutoff_prev=df([late, arrived]))
    assert ids(r["match"]) == ["1", "8"]
    assert ids(r["cutoff_prev_failed"]) == ["7"]
    assert r["cutoff_next"].empty


def test_check_status_rows_do_not_double_count():
    sw = df([S("1", 5), S("1", 5, code="36"), S("1", 5, code="36")])
    r = reconcile(df([I("1", 5)]), sw)
    assert len(r["match"]) == 1 and r["gantung"].empty
    assert len(r["check_status"]) == 2


def test_declined_and_spn():
    sw = df([S("1", 5, status="SPN"), S("2", 6, status="DEC")])
    r = reconcile(df([I("1", 5), I("2", 6, status="FAILED")]), sw)
    assert ids(r["match"]) == ["1"]
    assert ids(r["declined"]) == ["2"]


def test_internal_duplicate_is_paid_once():
    a = I("1", 99_000, issuer="BANK PELITA", trx_id="A")
    b = I("1", 99_000, issuer="BANK PELITA SYARIAH", trx_id="B")
    r = reconcile(df([a, b]), df([S("1", 99_000)]))
    assert len(r["match"]) == 1
    assert r["match_duplicates_removed"] == 1
