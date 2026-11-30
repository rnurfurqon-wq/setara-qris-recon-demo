"""Find duplicate transactions (same RRN + amount).

This module only DETECTS and REPORTS. It never deletes anything, because a
duplicate is usually a symptom of a wrong setup upstream (for example a wrong
issuer code), and that is what needs fixing.
"""
import pandas as pd


def make_key(df, rrn_col="rrn", amt_col="amount"):
    rrn = df[rrn_col].astype(str).str.strip()
    amt = pd.to_numeric(df[amt_col], errors="coerce").round().astype("Int64")
    return rrn + "|" + amt.astype(str)


def find_duplicates(df, source):
    """Return all rows that share a key, plus which columns differ.

    The "differs_in" column is the most useful part for the analyst:
    if only issuer_name differs, the issuer setup is wrong.
    """
    if df is None or len(df) == 0:
        return pd.DataFrame()
    d = df.copy()
    d["_key"] = make_key(d)
    counts = d["_key"].value_counts()
    dup_keys = counts[counts > 1].index
    if len(dup_keys) == 0:
        return pd.DataFrame()
    dup = d[d["_key"].isin(dup_keys)].copy()
    dup["dup_count"] = dup["_key"].map(counts)

    cols = [c for c in dup.columns if not c.startswith("_") and c != "dup_count"]
    varies = dup.astype({c: str for c in cols}).groupby("_key")[cols].nunique() > 1
    diff = varies.apply(lambda r: ", ".join(r.index[r]), axis=1)
    dup["differs_in"] = dup["_key"].map(diff)
    dup.insert(0, "source", source)
    return dup.sort_values(["_key"]).drop(columns="_key")
