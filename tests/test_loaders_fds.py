import pandas as pd
import pytest

from qris_recon import config, fds, loaders


def test_switch_b_trailer_must_match(tmp_path):
    line = ("D" + "123456789012" + "000000005000000" + "APP" + "26"
            + "20260914100000" + "M000000001" + "BANK NUSANTARA".ljust(20))
    good = tmp_path / "good.txt"
    good.write_text(f"H20260914\n{line}\nT000000001\n")
    df = loaders.read_switch_b(good)
    assert df.loc[0, "amount"] == 50_000.0
    assert df.loc[0, "trx_time"] == "2026-09-14 10:00:00"

    cut = tmp_path / "cut.txt"
    cut.write_text(f"H20260914\n{line}\nT000000002\n")
    with pytest.raises(loaders.FileFormatError):
        loaders.read_switch_b(cut)


def test_business_date_is_most_common_date():
    d = pd.DataFrame({"created_date": ["2026-09-13 23:59:00"]
                      + ["2026-09-14 10:00:00"] * 3})
    assert str(loaders.transaction_date(d)) == "2026-09-14"


def trx(cpan, sec, amount=10_000, merchant="M1"):
    return {"cpan": cpan, "amount": float(amount), "merchant_id": merchant,
            "created_date": str(pd.Timestamp("2026-09-14 10:00:00")
                                + pd.Timedelta(seconds=sec)),
            "status": "SUCCESS"}


def test_velocity_window():
    n = config.FDS["velocity_min_trx"]
    fast = [trx("A", i * 5) for i in range(n)]
    slow = [trx("B", i * 600) for i in range(n)]
    out = fds.velocity(pd.DataFrame(fast + slow))
    assert out["cpan"].tolist() == ["A"]


def test_structuring_and_round_amount():
    thr = config.FDS["structuring_threshold"]
    rows = [trx("S", i, thr - 10_000) for i in range(2)]
    rows += [trx("R", i * 999, 2_000_000) for i in range(3)]
    d = pd.DataFrame(rows)
    assert fds.structuring(d)["cpan"].tolist() == ["S"]
    assert fds.round_amount(d)["cpan"].tolist() == ["R"]


def test_fanout_and_risk_level():
    rows = [trx("F", i * 999, merchant=f"M{i}") for i in range(5)]
    assert fds.fanout(pd.DataFrame(rows))["cpan"].tolist() == ["F"]
    assert [fds.risk_level(n) for n in (0, 1, 2, 3, 4)] == \
        ["NONE", "LOW", "MEDIUM", "HIGH", "HIGH"]
