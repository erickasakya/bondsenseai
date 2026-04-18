from typing import TypedDict, Sequence, Literal, Annotated
from enum import Enum
from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    SystemMessage,
    BaseMessage,
    ToolMessage,
)
from langchain_core.tools import tool
from langchain_groq import ChatGroq
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from dotenv import load_dotenv, dotenv_values
from pydantic import BaseModel
from ingestions import main as data_model
from sqlmodel import Session
import logging
from db.database import engine


logging.basicConfig(level=logging.INFO)

load_dotenv()
config = dotenv_values(".env")


class QuestionType(str, Enum):
    NEXT_AUCTION = "next_auction"
    LAST_AUCTION = "last_auction"
    AUCTION_RESULTS = "auction_results"
    GENERAL = "general"


class QueryClassification(BaseModel):
    question_type: QuestionType
    instrument: Literal["Bond", "Bill"] | None = None
    tenure: int | None = None


class AgentState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], add_messages]
    question_type: QuestionType | None
    instrument: Literal["Bond", "Bill"] | None
    tenure: int | None
    tool_output: str | None


def auction_to_text(auction, action="next auction for "):
    rate_text = (
        f"{float(auction.rate):.3f}% in {auction.currency}"
        if auction.rate
        else "rate not yet available"
    )
    isin_text = (
        f"(ISIN: {auction.isin})"
        if getattr(auction, "isin", None)
        else "ISIN not available"
    )

    return (
        f"The {action}{auction.tenure}-year {auction.instrument} {isin_text} "
        f"is/was on {auction.auction_date.strftime('%B %d, %Y')}. "
        f"Settlement is on {auction.settlement_date.strftime('%B %d, %Y')}, "
        f"and maturity is on {auction.maturity_date.strftime('%B %d, %Y')}. "
        f"The coupon rate is {rate_text}."
    )


@tool
def get_calendar(instrument: str, tenure: int | None = None):
    """Get the auction calendar for a given instrument. The instrument must be 'Bond' or 'Bill'. tenure is the number of years e.g. 10 for a 10-year Bond. Ask the user to specify tenure if not provided."""
    if tenure is None:
        return "Please specify the tenure (number of years) for the instrument, e.g. 10 for a 10-year Bond."
    with Session(engine) as session:
        return data_model.get_calendar(instrument, tenure, session)


@tool
def next_auction(instrument: str, tenure: int | None = None):
    """Get the next auction details for a given instrument. The instrument must be 'Bond' or 'Bill'. tenure is the number of years e.g. 10 for a 10-year Bond. Ask the user to specify tenure if not provided."""
    if tenure is None:
        return "Please specify the tenure (number of years) for the instrument, e.g. 10 for a 10-year Bond."
    with Session(engine) as session:
        auctions = data_model.next_auction(instrument, tenure, session)
    if not auctions:
        return "No auction found for this instrument and tenure."
    return auction_to_text(auctions)


@tool
def last_auction(instrument: str, tenure: int | None = None):
    """Get the last auction date for a given instrument. The instrument must be 'Bond' or 'Bill'. tenure is the number of years e.g. 10 for a 10-year Bond. Ask the user to specify tenure if not provided."""
    if tenure is None:
        return "Please specify the tenure (number of years) for the instrument, e.g. 10 for a 10-year Bond."
    with Session(engine) as session:
        auctions = data_model.last_auction(instrument, tenure, session)
    if not auctions:
        return "No auction found for this instrument and tenure."
    return auction_to_text(auctions, action="last auction for ")


@tool
def get_auction_results(instrument: str, tenure: int | None = None):
    """Get the auction results for a given instrument e.g. bond yield to maturity, cut-off price, bid cover ratio. The instrument must be 'Bond' or 'Bill'. tenure is the number of years e.g. 10 for a 10-year Bond. Ask the user to specify tenure if not provided."""
    if tenure is None:
        return "Please specify the tenure (number of years) for the instrument, e.g. 10 for a 10-year Bond."
    with Session(engine) as session:
        auction = data_model.get_auction_results(instrument, tenure, session)
    if not auction:
        return "No auction found for this instrument and tenure."

    tense = "was held on"

    isin_text = (
        f"(ISIN: {auction.isin})"
        if getattr(auction, "isin", None)
        else "ISIN not available"
    )
    rate_text = f"{float(auction.rate):.2f}%" if auction.rate else "rate not available"
    ytm_text = (
        f"{float(auction.yield_to_maturity):.2f}%"
        if getattr(auction, "yield_to_maturity", None)
        else "N/A"
    )
    cutoff_text = (
        f"{float(auction.cut_off_price):.3f}"
        if getattr(auction, "cut_off_price", None)
        else "N/A"
    )

    return (
        f"The last auction for {tenure}-year {auction.instrument} {isin_text} {tense} {auction.auction_date.strftime('%Y-%m-%d')}. "
        f"Settlement was on {auction.settlement_date.strftime('%Y-%m-%d')}, and maturity is on {auction.maturity_date.strftime('%Y-%m-%d')}. "
        f"The coupon rate was {rate_text}, cut-off price {cutoff_text}, and yield to maturity {ytm_text}. "
        f"Amounts: {auction.offered:,} offered vs {auction.tendered:,} tendered. "
        f"Competitive offers: {auction.competitive_offer:,}, non-competitive offers: {auction.non_competitive_offer:,}. "
        f"Accepted bids: {auction.accepted_bids:,} (competitive: {auction.accepted_competitive_bids:,}, non-competitive: {auction.accepted_non_competitive_bids:,}). "
        f"Bid cover ratio was {auction.bid_cover_ratio:.3f}."
    )


@tool
def count_auctions(instrument: str, tenure: int | None = None):
    """Count the total number of auctions for a given instrument. The instrument must be 'Bond' or 'Bill'. tenure is the number of years e.g. 10 for a 10-year Bond. Ask the user to specify tenure if not provided."""
    if tenure is None:
        return "Please specify the tenure (number of years) for the instrument, e.g. 10 for a 10-year Bond."
    with Session(engine) as session:
        auctions = data_model.count_auctions(instrument, tenure, session)
    if not auctions:
        return "No auction found for this instrument and tenure."
    return auctions


tools = [next_auction, last_auction, count_auctions, get_calendar, get_auction_results]


def build_graph():

    llm = ChatGroq(
        model=config["GROQ_MODEL"],
        api_key=config.get("GROQ_API_KEY"),
        temperature=0,
    ).bind_tools(tools)

    classifier_llm = ChatGroq(
        model=config["GROQ_MODEL"],
        api_key=config.get("GROQ_API_KEY"),
        temperature=0,
    ).with_structured_output(QueryClassification)

    def capture_tool_output(state: AgentState) -> AgentState:
        last_msg = state["messages"][-1]
        if last_msg.type == "tool":
            state["tool_output"] = last_msg.content
        return state

    def classifier(state: AgentState) -> AgentState:
        query = state["messages"][-1].content
        classification_prompt = [
            SystemMessage(content=(
                "Classify the user's question about Uganda treasury bonds into one of these types:\n"
                "- next_auction: asking about upcoming/future auction dates\n"
                "- last_auction: asking about past/previous auction dates\n"
                "- auction_results: asking about yield, YTM, cut-off price, bid cover ratio, offered/tendered amounts\n"
                "- general: general knowledge questions about bonds (what is a bond, bond types, how bonds work, etc.)\n"
                "Also extract instrument (Bond or Bill) and tenure (number of years) if mentioned."
            )),
            HumanMessage(content=query),
        ]
        try:
            parsed = classifier_llm.invoke(classification_prompt)
            state["question_type"] = parsed.question_type
            state["instrument"] = parsed.instrument
            state["tenure"] = parsed.tenure
            logging.info(f"Classified as: {parsed.question_type}, instrument={parsed.instrument}, tenure={parsed.tenure}")
        except Exception as e:
            logging.error(f"Classification failed: {e}")
            state["question_type"] = QuestionType.GENERAL
        return state

    def our_agent(state: AgentState) -> AgentState:
        tool_output = state.get("tool_output")
        question_type = state.get("question_type")
        instrument = state.get("instrument")
        tenure = state.get("tenure")

        tool_section = (
            f"""
This information comes from trusted tools and databases. Treat it as authoritative.
Your response must include all available fields:
  • Instrument type (Bond or Bill), Tenure, ISIN
  • Coupon rate in % and currency
  • Auction date, Settlement date, Maturity date
  • Bid to cover ratio, Offered vs Tendered, Cut-off price, Yield to maturity (if available)

{tool_output}
"""
            if tool_output
            else ""
        )

        tool_instruction = ""
        if question_type == QuestionType.NEXT_AUCTION:
            tool_instruction = f"Use the `next_auction` tool for instrument='{instrument}' tenure={tenure}."
        elif question_type == QuestionType.LAST_AUCTION:
            tool_instruction = f"Use the `last_auction` tool for instrument='{instrument}' tenure={tenure}."
        elif question_type == QuestionType.AUCTION_RESULTS:
            tool_instruction = f"Use the `get_auction_results` tool for instrument='{instrument}' tenure={tenure}."
        elif question_type == QuestionType.GENERAL:
            tool_instruction = "This is a general knowledge question. Answer from your own knowledge. Do NOT call any tools."

        system_prompt = SystemMessage(
            content=f"""
            You are Bondy Chat, an AI financial assistant specializing in Uganda government securities.
            You provide accurate, concise, and user-friendly answers.

            Knowledge Scope:
            - You currently have data for Treasury Bonds only (2, 3, 5, 10, 15, 20, 25-year tenures).
            - Treasury Bills (T-Bills) data is not yet available. If asked about T-Bills, politely let the user know.
            - If tool output is provided, treat it as the correct and final answer. Do not add disclaimers.
            - If tool output is empty, politely say you don't have that information.

            {tool_instruction}

            {tool_section}

            Tense rules:
            - For future auctions: "is scheduled for [date]"
            - For past auctions: "was held on [date]"
            """
        )
        message = [system_prompt] + list(state["messages"])
        response = llm.invoke(message)
        return {"messages": list(state["messages"]) + [response]}

    def should_continue(state: AgentState) -> str:
        last_message = state["messages"][-1]
        if getattr(last_message, "tool_calls", []):
            return "continue"
        return "end"

    def route_by_question_type(state: AgentState) -> str:
        if state.get("question_type") == QuestionType.GENERAL:
            return "general"
        return "tools_needed"

    graph = StateGraph(AgentState)
    graph.add_node("classifier", classifier)
    graph.add_node("our_agent", our_agent)

    tool_node = ToolNode(tools=tools)
    graph.add_node("tools", tool_node)
    graph.add_node("capture_tool_output", capture_tool_output)

    graph.set_entry_point("classifier")
    graph.add_conditional_edges(
        "classifier",
        route_by_question_type,
        {"general": "our_agent", "tools_needed": "our_agent"},
    )
    graph.add_conditional_edges(
        "our_agent",
        should_continue,
        {"continue": "tools", "end": END},
    )
    graph.add_edge("tools", "capture_tool_output")
    graph.add_edge("capture_tool_output", "our_agent")

    compiled_graph = graph.compile()

    return compiled_graph
