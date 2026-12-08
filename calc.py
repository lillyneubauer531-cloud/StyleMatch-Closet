"""All maths lives here, in code, never in the AI."""
from datetime import date, datetime, timedelta

COLOUR_FAMILIES = {
    "black": ["black", "jet", "charcoal", "onyx", "ebony"],
    "white": ["white", "ivory", "off-white", "ecru", "cream"],
    "grey": ["grey", "gray", "silver", "slate"],
    "blue": ["blue", "navy", "denim", "indigo", "cobalt"],
    "brown": ["brown", "camel", "tan", "beige", "chocolate", "cognac", "taupe"],
    "green": ["green", "olive", "khaki", "sage", "emerald"],
    "red": ["red", "burgundy", "maroon", "wine", "crimson"],
    "pink": ["pink", "rose", "blush", "fuchsia"],
    "yellow": ["yellow", "mustard", "gold"],
    "purple": ["purple", "lilac", "lavender", "violet"],
    "orange": ["orange", "rust", "terracotta", "coral"],
}


def colour_family(colour: str) -> str:
    c = (colour or "").lower().strip()
    for fam, words in COLOUR_FAMILIES.items():
        if any(w in c for w in words):
            return fam
    return c or "other"


def _parse_date(value):
    if not value:
        return None
    if isinstance(value, date):
        return value
    try:
        return datetime.fromisoformat(str(value)[:10]).date()
    except ValueError:
        return None


def days_since_worn(item, today=None):
    d = _parse_date(item.get("last_worn"))
    if d is None:
        return None
    return ((today or date.today()) - d).days


def cost_per_wear(item):
    price = item.get("purchase_price")
    if price is None:
        return None
    return round(float(price) / max(int(item.get("times_worn") or 0), 1), 2)


def forgotten_items(items, days: int = 90, today=None):
    out = []
    for it in items:
        if it.get("status") != "active":
            continue
        ds = days_since_worn(it, today)
        if ds is None or ds >= days:
            out.append(it)
    return sorted(out, key=lambda i: -(days_since_worn(i, today) or 9999))


def similar_items(items, category: str, colour: str):
    fam = colour_family(colour)
    return [i for i in items if i.get("status") == "active" and i.get("category") == category
            and colour_family(i.get("colour")) == fam]


def _counts(items):
    act = [i for i in items if i.get("status") == "active"]
    c = {k: 0 for k in ["top", "bottom", "dress", "outerwear", "shoes", "bag", "accessory"]}
    for i in act:
        c[i["category"]] = c.get(i["category"], 0) + 1
    return c


def outfits_unlocked(category: str, items, cap: int = 50) -> int:
    """How many new outfit combinations a new item in `category` would take part in."""
    c = _counts(items)
    bases = c["top"] * c["bottom"] + c["dress"]
    if category == "top":
        n = c["bottom"] * c["shoes"]
    elif category == "bottom":
        n = c["top"] * c["shoes"]
    elif category == "dress":
        n = c["shoes"]
    elif category == "shoes":
        n = bases
    elif category == "outerwear":
        n = bases * max(c["shoes"], 1) if c["shoes"] else 0
    else:  # bag, accessory
        n = bases
    return int(min(n, cap))


def projected_cost_per_wear(price: float, category: str, items, today=None):
    today = today or date.today()
    rates = []
    for i in items:
        if i.get("category") != category or i.get("status") != "active":
            continue
        created = _parse_date(i.get("created_at")) or today
        years = max((today - created).days / 365, 1)
        rates.append((i.get("times_worn") or 0) / years)
    per_year = (sum(rates) / len(rates)) if rates else 20
    per_year = max(per_year, 1)
    return round(float(price) / per_year, 2)


def budget_left(user, items, today=None):
    today = today or date.today()
    spent = 0.0
    for i in items:
        created = _parse_date(i.get("created_at"))
        if created and created.year == today.year and created.month == today.month and i.get("purchase_price"):
            spent += float(i["purchase_price"])
    return round(float(user.get("monthly_budget") or 0) - spent, 2)


def insights(items, wear_logs, purchase_checks, today=None):
    today = today or date.today()
    active = [i for i in items if i.get("status") == "active"]
    cpws = [cost_per_wear(i) for i in active if cost_per_wear(i) is not None]
    since = today - timedelta(days=30)
    worn_ids = set()
    for log in wear_logs:
        d = _parse_date(log.get("date"))
        if d and d >= since:
            worn_ids.update(int(x) for x in log.get("item_ids", []))
    for i in active:  # also count last_worn (covers demo data without logs)
        ds = days_since_worn(i, today)
        if ds is not None and ds <= 30:
            worn_ids.add(i["id"])
    pct = round(100 * len([i for i in active if i["id"] in worn_ids]) / len(active)) if active else 0
    saved = sum(float(p.get("price") or 0) for p in purchase_checks if p.get("verdict") in ("skip", "wait"))
    by_worn = sorted(active, key=lambda i: i.get("times_worn") or 0)
    weeks = {}
    for log in wear_logs:
        d = _parse_date(log.get("date"))
        if d and d >= today - timedelta(weeks=8):
            wk = (d - timedelta(days=d.weekday())).isoformat()
            weeks[wk] = weeks.get(wk, 0) + 1
    return {
        "total_items": len(active),
        "avg_cpw": round(sum(cpws) / len(cpws), 2) if cpws else None,
        "pct_worn_30d": pct,
        "money_saved": round(saved, 2),
        "most_worn": list(reversed(by_worn[-5:])),
        "least_worn": by_worn[:5],
        "forgotten_count": len(forgotten_items(items, today=today)),
        "wears_per_week": dict(sorted(weeks.items())),
    }
