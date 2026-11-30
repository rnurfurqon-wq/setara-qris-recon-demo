import pandas as pd


def internal_row(rrn, amount, created="2026-09-14 10:00:00",
                 expired="2026-09-14 10:05:00", status="SUCCESS",
                 issuer="BANK NUSANTARA", merchant="M1", criteria="UKE",
                 cpan="C1", trx_id=None):
    return {"trx_id": trx_id or f"T{rrn}", "rrn": rrn, "amount": float(amount),
            "status": status, "created_date": created, "expired_date": expired,
            "issuer_name": issuer, "merchant_id": merchant,
            "merchant_name": f"Shop {merchant}", "merchant_criteria": criteria,
            "cpan": cpan}


def switch_row(rrn, amount, status="APP", code="26", switch="A", merchant="M1"):
    return {"rrn": rrn, "amount": float(amount), "trx_status": status,
            "trx_code": code, "trx_time": "2026-09-14 10:00:00",
            "merchant_id": merchant, "issuer": "BANK NUSANTARA", "switch": switch}


def df(rows):
    return pd.DataFrame(rows)
