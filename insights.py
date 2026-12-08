import pandas as pd
import streamlit as st

from core import calc, db, ui


def render(user):
    ui.title("Your numbers", "Insights", "How much of your wardrobe you actually wear, and what you saved.")
    items = db.get_items(user["id"])
    if not [i for i in items if i["status"] == "active"]:
        ui.empty_state("📊", "Add items to your closet to see your insights.")
        return
    ins = calc.insights(items, db.get_wear_logs(user["id"]), db.get_purchase_checks(user["id"], limit=1000))
    s = st.columns(4)
    s[0].markdown(ui.stat("Items in closet", ins["total_items"]), unsafe_allow_html=True)
    s[1].markdown(ui.stat("Average cost per wear",
                          f"£{ins['avg_cpw']:,.2f}" if ins["avg_cpw"] is not None else "–"), unsafe_allow_html=True)
    s[2].markdown(ui.stat("Worn in last 30 days", f"{ins['pct_worn_30d']}%"), unsafe_allow_html=True)
    s[3].markdown(ui.stat("Not spent (Skip/Wait)", f"£{ins['money_saved']:,.0f}"), unsafe_allow_html=True)

    st.write("")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown('<div class="sm-eyebrow">Most worn</div>', unsafe_allow_html=True)
        df = pd.DataFrame({"item": [i["name"] for i in ins["most_worn"]],
                           "wears": [i["times_worn"] for i in ins["most_worn"]]}).set_index("item")
        st.bar_chart(df, color=ui.GOLD, horizontal=True)
    with c2:
        st.markdown('<div class="sm-eyebrow">Least worn</div>', unsafe_allow_html=True)
        df = pd.DataFrame({"item": [i["name"] for i in ins["least_worn"]],
                           "wears": [i["times_worn"] for i in ins["least_worn"]]}).set_index("item")
        st.bar_chart(df, color=ui.MUTED, horizontal=True)

    if ins["wears_per_week"]:
        st.markdown('<div class="sm-eyebrow">Outfits logged per week</div>', unsafe_allow_html=True)
        st.line_chart(pd.DataFrame({"week": list(ins["wears_per_week"].keys()),
                                    "outfits": list(ins["wears_per_week"].values())}).set_index("week"),
                      color=ui.GOLD)

    f1, f2 = st.columns([3, 1], vertical_alignment="center")
    f1.markdown(f'<div class="sm-banner">🕰️ {ins["forgotten_count"]} items not worn in 90+ days.</div>',
                unsafe_allow_html=True)
    if f2.button("See forgotten items", key="ins_forgot"):
        ui.go("closet")

    st.markdown('<div class="sm-eyebrow">Quality checks: the AI suggests, the code checks</div>',
                unsafe_allow_html=True)
    v = db.validation_counts(user["id"])
    q = st.columns(4)
    q[0].markdown(ui.stat("Invented items blocked", v.get("hallucinated_item", 0)), unsafe_allow_html=True)
    q[1].markdown(ui.stat("Bad links blocked", sum(v.get(k, 0) for k in
                  ("broken_link", "not_allowlisted", "no_match", "invented_link"))), unsafe_allow_html=True)
    q[2].markdown(ui.stat("Over-budget items blocked", v.get("over_budget", 0)), unsafe_allow_html=True)
    q[3].markdown(ui.stat("Weather fallbacks", v.get("weather_failed", 0)), unsafe_allow_html=True)
    st.caption("Every AI answer is checked in code before you see it. These counts are our testing evidence.")
