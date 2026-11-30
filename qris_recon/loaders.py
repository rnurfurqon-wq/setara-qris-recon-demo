"""Read the three daily inputs.

- internal.csv       : our own transaction log (from the payment app database)
- switch_a.csv       : report from switch A (CSV)
- switch_b.txt       : report from switch B (fixed-width text, header + trailer)
- cutoff_prev.csv    : yesterday's cut-off list, produced by yesterday's run

Switch B layout is invented for this demo, but it works like real switch files:
fixed positions, amount in cents without a decimal point, and a trailer line
with the row count.
"""
import datetime as dt

import pandas as pd

INTERNAL_COLS = ["trx_id", "rrn", "amount", "status", "created_date",
                 "expired_date", "issuer_name", "merchant_id",
                 "merchant_name", "merchant_criteria", "cpan"]

SWITCH_COLS = ["rrn", "amount", "trx_status", "trx_code", "trx_time",
               "merchant_id", "issuer", "switch"]

# (name, start, length)
SWITCH_B_LAYOUT = [
    ("rrn", 1, 12),
    ("amount_cents", 13, 15),
    ("trx_status", 28, 3),
    ("trx_code", 31, 2),
    ("trx_time", 33, 14),
    ("merchant_id", 47, 10),
    ("issuer", 57, 20),
]


class FileFormatError(ValueError):
    pass


def read_internal(path):
    df = pd.read_csv(path, dtype={"rrn": str, "trx_id": str, "cpan": str,
                                  "merchant_id": str})
    missing = [c for c in INTERNAL_COLS if c not in df.columns]
    if missing:
        raise FileFormatError(f"{path}: missing columns {missing}")
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
    return df


def read_switch_a(path):
    df = pd.read_csv(path, dtype=str)
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
    df["switch"] = "A"
    return df[SWITCH_COLS]


def parse_switch_b_line(line):
    row = {}
    for name, start, length in SWITCH_B_LAYOUT:
        row[name] = line[start:start + length].strip()
    return row


def read_switch_b(path):
    rows, trailer_count = [], None
    with open(path, encoding="latin-1") as f:
        for line in f:
            line = line.rstrip("\r\n")
            if not line:
                continue
            kind = line[0]
            if kind == "D":
                rows.append(parse_switch_b_line(line))
            elif kind == "T":
                trailer_count = int(line[1:].strip())
    # The trailer tells how many detail rows the file should have.
    # A cut-off download (network drop) is caught here, not in the totals.
    if trailer_count is None:
        raise FileFormatError(f"{path}: no trailer line (file may be cut off)")
    if trailer_count != len(rows):
        raise FileFormatError(
            f"{path}: trailer says {trailer_count} rows, found {len(rows)}")
    df = pd.DataFrame(rows, columns=[n for n, _, _ in SWITCH_B_LAYOUT])
    df["amount"] = pd.to_numeric(df.pop("amount_cents"), errors="coerce") / 100
    df["trx_time"] = pd.to_datetime(df["trx_time"], format="%Y%m%d%H%M%S",
                                    errors="coerce").dt.strftime("%Y-%m-%d %H:%M:%S")
    df["switch"] = "B"
    return df[SWITCH_COLS]


def read_switches(path_a, path_b):
    return pd.concat([read_switch_a(path_a), read_switch_b(path_b)],
                     ignore_index=True)


def transaction_date(internal, col="created_date"):
    """The business date of the data = the most common created date.

    Not today's date: when you re-run last Tuesday's files, the output must
    still be named after last Tuesday. Not the first row either: a few
    carried-over cut-off rows can come from another day.
    """
    s = pd.to_datetime(internal[col], errors="coerce", format="ISO8601").dt.date.dropna()
    return s.mode().iloc[0] if len(s) else dt.date.today()
