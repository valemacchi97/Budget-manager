from __future__ import annotations

from datetime import date
import pandas as pd
import streamlit as st

from budget_core import (
    CATEGORIES,
    add_transaction,
    authenticate_user,
    delete_transaction,
    get_budgets_status,
    get_month_summary,
    init_db,
    list_transactions,
    register_user,
    upsert_budget,
)

st.set_page_config(
    page_title="Budget Manager",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="collapsed",
)

init_db()

CATEGORY_LABELS = [f"{emoji} {name}" for name, emoji in CATEGORIES]
LABEL_TO_NAME = {f"{emoji} {name}": name for name, emoji in CATEGORIES}
NAME_TO_EMOJI = {name: emoji for name, emoji in CATEGORIES}


def inject_styles() -> None:
    st.markdown(
        """
        <style>
        .stApp {
            background:
                radial-gradient(circle at 12% 18%, rgba(255, 46, 147, 0.45), transparent 42%),
                radial-gradient(circle at 86% 20%, rgba(0, 229, 255, 0.35), transparent 42%),
                radial-gradient(circle at 60% 88%, rgba(255, 225, 77, 0.30), transparent 46%),
                linear-gradient(135deg, #120826 0%, #1c0d3a 55%, #100920 100%);
            color: #ffffff;
        }
        .block-container {
            max-width: 1080px;
            padding-top: 1.5rem;
            padding-bottom: 3rem;
        }
        .glass-card {
            background: rgba(18, 8, 38, 0.72);
            border: 1px solid rgba(255, 255, 255, 0.14);
            backdrop-filter: blur(14px);
            border-radius: 22px;
            padding: 1.25rem 1.35rem;
            box-shadow: 0 18px 45px rgba(0, 0, 0, 0.35);
            margin-bottom: 1rem;
        }
        .pill-badge {
            display: inline-block;
            background: #ffe14d;
            color: #120826;
            font-weight: 800;
            font-size: 0.78rem;
            letter-spacing: 0.06em;
            padding: 0.25rem 0.75rem;
            border-radius: 999px;
            margin-bottom: 0.55rem;
        }
        .hero-title {
            font-size: clamp(2rem, 5vw, 3.1rem);
            font-weight: 900;
            line-height: 1.05;
            margin: 0 0 0.35rem 0;
            letter-spacing: -0.02em;
        }
        .hero-sub {
            color: rgba(255, 255, 255, 0.82);
            font-size: 1rem;
            margin: 0;
        }
        .kpi-label {
            font-size: 0.8rem;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            color: rgba(255, 255, 255, 0.72);
            font-weight: 700;
        }
        .kpi-value {
            font-size: 1.85rem;
            font-weight: 900;
            margin-top: 0.25rem;
        }
        .kpi-pos { color: #5dffb0; }
        .kpi-neg { color: #ff6bb5; }
        .kpi-neu { color: #ffe14d; }
        .tx-row {
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 0.75rem;
            background: rgba(255, 255, 255, 0.06);
            border: 1px solid rgba(255, 255, 255, 0.1);
            border-radius: 16px;
            padding: 0.8rem 1rem;
            margin-bottom: 0.55rem;
        }
        .tx-cat {
            display: inline-block;
            padding: 0.18rem 0.6rem;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 700;
            background: rgba(255, 46, 147, 0.22);
            border: 1px solid rgba(255, 46, 147, 0.45);
            margin-right: 0.45rem;
        }
        .tx-amt-in { color: #5dffb0; font-weight: 800; font-size: 1.05rem; white-space: nowrap; }
        .tx-amt-out { color: #ff79c6; font-weight: 800; font-size: 1.05rem; white-space: nowrap; }
        .stButton > button,
        .stButton > button *,
        .stFormSubmitButton > button,
        .stFormSubmitButton > button * {
            border-radius: 999px !important;
            font-weight: 800 !important;
            border: none !important;
            background: linear-gradient(90deg, #ff2e93 0%, #ff9e2c 55%, #ffe14d 100%) !important;
            color: #120826 !important;
        }
        .stButton > button,
        .stFormSubmitButton > button {
            padding: 0.55rem 1.2rem !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def fmt_eur(val: float) -> str:
    formatted = f"{val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"€ {formatted}"


def render_auth() -> None:
    st.markdown(
        """
        <div class="glass-card" style="text-align:center; max-width:520px; margin:2rem auto;">
            <div class="pill-badge">⚡ BROKE NO MORE</div>
            <h1 class="hero-title">Budget Manager</h1>
            <p class="hero-sub">Tieni d'occhio i tuoi soldi senza impazzire.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    _, center, _ = st.columns([1, 2, 1])
    with center:
        tab_login, tab_reg = st.tabs(["Accedi", "Registrati"])

        with tab_login:
            with st.form("login_form"):
                username = st.text_input("Nome utente", placeholder="es. brasa")
                password = st.text_input("Password", type="password")
                submitted = st.form_submit_button("Entra", use_container_width=True)
            if submitted:
                user = authenticate_user(username, password)
                if user:
                    st.session_state["user"] = user
                    st.rerun()
                else:
                    st.error("Credenziali non valide.")

        with tab_reg:
            with st.form("register_form"):
                new_user = st.text_input("Scegli un nome utente", placeholder="almeno 3 caratteri")
                new_pass = st.text_input("Scegli una password", type="password", placeholder="almeno 4 caratteri")
                submitted_reg = st.form_submit_button("Crea account", use_container_width=True)
            if submitted_reg:
                ok, msg = register_user(new_user, new_pass)
                if ok:
                    st.success(msg)
                else:
                    st.error(msg)


def render_dashboard(user: dict) -> None:
    user_id = int(user["id"])
    username = str(user["username"])

    today = date.today()
    default_month = today.strftime("%Y-%m")

    top_l, top_m, top_r = st.columns([3, 1.5, 1])
    with top_l:
        st.markdown(
            f"""
            <div class="pill-badge">⚡ DASHBOARD</div>
            <h1 class="hero-title">Ciao, {username}</h1>
            <p class="hero-sub">Zero ansia, colpo d'occhio veloce su entrate, uscite e budget.</p>
            """,
            unsafe_allow_html=True,
        )
    with top_m:
        month_key = st.text_input("Mese (AAAA-MM)", value=default_month, max_chars=7)
    with top_r:
        st.write("")
        st.write("")
        if st.button("Esci", use_container_width=True):
            st.session_state.pop("user", None)
            st.rerun()

    summary = get_month_summary(user_id, month_key)
    balance_cls = "kpi-pos" if summary["balance"] >= 0 else "kpi-neg"

    k1, k2, k3 = st.columns(3)
    with k1:
        st.markdown(
            f"""
            <div class="glass-card">
                <div class="kpi-label">Saldo mese</div>
                <div class="kpi-value {balance_cls}">{fmt_eur(summary['balance'])}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with k2:
        st.markdown(
            f"""
            <div class="glass-card">
                <div class="kpi-label">Entrate</div>
                <div class="kpi-value kpi-pos">+{fmt_eur(summary['income'])}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with k3:
        st.markdown(
            f"""
            <div class="glass-card">
                <div class="kpi-label">Uscite</div>
                <div class="kpi-value kpi-neg">-{fmt_eur(summary['expense'])}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    col_add, col_budget = st.columns([1.25, 1])

    with col_add:
        st.markdown('<div class="glass-card"><div class="pill-badge">➕ NUOVO MOVIMENTO</div>', unsafe_allow_html=True)
        with st.form("add_tx_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                tx_label = st.radio("Tipo", ["Uscita (-)", "Entrata (+)"], horizontal=True)
            with c2:
                amount = st.number_input("Importo (€)", min_value=0.0, step=1.0, format="%.2f")

            c3, c4 = st.columns(2)
            with c3:
                cat_label = st.selectbox("Categoria", CATEGORY_LABELS)
            with c4:
                tx_date = st.date_input("Data", value=today)

            note = st.text_input("Nota rapida", placeholder="es. spesa Tigros, pappa gatta, stipendio...")
            save_tx = st.form_submit_button("Salva movimento", use_container_width=True)

        if save_tx:
            tx_type = "expense" if tx_label.startswith("Uscita") else "income"
            cat_name = LABEL_TO_NAME[cat_label]
            ok, msg = add_transaction(
                user_id=user_id,
                tx_type=tx_type,
                amount=float(amount),
                category=cat_name,
                note=note,
                tx_date=tx_date.isoformat(),
            )
            if ok:
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)
        st.markdown("</div>", unsafe_allow_html=True)

    with col_budget:
        st.markdown('<div class="glass-card"><div class="pill-badge">🎯 TETTI BUDGET</div>', unsafe_allow_html=True)
        with st.form("budget_form"):
            b_cat_label = st.selectbox("Categoria da impostare", CATEGORY_LABELS[1:], key="b_cat")
            b_limit = st.number_input("Limite mensile (€)", min_value=0.0, step=10.0, format="%.2f", key="b_lim")
            save_b = st.form_submit_button("Aggiorna budget", use_container_width=True)
        if save_b:
            upsert_budget(user_id, month_key, LABEL_TO_NAME[b_cat_label], float(b_limit))
            st.success("Budget aggiornato.")
            st.rerun()

        statuses = get_budgets_status(user_id, month_key)
        if statuses:
            for item in statuses:
                emoji = NAME_TO_EMOJI.get(item["category"], "✨")
                ratio = item["ratio"]
                st.write(f"{emoji} **{item['category']}** — {fmt_eur(item['spent'])} / {fmt_eur(item['limit'])}")
                st.progress(min(max(ratio, 0.0), 1.0))
        else:
            st.caption("Nessun tetto impostato per questo mese.")
        st.markdown("</div>", unsafe_allow_html=True)

    txs_month = list_transactions(user_id=user_id, month_key=month_key)
    expenses_only = [t for t in txs_month if t["tx_type"] == "expense"]
    if expenses_only:
        df_exp = pd.DataFrame(expenses_only)
        grouped = df_exp.groupby("category", as_index=False)["amount"].sum().sort_values("amount", ascending=False)
        grouped["Categoria"] = grouped["category"].map(lambda c: f"{NAME_TO_EMOJI.get(c, '✨')} {c}")
        st.markdown('<div class="glass-card"><div class="pill-badge">📊 SPESE PER CATEGORIA</div>', unsafe_allow_html=True)
        st.bar_chart(grouped.set_index("Categoria")["amount"], height=240)
        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="glass-card"><div class="pill-badge">🧾 STORICO MOVIMENTI</div>', unsafe_allow_html=True)
    f1, f2 = st.columns(2)
    with f1:
        type_filter = st.selectbox("Filtra tipo", ["Tutti", "Solo uscite", "Solo entrate"])
    with f2:
        cat_filter = st.selectbox("Filtra categoria", ["Tutte"] + [name for name, _ in CATEGORIES])

    mapped_type = None if type_filter == "Tutti" else ("expense" if type_filter == "Solo uscite" else "income")
    filtered = list_transactions(user_id=user_id, month_key=month_key, tx_type=mapped_type, category=cat_filter)

    if not filtered:
        st.info("Nessun movimento trovato con questi filtri.")
    else:
        for tx in filtered:
            emoji = NAME_TO_EMOJI.get(tx["category"], "✨")
            is_in = tx["tx_type"] == "income"
            sign = "+" if is_in else "-"
            amt_cls = "tx-amt-in" if is_in else "tx-amt-out"
            note_txt = f" · {tx['note']}" if tx["note"] else ""

            row_l, row_r = st.columns([9, 1])
            with row_l:
                st.markdown(
                    f"""
                    <div class="tx-row">
                        <div>
                            <span class="tx-cat">{emoji} {tx['category']}</span>
                            <span style="opacity:0.78; font-size:0.85rem;">{tx['tx_date']}{note_txt}</span>
                        </div>
                        <div class="{amt_cls}">{sign}{fmt_eur(float(tx['amount']))}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with row_r:
                st.write("")
                if st.button("🗑️", key=f"del_{tx['id']}", help="Elimina movimento"):
                    delete_transaction(user_id, int(tx["id"]))
                    st.rerun()

    st.markdown("</div>", unsafe_allow_html=True)


def main() -> None:
    inject_styles()
    user = st.session_state.get("user")
    if not user:
        render_auth()
    else:
        render_dashboard(user)


if __name__ == "__main__":
    main()
