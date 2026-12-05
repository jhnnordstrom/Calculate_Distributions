#!/usr/bin/env python3
"""
Dividend & Interest Calculator

Parses a brokerage activity CSV and calculates the total $ amount of:
  - Canadian Dividends
  - US Dividends
  - Distributions
  - Interest

US-denominated income is also shown converted to CAD using the current
USD/CAD exchange rate (fetched from Yahoo Finance).

Usage:
    python3 dividend_calculator.py John_Dividends.csv
"""

import os
import sys
import pandas as pd


# Operation types that represent dividend income (true dividends only)
# NOTE: "Reinv Div" and "Stock Dividnd" are intentionally EXCLUDED — they
#       are reinvestment/stock-dividend entries that offset the Distribution
#       line and would double-count if included.
DIVIDEND_OPERATIONS = {
    "Dividend",
}

# Operation types that represent distribution income (ETF distributions)
DISTRIBUTION_OPERATIONS = {
    "Distribution",
}

# Operation types that represent interest income
INTEREST_OPERATIONS = {
    "Interest",
}

# Operation types that should be EXCLUDED even if they appear
# to be income-related (they're reversals/adjustments/reinvestments)
EXCLUDE_OPERATIONS = {
    "Reinv Div",
    "Stock Dividnd",
    "Cancellation",
    "Non Res Tax",
    "Withdrawal",
    "Deposit",
    "Fee",
    "Transfer",
    "Refund",
    "Buy",
    "Sell",
}


def load_activity_file(file_path):
    """Load the brokerage CSV file (semicolon-delimited)."""
    if not os.path.exists(file_path):
        print(f"✗ Error: File '{file_path}' not found!")
        sys.exit(1)

    # Try semicolon first (this brokerage format), fall back to comma
    try:
        df = pd.read_csv(
            file_path,
            delimiter=';',
            encoding='utf-8',
            keep_default_na=False,
            na_values=[''],
        )
    except Exception:
        df = pd.read_csv(
            file_path,
            encoding='utf-8',
            keep_default_na=False,
            na_values=[''],
        )
    return df


def clean_amount(value):
    """Convert a $ amount string to float."""
    if pd.isna(value):
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    cleaned = str(value).replace('$', '').replace(',', '').strip()
    if cleaned == '':
        return 0.0
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def normalize_market(market):
    """Normalize the Market column to 'CAN', 'USA', or 'OTHER'."""
    if pd.isna(market):
        return "OTHER"
    m = str(market).strip().upper()
    if m == "CAN":
        return "CAN"
    if m == "USA":
        return "USA"
    return "OTHER"


def normalize_operation(op):
    """Normalize the Operation column for matching."""
    if pd.isna(op):
        return ""
    return str(op).strip()


def get_usd_cad_rate():
    """Fetch current USD to CAD exchange rate from Yahoo Finance."""
    try:
        import yfinance as yf
        ticker = yf.Ticker("USDCAD=X")
        rate = ticker.history(period="1d")['Close'].iloc[-1]
        print(f"✓ USD/CAD exchange rate: {rate:.4f}")
        return float(rate)
    except Exception as e:
        print(f"  ⚠ Could not fetch exchange rate: {e}")
        print("  → Using default rate of 1.35")
        return 1.35


def categorize_row(row):
    """
    Return a tuple (category, sub_category) for a row.
    category is one of:
        'CAN Dividend', 'US Dividend', 'CAN Distribution',
        'US Distribution', 'Interest', 'Other'
    """
    operation = normalize_operation(row["Operation"])
    market = normalize_market(row["Market"])

    # Skip excluded operations entirely
    if operation in EXCLUDE_OPERATIONS:
        return ("Other", operation)

    # Interest (market-agnostic, typically USA for USD margin accounts)
    if operation in INTEREST_OPERATIONS:
        return ("Interest", operation)

    # True dividends
    if operation in DIVIDEND_OPERATIONS:
        if market == "CAN":
            return ("CAN Dividend", operation)
        elif market == "USA":
            return ("US Dividend", operation)
        else:
            return ("Other", operation)

    # ETF / trust distributions
    if operation in DISTRIBUTION_OPERATIONS:
        if market == "CAN":
            return ("CAN Distribution", operation)
        elif market == "USA":
            return ("US Distribution", operation)
        else:
            return ("Other", operation)

    return ("Other", operation)


def is_us_related(row):
    """Return True if this row is US-related (market=USA or account contains USD)."""
    if normalize_market(row["Market"]) == "USA":
        return True
    account = str(row.get("Account description", "")).upper()
    if "USD" in account:
        return True
    return False


def compute_totals_rows(df, usd_cad_rate):
    """
    Compute the TOTALS summary rows for a given subset of the dataframe.

    Returns (rows, total_native, total_cad) where rows is a list of dicts
    with keys: label, count, native, cad.
    """
    can_div = df[df["Category"] == "CAN Dividend"]["Net amount Clean"].sum()
    us_div = df[df["Category"] == "US Dividend"]["Net amount Clean"].sum()
    can_dist = df[df["Category"] == "CAN Distribution"]["Net amount Clean"].sum()
    us_dist = df[df["Category"] == "US Distribution"]["Net amount Clean"].sum()

    can_div_count = int((df["Category"] == "CAN Dividend").sum())
    us_div_count = int((df["Category"] == "US Dividend").sum())
    can_dist_count = int((df["Category"] == "CAN Distribution").sum())
    us_dist_count = int((df["Category"] == "US Distribution").sum())

    # US-related CAD conversions
    us_div_cad = us_div * usd_cad_rate
    us_dist_cad = us_dist * usd_cad_rate

    # Interest: split into USD-related and CAD-related
    us_interest = df[
        (df["Category"] == "Interest") & (df["Is USD"] == True)
    ]["Net amount Clean"].sum()
    cad_interest = df[
        (df["Category"] == "Interest") & (df["Is USD"] == False)
    ]["Net amount Clean"].sum()
    us_interest_cad = us_interest * usd_cad_rate

    us_interest_count = int(
        ((df["Category"] == "Interest") & (df["Is USD"] == True)).sum()
    )
    cad_interest_count = int(
        ((df["Category"] == "Interest") & (df["Is USD"] == False)).sum()
    )

    # Canadian distributions are already in CAD
    can_dist_cad = can_dist

    rows = [
        {"label": "Canadian Dividends",     "count": can_div_count,      "native": can_div,      "cad": can_div},
        {"label": "US Dividends",           "count": us_div_count,       "native": us_div,       "cad": us_div_cad},
        {"label": "Canadian Distributions", "count": can_dist_count,     "native": can_dist,     "cad": can_dist_cad},
        {"label": "US Distributions",       "count": us_dist_count,      "native": us_dist,      "cad": us_dist_cad},
        {"label": "Interest (USD-related)", "count": us_interest_count,  "native": us_interest,  "cad": us_interest_cad},
        {"label": "Interest (CAD-related)", "count": cad_interest_count, "native": cad_interest, "cad": cad_interest},
    ]

    total_native = sum(r["native"] for r in rows)
    total_cad = sum(r["cad"] for r in rows)

    return rows, total_native, total_cad


def print_totals_table(rows, total_native, total_cad, usd_cad_rate, title="TOTALS"):
    """
    Print the TOTALS table with % columns.

    rows: list of dicts with keys: label, count, native, cad
    title: optional heading shown above the table
    """
    print("=" * 96)
    print(title)
    print("=" * 96)
    print(f"{'Category':<25} {'Count':>6} {'Native ($)':>15} {'% Native':>9} "
          f"{'CAD ($)':>15} {'% CAD':>9}")
    print("-" * 96)

    for r in rows:
        native_pct = (r["native"] / total_native * 100) if total_native > 0 else 0
        cad_pct = (r["cad"] / total_cad * 100) if total_cad > 0 else 0
        print(f"{r['label']:<25} {r['count']:>6} "
              f"{r['native']:>15,.2f} {native_pct:>8.2f}% "
              f"{r['cad']:>15,.2f} {cad_pct:>8.2f}%")

    print("-" * 96)
    total_count = sum(r["count"] for r in rows)
    print(f"{'TOTAL INCOME':<25} {total_count:>6} "
          f"{total_native:>15,.2f} {100.00:>8.2f}% "
          f"{total_cad:>15,.2f} {100.00:>8.2f}%")
    print("=" * 96)
    print(f"* US-related income converted to CAD at 1 USD = {usd_cad_rate:.4f} CAD")
    print("=" * 96)


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 dividend_calculator.py <activity_file.csv>")
        sys.exit(1)

    file_path = sys.argv[1]

    print("=" * 96)
    print("DIVIDEND & INTEREST CALCULATOR")
    print("=" * 96)
    print(f"File: {file_path}")
    print()

    # Fetch USD/CAD rate up front
    print("✓ Fetching USD/CAD exchange rate...")
    usd_cad_rate = get_usd_cad_rate()
    print()

    df = load_activity_file(file_path)
    print(f"✓ Loaded {len(df)} rows")
    print(f"✓ Columns: {list(df.columns)}")
    print()

    # Validate required columns
    required = {"Market", "Symbol", "Operation", "Net amount"}
    missing = required - set(df.columns)
    if missing:
        print(f"✗ Error: Missing required columns: {missing}")
        sys.exit(1)

    # Clean net amount
    df["Net amount Clean"] = df["Net amount"].apply(clean_amount)

    # Categorize each row
    categories = df.apply(categorize_row, axis=1, result_type="expand")
    df["Category"] = categories[0]
    df["Operation Clean"] = categories[1]

    # Flag US-related rows for currency conversion
    df["Is USD"] = df.apply(is_us_related, axis=1)

    # ─────────────────────────────────────────────────────────
    # Overall TOTALS TABLE (with % columns)
    # ─────────────────────────────────────────────────────────
    totals_rows, total_native, total_cad = compute_totals_rows(df, usd_cad_rate)
    print_totals_table(totals_rows, total_native, total_cad, usd_cad_rate)

    # ─────────────────────────────────────────────────────────
    # PER-ACCOUNT TOTALS TABLES
    # ─────────────────────────────────────────────────────────
    if "Account description" in df.columns:
        # Normalize blank/NaN account names so they still get a group
        account_series = df["Account description"].fillna("(blank)").astype(str).str.strip()
        account_series = account_series.replace("", "(blank)")
        df = df.assign(**{"Account description Clean": account_series})

        accounts = sorted(df["Account description Clean"].unique())

        print()
        print("=" * 96)
        print("TOTALS BY ACCOUNT DESCRIPTION")
        print("=" * 96)

        for account in accounts:
            account_df = df[df["Account description Clean"] == account]
            if len(account_df) == 0:
                continue
            rows, acct_native, acct_cad = compute_totals_rows(account_df, usd_cad_rate)
            print()
            print_totals_table(
                rows, acct_native, acct_cad, usd_cad_rate,
                title=f"TOTALS — Account: {account}",
            )
    else:
        print()
        print("  ⚠ 'Account description' column not found — skipping per-account breakdown.")

    # ─────────────────────────────────────────────────────────
    # Detailed breakdown — Canadian Dividends (true dividends only)
    # ─────────────────────────────────────────────────────────
    print()
    print("=" * 78)
    print("CANADIAN DIVIDEND DETAIL")
    print("=" * 78)
    can_div_rows = df[df["Category"] == "CAN Dividend"].copy()
    if len(can_div_rows) > 0:
        print(f"{'Date':<12} {'Symbol':<10} {'Operation':<15} {'Amount (CAD $)':>15}")
        print("-" * 78)
        for _, r in can_div_rows.iterrows():
            print(f"{str(r['Trade date']):<12} {str(r['Symbol']):<10} "
                  f"{str(r['Operation Clean']):<15} {r['Net amount Clean']:>15,.2f}")
        print("-" * 78)
        print(f"{'TOTAL CANADIAN DIVIDENDS':<40} {can_div_rows['Net amount Clean'].sum():>15,.2f}")
    else:
        print("  (none)")
    print("=" * 78)

    # ─────────────────────────────────────────────────────────
    # Detailed breakdown — Canadian Distributions
    # ─────────────────────────────────────────────────────────
    print()
    print("=" * 78)
    print("DISTRIBUTION DETAIL")
    print("=" * 78)
    can_dist_rows = df[df["Category"] == "CAN Distribution"].copy()
    if len(can_dist_rows) > 0:
        print(f"{'Date':<12} {'Symbol':<10} {'Operation':<15} {'Amount (CAD $)':>15}")
        print("-" * 78)
        for _, r in can_dist_rows.iterrows():
            print(f"{str(r['Trade date']):<12} {str(r['Symbol']):<10} "
                  f"{str(r['Operation Clean']):<15} {r['Net amount Clean']:>15,.2f}")
        print("-" * 78)
        print(f"{'TOTAL CANADIAN DISTRIBUTIONS':<40} {can_dist_rows['Net amount Clean'].sum():>15,.2f}")
    else:
        print("  (none)")
    print("=" * 78)

    # ─────────────────────────────────────────────────────────
    # Detailed breakdown — US Dividends (with CAD conversion)
    # ─────────────────────────────────────────────────────────
    print()
    print("=" * 78)
    print(f"US DIVIDEND DETAIL (USD → CAD @ {usd_cad_rate:.4f})")
    print("=" * 78)
    us_div_rows = df[df["Category"] == "US Dividend"].copy()
    if len(us_div_rows) > 0:
        print(f"{'Date':<12} {'Symbol':<10} {'Operation':<15} {'USD $':>12} {'CAD $':>14}")
        print("-" * 78)
        for _, r in us_div_rows.iterrows():
            usd_amt = r['Net amount Clean']
            cad_amt = usd_amt * usd_cad_rate
            print(f"{str(r['Trade date']):<12} {str(r['Symbol']):<10} "
                  f"{str(r['Operation Clean']):<15} {usd_amt:>12,.2f} {cad_amt:>14,.2f}")
        us_div_total = us_div_rows['Net amount Clean'].sum()
        print("-" * 78)
        print(f"{'TOTAL US DIVIDENDS':<40} {us_div_total:>12,.2f} {us_div_total * usd_cad_rate:>14,.2f}")
    else:
        print("  (none)")
    print("=" * 78)

    # ─────────────────────────────────────────────────────────
    # Detailed breakdown — US Distributions
    # ─────────────────────────────────────────────────────────
    print()
    print("=" * 78)
    print(f"US DISTRIBUTION DETAIL (USD → CAD @ {usd_cad_rate:.4f})")
    print("=" * 78)
    us_dist_rows = df[df["Category"] == "US Distribution"].copy()
    if len(us_dist_rows) > 0:
        print(f"{'Date':<12} {'Symbol':<10} {'Operation':<15} {'USD $':>12} {'CAD $':>14}")
        print("-" * 78)
        for _, r in us_dist_rows.iterrows():
            usd_amt = r['Net amount Clean']
            cad_amt = usd_amt * usd_cad_rate
            print(f"{str(r['Trade date']):<12} {str(r['Symbol']):<10} "
                  f"{str(r['Operation Clean']):<15} {usd_amt:>12,.2f} {cad_amt:>14,.2f}")
        us_dist_total = us_dist_rows['Net amount Clean'].sum()
        print("-" * 78)
        print(f"{'TOTAL US DISTRIBUTIONS':<40} {us_dist_total:>12,.2f} {us_dist_total * usd_cad_rate:>14,.2f}")
    else:
        print("  (none)")
    print("=" * 78)

    # ─────────────────────────────────────────────────────────
    # Detailed breakdown — Interest (with CAD conversion)
    # ─────────────────────────────────────────────────────────
    print()
    print("=" * 78)
    print("INTEREST DETAIL")
    print("=" * 78)
    int_rows = df[df["Category"] == "Interest"].copy()
    if len(int_rows) > 0:
        print(f"{'Date':<12} {'Symbol':<10} {'Operation':<15} {'Native $':>12} "
              f"{'Cur':<4} {'CAD $':>14}")
        print("-" * 78)
        for _, r in int_rows.iterrows():
            native_amt = r['Net amount Clean']
            is_usd = r['Is USD']
            cad_amt = native_amt * usd_cad_rate if is_usd else native_amt
            cur = "USD" if is_usd else "CAD"
            print(f"{str(r['Trade date']):<12} {str(r['Symbol']):<10} "
                  f"{str(r['Operation Clean']):<15} {native_amt:>12,.2f} "
                  f"{cur:<4} {cad_amt:>14,.2f}")
        print("-" * 78)
        # Recompute interest totals for the detail footer
        interest_total_native = int_rows['Net amount Clean'].sum()
        interest_total_cad = sum(
            r['Net amount Clean'] * usd_cad_rate if r['Is USD'] else r['Net amount Clean']
            for _, r in int_rows.iterrows()
        )
        print(f"{'TOTAL INTEREST':<40} {interest_total_native:>12,.2f} "
              f"{'':<4} {interest_total_cad:>14,.2f}")
    else:
        print("  (none)")
    print("=" * 78)

    # ─────────────────────────────────────────────────────────
    # By-symbol breakdown (with % of category)
    # ─────────────────────────────────────────────────────────
    print()
    print("=" * 96)
    print("BY-SYMBOL INCOME BREAKDOWN")
    print("=" * 96)
    income_categories = ["CAN Dividend", "US Dividend", "CAN Distribution",
                         "US Distribution", "Interest"]
    income_df = df[df["Category"].isin(income_categories)].copy()
    if len(income_df) > 0:
        # Compute CAD-equivalent for each row
        income_df["CAD Amount"] = income_df.apply(
            lambda r: r["Net amount Clean"] * usd_cad_rate if r["Is USD"]
            else r["Net amount Clean"],
            axis=1,
        )

        by_symbol = income_df.groupby(
            ["Category", "Symbol"]
        ).agg(
            Count=("Net amount Clean", "count"),
            Native_Total=("Net amount Clean", "sum"),
            CAD_Total=("CAD Amount", "sum"),
        ).reset_index()

        # Sort by category then CAD total descending
        by_symbol = by_symbol.sort_values(
            ["Category", "CAD_Total"], ascending=[True, False]
        )

        # Compute % of total portfolio income per row
        by_symbol["CAD % of Total"] = (
            by_symbol["CAD_Total"] / total_cad * 100
        ) if total_cad > 0 else 0

        # Compute % within each category
        cat_totals = by_symbol.groupby("Category")["CAD_Total"].transform("sum")
        by_symbol["CAD % of Category"] = (
            by_symbol["CAD_Total"] / cat_totals * 100
        ).fillna(0)

        print(f"{'Category':<18} {'Symbol':<12} {'#':>4} "
              f"{'Native $':>12} {'CAD $':>14} {'% Cat':>8} {'% Total':>9}")
        print("-" * 96)
        for _, r in by_symbol.iterrows():
            print(f"{r['Category']:<18} {str(r['Symbol']):<12} {r['Count']:>4} "
                  f"{r['Native_Total']:>12,.2f} {r['CAD_Total']:>14,.2f} "
                  f"{r['CAD % of Category']:>7.2f}% {r['CAD % of Total']:>8.2f}%")
        print("-" * 96)
        print(f"{'TOTAL INCOME':<18} {'':<12} "
              f"{sum(r['Count'] for r in by_symbol.to_dict('records')):>4} "
              f"{'':>12} {total_cad:>14,.2f} {100.00:>7.2f}% {100.00:>8.2f}%")
    else:
        print("  (none)")
    print("=" * 96)


if __name__ == "__main__":
    main()
