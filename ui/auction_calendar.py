import calendar
import requests
import streamlit as st
from datetime import date, datetime
from dotenv import load_dotenv, dotenv_values

load_dotenv()
config = dotenv_values("../.env")
API_URL = config.get("BACKEND_URL", "http://127.0.0.1:8000")

# Colour per tenure group so bonds are visually distinct on the calendar
TENURE_COLORS = {
    2:  {"bg": "#1a4a7a", "text": "#ffffff"},
    3:  {"bg": "#1e6b4a", "text": "#ffffff"},
    5:  {"bg": "#7a3a1a", "text": "#ffffff"},
    10: {"bg": "#5a1a7a", "text": "#ffffff"},
    15: {"bg": "#7a1a3a", "text": "#ffffff"},
    20: {"bg": "#1a5a6b", "text": "#ffffff"},
    25: {"bg": "#4a4a1a", "text": "#ffffff"},
}
DEFAULT_COLOR = {"bg": "#2a3a50", "text": "#ffffff"}

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def fetch_auctions(year: int, month: int) -> list:
    try:
        r = requests.get(f"{API_URL}/auction-calendar/", params={"year": year, "month": month}, timeout=10)
        return r.json() if r.status_code == 200 else []
    except Exception:
        return []


def group_by_date(auctions: list) -> dict:
    grouped = {}
    for a in auctions:
        d = a["auction_date"]
        grouped.setdefault(d, []).append(a)
    return grouped


def bond_chip(bond: dict) -> str:
    tenure = bond["tenure"]
    rate = bond["rate"]
    colors = TENURE_COLORS.get(tenure, DEFAULT_COLOR)
    label = f"{tenure}Y"
    if rate:
        label += f" · {rate}%"
    return (
        f"<span style='"
        f"background:{colors['bg']};color:{colors['text']};"
        f"padding:2px 7px;border-radius:10px;font-size:0.72rem;"
        f"font-weight:600;display:inline-block;margin:1px 1px;"
        f"white-space:nowrap;'>{label}</span>"
    )


def render_calendar(year: int, month: int, auctions_by_date: dict, today: date):
    cal = calendar.monthcalendar(year, month)
    month_name = datetime(year, month, 1).strftime("%B %Y")

    # Header row
    header_cells = "".join(
        f"<th style='padding:8px;text-align:center;color:#7eb3e0;"
        f"font-size:0.8rem;font-weight:600;border-bottom:1px solid #2a3a50;'>{d}</th>"
        for d in WEEKDAYS
    )

    rows_html = ""
    for week in cal:
        cells = ""
        for day in week:
            if day == 0:
                cells += "<td style='background:#0a1220;border:1px solid #1a2535;'></td>"
                continue

            cell_date = date(year, month, day)
            date_str = str(cell_date)
            day_auctions = auctions_by_date.get(date_str, [])

            is_today = cell_date == today
            is_past = cell_date < today
            has_auction = len(day_auctions) > 0

            # Cell background
            if is_today:
                bg = "#1e3a5f"
                border = "2px solid #7eb3e0"
            elif has_auction:
                bg = "#0f2a1a"
                border = "1px solid #1e6b4a"
            elif is_past:
                bg = "#0d1520"
                border = "1px solid #1a2535"
            else:
                bg = "#111d2e"
                border = "1px solid #1a2535"

            day_label_color = "#7eb3e0" if is_today else ("#4a5a6a" if is_past else "#c8d8e8")
            chips = "".join(bond_chip(b) for b in day_auctions)

            cells += (
                f"<td style='background:{bg};border:{border};padding:6px 5px;"
                f"vertical-align:top;min-width:90px;min-height:70px;'>"
                f"<div style='font-size:0.85rem;font-weight:700;color:{day_label_color};"
                f"margin-bottom:4px;'>{day}</div>"
                f"<div style='display:flex;flex-wrap:wrap;gap:2px;'>{chips}</div>"
                f"</td>"
            )
        rows_html += f"<tr>{cells}</tr>"

    return f"""
    <table style='width:100%;border-collapse:collapse;table-layout:fixed;'>
        <thead><tr>{header_cells}</tr></thead>
        <tbody>{rows_html}</tbody>
    </table>
    """


def render_auction_list(auctions_by_date: dict, year: int, month: int):
    """Render a clean list of all auction dates in the month."""
    if not auctions_by_date:
        return
    st.markdown("#### 📋 Auction Schedule")
    for date_str in sorted(auctions_by_date.keys()):
        bonds = auctions_by_date[date_str]
        d = datetime.strptime(date_str, "%Y-%m-%d")
        bond_labels = ", ".join(
            f"**{b['tenure']}-Year Bond** ({b['rate']}% coupon)" for b in bonds
        )
        settlement = bonds[0]["settlement_date"]
        st.markdown(
            f"🗓️ **{d.strftime('%d %B %Y')}** — {bond_labels} &nbsp;·&nbsp; "
            f"<span style='color:#7eb3e0;font-size:0.85rem;'>Settlement: {settlement}</span>",
            unsafe_allow_html=True,
        )


# ── Page ──────────────────────────────────────────────────────────────────────
st.markdown("## 🗓️ Primary Bond Auction Calendar")
st.caption("Bank of Uganda — Scheduled Treasury Bond Auctions")
st.divider()

today = date.today()

# ── Month navigation ──────────────────────────────────────────────────────────
if "cal_year" not in st.session_state:
    st.session_state.cal_year = today.year
if "cal_month" not in st.session_state:
    st.session_state.cal_month = today.month

col_prev, col_title, col_next = st.columns([1, 4, 1])

with col_prev:
    if st.button("◀ Previous", use_container_width=True):
        if st.session_state.cal_month == 1:
            st.session_state.cal_month = 12
            st.session_state.cal_year -= 1
        else:
            st.session_state.cal_month -= 1
        st.rerun()

with col_title:
    month_label = datetime(st.session_state.cal_year, st.session_state.cal_month, 1).strftime("%B %Y")
    is_current = (st.session_state.cal_year == today.year and st.session_state.cal_month == today.month)
    badge = " <span style='background:#1e6b4a;color:#fff;padding:2px 8px;border-radius:8px;font-size:0.75rem;'>Today</span>" if is_current else ""
    st.markdown(
        f"<h3 style='text-align:center;color:#c8d8e8;margin:0;'>{month_label}{badge}</h3>",
        unsafe_allow_html=True,
    )

with col_next:
    if st.button("Next ▶", use_container_width=True):
        if st.session_state.cal_month == 12:
            st.session_state.cal_month = 1
            st.session_state.cal_year += 1
        else:
            st.session_state.cal_month += 1
        st.rerun()

# Jump to today button
col_jump, _ = st.columns([1, 5])
with col_jump:
    if not is_current:
        if st.button("↩ Back to Today", use_container_width=True):
            st.session_state.cal_year = today.year
            st.session_state.cal_month = today.month
            st.rerun()

st.markdown("<div style='margin-top:0.5rem;'></div>", unsafe_allow_html=True)

# ── Fetch & render ────────────────────────────────────────────────────────────
auctions = fetch_auctions(st.session_state.cal_year, st.session_state.cal_month)
auctions_by_date = group_by_date(auctions)

calendar_html = render_calendar(
    st.session_state.cal_year,
    st.session_state.cal_month,
    auctions_by_date,
    today,
)
st.markdown(calendar_html, unsafe_allow_html=True)

st.divider()
render_auction_list(auctions_by_date, st.session_state.cal_year, st.session_state.cal_month)

# ── Legend ────────────────────────────────────────────────────────────────────
st.divider()
st.markdown("#### 🎨 Bond Tenure Legend")
legend_cols = st.columns(len(TENURE_COLORS))
for i, (tenure, colors) in enumerate(TENURE_COLORS.items()):
    with legend_cols[i]:
        st.markdown(
            f"<div style='background:{colors['bg']};color:{colors['text']};"
            f"padding:5px 10px;border-radius:8px;text-align:center;"
            f"font-size:0.8rem;font-weight:600;'>{tenure}-Year Bond</div>",
            unsafe_allow_html=True,
        )

if not auctions:
    st.info("No auction data found for this month. Upload auction calendar data via the Load Data page.")

st.caption("⚠️ Data is for informational purposes only and does not constitute investment advice.")
