# SETARA — QRIS Reconciliation & Fraud Check (Demo)

![tests](https://github.com/rnurfurqon-wq/setara-qris-recon-demo/actions/workflows/tests.yml/badge.svg)

A daily reconciliation engine for QRIS payments. It compares our own
transaction log with the reports from the QRIS switches, sorts every payment
into a clear bucket (matched, hanging, cut-off, issue…), calculates what each
merchant should receive, checks the switch settlement forms, and flags
customers that need a fraud review.

I built the real version (SETARA) for the Operations team at a Bank
Indonesia–licensed payment company. **This repo is a clean demo.** The
merchants, banks, customers, RRNs, file layouts and thresholds here are all
fictional. No company code, credentials, endpoints or customer data are
included.

## The problem

Every morning the team had to prove that every QRIS payment of the day before
was really paid, by the right switch, for the right amount, before money went
out to the merchants. The inputs came from many places (our database, two
switches in different file formats, yesterday's leftovers) and a big day had
more than a million transactions. Done in Excel, it took hours, and small
mistakes were easy to miss.

## The result (real project)

| | Before | After |
|---|---|---|
| Daily processing | 3–4 hours | **1–2 hours** (most of it is waiting for files) |
| Transactions per day | – | up to **1.3 million** |
| Merchants | – | **10,000+** |
| Human error | – | **−80%** |

This demo runs a fictional day of **1.3 million rows in about 20 seconds**
(without the Excel report). The CI job below does it on every push.

## How it works

```mermaid
flowchart LR
    A[Internal log<br/>our database] --> D
    B[Switch A report<br/>CSV] --> D
    C[Switch B report<br/>fixed-width text] --> D
    Y[Yesterday's<br/>cut-off list] --> D
    D[1. Reconcile<br/>key = RRN + amount] --> E[2. Settle to merchant<br/>MDR by rule version]
    D --> F[3. Check settlement<br/>forms per switch]
    D --> G[4. FDS rules<br/>needs review]
    E --> H[Excel report<br/>+ tomorrow's cut-off list]
    F --> H
    G --> H
```

**Every payment ends in one bucket:**

| Bucket | Meaning | What happens |
|---|---|---|
| MATCH | In our log and in the switch report, same RRN and amount | Paid to the merchant |
| ON-US | Paid from our own wallet, never goes through a switch | Paid to the merchant |
| GANTUNG ("hanging") | Switch says paid, we have no success record | Checked, then paid to the merchant |
| CUTOFF_NEXT | We say paid, switch does not have it yet, QR expired late at night | Saved to a list for tomorrow's run |
| ISSUE | We say paid, switch does not have it, no good reason | Investigation |
| DECLINED / CHECK_STATUS | Declined by the switch / status inquiry (not a payment) | Separate lists |

## Things I learned the hard way

- **Match on RRN *and* amount.** The same RRN with a different amount is a
  real case. Matching on RRN only would hide it. The demo lists these pairs
  in their own sheet, with the difference.
- **One payment, two records.** A wrong issuer setup once wrote the same
  payment twice with two bank brand names. Without a dedup step the merchant
  would be **paid twice**. The engine now pays each RRN+amount once, and a
  separate report shows the duplicates and *which column differs*, so the
  root cause can be fixed. It never deletes data silently.
- **Cut-off can wait one day, not two.** Payments near midnight appear in
  the next day's switch file, so they are carried over. But if a carried-over
  payment is still missing the next day, it becomes an ISSUE. It is never
  pushed again.
- **Status checks are not payments.** Switch files also contain status
  inquiry rows with the same RRN. If they stay in, one payment counts twice.
- **One place for MDR rates.** The 0.7% rate was once written in ten files.
  Changing a rule meant ten edits, and missing one gave reports that
  disagreed, with no error. Now all MDR math goes through one module, and
  rules have an **effective date**, so re-running an old month gives the same
  numbers as before.
- **Keep the minus sign.** A settlement balance can be negative. An early
  parser dropped the minus and showed a debit as a credit.
- **Check the trailer.** Switch files end with a row count. If a download is
  cut off, the count does not match and the run stops, instead of producing
  a report that looks fine but is missing rows.
- **Name outputs by the data date, not today's date.** Re-running last
  Tuesday's files must still give "Tuesday" reports.
- **FDS says "needs review", not "fraud".** Each rule explains why it fired,
  and a person decides.

## Run the demo

```bash
pip install -r requirements.txt
python run_demo.py
pytest -q
```

Output (one fictional day, 338 internal rows):

```
Category           Count                Amount
MATCH                281        Rp 150.453.000
ON-US                 41         Rp 17.188.500
GANTUNG                4            Rp 349.500
CUTOFF_NEXT            3            Rp 278.000
ISSUE                  3            Rp 261.000
DECLINED               3            Rp 180.000
CHECK_STATUS           7          Rp 3.114.500

Things to look at
- Duplicate payment removed before settlement : 1
- Same RRN but different amount               : 1
- Yesterday's cut-off still missing           : 1

Settlement form check
- Switch A: form Rp 94.289.000 vs recon Rp 94.289.000 -> OK Rp 0
- Switch B: form Rp 56.488.500 vs recon Rp 56.513.500 -> MISMATCH Rp -25.000

FDS (needs review, not a fraud verdict)
- CPAN 9360000000000005: HIGH   (velocity, round_amount, fanout)
- CPAN 9360000000000001: LOW    (velocity)
- CPAN 9360000000000002: LOW    (structuring)
- CPAN 9360000000000003: LOW    (round_amount)
- CPAN 9360000000000004: LOW    (fanout)
- Merchant M000000020: 2 of 3 switch payments are GANTUNG
```

The Excel file `output/recon_2026-09-14.xlsx` has one sheet per bucket, plus
Settle to Merchant, Settlement Check, Duplicates and the FDS sheets.
`output/cutoff_from_2026-09-14.csv` is the input for the next day.

**Try a real-size day:**

```bash
python generate_data.py --rows 1300000 --out big_data
python run_demo.py --data big_data --no-excel
```

### The planted cases

The sample day is random normal traffic plus hand-made cases (IDs start with
`X`) so every rule has something to find:

| Case | Expected result |
|---|---|
| QR expires after midnight / after 23:30 | CUTOFF_NEXT |
| Success in our log, nothing in the switch | ISSUE |
| Same RRN, switch amount +Rp 1,000 | ISSUE + GANTUNG + amount mismatch |
| 3 rows from yesterday's cut-off, 2 arrive | 2 MATCH, 1 ISSUE |
| Same payment twice with two bank brands | Paid once, shown in Duplicates |
| Two status-check rows for one payment | Not counted as payments |
| Switch B form is Rp 25,000 short | Settlement MISMATCH |
| 5 payments in 50 seconds | FDS velocity |
| Rp 4.95–4.99 million, three times | FDS structuring |
| 5 × Rp 1,000,000 in 40 s to 5 merchants | 3 rules → HIGH |

## FDS rules in this demo

| Rule | Looks for |
|---|---|
| velocity | One customer (CPAN) paying many times within seconds |
| structuring | Amounts just below a reporting threshold, repeated |
| round_amount | Many large round amounts from one customer |
| fanout | One customer paying many different merchants in a day |
| gantung_ratio | A merchant with a high share of hanging payments |

Risk = number of rules hit (1 LOW, 2 MEDIUM, 3+ HIGH). All thresholds are in
`qris_recon/config.py` and are **demo values**, not production values.

## Project structure

```
qris_recon/
  loaders.py      read internal CSV, switch CSV, fixed-width switch file
  reconcile.py    matching and buckets
  duplicates.py   duplicate detection with "which column differs"
  mdr.py          MDR rules with effective dates (vectorized)
  settlement.py   settle to merchant + settlement form check
  fds.py          fraud review rules + risk score
  report.py       Excel output (big sheets go to CSV)
  pipeline.py     runs one day end to end
  config.py       all rules and thresholds in one place
generate_data.py  fictional data generator (any size)
sample_data/      one fictional day
tests/            pytest
```

## About the real version

The real SETARA also downloads the files by itself (SFTP, email, Metabase,
web admin), handles disputes and chargebacks, generates the settlement
files, builds a daily dashboard and a monthly tax support report, compares
today with the last 90 days for FDS, and sends the results by email and chat.
It runs from a desktop app with a scheduler. Those parts stay inside the
company.

## My role

Product owner and validator. I own the daily reconciliation process, so I
wrote the business rules, built the tool with an AI coding assistant, and
checked every version against the real daily numbers until they matched.

**Stack:** Python · pandas · NumPy · openpyxl · pytest · GitHub Actions

---

Rizal Nur Furqon · [LinkedIn](https://www.linkedin.com/in/rizalnurfurqon/) · [Portfolio](https://rizalnurfurqon.pythonanywhere.com)
