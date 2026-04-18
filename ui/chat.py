import streamlit as st
from dotenv import load_dotenv, dotenv_values
from langchain_core.messages import AIMessage, HumanMessage
import requests

load_dotenv()
config = dotenv_values("../.env")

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
        .hero { text-align: center; padding: 2rem 0 1rem 0; }
        .hero h1 { font-size: 2.4rem; font-weight: 800; color: #0f1b2d; margin-bottom: 0.2rem; }
        .hero p  { font-size: 1rem; color: #6b7280; }
        .chip-row { display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; margin: 1rem 0 1.5rem 0; }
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
        content = "Sorry, there was an error in our system. Please try again."
    st.session_state.messages.append(AIMessage(content=content))
    return content


# --- Hero header (only when no messages yet) ---
if not st.session_state.messages:
    st.markdown(
        """
        <div class="hero">
            <h1>📊 BondSense AI</h1>
            <p>Your friendly guide to Uganda Treasury Bonds.</p>
        </div>
    """,
        unsafe_allow_html=True,
    )

    st.markdown("<div class='chip-row'>", unsafe_allow_html=True)
    cols = st.columns(len(SUGGESTIONS))
    for i, suggestion in enumerate(SUGGESTIONS):
        with cols[i]:
            if st.button(suggestion, key=f"chip_{i}", use_container_width=True):
                st.session_state.pending_prompt = suggestion
                st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)

# --- Chat history ---
for message in st.session_state.messages:
    if isinstance(message, HumanMessage):
        with st.chat_message("human", avatar="🧑"):
            st.markdown(message.content)
    elif isinstance(message, AIMessage):
        with st.chat_message("ai", avatar="📊"):
            st.markdown(message.content)

# --- Handle suggestion chip click ---
if st.session_state.pending_prompt:
    prompt = st.session_state.pending_prompt
    st.session_state.pending_prompt = None
    st.session_state.messages.append(HumanMessage(content=prompt))
    with st.chat_message("human", avatar="🧑"):
        st.markdown(prompt)
    with st.chat_message("ai", avatar="📊"):
        with st.spinner("Bondy is thinking..."):
            content = generate_response(prompt)
        st.markdown(content)
    st.rerun()

# --- Chat input ---
if msg := st.chat_input("Ask any Treasury Bond question..."):
    st.session_state.messages.append(HumanMessage(content=msg))
    with st.chat_message("human", avatar="🧑"):
        st.markdown(msg)
    with st.chat_message("ai", avatar="📊"):
        with st.spinner("Bondy is thinking..."):
            content = generate_response(msg)
        st.markdown(content)
    st.rerun()
