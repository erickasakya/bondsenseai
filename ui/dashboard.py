import requests
import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
from dotenv import load_dotenv, dotenv_values

load_dotenv()
config = dotenv_values("../.env")
API_URL = config.get("BACKEND_URL", "http://127.0.0.1:8000")

CHART_THEME = {
    "bond_color": "#1e3a5f",
    "bill_color": "#2ecc71",
    "accent": "#e67e22",
    "bg": "#ffffff",
    "axis_color": "#333333",
    "tick_font": dict(color="#333333", size=12),
    "title_font": dict(color="#333333", size=13),
}


def fmt_ugx(value: float) -> str:
    if value >= 1_000_000_000_000:
        return f"UGX {value / 1_000_000_000_000:.2f}T"
    if value >= 1_000_000_000:
        return f"UGX {value / 1_000_000_000:.1f}B"
    if value >= 1_000_000:
        return f"UGX {value / 1_000_000:.1f}M"
    return f"UGX {value:,.0f}"


def fetch_next_auctions():
    try:
        r = requests.get(f"{API_URL}/next-auctions/", timeout=10)
        return r.json() if r.status_code == 200 else []
    except Exception:
        return []


def build_marquee(auctions: list) -> str:
    if not auctions:
        return ""

    # Group by auction_date
    by_date: dict = {}
    for a in auctions:
        by_date.setdefault(a["auction_date"], []).append(a)

    segments = []
    for auction_date, bonds in by_date.items():
        from datetime import datetime, date as date_type

        d = datetime.strptime(auction_date, "%Y-%m-%d").date()
        today = date_type.today()
        days_away = (d - today).days

        if days_away == 0:
            when = "<span style='color:#e67e22;font-weight:700;'>TODAY</span>"
        elif days_away == 1:
            when = "<span style='color:#f1c40f;font-weight:700;'>TOMORROW</span>"
        else:
            when = f"<span style='color:#7eb3e0;font-weight:600;'>in {days_away} days</span>"

        bond_labels = " &nbsp;·&nbsp; ".join(
            f"<span style='background:#1e3a5f;color:#fff;padding:1px 7px;"
            f"border-radius:8px;font-size:0.8rem;font-weight:600;'>"
            f"{b['tenure']}Y {b['rate']}%</span>"
            for b in bonds
        )
        settlement = bonds[0]["settlement_date"]
        segments.append(
            f"🗓️ <strong>{d.strftime('%d %b %Y')}</strong> ({when}) &nbsp;—&nbsp; "
            f"{bond_labels} &nbsp;·&nbsp; "
            f"<span style='color:#aab8c8;font-size:0.82rem;'>Settlement: {settlement}</span>"
        )

    content = "&nbsp;&nbsp;&nbsp;&nbsp;❙&nbsp;&nbsp;&nbsp;&nbsp;".join(segments)
    return f"""
    <div style='
        background: linear-gradient(90deg, #0a1628 0%, #0f1b2d 100%);
        border: 1px solid #1e3a5f;
        border-radius: 8px;
        padding: 10px 0;
        overflow: hidden;
        margin-bottom: 0.5rem;
    '>
        <div style='display:flex;align-items:center;'>
            <span style='
                background:#1e3a5f;color:#7eb3e0;
                padding:8px 14px;font-size:0.75rem;
                font-weight:700;letter-spacing:0.08em;
                white-space:nowrap;flex-shrink:0;
                border-right:1px solid #2a3a50;
                margin-right:12px;
            '>📅 UPCOMING BOND AUCTIONS BY BOU</span>
            <marquee behavior="scroll" direction="left" scrollamount="4"
                style='color:#c8d8e8;font-size:0.85rem;line-height:1.6;flex:1;'>
                {content}
            </marquee>
        </div>
    </div>
    """


def fetch_trade_dates():
    try:
        r = requests.get(f"{API_URL}/trade-dates/", timeout=10)
        return r.json() if r.status_code == 200 else []
    except Exception:
        return []


def fetch_summary(selected_date=None):
    try:
        params = {"date": selected_date} if selected_date else {}
        r = requests.get(f"{API_URL}/market-summary/", params=params, timeout=10)
        return r.json() if r.status_code == 200 else None
    except Exception:
        return None


def fetch_volume_breakdown(selected_date=None):
    try:
        params = {"date": selected_date} if selected_date else {}
        r = requests.get(f"{API_URL}/volume-breakdown/", params=params, timeout=10)
        return r.json() if r.status_code == 200 else []
    except Exception:
        return []


def fetch_yield_history(isin: str):
    try:
        r = requests.get(f"{API_URL}/yield-history/{isin}", timeout=10)
        return r.json() if r.status_code == 200 else []
    except Exception:
        return []


# ── Header ────────────────────────────────────────────────────────────────────
st.markdown("## 📈 Daily Market Dashboard")
st.caption("Uganda Government Securities — Secondary Market Activity")

# ── Upcoming auctions marquee ─────────────────────────────────────────────────
next_auctions = fetch_next_auctions()
marquee_html = build_marquee(next_auctions)
if marquee_html:
    st.markdown(marquee_html, unsafe_allow_html=True)

# ── Date picker in sidebar ────────────────────────────────────────────────────
trade_dates = fetch_trade_dates()

if trade_dates:
    with st.sidebar:
        st.markdown("### 🗓️ View Date")
        selected_date = st.selectbox(
            "Select trading date",
            options=trade_dates,
            index=0,
            help="Defaults to the most recent date. Select a past date to view historical performance.",
            key="dashboard_date",
        )
        if selected_date != trade_dates[0]:
            st.caption(f"📅 Viewing historical data for **{selected_date}**")
        else:
            st.caption("📅 Viewing latest available data")
else:
    selected_date = None

# show selected date as a badge next to the header
if trade_dates:
    col_title, col_date = st.columns([3, 1])
    with col_date:
        label = f"📅 {selected_date}" if selected_date else ""
        is_latest = selected_date == trade_dates[0] if trade_dates else True
        badge_color = "#2ecc71" if is_latest else "#e67e22"
        st.markdown(
            f"<div style='text-align:right; padding-top:6px;'>"
            f"<span style='background:{badge_color};color:white;padding:4px 10px;"
            f"border-radius:12px;font-size:0.85rem;font-weight:600;'>{label}</span></div>",
            unsafe_allow_html=True,
        )

st.divider()

summary = fetch_summary(selected_date)
vol_breakdown = fetch_volume_breakdown(selected_date)

if not summary:
    st.info(
        "No market data loaded yet. Upload secondary market reports via the Load Data page."
    )
    st.stop()

trade_date = summary["trade_date"]
total_vol = summary["total_volume"]
bond_vol = summary["bond_volume"]
bill_vol = summary["bill_volume"]
ytm_min = summary["ytm_min"]
ytm_max = summary["ytm_max"]
top_bonds = summary["top_bonds"]

# ── Plain English Summary ─────────────────────────────────────────────────────
bond_pct = round((bond_vol / total_vol) * 100) if total_vol else 0
bill_pct = 100 - bond_pct
dominant = "Treasury Bonds" if bond_vol >= bill_vol else "Treasury Bills"
top_bond = top_bonds[0] if top_bonds else None

summary_text = (
    f"**{fmt_ugx(total_vol)}** traded on **{trade_date}**. "
    f"{dominant} dominated activity at **{max(bond_pct, bill_pct)}%** of total volume. "
)
if top_bond:
    summary_text += (
        f"The most active bond was the **{top_bond['coupon_rate']}% bond maturing {top_bond['maturity_date']}** "
        f"with {fmt_ugx(top_bond['volume'])} traded at a yield of **{top_bond['vwap_ytm']}%**. "
    )
if ytm_min and ytm_max:
    summary_text += f"Bond yields ranged from **{ytm_min}%** to **{ytm_max}%**."

st.info(f"🗓️ **Market Snapshot — {trade_date}**\n\n{summary_text}")

# ── KPI Metrics ───────────────────────────────────────────────────────────────
col1, col2, col3, col4 = st.columns(4)
col1.metric("Total Volume Traded", fmt_ugx(total_vol))
col2.metric("Treasury Bonds", fmt_ugx(bond_vol), f"{bond_pct}% of total")
col3.metric("Treasury Bills", fmt_ugx(bill_vol), f"{bill_pct}% of total")
col4.metric(
    "Bond Yield Range",
    f"{ytm_min}% – {ytm_max}%" if ytm_min and ytm_max else "N/A",
    help="Min to max yield across all bond trades today",
)

st.divider()

# ── Charts Row 1: Volume split + Top bonds bar ────────────────────────────────
col_left, col_right = st.columns([1, 2])

with col_left:
    st.markdown("#### Bond vs Bill Volume")
    fig_pie = go.Figure(
        go.Pie(
            labels=["Treasury Bonds", "Treasury Bills"],
            values=[bond_vol, bill_vol],
            hole=0.55,
            marker_colors=[CHART_THEME["bond_color"], CHART_THEME["bill_color"]],
            textinfo="label+percent",
            hovertemplate="%{label}<br>%{value:,.0f} UGX<extra></extra>",
        )
    )
    fig_pie.update_layout(
        showlegend=False,
        margin=dict(t=10, b=10, l=10, r=10),
        height=280,
        paper_bgcolor=CHART_THEME["bg"],
    )
    st.plotly_chart(fig_pie, width="stretch")

with col_right:
    st.markdown("#### Top Traded Bonds by Volume")
    if top_bonds:
        labels = [f"{b['coupon_rate']}%\n{b['maturity_date']}" for b in top_bonds]
        volumes = [b["volume"] for b in top_bonds]
        ytms = [b["vwap_ytm"] for b in top_bonds]

        fig_bar = go.Figure()
        fig_bar.add_trace(
            go.Bar(
                x=labels,
                y=volumes,
                marker_color=CHART_THEME["bond_color"],
                text=[fmt_ugx(v) for v in volumes],
                textposition="outside",
                customdata=ytms,
                hovertemplate="<b>%{x}</b><br>Volume: %{y:,.0f} UGX<br>VWAP Yield: %{customdata}%<extra></extra>",
                name="Volume",
            )
        )
        fig_bar.update_layout(
            xaxis_title=None,
            yaxis_title="Volume (UGX)",
            yaxis_tickformat=".2s",
            plot_bgcolor=CHART_THEME["bg"],
            paper_bgcolor=CHART_THEME["bg"],
            margin=dict(t=20, b=10, l=10, r=10),
            height=280,
            showlegend=False,
            xaxis=dict(
                tickfont=CHART_THEME["tick_font"],
                title_font=CHART_THEME["title_font"],
                color=CHART_THEME["axis_color"],
            ),
            yaxis=dict(
                tickfont=CHART_THEME["tick_font"],
                title_font=CHART_THEME["title_font"],
                color=CHART_THEME["axis_color"],
            ),
        )
        st.plotly_chart(fig_bar, width="stretch")

st.divider()

# ── Charts Row 2: Treemap + Yield scatter ─────────────────────────────────────
col_left2, col_right2 = st.columns([1, 1])

with col_left2:
    st.markdown("#### Volume Distribution by Bond")
    if vol_breakdown:
        labels = [v["label"] for v in vol_breakdown[:8]]
        values = [v["volume"] for v in vol_breakdown[:8]]
        fig_treemap = px.treemap(
            names=labels,
            parents=["" for _ in labels],
            values=values,
            color=values,
            color_continuous_scale=["#d6e4f0", CHART_THEME["bond_color"]],
        )
        fig_treemap.update_traces(
            texttemplate="<b>%{label}</b><br>%{value:,.0f}",
            hovertemplate="<b>%{label}</b><br>Volume: %{value:,.0f} UGX<extra></extra>",
        )
        fig_treemap.update_layout(
            margin=dict(t=10, b=10, l=10, r=10),
            height=300,
            coloraxis_showscale=False,
        )
        st.plotly_chart(fig_treemap, width="stretch")

with col_right2:
    st.markdown("#### Yield vs Volume")
    if top_bonds:
        fig_scatter = go.Figure()
        fig_scatter.add_trace(
            go.Scatter(
                x=[b["vwap_ytm"] for b in top_bonds],
                y=[b["volume"] for b in top_bonds],
                mode="markers+text",
                marker=dict(
                    size=[max(12, b["trade_count"] * 4) for b in top_bonds],
                    color=CHART_THEME["bond_color"],
                    opacity=0.8,
                    line=dict(width=1, color="white"),
                ),
                text=[f"{b['coupon_rate']}%" for b in top_bonds],
                textposition="top center",
                hovertemplate="<b>%{text}</b><br>Yield: %{x}%<br>Volume: %{y:,.0f} UGX<extra></extra>",
            )
        )
        fig_scatter.update_layout(
            xaxis_title="VWAP Yield (%)",
            yaxis_title="Volume (UGX)",
            yaxis_tickformat=".2s",
            plot_bgcolor=CHART_THEME["bg"],
            paper_bgcolor=CHART_THEME["bg"],
            margin=dict(t=20, b=10, l=10, r=10),
            height=300,
            showlegend=False,
            xaxis=dict(
                tickfont=CHART_THEME["tick_font"],
                title_font=CHART_THEME["title_font"],
                color=CHART_THEME["axis_color"],
            ),
            yaxis=dict(
                tickfont=CHART_THEME["tick_font"],
                title_font=CHART_THEME["title_font"],
                color=CHART_THEME["axis_color"],
            ),
        )
        st.plotly_chart(fig_scatter, width="stretch")

st.divider()

# ── Yield History per Bond ────────────────────────────────────────────────────
st.markdown("#### 📉 Yield Trend — Track a Bond Over Time")
st.caption("Select a bond to see how its yield has moved across trading days.")

if top_bonds:
    bond_options = {
        f"{b['coupon_rate']}% Bond — Matures {b['maturity_date']}": b["isin"]
        for b in top_bonds
    }
    selected_label = st.selectbox(
        "Select Bond", options=list(bond_options.keys()), key="yield_history_select"
    )
    selected_isin = bond_options[selected_label]

    history = fetch_yield_history(selected_isin)
    if len(history) > 1:
        dates = [h["trade_date"] for h in history]
        ytms = [h["vwap_ytm"] for h in history]
        volumes = [h["total_volume"] for h in history]

        fig_line = go.Figure()
        fig_line.add_trace(
            go.Scatter(
                x=dates,
                y=ytms,
                mode="lines+markers",
                name="VWAP Yield (%)",
                line=dict(color=CHART_THEME["bond_color"], width=2.5),
                marker=dict(size=8),
                hovertemplate="Date: %{x}<br>Yield: %{y}%<extra></extra>",
            )
        )
        fig_line.add_trace(
            go.Bar(
                x=dates,
                y=volumes,
                name="Volume (UGX)",
                yaxis="y2",
                marker_color=CHART_THEME["accent"],
                opacity=0.3,
                hovertemplate="Date: %{x}<br>Volume: %{y:,.0f} UGX<extra></extra>",
            )
        )
        fig_line.update_layout(
            yaxis=dict(
                title="Yield (%)",
                ticksuffix="%",
                tickfont=CHART_THEME["tick_font"],
                title_font=CHART_THEME["title_font"],
                color=CHART_THEME["axis_color"],
            ),
            yaxis2=dict(
                title="Volume (UGX)",
                overlaying="y",
                side="right",
                tickformat=".2s",
                showgrid=False,
                tickfont=CHART_THEME["tick_font"],
                title_font=CHART_THEME["title_font"],
                color=CHART_THEME["axis_color"],
            ),
            xaxis=dict(
                tickfont=CHART_THEME["tick_font"], color=CHART_THEME["axis_color"]
            ),
            plot_bgcolor=CHART_THEME["bg"],
            paper_bgcolor=CHART_THEME["bg"],
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.02,
                xanchor="right",
                x=1,
                font=dict(color="#333333"),
            ),
            margin=dict(t=30, b=10, l=10, r=10),
            height=350,
            hovermode="x unified",
        )
        st.plotly_chart(fig_line, width="stretch")
    else:
        st.caption(
            "Only one day of data available for this bond. Upload more reports to see the trend."
        )

st.divider()

# ── Top Bonds Table ───────────────────────────────────────────────────────────
st.markdown("#### 🏆 Top Traded Bonds — Detail")
if top_bonds:
    import pandas as pd

    df = pd.DataFrame(top_bonds)
    df = df.rename(
        columns={
            "coupon_rate": "Coupon Rate (%)",
            "maturity_date": "Maturity Date",
            "tenure": "Tenure (Yrs)",
            "volume": "Volume (UGX)",
            "vwap_ytm": "VWAP Yield (%)",
            "vwap_price": "VWAP Price",
            "trade_count": "No. of Trades",
            "isin": "Bond ID",
        }
    )
    df["Volume (UGX)"] = df["Volume (UGX)"].apply(lambda x: f"{x:,.0f}")
    st.dataframe(df.drop(columns=["Bond ID"]), width="stretch", hide_index=True)

st.caption(
    "⚠️ Data is for informational purposes only and does not constitute investment advice."
)
