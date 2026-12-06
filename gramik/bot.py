"""
The trading bot: reads a message, acts on the rate board, replies.

    vendor:  "DAP 1350 me 200 bag hai"  -> read-back "DAP 50kg, ₹1350, 200 bag, Barabanki. Sahi hai?"
             "haan"                     -> listing goes live
    buyer:   "250 bag DAP chahiye"      -> top 3 options, or a split order
             "1" / "haan"               -> deal confirmed to the buyer AND every vendor in it

The bot remembers, per person, what it is waiting for (a yes/no, a missing number,
an option number). A new full request always replaces whatever was pending.

Notes:
  - Listings are always posted under the SENDER's registered name. A shop name inside the
    text is not trusted (anyone could type "Shukla Agro Agency ki taraf se").
  - Buyers don't see vendor names until the deal is confirmed (SHOW_VENDOR_NAME_BEFORE_DEAL):
    choice by price and distance only, and no going around the platform.
  - Replies follow the language of the person's last message. A message with no words
    ("1", "👍") keeps the previous language.
"""

import re
from collections import defaultdict

from gramik.board import BoardError, RateBoard
from gramik.catalogue import find_locations, to_price_per_bag
from gramik.clusters import cluster_of
from gramik.demo import DEMO_USERS
from gramik.matching import find_matches, nearest_other_cluster, price_summary
from gramik.normalise import normalise
from gramik.parser import parse
from gramik.replies import (bag_kg, bag_word, district_name, inr, km_word, product_name, rs, say)
from gramik.rules_parser import numbers_for

SHOW_VENDOR_NAME_BEFORE_DEAL = False
REQUEST_INTENTS = {"new_listing", "update", "remove", "buy", "price_check"}
_HAS_WORD = re.compile(r"[a-zA-Zऀ-ॿ]")


class TradingBot:
    def __init__(self, board=None, users=None, parser_mode="hybrid"):
        self.board = board or RateBoard()
        self.users = dict(DEMO_USERS if users is None else users)   # name -> registered district
        self.parser_mode = parser_mode
        self.pending = {}                    # user -> what the bot is waiting for
        self.lang = {}                       # user -> language of their last message
        self.inbox = defaultdict(list)       # user -> [{"from": "user"|"bot", "text", "parsed"}]

    # ------------------------------------------------------------------ entry point
    def handle(self, user, text):
        """Process one incoming message. Returns the bot's replies to this user.
        Messages to other people (deal notices to vendors) go into their inbox."""
        text = text.strip()
        parsed = parse(text, user, mode=self.parser_mode)
        if _HAS_WORD.search(text) or user not in self.lang:
            self.lang[user] = parsed["lang"]
        lang = self.lang[user]
        self.inbox[user].append({"from": "user", "text": text, "parsed": parsed})
        replies = self._route(user, text, parsed, lang)
        for r in replies:
            self._send(user, r)
        return replies

    def _send(self, user, text):
        self.inbox[user].append({"from": "bot", "text": text, "parsed": None})

    # ------------------------------------------------------------------ routing
    def _route(self, user, text, p, lang):
        products = [i for i in p["items"] if i["product"]]
        is_new_request = p["intent"] in REQUEST_INTENTS and products
        pending = self.pending.get(user)
        if pending and pending["type"] == "confirm_listing" and is_new_request \
                and self._repeats(pending["items"], p, products):
            # "DAP 1350 ✅ confirm Barabanki 200bag" while we wait for yes/no = the same details again -> yes
            self.pending.pop(user)
            return self._apply_listings(user, pending["items"], lang)
        if pending and is_new_request and pending["type"] == "missing" and len(products) == 1 \
                and products[0]["product"] == pending["current"]["product"]:
            # answer to our question that repeats the product ("Kitne bag?" -> "DAP 200 bag"): merge it
            item = pending["current"]
            for field in ("price", "qty"):
                if products[0][field] is not None and field in pending["fields"]:
                    item[field] = products[0][field]
            if p["location"] and "district" in pending["fields"]:
                item["district"] = p["location"]
            return self._next_missing_or_readback(user, pending, lang)
        if pending and not is_new_request:
            return self._continue(user, text, p, lang, pending)
        self.pending.pop(user, None)

        intent = p["intent"]
        if intent in ("confirm_yes", "confirm_no"):
            return [say("nothing_pending", lang)]
        if intent == "other":
            return [say("help", lang)]
        if not products and intent == "remove":           # "meri listing hata do": all of them
            return self._remove(user, [], lang)
        if not products:
            return [say("only_products", lang)]
        if intent in ("new_listing", "update"):
            return self._sell(user, p, products, lang)
        if intent == "remove":
            return self._remove(user, products, lang)
        if intent == "buy":
            return self._buy(user, p, products, lang)
        return self._price_check(user, p, products, lang)

    def _continue(self, user, text, p, lang, pending):
        """The message answers something the bot asked."""
        kind = pending["type"]
        if kind == "confirm_listing":
            if p["intent"] == "confirm_yes":
                self.pending.pop(user)
                return self._apply_listings(user, pending["items"], lang)
            # "nahi, rate 1340 hai" or just "1340": a correction to a single listing
            if len(pending["items"]) == 1:
                item = pending["items"][0]
                nums = numbers_for(text, item["product"])
                if nums["price"] or nums["qty"]:
                    if nums["price"]:
                        item["price"] = nums["price"][0]
                    if nums["qty"]:
                        item["qty"] = int(nums["qty"][0])
                    return [self._readback(user, pending["items"], lang)]
            if p["intent"] == "confirm_no":
                self.pending.pop(user)
                return [say("cancelled", lang)]
            return [say("confirm_q", lang)]

        if kind == "confirm_remove":
            if p["intent"] == "confirm_yes":
                self.pending.pop(user)
                for product in pending["products"]:
                    self.board.remove_listing(user, product)
                return ["\n".join(say("removed", lang, product=product_name(pr, lang))
                                  for pr in pending["products"])]
            if p["intent"] == "confirm_no":
                self.pending.pop(user)
                return [say("kept", lang)]
            return [pending["question"]]

        if kind == "missing":
            if p["intent"] == "confirm_no":
                self.pending.pop(user)
                return [say("cancelled", lang)]
            return self._fill_missing(user, text, lang, pending)

        if kind == "choose":
            m = re.match(r"\s*(\d+)\b", normalise(text))
            n = int(m.group(1)) if m else None
            if n is None and p["intent"] == "confirm_yes" and len(pending["choices"]) == 1:
                n = 1
            if n is not None and 1 <= n <= len(pending["choices"]):
                self.pending.pop(user)
                return self._deal(user, pending["choices"][n - 1], pending, lang)
            if p["intent"] == "confirm_no":
                self.pending.pop(user)
                return [say("cancelled", lang)]
            return [say("pick", lang)]

        if kind == "confirm_order":
            if p["intent"] == "confirm_yes":
                self.pending.pop(user)
                return self._deal(user, pending["parts"], pending, lang)
            if p["intent"] == "confirm_no":
                self.pending.pop(user)
                return [say("cancelled", lang)]
            return [say("total_confirm", lang, total=inr(pending["total"]))]
        return [say("help", lang)]

    # ------------------------------------------------------------------ selling
    def _sell(self, user, p, products, lang):
        items = []
        for it in products:
            existing = self.board.get_listing(user, it["product"])
            district = p["location"] or (existing or {}).get("district") or self.users.get(user)
            if p["intent"] == "update" and existing:
                items.append({"action": "update", "product": it["product"], "district": existing["district"],
                              "price": it["price"] if it["price"] is not None else existing["price"],
                              "qty": it["qty"] if it["qty"] is not None else existing["stock"],
                              "existing": existing})
            else:   # new listing, or an "update" with nothing to update -> treat as a new listing
                items.append({"action": "post", "product": it["product"], "district": district,
                              "price": it["price"], "qty": it["qty"], "existing": existing})
        state = {"type": "missing", "for": "sell", "items": items}
        return self._next_missing_or_readback(user, state, lang)

    def _missing_fields(self, item, for_):
        need = ["qty"] if for_ == "buy" else ["price", "qty"]
        fields = [f for f in need if item.get(f) is None]
        if item.get("district") is None:
            fields.append("district")
        return fields

    def _ask(self, fields, for_, lang):
        if set(fields) >= {"price", "qty"}:
            return say("ask_price_qty", lang)
        if "price" in fields:
            return say("ask_price", lang)
        if "qty" in fields:
            return say("ask_qty_buy" if for_ == "buy" else "ask_qty_sell", lang)
        return say("ask_district", lang)

    def _next_missing_or_readback(self, user, state, lang):
        for item in state["items"]:
            fields = self._missing_fields(item, state["for"])
            if fields:
                state["fields"], state["current"] = fields, item
                self.pending[user] = state
                return [self._ask(fields, state["for"], lang)]
        if state["for"] == "buy":
            item = state["items"][0]
            return self._offer(user, item["product"], item["qty"], item["district"], lang)
        self.pending[user] = {"type": "confirm_listing", "items": state["items"]}
        return [self._readback(user, state["items"], lang)]

    def _fill_missing(self, user, text, lang, state):
        item, fields = state["current"], state["fields"]
        nums = numbers_for(text, item["product"])
        if fields == ["qty"] and nums["all"]:
            item["qty"] = int(nums["all"][0])                  # we asked for bags: the number is bags
        elif fields == ["price"] and nums["all"]:
            item["price"] = nums["price"][0] if nums["price"] else to_price_per_bag(item["product"], nums["all"][0])
        else:
            if "price" in fields and nums["price"]:
                item["price"] = nums["price"][0]
            if "qty" in fields and nums["qty"]:
                item["qty"] = int(nums["qty"][0])
        if "district" in fields:
            found = find_locations(normalise(text))
            if found:
                item["district"] = found[0][0]
        return self._next_missing_or_readback(user, state, lang)

    def _readback(self, user, items, lang):
        lines = []
        for it in items:
            line = (f"{product_name(it['product'], lang)} {bag_kg(it['product'], lang)}, ₹{rs(it['price'])}, "
                    f"{it['qty']} {bag_word(lang)}, {district_name(it['district'], lang)}")
            ex = it["existing"]
            if it["action"] == "update":
                line = f"{say('update_prefix', lang)} {line}"
            elif ex:
                line += " " + say("replaces", lang, price=rs(ex["price"]), qty=ex["stock"], bag=bag_word(lang))
            lines.append(line)

            cluster = cluster_of(it["district"])
            flag = self.board.check_price(cluster, it["product"], it["price"], exclude_vendor=user)
            peers = self.board.suggest_price(cluster, it["product"], exclude_vendor=user)
            if flag and peers and peers["vendors"] >= 2:
                lines.append(say("flag_median", lang, median=rs(peers["median"])))
            elif flag:
                lines.append(say("flag_range", lang, price=rs(it["price"]),
                                 product=product_name(it["product"], lang)))
            elif peers:                                         # bonus: what others are asking
                lines.append(say("area_rate", lang, low=rs(peers["low"]), high=rs(peers["high"]),
                                 median=rs(peers["median"])))
        lines.append(say("confirm_q", lang))
        return "\n".join(lines)

    def _apply_listings(self, user, items, lang):
        replies = []
        for it in items:
            try:
                if it["action"] == "update":
                    self.board.update_listing(user, it["product"], price=it["price"], stock=it["qty"])
                    key = "updated"
                else:
                    self.board.post_listing(user, it["product"], it["district"], it["price"], it["qty"])
                    key = "live"
                replies.append(say(key, lang, cluster=district_name(cluster_of(it["district"]), lang)))
            except BoardError as e:
                replies.append(f"⚠️ {e}")
        return ["\n".join(replies)]

    def _remove(self, user, products, lang):
        """Removal always asks first: a misread message must never delete a live listing."""
        lines, live = [], []
        if products:
            for it in products:
                if self.board.get_listing(user, it["product"]):
                    live.append(it["product"])
                else:
                    lines.append(say("no_listing", lang, product=product_name(it["product"], lang)))
            key = "remove_q"
        else:                                              # no product named -> all of theirs
            live = sorted({l["product"] for l in self.board.listings() if l["vendor"] == user})
            if not live:
                return [say("no_listings", lang)]
            key = "remove_all_q"
        if live:
            question = say(key, lang, what=" + ".join(product_name(pr, lang) for pr in live))
            self.pending[user] = {"type": "confirm_remove", "products": live, "question": question}
            lines.append(question)
        return ["\n".join(lines)]

    @staticmethod
    def _repeats(pending_items, p, products):
        """Does this message just repeat the listing we are waiting to confirm?"""
        if p["intent"] not in ("new_listing", "update"):
            return False
        pend = {it["product"]: it for it in pending_items}
        if {i["product"] for i in products} != set(pend):
            return False
        said_something = False
        for i in products:
            it = pend[i["product"]]
            if i["price"] is not None:
                if abs(i["price"] - it["price"]) > 0.5:
                    return False
                said_something = True
            if i["qty"] is not None:
                if i["qty"] != it["qty"]:
                    return False
                said_something = True
        if p["location"] and any(p["location"] != it["district"] for it in pending_items):
            return False
        return said_something

    # ------------------------------------------------------------------ buying
    def _buy(self, user, p, products, lang):
        replies = []
        if len(products) > 1:
            replies.append(say("one_product", lang, product=product_name(products[0]["product"], lang)))
        it = products[0]
        item = {"product": it["product"], "qty": it["qty"],
                "district": p["location"] or self.users.get(user)}
        state = {"type": "missing", "for": "buy", "items": [item]}
        return replies + self._next_missing_or_readback(user, state, lang)

    def _place(self, o, lang):
        place = f"{district_name(o['district'], lang)} ({o['distance_km']:.0f} {km_word(lang)})"
        return f"{o['vendor']}, {place}" if SHOW_VENDOR_NAME_BEFORE_DEAL else place

    def _offer(self, user, product, qty, district, lang):
        m = find_matches(self.board, product, qty, district, buyer=user)
        pname, dname = product_name(product, lang), district_name(district, lang)
        context = {"product": product, "qty": qty, "district": district}

        if m["status"] == "unknown_location":
            self.pending[user] = {"type": "missing", "for": "buy", "fields": ["district"],
                                  "items": [dict(context, district=None)]}
            self.pending[user]["current"] = self.pending[user]["items"][0]
            return [say("ask_district", lang)]

        if m["status"] == "ok":
            options = [o for o in m["options"] if o["can_fill"]]
            lines = [say("options_head", lang, product=pname, qty=qty, district=dname)]
            for n, o in enumerate(options, 1):
                lines.append(say("option_line", lang, n=n, price=rs(o["price"]), stock=o["stock"],
                                 place=self._place(o, lang)))
            lines.append(say("pick", lang))
            self.pending[user] = dict(context, type="choose",
                                      choices=[[(o["vendor"], qty, o["price"], o["district"])] for o in options])
            return ["\n".join(lines)]

        if m["status"] in ("split", "partial"):
            have = sum(part["qty"] for part in m["split"])
            if m["status"] == "split":
                lines = [say("split_head", lang, qty=qty)]
            else:
                lines = [say("partial_head", lang, have=have, district=dname)]
            for part in m["split"]:
                lines.append(say("split_line", lang, qty=part["qty"], price=rs(part["price"]),
                                 place=self._place(part, lang)))
            if m["status"] == "partial" and m["nearest"]:
                n = m["nearest"]
                lines.append(say("rest_nearest", lang, short=m["shortfall"],
                                 cluster=district_name(n["cluster"], lang),
                                 district=district_name(n["district"], lang), km=f"{n['distance_km']:.0f}",
                                 price=rs(n["best_price"])))
            total = sum(part["total"] for part in m["split"])
            lines.append(say("total_confirm", lang, total=inr(total)))
            self.pending[user] = dict(context, type="confirm_order", total=total,
                                      parts=[(p_["vendor"], p_["qty"], p_["price"], p_["district"])
                                             for p_ in m["split"]])
            return ["\n".join(lines)]

        # no_match
        if m["nearest"]:
            return [say("no_match", lang, product=pname, district=dname) + "\n" + self._nearest_line(m["nearest"], lang)]
        return [say("nowhere", lang, product=pname)]

    def _nearest_line(self, n, lang):
        return say("nearest", lang, cluster=district_name(n["cluster"], lang),
                   district=district_name(n["district"], lang), km=f"{n['distance_km']:.0f}",
                   vendors=n["vendors"], price=rs(n["best_price"]), stock=n["total_stock"])

    def _deal(self, user, parts, ctx, lang):
        """parts = [(vendor, qty, price_shown, vendor_district), ...]"""
        product = ctx["product"]
        try:
            deals = self.board.confirm_deal(user, [(vendor, product, qty) for vendor, qty, _, _ in parts])
        except BoardError as e:
            return [say("deal_failed", lang, reason=str(e))]

        lines = [say("deal_buyer", lang)]
        for d, (_, _, _, vendor_district) in zip(deals, parts):
            listing = self.board.get_listing(d["vendor"], product)       # None if sold out
            lines.append(say("deal_buyer_line", lang, vendor=d["vendor"],
                             district=district_name(vendor_district, lang), qty=d["qty"],
                             price=rs(d["price"]), total=inr(d["total"])))
            # tell the vendor, in the vendor's own language
            vlang = self.lang.get(d["vendor"], "hinglish")
            self._send(d["vendor"], say(
                "deal_vendor", vlang, buyer=user, district=district_name(ctx["district"], vlang),
                product=product_name(product, vlang), qty=d["qty"], price=rs(d["price"]),
                total=inr(d["total"]), left=listing["stock"] if listing else 0))
        lines.append(say("deal_total", lang, total=inr(sum(d["total"] for d in deals))))
        return ["\n".join(lines)]

    # ------------------------------------------------------------------ price check
    def _price_check(self, user, p, products, lang):
        district = p["location"] or self.users.get(user)
        if district is None:
            return [say("ask_district", lang)]
        lines = []
        for it in products:
            s = price_summary(self.board, it["product"], district)
            pname, dname = product_name(it["product"], lang), district_name(district, lang)
            if not s or s["vendors"] == 0:
                lines.append(say("price_none", lang, product=pname, district=dname))
                nearest = nearest_other_cluster(self.board, it["product"], district, cluster_of(district))
                if nearest:
                    lines.append(self._nearest_line(nearest, lang))
            else:
                best = s["cheapest"][0]
                lines.append(say("price_line", lang, product=pname, district=dname, low=rs(s["low"]),
                                 high=rs(s["high"]), vendors=s["vendors"], best=rs(best["price"]),
                                 place=self._place(best, lang)))
        return ["\n".join(lines)]
