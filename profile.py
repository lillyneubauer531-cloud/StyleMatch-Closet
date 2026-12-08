import json

import streamlit as st

from core import ai, db, ui, weather


def render(user):
    ui.title("Your profile", "You")
    with st.form("profile"):
        name = st.text_input("Name", value=user["name"])
        c1, c2 = st.columns(2)
        city = c1.text_input("City (for live weather)", value=user.get("city") or "London")
        budget = c2.number_input("Monthly clothing budget (£)", min_value=0.0, step=10.0,
                                 value=float(user.get("monthly_budget") or 0))
        prefs = st.text_area("Style preferences", value=user.get("style_preferences") or "",
                             placeholder="e.g. minimal, neutral colours, comfortable shoes")
        if st.form_submit_button("Save profile"):
            fields = {"name": name.strip() or user["name"], "monthly_budget": budget, "style_preferences": prefs}
            if city.strip() and city.strip() != (user.get("city") or ""):
                geo = weather.geocode(city.strip())
                if geo:
                    fields.update(latitude=geo[0], longitude=geo[1], city=city.strip())
                    st.success(f"Weather location set to {geo[2]}.")
                else:
                    st.error("I couldn't find that city. Your location wasn't changed.")
            db.update_user(user["id"], **fields)
            st.toast("Profile saved.")
            st.rerun()

    st.markdown('<div class="sm-eyebrow">Your data</div>', unsafe_allow_html=True)
    c1, c2, c3 = st.columns(3)
    c1.download_button("Export my data (JSON)", data=json.dumps(db.export_user_data(user["id"]), indent=2, default=str),
                       file_name="stylematch_my_data.json", mime="application/json")
    if c2.button("Log out", key="logout"):
        st.session_state.clear()
        st.rerun()
    with c3.popover("Delete all my data"):
        st.write("This permanently deletes your account, closet, photos and history.")
        confirm = st.text_input("Type DELETE to confirm", key="del_confirm")
        if st.button("Delete everything", key="del_all", disabled=confirm != "DELETE"):
            db.delete_user(user["id"])
            st.session_state.clear()
            st.rerun()

    st.markdown('<div class="sm-eyebrow">About</div>', unsafe_allow_html=True)
    mode = "AI mode (Google Gemini, free tier)" if ai.available() else "Rule-based mode (no AI key set)"
    st.markdown(f'<div class="sm-card">StyleMatch is an AI assistant. Recommendations are AI-generated and may be '
                f'imperfect. Your closet is private to you.<br><span class="sm-meta">Currently running in: {mode}. '
                f'Maths, item checks and link checks always run in code.</span></div>', unsafe_allow_html=True)
