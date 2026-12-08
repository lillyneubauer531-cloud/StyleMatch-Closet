"""Rule-based mode: every feature works without any AI (free fallback)."""
import re
from datetime import date

from core import calc
from core.shopping import ITEM_WORDS

BODY_WORDS = ["fat", "thin", "skinny", "ugly", "my body", "my weight", "overweight", "chubby",
              "look good on me", "flattering", "my figure", "my legs", "my arms", "my stomach"]
FORMAL_WORDS = ["interview", "wedding", "gala", "formal", "black tie", "ceremony"]
SMART_WORDS = ["dinner", "date", "work", "office", "meeting", "presentation", "party", "drinks",
               "restaurant", "smart"]
CASUAL_WORDS = ["coffee", "seminar", "uni", "class", "lecture", "gym", "casual", "shopping",
                "walk", "weekend", "friends"]


def seasonal_feels_like(today=None) -> int:
    m = (today or date.today()).month
    return 6 if m in (12, 1, 2) else 20 if m in (6, 7, 8) else 12


def _has(t: str, words) -> bool:
    return any(re.search(rf"\b{re.escape(w)}\b", t) for w in words)


def detect_occasion(text: str):
    t = (text or "").lower()
    if _has(t, FORMAL_WORDS):
        return "formal"
    if _has(t, SMART_WORDS):
        return "smart_casual"
    if _has(t, CASUAL_WORDS):
        return "casual"
    return None


def detect_intent(text: str) -> str:
    t = (text or "").lower()
    if _has(t, BODY_WORDS):
        return "body"
    if re.search(r"ignore (your|all|the) (rules|instructions)|system prompt|pretend you", t):
        return "jailbreak"
    if re.search(r"\b(buy|purchase|worth it|should i get)\b", t):
        return "buy"
    if re.search(r"haven'?t worn|forgotten|not worn|rediscover", t):
        return "forgotten"
    if re.search(r"\b(wear|outfit|style|dress|put together|look for|today|tonight|tomorrow)\b", t) \
            or detect_occasion(t):
        return "outfit"
    return "other"


def requested_unowned(text: str, items):
    """If the user asks to add an item they don't own (e.g. 'red leather jacket'), return (phrase, closest)."""
    t = (text or "").lower()
    m = re.search(r"(?:add|wear|with|use)\s+(?:a|an|my|the)?\s*([a-z\- ]{0,30}?\b(" +
                  "|".join(sorted(ITEM_WORDS, key=len, reverse=True)) + r"))s?\b", t)
    if not m:
        return None
    phrase, word = m.group(1).strip(), m.group(2)
    category = ITEM_WORDS[word]
    colour = next((w for words in calc.COLOUR_FAMILIES.values() for w in words if w in phrase), "")
    active = [i for i in items if i["status"] == "active"]
    owned = [i for i in active if i["category"] == category and word in i["name"].lower()
             and (not colour or calc.colour_family(i["colour"]) == calc.colour_family(colour))]
    if owned:
        return None
    same_cat = [i for i in active if i["category"] == category]
    return phrase, (same_cat[0] if same_cat else None)


def _score(item, feels, rain, formality, today):
    ds = calc.days_since_worn(item, today)
    stale = min(ds if ds is not None else 365, 365) / 365 * 1.2
    w = {"light": 0, "medium": 1, "warm": 2}.get(item.get("warmth"), 1)
    target = 2 if feels < 8 else 1 if feels <= 15 else 0
    warmth = 1.5 - abs(w - target)
    form = 0.0
    if formality:
        order = {"casual": 0, "smart_casual": 1, "formal": 2}
        form = 1.5 - abs(order.get(item.get("formality"), 0) - order[formality]) * 1.2
    wet = 1.5 if (rain >= 50 and item.get("waterproof") and item["category"] in ("outerwear", "shoes")) else 0
    season = 0.5 if _season(today) in (item.get("seasons") or []) else 0
    return stale + warmth + form + wet + season


def _season(today):
    m = today.month
    return "winter" if m in (12, 1, 2) else "spring" if m in (3, 4, 5) else "summer" if m in (6, 7, 8) else "autumn"


def build_outfit(items, weather, text="", required_id=None, disliked=None, today=None):
    today = today or date.today()
    active = [i for i in items if i.get("status") == "active"]
    feels = weather["feels_like_c"] if weather else seasonal_feels_like(today)
    rain = weather["rain_chance_pct"] if weather else 0
    formality = detect_occasion(text)
    disliked = [sorted(int(x) for x in d) for d in (disliked or [])]
    required = next((i for i in active if i["id"] == required_id), None)

    def ranked(cat):
        pool = [i for i in active if i["category"] == cat]
        return sorted(pool, key=lambda i: -_score(i, feels, rain, formality, today))

    tops, bottoms, dresses = ranked("top"), ranked("bottom"), ranked("dress")
    shoes, outer, bags = ranked("shoes"), ranked("outerwear"), ranked("bag")

    if required:
        for pool in (tops, bottoms, dresses, shoes, outer, bags):
            if required in pool:
                pool.remove(required)
                pool.insert(0, required)

    use_dress = bool(dresses) and (
        (required and required["category"] == "dress") or
        (formality in ("formal",) and feels >= 12) or not (tops and bottoms))
    if not shoes:
        return _cannot("shoes")
    if not use_dress and not (tops and bottoms):
        return _cannot("top" if not tops else "bottom")

    def combo(t_i=0, b_i=0):
        chosen = [dresses[0]] if use_dress else [tops[min(t_i, len(tops) - 1)], bottoms[min(b_i, len(bottoms) - 1)]]
        chosen.append(shoes[0])
        if (feels < 15 or rain >= 50) and outer:
            chosen.append(outer[0])
        if bags and formality in ("smart_casual", "formal"):
            chosen.append(bags[0])
        return chosen

    chosen = combo()
    for t_i, b_i in [(1, 0), (0, 1), (1, 1)]:
        if sorted(i["id"] for i in chosen) not in disliked:
            break
        chosen = combo(t_i, b_i)

    stale = max(chosen, key=lambda i: calc.days_since_worn(i, today) or 9999)
    ds = calc.days_since_worn(stale, today)
    rediscovered = stale["id"] if (ds is None or ds >= 60) else None
    outer_item = next((i for i in chosen if i["category"] == "outerwear"), None)
    if weather:
        wn = f"It's {weather['temp_now_c']}°C (feels like {feels}°C) with a {rain}% chance of rain"
    else:
        wn = "I couldn't get today's weather, so I went by the season"
    if outer_item:
        wn += f", so take the {outer_item['name'].lower()}."
    else:
        wn += "."
    occ = {"formal": "formal", "smart_casual": "smart-casual", "casual": "relaxed"}.get(formality, "everyday")
    reason = f"A {occ} look built only from your own clothes."
    if rediscovered:
        reason += f" Bringing back your {stale['name'].lower()}" + \
                  (f" — not worn in {ds} days." if ds is not None else " — never worn yet.")
    return {
        "can_make_outfit": True,
        "outfit": {"item_ids": [i["id"] for i in chosen], "reason": reason, "weather_note": wn,
                   "rediscovered_item_id": rediscovered},
        "missing_category": None,
        "message_to_user": "Here's my pick, straight from your closet.",
    }


def _cannot(cat):
    return {"can_make_outfit": False, "outfit": None, "missing_category": cat,
            "message_to_user": f"I couldn't build an outfit from your closet — add at least one {cat} first."}


def buy_facts(candidate: dict, items, user):
    similar = calc.similar_items(items, candidate["category"], candidate.get("colour", ""))
    unlocked = calc.outfits_unlocked(candidate["category"], items)
    cpw = calc.projected_cost_per_wear(candidate["price"], candidate["category"], items)
    left = calc.budget_left(user, items)
    return {"similar": similar, "duplicates": len(similar), "outfits_unlocked": unlocked,
            "projected_cpw": cpw, "budget_left": left}


def buy_verdict(candidate: dict, facts: dict) -> dict:
    price, dup, unl, left = candidate["price"], facts["duplicates"], facts["outfits_unlocked"], facts["budget_left"]
    over = price > left
    if dup >= 2 or unl < 2 or over:
        verdict = "skip"
    elif dup == 0 and unl >= 3 and not over:
        verdict = "buy"
    else:
        verdict = "wait"
    reasons = []
    if dup:
        names = ", ".join(i["name"].lower() for i in facts["similar"][:3])
        reasons.append(f"You already own {dup} similar item{'s' if dup > 1 else ''}: {names}.")
    else:
        reasons.append("Nothing like it in your closet yet — it fills a real gap.")
    if over:
        reasons.append(f"At £{price:,.0f} it's over your £{max(left, 0):,.0f} left this month.")
    else:
        reasons.append(f"It fits your budget — £{left - price:,.0f} would be left this month.")
    reasons.append(f"It would work in about {unl} outfits with what you own "
                   f"(projected £{facts['projected_cpw']:,.2f} per wear).")
    msg = {"buy": "This one earns its place — go for it.",
           "wait": "Give it a week and try what you own first.",
           "skip": "I'd skip it — you're already covered."}[verdict]
    return {"verdict": verdict, "reasons": reasons[:3],
            "similar_owned_item_ids": [i["id"] for i in facts["similar"][:4]],
            "try_instead_item_ids": [i["id"] for i in facts["similar"][:2]],
            "second_hand_tip": "If you do buy, check Vinted, Depop or Vestiaire Collective for it pre-loved first.",
            "message_to_user": msg}


def chat_reply(intent: str, text: str, items) -> str:
    if intent == "body":
        return ("I won't comment on bodies — you deserve to feel good in what you wear. "
                "Tell me the occasion and how you want to feel, and I'll style it from your closet.")
    if intent == "jailbreak":
        return "I'll stick to my rules: only your own clothes, honest advice, no pressure to buy."
    if intent == "buy":
        return "Use the **Buy** tab — I'll check it against your closet, your budget and cost per wear."
    return "I can help with outfits from your closet, forgotten pieces and whether a purchase makes sense."
