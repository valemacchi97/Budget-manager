import os
import streamlit as st
from budget_core import BudgetStore

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "data", "budget.db")

st.set_page_config(
    page_title="Budget Manager",
    page_icon="⚡",
    layout="wide",
)

st.markdown(
    """
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Syne:wght@700;800&family=Plus+Jakarta+Sans:wght@500;700;800&display=swap');

        #MainMenu, footer {visibility: hidden;}

        .stApp, [data-testid="stAppViewContainer"] {
            background:
                radial-gradient(circle at 12% 18%, #FF2E93 0%, transparent 38%),
                radial-gradient(circle at 88% 15%, #00F5D4 0%, transparent 40%),
                radial-gradient(circle at 75% 88%, #FEE440 0%, transparent 38%),
                radial-gradient(circle at 22% 85%, #7B2CBF 0%, transparent 42%),
                linear-gradient(135deg, #120826 0%, #1E1035 55%, #0B132B 100%) !important;
            color: #FFFFFF !important;
            font-family: 'Plus Jakarta Sans', sans-serif !important;
        }

        .hero-wrap {
            text-align: center;
            margin-top: 1.2rem;
            margin-bottom: 1.4rem;
        }

        .hero-badge {
            display: inline-block;
            background: #FEE440 !important;
            color: #120826 !important;
            font-weight: 800 !important;
            font-size: 0.78rem !important;
            letter-spacing: 0.08em;
            padding: 0.35rem 0.95rem;
            border-radius: 999px;
            border: 2px solid #120826;
            box-shadow: 4px 4px 0px #FF2E93;
            margin-bottom: 0.75rem;
        }

        .hero-title {
            font-family: 'Syne', sans-serif !important;
            font-size: 3.1rem !important;
            font-weight: 800 !important;
            line-height: 1.05 !important;
            margin: 0 !important;
            color: #FFFFFF !important;
            text-shadow: 0 0 24px rgba(0, 245, 212, 0.45), 4px 4px 0px #FF2E93;
        }

        .hero-sub {
            color: #F3E8FF !important;
            font-size: 1rem !important;
            margin-top: 0.6rem !important;
            font-weight: 500 !important;
        }

        div[data-testid="stForm"] {
            background: rgba(18, 8, 38, 0.78) !important;
            backdrop-filter: blur(16px) !important;
            -webkit-backdrop-filter: blur(16px) !important;
            border: 2px solid rgba(255, 255, 255, 0.22) !important;
            border-radius: 26px !important;
            padding: 2rem !important;
            box-shadow: 10px 10px 0px #7B2CBF, 0 20px 45px rgba(0, 0, 0, 0.55) !important;
        }

        div[data-baseweb="tab-list"] {
            gap: 0.5rem;
            justify-content: center;
            margin-bottom: 1rem;
        }

        button[data-baseweb="tab"] {
            color: #E9D5FF !important;
            font-weight: 800 !important;
            border-radius: 999px !important;
        }

        button[data-baseweb="tab"][aria-selected="true"] {
            background: #00F5D4 !important;
            color: #120826 !important;
        }

        .stTextInput label, .stTextInput label p {
            color: #FFFFFF !important;
            font-weight: 700 !important;
        }

        .stTextInput input {
            background: rgba(255, 255, 255, 0.1) !important;
            color: #FFFFFF !important;
            border: 2px solid rgba(0, 245, 212, 0.45) !important;
            border-radius: 14px !important;
            padding: 0.65rem 0.9rem !important;
        }

        .stTextInput input:focus {
            border-color: #FEE440 !important;
            box-shadow: 0 0 0 3px rgba(254, 228, 64, 0.3) !important;
        }

        .stButton > button,
        div[data-testid="stFormSubmitButton"] > button {
            width: 100% !important;
            border-radius: 16px !important;
            padding: 0.8rem 1.2rem !important;
            font-weight: 800 !important;
            font-size: 1rem !important;
            border: 2px solid #120826 !important;
            background: linear-gradient(90deg, #FF2E93 0%, #FEE440 50%, #00F5D4 100%) !important;
            color: #120826 !important;
            box-shadow: 5px 5px 0px #120826 !important;
            transition: transform 0.15s ease !important;
        }

        .stButton > button:hover,
        div[data-testid="stFormSubmitButton"] > button:hover {
            transform: translate(-2px, -2px) !important;
            box-shadow: 7px 7px 0px #00F5D4 !important;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def get_store() -> BudgetStore:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    return BudgetStore(DB_PATH)


store = get_store()

if "user" not in st.session_state:
    st.session_state.user = None


def _register_user(username: str, password: str) -> None:
    for method_name in ("register", "create_user", "register_user", "add_user"):
        fn = getattr(store, method_name, None)
        if callable(fn):
            fn(username, password)
            return
    raise AttributeError(
        "Nessun metodo di registrazione trovato in BudgetStore (attesi: register / create_user)."
    )


def render_auth_screen() -> None:
    _, col_centro, _ = st.columns([1, 1.35, 1])

    with col_centro:
        st.markdown(
            """
            <div class="hero-wrap">
                <span class="hero-badge">⚡ BROKE NO MORE</span>
                <h1 class="hero-title">Budget Manager</h1>
                <p class="hero-sub">Tieni d'occhio i tuoi soldi senza impazzire.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        tab_login, tab_reg = st.tabs(["Accedi", "Registrati"])

        with tab_login:
            with st.form("login_form", clear_on_submit=False):
                username = st.text_input("Nome utente")
                password = st.text_input("Password", type="password")
                submitted = st.form_submit_button("Entra", type="primary")
                if submitted:
                    try:
                        user = store.authenticate(username.strip(), password)
                        st.session_state.user = user
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))

        with tab_reg:
            with st.form("register_form", clear_on_submit=True):
                reg_username = st.text_input("Scegli un nome utente")
                reg_password = st.text_input("Scegli una password", type="password")
                reg_password_2 = st.text_input("Ripeti password", type="password")
                reg_submitted = st.form_submit_button("Crea account")
                if reg_submitted:
                    if not reg_username.strip() or not reg_password:
                        st.error("Inserisci nome utente e password.")
                    elif reg_password != reg_password_2:
                        st.error("Le due password non coincidono.")
                    else:
                        try:
                            _register_user(reg_username.strip(), reg_password)
                            st.success("Account creato! Ora vai su Accedi.")
                        except (ValueError, AttributeError) as exc:
                            st.error(str(exc))


def render_dashboard() -> None:
    user = st.session_state.user
    nome = user.get("username") if isinstance(user, dict) else getattr(user, "username", str(user))

    col_top_l, col_top_r = st.columns([4, 1])
    with col_top_l:
        st.markdown(
            f"""
            <div class="hero-wrap" style="text-align:left; margin-top:0.5rem;">
                <span class="hero-badge">⚡ DASHBOARD</span>
                <h1 class="hero-title" style="font-size:2.2rem;">Ciao, {nome}</h1>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col_top_r:
        if st.button("Esci"):
            st.session_state.user = None
            st.rerun()

    st.info("Login riuscito. Qui puoi collegare budget, voci e spese di BudgetStore.")


def main() -> None:
    if st.session_state.user is None:
        render_auth_screen()
    else:
        render_dashboard()


if __name__ == "__main__":
    main()
