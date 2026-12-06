"""
Sanity-check the labelled test set: valid fields, known products/locations,
unique ids. Prints a summary of what the set covers.

Run:  python -m eval.check_test_set
"""

import json
import sys
from collections import Counter
from pathlib import Path

from gramik.catalogue import LOCATIONS, PRODUCTS

DATA = Path(__file__).resolve().parent.parent / "data"
SETS = {"dev": DATA / "test_messages.json", "heldout": DATA / "heldout_messages.json",
        "mine": DATA / "my_messages.json"}

INTENTS = {"new_listing", "update", "remove", "buy", "price_check", "confirm_yes", "confirm_no", "other"}
LANGS = {"en", "hinglish", "hi"}
LISTING_INTENTS = {"new_listing", "update", "remove"}


def check(messages):
    errors = []
    ids = [m["id"] for m in messages]
    if len(ids) != len(set(ids)):
        errors.append("duplicate ids")

    for m in messages:
        where = f"id {m['id']}"
        for key in ("category", "lang", "sender", "text", "intent", "vendor", "location", "items"):
            if key not in m:
                errors.append(f"{where}: missing '{key}'")
        if m["intent"] not in INTENTS:
            errors.append(f"{where}: unknown intent {m['intent']!r}")
        if m["lang"] not in LANGS:
            errors.append(f"{where}: unknown lang {m['lang']!r}")
        if m["location"] is not None and m["location"] not in LOCATIONS:
            errors.append(f"{where}: unknown location {m['location']!r}")
        if m["intent"] in LISTING_INTENTS and not m["vendor"]:
            errors.append(f"{where}: listing intent needs a vendor")
        if m["intent"] not in LISTING_INTENTS and m["vendor"] is not None:
            errors.append(f"{where}: only listing intents have a vendor")
        for item in m["items"]:
            if set(item) != {"product", "price", "qty"}:
                errors.append(f"{where}: item keys must be product/price/qty")
            if item["product"] is not None and item["product"] not in PRODUCTS:
                errors.append(f"{where}: unknown product {item['product']!r}")
            if item["qty"] is not None and (not isinstance(item["qty"], int) or item["qty"] <= 0):
                errors.append(f"{where}: qty must be a positive whole number of bags")
            if item["price"] is not None and item["price"] <= 0:
                errors.append(f"{where}: price must be positive")
    return errors


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    failed = 0
    for name, path in SETS.items():
        print(f"===== {name}: {path.name} =====")
        failed += summarise(json.loads(path.read_text(encoding="utf-8")))
        print()
    return 1 if failed else 0


def summarise(messages):
    errors = check(messages)
    print(f"{len(messages)} messages, {sum(len(m['items']) for m in messages)} items\n")
    for field in ("category", "intent", "lang"):
        counts = Counter(m[field] for m in messages)
        print(f"by {field}: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    products = Counter(i["product"] for m in messages for i in m["items"])
    print("by product: " + ", ".join(f"{k}={v}" for k, v in products.items()))

    if errors:
        print("\nERRORS:")
        for e in errors:
            print("  " + e)
        return 1
    print("\nAll labels valid.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
