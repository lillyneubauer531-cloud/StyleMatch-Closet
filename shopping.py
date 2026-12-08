"""Find It: parse the request in code, search (free, DuckDuckGo), verify every link in code."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from core import calc

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

BRANDS = {
    "bottega veneta": "bottegaveneta.com", "bottega": "bottegaveneta.com",
    "saint laurent": "ysl.com", "ysl": "ysl.com", "prada": "prada.com", "gucci": "gucci.com",
    "celine": "celine.com", "loewe": "loewe.com", "chloé": "chloe.com", "chloe": "chloe.com",
    "miu miu": "miumiu.com", "burberry": "burberry.com", "mulberry": "mulberry.com",
    "coach": "coach.com", "tory burch": "toryburch.com", "polène": "polene-paris.com",
    "polene": "polene-paris.com", "demellier": "demellierlondon.com",
    "strathberry": "strathberry.com", "cos": "cos.com", "arket": "arket.com",
}
BRAND_DISPLAY = {
    "bottega": "Bottega Veneta", "ysl": "Saint Laurent", "chloe": "Chloé", "polene": "Polène",
}
ITEM_WORDS = {
    "handbag": "bag", "bag": "bag", "tote": "bag", "clutch": "bag", "backpack": "bag",
    "coat": "outerwear", "jacket": "outerwear", "parka": "outerwear", "blazer": "outerwear",
    "trench": "outerwear", "t-shirt": "top", "tshirt": "top", "top": "top", "shirt": "top",
    "blouse": "top", "jumper": "top", "sweater": "top", "cardigan": "top", "hoodie": "top",
    "knit": "top", "trousers": "bottom", "jeans": "bottom", "skirt": "bottom", "shorts": "bottom",
    "dress": "dress", "shoes": "shoes", "boots": "shoes", "trainers": "shoes",
    "sneakers": "shoes", "loafers": "shoes", "heels": "shoes", "sandals": "shoes",
    "earrings": "accessory", "necklace": "accessory", "scarf": "accessory", "belt": "accessory",
    "hat": "accessory", "sunglasses": "accessory",
}
RETAILER_NAMES = {
    "net-a-porter.com": "Net-a-Porter", "mytheresa.com": "Mytheresa", "matchesfashion.com": "Matches",
    "selfridges.com": "Selfridges", "harrods.com": "Harrods", "farfetch.com": "Farfetch",
    "ssense.com": "SSENSE", "harveynichols.com": "Harvey Nichols", "libertylondon.com": "Liberty London",
    "johnlewis.com": "John Lewis", "vestiairecollective.com": "Vestiaire Collective",
}
SEARCH_RETAILERS = ["net-a-porter.com", "selfridges.com", "farfetch.com"]


class SearchUnavailable(Exception):
    pass


def _num(s: str) -> float:
    s = s.lower().replace(",", "").replace("£", "").strip()
    mult = 1000 if s.endswith("k") else 1
    return float(s.rstrip("k")) * mult


def parse_money(text: str):
    t = (text or "").lower()
    num = r"£?\s?\d[\d,]*(?:\.\d+)?\s?k?"
    m = re.search(rf"({num})\s*(?:-|–|to)\s*({num})", t)
    if m:
        a, b = _num(m.group(1).replace(" ", "")), _num(m.group(2).replace(" ", ""))
        return min(a, b), max(a, b)
    m = re.search(rf"(?:under|below|max|maximum|up to|less than|budget(?: of| is)?|around|about)\s*({num})", t)
    if m:
        return None, _num(m.group(1).replace(" ", ""))
    m = re.search(r"(£\s?\d[\d,]*(?:\.\d+)?\s?k?|\b\d+(?:\.\d+)?k\b)", t)
    if m:
        return None, _num(m.group(1).replace(" ", ""))
    return None, None


def parse_request(text: str, filters=None) -> dict:
    t = (text or "").lower()
    filters = filters or {}
    brands = []
    for name in sorted(BRANDS, key=len, reverse=True):
        if re.search(rf"\b{re.escape(name)}\b", t) and BRANDS[name] not in [BRANDS[b] for b in brands]:
            brands.append(name)
    item_word, category = None, None
    for w in sorted(ITEM_WORDS, key=len, reverse=True):
        if re.search(rf"\b{re.escape(w)}s?\b", t):
            item_word, category = w, ITEM_WORDS[w]
            break
    colours = []
    for words in calc.COLOUR_FAMILIES.values():
        for w in words:
            if re.search(rf"\b{re.escape(w)}\b", t) and w not in colours:
                colours.append(w)
    lo, hi = parse_money(t)
    # user-filled filters override parsed values
    if (filters.get("brand") or "").strip():
        brands = [filters["brand"].strip().lower()]
    if (filters.get("colour") or "").strip():
        colours = [filters["colour"].strip().lower()]
    if filters.get("min"):
        lo = float(filters["min"])
    if filters.get("max"):
        hi = float(filters["max"])
    return {"item_word": item_word, "category": category, "brands": brands, "colours": colours,
            "min_price": lo, "max_price": hi, "text": text}


def brand_label(b: str) -> str:
    return BRAND_DISPLAY.get(b, b.title())


def build_queries(parsed: dict):
    brand = brand_label(parsed["brands"][0]) if parsed["brands"] else ""
    colour = parsed["colours"][0] if parsed["colours"] else ""
    item = parsed["item_word"] or "bag"
    base = " ".join(x for x in [colour, brand, item] if x).strip()
    queries = []
    if parsed["brands"]:
        dom = BRANDS.get(parsed["brands"][0])
        if dom:
            queries.append(f"{base} site:{dom}")
    for dom in SEARCH_RETAILERS:
        if len(queries) >= 3:
            break
        queries.append(f"{base} site:{dom}")
    return queries


def search_products(queries, max_results: int = 8):
    """Free web search via the ddgs package (DuckDuckGo). Returns [{title, url, snippet}]."""
    try:
        from ddgs import DDGS
    except ImportError:
        try:
            from duckduckgo_search import DDGS  # older package name
        except ImportError as e:
            raise SearchUnavailable("Search package not installed") from e
    results, seen = [], set()
    errors = 0
    for q in queries:
        try:
            hits = DDGS().text(q, max_results=max_results) or []
        except Exception:
            errors += 1
            continue
        for h in hits:
            url = h.get("href") or h.get("url") or h.get("link")
            if not url or url in seen:
                continue
            seen.add(url)
            results.append({"title": h.get("title", ""), "url": url, "snippet": h.get("body", "")})
    if errors == len(queries) and not results:
        raise SearchUnavailable("Search is busy right now")
    return results


def domain_of(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def allowed_domain(url: str, domains) -> str | None:
    if not url.lower().startswith("https://"):
        return None
    host = domain_of(url)
    for d in domains:
        if host == d or host.endswith("." + d):
            return d
    return None


def _find_price(soup: BeautifulSoup):
    for prop in ["og:price:amount", "product:price:amount"]:
        tag = soup.find("meta", attrs={"property": prop}) or soup.find("meta", attrs={"name": prop})
        if tag and tag.get("content"):
            try:
                return float(str(tag["content"]).replace(",", ""))
            except ValueError:
                pass
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            data = json.loads(script.string or "")
        except (json.JSONDecodeError, TypeError):
            continue
        stack = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
            elif isinstance(node, dict):
                offers = node.get("offers")
                if offers:
                    for o in (offers if isinstance(offers, list) else [offers]):
                        if isinstance(o, dict):
                            for k in ("price", "lowPrice"):
                                if o.get(k) not in (None, ""):
                                    try:
                                        return float(str(o[k]).replace(",", ""))
                                    except ValueError:
                                        pass
                stack.extend(v for v in node.values() if isinstance(v, (dict, list)))
    return None


def _meta(soup, *names):
    for n in names:
        tag = soup.find("meta", attrs={"property": n}) or soup.find("meta", attrs={"name": n})
        if tag and tag.get("content"):
            return tag["content"].strip()
    return None


def verify_product(candidate: dict, parsed: dict, domains):
    """Returns (product_dict, None) or (None, reason)."""
    url = candidate["url"]
    dom = allowed_domain(url, domains)
    if not dom:
        return None, "not_allowlisted"
    try:
        r = requests.get(url, headers={"User-Agent": UA, "Accept-Language": "en-GB,en;q=0.9"},
                         timeout=8, allow_redirects=True)
    except requests.RequestException:
        return None, "broken_link"
    if r.status_code != 200:
        return None, "broken_link"
    text_low = r.text[:200000].lower()
    if any(p in text_low for p in ["page not found", "no longer available", "404 error"]):
        return None, "broken_link"
    soup = BeautifulSoup(r.text, "html.parser")
    title = _meta(soup, "og:title", "twitter:title") or (soup.title.string.strip() if soup.title and soup.title.string else candidate.get("title", ""))
    check_text = f"{title} {url} {candidate.get('title', '')}".lower()
    words = [w for w in ([parsed.get("item_word")] + parsed.get("brands", [])) if w]
    if words and not any(w.split()[0] in check_text for w in words):
        return None, "no_match"
    price = _find_price(soup)
    if price is not None and parsed.get("max_price") and price > parsed["max_price"]:
        return None, "over_budget"
    if price is not None and parsed.get("min_price") and price < parsed["min_price"]:
        return None, "over_budget"
    image = _meta(soup, "og:image", "twitter:image")
    if image and image.startswith("//"):
        image = "https:" + image
    brand = brand_label(parsed["brands"][0]) if parsed.get("brands") else ""
    is_official = any(BRANDS.get(b) == dom for b in parsed.get("brands", [])) or dom in BRANDS.values()
    return {
        "brand": brand or (title.split("|")[0].split("-")[0].strip()[:40] if title else ""),
        "product_name": (title or candidate.get("title", "")).split("|")[0].strip()[:90],
        "price": price,
        "image": image,
        "url": r.url if allowed_domain(r.url, domains) else url,
        "retailer": RETAILER_NAMES.get(dom, dom),
        "official": is_official,
        "why_it_fits": "",
    }, None


def verify_all(candidates, parsed, domains, limit: int = 6):
    verified, rejected = [], []
    with ThreadPoolExecutor(max_workers=6) as ex:
        for cand, (prod, reason) in zip(candidates, ex.map(lambda c: verify_product(c, parsed, domains), candidates)):
            if prod:
                verified.append(prod)
            else:
                rejected.append((cand["url"], reason))
    return verified[:limit], rejected
