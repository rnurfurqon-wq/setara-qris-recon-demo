"""Run the reconciliation on one day of data and print the result.

    python run_demo.py                        # sample_data/
    python run_demo.py --data big_data --no-excel
"""
import argparse

from qris_recon.pipeline import run


def rp(x):
    return f"Rp {x:,.0f}".replace(",", ".")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="sample_data")
    ap.add_argument("--out", default="output")
    ap.add_argument("--no-excel", action="store_true",
                    help="skip the Excel report (for speed tests)")
    a = ap.parse_args()

    r = run(a.data, a.out, write_excel=not a.no_excel)
    res = r["result"]
    print(f"Business date : {r['date']}")
    print(f"Rows read     : {r['rows_internal']:,} internal, "
          f"{r['rows_switch']:,} switch")
    print(f"Time          : load {r['seconds_load']}s, "
          f"process {r['seconds_process']}s\n")

    print(f"{'Category':<14}{'Count':>10}{'Amount':>22}")
    for _, s in r["summary"].iterrows():
        print(f"{s['category']:<14}{s['count']:>10,}{rp(s['amount']):>22}")

    print("\nThings to look at")
    print(f"- Duplicate payment removed before settlement : "
          f"{res['match_duplicates_removed']}")
    print(f"- Same RRN but different amount               : "
          f"{len(res['amount_mismatch'])}")
    print(f"- Yesterday's cut-off still missing           : "
          f"{len(res['cutoff_prev_failed'])}")

    print("\nSettlement form check")
    for _, f in r["form_check"].iterrows():
        diff = "" if f["difference"] is None else rp(f["difference"])
        print(f"- Switch {f['switch']}: form {rp(f['form_net'])} vs recon "
              f"{rp(f['recon_expected'])} -> {f['status']} {diff}")

    print("\nFDS (needs review, not a fraud verdict)")
    if r["fds_score"].empty:
        print("- nothing flagged")
    for _, s in r["fds_score"].head(10).iterrows():
        print(f"- CPAN {s['cpan']}: {s['risk']:<6} ({s['rules']})")
    g = r["fds_hits"]["gantung_ratio"]
    for _, s in g.iterrows():
        print(f"- Merchant {s['merchant_id']}: {s['gantung']} of {s['trx']} "
              f"switch payments are GANTUNG")

    if r["report_path"]:
        print(f"\nExcel report  : {r['report_path']}")
    print(f"Cut-off list  : {r['cutoff_path']} (input for tomorrow)")


if __name__ == "__main__":
    main()
