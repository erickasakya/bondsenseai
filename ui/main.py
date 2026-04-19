import streamlit as st

st.set_page_config(
    page_title="BondSense AI",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
    <style>
        [data-testid="stSidebar"] { background-color: #0f1b2d; }
        [data-testid="stSidebarNav"] a { color: #e8edf2 !important; border-radius: 8px; padding: 6px 12px; }
        [data-testid="stSidebarNav"] a:hover { background-color: #1e3a5f; }
        [data-testid="stSidebar"] h1,
        [data-testid="stSidebar"] h2,
        [data-testid="stSidebar"] h3,
        [data-testid="stSidebar"] p,
        [data-testid="stSidebar"] span,
        [data-testid="stSidebar"] .stMarkdown { color: #e8edf2 !important; }
    </style>
""", unsafe_allow_html=True)

with st.sidebar:
    st.markdown("## 📊 BondSense AI")
    st.caption("Uganda Government Securities Assistant")
    st.divider()

dashboard = st.Page(
    "dashboard.py", title="Market Dashboard", icon=":material/bar_chart:", default=True
)
retrieve_generate_chat = st.Page(
    "chat.py", title="BondyChat", icon=":material/chat:"
)
auction_cal = st.Page(
    "auction_calendar.py", title="Auction Calendar", icon=":material/calendar_month:"
)
quote_checker = st.Page(
    "quote_check.py", title="Check My Quote", icon=":material/price_check:"
)
load_split_store = st.Page(
    "upload.py", title="Load Data", icon=":material/upload_file:"
)

pg = st.navigation([dashboard, retrieve_generate_chat, auction_cal, quote_checker, load_split_store])
pg.run()
