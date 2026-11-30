"""All business rules and thresholds in one place.

Every number here is a DEMO value. They are close enough to real QRIS work to
make the demo realistic, but they are not the values of any real company.
"""

# Our own wallet. Payments from our wallet to our merchants never go through
# a switch ("On-Us"), so they are not reconciled against switch files.
ONUS_ISSUER_KEYWORD = "DEMOPAY"

# Switch statuses and transaction codes
SWITCH_OK_STATUS = ("APP", "SPN")   # both mean the payment succeeded
SWITCH_DECLINED_STATUS = "DEC"
CODE_PAYMENT = "26"
CODE_CHECK_STATUS = "36"            # status inquiry, not a payment

# A QR that expires after this time (or after midnight) is "cut-off":
# the switch will report it in tomorrow's file, not today's.
CUTOFF_AFTER = "23:30:00"

# Settlement form vs our own calculation: differences up to this amount
# (rupiah) are rounding, anything above is a real mismatch.
SETTLEMENT_TOLERANCE = 1_000.0

# MDR (Merchant Discount Rate) rules, versioned by effective date.
# Old transactions keep the rule that was valid on their date, so re-running
# an old month gives exactly the same numbers as before.
# Demo values inspired by public QRIS MDR rules. Not legal advice.
MDR_RULES = [
    {   # version 1
        "effective_from": "2026-01-01",
        "umi_free_up_to": 100_000,   # UMI (micro merchant): 0% up to this
        "umi_rate": 0.003,
        "general_rate": 0.007,
    },
    {   # version 2: higher free limit for micro merchants
        "effective_from": "2026-07-01",
        "umi_free_up_to": 500_000,
        "umi_rate": 0.003,
        "general_rate": 0.007,
    },
]

# Fraud Detection (FDS). Rules only say "needs review", never "fraud".
# Demo thresholds, not production values.
FDS = {
    "velocity_window_seconds": 60,
    "velocity_min_trx": 4,

    "structuring_threshold": 5_000_000,
    "structuring_margin": 100_000,
    "structuring_min_count": 2,

    "round_amount_unit": 1_000_000,
    "round_amount_min_count": 3,

    "fanout_min_merchants": 5,

    "gantung_min_trx": 2,
    "gantung_min_ratio": 0.5,
}

# Risk level by number of rules hit
FDS_RISK_LEVELS = [(3, "HIGH"), (2, "MEDIUM"), (1, "LOW")]
