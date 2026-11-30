"""Settlement: how much each merchant gets, and does the switch pay us
what we expect?

Two checks:
1. settle_to_merchant(): MATCH + On-Us, minus MDR, grouped per merchant.
2. check_forms(): the "net settlement" on each switch's settlement form must
   equal what our reconciliation says that switch owes us.
   In this demo the switch pays the gross approved amount (no switch fees).
"""
import re

import pandas as pd

from . import config
from .mdr import apply_mdr

_NUMBER = re.compile(r"-?[\d,]+\.\d{2}")


def settle_to_merchant(result):
    paid = pd.concat([result["match"].assign(source="MATCH"),
                      result["onus"].assign(source="ON-US")],
                     ignore_index=True)
    if paid.empty:
        return paid, pd.DataFrame()
    detail = apply_mdr(paid)
    per_merchant = (detail.groupby(["merchant_id", "merchant_name",
                                    "merchant_criteria"], as_index=False)
                    .agg(trx=("amount", "size"),
                         amount=("amount", "sum"),
                         mdr=("mdr", "sum"),
                         net_to_merchant=("net_to_merchant", "sum"))
                    .sort_values("amount", ascending=False))
    per_merchant[["amount", "mdr", "net_to_merchant"]] = \
        per_merchant[["amount", "mdr", "net_to_merchant"]].round(2)
    return detail, per_merchant


def parse_number(text):
    """'1,234,567.89' -> 1234567.89, '-697,430.28' -> -697430.28"""
    return float(text.replace(",", ""))


def parse_settlement_form(path):
    """Read the NET SETTLEMENT value from a switch settlement form.

    Take the LAST number on that line (the closing balance), and keep the
    minus sign: the balance can be negative when refunds are bigger than
    payments. An early version dropped the minus and reported a debit as
    a credit.
    """
    with open(path, encoding="latin-1") as f:
        for line in f:
            if "NET SETTLEMENT" in line.upper():
                nums = _NUMBER.findall(line)
                if nums:
                    return parse_number(nums[-1])
    return None


def expected_per_switch(result):
    sw = result["switch_population"]
    return sw.groupby("switch")["amount"].sum().round(2).to_dict()


def check_forms(forms, expected, tolerance=config.SETTLEMENT_TOLERANCE):
    """forms: {switch: form_value}. Returns one row per switch."""
    rows = []
    for switch in sorted(set(forms) | set(expected)):
        form = forms.get(switch)
        ours = expected.get(switch, 0.0)
        if form is None:
            status, diff = "FORM MISSING", None
        else:
            diff = round(form - ours, 2)
            status = "OK" if abs(diff) <= tolerance else "MISMATCH"
        rows.append({"switch": switch, "form_net": form,
                     "recon_expected": ours, "difference": diff,
                     "status": status})
    return pd.DataFrame(rows)
