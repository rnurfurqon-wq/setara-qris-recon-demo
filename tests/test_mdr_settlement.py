import numpy as np
import pandas as pd
import pytest

from qris_recon import mdr
from qris_recon.duplicates import find_duplicates
from qris_recon.settlement import check_forms, parse_settlement_form


@pytest.mark.parametrize("amount,criteria,date,rate", [
    (80_000, "UMI", "2026-09-14", 0.0),
    (300_000, "UMI", "2026-06-30", 0.003),   # rule v1: free only up to 100k
    (300_000, "UMI", "2026-07-01", 0.0),     # rule v2: free up to 500k
    (600_000, "UMI", "2026-09-14", 0.003),
    (50_000, "UKE", "2026-09-14", 0.007),
    (300_000, "UMI", "not a date", 0.003),   # unreadable -> oldest rule
])
def test_mdr_rate(amount, criteria, date, rate):
    assert mdr.mdr_rate(amount, criteria, date) == rate


def test_vectorized_mdr_equals_single_row_logic():
    rng = np.random.default_rng(1)
    n = 500
    d = pd.DataFrame({
        "amount": rng.integers(1, 1200, n) * 1000.0,
        "merchant_criteria": rng.choice(["UMI", "UKE", "UME", "UBE"], n),
        "created_date": rng.choice(["2025-12-01", "2026-03-01", "2026-07-01",
                                    "2026-09-14", "bad"], n),
    })
    out = mdr.apply_mdr(d)
    expected = [mdr.mdr_rate(a, c, t) for a, c, t in
                zip(d["amount"], d["merchant_criteria"], d["created_date"])]
    assert out["mdr_rate"].tolist() == expected
    assert (out["net_to_merchant"] == (d["amount"] - out["mdr"]).round(2)).all()


def test_settlement_form_keeps_minus_sign(tmp_path):
    f = tmp_path / "form.txt"
    f.write_text("NET SETTLEMENT      1,000.00     1,697,430.28    -697,430.28\n")
    assert parse_settlement_form(f) == -697430.28


def test_settlement_check_tolerance():
    out = check_forms({"A": 1_000_500.0, "B": 900.0},
                      {"A": 1_000_000.0, "B": 5_000.0, "C": 10.0})
    status = dict(zip(out["switch"], out["status"]))
    assert status == {"A": "OK", "B": "MISMATCH", "C": "FORM MISSING"}


def test_duplicate_report_says_what_differs():
    d = pd.DataFrame({"rrn": ["1", "1", "2"], "amount": [5, 5, 6],
                      "issuer_name": ["X", "X SYARIAH", "Y"]})
    dup = find_duplicates(d, "internal")
    assert len(dup) == 2
    assert set(dup["differs_in"]) == {"issuer_name"}
