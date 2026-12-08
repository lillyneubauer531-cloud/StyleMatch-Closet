"""Shared look & feel: theme CSS, header/navigation, cards, images, weather cache."""
import base64
import html
from pathlib import Path

import streamlit as st

from core import ai, calc, weather

NAVY, PANEL, PANEL2 = "#0B1322", "#141E33", "#1B2A4A"
CREAM, MUTED, GOLD, BROWN, ERROR = "#F3ECDF", "#B9B1A6", "#C9A77D", "#3A2619", "#B04A3A"

PAGES = [
    ("stylist", ":material/auto_awesome:", "Stylist"),
    ("closet", ":material/checkroom:", "Closet"),
    ("find_it", ":material/search:", "Find it"),
    ("buy", ":material/shopping_bag:", "Buy"),
    ("insights", ":material/bar_chart:", "Insights"),
    ("profile", ":material/person:", "You"),
]

COLOUR_HEX = {
    "black": "#1d1d1f", "white": "#e9e4da", "grey": "#7b7f86", "blue": "#3d5a80", "brown": "#8b6a4e",
    "green": "#4f6d4a", "red": "#8e3b3b", "pink": "#c98a9a", "yellow": "#c9a33d", "purple": "#6d5a8e",
    "orange": "#b8693a",
}
CATEGORY_ICON = {"top": "👕", "bottom": "👖", "dress": "👗", "outerwear": "🧥", "shoes": "👞",
                 "bag": "👜", "accessory": "💍"}

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Playfair+Display:wght@600;700&family=Inter:wght@400;500;600;700&display=swap');
html, body, [class*="css"], .stMarkdown, .stText, button, input, textarea, select {{ font-family: 'Inter', sans-serif; }}
.stApp {{ background: {NAVY}; color: {CREAM}; }}
#MainMenu, footer, header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stSidebar"],
[data-testid="collapsedControl"] {{ display: none !important; }}
.block-container {{ padding-top: 1.2rem; max-width: 1280px; }}
h1, h2, h3 {{ font-family: 'Playfair Display', serif !important; color: {CREAM} !important; }}
p, li, label, span {{ color: {CREAM}; }}
.sm-eyebrow {{ font-size: 13px; letter-spacing: .25em; text-transform: uppercase; color: {GOLD};
  font-weight: 600; margin: 1.2rem 0 .2rem 0; }}
.sm-title {{ font-family: 'Playfair Display', serif; font-size: 56px; line-height: 1.05; font-weight: 700;
  color: {CREAM}; margin: 0 0 .4rem 0; }}
.sm-sub {{ color: {MUTED}; font-size: 17px; max-width: 760px; margin-bottom: 1rem; }}
.sm-logo {{ display: flex; align-items: center; gap: 14px; }}
.sm-badge {{ width: 46px; height: 46px; border-radius: 50%; border: 1px solid {GOLD}; display: flex;
  align-items: center; justify-content: center; font-family: 'Playfair Display', serif; color: {GOLD};
  font-size: 20px; }}
.sm-brand {{ font-family: 'Playfair Display', serif; font-size: 26px; font-weight: 700; color: {CREAM}; }}
.sm-closet {{ font-size: 13px; letter-spacing: .3em; color: {GOLD}; margin-left: 6px; }}
.st-key-topbar {{ border-bottom: 1px solid {PANEL2}; padding-bottom: 6px; margin-bottom: 4px; }}
.st-key-navbar button {{ background: transparent !important; border: none !important; border-radius: 0 !important;
  color: {MUTED} !important; border-bottom: 2px solid transparent !important; box-shadow: none !important;
  padding: 6px 4px !important; }}
.st-key-navbar button p {{ color: {MUTED} !important; font-size: 16px; }}
.st-key-navbar button[kind="primary"], .st-key-navbar button[data-testid="stBaseButton-primary"] {{
  border-bottom: 2px solid {GOLD} !important; }}
.st-key-navbar button[kind="primary"] p, .st-key-navbar button[data-testid="stBaseButton-primary"] p {{ color: {CREAM} !important; }}
.stButton button[kind="primary"], button[data-testid="stBaseButton-primary"],
.stFormSubmitButton button {{ background: {GOLD}; color: {NAVY}; border: none; border-radius: 999px;
  font-weight: 700; padding: .55rem 1.4rem; }}
.stButton button[kind="primary"] p, button[data-testid="stBaseButton-primary"] p,
.stFormSubmitButton button p {{ color: {NAVY} !important; font-weight: 700; }}
.stButton button[kind="primary"]:hover, button[data-testid="stBaseButton-primary"]:hover {{ filter: brightness(1.08); }}
.stButton button[kind="secondary"], button[data-testid="stBaseButton-secondary"] {{ background: transparent;
  color: {CREAM}; border: 1px solid {PANEL2}; border-radius: 999px; }}
.stLinkButton a {{ border-radius: 999px !important; border: 1px solid {GOLD} !important; color: {GOLD} !important;
  background: transparent !important; }}
.stTextInput input, .stNumberInput input, .stTextArea textarea, [data-baseweb="select"] > div {{
  background: {PANEL2} !important; color: {CREAM} !important; border-radius: 12px !important; border-color: {PANEL2} !important; }}
[data-testid="stChatInput"] textarea {{ background: {PANEL2} !important; color: {CREAM} !important; }}
.sm-card {{ background: {PANEL}; border: 1px solid {PANEL2}; border-radius: 16px; padding: 18px 20px;
  box-shadow: 0 6px 24px rgba(0,0,0,.25); margin-bottom: 12px; }}
.sm-banner {{ background: {PANEL}; border: 1px solid {PANEL2}; border-radius: 16px; padding: 16px 22px;
  color: {MUTED}; font-size: 17px; margin: 6px 0 14px 0; }}
.sm-img {{ width: 100%; aspect-ratio: 4/5; object-fit: cover; border-radius: 14px; display: block; }}
.sm-ph {{ width: 100%; aspect-ratio: 4/5; border-radius: 14px; display: flex; align-items: center;
  justify-content: center; font-size: 42px; }}
.sm-name {{ font-weight: 600; color: {CREAM}; margin-top: 8px; font-size: 15px; }}
.sm-meta {{ color: {MUTED}; font-size: 13px; }}
.sm-tag {{ display: inline-block; background: {BROWN}; color: {GOLD}; border-radius: 999px; padding: 2px 10px;
  font-size: 12px; margin-top: 4px; }}
.sm-gold {{ color: {GOLD}; }}
.sm-verdict {{ font-family: 'Playfair Display', serif; font-size: 64px; font-weight: 700; line-height: 1; }}
.sm-stat {{ background: {PANEL2}; border-radius: 14px; padding: 14px 16px; }}
.sm-stat b {{ font-family: 'Playfair Display', serif; font-size: 30px; color: {CREAM}; display: block; }}
.sm-stat span {{ color: {GOLD}; font-size: 12px; letter-spacing: .12em; text-transform: uppercase; }}
.sm-mode {{ font-size: 12px; color: {GOLD}; border: 1px solid {PANEL2}; border-radius: 999px; padding: 3px 10px;
  white-space: nowrap; }}
[data-testid="stMetricValue"] {{ color: {CREAM}; }}
div[data-testid="stDialog"] div[role="dialog"] {{ background: {PANEL}; }}
@media (max-width: 700px) {{
  .sm-title {{ font-size: 36px; }}
  .st-key-navbar [data-testid="stHorizontalBlock"] {{ flex-wrap: wrap; }}
  .st-key-navbar [data-testid="stColumn"], .st-key-navbar [data-testid="column"] {{ min-width: 30% !important; }}
}}
</style>
"""


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""))


def title(eyebrow: str, text: str, sub: str | None = None):
    st.markdown(f'<div class="sm-eyebrow">{esc(eyebrow)}</div><div class="sm-title">{esc(text)}</div>'
                + (f'<div class="sm-sub">{esc(sub)}</div>' if sub else ""), unsafe_allow_html=True)


def logo_html(large=False):
    size = "font-size:40px" if large else ""
    return (f'<div class="sm-logo"><div class="sm-badge">S</div>'
            f'<div><span class="sm-brand" style="{size}">StyleMatch</span><span class="sm-closet">CLOSET</span></div></div>')


def header(user):
    with st.container(key="topbar"):
        left, right = st.columns([3, 8], vertical_alignment="center")
        left.markdown(logo_html(), unsafe_allow_html=True)
        with right:
            with st.container(key="navbar"):
                cols = st.columns([1, 1, 1, 1, 1.1, 0.8, 1.3], vertical_alignment="center")
                for col, (key, icon, label) in zip(cols, PAGES):
                    active = st.session_state.get("page") == key
                    if col.button(label, icon=icon, key=f"nav_{key}", type="primary" if active else "secondary"):
                        st.session_state.page = key
                        st.rerun()
                mode = "AI mode" if ai.available() else "Rule-based mode"
                cols[-1].markdown(f'<span class="sm-mode">● {mode}</span>', unsafe_allow_html=True)


@st.dialog("Welcome to StyleMatch")
def onboarding(user):
    from core import db
    st.write("StyleMatch is an AI assistant. Recommendations are AI-generated and may be imperfect. "
             "Your closet is private to you.")
    if st.button("Got it", type="primary"):
        db.update_user(user["id"], onboarded=1)
        st.rerun()


def image_html(item=None, path=None, category="top", colour="", extra_style=""):
    path = path or (item or {}).get("photo_path")
    if path and Path(path).exists():
        data = base64.b64encode(Path(path).read_bytes()).decode()
        return f'<img class="sm-img" style="{extra_style}" src="data:image/jpeg;base64,{data}">'
    cat = (item or {}).get("category", category)
    col = COLOUR_HEX.get(calc.colour_family((item or {}).get("colour", colour)), "#2a3550")
    return (f'<div class="sm-ph" style="background: linear-gradient(160deg, {col}, {PANEL2}); {extra_style}">'
            f'{CATEGORY_ICON.get(cat, "👕")}</div>')


def item_card_html(item):
    cpw = calc.cost_per_wear(item)
    ds = calc.days_since_worn(item)
    meta = f"Worn {item['times_worn']}×" + (f" · £{cpw:,.2f}/wear" if cpw is not None else "")
    tag = ""
    if item.get("status") == "active" and (ds is None or ds >= 90):
        tag = f'<span class="sm-tag">{"Never worn" if ds is None else f"Not worn in {ds} days"}</span>'
    elif item.get("status") == "to_sell":
        tag = '<span class="sm-tag">To sell</span>'
    elif item.get("status") == "archived":
        tag = '<span class="sm-tag">Archived</span>'
    return (f'{image_html(item)}<div class="sm-name">{esc(item["name"])}</div>'
            f'<div class="sm-meta">{esc(item["category"].replace("_", " "))} · {esc(item["colour"])}</div>'
            f'<div class="sm-meta">{esc(meta)}</div>{tag}')


def stat(label, value):
    return f'<div class="sm-stat"><b>{esc(value)}</b><span>{esc(label)}</span></div>'


def empty_state(icon: str, text: str):
    st.markdown(f'<div class="sm-card" style="text-align:center;padding:40px">'
                f'<div style="font-size:42px">{icon}</div><div class="sm-sub" style="margin:10px auto">{esc(text)}</div></div>',
                unsafe_allow_html=True)


@st.cache_data(ttl=1800, show_spinner=False)
def _weather_cached(lat, lon):
    return weather.fetch_weather(lat, lon)


def get_weather(user):
    w, err = _weather_cached(user.get("latitude"), user.get("longitude"))
    if w is None:
        from core import db
        if not st.session_state.get("_weather_logged"):
            db.log_validation(user["id"], "weather", "weather_failed", err or "")
            st.session_state["_weather_logged"] = True
    return w


def weather_banner(user, w):
    if w:
        txt = (f"☁️ {esc(user.get('city') or 'London')} · {w['temp_now_c']}°C, feels like {w['feels_like_c']}°C · "
               f"{w['summary']} · {w['rain_chance_pct']}% chance of rain")
    else:
        txt = "⛅ Weather unavailable today, so I'll go by the season and your city."
    st.markdown(f'<div class="sm-banner">{txt}</div>', unsafe_allow_html=True)


def go(page: str):
    st.session_state.page = page
    st.rerun()
