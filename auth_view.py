import streamlit as st

from core import auth, ui


def render():
    _, mid, _ = st.columns([1, 1.4, 1])
    with mid:
        st.markdown("<div style='height:6vh'></div>", unsafe_allow_html=True)
        st.markdown(ui.logo_html(large=True), unsafe_allow_html=True)
        st.markdown('<div class="sm-title" style="font-size:44px;margin-top:22px">Your closet, remembered.</div>'
                    '<div class="sm-sub">An AI stylist that helps you wear more, and buy smart.</div>',
                    unsafe_allow_html=True)
        tab_in, tab_up = st.tabs(["Log in", "Sign up"])
        with tab_in:
            with st.form("login"):
                email = st.text_input("Email")
                pw = st.text_input("Password", type="password")
                if st.form_submit_button("Log in"):
                    uid, err = auth.log_in(email, pw)
                    if err:
                        st.error(err)
                    else:
                        st.session_state.user_id = uid
                        st.session_state.page = "stylist"
                        st.rerun()
        with tab_up:
            with st.form("signup"):
                name = st.text_input("Your name")
                email = st.text_input("Email ")
                pw = st.text_input("Password (min. 8 characters)", type="password")
                if st.form_submit_button("Create account"):
                    uid, err = auth.sign_up(email, pw, name)
                    if err:
                        st.error(err)
                    else:
                        st.session_state.user_id = uid
                        st.session_state.page = "closet"
                        st.rerun()
