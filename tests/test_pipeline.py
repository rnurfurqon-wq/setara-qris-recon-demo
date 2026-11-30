"""End to end on the committed sample day."""
import os

import pytest

from qris_recon.pipeline import run

DATA = os.path.join(os.path.dirname(__file__), "..", "sample_data")


@pytest.fixture(scope="module")
def r(tmp_path_factory):
    return run(DATA, str(tmp_path_factory.mktemp("out")))


def test_special_cases_land_in_the_right_place(r):
    res = r["result"]
    assert str(r["date"]) == "2026-09-14"
    assert set(res["cutoff_next"]["trx_id"]) == {"XC-1", "XC-2", "XC-3"}
    assert set(res["issue"]["trx_id"]) == {"XI-1", "XA-1", "XY-3"}
    assert set(res["cutoff_prev_failed"]["trx_id"]) == {"XY-3"}
    assert {"XY-1", "XY-2"} <= set(res["match"]["trx_id"])
    assert len(res["gantung"]) == 4
    assert res["match_duplicates_removed"] == 1
    assert "XO-1" in set(res["onus"]["trx_id"])


def test_settlement_check_catches_switch_b(r):
    status = dict(zip(r["form_check"]["switch"], r["form_check"]["status"]))
    assert status == {"A": "OK", "B": "MISMATCH"}
    b = r["form_check"].set_index("switch").loc["B", "difference"]
    assert b == -25_000


def test_fds_finds_planted_cases(r):
    risk = dict(zip(r["fds_score"]["cpan"], r["fds_score"]["risk"]))
    assert risk["9360000000000005"] == "HIGH"
    for cpan in ("9360000000000001", "9360000000000002",
                 "9360000000000003", "9360000000000004"):
        assert risk[cpan] == "LOW"
    assert r["fds_hits"]["gantung_ratio"]["merchant_id"].tolist() == ["M000000020"]


def test_outputs_written(r):
    assert os.path.exists(r["report_path"])
    assert os.path.exists(r["cutoff_path"])
