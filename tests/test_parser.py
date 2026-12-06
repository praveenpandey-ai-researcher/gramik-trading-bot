"""
Rules-parser tests for specific tricky cases (no API key needed).
The broad accuracy numbers come from eval/evaluate.py; these pin down individual rules.

Run:  python -m unittest -v
"""

import unittest

from gramik.normalise import normalise
from gramik.rules_parser import numbers_for, parse


def item(text, sender="Test Vendor"):
    r = parse(text, sender)
    return r, (r["items"][0] if r["items"] else None)


class NumberRuleTests(unittest.TestCase):
    def test_quantity_in_kg_becomes_bags(self):
        r, it = item("DAP available 27/kg Lucknow qty 4000kg")
        self.assertEqual((it["price"], it["qty"]), (1350, 80))           # 27 x 50, 4000 / 50

    def test_large_kg_number_is_a_quantity_not_a_price(self):
        _, it = item("urea 270 rs, 9000 kg maal hai")
        self.assertEqual((it["price"], it["qty"]), (270, 200))           # 9000 / 45

    def test_bag_size_is_ignored(self):
        _, it = item("Urea 45kg stock 500 bags, rate 270/bag")
        self.assertEqual((it["price"], it["qty"]), (270, 500))

    def test_hindi_rupee_short_form_before_bag_word(self):
        _, it = item("यूरिया 270 रु बोरी, स्टॉक 300, हरदोई")
        self.assertEqual((it["price"], it["qty"]), (270, 300))           # was swapped before the fix

    def test_numbers_placed_only_by_size_go_to_the_llm(self):
        r, _ = item("urea 270 300 bag sitapur")       # 270 placed by size; 300 bags could also be a price
        self.assertTrue(any("swapped" in u for u in r["uncertain"]))
        r, _ = item("urea 300 270 sitapur")           # no marker words at all
        self.assertTrue(r["uncertain"])

    def test_clear_message_is_not_flagged(self):
        r, _ = item("DAP 1350 me 200 bag hai Barabanki")
        self.assertEqual(r["uncertain"], [])


class CorrectionTests(unittest.TestCase):
    def test_price_correction(self):
        _, it = item("nahi rate 1340 hai, 1350 nahi")
        self.assertEqual((it["price"], it["qty"]), (1340, None))

    def test_quantity_correction(self):
        _, it = item("galat hai, 250 bori hai 200 nahi")
        self.assertEqual((it["price"], it["qty"]), (None, 250))          # was read as a price before

    def test_numbers_for_known_product(self):
        self.assertEqual(numbers_for("galat, 250 bori hai", "UREA")["qty"], [250])
        self.assertEqual(numbers_for("4000 kg hai", "DAP")["qty"], [80])


class IntentTests(unittest.TestCase):
    def test_remove_question_is_flagged(self):
        r, _ = item("vendor a ka dap khatam ho gya kya")
        self.assertTrue(any("question" in u for u in r["uncertain"]))

    def test_no_space_message(self):
        self.assertEqual(normalise("DAP1350rs200bagBarabanki"), "dap 1350 rs 200 bagbarabanki")
        r, it = item("DAP1350rs200bagBarabanki")
        self.assertEqual((r["intent"], it["price"], r["location"]), ("new_listing", 1350, "Barabanki"))


if __name__ == "__main__":
    unittest.main()
