from fastapi import FastAPI, UploadFile, File, Depends, HTTPException, Query
from db.database import get_session, create_db_and_tables
import shutil
from ingestions import main as ingestions
from contextlib import asynccontextmanager
from agent.main import build_graph
from pydantic import BaseModel
from langchain_core.messages import AIMessage, HumanMessage
import logging
from langgraph.checkpoint.memory import MemorySaver
from datetime import date as date_type

logging.basicConfig(level=logging.ERROR)

memory_db = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    app.state.compiled_graph = build_graph()
    yield


app = FastAPI(lifespan=lifespan)


class ChatRequest(BaseModel):
    message: str
    user_id: str | None = "default_user"


class QuoteCheckRequest(BaseModel):
    isin: str
    quoted_price: float
    face_value: float


@app.post("/upload-calendar/")
async def upload_calendar(file: UploadFile = File(...), session=Depends(get_session)):
    temp_file = f"/tmp/{file.filename}"
    with open(temp_file, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    df = ingestions.parse_excel(temp_file)
    if "competitive_offer" in df:
        ingestions.insert_auction_result(session, df)
    else:
        ingestions.insert_calendars(session, df)
    return {"message": "Data inserted successfully", "rows": len(df)}


@app.post("/upload-secondary/")
async def upload_secondary(file: UploadFile = File(...), session=Depends(get_session)):
    temp_file = f"/tmp/{file.filename}"
    with open(temp_file, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    if file.filename.endswith(".pdf"):
        from ingestions.pdf_parser import parse_secondary_pdf
        df = parse_secondary_pdf(temp_file)
    else:
        df = ingestions.parse_secondary_excel(temp_file)
    ingestions.insert_secondary_trades(session, df)
    return {"message": "Secondary trades inserted successfully", "rows": len(df)}


@app.get("/bonds/")
async def list_bonds(session=Depends(get_session)):
    bonds = ingestions.get_available_bonds(session)
    return [
        {
            "isin": b.isin,
            "instrument": b.instrument,
            "tenure": b.tenure,
            "coupon_rate": b.coupon_rate,
            "maturity_date": str(b.maturity_date),
            "label": f"{b.tenure}-Year {b.instrument} | {b.coupon_rate}% | Matures {b.maturity_date}",
        }
        for b in bonds
    ]


@app.get("/next-auctions/")
async def next_auctions(session=Depends(get_session)):
    """Return upcoming primary market auction entries from today."""
    return ingestions.get_next_auctions(session)


@app.get("/auction-calendar/")
async def auction_calendar(year: int = Query(...), month: int = Query(...), session=Depends(get_session)):
    """Return all primary market auction entries for a given year and month."""
    data = ingestions.get_auctions_for_month(year, month, session)
    return data


@app.get("/trade-dates/")
async def trade_dates(session=Depends(get_session)):
    """Return all available trade dates in the DB."""
    return ingestions.get_available_trade_dates(session)


@app.get("/market-summary/")
async def market_summary(date: date_type | None = Query(default=None), session=Depends(get_session)):
    summary = ingestions.get_market_summary(session, trade_date=date)
    if not summary:
        raise HTTPException(status_code=404, detail="No secondary market data available for this date.")
    return summary


@app.get("/yield-history/{isin}")
async def yield_history(isin: str, session=Depends(get_session)):
    history = ingestions.get_yield_history(isin, session)
    if not history:
        raise HTTPException(status_code=404, detail="No yield history found for this bond.")
    return history


@app.get("/volume-breakdown/")
async def volume_breakdown(date: date_type | None = Query(default=None), session=Depends(get_session)):
    data = ingestions.get_volume_by_instrument(session, trade_date=date)
    if not data:
        raise HTTPException(status_code=404, detail="No secondary market data available for this date.")
    return data


@app.post("/check-quote/")
async def check_quote(req: QuoteCheckRequest, session=Depends(get_session)):
    vwap_data = ingestions.get_vwap(req.isin, session)
    if not vwap_data:
        raise HTTPException(
            status_code=404,
            detail="No secondary market data found for this bond.",
        )
    vwap_price = vwap_data["vwap_price"]
    price_diff = req.quoted_price - vwap_price
    price_diff_bps = round(price_diff * 100, 1)
    ugx_impact = round((price_diff / 100) * req.face_value, 2)

    if price_diff < -0.50:
        verdict = "⚠️ Below market average — consider negotiating a better price."
    elif price_diff > 0.50:
        verdict = "✅ Above market average — this is a favourable quote."
    else:
        verdict = "🟡 In line with market average."

    return {
        "isin": req.isin,
        "instrument": vwap_data["instrument"],
        "tenure": vwap_data["tenure"],
        "coupon_rate": vwap_data["coupon_rate"],
        "maturity_date": str(vwap_data["maturity_date"]),
        "data_as_of": str(vwap_data["trade_date"]),
        "market_vwap": vwap_price,
        "market_vwap_ytm": vwap_data["vwap_ytm"],
        "quoted_price": req.quoted_price,
        "price_difference": round(price_diff, 4),
        "price_difference_bps": price_diff_bps,
        "ugx_impact": ugx_impact,
        "face_value": req.face_value,
        "total_volume_traded": vwap_data["total_volume"],
        "trade_count": vwap_data["trade_count"],
        "verdict": verdict,
        "disclaimer": "This is a market comparison tool for informational purposes only. It does not constitute investment advice.",
    }


@app.post("/chat/")
async def chat_agent(msg: ChatRequest):
    user_id = msg.user_id or "default_user"
    if user_id not in memory_db:
        memory_db[user_id] = MemorySaver()
    compiled_graph = app.state.compiled_graph
    config = {"checkpoint": memory_db[user_id]}
    resp = compiled_graph.invoke(
        {"messages": [HumanMessage(content=msg.message)]}, config=config
    )
    return AIMessage(content=resp["messages"][-1].content)
