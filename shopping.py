"""Find It: parse the request in code, search (free, DuckDuckGo), verify every link in code."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

import calc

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


def _ddgs():
    try:
        from ddgs import DDGS
    except ImportError:
        try:
            from duckduckgo_search import DDGS  # older package name
        except ImportError as e:
            raise SearchUnavailable("Search package not installed") from e
    return DDGS


def search_products(queries, max_results: int = 10):
    """Free web search via ddgs (DuckDuckGo): image search first (gives real product photos + page
    links), then text search. Returns [{title, url, snippet, image}]."""
    DDGS = _ddgs()
    results, seen = [], set()
    calls, errors = 0, 0
    for q in queries:
        for kind in ("images", "text"):
            calls += 1
            try:
                ddg = DDGS()
                hits = (ddg.images(q, max_results=max_results) if kind == "images"
                        else ddg.text(q, max_results=max_results)) or []
            except Exception:
                errors += 1
                continue
            for h in hits:
                if kind == "images":
                    url, image = h.get("url") or h.get("source"), h.get("image")
                else:
                    url, image = h.get("href") or h.get("url") or h.get("link"), None
                if not url or url in seen:
                    if url and image:  # add a photo to an existing text hit
                        for r in results:
                            if r["url"] == url and not r.get("image"):
                                r["image"] = image
                    continue
                seen.add(url)
                results.append({"title": h.get("title", ""), "url": url,
                                "snippet": h.get("body", ""), "image": image})
    if errors == calls and not results:
        raise SearchUnavailable("Search is busy right now")
    return results


def retailer_search_links(parsed):
    """Fallback: real search pages on official retailers (always valid links)."""
    from urllib.parse import quote_plus
    brand = brand_label(parsed["brands"][0]) if parsed.get("brands") else ""
    colour = parsed["colours"][0] if parsed.get("colours") else ""
    q = " ".join(x for x in [colour, brand, parsed.get("item_word") or "bag"] if x)
    return [
        ("Net-a-Porter", f"https://www.net-a-porter.com/en-gb/shop/search/{quote_plus(q)}"),
        ("Selfridges", f"https://www.selfridges.com/GB/en/cat/?freeText={quote_plus(q)}"),
        ("Farfetch", f"https://www.farfetch.com/uk/shopping/women/search/items.aspx?q={quote_plus(q)}"),
        ("Vestiaire Collective (pre-loved)", f"https://www.vestiairecollective.com/search/?q={quote_plus(q)}"),
    ]


NOT_PRODUCT = ("/search", "/cat/", "/category", "/shop/bags", "/shop/designers", "/list", "/brand",
               "/stores", "/help", "/account", "/editorial", "/magazine")


def looks_like_product(url: str) -> bool:
    path = (urlparse(url).path or "").lower()
    if path in ("", "/") or any(b in path for b in NOT_PRODUCT):
        return False
    return bool(re.search(r"\d{4,}|/p/|product|\.html|\.aspx|/item", path)) or path.count("/") >= 3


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
    """Returns (product_dict, None) or (None, reason).
    check = "full"  -> page opened in code, live, title matches, price within budget
    check = "domain" -> retailer blocks automatic checks (403/429): official domain + product URL only."""
    url = candidate["url"]
    dom = allowed_domain(url, domains)
    if not dom:
        return None, "not_allowlisted"
    if not looks_like_product(url):
        return None, "no_match"
    words = [w for w in ([parsed.get("item_word")] + parsed.get("brands", [])) if w]
    brand = brand_label(parsed["brands"][0]) if parsed.get("brands") else ""
    is_official = any(BRANDS.get(b) == dom for b in parsed.get("brands", [])) or dom in BRANDS.values()
    base = {"brand": brand, "product_name": (candidate.get("title") or "").split("|")[0].strip()[:90],
            "price": None, "image": candidate.get("image"), "url": url,
            "retailer": RETAILER_NAMES.get(dom, dom), "official": is_official, "why_it_fits": ""}
    try:
        r = requests.get(url, headers={"User-Agent": UA, "Accept-Language": "en-GB,en;q=0.9",
                                       "Accept": "text/html,application/xhtml+xml"},
                         timeout=8, allow_redirects=True)
        status = r.status_code
    except requests.RequestException:
        r, status = None, None
    if status in (404, 410):
        return None, "broken_link"
    if status != 200 or r is None:
        # Blocked by the shop's bot protection (403/429/timeout): keep only if the search title matches.
        title_text = f"{candidate.get('title', '')} {url}".lower()
        if words and not any(w.split()[0] in title_text for w in words):
            return None, "no_match"
        if not base["product_name"]:
            base["product_name"] = (parsed.get("item_word") or "item").title()
        price = snippet_price(candidate)
        if price is not None and parsed.get("max_price") and price > parsed["max_price"]:
            return None, "over_budget"
        if price is not None and parsed.get("min_price") and price < parsed["min_price"]:
            return None, "over_budget"
        return dict(base, price=price, price_source="search" if price else None, check="domain"), None
    text_low = r.text[:200000].lower()
    if any(p in text_low for p in ["page not found", "no longer available", "404 error"]):
        return None, "broken_link"
    soup = BeautifulSoup(r.text, "html.parser")
    title = _meta(soup, "og:title", "twitter:title") or (
        soup.title.string.strip() if soup.title and soup.title.string else candidate.get("title", ""))
    check_text = f"{title} {url} {candidate.get('title', '')}".lower()
    if words and not any(w.split()[0] in check_text for w in words):
        return None, "no_match"
    price = _find_price(soup)
    if price is not None and parsed.get("max_price") and price > parsed["max_price"]:
        return None, "over_budget"
    if price is not None and parsed.get("min_price") and price < parsed["min_price"]:
        return None, "over_budget"
    image = _meta(soup, "og:image", "twitter:image") or candidate.get("image")
    if image and image.startswith("//"):
        image = "https:" + image
    return dict(base, product_name=(title or base["product_name"]).split("|")[0].strip()[:90],
                brand=brand or (title.split("|")[0].split("-")[0].strip()[:40] if title else ""),
                price=price, image=image, url=r.url if allowed_domain(r.url, domains) else url,
                check="full"), None


def snippet_price(candidate):
    """Read a £ price from the search result text (used when the shop blocks page checks)."""
    text = f"{candidate.get('title', '')} {candidate.get('snippet', '')}"
    m = re.search(r"£\s?(\d{1,3}(?:,\d{3})+|\d{2,6})(?:\.\d{2})?", text)
    if not m:
        return None
    try:
        v = float(m.group(1).replace(",", ""))
    except ValueError:
        return None
    return v if 20 <= v <= 100000 else None


def embed_image(url):
    """Download the photo on the server and embed it, so shops that block 'hotlinking' still show it.
    Returns a data: URI, or None if the photo can't be loaded (card then shows a placeholder)."""
    if not url or url.startswith("data:"):
        return url
    try:
        r = requests.get(url, headers={"User-Agent": UA, "Referer": url}, timeout=6, stream=True)
        if r.status_code != 200 or "image" not in r.headers.get("Content-Type", "image"):
            return None
        data = r.raw.read(3_000_000, decode_content=True)
        import base64, io
        from PIL import Image
        img = Image.open(io.BytesIO(data)).convert("RGB")
        img.thumbnail((600, 600))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=82)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception:
        return None


LOCALE_PREF = ("/en-gb", "/gb/", "/uk/", "/en-gb/", "/en/")


def dedupe(products):
    """Drop the same product found on different country versions of a site; prefer the UK/English page."""
    def score(p):
        u = p["url"].lower()
        return (p.get("check") != "full", not any(x in u for x in LOCALE_PREF), not p.get("image"))
    out, seen = [], set()
    for p in sorted(products, key=score):
        name = re.sub(r"[^a-z0-9 ]", "", (p.get("product_name") or "").lower())
        name = re.sub(r"\b(women'?s?|mens?|femme|homme|en|in|pour|the)\b", " ", name)
        key = (p.get("retailer"), " ".join(name.split())) if name.strip() else p["url"]
        img_key = p.get("image")
        if key in seen or (img_key and img_key in seen):
            continue
        seen.add(key)
        if img_key:
            seen.add(img_key)
        out.append(p)
    return out


def verify_all(candidates, parsed, domains, limit: int = 12):
    verified, rejected = [], []
    with ThreadPoolExecutor(max_workers=6) as ex:
        for cand, (prod, reason) in zip(candidates, ex.map(lambda c: verify_product(c, parsed, domains), candidates)):
            if prod:
                verified.append(prod)
            else:
                rejected.append((cand["url"], reason))
    verified = dedupe(verified)
    return verified[:limit], rejected


def find_image(product):
    """Backup photo: image-search the product name, but ONLY accept a photo whose page is on the
    same shop's site and whose title matches the product. Otherwise no photo (placeholder)."""
    name = (product.get("product_name") or "").split(" - ")[0].strip()
    dom = domain_of(product.get("url", ""))
    if not name or not dom:
        return None
    key_words = [w for w in re.findall(r"[a-z]{4,}", name.lower())
                 if w not in ("shoes", "women", "leather", "black", "saint", "laurent")][:2]
    if not key_words:  # generic name like "SHOES FOR WOMEN": too vague to match a photo safely
        return None
    try:
        hits = _ddgs()().images(f"{product.get('brand', '')} {name} site:{dom}", max_results=10) or []
    except Exception:
        return None
    for h in hits:
        page = h.get("url") or h.get("source") or ""
        img = h.get("image") or ""
        page_dom = domain_of(page)
        title = (h.get("title") or "").lower()
        if (img.startswith("https://") and (page_dom == dom or page_dom.endswith("." + dom))
                and all(w in title or w in page.lower() for w in key_words)):
            return img
    return None


def _best_image(p):
    """1) embed the photo via our server, 2) else keep the original link so the browser loads it,
    3) else look one up by product name. Returns a data: URI, an https URL, or None."""
    url = p.get("image")
    if url and url.startswith("//"):
        url = "https:" + url
    if url:
        embedded = embed_image(url)
        if embedded:
            return embedded
        if url.startswith("https://"):
            return url  # shop blocked our server; the visitor's browser can usually still load it
    backup = find_image(p)
    if backup:
        return embed_image(backup) or backup
    return None


def finalise(products, limit: int = 6):
    """Dedupe, keep the best 6 and attach a photo to each (in parallel)."""
    products = dedupe(products)[:limit]
    with ThreadPoolExecutor(max_workers=6) as ex:
        for p, img in zip(products, ex.map(_best_image, products)):
            p["image"] = img
    return products
