"""
The rate board: live listings per cluster, stored in SQLite.

Rules it guarantees:
  1. One current listing per vendor per product (database primary key), so a new
     post from the same vendor for the same product REPLACES the old one.
  2. Updates can change just the price or just the stock; removals delete the listing.
  3. Listings expire after LISTING_TTL_HOURS without a refresh. Expired listings are
     never shown or sold, even before the clean-up job deletes them.
  4. A deal reduces stock in one transaction. The stock check and the reduction are a
     single SQL statement, so two buyers can never take the same bags. A split order
     (several vendors) is all-or-nothing.
  5. A price far from the cluster median is flagged (it still goes live; the bot asks
     the vendor to double-check). Note: it is compared against the other listings
     already live, so the first vendors in an empty cluster are only checked against
     the catalogue's plausible range.

Why SQLite: built into Python, no server, real transactions and constraints.
Production would move to PostgreSQL; the SQL barely changes.
"""

import sqlite3
import statistics
import time

from gramik.catalogue import PRODUCTS, is_price_plausible
from gramik.clusters import cluster_of

LISTING_TTL_HOURS = 72          # rates change every few days -> listings live 3 days
OUTLIER_PCT = 10                # flag a price more than 10% from the cluster median
MIN_PEERS_FOR_MEDIAN = 2        # need at least 2 other listings to judge by the cluster

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
    vendor     TEXT    NOT NULL,
    product    TEXT    NOT NULL,
    district   TEXT    NOT NULL,
    cluster    TEXT    NOT NULL,
    price      REAL    NOT NULL CHECK (price > 0),       -- Rs per bag
    stock      INTEGER NOT NULL CHECK (stock >= 0),      -- bags
    updated_at REAL    NOT NULL,                         -- last time the vendor posted/updated
    flag       TEXT,                                     -- outlier warning, if any
    PRIMARY KEY (vendor, product)                        -- one listing per vendor per product
);
CREATE TABLE IF NOT EXISTS deals (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id   INTEGER NOT NULL,                         -- parts of one split order share this
    buyer      TEXT    NOT NULL,
    vendor     TEXT    NOT NULL,
    product    TEXT    NOT NULL,
    qty        INTEGER NOT NULL CHECK (qty > 0),
    price      REAL    NOT NULL,
    cluster    TEXT    NOT NULL,
    created_at REAL    NOT NULL
);
"""


class BoardError(Exception):
    """A request the board refuses, with a message the bot can show."""


class RateBoard:
    def __init__(self, db_path=":memory:", now=time.time):
        # now() is injectable so tests can fast-forward time to check expiry
        self.now = now
        # isolation_level=None: we manage transactions ourselves.
        # check_same_thread=False: Streamlit may call us from different threads (one user at a time).
        self.db = sqlite3.connect(db_path, isolation_level=None, timeout=10, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    # ------------------------------------------------------------------ helpers
    def _cutoff(self):
        return self.now() - LISTING_TTL_HOURS * 3600

    def _row(self, vendor, product):
        r = self.db.execute(
            "SELECT * FROM listings WHERE vendor = ? AND product = ? AND updated_at >= ?",
            (vendor, product, self._cutoff())).fetchone()
        return dict(r) if r else None

    def _check_inputs(self, product, district=None, price=None, stock=None):
        if product not in PRODUCTS:
            raise BoardError(f"Unknown product {product!r}")
        if district is not None and cluster_of(district) is None:
            raise BoardError(f"We don't serve {district!r} yet")
        if price is not None and price <= 0:
            raise BoardError("Price must be more than 0")
        if stock is not None and (stock < 0 or stock != int(stock)):
            raise BoardError("Stock must be a whole number of bags")

    def get_listing(self, vendor, product):
        """This vendor's live listing for this product, or None."""
        return self._row(vendor, product)

    # ------------------------------------------------------------- price checks
    def cluster_prices(self, cluster, product, exclude_vendor=None):
        """Live prices in a cluster for a product (optionally leaving one vendor out)."""
        rows = self.db.execute(
            "SELECT vendor, price FROM listings WHERE cluster = ? AND product = ? AND updated_at >= ?",
            (cluster, product, self._cutoff())).fetchall()
        return [r["price"] for r in rows if r["vendor"] != exclude_vendor]

    def check_price(self, cluster, product, price, exclude_vendor=None):
        """
        Returns a warning string if the price looks way off, else None.
        Compared with the median of the OTHER vendors in the cluster; if there are too
        few of them, falls back to the catalogue's plausible range.
        """
        peers = self.cluster_prices(cluster, product, exclude_vendor)
        if len(peers) >= MIN_PEERS_FOR_MEDIAN:
            median = statistics.median(peers)
            diff_pct = (price - median) / median * 100
            if abs(diff_pct) > OUTLIER_PCT:
                side = "above" if diff_pct > 0 else "below"
                return f"Rs {price:g} is {abs(diff_pct):.0f}% {side} the cluster median Rs {median:g}"
            return None
        if not is_price_plausible(product, price):
            low, high = PRODUCTS[product]["price_range_bag"]
            return f"Rs {price:g} is outside the normal range Rs {low}-{high}"
        return None

    def suggest_price(self, cluster, product, exclude_vendor=None):
        """Bonus: what others in the cluster are asking (median), or None if nobody."""
        peers = self.cluster_prices(cluster, product, exclude_vendor)
        if not peers:
            return None
        return {"median": statistics.median(peers), "low": min(peers), "high": max(peers),
                "vendors": len(peers)}

    # ---------------------------------------------------------------- listings
    def post_listing(self, vendor, product, district, price, stock):
        """
        New listing, or full replacement of this vendor's listing for this product.
        Stock 0 means "nothing left" -> the listing is removed.
        Returns {"action": "created"|"replaced"|"removed", "listing": ..., "flag": ...}.
        """
        self._check_inputs(product, district, price, stock)
        if stock == 0:
            self.remove_listing(vendor, product)
            return {"action": "removed", "listing": None, "flag": None}
        cluster = cluster_of(district)
        existed = self._row(vendor, product) is not None
        flag = self.check_price(cluster, product, price, exclude_vendor=vendor)
        self.db.execute(
            """INSERT INTO listings (vendor, product, district, cluster, price, stock, updated_at, flag)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT (vendor, product) DO UPDATE SET
                   district = excluded.district, cluster = excluded.cluster, price = excluded.price,
                   stock = excluded.stock, updated_at = excluded.updated_at, flag = excluded.flag""",
            (vendor, product, district, cluster, price, int(stock), self.now(), flag))
        return {"action": "replaced" if existed else "created",
                "listing": self._row(vendor, product), "flag": flag}

    def update_listing(self, vendor, product, price=None, stock=None):
        """
        Change only what the vendor mentioned ("DAP ab 1360" keeps the stock).
        Also refreshes the listing's age. Needs a live listing to exist.
        """
        self._check_inputs(product, price=price, stock=stock)
        current = self._row(vendor, product)
        if current is None:
            raise BoardError(f"No live {product} listing for {vendor} to update")
        if price is None and stock is None:
            raise BoardError("Nothing to update")
        if stock == 0:
            self.remove_listing(vendor, product)
            return {"action": "removed", "listing": None, "flag": None}
        new_price = current["price"] if price is None else price
        new_stock = current["stock"] if stock is None else int(stock)
        flag = self.check_price(current["cluster"], product, new_price, exclude_vendor=vendor)
        self.db.execute(
            "UPDATE listings SET price = ?, stock = ?, updated_at = ?, flag = ? WHERE vendor = ? AND product = ?",
            (new_price, new_stock, self.now(), flag, vendor, product))
        return {"action": "updated", "listing": self._row(vendor, product), "flag": flag}

    def remove_listing(self, vendor, product=None):
        """Remove one product, or all of a vendor's listings if product is None. Returns rows removed."""
        if product is None:
            cur = self.db.execute("DELETE FROM listings WHERE vendor = ?", (vendor,))
        else:
            cur = self.db.execute("DELETE FROM listings WHERE vendor = ? AND product = ?", (vendor, product))
        return cur.rowcount

    def expire_old(self):
        """Clean-up job: delete listings past their TTL. Returns how many were removed."""
        return self.db.execute("DELETE FROM listings WHERE updated_at < ?", (self._cutoff(),)).rowcount

    def listings(self, cluster=None, product=None):
        """Live listings (not expired, stock > 0), cheapest first."""
        sql = "SELECT * FROM listings WHERE updated_at >= ? AND stock > 0"
        args = [self._cutoff()]
        if cluster:
            sql += " AND cluster = ?"
            args.append(cluster)
        if product:
            sql += " AND product = ?"
            args.append(product)
        return [dict(r) for r in self.db.execute(sql + " ORDER BY price, vendor", args)]

    # ------------------------------------------------------------------- deals
    def confirm_deal(self, buyer, parts):
        """
        Confirm an order: parts = [(vendor, product, qty), ...] (several parts = split order).
        All-or-nothing: if any vendor no longer has enough live stock, nothing changes
        and BoardError says which part failed. Returns the recorded deals.
        """
        if not parts:
            raise BoardError("Empty order")
        now = self.now()
        self.db.execute("BEGIN IMMEDIATE")           # lock the board for this order
        try:
            order_id = self.db.execute("SELECT COALESCE(MAX(order_id), 0) + 1 FROM deals").fetchone()[0]
            deals = []
            for vendor, product, qty in parts:
                if qty <= 0 or qty != int(qty):
                    raise BoardError("Quantity must be a whole number of bags")
                row = self._row(vendor, product)
                # check and reduce in ONE statement: it only succeeds if enough stock is still there
                cur = self.db.execute(
                    """UPDATE listings SET stock = stock - ?
                       WHERE vendor = ? AND product = ? AND stock >= ? AND updated_at >= ?""",
                    (qty, vendor, product, qty, self._cutoff()))
                if cur.rowcount != 1:
                    left = row["stock"] if row else 0
                    raise BoardError(f"{vendor} has only {left} bags of {product} left, not {qty}")
                self.db.execute(
                    """INSERT INTO deals (order_id, buyer, vendor, product, qty, price, cluster, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (order_id, buyer, vendor, product, int(qty), row["price"], row["cluster"], now))
                deals.append({"order_id": order_id, "buyer": buyer, "vendor": vendor, "product": product,
                              "qty": int(qty), "price": row["price"], "total": row["price"] * qty})
            self.db.execute("DELETE FROM listings WHERE stock = 0")   # sold out -> off the board
            self.db.execute("COMMIT")
            return deals
        except Exception:
            self.db.execute("ROLLBACK")
            raise

    def deals(self):
        return [dict(r) for r in self.db.execute("SELECT * FROM deals ORDER BY id")]


# ---------------------------------------------------------------------- demo
def print_board(board, title):
    print(f"\n--- {title} ---")
    rows = board.listings()
    if not rows:
        print("(empty)")
    for r in rows:
        flag = f"   FLAG: {r['flag']}" if r["flag"] else ""
        print(f"{r['cluster']:<8} {r['product']:<5} {r['vendor']:<22} {r['district']:<10} "
              f"Rs {r['price']:>7g}  {r['stock']:>4} bags{flag}")


if __name__ == "__main__":
    b = RateBoard()
    b.post_listing("Ramesh Khad Bhandar", "DAP", "Barabanki", 1350, 200)
    b.post_listing("Shukla Agro Agency", "DAP", "Lucknow", 1330, 80)
    b.post_listing("Yadav Krishi Kendra", "DAP", "Lucknow", 1345, 120)
    b.post_listing("Verma Beej Bhandar", "UREA", "Sitapur", 270, 500)
    b.post_listing("Yadav Krishi Kendra", "UREA", "Lucknow", 265, 150)
    print_board(b, "after 5 new listings")

    r = b.post_listing("Maurya Traders", "DAP", "Raebareli", 1600, 100)
    print_board(b, f"Maurya posts DAP at 1600 -> flag: {r['flag']}")

    b.update_listing("Ramesh Khad Bhandar", "DAP", price=1340)
    print_board(b, "Ramesh updates DAP price to 1340 (stock unchanged)")

    b.remove_listing("Yadav Krishi Kendra", "UREA")
    print_board(b, "Yadav removes urea")

    deals = b.confirm_deal("Anil Kumar", [("Ramesh Khad Bhandar", "DAP", 200),
                                          ("Shukla Agro Agency", "DAP", 50)])
    print_board(b, "Anil buys 250 DAP split: 200 Ramesh (sold out) + 50 Shukla")
    print("deals:", [(d["vendor"], d["qty"], d["total"]) for d in deals])
