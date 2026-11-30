"""Run one business day end to end."""
import os
import time
from collections import OrderedDict

import pandas as pd

from . import fds, loaders, reconcile, settlement
from .duplicates import find_duplicates
from .report import write_report


def run(data_dir, out_dir="output", write_excel=True):
    t0 = time.perf_counter()
    p = lambda name: os.path.join(data_dir, name)  # noqa: E731

    internal = loaders.read_internal(p("internal.csv"))
    switching = loaders.read_switches(p("switch_a.csv"), p("switch_b.txt"))
    cutoff_prev = (loaders.read_internal(p("cutoff_prev.csv"))
                   if os.path.exists(p("cutoff_prev.csv")) else None)
    day = loaders.transaction_date(internal)
    t_load = time.perf_counter()

    result = reconcile.reconcile(internal, switching, cutoff_prev)
    dups = pd.concat([find_duplicates(internal, "internal"),
                      # check-status rows repeat a payment's RRN by design
                      find_duplicates(switching[switching["trx_code"] == "26"],
                                      "switch")], ignore_index=True)
    detail, per_merchant = settlement.settle_to_merchant(result)

    forms = {}
    for sw in ("A", "B"):
        f = p(f"settlement_switch_{sw.lower()}.txt")
        if os.path.exists(f):
            forms[sw] = settlement.parse_settlement_form(f)
    form_check = settlement.check_forms(
        forms, settlement.expected_per_switch(result))

    fds_hits, fds_score = fds.run_fds(internal, result)
    t_done = time.perf_counter()

    os.makedirs(out_dir, exist_ok=True)
    # Tomorrow's run needs today's cut-off list as input
    cutoff_path = os.path.join(out_dir, f"cutoff_from_{day}.csv")
    result["cutoff_next"][loaders.INTERNAL_COLS].to_csv(cutoff_path, index=False)

    summary = reconcile.summary(result)
    report_path = None
    if write_excel:
        sheets = OrderedDict([
            ("Summary", summary),
            ("Settlement Check", form_check),
            ("Settle to Merchant", per_merchant),
            ("Gantung", result["gantung"]),
            ("Issue", result["issue"]),
            ("Amount Mismatch", result["amount_mismatch"]),
            ("Cutoff Next", result["cutoff_next"]),
            ("Duplicates", dups),
            ("FDS Risk Score", fds_score),
        ])
        for name, df in fds_hits.items():
            sheets[f"FDS {name}"] = df
        sheets.update([
            ("Declined", result["declined"]),
            ("Check Status", result["check_status"]),
            ("On-Us", result["onus"]),
            ("Match Detail", detail),
        ])
        report_path = os.path.join(out_dir, f"recon_{day}.xlsx")
        csv_overflow = write_report(report_path, sheets)
    else:
        csv_overflow = {}

    return {
        "date": day,
        "rows_internal": len(internal),
        "rows_switch": len(switching),
        "result": result,
        "summary": summary,
        "duplicates": dups,
        "per_merchant": per_merchant,
        "form_check": form_check,
        "fds_hits": fds_hits,
        "fds_score": fds_score,
        "report_path": report_path,
        "cutoff_path": cutoff_path,
        "csv_overflow": csv_overflow,
        "seconds_load": round(t_load - t0, 2),
        "seconds_process": round(t_done - t_load, 2),
    }

