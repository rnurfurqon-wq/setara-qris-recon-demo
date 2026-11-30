"""Fraud Detection (FDS): simple, explainable rules on one day of data.

Every rule returns a small table of WHO to review and WHY. Nothing here says
"fraud". It says "needs review", and a person decides.

Rules
1. velocity      : one customer (CPAN) pays many times within seconds
2. structuring   : amounts just below a reporting threshold, repeated
3. round_amount  : many large round amounts from one customer
4. fanout        : one customer pays many different merchants in one day
5. gantung_ratio : a merchant with many "hanging" (GANTUNG) transactions

The real system has more rules, including some that compare today with the
last 90 days. Those are not part of this demo.
"""
import numpy as np
import pandas as pd

from . import config


def _cfg(key):
    return config.FDS[key]


def velocity(df):
    """Max number of payments by one CPAN inside any window of N seconds.

    Sliding window with searchsorted on sorted timestamps: one pass,
    fast on a million rows.
    """
    win, min_trx = _cfg("velocity_window_seconds"), _cfg("velocity_min_trx")
    ts = pd.to_datetime(df["created_date"], errors="coerce", format="ISO8601")
    d = pd.DataFrame({"cpan": df["cpan"], "_s": ts}).dropna()
    if d.empty:
        return pd.DataFrame()
    d["_s"] = d["_s"].astype("datetime64[s]").astype("int64")
    # only customers with enough payments can hit the rule
    counts = d["cpan"].value_counts()
    d = d[d["cpan"].isin(counts[counts >= min_trx].index)]
    d = d.sort_values(["cpan", "_s"])
    cpans, secs = d["cpan"].to_numpy(), d["_s"].to_numpy()
    starts = np.flatnonzero(np.r_[True, cpans[1:] != cpans[:-1]])
    ends = np.r_[starts[1:], len(cpans)]
    out = []
    for a, b in zip(starts, ends):
        seg = secs[a:b]
        left = np.searchsorted(seg, seg - win, side="left")
        best = int((np.arange(len(seg)) - left + 1).max())
        if best >= min_trx:
            out.append({"cpan": cpans[a], "max_trx_in_window": best,
                        "window_seconds": win, "total_trx": len(seg)})
    return pd.DataFrame(out)


def structuring(df):
    thr, margin = _cfg("structuring_threshold"), _cfg("structuring_margin")
    d = df[(df["amount"] >= thr - margin) & (df["amount"] < thr)]
    if d.empty:
        return pd.DataFrame()
    g = d.groupby("cpan").agg(trx=("amount", "size"),
                              total=("amount", "sum")).reset_index()
    return g[g["trx"] >= _cfg("structuring_min_count")]


def round_amount(df):
    unit = _cfg("round_amount_unit")
    d = df[(df["amount"] >= unit) & (df["amount"] % unit == 0)]
    if d.empty:
        return pd.DataFrame()
    g = d.groupby("cpan").agg(trx=("amount", "size"),
                              total=("amount", "sum")).reset_index()
    return g[g["trx"] >= _cfg("round_amount_min_count")]


def fanout(df):
    g = df.groupby("cpan").agg(merchants=("merchant_id", "nunique"),
                               trx=("amount", "size")).reset_index()
    return g[g["merchants"] >= _cfg("fanout_min_merchants")]


def gantung_ratio(switch_population):
    sw = switch_population
    if sw.empty:
        return pd.DataFrame()
    g = sw.groupby("merchant_id").agg(
        trx=("recon", "size"),
        gantung=("recon", lambda s: int((s == "GANTUNG").sum()))).reset_index()
    g["ratio"] = (g["gantung"] / g["trx"]).round(2)
    return g[(g["gantung"] >= _cfg("gantung_min_trx"))
             & (g["ratio"] >= _cfg("gantung_min_ratio"))]


CUSTOMER_RULES = {"velocity": velocity, "structuring": structuring,
                  "round_amount": round_amount, "fanout": fanout}


def risk_level(n_rules):
    for minimum, level in config.FDS_RISK_LEVELS:
        if n_rules >= minimum:
            return level
    return "NONE"


def run_fds(internal, result):
    """Return (hits per rule, risk score per customer)."""
    succ = internal[internal["status"] == "SUCCESS"].copy()
    hits = {name: rule(succ) for name, rule in CUSTOMER_RULES.items()}
    hits["gantung_ratio"] = gantung_ratio(result["switch_population"])

    flags = {}
    for name in CUSTOMER_RULES:
        for cpan in hits[name].get("cpan", []):
            flags.setdefault(cpan, []).append(name)
    score = pd.DataFrame(
        [{"cpan": c, "rules_hit": len(r), "rules": ", ".join(r),
          "risk": risk_level(len(r)), "note": "needs review"}
         for c, r in flags.items()],
        columns=["cpan", "rules_hit", "rules", "risk", "note"])
    score = score.sort_values(["rules_hit", "cpan"], ascending=[False, True])
    return hits, score.reset_index(drop=True)
