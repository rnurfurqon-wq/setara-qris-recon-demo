"""Generate one fictional business day of QRIS data.

    python generate_data.py                      # small sample (sample_data/)
    python generate_data.py --rows 1300000 --out big_data   # real-size day

Everything is random or invented: merchants, banks, RRNs, customers (CPAN).
On top of the normal transactions, a fixed set of "special cases" is added so
every rule of the engine has something to find. Their IDs start with "X".
"""
import argparse
import datetime as dt
import os

import numpy as np
import pandas as pd

DAY = dt.date(2026, 9, 14)

MERCHANTS = [  # id, name, criteria (UMI micro, UKE small, UME medium, UBE large)
    ("M000000001", "Warung Bu Sari", "UMI"),
    ("M000000002", "Kopi Senja Kita", "UMI"),
    ("M000000003", "Bakso Mas Joko", "UMI"),
    ("M000000004", "Toko Kelontong Berkah", "UMI"),
    ("M000000005", "Laundry Wangi", "UKE"),
    ("M000000006", "Apotek Sehat Selalu", "UKE"),
    ("M000000007", "Bengkel Motor Jaya", "UKE"),
    ("M000000008", "Roti Pagi Hari", "UKE"),
    ("M000000009", "Minimarket Sejahtera", "UME"),
    ("M000000010", "Elektronik Maju", "UBE"),
    ("M000000011", "Restoran Padang Sederhana Rasa", "UME"),
    ("M000000012", "Salon Cantik Ayu", "UMI"),
    ("M000000013", "Fotokopi Cepat", "UMI"),
    ("M000000014", "Pet Shop Kucing Manis", "UKE"),
    ("M000000015", "Toko Buku Pelangi", "UKE"),
    ("M000000016", "Klinik Gigi Senyum", "UME"),
    ("M000000017", "Sate Pak Kumis", "UMI"),
    ("M000000018", "Distro Anak Muda", "UKE"),
    ("M000000019", "Futsal Arena 99", "UME"),
    ("M000000020", "Toko Fiktif Jaya", "UKE"),   # used only by special cases
]
NORMAL_MERCHANTS = MERCHANTS[:19]
ISSUERS = ["BANK NUSANTARA", "BANK SAMUDRA", "BANK PELITA", "E-WALLET KITA",
           "DOMPET RAKYAT"]
ONUS = "DEMOPAY WALLET"


def ts(day, seconds):
    return (dt.datetime.combine(day, dt.time()) + dt.timedelta(seconds=int(seconds)))


def fmt(t):
    return t.strftime("%Y-%m-%d %H:%M:%S")


def normal_day(n, rng, day=DAY):
    """n normal transactions, fully vectorized (fast for 1.3M rows)."""
    m_idx = rng.integers(0, len(NORMAL_MERCHANTS), n)
    merchants = np.array(NORMAL_MERCHANTS)[m_idx]
    # unique 12-digit RRNs: evenly spaced slots + a random offset inside each
    step = 600_000_000_000 // n
    rrn = (100_000_000_000 + np.arange(n) * step
           + rng.integers(0, step, n)).astype("int64")
    rrn = rng.permutation(rrn)
    amount = (rng.integers(2, 1900, n) * 500).astype(float)   # 1k .. 950k
    secs = np.sort(rng.integers(6 * 3600, 22 * 3600, n))
    created = pd.Timestamp(day) + pd.to_timedelta(secs, unit="s")
    expired = created + pd.Timedelta(minutes=5)
    issuer = np.where(rng.random(n) < 0.10, ONUS,
                      np.array(ISSUERS)[rng.integers(0, len(ISSUERS), n)])
    status = np.where(rng.random(n) < 0.97, "SUCCESS", "FAILED")
    cpan_pool = max(n, 1000) * 20
    cpan = (9360_0000_0000_0000 + 1000 + rng.integers(0, cpan_pool, n)).astype(str)
    df = pd.DataFrame({
        "trx_id": [f"T{i:09d}" for i in range(1, n + 1)],
        "rrn": rrn.astype(str),
        "amount": amount,
        "status": status,
        "created_date": created.strftime("%Y-%m-%d %H:%M:%S"),
        "expired_date": expired.strftime("%Y-%m-%d %H:%M:%S"),
        "issuer_name": issuer,
        "merchant_id": merchants[:, 0],
        "merchant_name": merchants[:, 1],
        "merchant_criteria": merchants[:, 2],
        "cpan": cpan,
    })
    return df


def switch_rows_for(internal, rng):
    """Switch view of successful, non On-Us internal payments."""
    ok = internal[(internal["status"] == "SUCCESS")
                  & (internal["issuer_name"] != ONUS)]
    sw = pd.DataFrame({
        "rrn": ok["rrn"].values,
        "amount": ok["amount"].values,
        "trx_status": np.where(rng.random(len(ok)) < 0.9, "APP", "SPN"),
        "trx_code": "26",
        "trx_time": ok["created_date"].values,
        "merchant_id": ok["merchant_id"].values,
        "issuer": ok["issuer_name"].values,
        "switch": np.where(rng.random(len(ok)) < 0.55, "A", "B"),
    })
    return sw


def merchant(mid):
    return next(m for m in MERCHANTS if m[0] == mid)


def row(trx_id, rrn, amount, created, mid, cpan, status="SUCCESS",
        issuer="BANK NUSANTARA", expire_minutes=5):
    _, name, crit = merchant(mid)
    return {"trx_id": trx_id, "rrn": rrn, "amount": float(amount),
            "status": status, "created_date": fmt(created),
            "expired_date": fmt(created + dt.timedelta(minutes=expire_minutes)),
            "issuer_name": issuer, "merchant_id": mid, "merchant_name": name,
            "merchant_criteria": crit, "cpan": cpan}


def sw_row(r, switch="A", status="APP", code="26", amount=None):
    return {"rrn": r["rrn"], "amount": float(amount if amount is not None else r["amount"]),
            "trx_status": status, "trx_code": code, "trx_time": r["created_date"],
            "merchant_id": r["merchant_id"], "issuer": r["issuer_name"],
            "switch": switch}


def special_cases(day=DAY):
    """Hand-made cases. Returns (internal rows, switch rows, cutoff_prev rows)."""
    I, S, C = [], [], []
    t = lambda h, m, s=0: ts(day, h * 3600 + m * 60 + s)  # noqa: E731

    # GANTUNG: switch paid, we have no record (merchant 20 -> FDS gantung ratio)
    m20 = row("XG-REF", "990000000001", 75_000, t(10, 5), "M000000020", "9360000000000901")
    I.append(m20); S.append(sw_row(m20, "A"))                      # 1 normal match
    for i, amt in enumerate([120_000, 45_500], start=2):
        g = row("-", f"99000000000{i}", amt, t(11, 10 + i), "M000000020",
                "9360000000000902")
        S.append(sw_row(g, "B"))                                    # only in switch
    g = row("-", "990000000004", 33_000, t(15, 40), "M000000003", "9360000000000903")
    S.append(sw_row(g, "A", status="SPN"))

    # CUTOFF_NEXT: QR expires after midnight / after 23:30, not in switch today
    I.append(row("XC-1", "991000000001", 50_000, t(23, 58, 10), "M000000001",
                 "9360000000000911"))
    I.append(row("XC-2", "991000000002", 210_000, t(23, 59, 30), "M000000009",
                 "9360000000000912"))
    I.append(row("XC-3", "991000000003", 18_000, t(23, 26), "M000000017",
                 "9360000000000913", expire_minutes=10))           # expires 23:36

    # ISSUE: we say SUCCESS, switch has nothing, no cut-off reason
    I.append(row("XI-1", "992000000001", 64_000, t(14, 0), "M000000006",
                 "9360000000000921"))

    # Same RRN, different amount -> ISSUE on our side + GANTUNG on switch side
    a = row("XA-1", "992000000002", 150_000, t(13, 15), "M000000011", "9360000000000922")
    I.append(a); S.append(sw_row(a, "A", amount=151_000))

    # Yesterday's cut-off list: two arrive today, one is still missing
    y = day - dt.timedelta(days=1)
    ty = lambda h, m, s=0: ts(y, h * 3600 + m * 60 + s)  # noqa: E731
    c1 = row("XY-1", "993000000001", 88_000, ty(23, 57), "M000000002", "9360000000000931")
    c2 = row("XY-2", "993000000002", 125_000, ty(23, 58), "M000000008", "9360000000000932")
    c3 = row("XY-3", "993000000003", 47_000, ty(23, 59), "M000000013", "9360000000000933")
    C += [c1, c2, c3]
    S += [sw_row(c1, "B"), sw_row(c2, "B")]

    # One payment recorded twice internally with two issuer brands
    d1 = row("XD-1", "994000000001", 99_000, t(9, 30), "M000000005", "9360000000000941",
             issuer="BANK PELITA")
    d2 = dict(d1, trx_id="XD-2", issuer_name="BANK PELITA SYARIAH")
    I += [d1, d2]; S.append(sw_row(d1, "A"))

    # Declined by the switch (our side also FAILED)
    for i in range(1, 4):
        r = row(f"XR-{i}", f"995000000{i:03d}", 30_000 * i, t(16, i), "M000000007",
                f"936000000000095{i}", status="FAILED")
        I.append(r); S.append(sw_row(r, "B", status="DEC"))

    # Check-status (code 36) rows for a payment that matched. Must not double count.
    k = row("XK-1", "996000000001", 72_500, t(12, 0), "M000000004", "9360000000000961")
    I.append(k); S.append(sw_row(k, "A"))
    S.append(sw_row(k, "A", code="36")); S.append(sw_row(k, "A", code="36"))

    # MDR examples
    I.append(row("XM-1", "997000000001", 80_000, t(8, 0), "M000000012", "9360000000000971"))
    I.append(row("XM-2", "997000000002", 600_000, t(8, 5), "M000000012", "9360000000000972"))
    I.append(row("XM-3", "997000000003", 50_000, t(8, 10), "M000000014", "9360000000000973"))
    for r in I[-3:]:
        S.append(sw_row(r, "A"))

    # On-Us example: our own wallet, no switch
    I.append(row("XO-1", "998000000001", 40_000, t(7, 45), "M000000001",
                 "9360000000000981", issuer=ONUS))

    # FDS: velocity (5 payments in 50 seconds)
    for i in range(5):
        r = row(f"XF-V{i+1}", f"999100000{i+1:03d}", 25_000, t(19, 0, i * 12),
                "M000000002", "9360000000000001")
        I.append(r); S.append(sw_row(r, "B"))
    # FDS: structuring (just under 5,000,000, three times)
    for i, amt in enumerate([4_950_000, 4_975_000, 4_990_000]):
        r = row(f"XF-S{i+1}", f"999200000{i+1:03d}", amt, t(20, i * 20),
                "M000000010", "9360000000000002")
        I.append(r); S.append(sw_row(r, "A"))
    # FDS: round amounts
    for i, amt in enumerate([2_000_000, 3_000_000, 7_000_000]):
        r = row(f"XF-R{i+1}", f"999300000{i+1:03d}", amt, t(17, i * 30),
                "M000000010", "9360000000000003")
        I.append(r); S.append(sw_row(r, "A"))
    # FDS: fan-out to 6 merchants
    for i in range(6):
        r = row(f"XF-F{i+1}", f"999400000{i+1:03d}", 15_000 + i * 1000, t(9, i * 25),
                NORMAL_MERCHANTS[i][0], "9360000000000004")
        I.append(r); S.append(sw_row(r, "B"))
    # FDS: three rules at once -> HIGH (5 x 1,000,000 in 40 s to 5 merchants)
    for i in range(5):
        r = row(f"XF-H{i+1}", f"999500000{i+1:03d}", 1_000_000, t(21, 0, i * 10),
                NORMAL_MERCHANTS[10 + i][0], "9360000000000005")
        I.append(r); S.append(sw_row(r, "A"))

    return pd.DataFrame(I), pd.DataFrame(S), pd.DataFrame(C)


def write_switch_b(df, path, day=DAY):
    with open(path, "w", encoding="latin-1", newline="\n") as f:
        f.write(f"H{day:%Y%m%d}SWITCHB DAILY QR ACQUIRER REPORT (FICTIONAL)\n")
        times = pd.to_datetime(df["trx_time"]).dt.strftime("%Y%m%d%H%M%S")
        cents = (df["amount"] * 100).round().astype("int64")
        lines = ("D" + df["rrn"].str.ljust(12) + cents.astype(str).str.zfill(15)
                 + df["trx_status"].str.ljust(3) + df["trx_code"].str.ljust(2)
                 + times + df["merchant_id"].str.ljust(10)
                 + df["issuer"].str.slice(0, 20).str.ljust(20))
        f.write("\n".join(lines) + "\n")
        f.write(f"T{len(df):09d}\n")


def write_form(path, switch, net, day=DAY):
    with open(path, "w", encoding="latin-1") as f:
        f.write(f"SWITCH {switch} - DAILY SETTLEMENT FORM (FICTIONAL)\n")
        f.write(f"SETTLEMENT DATE : {day:%Y-%m-%d}\n")
        f.write("MEMBER          : DEMOPAY ACQUIRER\n")
        f.write("-" * 72 + "\n")
        f.write(f"{'DESCRIPTION':<22}{'DEBIT':>16}{'CREDIT':>17}{'BALANCE':>17}\n")
        f.write(f"{'TOTAL PAYMENT':<22}{0:>16,.2f}{net:>17,.2f}{net:>17,.2f}\n")
        f.write(f"{'NET SETTLEMENT':<22}{0:>16,.2f}{net:>17,.2f}{net:>17,.2f}\n")


def generate(out_dir, rows=300, seed=7, form_b_gap=25_000.0):
    rng = np.random.default_rng(seed)
    internal = normal_day(rows, rng)
    switch = switch_rows_for(internal, rng)
    # some payments also get check-status (code 36) rows in the switch file
    extra36 = switch.sample(frac=0.02, random_state=seed).assign(trx_code="36")
    si, ss, sc = special_cases()
    internal = pd.concat([internal, si], ignore_index=True)
    switch = pd.concat([switch, extra36, ss], ignore_index=True)
    switch = switch.sample(frac=1.0, random_state=seed).reset_index(drop=True)

    os.makedirs(out_dir, exist_ok=True)
    internal.to_csv(os.path.join(out_dir, "internal.csv"), index=False)
    sc.to_csv(os.path.join(out_dir, "cutoff_prev.csv"), index=False)
    a = switch[switch["switch"] == "A"].drop(columns="switch")
    b = switch[switch["switch"] == "B"].drop(columns="switch")
    a.to_csv(os.path.join(out_dir, "switch_a.csv"), index=False)
    write_switch_b(b, os.path.join(out_dir, "switch_b.txt"))

    ok = switch[switch["trx_status"].isin(["APP", "SPN"]) & (switch["trx_code"] == "26")]
    net = ok.groupby("switch")["amount"].sum().round(2)
    write_form(os.path.join(out_dir, "settlement_switch_a.txt"), "A", net.get("A", 0.0))
    # Switch B deducted something we did not expect -> the check must catch it
    write_form(os.path.join(out_dir, "settlement_switch_b.txt"), "B",
               net.get("B", 0.0) - form_b_gap)
    return len(internal), len(switch)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rows", type=int, default=300, help="normal transactions")
    ap.add_argument("--out", default="sample_data")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    n_int, n_sw = generate(a.out, a.rows, a.seed)
    print(f"Wrote {n_int:,} internal rows and {n_sw:,} switch rows to {a.out}/")
