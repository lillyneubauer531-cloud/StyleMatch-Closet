"""StyleMatch Closet: your closet, remembered. Run with:  streamlit run app.py"""
import streamlit as st

st.set_page_config(page_title="StyleMatch Closet", page_icon="👗", layout="wide",
                   initial_sidebar_state="collapsed")

import db  # noqa: E402
import ui  # noqa: E402
import page_auth_view as auth_view  # noqa: E402
import page_buy as buy  # noqa: E402
import page_closet as closet  # noqa: E402
import page_find_it as find_it  # noqa: E402
import page_insights as insights  # noqa: E402
import page_profile as profile  # noqa: E402
import page_stylist as stylist  # noqa: E402

ui.inject_css()
db.init_db()

if not st.session_state.get("user_id"):
    auth_view.render()
    st.stop()

user = db.get_user(st.session_state.user_id)
if user is None:
    st.session_state.clear()
    st.rerun()

st.session_state.setdefault("page", "stylist")
ui.header(user)

if not user.get("onboarded"):
    ui.onboarding(user)

ROUTES = {"stylist": stylist, "closet": closet, "find_it": find_it, "buy": buy,
          "insights": insights, "profile": profile}
ROUTES.get(st.session_state.page, stylist).render(user)
