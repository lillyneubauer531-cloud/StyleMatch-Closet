import io
import uuid

import streamlit as st
from PIL import Image, ImageOps

from core import ai, calc, db, ui

MAX_MB = 10
LABEL = {"smart_casual": "smart casual"}


def save_photo(user_id: int, data: bytes) -> str:
    folder = db.UPLOAD_DIR / str(user_id)
    folder.mkdir(parents=True, exist_ok=True)
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    img.thumbnail((800, 800))
    path = folder / f"{uuid.uuid4().hex}.jpg"
    img.save(path, "JPEG", quality=85)
    return str(path)


def item_form_fields(prefix: str, d: dict):
    """Renders all editable fields; returns dict of values."""
    name = st.text_input("Name", value=d.get("name", ""), key=f"{prefix}_name")
    c1, c2 = st.columns(2)
    cat = c1.selectbox("Category", db.CATEGORIES,
                       index=db.CATEGORIES.index(d.get("category", "top")) if d.get("category") in db.CATEGORIES else 0,
                       key=f"{prefix}_cat")
    colour = c2.text_input("Colour", value=d.get("colour", ""), key=f"{prefix}_colour")
    c3, c4 = st.columns(2)
    warmth = c3.selectbox("Warmth", db.WARMTH,
                          index=db.WARMTH.index(d.get("warmth", "medium")) if d.get("warmth") in db.WARMTH else 1,
                          key=f"{prefix}_warmth")
    formality = c4.selectbox("Formality", db.FORMALITY, format_func=lambda x: LABEL.get(x, x),
                             index=db.FORMALITY.index(d.get("formality", "casual")) if d.get("formality") in db.FORMALITY else 0,
                             key=f"{prefix}_form")
    seasons = st.multiselect("Seasons", db.SEASONS, default=[s for s in d.get("seasons", []) if s in db.SEASONS],
                             key=f"{prefix}_seasons")
    c5, c6 = st.columns(2)
    price = c5.number_input("Price paid (£, optional)", min_value=0.0, step=1.0,
                            value=float(d["purchase_price"]) if d.get("purchase_price") is not None else 0.0,
                            key=f"{prefix}_price")
    waterproof = c6.checkbox("Waterproof", value=bool(d.get("waterproof")), key=f"{prefix}_wp")
    return {"name": name, "category": cat, "colour": colour, "warmth": warmth, "formality": formality,
            "seasons": seasons, "purchase_price": price if price > 0 else None, "waterproof": waterproof}


@st.dialog("Add item", width="large")
def add_dialog(user):
    st.caption("Add a photo and let AI suggest the details. You confirm everything before it's saved.")
    up = st.file_uploader("Photo (optional): jpg, png or webp, max 10 MB", type=["jpg", "jpeg", "png", "webp"],
                          key="add_upload")
    data = None
    if up is not None:
        data = up.getvalue()
        if len(data) > MAX_MB * 1024 * 1024:
            st.error("That photo is over 10 MB. Please choose a smaller one.")
            data = None
        else:
            st.image(data, width=180)
            if st.button("Analyse with AI", icon=":material/auto_awesome:", key="add_analyse"):
                if not ai.available():
                    st.info("AI tagging needs a free GEMINI_API_KEY (see README). Fill in the details below.")
                else:
                    with st.spinner("Looking at your photo…"):
                        res = ai.tag_item(user["id"], data, up.type or "image/jpeg")
                    if res is None:
                        st.warning("The AI is busy right now. Please fill in the details below.")
                    elif res["needs_new_photo"]:
                        st.warning(res["message_to_user"] or "Please take a photo of one clothing item on its own.")
                    else:
                        st.session_state.add_suggest = res["suggested"]
                        st.session_state.add_conf = res["confidence"]
                        st.session_state.add_ver = st.session_state.get("add_ver", 0) + 1
                        st.rerun(scope="fragment")
    sug = st.session_state.get("add_suggest") or {}
    if sug:
        st.success(f"AI suggestion ({st.session_state.get('add_conf', 'low')} confidence). Please check every field.")
    vals = item_form_fields(f"add{st.session_state.get('add_ver', 0)}", sug)
    if st.button("Save to closet", type="primary", key="add_save"):
        if not vals["name"].strip():
            st.error("Please give the item a name.")
            return
        path = save_photo(user["id"], data) if data else None
        db.add_item(user["id"], photo_path=path, **vals)
        for k in ("add_suggest", "add_conf"):
            st.session_state.pop(k, None)
        st.session_state.add_ver = st.session_state.get("add_ver", 0) + 1
        st.toast(f"Added {vals['name']} to your closet.")
        st.rerun()


@st.dialog("Item details", width="large")
def item_dialog(user, item_id: int):
    it = db.get_item(user["id"], item_id)
    if not it:
        st.error("This item no longer exists.")
        return
    left, right = st.columns([1, 2])
    with left:
        st.markdown(ui.image_html(it), unsafe_allow_html=True)
        cpw = calc.cost_per_wear(it)
        st.markdown(f'<div class="sm-meta" style="margin-top:8px">Worn {it["times_worn"]}× · last worn '
                    f'{it["last_worn"] or "never"}' + (f' · £{cpw:,.2f}/wear' if cpw is not None else "") + "</div>",
                    unsafe_allow_html=True)
        new_photo = st.file_uploader("Replace photo", type=["jpg", "jpeg", "png", "webp"], key=f"rep_{item_id}")
    with right:
        vals = item_form_fields(f"edit{item_id}", it)
        status = st.selectbox("Status", db.STATUSES, index=db.STATUSES.index(it["status"]),
                              format_func=lambda s: {"to_sell": "to sell"}.get(s, s), key=f"status_{item_id}")
    b1, b2, b3, b4 = st.columns(4)
    if b1.button("Save", type="primary", key=f"save_{item_id}"):
        if not vals["name"].strip():
            st.error("Name can't be empty.")
            return
        if new_photo is not None:
            data = new_photo.getvalue()
            if len(data) <= MAX_MB * 1024 * 1024:
                vals["photo_path"] = save_photo(user["id"], data)
        db.update_item(user["id"], item_id, status=status, **vals)
        st.toast("Saved.")
        st.rerun()
    if b2.button("Log a wear", key=f"logw_{item_id}"):
        db.log_wear(user["id"], [item_id])
        st.toast("Wear logged.")
        st.rerun()
    if b3.button("Mark to sell", key=f"sell_{item_id}"):
        db.update_item(user["id"], item_id, status="to_sell")
        st.toast("Marked to sell. Try Vinted or Depop.")
        st.rerun()
    confirm = b4.checkbox("Confirm delete", key=f"conf_{item_id}")
    if b4.button("Delete", key=f"del_{item_id}", disabled=not confirm):
        db.delete_item(user["id"], item_id)
        st.toast("Item deleted.")
        st.rerun()
    logs = [lg for lg in db.get_wear_logs(user["id"]) if item_id in lg["item_ids"]][:10]
    if logs:
        st.caption("Wear history: " + ", ".join(lg["date"] for lg in logs))


def render(user):
    all_items = db.get_items(user["id"])
    head, btn = st.columns([5, 1], vertical_alignment="bottom")
    with head:
        n_active = len([i for i in all_items if i["status"] == "active"])
        ui.title("Your wardrobe", "Closet", f"{n_active} items")
    with btn:
        if st.button("Add item", icon=":material/add:", type="primary", key="closet_add"):
            add_dialog(user)
    if st.session_state.pop("open_add", False):
        add_dialog(user)

    if not all_items:
        ui.empty_state("🧥", "Your closet is empty. Add your first item, or load the demo closet to try the app.")
        c1, c2, _ = st.columns([1, 1, 3])
        if c1.button("Add your first item", type="primary", key="empty_add"):
            add_dialog(user)
        if c2.button("Load demo closet", key="empty_demo"):
            db.seed_demo_closet(user["id"])
            st.toast("Demo closet added: 20 items.")
            st.rerun()
        return

    tab_all, tab_forgot = st.tabs(["All items", "Forgotten items"])
    with tab_all:
        f1, f2, f3, f4 = st.columns(4)
        cat = f1.selectbox("Category", ["All"] + db.CATEGORIES, key="f_cat")
        colour = f2.text_input("Colour", placeholder="e.g. black", key="f_colour")
        status = f3.selectbox("Status", ["active", "to_sell", "archived", "all"],
                              format_func=lambda s: {"to_sell": "to sell"}.get(s, s), key="f_status")
        sort = f4.selectbox("Sort", ["Recently added", "Most worn", "Least worn", "Cost per wear"], key="f_sort")
        items = [i for i in all_items if (status == "all" or i["status"] == status)
                 and (cat == "All" or i["category"] == cat)
                 and (not colour.strip() or calc.colour_family(colour) == calc.colour_family(i["colour"])
                      or colour.lower().strip() in i["colour"].lower())]
        if sort == "Most worn":
            items.sort(key=lambda i: -(i["times_worn"] or 0))
        elif sort == "Least worn":
            items.sort(key=lambda i: i["times_worn"] or 0)
        elif sort == "Cost per wear":
            items.sort(key=lambda i: -(calc.cost_per_wear(i) or 0))
        if not items:
            ui.empty_state("🔍", "No items match these filters.")
        grid(user, items, "all")
    with tab_forgot:
        forgotten = calc.forgotten_items(all_items)
        if not forgotten:
            ui.empty_state("✨", "Nothing forgotten. You've worn everything in the last 90 days.")
        for row_start in range(0, len(forgotten), 4):
            cols = st.columns(4)
            for col, it in zip(cols, forgotten[row_start:row_start + 4]):
                with col:
                    st.markdown(ui.item_card_html(it), unsafe_allow_html=True)
                    if st.button("Style it for me", key=f"style_{it['id']}", type="primary"):
                        st.session_state.style_required_id = it["id"]
                        st.session_state.pending_prompt = f"Style my {it['name'].lower()} for today"
                        ui.go("stylist")
                    if st.button("Mark to sell", key=f"fsell_{it['id']}"):
                        db.update_item(user["id"], it["id"], status="to_sell")
                        st.toast("Marked to sell. Vinted and Depop are great for this.")
                        st.rerun()


def grid(user, items, prefix):
    for row_start in range(0, len(items), 4):
        cols = st.columns(4)
        for col, it in zip(cols, items[row_start:row_start + 4]):
            with col:
                st.markdown(ui.item_card_html(it), unsafe_allow_html=True)
                if st.button("Open", key=f"{prefix}_open_{it['id']}"):
                    item_dialog(user, it["id"])
