"""
The message parser the bot uses. Three modes, so they can be compared:

  rules   normalise -> rules                                  (free, instant)
  llm     normalise -> Gemini -> code clean-up                (every message costs a call)
  hybrid  normalise -> rules; if the rules are unsure or the result fails validation,
          ask Gemini instead. If Gemini fails (no key, no network), keep the rules answer.

Every result: {"intent", "vendor", "location", "items": [{"product", "price", "qty"}],
               "lang", "source", "issues"}
Prices are always Rs per bag; qty is always bags.
"""

from gramik import llm_parser
from gramik.catalogue import PRODUCTS, to_price_per_bag
from gramik.normalise import normalise
from gramik.rules_parser import LISTING_INTENTS, detect_language
from gramik.rules_parser import parse as rules_parse
from gramik.validate import is_blocking, validate


def _from_llm(text, sender):
    ex = llm_parser.extract(text, normalise(text), sender)
    items = []
    for it in ex.items:
        price = it.price
        if price is not None and it.product:
            price = to_price_per_bag(it.product, price, it.price_unit)   # code does the maths
        elif price is not None:
            price = float(price)
        qty = it.qty
        if qty is not None and it.qty_unit == "kg" and it.product:
            qty = qty / PRODUCTS[it.product]["bag_kg"]                  # 4000 kg DAP -> 80 bags
        qty = int(round(qty)) if qty is not None else None
        if ex.intent in ("buy", "remove", "price_check"):    # these never carry a vendor price
            price = None
        if ex.intent in ("remove", "price_check"):
            qty = None
        items.append({"product": it.product, "price": price, "qty": qty})
    if ex.intent in ("confirm_yes", "other"):
        items = []
    elif ex.intent in ("remove", "buy", "price_check") and not items:
        items = [{"product": None, "price": None, "qty": None}]          # same shape as the rules parser
    vendor = (ex.vendor_in_text or sender) if ex.intent in LISTING_INTENTS else None
    return {"intent": ex.intent, "vendor": vendor, "location": ex.location, "items": items,
            "lang": detect_language(text)}


def parse(text, sender, mode="hybrid"):
    if mode == "rules":
        result = rules_parse(text, sender)
        result["source"] = "rules"
    elif mode == "llm":
        result = _from_llm(text, sender)
        result["source"] = "llm"
    else:
        result = rules_parse(text, sender)
        result["source"] = "rules"
        if result["uncertain"] or is_blocking(validate(result)):
            try:
                result = _from_llm(text, sender)
                result["source"] = "llm"
            except Exception as e:                      # keep working without the LLM
                result["source"] = f"rules (llm failed: {type(e).__name__})"
    result.pop("uncertain", None)
    result["issues"] = validate(result)
    return result
