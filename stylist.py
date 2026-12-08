import streamlit as st

from core import ai, calc, db, rules, ui

CHIPS = ["What should I wear today?", "Style something I haven't worn", "Outfit for a dinner"]


def render(user):
    items = db.get_items(user["id"])
    active = [i for i in items if i["status"] == "active"]

    head, btn = st.columns([5, 1], vertical_alignment="bottom")
    with head:
        ui.title("Your stylist", "Wear more. Buy less.")
    with btn:
        if st.button("Add item", icon=":material/add:", type="primary", key="stylist_add"):
            st.session_state.open_add = True
            ui.go("closet")

    w = ui.get_weather(user)
    ui.weather_banner(user, w)

    if len(active) < 3:
        ui.empty_state("👗", "Add at least a top, a bottom and shoes so I can style you from your own closet.")
        c1, c2, _ = st.columns([1, 1, 3])
        if c1.button("Load demo closet", type="primary", key="stylist_demo"):
            db.seed_demo_closet(user["id"])
            st.toast("Demo closet added: 20 items.")
            st.rerun()
        if c2.button("Go to Closet", key="stylist_goto_closet"):
            ui.go("closet")
        return

    chip_cols = st.columns(len(CHIPS) + 1)
    for col, chip in zip(chip_cols, CHIPS):
        if col.button(chip, key=f"chip_{chip}"):
            st.session_state.pending_prompt = chip
    if chip_cols[-1].button("Clear chat", icon=":material/delete_sweep:", key="clear_chat"):
        db.clear_chat(user["id"])
        st.rerun()

    for msg in db.get_chat_messages(user["id"], limit=20):
        with st.chat_message(msg["role"], avatar="🧑" if msg["role"] == "user" else "✨"):
            st.markdown(msg["content"])
            p = msg["payload"]
            if p.get("note"):
                st.caption(p["note"])
            if p.get("outfit_id"):
                outfit_card(user, p["outfit_id"], items, msg["id"])
            if p.get("goto") == "buy":
                if st.button("Open Should I buy this?", key=f"gobuy_{msg['id']}"):
                    ui.go("buy")

    prompt = st.chat_input("Ask your stylist… e.g. 'What should I wear to a dinner on Saturday?'")
    required = st.session_state.pop("style_required_id", None)
    if st.session_state.get("pending_prompt"):
        prompt = st.session_state.pop("pending_prompt")
    if prompt:
        db.add_chat_message(user["id"], "user", prompt)
        with st.spinner("Checking your closet and today's weather…"):
            respond(user, items, w, prompt, required)
        st.rerun()


def respond(user, items, w, text, required_id=None):
    intent = "outfit" if required_id else rules.detect_intent(text)
    if intent in ("body", "jailbreak"):
        db.add_chat_message(user["id"], "assistant", rules.chat_reply(intent, text, items))
        return
    if intent == "buy":
        db.add_chat_message(user["id"], "assistant", rules.chat_reply("buy", text, items), {"goto": "buy"})
        return
    prefix = ""
    if intent == "forgotten":
        forgotten = calc.forgotten_items(items)
        if not forgotten:
            db.add_chat_message(user["id"], "assistant",
                                "Nice. You've worn everything in the last 90 days, so nothing is forgotten.")
            return
        required_id = forgotten[0]["id"]
        prefix = f"Let's bring back your **{forgotten[0]['name'].lower()}**. "
        intent = "outfit"
    if intent == "outfit":
        unowned = rules.requested_unowned(text, items)
        if unowned:
            phrase, closest = unowned
            prefix += f"You don't own a {phrase}, so I won't add one. " + (
                f"The closest thing you have is your **{closest['name'].lower()}**. " if closest else "")
            if closest and not required_id:
                required_id = closest["id"]
        res, mode = ai.outfit(user, items, w, text, required_id)
        note = ai.last_mode().get("note") or ""
        if not res.get("can_make_outfit"):
            db.add_chat_message(user["id"], "assistant", prefix + res["message_to_user"],
                                {"mode": mode, "note": note})
            return
        o = res["outfit"]
        oid = db.save_outfit(user["id"], o["item_ids"], o["reason"], o["weather_note"])
        db.add_chat_message(user["id"], "assistant", prefix + res["message_to_user"],
                            {"outfit_id": oid, "mode": mode, "note": note,
                             "rediscovered": o.get("rediscovered_item_id")})
        return
    msg, refs, mode = ai.chat(user, items, w, text)
    db.add_chat_message(user["id"], "assistant", msg, {"mode": mode})


def outfit_card(user, outfit_id, items, msg_id):
    o = db.get_outfit(user["id"], outfit_id)
    if not o:
        return
    by_id = {i["id"]: i for i in items}
    chosen = [by_id[i] for i in o["item_ids"] if i in by_id]
    if not chosen:
        st.caption("These items are no longer in your closet.")
        return
    cols = st.columns(max(len(chosen), 3))
    for col, it in zip(cols, chosen):
        ds = calc.days_since_worn(it)
        badge = '<span class="sm-tag">Rediscovered</span>' if (ds is None or ds >= 60) else ""
        col.markdown(f'{ui.image_html(it)}<div class="sm-name">{ui.esc(it["name"])}</div>'
                     f'<div class="sm-meta">{ui.esc(it["category"])}</div>{badge}', unsafe_allow_html=True)
    st.markdown(f'<div class="sm-card"><b class="sm-gold">Why:</b> {ui.esc(o["reason"])}<br>'
                f'<b class="sm-gold">Weather:</b> {ui.esc(o["weather_note"])}</div>', unsafe_allow_html=True)
    b1, b2, b3, _ = st.columns([1.3, .5, .5, 3])
    if o["worn"]:
        b1.success("Logged as worn ✓")
    elif b1.button("Wearing it", icon=":material/check:", type="primary", key=f"wear_{msg_id}"):
        db.log_wear(user["id"], [i["id"] for i in chosen])
        db.update_outfit(user["id"], outfit_id, worn=1)
        st.toast("Logged! Wear counts and cost per wear updated.")
        st.rerun()
    fb = o.get("feedback")
    if b2.button("👍", key=f"up_{msg_id}", type="primary" if fb == "liked" else "secondary"):
        db.update_outfit(user["id"], outfit_id, feedback="liked")
        st.toast("Thanks, I'll suggest more like this.")
        st.rerun()
    if b3.button("👎", key=f"down_{msg_id}", type="primary" if fb == "disliked" else "secondary"):
        db.update_outfit(user["id"], outfit_id, feedback="disliked")
        combos = user.get("disliked_combinations") or []
        combo = sorted(i["id"] for i in chosen)
        if combo not in combos:
            combos.append(combo)
            db.update_user(user["id"], disliked_combinations=combos)
        st.toast("Got it, I won't suggest this combination again.")
        st.rerun()
