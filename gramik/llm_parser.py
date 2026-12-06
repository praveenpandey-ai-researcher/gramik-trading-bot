"""
LLM parser (Gemini). Handles the messages the rules are unsure about.

Design choices:
  - The LLM gets the normalised text too (number words already turned into digits).
  - The LLM copies the price exactly as written plus its unit; code converts per-kg
    to per-bag. LLMs are unreliable at arithmetic, code is not.
  - The reply is forced into a fixed JSON schema (Gemini structured output), so it
    can always be read by code. Products and districts are limited to the catalogue.
  - Every reply is cached on disk, so re-running the evaluation costs nothing and
    gives the same numbers.
"""

import hashlib
import json
import os
import threading
import time
from datetime import date
from typing import Literal, Optional, get_args

from pydantic import BaseModel

from gramik import config
from gramik.catalogue import LOCATIONS, PRODUCTS

PROMPT_VERSION = "v3"   # bump when the prompt changes, so old cached answers are not reused
# v2: remove = sender's OWN stock only; quantity unit (kg); one null item when no product is named
# v3: dropped the "null item" line (Gemini over-applied it and lost named products on removals;
#     code now adds the empty item itself); asking the rate of a product we don't trade = price_check

Intent = Literal["new_listing", "update", "remove", "buy", "price_check",
                 "confirm_yes", "confirm_no", "other"]
# Written out (not built from the catalogue) so type checkers can read them; the asserts keep them in sync.
Product = Literal["DAP", "UREA"]
District = Literal["Lucknow", "Barabanki", "Sitapur", "Unnao", "Raebareli", "Hardoi", "Kanpur", "Ayodhya"]
assert set(get_args(Product)) == set(PRODUCTS), "update Product to match the catalogue"
assert set(get_args(District)) == set(LOCATIONS), "update District to match the catalogue"


class Item(BaseModel):
    product: Optional[Product]
    price: Optional[float]
    price_unit: Optional[Literal["bag", "kg"]]
    qty: Optional[float]
    qty_unit: Optional[Literal["bag", "kg"]]


class Extraction(BaseModel):
    intent: Intent
    vendor_in_text: Optional[str]
    location: Optional[District]
    items: list[Item]


SYSTEM_PROMPT = f"""You read WhatsApp messages sent to a fertiliser trading bot used by retailers
and distributors in Uttar Pradesh, India. Messages are in Hindi, Hinglish or English, often
with typos and no punctuation. Return JSON only.

Products: DAP (50 kg bag), UREA (45 kg bag). Any other product -> product null.
Districts: {", ".join(LOCATIONS)}. Map spellings and typos to these exact names
(lko/lakhnau = Lucknow, faizabad = Ayodhya). Any other place -> null.

intent:
- new_listing: a vendor offers stock and/or a price.
- update: a vendor explicitly changes an earlier listing ("ab", "kar do", "change",
  "update", "badh gaya", "sirf ... bacha").
- remove: the SENDER's own stock is finished or the sender wants their own listing taken down
  ("khatam", "hata do", "sold out", "band karo"). A question about ANOTHER vendor's stock
  ("vendor a ka dap khatam hua kya?") is not remove: it is other.
- buy: someone wants to buy a quantity ("chahiye", "lena hai", "need").
- price_check: asks for the rate without giving a quantity to buy (also for a product we
  don't trade, e.g. "potash ka rate?" -> price_check with product null).
- confirm_yes / confirm_no: a short yes/no reply ("haan", "ok", thumbs-up / "nahi", "galat").
  If a "no" carries a corrected value, put it in items with product null.
- other: anything else.

items: one per product, in the order they appear.
- price: the number exactly as written. Do NOT convert. price_unit = "kg" if the price is
  per kg (kg, kilo, /kg), "bag" if per bag, null if not stated.
- qty: the quantity exactly as written (stock for a vendor, wanted for a buyer). Do NOT convert.
  qty_unit = "kg" if the quantity is in kg ("qty 4000kg"), "bag" if in bags, null if not stated.
- "45kg" / "50 kg" right after the product name is the bag size, not a price or quantity.
- If one quantity is given for several products ("each", "dono", "100-100"), give it to each.
- For buy, price_check and remove, price is null unless a price is clearly stated.
vendor_in_text: the shop name if the message names one ("Shukla Agro Agency ki taraf se"), else null.
Use null for anything the message does not say. Never guess."""

EXAMPLES = [
    ("Gupta ji ke yahan urea 272 me 180 bori milega, Unnao",
     {"intent": "new_listing", "vendor_in_text": None, "location": "Unnao",
      "items": [{"product": "UREA", "price": 272, "price_unit": None, "qty": 180, "qty_unit": "bag"}]}),
    ("DAP 26 rupay kilo, 300 katta. hardoi",
     {"intent": "new_listing", "vendor_in_text": None, "location": "Hardoi",
      "items": [{"product": "DAP", "price": 26, "price_unit": "kg", "qty": 300, "qty_unit": "bag"}]}),
    ("DAP aur urea dono ka rate batao kanpur",
     {"intent": "price_check", "vendor_in_text": None, "location": "Kanpur",
      "items": [{"product": "DAP", "price": None, "price_unit": None, "qty": None, "qty_unit": None},
                {"product": "UREA", "price": None, "price_unit": None, "qty": None, "qty_unit": None}]}),
    ("theek hai bhai",
     {"intent": "confirm_yes", "vendor_in_text": None, "location": None, "items": []}),
]


def _build_prompt(text, normalised, sender):
    shots = "\n\n".join(f"Message: {msg}\nJSON: {json.dumps(out, ensure_ascii=False)}"
                        for msg, out in EXAMPLES)
    return (f"Examples:\n\n{shots}\n\n---\nSender: {sender}\nMessage: {text}\n"
            f"Same message, cleaned (number words turned into digits): {normalised}\nJSON:")


# ---------------------------------------------------------------------------
# Cache + usage stats
# ---------------------------------------------------------------------------
STATS = {"calls": 0, "cache_hits": 0, "input_tokens": 0, "output_tokens": 0, "seconds": 0.0}
_cache = None
_lock = threading.Lock()                 # the hosted app serves many visitors from one process
_today = {"date": None, "calls": 0}      # Gemini calls made today (for LLM_DAILY_LIMIT)


def _load_cache():
    global _cache
    if _cache is None:
        path = config.LLM_CACHE_FILE
        try:
            _cache = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        except ValueError:               # a damaged file must never stop the bot
            _cache = {}
    return _cache


def _save_cache():
    """Write to a temp file, then swap it in: a reader never sees a half-written file."""
    with _lock:
        path = config.LLM_CACHE_FILE
        path.parent.mkdir(exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(_cache, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, path)


def calls_today():
    return _today["calls"] if _today["date"] == date.today() else 0


def _count_call():
    """Enforce LLM_DAILY_LIMIT: past it, raise, and the hybrid parser falls back to rules."""
    with _lock:
        if _today["date"] != date.today():
            _today.update(date=date.today(), calls=0)
        if config.LLM_DAILY_LIMIT is not None and _today["calls"] >= config.LLM_DAILY_LIMIT:
            raise RuntimeError("daily Gemini call limit reached")
        _today["calls"] += 1


_client = None


def _call_gemini(prompt):
    global _client
    from google import genai
    from google.genai import types

    if not config.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not set (put it in .env)")
    _count_call()
    if _client is None:
        _client = genai.Client(api_key=config.GEMINI_API_KEY)

    cfg = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        response_mime_type="application/json",
        response_schema=Extraction,
        temperature=0,
        thinking_config=types.ThinkingConfig(thinking_level="minimal"),
    )
    delay, retries = 5, config.LLM_RETRIES
    for attempt in range(retries + 1):
        try:
            start = time.time()
            r = _client.models.generate_content(model=config.GEMINI_MODEL, contents=prompt, config=cfg)
            u = r.usage_metadata
            return {"text": r.text,
                    "input_tokens": u.prompt_token_count or 0,
                    "output_tokens": (u.candidates_token_count or 0) + (u.thoughts_token_count or 0),
                    "seconds": round(time.time() - start, 2)}
        except Exception as e:  # rate limit / temporary outage -> wait and retry
            msg = str(e)
            if attempt < retries and any(code in msg for code in ("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE")):
                time.sleep(delay)
                delay *= 2
                continue
            raise


def extract(text, normalised, sender):
    """Returns an Extraction (raw LLM view: price as written, vendor_in_text)."""
    prompt = _build_prompt(text, normalised, sender)
    key = hashlib.sha256(f"{config.GEMINI_MODEL}|{PROMPT_VERSION}|{prompt}".encode()).hexdigest()
    cache = _load_cache()
    if key in cache:
        STATS["cache_hits"] += 1
        hit = cache[key]
    else:
        hit = _call_gemini(prompt)
        cache[key] = hit
        _save_cache()
        STATS["calls"] += 1
        STATS["seconds"] += hit["seconds"]
    STATS["input_tokens"] += hit["input_tokens"]
    STATS["output_tokens"] += hit["output_tokens"]
    return Extraction.model_validate_json(hit["text"])
