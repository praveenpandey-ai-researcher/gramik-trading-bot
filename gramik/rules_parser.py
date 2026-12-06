"""
Rules-only parser: no AI, just the catalogue + keyword and number rules.

Used two ways:
  1. as the baseline we compare the LLM against, and
  2. as the first stage of the hybrid parser: if the rules are sure, no LLM call is needed.

Output (same shape as the test labels, plus two extras):
  {"intent", "vendor", "location", "items": [{"product", "price", "qty"}],
   "lang", "uncertain": [reasons the rules are not sure]}
"""

import re

from gramik.catalogue import (BAG_WORDS, HINGLISH_WORDS, INTENT_KEYWORDS, KG_WORDS, NO_WORDS,
                              PRODUCTS, SHOP_SUFFIXES, YES_WORDS, find_locations, find_products,
                              is_price_plausible, to_price_per_bag)
from gramik.normalise import normalise

LISTING_INTENTS = {"new_listing", "update", "remove"}

_TOKEN_RE = re.compile(r"\d+(?:\.\d+)?|[a-zऀ-ॿ]+|[^\s\w]")
_STOP = set(",.;:-!?")                              # punctuation ends a number's context window
_BAG = set(BAG_WORDS)
_KG = set(KG_WORDS)
_PRICE_BEFORE = {"rs", "rate", "price", "bhav", "bhaw", "रेट", "भाव", "दाम"}
_PRICE_AFTER = {"rs", "rupay", "rupaye", "rupees", "me", "mein", "mai", "में", "रुपये", "rate"}
_CURRENCY = {"rs", "rupay", "rupaye", "rupye", "rupees", "रुपये", "रुपए", "रु"}   # "270 रु बोरी" = Rs 270 a bag
_QTY_BEFORE = {"stock", "qty", "quantity", "maal", "स्टॉक"}
_QUESTION = {"kya", "क्या", "?"}
_SHARED_QTY = {"each", "dono", "both", "दोनों"}
_SHOP_RE = re.compile(r"\b((?:[A-Z][a-z]+\s+){1,3}(?:%s))\b" % "|".join(SHOP_SUFFIXES))


def _tokens(text):
    return [(m.group(), m.start()) for m in _TOKEN_RE.finditer(text)]


def _is_number(tok):
    return bool(re.fullmatch(r"\d+(?:\.\d+)?", tok))


def _has_phrase(text, phrases):
    return any(re.search(rf"(?<![a-zऀ-ॿ]){re.escape(p)}(?![a-zऀ-ॿ])", text)
               for p in phrases)


def detect_language(text):
    if re.search(r"[ऀ-ॿ]", text):
        return "hi"
    words = set(re.findall(r"[a-z]+", text.lower()))
    return "hinglish" if words & set(HINGLISH_WORDS) else "en"


def _window(toks, i, step, size):
    """Up to `size` words after (step=1) or before (step=-1) token i, stopping at a number or punctuation."""
    out, j = [], i + step
    while 0 <= j < len(toks) and len(out) < size:
        tok = toks[j][0]
        if _is_number(tok) or tok in _STOP:
            break
        out.append(tok)
        j += step
    return out


def _plausible_price(product, value):
    """Could this number be a price (per bag or per kg)? product None = any product."""
    products = [product] if product else list(PRODUCTS)
    return any(is_price_plausible(p, value) or is_price_plausible(p, value * PRODUCTS[p]["bag_kg"])
               for p in products)


def _classify_number(toks, i, product, intent):
    """
    Decide what a number is from the words around it.
    Returns (kind, unit, sure):
      kind  "qty" (bags) | "qty_kg" (quantity given in kg) | "price" | "skip" (bag size like "45kg")
      unit  for prices: "kg" | "bag" | None (unknown, decided later by size)
      sure  False when there were no marker words and only the size of the number decided
    """
    value = float(toks[i][0])
    after, before = _window(toks, i, 1, 4), _window(toks, i, -1, 2)
    kg_next = bool(after) and after[0] in _KG

    if intent == "buy":                                     # buyers send quantities, not prices
        return ("qty_kg" if kg_next else "qty", None, True)
    if kg_next and any(w in _QTY_BEFORE for w in before):  # "qty 4000kg" -> a quantity in kg
        return ("qty_kg", None, True)
    if len(after) >= 2 and after[0] in ("per", "prati"):    # "270 per bag", "5.9 per kg"
        if after[1] in _KG:
            return ("price", "kg", True)
        if after[1] in _BAG:
            return ("price", "bag", True)
    if kg_next and "rs" not in before:                      # "45 kg" = bag size, not a price
        if any(value == p["bag_kg"] for p in PRODUCTS.values()):
            return ("skip", None, True)
    if any(w in _KG for w in after):                        # "27 rs kilo", "27 ka bhav hai kilo"
        bag_kg = PRODUCTS[product]["bag_kg"] if product else None
        if bag_kg and not _plausible_price(product, value) and value >= bag_kg and value % bag_kg == 0:
            return ("qty_kg", None, False)                  # "4000 kg maal" can't be a price per kg
        return ("price", "kg", True)
    if after and after[0] in _CURRENCY:                     # "270 rs bag", "270 रु बोरी"
        return ("price", None, True)
    if any(w in _BAG for w in after[:2]):                   # "200 bag", "100 each bag"
        return ("qty", None, True)
    if any(w in _QTY_BEFORE for w in before):               # "stock 300", "स्टॉक 300"
        return ("qty", None, True)
    if (any(w in _PRICE_BEFORE for w in before) or (after and after[0] in _PRICE_AFTER)
            or after[:2] in (["ka", "rate"], ["ka", "bhav"])):
        return ("price", None, True)
    # No marker words: use the size of the number ("DAP 200 bag 1350" -> 1350 is a price).
    if _plausible_price(product, value):
        return ("price", None, False)
    return ("qty", None, False)


def numbers_for(text, product):
    """
    Read the numbers in a short reply when the product is already known from the
    conversation: "galat, 250 bori hai" -> qty 250; "nahi rate 1340" -> price 1340.
    Returns {"price": [Rs per bag, ...], "qty": [bags, ...], "all": [every number]}.
    """
    toks = _tokens(normalise(text))
    out = {"price": [], "qty": [], "all": []}
    for i, (tok, _) in enumerate(toks):
        if _is_number(tok):
            out["all"].append(float(tok))
            kind, unit, _ = _classify_number(toks, i, product, "new_listing")
            if kind == "price":
                out["price"].append(to_price_per_bag(product, float(tok), unit))
            elif kind == "qty":
                out["qty"].append(float(tok))
            elif kind == "qty_kg":
                out["qty"].append(float(tok) / PRODUCTS[product]["bag_kg"])
    return out


def _detect_intent(norm, has_product, has_numbers, first_word):
    if not has_product and (first_word in YES_WORDS or norm in YES_WORDS):
        return "confirm_yes"
    if not has_product and (first_word in NO_WORDS or norm in NO_WORDS):
        return "confirm_no"
    for intent in ("remove", "buy", "update"):
        if _has_phrase(norm, INTENT_KEYWORDS[intent]):
            return intent
    if not has_numbers and _has_phrase(norm, INTENT_KEYWORDS["price_check"]):
        return "price_check"
    if has_product and has_numbers:
        return "new_listing"
    return "other"


def parse(text, sender):
    norm = normalise(text)
    toks = _tokens(norm)
    products = find_products(norm)                       # [(name, start, end)] in order
    numbers = [i for i, (tok, _) in enumerate(toks) if _is_number(tok)]
    first_word = toks[0][0] if toks else ""
    intent = _detect_intent(norm, bool(products), bool(numbers), first_word)
    uncertain = []

    items = []
    if intent == "remove" and any(t in _QUESTION for t, _ in toks):
        # "vendor a ka dap khatam ho gya kya?" sounds like a question, not "remove my listing"
        uncertain.append("remove phrased as a question")
    if intent == "confirm_no" and numbers:                # "nahi rate 1340 hai" / "galat, 250 bori hai"
        correction = {"product": None, "price": None, "qty": None}
        for i in numbers:                                 # same rules as any number, product unknown
            kind, _, _ = _classify_number(toks, i, None, "new_listing")
            field = "price" if kind == "price" else "qty" if kind == "qty" else None
            if field and correction[field] is None:
                correction[field] = float(toks[i][0]) if field == "price" else int(float(toks[i][0]))
        items = [correction]
    elif intent in ("confirm_yes", "confirm_no", "other"):
        items = []
    elif not products:                                    # e.g. "potash ka rate" -> product unknown
        items = [{"product": None, "price": None, "qty": None}]
        uncertain.append("no known product")
    else:
        found = {name: {"price": [], "qty": [], "guessed": False} for name, _, _ in products}
        if intent not in ("remove", "price_check"):
            for i in numbers:
                pos = toks[i][1]
                # number belongs to the nearest product before it (or the first product)
                owner = products[0][0]
                for name, start, _ in products:
                    if start <= pos:
                        owner = name
                kind, unit, sure = _classify_number(toks, i, owner, intent)
                value = float(toks[i][0])
                if kind == "price":
                    found[owner]["price"].append((value, unit))
                elif kind == "qty":
                    found[owner]["qty"].append(value)
                elif kind == "qty_kg":                     # 4000 kg of DAP -> 80 bags
                    found[owner]["qty"].append(value / PRODUCTS[owner]["bag_kg"])
                if not sure:
                    found[owner]["guessed"] = True

        # one quantity for several products: "150 bag each", "dono ka 80 bag"
        all_qty = [q for f in found.values() for q in f["qty"]]
        if len(products) > 1 and len(all_qty) == 1 and _has_phrase(norm, _SHARED_QTY):
            for f in found.values():
                f["qty"] = all_qty[:]

        for name, _, _ in products:
            f = found[name]
            if len(f["price"]) > 1 or len(f["qty"]) > 1:
                uncertain.append(f"{name}: more than one price or quantity")
            price = to_price_per_bag(name, *f["price"][0]) if f["price"] else None
            qty = f["qty"][0] if f["qty"] else None
            if qty is not None and qty != int(qty):
                uncertain.append(f"{name}: quantity is not a whole number")
            if f["guessed"] and qty is not None and _plausible_price(name, qty):
                # a number was placed only by its size, and the quantity could also be a price
                # (urea: 270 and 300 both fit) -> they might be swapped
                uncertain.append(f"{name}: price and quantity could be swapped")
            items.append({"product": name, "price": price,
                          "qty": int(qty) if qty is not None else None})

    vendor = None
    if intent in LISTING_INTENTS:
        shop = _SHOP_RE.search(text)
        vendor = shop.group(1) if shop else sender

    locations = find_locations(norm)
    result = {
        "intent": intent,
        "vendor": vendor,
        "location": locations[0][0] if locations else None,
        "items": items,
        "lang": detect_language(text),
        "uncertain": uncertain,
    }
    if intent == "other":
        uncertain.append("could not tell what the person wants")
    return result
