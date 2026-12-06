"""
Matching: what the bot shows a buyer who asks for a product.

Ranking uses the LANDED PRICE: what a bag really costs once it reaches the buyer.
    landed price = vendor price + distance_km x TRANSPORT_RS_PER_BAG_KM
Order of options:
    1. vendors who can supply the FULL quantity first (one vendor, one pickup)
    2. cheapest landed price
    3. shortest distance
    4. earliest listing (first come, first served: neutral, the bot favours no one)

If no single vendor has enough  -> split using the FEWEST vendors possible, and among
                                   those the lowest landed cost (fewer deals and pickups
                                   matter more to a buyer than a 0.5% saving).
If the whole cluster is short   -> offer what there is + point to the nearest other
                                   cluster for the rest.
If the cluster has none         -> say so + point to the nearest cluster that HAS it.
"""

from itertools import combinations

from gramik.catalogue import LOCATIONS, distance_km
from gramik.clusters import cluster_of

# Assumption: truck freight ~Rs 3 per tonne per km; a bag is ~0.05 tonne -> ~Rs 0.15 per bag per km.
TRANSPORT_RS_PER_BAG_KM = 0.15
TOP_N = 3
MAX_SPLIT_VENDORS = 4   # search limit for "fewest vendors" splits (keeps the search small)


def _option(listing, buyer_district, qty):
    km = distance_km(buyer_district, listing["district"])
    return {
        "vendor": listing["vendor"],
        "district": listing["district"],
        "cluster": listing["cluster"],
        "price": listing["price"],
        "stock": listing["stock"],
        "distance_km": km,
        "landed_price": round(listing["price"] + km * TRANSPORT_RS_PER_BAG_KM, 2),
        "can_fill": listing["stock"] >= qty,
        "listed_at": listing["updated_at"],
        "flag": listing["flag"],
    }


def _rank(options):
    return sorted(options, key=lambda o: (not o["can_fill"], o["landed_price"],
                                          o["distance_km"], o["listed_at"]))


def _fill(vendors, qty):
    """Take bags from the cheapest landed price upward. Returns (parts, bags_still_missing, landed_cost)."""
    parts, left, cost = [], qty, 0.0
    for o in sorted(vendors, key=lambda o: (o["landed_price"], o["distance_km"], o["listed_at"])):
        if left == 0:
            break
        take = min(o["stock"], left)
        parts.append({"vendor": o["vendor"], "district": o["district"], "qty": take,
                      "price": o["price"], "distance_km": o["distance_km"], "total": take * o["price"]})
        cost += take * o["landed_price"]
        left -= take
    return parts, left, cost


def _split(options, qty):
    """
    Split an order nobody can fill alone: FEWEST vendors first (every extra vendor is one
    more deal, call and pickup), and among those the cheapest landed cost.
    Checks every group of 2, then 3, then 4 vendors. Returns (parts, bags_still_missing).
    """
    if sum(o["stock"] for o in options) < qty:          # whole cluster is short: take everything
        parts, missing, _ = _fill(options, qty)
        return parts, missing
    for k in range(2, min(len(options), MAX_SPLIT_VENDORS) + 1):
        best = None
        for group in combinations(options, k):
            if sum(o["stock"] for o in group) < qty:
                continue
            parts, _, cost = _fill(group, qty)
            key = (cost, sum(p["distance_km"] for p in parts))
            if best is None or key < best[0]:
                best = (key, parts)
        if best:
            return best[1], 0
    parts, missing, _ = _fill(options, qty)             # needs more than MAX_SPLIT_VENDORS vendors
    return parts, missing


def nearest_other_cluster(board, product, buyer_district, own_cluster):
    """The nearest listing of this product OUTSIDE the buyer's cluster, summarised by its cluster."""
    outside = [l for l in board.listings(product=product) if l["cluster"] != own_cluster]
    if not outside:
        return None
    nearest = min(outside, key=lambda l: distance_km(buyer_district, l["district"]))
    in_that_cluster = [l for l in outside if l["cluster"] == nearest["cluster"]]
    return {
        "cluster": nearest["cluster"],
        "district": nearest["district"],
        "distance_km": distance_km(buyer_district, nearest["district"]),
        "vendors": len(in_that_cluster),
        "best_price": min(l["price"] for l in in_that_cluster),
        "total_stock": sum(l["stock"] for l in in_that_cluster),
    }


def find_matches(board, product, qty, buyer_district, buyer=None):
    """
    Returns {"status", "options", "split", "shortfall", "nearest", "cluster"}
      status: "ok"         at least one vendor can supply everything (options = top 3)
              "split"      nobody alone has enough, but together the cluster does
              "partial"    the whole cluster has less than asked: split what exists + nearest cluster
              "no_match"   nothing in the cluster: nearest cluster (or None if nowhere)
              "unknown_location"  buyer district not served / not given
    """
    if buyer_district not in LOCATIONS:
        return {"status": "unknown_location", "options": [], "split": [], "shortfall": qty,
                "nearest": None, "cluster": None}
    cluster = cluster_of(buyer_district)
    listings = [l for l in board.listings(cluster=cluster, product=product)
                if l["vendor"] != buyer]                        # never match a vendor with themself
    options = _rank([_option(l, buyer_district, qty) for l in listings])
    result = {"cluster": cluster, "options": options[:TOP_N], "split": [], "shortfall": 0,
              "nearest": None}

    if not options:
        result.update(status="no_match", shortfall=qty,
                      nearest=nearest_other_cluster(board, product, buyer_district, cluster))
    elif options[0]["can_fill"]:
        result["status"] = "ok"
    else:
        parts, missing = _split(options, qty)
        result.update(split=parts, shortfall=missing)
        if missing == 0:
            result["status"] = "split"
        else:
            result.update(status="partial",
                          nearest=nearest_other_cluster(board, product, buyer_district, cluster))
    return result


def price_summary(board, product, district):
    """For "DAP ka rate kya hai?": the cluster's live prices, cheapest first."""
    cluster = cluster_of(district)
    if cluster is None:
        return None
    listings = board.listings(cluster=cluster, product=product)
    if not listings:
        return {"cluster": cluster, "vendors": 0}
    prices = [l["price"] for l in listings]
    return {"cluster": cluster, "vendors": len(listings), "low": min(prices), "high": max(prices),
            "stats": board.suggest_price(cluster, product),
            "cheapest": [_option(l, district, 1) for l in listings[:TOP_N]]}


# ---------------------------------------------------------------------- demo
if __name__ == "__main__":
    from gramik.board import RateBoard

    b = RateBoard()
    b.post_listing("Ramesh Khad Bhandar", "DAP", "Barabanki", 1350, 200)
    b.post_listing("Shukla Agro Agency", "DAP", "Lucknow", 1330, 80)
    b.post_listing("Yadav Krishi Kendra", "DAP", "Lucknow", 1345, 120)
    b.post_listing("Maurya Traders", "DAP", "Raebareli", 1340, 60)
    b.post_listing("Yadav Krishi Kendra", "UREA", "Lucknow", 265, 150)
    b.post_listing("Verma Beej Bhandar", "UREA", "Sitapur", 270, 500)

    def show(title, m):
        print(f"\n=== {title} -> status: {m['status']} (cluster {m['cluster']})")
        for o in m["options"]:
            print(f"   option: {o['vendor']:<20} {o['district']:<10} Rs {o['price']:g}  "
                  f"{o['stock']:>3} bags  {o['distance_km']:>5.1f} km  landed Rs {o['landed_price']:g}"
                  f"  {'can fill' if o['can_fill'] else 'not enough'}")
        for p in m["split"]:
            print(f"   split:  {p['vendor']:<20} {p['qty']:>3} bags x Rs {p['price']:g} = Rs {p['total']:,.0f}")
        if m["shortfall"]:
            print(f"   still missing: {m['shortfall']} bags")
        if m["nearest"]:
            n = m["nearest"]
            print(f"   nearest other cluster: {n['cluster']} ({n['district']}, {n['distance_km']:.0f} km): "
                  f"{n['vendors']} vendor(s), from Rs {n['best_price']:g}, {n['total_stock']} bags")

    show("Lucknow buyer wants 100 DAP", find_matches(b, "DAP", 100, "Lucknow"))
    show("Lucknow buyer wants 250 DAP", find_matches(b, "DAP", 250, "Lucknow"))
    show("Lucknow buyer wants 600 DAP", find_matches(b, "DAP", 600, "Lucknow"))
    show("Ayodhya buyer wants 200 UREA", find_matches(b, "UREA", 200, "Ayodhya"))
    show("Kanpur buyer wants 50 DAP", find_matches(b, "DAP", 50, "Kanpur"))
