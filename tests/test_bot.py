"""
Chat tests: full conversations through the bot. Rules-only parser, so no API key needed.

Run:  python -m unittest -v
"""

import unittest

from gramik.board import RateBoard
from gramik.bot import TradingBot
from gramik.demo import seed

RAMESH, SHUKLA, ANIL, MOHAN = "Ramesh Khad Bhandar", "Shukla Agro Agency", "Anil Kumar", "Mohan Lal Kisan Store"


def new_bot():
    return TradingBot(seed(RateBoard()), parser_mode="rules")


def last(bot, user):
    return [m["text"] for m in bot.inbox[user] if m["from"] == "bot"][-1]


class VendorFlowTests(unittest.TestCase):
    def setUp(self):
        self.bot = new_bot()
        self.board = self.bot.board

    def test_read_back_then_yes_goes_live(self):
        reply = self.bot.handle(RAMESH, "DAP 1350 me 200 bag hai, Barabanki")[0]
        self.assertIn("DAP 50kg, ₹1350, 200 bag, Barabanki", reply)
        self.assertIn("Sahi hai? Haan / Nahi", reply)
        self.assertIsNone(self.board.get_listing(RAMESH, "DAP"))       # not live before "haan"
        self.assertIn("live", self.bot.handle(RAMESH, "haan")[0])
        self.assertEqual(self.board.get_listing(RAMESH, "DAP")["stock"], 200)

    def test_no_cancels(self):
        self.bot.handle(RAMESH, "DAP 1350 me 200 bag hai")
        self.assertIn("cancel", self.bot.handle(RAMESH, "nahi")[0])
        self.assertIsNone(self.board.get_listing(RAMESH, "DAP"))

    def test_no_with_correction_reads_back_again(self):
        self.bot.handle(RAMESH, "DAP 1350 me 200 bag hai")
        reply = self.bot.handle(RAMESH, "nahi rate 1340 hai")[0]
        self.assertIn("₹1340, 200 bag", reply)
        self.bot.handle(RAMESH, "haan")
        self.assertEqual(self.board.get_listing(RAMESH, "DAP")["price"], 1340)

    def test_quantity_correction(self):
        self.bot.handle(RAMESH, "urea 270 me 200 bag hai")
        reply = self.bot.handle(RAMESH, "galat hai, 250 bori hai")[0]   # 250 is bags, not a price
        self.assertIn("₹270, 250 bag", reply)

    def test_missing_quantity_is_asked(self):
        self.assertEqual(self.bot.handle(RAMESH, "DAP 1350")[0], "How many bags do you have?")
        reply = self.bot.handle(RAMESH, "200")[0]
        self.assertIn("₹1350, 200 bags, Barabanki", reply)              # district from registration

    def test_answer_that_repeats_product_is_merged(self):
        self.bot.handle(RAMESH, "DAP 1350 me hai")
        reply = self.bot.handle(RAMESH, "DAP 200 bag")[0]
        self.assertIn("₹1350, 200 bag", reply)                           # price not forgotten

    def test_price_only_update_keeps_stock(self):
        self.bot.handle(SHUKLA, "DAP ka rate ab 1325 kar do")
        self.bot.handle(SHUKLA, "haan")
        listing = self.board.get_listing(SHUKLA, "DAP")
        self.assertEqual((listing["price"], listing["stock"]), (1325, 80))

    def test_repost_says_it_replaces_old_listing(self):
        reply = self.bot.handle(SHUKLA, "DAP 1335 me 100 bag hai")[0]
        self.assertIn("purani ₹1330, 80 bag", reply)

    def test_remove_asks_first(self):
        self.assertIn("hata dein? Haan / Nahi", self.bot.handle(SHUKLA, "DAP khatam, hata do")[0])
        self.assertIsNotNone(self.board.get_listing(SHUKLA, "DAP"))     # nothing removed yet
        self.assertIn("hata di", self.bot.handle(SHUKLA, "haan")[0])
        self.assertIsNone(self.board.get_listing(SHUKLA, "DAP"))

    def test_remove_no_keeps_listing(self):
        self.bot.handle(SHUKLA, "DAP khatam, hata do")
        self.assertIn("waisi hi", self.bot.handle(SHUKLA, "nahi")[0])
        self.assertIsNotNone(self.board.get_listing(SHUKLA, "DAP"))

    def test_remove_without_product_offers_all(self):
        reply = self.bot.handle("Yadav Krishi Kendra", "meri listing hata do ab stock nhi h")[0]
        self.assertIn("saari listing (DAP + Urea)", reply)
        self.bot.handle("Yadav Krishi Kendra", "haan")
        self.assertEqual([l for l in self.board.listings() if l["vendor"] == "Yadav Krishi Kendra"], [])

    def test_message_about_another_vendor_never_deletes_silently(self):
        # Shukla asks about someone else's DAP; whatever the parser thinks, nothing goes without a "haan"
        self.bot.handle(SHUKLA, "vendor a ka dap khatam ho gya kya update kro")
        self.assertIsNotNone(self.board.get_listing(SHUKLA, "DAP"))

    def test_repeating_the_listing_counts_as_yes(self):
        self.bot.handle(RAMESH, "DAP 1350 me 200 bag hai Barabanki")
        reply = self.bot.handle(RAMESH, "DAP 1350 ✅ confirm Barabanki 200bag")[0]
        self.assertIn("✅", reply)                                       # goes live, no second read-back
        self.assertEqual(self.board.get_listing(RAMESH, "DAP")["stock"], 200)

    def test_different_details_are_not_a_yes(self):
        self.bot.handle(RAMESH, "DAP 1350 me 200 bag hai")
        reply = self.bot.handle(RAMESH, "DAP 1360 me 200 bag hai")[0]   # new price -> new read-back
        self.assertIn("₹1360", reply)
        self.assertIsNone(self.board.get_listing(RAMESH, "DAP"))

    def test_odd_price_is_warned_before_going_live(self):
        reply = self.bot.handle(RAMESH, "DAP 1600 me 100 bag hai")[0]
        self.assertIn("⚠️", reply)
        self.assertIn("1340", reply)                                     # the cluster median

    def test_listing_always_under_sender_name(self):
        self.bot.handle(RAMESH, "Shukla Agro Agency ki taraf se: DAP 1300, 50 bag")
        self.bot.handle(RAMESH, "haan")
        self.assertEqual(self.board.get_listing(SHUKLA, "DAP")["price"], 1330)   # Shukla untouched
        self.assertEqual(self.board.get_listing(RAMESH, "DAP")["price"], 1300)


class BuyerFlowTests(unittest.TestCase):
    def setUp(self):
        self.bot = new_bot()
        self.board = self.bot.board

    def test_pick_an_option_makes_a_deal_and_tells_the_vendor(self):
        reply = self.bot.handle(ANIL, "urea 100 bag chahiye")[0]
        self.assertIn("1. ₹265", reply)
        self.assertNotIn("Yadav", reply)                                  # name hidden before the deal
        deal = self.bot.handle(ANIL, "1")[0]
        self.assertIn("Yadav Krishi Kendra", deal)                       # revealed after
        self.assertEqual(self.board.get_listing("Yadav Krishi Kendra", "UREA")["stock"], 50)
        self.assertIn("Naya order", last(self.bot, "Yadav Krishi Kendra"))

    def test_split_order_then_yes(self):
        self.bot.handle(RAMESH, "DAP 1350 me 200 bag hai")
        self.bot.handle(RAMESH, "haan")
        reply = self.bot.handle(ANIL, "250 bag DAP chahiye lucknow")[0]
        self.assertIn("Baant ke", reply)
        self.bot.handle(ANIL, "haan")
        self.assertIsNone(self.board.get_listing(SHUKLA, "DAP"))         # 80 sold, off the board
        self.assertEqual(self.board.get_listing(RAMESH, "DAP")["stock"], 30)
        self.assertIn("Naya order", last(self.bot, RAMESH))
        self.assertIn("Naya order", last(self.bot, SHUKLA))

    def test_no_match_points_to_nearest_cluster(self):
        reply = self.bot.handle(MOHAN, "Ayodhya me 200 bori urea chahiye")[0]
        self.assertIn("Ayodhya ke paas Urea nahi hai", reply)
        self.assertIn("Lucknow area", reply)

    def test_missing_quantity_for_buyer(self):
        self.assertEqual(self.bot.handle(ANIL, "DAP chahiye")[0], "Kitne bag chahiye?")
        self.assertIn("Sabse acche", self.bot.handle(ANIL, "50")[0])

    def test_stock_gone_before_buyer_confirms(self):
        self.bot.handle(ANIL, "urea 100 bag chahiye")
        self.bot.board.update_listing("Yadav Krishi Kendra", "UREA", stock=20)   # sold elsewhere meanwhile
        reply = self.bot.handle(ANIL, "1")[0]
        self.assertIn("stock abhi badal gaya", reply)
        self.assertEqual(self.board.get_listing("Yadav Krishi Kendra", "UREA")["stock"], 20)

    def test_price_check(self):
        reply = self.bot.handle(ANIL, "DAP ka rate kya hai")[0]
        self.assertIn("₹1330–1345", reply)


class LanguageAndMiscTests(unittest.TestCase):
    def setUp(self):
        self.bot = new_bot()

    def test_hindi_in_hindi_out(self):
        reply = self.bot.handle("Verma Beej Bhandar", "यूरिया 6 रुपये किलो, 300 बोरी")[0]
        self.assertIn("यूरिया 45 किलो, ₹270, 300 बोरी, सीतापुर", reply)    # per kg converted
        self.assertIn("सही है? हाँ / नहीं", reply)

    def test_english_in_english_out(self):
        self.assertIn("Is this correct? Yes / No", self.bot.handle(RAMESH, "DAP available 200 bags at Rs 1350")[0])

    def test_number_only_reply_keeps_language(self):
        self.bot.handle(ANIL, "यूरिया 100 बोरी चाहिए")
        self.assertIn("सौदा पक्का", self.bot.handle(ANIL, "1")[0])

    def test_yes_with_nothing_pending(self):
        self.assertIn("kuch nahi", self.bot.handle(ANIL, "haan")[0])

    def test_unknown_product(self):
        self.assertIn("sirf DAP aur Urea", self.bot.handle(ANIL, "bhai potash ka rate kya hai")[0])

    def test_new_request_replaces_pending_question(self):
        self.bot.handle(RAMESH, "DAP 1350 me 200 bag hai")                # waiting for yes/no
        reply = self.bot.handle(RAMESH, "urea 50 bag chahiye")[0]         # changes their mind
        self.assertIn("Sabse acche", reply)
        self.assertIsNone(self.bot.board.get_listing(RAMESH, "DAP"))


if __name__ == "__main__":
    unittest.main()
