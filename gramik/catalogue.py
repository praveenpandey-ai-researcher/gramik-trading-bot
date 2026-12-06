"""
Catalogue: everything the bot "knows" before it reads a single message.

Plain data plus a few lookup helpers. No AI here.
  - PRODUCTS   : what can be traded, bag size, plausible price range, aliases
  - LOCATIONS  : districts the bot serves, aliases, rough coordinates
  - word lists : unit words, price words, intent keywords, yes/no words

All prices, ranges and coordinates are made-up / approximate (assignment ground rule).
Run `python -m gramik.catalogue` to run the self-test.
"""

import math
import re
from difflib import get_close_matches

# ---------------------------------------------------------------------------
# Products
# ---------------------------------------------------------------------------
# price_range_bag: plausible Rs per bag. Used to (a) guess per-kg vs per-bag
# when the unit is missing and (b) flag typos / fake rates later.
PRODUCTS = {
    "DAP": {
        "display": "DAP 50kg",
        "full_name": "Di-Ammonium Phosphate",
        "bag_kg": 50,
        "price_range_bag": (1100, 1700),
        "aliases": [
            "dap", "d.a.p", "d a p", "d.a.p.", "dep", "diap", "dyp", "daap", "dapp",
            "डीएपी", "डी ए पी", "डीएपि", "डाई", "डाई अमोनियम",
        ],
    },
    "UREA": {
        "display": "Urea 45kg",
        "full_name": "Urea",
        "bag_kg": 45,
        "price_range_bag": (220, 340),
        "aliases": [
            "urea", "uria", "urya", "yuria", "yuriya", "yurea", "uriya", "yuraiya", "urea.",
            "यूरिया", "यूरीया", "युरिया", "यूरिआ",
        ],
    },
}

# ---------------------------------------------------------------------------
# Locations (8 districts around Lucknow). lat/lon = approx. district HQ.
# ---------------------------------------------------------------------------
LOCATIONS = {
    "Lucknow":   {"lat": 26.85, "lon": 80.95,
                  "aliases": ["lucknow", "lko", "lakhnau", "lakhnow", "lucknaw", "luckhnow", "लखनऊ", "लखनउ"]},
    "Barabanki": {"lat": 26.93, "lon": 81.19,
                  "aliases": ["barabanki", "brabanki", "barabanky", "bara banki", "bbk", "बाराबंकी"]},
    "Sitapur":   {"lat": 27.57, "lon": 80.68,
                  "aliases": ["sitapur", "seetapur", "sitapr", "सीतापुर"]},
    "Unnao":     {"lat": 26.55, "lon": 80.49,
                  "aliases": ["unnao", "unao", "unnav", "उन्नाव"]},
    "Raebareli": {"lat": 26.23, "lon": 81.23,
                  "aliases": ["raebareli", "rae bareli", "raibareli", "rai bareli", "rae bareilly", "रायबरेली"]},
    "Hardoi":    {"lat": 27.40, "lon": 80.13,
                  "aliases": ["hardoi", "hardoy", "hardoee", "हरदोई"]},
    "Kanpur":    {"lat": 26.45, "lon": 80.33,
                  "aliases": ["kanpur", "knp", "cawnpore", "kanpoor", "कानपुर"]},
    "Ayodhya":   {"lat": 26.79, "lon": 82.20,
                  "aliases": ["ayodhya", "ayodhaya", "faizabad", "faizabaad", "अयोध्या", "फैजाबाद"]},
}

# ---------------------------------------------------------------------------
# Word lists (used by the parser; intent keywords drive the rules-only baseline)
# ---------------------------------------------------------------------------
BAG_WORDS = ["bag", "bags", "bori", "boriya", "boriyan", "bora", "katta", "katte",
             "बोरी", "बोरा", "बैग", "कट्टा","बोरिया"]
KG_WORDS = ["kg", "kgs", "kilo", "किलो"]
PRICE_WORDS = ["rs", "rs.", "₹", "rupay", "rupaye", "rupees", "rate", "bhav", "bhaw",
               "me", "mein", "mai", "रुपये", "रेट", "भाव", "में", "दाम"]

# Rules baseline checks intents in this order: remove -> buy -> update -> price_check.
# new_listing has no keywords: it is "a product plus numbers" when nothing above matched.
# price_check words only count when the message has no numbers ("DAP rate?" vs "DAP rate 1350").
INTENT_KEYWORDS = {
    "remove":      ["khatam", "khtm", "khatm", "hata do", "hatao", "sold out", "stock out",
                    "finish", "remove", "band karo", "nahi bacha", "खत्म", "ख़त्म", "हटा दो"],
    "buy":         ["chahiye", "chaiye", "chahie", "chahye", "chaahiye", "lena hai", "leni hai",
                    "need", "want", "required", "buy", "mangta", "चाहिए", "लेना है"],
    "update":      ["update", "ab", "badal", "change", "chnge", "badh", "ghat", "kam kar",
                    "kar do", "kr do", "naya rate", "new rate", "bacha", "अब", "बदल"],
    "price_check": ["rate", "bhav", "bhaw", "price", "kitna", "kitne", "kya chal",
                    "भाव", "रेट", "दाम"],
}

# Only checked when the bot is waiting for a "Sahi hai? Haan / Nahi" reply.
YES_WORDS = ["haan", "han", "ha", "haa", "hn", "ji", "ji haan", "yes", "y", "ok", "okay",
             "sahi", "sahi hai", "theek", "thik", "done", "confirm", "हाँ", "हां", "हा", "जी", "सही", "ठीक",
             "👍", "✅"]
NO_WORDS = ["nahi", "nahin", "nhi", "na", "no", "n", "galat", "cancel", "mat karo",
            "नहीं", "नही", "गलत", "👎", "❌"]

# Words that mark a reply as Hinglish (Roman-script Hindi) rather than English.
HINGLISH_WORDS = ["hai", "h", "me", "mein", "ka", "ki", "ke", "kya", "bhai", "bori", "katta",
                  "kar", "kr", "ab", "sirf", "bacha", "aur", "dono", "lena", "bhav", "khatam",
                  "hata", "rupay", "kilo", "hisab", "se", "liye", "jaldi", "batao", "raha", "rha",
                  "gaya", "ji", "haan", "ha", "nahi", "nhi", "chahiye", "chaiye", "aaj", "sahi",
                  "taraf", "band", "karo", "abhi", "baad", "maal", "sir", "namaste", "kal", "hamein"]

# Suffixes that mark a shop name inside a message ("Shukla Agro Agency ki taraf se").
SHOP_SUFFIXES = ["Kisan Seva Kendra", "Krishi Kendra", "Khad Bhandar", "Beej Bhandar", "Khad Store",
                 "Agro Agency", "Agri Inputs", "Fertilizers", "Traders", "Agency", "Agro", "Store"]

# ---------------------------------------------------------------------------
# Lookup helpers
# ---------------------------------------------------------------------------
# A match must not touch another letter (Latin or Devanagari) on either side,
# so "dap" matches in "dap1350" but not inside "dapper".
_LETTER = r"a-zऀ-ॿ"
FUZZY_CUTOFF = 0.85  # difflib similarity needed to accept a typo not in the alias list
                     # (0.8 wrongly matched "dapper" -> "dapp" -> DAP)
FUZZY_MIN_LEN = 4    # don't fuzzy-match short words (too many false hits)


def _build_alias_index(table):
    """alias -> canonical name, for exact lookups."""
    return {alias.lower(): name for name, info in table.items() for alias in info["aliases"]}


_PRODUCT_ALIASES = _build_alias_index(PRODUCTS)
_LOCATION_ALIASES = _build_alias_index(LOCATIONS)


def _lookup(word, alias_index):
    """Exact alias match first, then a fuzzy match for unlisted typos. None if unsure."""
    word = word.strip().lower()
    if not word:
        return None
    if word in alias_index:
        return alias_index[word]
    if len(word) >= FUZZY_MIN_LEN and re.fullmatch(r"[a-z ]+", word):
        latin_aliases = [a for a in alias_index if re.fullmatch(r"[a-z ]+", a)]
        close = get_close_matches(word, latin_aliases, n=1, cutoff=FUZZY_CUTOFF)
        if close:
            return alias_index[close[0]]
    return None


def normalise_product(word):
    """'yuria' -> 'UREA', 'D.A.P' -> 'DAP', 'potash' -> None."""
    return _lookup(word, _PRODUCT_ALIASES)


def normalise_location(word):
    """'lko' -> 'Lucknow', 'brabanki' -> 'Barabanki', 'delhi' -> None."""
    return _lookup(word, _LOCATION_ALIASES)


def _find_all(text, alias_index):
    """
    Find every catalogue item mentioned in free text.
    Returns [(canonical_name, start, end), ...] in order of appearance,
    each canonical name at most once. Positions let the parser pair
    products with the numbers next to them.
    """
    text = text.lower()
    found = []
    taken = []  # character spans already matched, so overlapping aliases count once

    def free(s, e):
        return all(e <= ts or s >= te for ts, te in taken)

    # 1) exact aliases, longest first ("rae bareli" before "bareli")
    for alias in sorted(alias_index, key=len, reverse=True):
        pattern = rf"(?<![{_LETTER}]){re.escape(alias)}(?![{_LETTER}])"
        for m in re.finditer(pattern, text):
            if free(m.start(), m.end()):
                found.append((alias_index[alias], m.start(), m.end()))
                taken.append((m.start(), m.end()))

    # 2) fuzzy fallback on remaining Latin words (typos nobody listed)
    for m in re.finditer(r"[a-z]+", text):
        if free(m.start(), m.end()):
            name = _lookup(m.group(), alias_index)
            if name:
                found.append((name, m.start(), m.end()))
                taken.append((m.start(), m.end()))

    found.sort(key=lambda x: x[1])
    seen, result = set(), []
    for name, s, e in found:
        if name not in seen:
            seen.add(name)
            result.append((name, s, e))
    return result


def find_products(text):
    """'DAP 1350 aur yuria 270' -> [('DAP', 0, 3), ('UREA', 14, 19)]"""
    return _find_all(text, _PRODUCT_ALIASES)


def find_locations(text):
    """'urea 250 bag chahiye lko' -> [('Lucknow', 21, 24)]"""
    return _find_all(text, _LOCATION_ALIASES)


# ---------------------------------------------------------------------------
# Price helpers
# ---------------------------------------------------------------------------
def guess_price_unit(product, price):
    """
    When the vendor didn't say 'kg' or 'bag', decide from the size of the number.
    DAP 1350 -> 'bag' (in bag range).  DAP 27 -> 'kg' (27 x 50 = 1350 is in bag range).
    If neither fits, assume 'bag' and let the validator flag the odd price.
    """
    low, high = PRODUCTS[product]["price_range_bag"]
    if low <= price <= high:
        return "bag"
    if low <= price * PRODUCTS[product]["bag_kg"] <= high:
        return "kg"
    return "bag"


def to_price_per_bag(product, price, unit=None):
    """Store every price as Rs per bag. unit: 'bag', 'kg' or None (guess)."""
    unit = unit or guess_price_unit(product, price)
    if unit == "kg":
        return round(float(price) * PRODUCTS[product]["bag_kg"], 2)
    return round(float(price), 2)


def is_price_plausible(product, price_per_bag):
    """Catches typos like 135 for 1350. Cluster-level outlier checks live in the rate board."""
    low, high = PRODUCTS[product]["price_range_bag"]
    return low <= price_per_bag <= high


def distance_km(loc_a, loc_b):
    """Straight-line (haversine) distance between two district HQs."""
    a, b = LOCATIONS[loc_a], LOCATIONS[loc_b]
    lat1, lon1, lat2, lon2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return round(2 * 6371 * math.asin(math.sqrt(h)), 1)


# ---------------------------------------------------------------------------
# Self-test:  python -m gramik.catalogue
# ---------------------------------------------------------------------------
def _self_test():
    names = lambda hits: [h[0] for h in hits]  # noqa: E731
    cases = [
        # products: aliases, typos, Hindi, unknowns
        ("product 'dap'",        normalise_product("dap"),     "DAP"),
        ("product 'D.A.P'",      normalise_product("D.A.P"),   "DAP"),
        ("product 'dep'",        normalise_product("dep"),     "DAP"),
        ("product 'डीएपी'",       normalise_product("डीएपी"),    "DAP"),
        ("product 'yuria'",      normalise_product("yuria"),   "UREA"),
        ("product 'yuriyaa'",    normalise_product("yuriyaa"), "UREA"),   # fuzzy
        ("product 'यूरिया'",      normalise_product("यूरिया"),   "UREA"),
        ("product 'bag'",        normalise_product("bag"),     None),
        ("product 'potash'",     normalise_product("potash"),  None),
        # locations
        ("location 'lko'",       normalise_location("lko"),        "Lucknow"),
        ("location 'lakhnau'",   normalise_location("lakhnau"),    "Lucknow"),
        ("location 'लखनऊ'",       normalise_location("लखनऊ"),        "Lucknow"),
        ("location 'barabnki'",  normalise_location("barabnki"),   "Barabanki"),  # fuzzy
        ("location 'rae bareli'", normalise_location("rae bareli"), "Raebareli"),
        ("location 'faizabad'",  normalise_location("faizabad"),   "Ayodhya"),
        ("location 'delhi'",     normalise_location("delhi"),      None),
        # finding items inside full messages
        ("two products",  names(find_products("DAP 1350 aur yuria 270, 100 bag each")), ["DAP", "UREA"]),
        ("no space",      names(find_products("dap1350 me 200 bag")),                   ["DAP"]),
        ("not in word",   names(find_products("dapper")),                               []),
        ("hindi message", names(find_products("यूरिया 265 में 150 बोरी है")),              ["UREA"]),
        ("buyer loc",     names(find_locations("urea 250 bag chahiye Lucknow")),        ["Lucknow"]),
        ("typo loc",      names(find_locations("DAP 1350, seetapur se")),               ["Sitapur"]),
        # price conversion
        ("DAP 27/kg",        to_price_per_bag("DAP", 27, "kg"),   1350.0),
        ("DAP 1350/bag",     to_price_per_bag("DAP", 1350, "bag"), 1350.0),
        ("DAP 27 no unit",   to_price_per_bag("DAP", 27),         1350.0),
        ("Urea 6 no unit",   to_price_per_bag("UREA", 6),         270.0),
        ("Urea 265 no unit", to_price_per_bag("UREA", 265),       265.0),
        ("Urea 6.2/kg",      to_price_per_bag("UREA", 6.2, "kg"), 279.0),
        ("DAP 135 flagged",  is_price_plausible("DAP", 135),      False),
        ("DAP 1350 ok",      is_price_plausible("DAP", 1350),     True),
        # distance
        ("Lko-Barabanki ~25km", 20 <= distance_km("Lucknow", "Barabanki") <= 30, True),
    ]
    failed = 0
    for label, got, want in cases:
        ok = got == want
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {label:<22} got={got!r}" + ("" if ok else f"  want={want!r}"))
    print(f"\n{len(cases) - failed}/{len(cases)} passed")
    return failed == 0


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles + Devanagari
    sys.exit(0 if _self_test() else 1)
