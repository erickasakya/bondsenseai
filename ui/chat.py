import re
import streamlit as st
from dotenv import load_dotenv, dotenv_values
from langchain_core.messages import AIMessage, HumanMessage
import requests

load_dotenv()
config = dotenv_values("../.env")

# Fields that indicate a structured auction detail response
AUCTION_FIELDS = [
    "ISIN",
    "Auction date",
    "Settlement date",
    "Maturity date",
    "Coupon rate",
    "Cut-off price",
    "Yield to maturity",
    "Amount offered",
    "Amount tendered",
    "Bid cover ratio",
]

TABLE_CSS = """
<style>
.bond-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.9rem;
    margin-top: 0.5rem;
    border-radius: 8px;
    overflow: hidden;
    box-shadow: 0 1px 4px rgba(0,0,0,0.3);
}
.bond-table th {
    background-color: #1e3a5f !important;
    color: #ffffff !important;
    text-align: left;
    padding: 10px 14px;
    font-weight: 600;
    width: 45%;
}
.bond-table td {
    padding: 9px 14px;
    color: #f0f4f8 !important;
    background-color: #1a2535 !important;
    border-bottom: 1px solid #2a3a50;
}
.bond-table tr:nth-child(even) td {
    background-color: #212d3d !important;
}
.bond-table tr:last-child td { border-bottom: none; }
.bond-table .section-header td {
    background-color: #0f1b2d !important;
    color: #7eb3e0 !important;
    font-weight: 700;
    padding: 7px 14px;
    font-size: 0.78rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    border-bottom: 1px solid #2a3a50;
}
</style>
"""

FIELD_SECTIONS = {
    "Bond Details": [
        "Instrument type and tenure",
        "ISIN",
        "Coupon rate",
        "Maturity date",
    ],
    "Auction Dates": ["Auction date", "Settlement date"],
    "Pricing": ["Cut-off price", "Yield to maturity"],
    "Volume": [
        "Amount offered",
        "Amount tendered",
        "Competitive offers",
        "Non-competitive offers",
    ],
    "Accepted Bids": [
        "Accepted bids",
        "Competitive accepted bids",
        "Non-competitive accepted bids",
        "Bid cover ratio",
    ],
}


def _fmt_number(val: str) -> str:
    """Format large numbers with commas if numeric."""
    clean = val.strip().replace(",", "")
    try:
        n = float(clean)
        if n >= 1_000_000:
            return f"{n:,.0f}"
    except ValueError:
        pass
    return val.strip()


def _parse_fields(text: str) -> dict:
    """Extract key: value pairs from the response text."""
    fields = {}
    for line in text.splitlines():
        if ":" in line:
            parts = line.split(":", 1)
            key = parts[0].strip().lstrip("•-* ")
            val = parts[1].strip() if len(parts) > 1 else ""
            if key and val:
                fields[key] = val
    return fields


def _build_table(fields: dict) -> str:
    rows = ""
    rendered_keys = set()

    for section, section_keys in FIELD_SECTIONS.items():
        section_rows = ""
        for key in section_keys:
            # fuzzy match — check if any parsed key contains this field name
            matched_key = next((k for k in fields if key.lower() in k.lower()), None)
            if matched_key and matched_key not in rendered_keys:
                val = _fmt_number(fields[matched_key])
                section_rows += f"<tr><th>{matched_key}</th><td>{val}</td></tr>"
                rendered_keys.add(matched_key)

        if section_rows:
            rows += f'<tr class="section-header"><td colspan="2">{section}</td></tr>'
            rows += section_rows

    # catch any remaining fields not in sections
    remaining = ""
    for key, val in fields.items():
        if key not in rendered_keys:
            remaining += f"<tr><th>{key}</th><td>{_fmt_number(val)}</td></tr>"

    if remaining:
        rows += '<tr class="section-header"><td colspan="2">Other</td></tr>'
        rows += remaining

    return f'<table class="bond-table">{rows}</table>'


def render_response(content: str):
    """Render plain text or a structured table if auction fields are detected."""
    has_detail = sum(1 for f in AUCTION_FIELDS if f.lower() in content.lower()) >= 3

    if not has_detail:
        st.markdown(content)
        return

    # Split summary sentence(s) from the detail lines
    lines = content.splitlines()
    summary_lines = []
    detail_lines = []

    for line in lines:
        stripped = line.strip().lstrip("•-* ")
        is_field = (
            any(f.lower() in stripped.lower() for f in AUCTION_FIELDS)
            and ":" in stripped
        )
        if is_field:
            detail_lines.append(line)
        else:
            if stripped:
                summary_lines.append(line)

    if summary_lines:
        st.markdown("\n".join(summary_lines))

    if detail_lines:
        fields = _parse_fields("\n".join(detail_lines))
        if fields:
            st.markdown(TABLE_CSS, unsafe_allow_html=True)
            st.markdown(_build_table(fields), unsafe_allow_html=True)


# ── Page setup ────────────────────────────────────────────────────────────────
SUGGESTIONS = [
    "📅 When is the next 10-year Bond auction?",
    "📈 What is the yield on a 15-year Bond?",
    "🏦 What is a Treasury Bond?",
    "📊 What was the last 2-year Bond auction result?",
    "💰 What types of government securities are available in Uganda?",
]

st.markdown(
    """
    <style>
        .stChatMessage { border-radius: 12px; }
    </style>
""",
    unsafe_allow_html=True,
)

if "messages" not in st.session_state:
    st.session_state.messages = []

if "pending_prompt" not in st.session_state:
    st.session_state.pending_prompt = None


def generate_response(msg: str) -> str:
    try:
        backend_url = config["BACKEND_URL"]
        response = requests.post(f"{backend_url}/chat", json={"message": msg})
        content = response.json()["content"]
    except Exception as e:
        content = "Sorry, am unable to responde now to your question. Please try again."
    st.session_state.messages.append(AIMessage(content=content))
    return content


# ── Hero (only when no messages) ─────────────────────────────────────────────
if not st.session_state.messages:
    st.markdown(
        """
        <div style="text-align:center;padding:2rem 0 1rem 0;">
            <h1 style="font-size:2.4rem;font-weight:800;color:#0f1b2d;margin-bottom:0.2rem;">
                📊 BondSense AI
            </h1>
            <p style="font-size:1rem;color:#6b7280;">
                Your friendly guide to Uganda Government Securities — no finance jargon.
            </p>
        </div>
    """,
        unsafe_allow_html=True,
    )

    cols = st.columns(len(SUGGESTIONS))
    for i, suggestion in enumerate(SUGGESTIONS):
        with cols[i]:
            if st.button(suggestion, key=f"chip_{i}", use_container_width=True):
                st.session_state.pending_prompt = suggestion
                st.rerun()

# ── Chat history ──────────────────────────────────────────────────────────────
for message in st.session_state.messages:
    if isinstance(message, HumanMessage):
        with st.chat_message("human", avatar="🧑"):
            st.markdown(message.content)
    elif isinstance(message, AIMessage):
        with st.chat_message("ai", avatar="📊"):
            render_response(message.content)

# ── Handle suggestion chip click ─────────────────────────────────────────────
if st.session_state.pending_prompt:
    prompt = st.session_state.pending_prompt
    st.session_state.pending_prompt = None
    st.session_state.messages.append(HumanMessage(content=prompt))
    with st.chat_message("human", avatar="🧑"):
        st.markdown(prompt)
    with st.chat_message("ai", avatar="📊"):
        with st.spinner("Bondy is thinking..."):
            content = generate_response(prompt)
        render_response(content)
    st.rerun()

# ── Chat input ────────────────────────────────────────────────────────────────
if msg := st.chat_input("Ask any Treasury Bond question..."):
    st.session_state.messages.append(HumanMessage(content=msg))
    with st.chat_message("human", avatar="🧑"):
        st.markdown(msg)
    with st.chat_message("ai", avatar="📊"):
        with st.spinner("Bondy is thinking..."):
            content = generate_response(msg)
        render_response(content)
    st.rerun()
