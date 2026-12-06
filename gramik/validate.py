"""
Sanity checks on a parsed message, whichever parser produced it.

Returns a list of issue codes. The hybrid parser uses them to decide whether
to trust the rules; the chat bot (Part 4) uses them to ask a follow-up question
instead of guessing.
"""

from gramik.catalogue import is_price_plausible

# Issues that mean "the parse is probably wrong or incomplete".
# missing_location is only informational: the bot can fall back to the vendor's district.
BLOCKING = ("unknown_product", "price_out_of_range", "missing_price", "missing_qty",
            "nothing_to_update")


def validate(result):
    issues = []
    intent = result["intent"]
    for item in result["items"]:
        product = item["product"]
        if intent in ("new_listing", "update", "remove", "buy", "price_check") and product is None:
            issues.append("unknown_product")
            continue
        if product and item["price"] is not None and not is_price_plausible(product, item["price"]):
            issues.append(f"price_out_of_range:{product}")
        if intent == "new_listing":
            if item["price"] is None:
                issues.append(f"missing_price:{product}")
            if item["qty"] is None:
                issues.append(f"missing_qty:{product}")
        if intent == "buy" and item["qty"] is None:
            issues.append(f"missing_qty:{product}")
        if intent == "update" and item["price"] is None and item["qty"] is None:
            issues.append(f"nothing_to_update:{product}")
        if item["qty"] is not None and item["qty"] <= 0:
            issues.append(f"missing_qty:{product}")
    if intent in ("new_listing", "buy") and result["location"] is None:
        issues.append("missing_location")
    return issues


def is_blocking(issues):
    return any(issue.startswith(BLOCKING) for issue in issues)
