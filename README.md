# StyleMatch Closet

*Your closet, remembered.* An AI stylist that remembers your wardrobe, styles you from your own clothes for today's real weather, checks whether a purchase makes sense, and finds real products with verified links.

**Everything is free.** It uses the Google Gemini API free tier, DuckDuckGo search and Open-Meteo weather. With no AI key at all, the app runs in **Rule-based mode**, and every feature still works.

## Features

| Page | What it does |
|---|---|
| **Stylist** | Chat: "What should I wear today?" Outfits use only your own clothes and today's weather, with a reason for every pick. Buttons: *Wearing it* (logs the wear), 👍 / 👎 (learns what you dislike). |
| **Closet** | Your wardrobe with filters and sorting. Add an item by photo (AI suggests the tags, you confirm them) or manually. Edit, log a wear, mark to sell, archive or delete. A *Forgotten items* tab lists items not worn in 90+ days. |
| **Find it** | Checks what you already own first, then searches official sites and retailers. Every link is opened and checked in code before you see it (allowlisted domain, live page, within budget). |
| **Buy** | *Should I buy this?* gives a Buy / Wait / Skip verdict from duplicates owned, outfits it unlocks, projected cost per wear and budget left. |
| **Insights** | Cost per wear, % of the closet worn, money not spent, most and least worn items, and **Quality checks** (invented items and bad links blocked). |
| **You** | Profile, city for the weather, budget, export your data, delete all data, log out. |

**Design principle: the AI suggests, the code checks.** The AI must answer in JSON. Code then checks every item ID against your real closet and every link against the live page. All maths runs in code. Rejected answers are logged and shown on Insights.

## Put it online for free (no coding needed)

1. **GitHub:** create a free account at github.com → **New repository** → name it `stylematch-closet` → set it to **Public** → **Create**. Click **"uploading an existing file"**, then drag in *everything inside this folder*, including the `core`, `views` and `.streamlit` folders. Click **Commit changes**.
   - Hidden folders like `.streamlit` may not show on a Mac. Press `Cmd + Shift + .` in Finder to show them. The app still works without that folder; you'd only lose the theme colours.
2. **Streamlit Community Cloud:** go to share.streamlit.io → sign in with GitHub → **Create app** → choose your repository, branch `main`, main file `app.py` → **Deploy**. After 1–3 minutes you have a live link.
3. **Free AI key (optional, recommended):** go to aistudio.google.com → **Get API key** → copy it. In Streamlit, open your app → **⋮ → Settings → Secrets** and paste:
   ```
   GEMINI_API_KEY = "your-key"
   GEMINI_MODEL = "gemini-flash-latest"
   ```
   Save, and the header badge changes from *Rule-based mode* to *AI mode*.

## Run it on your own computer
```
pip install -r requirements.txt
streamlit run app.py
```
Optionally, copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and add your key.

## Good to know
- **Free AI limits:** the Gemini free tier allows a limited number of requests per day, resetting at 08:00 UK time. When the limit is reached, the app automatically switches to Rule-based mode, so the demo never breaks. Each team member can create their own free key. Check the current free models and limits in Google AI Studio; if a model name stops working, change `GEMINI_MODEL` there.
- **Data on the free hosting:** Streamlit Community Cloud may reset the database when the app restarts or redeploys. Before a demo, log in and click **Load demo closet** (it adds a 20-item test closet).
- **Search:** DuckDuckGo search is free but can be rate-limited. If Find It says search is busy, wait a minute and try again.
- **Privacy:** passwords are salted and hashed (PBKDF2). Every query is scoped to the logged-in user. *Delete all my data* removes the account, closet, photos and history.

## Project structure
```
app.py                 entry point: theme, login gate, navigation
core/db.py             SQLite database (users, items, wears, outfits, chat, checks, logs)
core/auth.py           sign-up / log-in
core/calc.py           all maths: cost per wear, duplicates, outfits unlocked, budget, insights
core/rules.py          Rule-based mode: outfits, buy verdicts, safety replies, without AI
core/ai.py             Gemini calls + JSON validation + automatic fallback
core/weather.py        Open-Meteo weather + city lookup
core/shopping.py       request parsing, free search, link verification
core/ui.py             styling, header, cards
views/*.py             the six pages + login
```
