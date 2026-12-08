import streamlit as st

from core import ai, db, ui

COLOURS = {"buy": ui.GOLD, "wait": ui.CREAM, "skip": ui.MUTED}


def render(user):
    ui.title("Before you buy", "Should I buy this?",
             "I'll check it against your closet, your budget and how often you'd really wear it.")
    items = db.get_items(user["id"])
    pre = st.session_state.pop("buy_prefill", None) or {}

    with st.form("buy_form"):
        desc = st.text_input("What is it?", value=pre.get("description", ""), placeholder="e.g. black cotton top")
        c1, c2, c3 = st.columns(3)
        price = c1.number_input("Price (£)", min_value=0.0, step=1.0, value=float(pre.get("price") or 0.0))
        cat_default = pre.get("category") if pre.get("category") in db.CATEGORIES else "top"
        category = c2.selectbox("Category", db.CATEGORIES, index=db.CATEGORIES.index(cat_default))
        colour = c3.text_input("Colour", value=pre.get("colour", ""), placeholder="black")
        link = st.text_input("Product link (optional)", value=pre.get("url", ""))
        submitted = st.form_submit_button("Check it")

    if submitted:
        if not desc.strip():
            st.error("Please describe the item.")
        elif price <= 0:
            st.error("Please enter the price.")
        elif not [i for i in items if i["status"] == "active"]:
            st.warning("Your closet is empty, so I can't compare yet. Add some items first.")
        else:
            cand = {"description": desc.strip(), "price": float(price), "category": category,
                    "colour": colour.strip(), "url": link.strip()}
            with st.spinner("Comparing with your closet…"):
                result, facts, mode = ai.buy_check(user, items, cand)
            db.add_purchase_check(user["id"], description=cand["description"], price=cand["price"],
                                  category=category, colour=cand["colour"], verdict=result["verdict"],
                                  reasons=result["reasons"], projected_cpw=facts["projected_cpw"],
                                  duplicates=facts["duplicates"], outfits_unlocked=facts["outfits_unlocked"])
            st.session_state.last_buy = {"cand": cand, "result": result,
                                         "facts": {k: v for k, v in facts.items() if k != "similar"},
                                         "similar_ids": [i["id"] for i in facts["similar"]]}

    last = st.session_state.get("last_buy")
    if last:
        verdict_card(items, last)

    history = db.get_purchase_checks(user["id"])
    if history:
        st.markdown('<div class="sm-eyebrow">Past checks</div>', unsafe_allow_html=True)
        for h in history[:10]:
            st.markdown(f'<div class="sm-card" style="padding:10px 16px"><b style="color:{COLOURS.get(h["verdict"], ui.CREAM)}">'
                        f'{ui.esc((h["verdict"] or "").upper())}</b> · {ui.esc(h["description"])} · £{(h["price"] or 0):,.0f}'
                        f'<span class="sm-meta"> · {ui.esc(h["created_at"][:10])}</span></div>', unsafe_allow_html=True)


def verdict_card(items, last):
    r, f, cand = last["result"], last["facts"], last["cand"]
    by_id = {i["id"]: i for i in items}
    colour = COLOURS[r["verdict"]]
    reasons = "".join(f"<li>{ui.esc(x)}</li>" for x in r["reasons"])
    st.markdown(f'<div class="sm-card"><div class="sm-verdict" style="color:{colour}">{r["verdict"].upper()}</div>'
                f'<div class="sm-sub" style="margin-top:6px">{ui.esc(r["message_to_user"])}</div>'
                f'<ul>{reasons}</ul></div>', unsafe_allow_html=True)
    s = st.columns(4)
    s[0].markdown(ui.stat("Duplicates owned", f["duplicates"]), unsafe_allow_html=True)
    s[1].markdown(ui.stat("Outfits it unlocks", f["outfits_unlocked"]), unsafe_allow_html=True)
    s[2].markdown(ui.stat("Projected £/wear", f"£{f['projected_cpw']:,.2f}"), unsafe_allow_html=True)
    s[3].markdown(ui.stat("Budget left this month", f"£{f['budget_left']:,.0f}"), unsafe_allow_html=True)
    similar = [by_id[i] for i in last["similar_ids"] if i in by_id]
    if similar:
        st.markdown('<div class="sm-eyebrow">You already own</div>', unsafe_allow_html=True)
        cols = st.columns(4)
        for col, it in zip(cols, similar[:4]):
            col.markdown(ui.item_card_html(it), unsafe_allow_html=True)
    tries = [by_id[i] for i in r.get("try_instead_item_ids", []) if i in by_id]
    if tries and r["verdict"] != "buy":
        st.markdown('<div class="sm-eyebrow">Try instead</div>', unsafe_allow_html=True)
        if st.button(f"Style my {tries[0]['name'].lower()}", key="buy_try"):
            st.session_state.style_required_id = tries[0]["id"]
            st.session_state.pending_prompt = f"Style my {tries[0]['name'].lower()} for today"
            ui.go("stylist")
    st.caption("♻️ " + r.get("second_hand_tip", ""))
