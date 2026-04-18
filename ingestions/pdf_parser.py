import re
import pdfplumber
import pandas as pd
from datetime import datetime
from pathlib import Path


def _parse_coupon_and_maturity(security_str: str) -> tuple[float, datetime.date]:
    """Parse '15.000% 18-Jun-2043' into (15.0, date(2043, 6, 18))."""
    match = re.match(r"([\d.]+)%\s+(\d{2}-\w{3}-\d{4})", security_str.strip())
    if not match:
        return None, None
    coupon = float(match.group(1))
    maturity = datetime.strptime(match.group(2), "%d-%b-%Y").date()
    return coupon, maturity


def _derive_year_from_filename(filename: str) -> int:
    """Extract year from filename e.g. Web-SCM-Trades-Report-for-17-APR-2026.pdf -> 2026."""
    match = re.search(r"-(\d{4})\.pdf$", filename, re.IGNORECASE)
    return int(match.group(1)) if match else datetime.today().year


def _parse_date(date_str: str, year: int):
    """Parse '17-Apr' with a known year into a date."""
    try:
        return datetime.strptime(f"{date_str}-{year}", "%d-%b-%Y").date()
    except Exception:
        return None


def parse_secondary_pdf(file_path: str) -> pd.DataFrame:
    """
    Parse a BoU Government Securities Daily Secondary Market Report PDF
    into a DataFrame ready for insert_secondary_trades().
    """
    path = Path(file_path)
    year = _derive_year_from_filename(path.name)

    rows = []
    with pdfplumber.open(file_path) as pdf:
        for page in pdf.pages:
            table = page.extract_table()
            if not table:
                continue
            for row in table:
                # Skip header row
                if row[0] == "DATE":
                    continue
                # Skip totals row and empty rows
                if not row[0] or not row[1] or "TOTAL" in str(row[4]).upper():
                    continue
                # Skip aggregate rows where price/ytm are missing
                if not row[3] or not row[4]:
                    continue

                date_str = str(row[0]).strip()
                security_str = str(row[1]).strip()
                ytm_str = str(row[3]).strip()
                price_str = str(row[4]).strip()
                amount_str = str(row[5]).strip()

                trade_date = _parse_date(date_str, year)
                coupon_rate, maturity_date = _parse_coupon_and_maturity(security_str)

                if not trade_date or coupon_rate is None or maturity_date is None:
                    continue

                try:
                    ytm = float(ytm_str)
                    clean_price = float(price_str)
                    volume = int(amount_str.replace(",", ""))
                except (ValueError, AttributeError):
                    continue

                # Derive instrument and tenure
                instrument = "Bill" if coupon_rate == 0.0 else "Bond"

                # Tenure in years: Bills use MMY (months to maturity), Bonds use maturity year diff
                if instrument == "Bill":
                    mmy_str = str(row[2]).strip() if row[2] else None
                    try:
                        mmy = float(mmy_str)
                        tenure = max(1, round(mmy / 12))
                    except (ValueError, TypeError):
                        tenure = 1
                else:
                    tenure = maturity_date.year - trade_date.year

                rows.append({
                    "trade_date": trade_date,
                    "isin": f"{coupon_rate:.3f}%-{maturity_date.strftime('%d%b%Y').upper()}",
                    "instrument": instrument,
                    "tenure": tenure,
                    "coupon_rate": coupon_rate,
                    "maturity_date": maturity_date,
                    "clean_price": clean_price,
                    "yield_to_maturity": ytm,
                    "volume": volume,
                })

    return pd.DataFrame(rows)


if __name__ == "__main__":
    import sys
    file = sys.argv[1] if len(sys.argv) > 1 else "data/secondary/Web-SCM-Trades-Report-for-17-APR-2026.pdf"
    df = parse_secondary_pdf(file)
    print(f"\nParsed {len(df)} trades\n")
    print(df.to_string(index=False))
