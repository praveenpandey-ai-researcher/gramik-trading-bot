"""
Rate board tests: is the board still correct after updates, removals, expiry and deals?

Run:  python -m unittest -v
"""

import os
import tempfile
import threading
import unittest

from gramik.board import LISTING_TTL_HOURS, BoardError, RateBoard


class Clock:
    """Fake time, so tests can jump days ahead to check expiry."""
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t

    def advance(self, hours):
        self.t += hours * 3600


def board_state(board):
    """Board as a simple set: (vendor, product, price, stock) per live listing."""
    return {(r["vendor"], r["product"], r["price"], r["stock"]) for r in board.listings()}


class ListingTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.b = RateBoard(now=self.clock)

    def test_new_listing_goes_on_the_board(self):
        r = self.b.post_listing("Ramesh", "DAP", "Barabanki", 1350, 200)
        self.assertEqual(r["action"], "created")
        self.assertEqual(board_state(self.b), {("Ramesh", "DAP", 1350, 200)})

    def test_same_vendor_same_product_replaces_not_duplicates(self):
        self.b.post_listing("Ramesh", "DAP", "Barabanki", 1350, 200)
        r = self.b.post_listing("Ramesh", "DAP", "Barabanki", 1340, 150)
        self.assertEqual(r["action"], "replaced")
        self.assertEqual(board_state(self.b), {("Ramesh", "DAP", 1340, 150)})

    def test_same_vendor_two_products_are_two_listings(self):
        self.b.post_listing("Ramesh", "DAP", "Barabanki", 1350, 200)
        self.b.post_listing("Ramesh", "UREA", "Barabanki", 270, 300)
        self.assertEqual(len(self.b.listings()), 2)

    def test_price_only_update_keeps_stock(self):
        self.b.post_listing("Ramesh", "DAP", "Barabanki", 1350, 200)
        self.b.update_listing("Ramesh", "DAP", price=1360)
        self.assertEqual(board_state(self.b), {("Ramesh", "DAP", 1360, 200)})

    def test_stock_only_update_keeps_price(self):
        self.b.post_listing("Ramesh", "DAP", "Barabanki", 1350, 200)
        self.b.update_listing("Ramesh", "DAP", stock=120)
        self.assertEqual(board_state(self.b), {("Ramesh", "DAP", 1350, 120)})

    def test_update_without_listing_is_refused(self):
        with self.assertRaises(BoardError):
            self.b.update_listing("Ramesh", "DAP", price=1360)

    def test_stock_zero_removes_listing(self):
        self.b.post_listing("Ramesh", "DAP", "Barabanki", 1350, 200)
        self.b.update_listing("Ramesh", "DAP", stock=0)
        self.assertEqual(self.b.listings(), [])

    def test_remove_one_product_and_remove_all(self):
        self.b.post_listing("Ramesh", "DAP", "Barabanki", 1350, 200)
        self.b.post_listing("Ramesh", "UREA", "Barabanki", 270, 300)
        self.b.remove_listing("Ramesh", "DAP")
        self.assertEqual(board_state(self.b), {("Ramesh", "UREA", 270, 300)})
        self.b.remove_listing("Ramesh")
        self.assertEqual(self.b.listings(), [])

    def test_bad_inputs_are_refused(self):
        with self.assertRaises(BoardError):
            self.b.post_listing("Ramesh", "POTASH", "Barabanki", 900, 10)
        with self.assertRaises(BoardError):
            self.b.post_listing("Ramesh", "DAP", "Gorakhpur", 1350, 10)
        with self.assertRaises(BoardError):
            self.b.post_listing("Ramesh", "DAP", "Barabanki", 1350, 10.5)


class ClusterTests(unittest.TestCase):
    def setUp(self):
        self.b = RateBoard()
        self.b.post_listing("Ramesh", "DAP", "Barabanki", 1350, 200)   # Lucknow cluster
        self.b.post_listing("Gupta", "DAP", "Unnao", 1345, 120)        # Kanpur cluster

    def test_listing_is_filed_under_its_cluster(self):
        self.assertEqual([r["vendor"] for r in self.b.listings(cluster="Lucknow")], ["Ramesh"])
        self.assertEqual([r["vendor"] for r in self.b.listings(cluster="Kanpur")], ["Gupta"])


class ExpiryTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.b = RateBoard(now=self.clock)
        self.b.post_listing("Ramesh", "DAP", "Barabanki", 1350, 200)

    def test_old_listing_disappears_even_before_cleanup(self):
        self.clock.advance(LISTING_TTL_HOURS + 1)
        self.assertEqual(self.b.listings(), [])

    def test_update_refreshes_age(self):
        self.clock.advance(LISTING_TTL_HOURS - 1)
        self.b.update_listing("Ramesh", "DAP", price=1340)
        self.clock.advance(2)                      # original post is now past TTL
        self.assertEqual(board_state(self.b), {("Ramesh", "DAP", 1340, 200)})

    def test_cleanup_deletes_expired_rows(self):
        self.clock.advance(LISTING_TTL_HOURS + 1)
        self.assertEqual(self.b.expire_old(), 1)

    def test_expired_listing_cannot_be_sold(self):
        self.clock.advance(LISTING_TTL_HOURS + 1)
        with self.assertRaises(BoardError):
            self.b.confirm_deal("Anil", [("Ramesh", "DAP", 10)])

    def test_expired_listing_cannot_be_updated(self):
        self.clock.advance(LISTING_TTL_HOURS + 1)
        with self.assertRaises(BoardError):
            self.b.update_listing("Ramesh", "DAP", price=1340)


class DealTests(unittest.TestCase):
    def setUp(self):
        self.b = RateBoard()
        self.b.post_listing("Ramesh", "DAP", "Barabanki", 1350, 200)
        self.b.post_listing("Shukla", "DAP", "Lucknow", 1330, 80)

    def test_deal_reduces_stock_and_is_recorded(self):
        deals = self.b.confirm_deal("Anil", [("Ramesh", "DAP", 50)])
        self.assertEqual(deals[0]["total"], 50 * 1350)
        self.assertIn(("Ramesh", "DAP", 1350, 150), board_state(self.b))
        self.assertEqual(len(self.b.deals()), 1)

    def test_selling_everything_removes_listing(self):
        self.b.confirm_deal("Anil", [("Shukla", "DAP", 80)])
        self.assertEqual(board_state(self.b), {("Ramesh", "DAP", 1350, 200)})

    def test_cannot_buy_more_than_stock(self):
        with self.assertRaises(BoardError) as e:
            self.b.confirm_deal("Anil", [("Shukla", "DAP", 100)])
        self.assertIn("only 80", str(e.exception))
        self.assertIn(("Shukla", "DAP", 1330, 80), board_state(self.b))   # unchanged

    def test_split_order_is_all_or_nothing(self):
        # second part fails -> first part must NOT be applied either
        with self.assertRaises(BoardError):
            self.b.confirm_deal("Anil", [("Ramesh", "DAP", 200), ("Shukla", "DAP", 90)])
        self.assertEqual(board_state(self.b),
                         {("Ramesh", "DAP", 1350, 200), ("Shukla", "DAP", 1330, 80)})
        self.assertEqual(self.b.deals(), [])

    def test_split_order_success(self):
        deals = self.b.confirm_deal("Anil", [("Ramesh", "DAP", 200), ("Shukla", "DAP", 50)])
        self.assertEqual(len({d["order_id"] for d in deals}), 1)          # one order, two parts
        self.assertEqual(board_state(self.b), {("Shukla", "DAP", 1330, 30)})

    def test_deal_uses_price_at_time_of_deal(self):
        self.b.update_listing("Ramesh", "DAP", price=1360)
        deals = self.b.confirm_deal("Anil", [("Ramesh", "DAP", 10)])
        self.assertEqual(deals[0]["price"], 1360)


class OutlierTests(unittest.TestCase):
    def setUp(self):
        self.b = RateBoard()
        self.b.post_listing("A", "DAP", "Lucknow", 1330, 80)
        self.b.post_listing("B", "DAP", "Lucknow", 1345, 120)
        self.b.post_listing("C", "DAP", "Barabanki", 1350, 200)

    def test_normal_price_not_flagged(self):
        self.assertIsNone(self.b.post_listing("D", "DAP", "Lucknow", 1340, 50)["flag"])

    def test_far_above_median_flagged(self):
        flag = self.b.post_listing("D", "DAP", "Raebareli", 1600, 100)["flag"]
        self.assertIn("above the cluster median", flag)

    def test_far_below_median_flagged(self):
        flag = self.b.post_listing("D", "DAP", "Lucknow", 1150, 100)["flag"]
        self.assertIn("below the cluster median", flag)

    def test_other_clusters_do_not_count(self):
        # Kanpur cluster has no other DAP listings -> only the catalogue range is checked
        self.assertIsNone(self.b.post_listing("D", "DAP", "Kanpur", 1500, 100)["flag"])

    def test_empty_cluster_uses_catalogue_range(self):
        flag = self.b.post_listing("D", "DAP", "Ayodhya", 135, 100)["flag"]   # typo for 1350
        self.assertIn("outside the normal range", flag)

    def test_vendor_not_compared_with_own_old_price(self):
        # C re-posts at 1352: compared with A and B only, not with C's old 1350
        self.assertIsNone(self.b.post_listing("C", "DAP", "Barabanki", 1352, 200)["flag"])

    def test_price_suggestion(self):
        s = self.b.suggest_price("Lucknow", "DAP", exclude_vendor="D")
        self.assertEqual((s["median"], s["low"], s["high"], s["vendors"]), (1345, 1330, 1350, 3))


class LongScenarioTest(unittest.TestCase):
    """A realistic day: many updates, removals and deals in a row. The board must end exactly right."""

    def test_board_correct_after_a_busy_day(self):
        clock = Clock()
        b = RateBoard(now=clock)
        b.post_listing("Ramesh", "DAP", "Barabanki", 1350, 200)
        b.post_listing("Ramesh", "UREA", "Barabanki", 270, 300)
        b.post_listing("Shukla", "DAP", "Lucknow", 1330, 80)
        b.post_listing("Yadav", "UREA", "Lucknow", 265, 150)
        b.post_listing("Verma", "UREA", "Sitapur", 270, 500)
        clock.advance(5)
        b.update_listing("Ramesh", "DAP", price=1340)                 # price only
        b.confirm_deal("Anil", [("Ramesh", "DAP", 200), ("Shukla", "DAP", 50)])   # split, Ramesh sold out
        b.post_listing("Ramesh", "DAP", "Barabanki", 1345, 100)        # restock = new listing
        b.remove_listing("Yadav", "UREA")
        b.confirm_deal("Rakesh", [("Ramesh", "UREA", 120)])
        b.update_listing("Verma", "UREA", stock=450)                   # stock only
        with self.assertRaises(BoardError):                            # too much: nothing changes
            b.confirm_deal("Imran", [("Ramesh", "UREA", 100), ("Shukla", "DAP", 31)])
        # Timeline: first posts at hour 0, the changes above at hour 5.
        clock.advance(LISTING_TTL_HOURS - 7)                           # now hour 70: all still live
        b.update_listing("Shukla", "DAP", price=1335)                  # Shukla refreshes, others don't

        clock.advance(8)                                               # hour 78: anything last touched
                                                                       # at hour 0 or 5 has expired
        self.assertEqual(board_state(b), {("Shukla", "DAP", 1335, 30)})
        self.assertEqual(sum(d["qty"] for d in b.deals()), 370)        # 200 + 50 + 120


class ConcurrencyTest(unittest.TestCase):
    """Many buyers at once, each on their own database connection, fighting for 80 bags."""

    def test_no_overselling(self):
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            setup = RateBoard(path)
            setup.post_listing("Shukla", "DAP", "Lucknow", 1330, 80)
            setup.close()
            wins, losses = [], []

            def buyer(i):
                board = RateBoard(path)                   # separate connection per buyer
                try:
                    board.confirm_deal(f"buyer{i}", [("Shukla", "DAP", 20)])
                    wins.append(i)
                except BoardError:
                    losses.append(i)
                finally:
                    board.close()

            threads = [threading.Thread(target=buyer, args=(i,)) for i in range(10)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

            check = RateBoard(path)
            self.assertEqual(len(wins), 4)                # 4 x 20 = 80, the rest refused
            self.assertEqual(len(losses), 6)
            self.assertEqual(check.listings(), [])        # sold out, off the board
            self.assertEqual(sum(d["qty"] for d in check.deals()), 80)
            check.close()
        finally:
            os.remove(path)


if __name__ == "__main__":
    unittest.main()
