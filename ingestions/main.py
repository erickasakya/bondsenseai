import pandas as pd
from sqlmodel import Session, select, func
from db.model import AuctionCalendar, AuctionResult, SecondaryTrade
from db.database import get_session
from fastapi import Depends
from typing import Annotated
from datetime import date

SessionDep = Annotated[Session, Depends(get_session)]


def parse_excel(file_path: str) -> pd.DataFrame:
    df = pd.read_excel(file_path)
    df["auction_date"] = pd.to_datetime(df["auction_date"], dayfirst=True)
    df["settlement_date"] = pd.to_datetime(df["settlement_date"], dayfirst=True)
    df["maturity_date"] = pd.to_datetime(df["maturity_date"], errors="coerce")
    df["instrument"] = df["instrument"].str.strip()
    df["tenure"] = pd.to_numeric(df["tenure"], errors="coerce")
    df["isin"] = df["isin"].str.strip()
    df["rate"] = df["rate"].str.replace("%", "").astype(float)
    return df


def parse_secondary_excel(file_path: str) -> pd.DataFrame:
    df = pd.read_excel(file_path)
    df["trade_date"] = pd.to_datetime(df["trade_date"], dayfirst=True)
    df["maturity_date"] = pd.to_datetime(df["maturity_date"], errors="coerce")
    df["isin"] = df["isin"].str.strip()
    df["instrument"] = df["instrument"].str.strip()
    df["tenure"] = pd.to_numeric(df["tenure"], errors="coerce")
    df["coupon_rate"] = pd.to_numeric(df["coupon_rate"], errors="coerce")
    df["clean_price"] = pd.to_numeric(df["clean_price"], errors="coerce")
    df["yield_to_maturity"] = pd.to_numeric(df["yield_to_maturity"], errors="coerce")
    df["volume"] = pd.to_numeric(df["volume"], errors="coerce")
    return df


def insert_calendars(session: Session, calendars_df):
    for _, row in calendars_df.iterrows():
        calendar = AuctionCalendar(
            auction_date=row["auction_date"].date(),
            settlement_date=row["settlement_date"].date(),
            maturity_date=row["maturity_date"].date(),
            instrument=row["instrument"],
            tenure=int(row["tenure"]),
            isin=row["isin"].strip(),
            rate=row["rate"],
        )
        session.add(calendar)
    session.commit()


def insert_auction_result(session: Session, auction_result_df):
    for _, row in auction_result_df.iterrows():
        result = AuctionResult(
            auction_date=row["auction_date"].date(),
            settlement_date=row["settlement_date"].date(),
            maturity_date=row["maturity_date"].date(),
            instrument=row["instrument"],
            tenure=int(row["tenure"]),
            isin=row["isin"].strip(),
            rate=row["rate"],
            cut_off_price=row["cut_off_price"],
            yield_to_maturity=row["yield_to_maturity"],
            offered=row["offered"],
            tendered=row["tendered"],
            competitive_offer=row["competitive_offer"],
            non_competitive_offer=row["non_competitive_offer"],
            accepted_bids=row["accepted_bids"],
            accepted_competitive_bids=row["accepted_competitive_bids"],
            accepted_non_competitive_bids=row["accepted_non_competitive_bids"],
            bid_cover_ratio=row["bid_cover_ratio"],
        )
        session.add(result)
    session.commit()


def insert_secondary_trades(session: Session, df: pd.DataFrame):
    for _, row in df.iterrows():
        trade_date = row["trade_date"]
        maturity_date = row["maturity_date"]
        trade = SecondaryTrade(
            trade_date=trade_date.date() if hasattr(trade_date, "date") and callable(trade_date.date) else trade_date,
            isin=row["isin"],
            instrument=row["instrument"],
            tenure=int(row["tenure"]),
            coupon_rate=float(row["coupon_rate"]),
            maturity_date=maturity_date.date() if hasattr(maturity_date, "date") and callable(maturity_date.date) else maturity_date,
            clean_price=float(row["clean_price"]),
            yield_to_maturity=float(row["yield_to_maturity"]),
            volume=int(row["volume"]),
        )
        session.add(trade)
    session.commit()


def get_available_trade_dates(session: Session) -> list:
    """Return all distinct trade dates available in the DB, newest first."""
    dates = session.exec(
        select(SecondaryTrade.trade_date).distinct().order_by(SecondaryTrade.trade_date.desc())
    ).all()
    return [str(d) for d in dates]


def get_market_summary(session: Session, trade_date: date | None = None) -> dict | None:
    """Compute a daily market summary for a given date, defaulting to the latest."""
    if trade_date is None:
        trade_date = session.exec(
            select(SecondaryTrade.trade_date).order_by(SecondaryTrade.trade_date.desc())
        ).first()
    if not trade_date:
        return None
    latest_date = trade_date

    trades = session.exec(
        select(SecondaryTrade).where(SecondaryTrade.trade_date == trade_date)
    ).all()

    total_volume = sum(t.volume for t in trades)
    bonds = [t for t in trades if t.instrument == "Bond"]
    bills = [t for t in trades if t.instrument == "Bill"]

    bond_volume = sum(t.volume for t in bonds)
    bill_volume = sum(t.volume for t in bills)

    # Top traded bond by volume
    bond_volume_by_isin: dict = {}
    for t in bonds:
        bond_volume_by_isin[t.isin] = bond_volume_by_isin.get(t.isin, 0) + t.volume
    top_bond_isin = max(bond_volume_by_isin, key=bond_volume_by_isin.get) if bond_volume_by_isin else None
    top_bond_trades = [t for t in bonds if t.isin == top_bond_isin] if top_bond_isin else []
    top_bond_volume = bond_volume_by_isin.get(top_bond_isin, 0)

    # VWAP yield for top bond
    top_bond_vwap_ytm = (
        sum(t.yield_to_maturity * t.volume for t in top_bond_trades) / top_bond_volume
        if top_bond_volume else None
    )

    # Yield range across all bonds
    bond_ytms = [t.yield_to_maturity for t in bonds if t.yield_to_maturity]
    ytm_min = min(bond_ytms) if bond_ytms else None
    ytm_max = max(bond_ytms) if bond_ytms else None

    # Volume by bond isin for top traded table
    top_bonds = sorted(bond_volume_by_isin.items(), key=lambda x: x[1], reverse=True)[:5]
    top_bonds_detail = []
    for isin, vol in top_bonds:
        isin_trades = [t for t in bonds if t.isin == isin]
        vwap_ytm = sum(t.yield_to_maturity * t.volume for t in isin_trades) / vol
        vwap_price = sum(t.clean_price * t.volume for t in isin_trades) / vol
        top_bonds_detail.append({
            "isin": isin,
            "coupon_rate": isin_trades[0].coupon_rate,
            "maturity_date": str(isin_trades[0].maturity_date),
            "tenure": isin_trades[0].tenure,
            "volume": vol,
            "vwap_ytm": round(vwap_ytm, 3),
            "vwap_price": round(vwap_price, 3),
            "trade_count": len(isin_trades),
        })

    return {
        "trade_date": str(latest_date),
        "total_volume": total_volume,
        "bond_volume": bond_volume,
        "bill_volume": bill_volume,
        "bond_trade_count": len(bonds),
        "bill_trade_count": len(bills),
        "ytm_min": round(ytm_min, 3) if ytm_min else None,
        "ytm_max": round(ytm_max, 3) if ytm_max else None,
        "top_bond_isin": top_bond_isin,
        "top_bond_vwap_ytm": round(top_bond_vwap_ytm, 3) if top_bond_vwap_ytm else None,
        "top_bond_volume": top_bond_volume,
        "top_bonds": top_bonds_detail,
    }


def get_yield_history(isin: str, session: Session) -> list:
    """Get daily VWAP yield history for a given bond ISIN."""
    trades = session.exec(
        select(SecondaryTrade)
        .where(SecondaryTrade.isin == isin)
        .order_by(SecondaryTrade.trade_date.asc())
    ).all()

    if not trades:
        return []

    # Group by trade_date and compute daily VWAP
    by_date: dict = {}
    for t in trades:
        d = str(t.trade_date)
        if d not in by_date:
            by_date[d] = []
        by_date[d].append(t)

    history = []
    for trade_date, day_trades in by_date.items():
        total_vol = sum(t.volume for t in day_trades)
        vwap_ytm = sum(t.yield_to_maturity * t.volume for t in day_trades) / total_vol
        vwap_price = sum(t.clean_price * t.volume for t in day_trades) / total_vol
        history.append({
            "trade_date": trade_date,
            "vwap_ytm": round(vwap_ytm, 3),
            "vwap_price": round(vwap_price, 3),
            "total_volume": total_vol,
        })
    return history


def get_volume_by_instrument(session: Session, trade_date: date | None = None) -> list:
    """Get volume per bond for a given date, defaulting to the latest."""
    if trade_date is None:
        trade_date = session.exec(
            select(SecondaryTrade.trade_date).order_by(SecondaryTrade.trade_date.desc())
        ).first()
    if not trade_date:
        return []

    trades = session.exec(
        select(SecondaryTrade).where(SecondaryTrade.trade_date == trade_date)
    ).all()

    by_isin: dict = {}
    for t in trades:
        if t.instrument != "Bond":
            continue
        key = f"{t.coupon_rate}% {t.maturity_date}"
        if key not in by_isin:
            by_isin[key] = {"label": key, "volume": 0, "isin": t.isin}
        by_isin[key]["volume"] += t.volume

    return sorted(by_isin.values(), key=lambda x: x["volume"], reverse=True)


def get_vwap(isin: str, session: Session) -> dict | None:
    latest_date = session.exec(
        select(SecondaryTrade.trade_date)
        .where(SecondaryTrade.isin == isin)
        .order_by(SecondaryTrade.trade_date.desc())
    ).first()
    if not latest_date:
        return None

    trades = session.exec(
        select(SecondaryTrade).where(
            SecondaryTrade.isin == isin,
            SecondaryTrade.trade_date == latest_date,
        )
    ).all()
    if not trades:
        return None

    total_volume = sum(t.volume for t in trades)
    vwap_price = sum(t.clean_price * t.volume for t in trades) / total_volume
    vwap_ytm = sum(t.yield_to_maturity * t.volume for t in trades) / total_volume

    return {
        "isin": isin,
        "trade_date": latest_date,
        "vwap_price": round(vwap_price, 4),
        "vwap_ytm": round(vwap_ytm, 4),
        "total_volume": total_volume,
        "trade_count": len(trades),
        "instrument": trades[0].instrument,
        "tenure": trades[0].tenure,
        "coupon_rate": trades[0].coupon_rate,
        "maturity_date": trades[0].maturity_date,
    }


def get_available_bonds(session: Session) -> list:
    stmt = (
        select(
            SecondaryTrade.isin,
            SecondaryTrade.instrument,
            SecondaryTrade.tenure,
            SecondaryTrade.coupon_rate,
            SecondaryTrade.maturity_date,
        )
        .distinct()
        .order_by(SecondaryTrade.tenure)
    )
    return session.exec(stmt).all()


def get_next_auctions(session: Session, limit: int = 20) -> list:
    """Return upcoming auction dates from today across all bonds."""
    today = date.today()
    rows = session.exec(
        select(AuctionCalendar)
        .where(AuctionCalendar.auction_date >= today)
        .order_by(AuctionCalendar.auction_date.asc())
        .limit(limit)
    ).all()
    return [
        {
            "auction_date": str(r.auction_date),
            "instrument": r.instrument,
            "tenure": r.tenure,
            "isin": r.isin,
            "rate": float(r.rate) if r.rate else None,
            "settlement_date": str(r.settlement_date),
            "maturity_date": str(r.maturity_date),
        }
        for r in rows
    ]


def get_auctions_for_month(year: int, month: int, session: Session) -> list:
    """Return all auction calendar entries for a given year/month."""
    from calendar import monthrange
    first_day = date(year, month, 1)
    last_day = date(year, month, monthrange(year, month)[1])
    rows = session.exec(
        select(AuctionCalendar)
        .where(
            AuctionCalendar.auction_date >= first_day,
            AuctionCalendar.auction_date <= last_day,
        )
        .order_by(AuctionCalendar.auction_date.asc())
    ).all()
    return [
        {
            "auction_date": str(r.auction_date),
            "instrument": r.instrument,
            "tenure": r.tenure,
            "isin": r.isin,
            "rate": float(r.rate) if r.rate else None,
            "settlement_date": str(r.settlement_date),
            "maturity_date": str(r.maturity_date),
        }
        for r in rows
    ]


def get_calendar(instrument: str, tenure: int, session: Session):
    sql_statement = select(AuctionCalendar).where(
        AuctionCalendar.instrument == instrument, AuctionCalendar.tenure == tenure
    )
    return session.exec(sql_statement).all()


today = date.today()


def next_auction(instrument: str, tenure: int, session: Session):
    sql_statement = (
        select(AuctionCalendar)
        .where(
            AuctionCalendar.instrument == instrument,
            AuctionCalendar.tenure == tenure,
            AuctionCalendar.auction_date > today,
        )
        .order_by(AuctionCalendar.auction_date.asc())
    )
    return session.exec(sql_statement).first()


def last_auction(instrument: str, tenure: int, session: Session):
    sql_statement = (
        select(AuctionCalendar)
        .where(
            AuctionCalendar.instrument == instrument,
            AuctionCalendar.tenure == tenure,
            AuctionCalendar.auction_date < today,
        )
        .order_by(AuctionCalendar.auction_date.desc())
    )
    return session.exec(sql_statement).first()


def get_auction_results(instrument: str, tenure: int, session: Session):
    sql_statement = (
        select(AuctionResult)
        .where(
            AuctionResult.instrument == instrument,
            AuctionResult.tenure == tenure,
            AuctionResult.auction_date < today,
        )
        .order_by(AuctionResult.auction_date.desc())
    )
    return session.exec(sql_statement).first()


def count_auctions(instrument: str, tenure: int, session: Session):
    sql_statement = select(AuctionCalendar).where(
        AuctionCalendar.instrument == instrument,
        AuctionCalendar.tenure == tenure,
    )
    return len(session.exec(sql_statement).all())
