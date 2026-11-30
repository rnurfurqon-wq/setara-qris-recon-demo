"""MDR calculation. The ONLY place where MDR rates are applied.

In the real system the 0.7% rate was once written as a plain number in ten
different files. Changing a rule meant editing ten places, and missing one
gave reports that disagreed with each other without any error. Now every
calculation goes through this module, and the rates live in config.py.
"""
import datetime as dt

import numpy as np
import pandas as pd

from . import config


def _to_date(value):
    if value is None:
        return None
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def rule_for(trx_date, rules=None):
    """Pick the rule version that was valid on the transaction date.

    An unreadable date uses the OLDEST rule. Guessing the newest rule could
    silently change historical reports; the old rule is the safe choice.
    """
    rules = sorted(rules or config.MDR_RULES, key=lambda r: r["effective_from"])
    d = _to_date(trx_date)
    if d is None:
        return rules[0]
    chosen = rules[0]
    for r in rules:
        if d >= dt.date.fromisoformat(r["effective_from"]):
            chosen = r
    return chosen


def mdr_rate(amount, criteria, trx_date, rules=None):
    r = rule_for(trx_date, rules)
    if str(criteria or "").strip().upper() == "UMI":
        return 0.0 if amount <= r["umi_free_up_to"] else r["umi_rate"]
    return r["general_rate"]


def apply_mdr(df, amount_col="amount", criteria_col="merchant_criteria",
              date_col="created_date", rules=None):
    """Add mdr_rate, mdr and net_to_merchant columns (vectorized).

    Same logic as mdr_rate(), but fast enough for a million rows.
    """
    rules = sorted(rules or config.MDR_RULES, key=lambda r: r["effective_from"])
    out = df.copy()
    amount = pd.to_numeric(out[amount_col], errors="coerce").fillna(0)
    dates = pd.to_datetime(out[date_col], errors="coerce", format="ISO8601")
    is_umi = out[criteria_col].astype(str).str.strip().str.upper() == "UMI"

    rate = pd.Series(np.nan, index=out.index)
    for r in rules:   # later rules overwrite earlier ones
        valid = dates >= pd.Timestamp(r["effective_from"])
        if r is rules[0]:
            valid = valid | dates.isna()     # unreadable date -> oldest rule
        r_rate = np.where(is_umi,
                          np.where(amount <= r["umi_free_up_to"], 0.0, r["umi_rate"]),
                          r["general_rate"])
        rate = rate.where(~valid, pd.Series(r_rate, index=out.index))
    # dates before the first rule also use the oldest rule
    first = rules[0]
    fallback = np.where(is_umi,
                        np.where(amount <= first["umi_free_up_to"], 0.0, first["umi_rate"]),
                        first["general_rate"])
    rate = rate.fillna(pd.Series(fallback, index=out.index))

    out["mdr_rate"] = rate.astype(float)
    out["mdr"] = (amount * out["mdr_rate"]).round(2)
    out["net_to_merchant"] = (amount - out["mdr"]).round(2)
    return out
