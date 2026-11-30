"""Reconciliation engine: our internal log vs the switch reports.

Match key: RRN + amount (both must be equal). The RRN is unique per payment.

Populations
- Internal: SUCCESS transactions that are not On-Us, PLUS yesterday's
  cut-off list (those were waiting for today's switch file).
- Switch:   status APP/SPN with payment code 26.
- On-Us (paid from our own wallet) never goes through a switch, so it is
  counted as settled directly and kept out of the matching.
- Check-status rows (code 36) are not payments. If they were left in, the
  same RRN would be counted twice. They get their own list.

Results
- MATCH        : in both sides
- GANTUNG      : switch says paid, we have no SUCCESS record ("hanging").
                 The money is coming, so the merchant must still be paid.
- CUTOFF_NEXT  : we have SUCCESS, switch does not have it yet, and the QR
                 expired late at night -> expected in tomorrow's switch file
- ISSUE        : we have SUCCESS, switch does not have it, no cut-off reason
                 -> needs investigation
- A row from yesterday's cut-off list that is STILL missing is always ISSUE.
  It is never pushed to "tomorrow" a second time.
"""
import numpy as np
import pandas as pd

from . import config
from .duplicates import make_key


def _seconds(hhmmss):
    h, m, s = (int(x) for x in hhmmss.split(":"))
    return h * 3600 + m * 60 + s


def reconcile(internal, switching, cutoff_prev=None):
    intern = internal.copy()
    sw = switching.copy()
    intern["key"] = make_key(intern)
    sw["key"] = make_key(sw)
    sw["trx_code"] = sw["trx_code"].astype(str)

    is_onus = intern["issuer_name"].astype(str).str.upper().str.contains(
        config.ONUS_ISSUER_KEYWORD.upper(), regex=False)
    success = intern["status"] == "SUCCESS"
    onus = intern[success & is_onus].copy()
    pop = intern[success & ~is_onus].copy()
    pop["from_cutoff"] = False

    if cutoff_prev is not None and len(cutoff_prev):
        co = cutoff_prev.copy()
        co["key"] = make_key(co)
        co["from_cutoff"] = True
        pop = pd.concat([pop, co], ignore_index=True)

    sw_ok = sw[sw["trx_status"].isin(config.SWITCH_OK_STATUS)
               & (sw["trx_code"] == config.CODE_PAYMENT)].copy()

    matched_keys = set(pop["key"]) & set(sw_ok["key"])
    pop["recon"] = np.where(pop["key"].isin(matched_keys), "MATCH", "UNMATCHED")
    sw_ok["recon"] = np.where(sw_ok["key"].isin(matched_keys), "MATCH", "GANTUNG")

    # --- unmatched internal: cut-off for tomorrow, or a real issue? ---
    un = pop["recon"] == "UNMATCHED"
    expired = pd.to_datetime(pop["expired_date"], errors="coerce", format="ISO8601")
    created = pd.to_datetime(pop["created_date"], errors="coerce", format="ISO8601")
    sec = expired.dt.hour * 3600 + expired.dt.minute * 60 + expired.dt.second
    late = sec > _seconds(config.CUTOFF_AFTER)
    past_midnight = expired.dt.normalize() > created.dt.normalize()
    is_cutoff = (late | past_midnight) & ~pop["from_cutoff"].astype(bool)
    pop.loc[un, "recon"] = np.where(is_cutoff[un], "CUTOFF_NEXT", "ISSUE")

    # --- one payment recorded twice internally (e.g. two issuer brands) ---
    # Without this the merchant would be paid twice.
    matched = pop[pop["recon"] == "MATCH"]
    matched_unique = matched.drop_duplicates(subset="key", keep="first")

    # --- same RRN, different amount: a very common real-world cause ---
    issue = pop[pop["recon"] == "ISSUE"]
    gantung = sw_ok[sw_ok["recon"] == "GANTUNG"]
    amount_mismatch = issue.merge(
        gantung[["rrn", "amount", "switch"]].rename(
            columns={"amount": "switch_amount"}),
        on="rrn", how="inner")
    if len(amount_mismatch):
        amount_mismatch["difference"] = (
            amount_mismatch["switch_amount"] - amount_mismatch["amount"])

    return {
        "match": matched_unique,
        "match_duplicates_removed": len(matched) - len(matched_unique),
        "onus": onus,
        "gantung": gantung,
        "cutoff_next": pop[pop["recon"] == "CUTOFF_NEXT"],
        "issue": issue,
        "cutoff_prev_failed": issue[issue["from_cutoff"].astype(bool)],
        "amount_mismatch": amount_mismatch,
        "declined": sw[(sw["trx_status"] == config.SWITCH_DECLINED_STATUS)
                       & (sw["trx_code"] != config.CODE_CHECK_STATUS)],
        "check_status": sw[sw["trx_code"] == config.CODE_CHECK_STATUS],
        "internal_population": pop,
        "switch_population": sw_ok,
    }


def summary(result):
    rows = [
        ("MATCH", result["match"]),
        ("ON-US", result["onus"]),
        ("GANTUNG", result["gantung"]),
        ("CUTOFF_NEXT", result["cutoff_next"]),
        ("ISSUE", result["issue"]),
        ("DECLINED", result["declined"]),
        ("CHECK_STATUS", result["check_status"]),
    ]
    return pd.DataFrame(
        [{"category": name, "count": len(df),
          "amount": float(pd.to_numeric(df["amount"]).sum()) if len(df) else 0.0}
         for name, df in rows])
