"""Parse IBKR's 'Historical Brokerage Metrics' file (one table per year) into a tidy monthly CSV.

The source file's row labels are not reliable: in the 2018 and 2025 tables the labels for
'Client Credits Held at Broker', 'Client Credits' and 'Client Margin Loans' are shifted by one
row. Rows are therefore mapped by POSITION, and every mismatch between the printed label and the
expected label is written to the parse log so a reviewer can see it. The identity
client_credits = fdic_credits + credits_held_at_broker is then tested in sql/04_dq_checks.sql.
"""
import csv, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/raw/ibkr_brokerage_metrics_history.md"
OUT = ROOT / "data/staged/ibkr_monthly.csv"
LOG = ROOT / "data/staged/ibkr_parse_log.csv"

FIELDS = [  # (column, keyword expected in the printed label)
    ("trading_days", "trading days"), ("total_accounts_k", "total accounts"),
    ("net_new_accounts_k", "net new"), ("darts_k", "darts"),
    ("dart_per_account_ann", "per account"), ("options_contracts_k", "options"),
    ("futures_contracts_k", "futures"), ("stock_shares_k", "stock shares"),
    ("client_equity_bn", "equity"), ("fdic_credits_bn", "fdic"),
    ("credits_held_at_broker_bn", "held at broker"), ("client_credits_bn", "client credits"),
    ("margin_loans_bn", "margin loans"),
]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def num(cell):
    c = cell.strip().replace("$", "").replace(",", "")
    if c in ("", "-"):
        return None
    try:
        return float(c)
    except ValueError:
        return "TEXT"


def main():
    text = SRC.read_text()
    blocks = re.split(r"\n---\n", text)
    out, log = [], []
    for b in blocks:
        years = re.findall(r"<u>(20\d\d)</u>", b)
        if not years:
            continue
        year = int(years[0])
        data_rows = []
        for line in b.splitlines():
            if not line.startswith("|"):
                continue
            cells = [c for c in line.strip().strip("|").split("|")]
            label = re.sub(r"<[^>]+>|\(\d\)", "", cells[0]).strip()
            vals = [num(c) for c in cells[1:13]]
            numeric = [v for v in vals if isinstance(v, float)]
            if len(numeric) >= 6 and "TEXT" not in vals:  # a data row (skips headers and '(in Billions)')
                data_rows.append((label, vals))
        if len(data_rows) != len(FIELDS):
            sys.exit(f"{year}: expected {len(FIELDS)} data rows, found {len(data_rows)}")
        for (col, kw), (label, _) in zip(FIELDS, data_rows):
            ok = kw in label.lower().replace("client credits held at broker", "held at broker") if kw == "client credits" else kw in label.lower()
            if kw == "client credits" and "held at broker" in label.lower():
                ok = False
            if not ok:
                log.append({"year": year, "expected_field": col, "printed_label": label or "(blank)",
                            "action": "mapped by position; validated by credits identity"})
        for i, m in enumerate(MONTHS):
            rec = {"month": f"{year}-{i+1:02d}"}
            for (col, _), (_, vals) in zip(FIELDS, data_rows):
                rec[col] = vals[i]
            if rec["total_accounts_k"] is None:  # month not reported yet
                continue
            out.append(rec)
    out.sort(key=lambda r: r["month"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["month"] + [c for c, _ in FIELDS])
        w.writeheader(); w.writerows(out)
    with LOG.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["year", "expected_field", "printed_label", "action"])
        w.writeheader(); w.writerows(log)
    print(f"IBKR: {len(out)} months ({out[0]['month']} to {out[-1]['month']}); {len(log)} label mismatches logged")


if __name__ == "__main__":
    main()
