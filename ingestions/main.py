import pandas as pd
from sqlmodel import Session, select
from db.model import AuctionCalendar, AuctionResult, SecondaryTrade
from ingestions.pdf_parser import parse_secondary_pdf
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


def get_vwap(isin: str, session: Session) -> dict | None:
    """Compute VWAP price and volume-weighted avg YTM for the latest trade date of a given ISIN."""
    latest_date_stmt = (
        select(SecondaryTrade.trade_date)
        .where(SecondaryTrade.isin == isin)
        .order_by(SecondaryTrade.trade_date.desc())
    )
    latest_date = session.exec(latest_date_stmt).first()
    if not latest_date:
        return None

    trades_stmt = select(SecondaryTrade).where(
        SecondaryTrade.isin == isin,
        SecondaryTrade.trade_date == latest_date,
    )
    trades = session.exec(trades_stmt).all()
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
    """Return distinct bonds available in secondary market data."""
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


def get_calendar(instrument: str, tenure: int, session: Session):
    sql_statement = select(AuctionCalendar).where(
        AuctionCalendar.instrument == instrument, AuctionCalendar.tenure == tenure
    )
    result = session.exec(sql_statement).all()
    return result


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
    result = session.exec(sql_statement).first()
    return result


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
    result = session.exec(sql_statement).first()
    return result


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
    result = session.exec(sql_statement).first()
    return result


def count_auctions(instrument: str, tenure: int, session: Session):
    sql_statement = select(AuctionCalendar).where(
        AuctionCalendar.instrument == instrument,
        AuctionCalendar.tenure == tenure,
    )
    result = session.exec(sql_statement).all()
    return len(result)
