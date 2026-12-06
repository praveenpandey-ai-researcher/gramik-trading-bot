"""
Matching tests: do the matches make sense?

Run:  python -m unittest -v
"""

import unittest

from gramik.board import LISTING_TTL_HOURS, RateBoard
from gramik.matching import find_matches, price_summary
from tests.test_board import Clock


def vendors(rows):
    return [r["vendor"] for r in rows]


class RankingTests(unittest.TestCase):
    def setUp(self):
        self.b = RateBoard()

    def test_at_most_three_options_and_full_fill_first(self):
        self.b.post_listing("Cheap-small", "DAP", "Lucknow", 1300, 50)    # cheapest but too small
        self.b.post_listing("A", "DAP", "Lucknow", 1340, 200)
        self.b.post_listing("B", "DAP", "Lucknow", 1345, 200)
        self.b.post_listing("C", "DAP", "Lucknow", 1350, 200)
        m = find_matches(self.b, "DAP", 100, "Lucknow")
        self.assertEqual(m["status"], "ok")
        self.assertEqual(vendors(m["options"]), ["A", "B", "C"])

    def test_same_price_nearer_vendor_first(self):
        self.b.post_listing("Far", "DAP", "Raebareli", 1340, 100)       # 74 km
        self.b.post_listing("Near", "DAP", "Lucknow", 1340, 100)        # 0 km
        self.assertEqual(vendors(find_matches(self.b, "DAP", 50, "Lucknow")["options"]), ["Near", "Far"])

    def test_cheaper_vendor_a_little_further_wins(self):
        self.b.post_listing("Lucknow-1345", "DAP", "Lucknow", 1345, 100)
        self.b.post_listing("Barabanki-1330", "DAP", "Barabanki", 1330, 100)   # 25 km = ~Rs 4 transport
        self.assertEqual(find_matches(self.b, "DAP", 50, "Lucknow")["options"][0]["vendor"], "Barabanki-1330")

    def test_tiny_saving_far_away_loses(self):
        self.b.post_listing("Lucknow-1345", "DAP", "Lucknow", 1345, 100)
        self.b.post_listing("Raebareli-1340", "DAP", "Raebareli", 1340, 100)   # 74 km = ~Rs 11 transport
        self.assertEqual(find_matches(self.b, "DAP", 50, "Lucknow")["options"][0]["vendor"], "Lucknow-1345")

    def test_ties_go_to_earliest_listing_not_name(self):
        clock = Clock()
        b = RateBoard(now=clock)
        b.post_listing("Zeta", "DAP", "Lucknow", 1340, 100)
        clock.advance(1)
        b.post_listing("Alpha", "DAP", "Lucknow", 1340, 100)
        self.assertEqual(vendors(find_matches(b, "DAP", 50, "Lucknow")["options"]), ["Zeta", "Alpha"])

    def test_buyer_never_matched_with_own_listing(self):
        self.b.post_listing("Ramesh", "DAP", "Barabanki", 1300, 200)
        self.b.post_listing("Shukla", "DAP", "Lucknow", 1340, 200)
        m = find_matches(self.b, "DAP", 50, "Barabanki", buyer="Ramesh")
        self.assertEqual(vendors(m["options"]), ["Shukla"])

    def test_expired_listing_not_offered(self):
        clock = Clock()
        b = RateBoard(now=clock)
        b.post_listing("Old", "DAP", "Lucknow", 1300, 200)
        clock.advance(LISTING_TTL_HOURS + 1)
        b.post_listing("Fresh", "DAP", "Lucknow", 1340, 200)
        self.assertEqual(vendors(find_matches(b, "DAP", 50, "Lucknow")["options"]), ["Fresh"])

    def test_other_cluster_not_mixed_in(self):
        self.b.post_listing("Kanpur-cheap", "DAP", "Kanpur", 1200, 500)
        self.b.post_listing("Lucknow", "DAP", "Lucknow", 1340, 100)
        self.assertEqual(vendors(find_matches(self.b, "DAP", 50, "Lucknow")["options"]), ["Lucknow"])


class SplitTests(unittest.TestCase):
    def setUp(self):
        # the assignment's example: A has 200, B has 80, buyer wants 250
        self.b = RateBoard()
        self.b.post_listing("A", "DAP", "Barabanki", 1350, 200)
        self.b.post_listing("B", "DAP", "Lucknow", 1330, 80)
        self.b.post_listing("C", "DAP", "Lucknow", 1345, 120)

    def test_split_uses_fewest_vendors(self):
        m = find_matches(self.b, "DAP", 250, "Lucknow")
        self.assertEqual(m["status"], "split")
        self.assertEqual(sorted(vendors(m["split"])), ["A", "B"])      # 2 vendors, not 3
        self.assertEqual(sum(p["qty"] for p in m["split"]), 250)
        self.assertEqual({p["vendor"]: p["qty"] for p in m["split"]}, {"B": 80, "A": 170})  # cheaper one emptied first

    def test_split_then_deal_leaves_board_correct(self):
        m = find_matches(self.b, "DAP", 250, "Lucknow")
        self.b.confirm_deal("Anil", [(p["vendor"], "DAP", p["qty"]) for p in m["split"]])
        left = {r["vendor"]: r["stock"] for r in self.b.listings()}
        self.assertEqual(left, {"A": 30, "C": 120})                    # B sold out, off the board

    def test_whole_cluster_short_gives_partial_and_nearest(self):
        self.b.post_listing("Kanpur-vendor", "DAP", "Kanpur", 1340, 300)
        m = find_matches(self.b, "DAP", 500, "Lucknow")
        self.assertEqual(m["status"], "partial")
        self.assertEqual(sum(p["qty"] for p in m["split"]), 400)       # everything the cluster has
        self.assertEqual(m["shortfall"], 100)
        self.assertEqual(m["nearest"]["cluster"], "Kanpur")


class NoMatchTests(unittest.TestCase):
    def test_nothing_in_cluster_points_to_nearest_cluster(self):
        b = RateBoard()
        b.post_listing("Yadav", "UREA", "Lucknow", 265, 150)
        b.post_listing("Verma", "UREA", "Sitapur", 270, 500)
        m = find_matches(b, "UREA", 200, "Ayodhya")
        self.assertEqual(m["status"], "no_match")
        self.assertEqual(m["options"], [])
        self.assertEqual((m["nearest"]["cluster"], m["nearest"]["district"]), ("Lucknow", "Lucknow"))

    def test_nearest_skips_clusters_without_the_product(self):
        b = RateBoard()
        b.post_listing("Yadav", "UREA", "Lucknow", 265, 150)            # Lucknow cluster: urea only
        b.post_listing("Verma", "DAP", "Sitapur", 1340, 100)            # DAP only in Sitapur
        m = find_matches(b, "DAP", 50, "Ayodhya")
        self.assertEqual(m["nearest"]["cluster"], "Sitapur")

    def test_nothing_anywhere(self):
        m = find_matches(RateBoard(), "DAP", 50, "Lucknow")
        self.assertEqual((m["status"], m["nearest"]), ("no_match", None))

    def test_unknown_buyer_location(self):
        self.assertEqual(find_matches(RateBoard(), "DAP", 50, None)["status"], "unknown_location")
        self.assertEqual(find_matches(RateBoard(), "DAP", 50, "Gorakhpur")["status"], "unknown_location")


class PriceSummaryTests(unittest.TestCase):
    def test_price_check_summary(self):
        b = RateBoard()
        b.post_listing("A", "DAP", "Lucknow", 1330, 80)
        b.post_listing("B", "DAP", "Barabanki", 1350, 200)
        s = price_summary(b, "DAP", "Lucknow")
        self.assertEqual((s["vendors"], s["low"], s["high"]), (2, 1330, 1350))
        self.assertEqual(price_summary(b, "UREA", "Lucknow")["vendors"], 0)


if __name__ == "__main__":
    unittest.main()
