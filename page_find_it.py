import streamlit as st

import ai, calc, db, shopping, ui


def render(user):
    ui.title("Real pieces, verified links", "Find it",
             "Describe what you're after and your budget. I'll check what you already own, then only show "
             "pieces on official sites and official retailers, with every link checked.")
    items = db.get_items(user["id"], status="active")

    with st.container(border=True):
        c1, c2 = st.columns([6, 1], vertical_alignment="bottom")
        query = c1.text_input("What are you looking for?", placeholder="e.g. black leather bag under £800",
                              key="fi_query", label_visibility="collapsed")
        go_btn = c2.button("Find", type="primary", key="fi_go_btn")
        with st.expander("Show filters"):
            f1, f2, f3, f4 = st.columns(4)
            brand = f1.text_input("Brand", placeholder="Bottega Veneta", key="fi_brand")
            colour = f2.text_input("Colour", placeholder="Black", key="fi_colour")
            lo = f3.number_input("Min £", min_value=0, step=50, value=0, key="fi_min")
            hi = f4.number_input("Max £", min_value=0, step=50, value=0, key="fi_max")

    if go_btn:
        if not query.strip() and not brand.strip():
            st.error("Tell me what you're looking for, e.g. 'black bag under £1,000'.")
            return
        parsed = shopping.parse_request(query or brand, {"brand": brand, "colour": colour,
                                                         "min": lo or None, "max": hi or None})
        if not parsed["item_word"]:
            parsed["item_word"], parsed["category"] = "bag", "bag"
            st.info("I wasn't sure what item you meant, so I searched for bags. Add an item word like 'coat' or 'boots'.")
        st.session_state.fi = {"parsed": parsed, "show": False, "results": None}
        if not parsed["max_price"]:
            st.session_state.fi["need_budget"] = True

    state = st.session_state.get("fi")
    if not state:
        st.markdown('<div class="sm-sub" style="margin-top:12px">Try: <i>"I\'m looking for a black bag, my budget is £1,000"</i> '
                    'or <i>"Bottega Veneta bag £1,500–£3,000, black"</i>.</div>', unsafe_allow_html=True)
        return
    parsed = state["parsed"]
    if state.get("need_budget"):
        st.warning("What's your budget? Add it to your search (e.g. 'under £500') or use the Max £ filter.")
        return

    similar = calc.similar_items(items, parsed["category"], parsed["colours"][0]) if parsed["colours"] \
        else [i for i in items if i["category"] == parsed["category"]]
    if similar and not state["show"]:
        st.markdown('<div class="sm-eyebrow">You already own</div>', unsafe_allow_html=True)
        cols = st.columns(4)
        for col, it in zip(cols, similar[:4]):
            col.markdown(ui.item_card_html(it), unsafe_allow_html=True)
        b1, b2, _ = st.columns([1.2, 1.2, 3])
        if b1.button("Show options anyway", type="primary", key="fi_show"):
            state["show"] = True
            st.rerun()
        if b2.button("Style what I have", key="fi_style"):
            st.session_state.style_required_id = similar[0]["id"]
            st.session_state.pending_prompt = f"Style my {similar[0]['name'].lower()} for today"
            ui.go("stylist")
        return

    if state["results"] is None:
        with st.spinner("Searching official sites and checking every link…"):
            state["results"], state["rejected"], state["error"], state["stats"] = run_search(user, parsed)
    if state.get("error"):
        st.warning(state["error"])
    results = state["results"] or []
    if not results and not state.get("error"):
        st.warning("I couldn't verify any product pages this time, so here are direct searches on official retailers.")
    if results:
        st.caption(f"{len(results)} options · {state.get('rejected', 0)} links rejected by our checks")
    for row in range(0, len(results), 3):
        cols = st.columns(3)
        for col, p in zip(cols, results[row:row + 3]):
            with col:
                product_card(p, row, results.index(p))
    if len(results) < 3:
        st.markdown('<div class="sm-eyebrow" style="margin-top:14px">Search these official retailers directly</div>',
                    unsafe_allow_html=True)
        links = shopping.retailer_search_links(parsed)
        cols = st.columns(len(links))
        for col, (name, url) in zip(cols, links):
            col.link_button(f"Search {name}", url, use_container_width=True)
    if results:
        st.caption("Links go to external retailer sites. Prices and stock may change. "
                   "StyleMatch doesn't earn commission on these links.")
    stats = state.get("stats") or {}
    with st.expander("Search details (how the checks worked)"):
        st.markdown(
            f"- Search queries: {', '.join(stats.get('queries', [])) or '—'}\n"
            f"- Results found: **{stats.get('found', 0)}**\n"
            f"- On approved official shops: **{stats.get('allowlisted', 0)}**\n"
            f"- Fully checked (page opened, title + price checked): **{stats.get('full', 0)}**\n"
            f"- Shop blocks automatic checks (official domain + product link only): **{stats.get('domain', 0)}**\n"
            f"- Rejected: **{stats.get('rejected', 0)}** "
            + (f"({', '.join(f'{k}: {v}' for k, v in stats.get('reasons', {}).items())})" if stats.get('reasons') else ""))
        if not stats.get("found") and stats:
            st.caption("The free search returned nothing from Streamlit's servers this time. Try again in a minute.")


def run_search(user, parsed):
    domains = db.get_domains()
    queries = shopping.build_queries(parsed)
    stats = {"queries": queries, "found": 0, "allowlisted": 0, "full": 0, "domain": 0,
             "rejected": 0, "reasons": {}}
    try:
        found = shopping.search_products(queries)
    except shopping.SearchUnavailable as e:
        return [], 0, f"The free search is busy right now ({e}). Try again in a minute, or use the retailer links below.", stats
    except Exception as e:  # never crash the page
        return [], 0, f"Search hit a problem ({type(e).__name__}). Use the retailer links below.", stats
    stats["found"] = len(found)
    candidates = [r for r in found if shopping.allowed_domain(r["url"], domains)]
    off_list = len(found) - len(candidates)
    try:
        candidates, why = ai.shop_pick(user["id"], parsed, candidates)
    except Exception:
        why = {}
    verified, rejected = shopping.verify_all(candidates[:12], parsed, domains)
    if len(verified) < 2 and parsed.get("colours"):  # one retry with a wider query
        wider = dict(parsed, colours=[])
        try:
            more = shopping.search_products(shopping.build_queries(wider))
        except Exception:
            more = []
        stats["found"] += len(more)
        more = [r for r in more if shopping.allowed_domain(r["url"], domains)
                and r["url"] not in {c["url"] for c in candidates}]
        candidates = candidates + more
        v2, r2 = shopping.verify_all(more[:8], parsed, domains)
        verified += v2
        rejected += r2
    stats["allowlisted"] = len(candidates)
    for url, reason in rejected:
        db.log_validation(user["id"], "find_it", reason, url)
        stats["reasons"][reason] = stats["reasons"].get(reason, 0) + 1
    for p in verified:
        p["why_it_fits"] = why.get(p["url"]) or fit_line(parsed, p)
    verified = shopping.finalise(verified, 6)
    stats["full"] = sum(p.get("check") == "full" for p in verified)
    stats["domain"] = sum(p.get("check") == "domain" for p in verified)
    stats["rejected"] = len(rejected) + off_list
    if off_list:
        stats["reasons"]["not_allowlisted"] = stats["reasons"].get("not_allowlisted", 0) + off_list
    db.add_shop_search(user["id"], parsed.get("text") or "", parsed, verified, stats["rejected"])
    return verified, stats["rejected"], None, stats


def fit_line(parsed, p):
    bits = []
    if parsed.get("colours"):
        bits.append(parsed["colours"][0])
    if p.get("price") and parsed.get("max_price"):
        bits.append(f"£{parsed['max_price'] - p['price']:,.0f} under your budget")
    return ("Matches: " + ", ".join(bits)) if bits else "Matches your search."


def product_card(p, row, idx):
    img = (f'<a href="{ui.esc(p["url"])}" target="_blank"><img class="sm-img" referrerpolicy="no-referrer" loading="lazy" src="{ui.esc(p["image"])}"></a>'
           if p.get("image") else
           f'<a href="{ui.esc(p["url"])}" target="_blank" style="text-decoration:none">'
           f'<div class="sm-ph" style="background:#1B2A4A;font-size:22px;color:#C9A77D">{ui.esc(p["brand"] or p["retailer"])}</div></a>')
    if p.get("price"):
        price = f"£{p['price']:,.0f}" + (" <span style='font-size:12px;opacity:.7;font-weight:400'>(from search, check on site)</span>"
                                         if p.get("price_source") == "search" else "")
    else:
        price = "Price on site"
    badge = "Official site" if p.get("official") else "Official retailer"
    if p.get("check") == "domain":
        badge += " · page protected"
    else:
        badge += " · link checked"
    st.markdown(f'{img}<div class="sm-name">{ui.esc(p["brand"])}</div>'
                f'<div class="sm-meta">{ui.esc(p["product_name"])}</div>'
                f'<div class="sm-name">{price}</div>'
                f'<div class="sm-meta">{ui.esc(p["retailer"])} <span class="sm-tag">{badge}</span></div>'
                f'<div class="sm-meta" style="margin:6px 0">{ui.esc(p.get("why_it_fits", ""))}</div>',
                unsafe_allow_html=True)
    st.link_button(f"View on {p['retailer']}", p["url"])
    if st.button("Should I buy this?", key=f"fi_buy_{row}_{idx}"):
        st.session_state.buy_prefill = {"description": p["product_name"], "price": float(p.get("price") or 0),
                                        "category": "bag", "colour": "", "url": p["url"]}
        state = st.session_state.get("fi") or {}
        if state.get("parsed"):
            st.session_state.buy_prefill["category"] = state["parsed"].get("category") or "bag"
            st.session_state.buy_prefill["colour"] = (state["parsed"].get("colours") or [""])[0]
        ui.go("buy")
