import requests
import streamlit as st
from dotenv import load_dotenv, dotenv_values

load_dotenv()
config = dotenv_values("../.env")

API_URL = config.get("BACKEND_URL", "http://127.0.0.1:8000")

st.markdown("## 🔍 Check My Quote")
st.caption("Compare a bank-quoted price against the latest secondary market reference price.")
st.divider()


def fetch_bonds():
    try:
        resp = requests.get(f"{API_URL}/bonds/", timeout=10)
        return resp.json() if resp.status_code == 200 else []
    except Exception:
        return []


if st.button("🔄 Refresh bond list", key="refresh_bonds"):
    st.cache_data.clear()

bonds = fetch_bonds()

if not bonds:
    st.warning("No secondary market data loaded yet. Please upload secondary trade data first via the Load Data page.")
    st.stop()

bond_options = {b["label"]: b["isin"] for b in bonds}

with st.form("quote_check_form"):
    selected_label = st.selectbox("Select Bond", options=list(bond_options.keys()))
    col1, col2 = st.columns(2)
    with col1:
        quoted_price = st.number_input(
            "Bank Quoted Price (per 100 face value)",
            min_value=0.0,
            max_value=200.0,
            value=98.50,
            step=0.01,
            format="%.4f",
        )
    with col2:
        face_value = st.number_input(
            "Face Value (UGX)",
            min_value=1_000_000,
            value=10_000_000,
            step=1_000_000,
            format="%d",
        )
    submitted = st.form_submit_button("Check Quote", type="primary", use_container_width=True)

if submitted:
    isin = bond_options[selected_label]
    with st.spinner("Fetching market data..."):
        try:
            resp = requests.post(
                f"{API_URL}/check-quote/",
                json={"isin": isin, "quoted_price": quoted_price, "face_value": face_value},
                timeout=10,
            )
            if resp.status_code == 404:
                st.error(resp.json().get("detail", "No data found for this bond."))
                st.stop()
            data = resp.json()
        except Exception as e:
            st.error(f"Could not reach the API: {e}")
            st.stop()

    st.divider()
    st.markdown(f"### {data['verdict']}")
    st.caption(f"Market data as of **{data['data_as_of']}** — {data['trade_count']} trades, {data['total_volume_traded']:,} UGX total volume")

    col1, col2, col3 = st.columns(3)
    col1.metric("Market VWAP", f"{data['market_vwap']:.4f}", help="Volume-weighted average price from secondary market trades")
    col2.metric("Your Quoted Price", f"{data['quoted_price']:.4f}")
    col3.metric(
        "Price Difference",
        f"{data['price_difference']:+.4f}",
        delta=f"{data['price_difference_bps']:+.1f} pts",
        delta_color="normal",
    )

    col4, col5, col6 = st.columns(3)
    col4.metric("Market VWAP YTM", f"{data['market_vwap_ytm']:.4f}%", help="Volume-weighted average yield to maturity")
    col5.metric("UGX Impact", f"{data['ugx_impact']:+,.0f}", help="Monetary difference on your face value amount")
    col6.metric("Face Value", f"{data['face_value']:,.0f} UGX")

    with st.expander("Bond Details"):
        st.markdown(f"""
        | Field | Value |
        |---|---|
        | ISIN | `{data['isin']}` |
        | Instrument | {data['instrument']} |
        | Tenure | {data['tenure']} Year |
        | Coupon Rate | {data['coupon_rate']}% |
        | Maturity Date | {data['maturity_date']} |
        """)

    st.divider()
    st.caption(f"⚠️ {data['disclaimer']}")
